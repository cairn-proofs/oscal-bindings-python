# Copyright 2026 Always August, LLC
# SPDX-License-Identifier: Apache-2.0
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""The merge phase of profile resolution.

The phase covers PRR-012 to PRR-017, PRR-032, PRR-033, PRR-043 to PRR-045, and
PRR-047.

`keep` is the rule for combination, so the merge never joins two controls
(PRR-012). The structure directive then picks one builder: `flat` (also no
`merge`, and `as-is` of `false`), `as-is`, or `custom`. Each control that the
result holds is a deep copy, so no input dict is shared.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from oscal_bindings.v1._profile_import import Obj, keep_always, objects

if TYPE_CHECKING:
    from oscal_bindings.v1._profile_import import Imported, PoolParam


@dataclass(eq=False)
class Merged:
    """The result of the merge phase."""

    body: Obj
    #: The params that a custom group puts in the result, by `id()`. The `custom`
    #: section references them, so pruning keeps them (PRR-046). The map holds the
    #: param, so its `id()` stays unique until the call ends.
    custom_params: dict[int, Obj] = field(default_factory=dict)


def _without(item: Obj, *keys: str) -> Obj:
    """Copy an object without some members. The members that stay are deep copies."""
    return {key: copy.deepcopy(value) for key, value in item.items() if key not in keys}


def _emit_controls(controls: list[Obj], imported: Imported, out: list[Obj]) -> None:
    """Append the included controls of one container (PRR-013, PRR-014).

    An included control keeps its included nested controls. The included
    children of an excluded control move up into the container (PRR-014.02).
    """
    for control in controls:
        children = objects(control.get("controls"))
        if id(control) in imported.selection.included:
            item = _without(control, "controls")
            nested: list[Obj] = []
            _emit_controls(children, imported, nested)
            if nested:
                item["controls"] = nested
            out.append(item)
        else:
            _emit_controls(children, imported, out)


def _emit_group_controls(group: Obj, imported: Imported, out: list[Obj]) -> None:
    """Append the included controls of a group and its subgroups (PRR-013)."""
    _emit_controls(objects(group.get("controls")), imported, out)
    for child in objects(group.get("groups")):
        _emit_group_controls(child, imported, out)


def _as_is_group(group: Obj, imported: Imported, held: set[PoolParam]) -> Obj | None:
    """Build one group of an `as-is` result, or `None` if it does not appear."""
    groups = [
        built
        for child in objects(group.get("groups"))
        if (built := _as_is_group(child, imported, held)) is not None
    ]
    if (
        not groups
        and not imported.selection.group_included(group)
        and not keep_always(group)
    ):
        return None
    held.update(entry for entry in imported.loose if entry.group is group)
    item = _without(group, "controls", "groups")
    controls: list[Obj] = []
    _emit_controls(objects(group.get("controls")), imported, controls)
    if controls:
        item["controls"] = controls
    if groups:
        item["groups"] = groups
    return item


def _compare_ids(item: Obj) -> str:
    """Give the sort key of a control: its `id`, compared by code point (PRR-033)."""
    value = item.get("id")
    return value if isinstance(value, str) else ""


def _selected(node: Obj, selection: Any) -> list[Obj]:
    """Give the included controls that one `insert-controls` selects (PRR-016)."""
    selected: dict[int, Obj] = {}
    if node.get("include-all") is not None:
        selected.update(
            (id(control), control)
            for control in selection.controls
            if id(control) in selection.included
        )
    for selector in objects(node.get("include-controls")):
        selected.update(
            (id(control), control) for control in selection.select_included(selector)
        )
    for selector in objects(node.get("exclude-controls")):
        for control in selection.select_included(selector):
            selected.pop(id(control), None)
    return list(selected.values())


def _insert_from(node: Obj, imported: Imported, order: str) -> list[Obj]:
    """Build the controls that one `insert-controls` takes from one import (PRR-047)."""
    selection = imported.selection
    chosen = _selected(node, selection)
    if not chosen:
        return []
    chosen_ids = {id(control) for control in chosen}
    positions = selection.order_index()

    def nearest(control: Obj) -> Obj | None:
        parent = selection.parent_control.get(id(control))
        while parent is not None:
            if id(parent) in chosen_ids:
                return parent
            parent = selection.parent_control.get(id(parent))
        return None

    def ordered(controls: list[Obj]) -> list[Obj]:
        if order == "keep":
            return sorted(controls, key=lambda item: positions[id(item)])
        return sorted(controls, key=_compare_ids, reverse=order == "descending")

    def build(control: Obj) -> Obj:
        item = _without(control, "controls")
        children = ordered([other for other in chosen if nearest(other) is control])
        if children:
            item["controls"] = [build(child) for child in children]
        return item

    tops = ordered([control for control in chosen if nearest(control) is None])
    return [build(control) for control in tops]


def _insert_controls(node: Obj, imported: list[Imported]) -> list[Obj]:
    """Build the controls of one `insert-controls` (PRR-016, PRR-033)."""
    order = node.get("order") if isinstance(node.get("order"), str) else "keep"
    found: list[Obj] = []
    for item in imported:
        found.extend(_insert_from(node, item, str(order)))
    if order == "keep":
        return found
    return sorted(found, key=_compare_ids, reverse=order == "descending")


def _custom_group(
    declaration: Obj,
    imported: list[Imported],
    held: set[PoolParam],
    custom_params: dict[int, Obj],
) -> Obj:
    """Build one custom group (PRR-015, PRR-032)."""
    item = _without(declaration, "groups", "insert-controls")
    group_id = declaration.get("id")
    if isinstance(group_id, str):
        # PRR-032: each included group of the id contributes in import order and
        # then document order. The last title and class win.
        for source in imported:
            for included in source.groups:
                if included.get(
                    "id"
                ) != group_id or not source.selection.group_included(included):
                    continue
                for key in ("title", "class"):
                    if included.get(key) is not None:
                        item[key] = copy.deepcopy(included[key])
                # Its arrays come after the arrays of the custom group.
                for key in ("params", "props", "links", "parts"):
                    theirs = [
                        copy.deepcopy(entry) for entry in objects(included.get(key))
                    ]
                    if theirs:
                        item[key] = [*objects(item.get(key)), *theirs]
                held.update(entry for entry in source.loose if entry.group is included)
    custom_params.update((id(param), param) for param in objects(item.get("params")))
    groups = [
        _custom_group(child, imported, held, custom_params)
        for child in objects(declaration.get("groups"))
    ]
    if groups:
        item["groups"] = groups
    controls: list[Obj] = []
    for node in objects(declaration.get("insert-controls")):
        controls.extend(_insert_controls(node, imported))
    if controls:
        item["controls"] = controls
    return item


def merge(profile: Obj, imported: list[Imported]) -> Merged:
    """Merge the selections of the imports into a catalog body (PRR-012 to PRR-017).

    The body has no `metadata` and no `back-matter`. The loose params that no
    kept group holds go directly under `catalog` (PRR-011).
    """
    held: set[PoolParam] = set()
    custom_params: dict[int, Obj] = {}
    directive = profile.get("merge")
    directive = directive if isinstance(directive, dict) else {}
    controls: list[Obj] = []
    groups: list[Obj] = []

    if directive.get("custom") is not None:
        custom = directive["custom"] if isinstance(directive["custom"], dict) else {}
        groups.extend(
            _custom_group(declaration, imported, held, custom_params)
            for declaration in objects(custom.get("groups"))
        )
        for node in objects(custom.get("insert-controls")):
            controls.extend(_insert_controls(node, imported))
    elif directive.get("as-is") is True:
        for item in imported:
            _emit_controls(objects(item.catalog.get("controls")), item, controls)
            groups.extend(
                built
                for group in objects(item.catalog.get("groups"))
                if (built := _as_is_group(group, item, held)) is not None
            )
    else:
        for item in imported:
            _emit_controls(objects(item.catalog.get("controls")), item, controls)
            for group in objects(item.catalog.get("groups")):
                _emit_group_controls(group, item, controls)

    params = [
        copy.deepcopy(entry.param)
        for item in imported
        for entry in item.loose
        if entry not in held
    ]
    body: Obj = {}
    if params:
        body["params"] = params
    if controls:
        body["controls"] = controls
    if groups:
        body["groups"] = groups
    return Merged(body=body, custom_params=custom_params)
