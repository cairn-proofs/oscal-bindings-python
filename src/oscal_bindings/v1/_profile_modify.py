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

"""The modify phase of profile resolution.

The phase covers PRR-018 to PRR-025, PRR-034, PRR-037, PRR-039, PRR-048, and
PRR-049.

The phase applies each `set-parameter` in document order, then each `alter` in
document order (design D6). In one `alter`, each `remove` runs before each
`add` (PRR-039). The phase changes the dicts of the merge result in place.
"""

from __future__ import annotations

import copy
import functools
from typing import TYPE_CHECKING, Any

from oscal_bindings.v1._constraints import load_manifest
from oscal_bindings.v1._profile_import import Obj, objects

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

OSCAL_NS = "http://csrc.nist.gov/ns/oscal"
_CONTENT = ("params", "props", "links", "parts")
_ITEM_NAME_ENTRY = "oscal-profile-alter-by-item-name-values"


@functools.cache
def _array_kinds() -> dict[str, str]:
    """Map each array name of an object to the `by-item-name` of its items (PRR-049).

    The allowed `by-item-name` values come from the entry
    `oscal-profile-alter-by-item-name-values` of the constraint manifest, and
    the array of each value has its plural name: `prop` is in `props`.
    """
    for entry in load_manifest().entries:
        if entry.id == _ITEM_NAME_ENTRY:
            return {f"{name}s": name for name in entry.values}
    msg = f"the constraint manifest has no entry {_ITEM_NAME_ENTRY}"
    raise LookupError(msg)


def _walk_params(body: Obj) -> Iterator[Obj]:
    """Yield each param in document order: loose, then control, then group."""

    def control_params(control: Obj) -> Iterator[Obj]:
        yield from objects(control.get("params"))
        for child in objects(control.get("controls")):
            yield from control_params(child)

    def group_params(group: Obj) -> Iterator[Obj]:
        yield from objects(group.get("params"))
        for control in objects(group.get("controls")):
            yield from control_params(control)
        for child in objects(group.get("groups")):
            yield from group_params(child)

    yield from objects(body.get("params"))
    for control in objects(body.get("controls")):
        yield from control_params(control)
    for group in objects(body.get("groups")):
        yield from group_params(group)


def _walk_controls(body: Obj) -> Iterator[Obj]:
    """Yield each control in document order, a control before its nested controls."""

    def control(item: Obj) -> Iterator[Obj]:
        yield item
        for child in objects(item.get("controls")):
            yield from control(child)

    def group(item: Obj) -> Iterator[Obj]:
        for child in objects(item.get("controls")):
            yield from control(child)
        for nested in objects(item.get("groups")):
            yield from group(nested)

    for item in objects(body.get("controls")):
        yield from control(item)
    for item in objects(body.get("groups")):
        yield from group(item)


def _set_parameter(setting: Obj, target: Obj) -> None:
    """Change one param with one `set-parameter` (PRR-019)."""
    for key in ("class", "depends-on", "label", "usage", "values", "select"):
        if setting.get(key) is not None:
            target[key] = copy.deepcopy(setting[key])
    props = objects(setting.get("props"))
    if props:
        uuids = {prop["uuid"] for prop in props if isinstance(prop.get("uuid"), str)}
        kept = [
            prop
            for prop in objects(target.get("props"))
            if prop.get("uuid") not in uuids
        ]
        target["props"] = [*kept, *copy.deepcopy(props)]
    for key in ("links", "constraints", "guidelines"):
        added = objects(setting.get(key))
        if added:
            target[key] = [*objects(target.get(key)), *copy.deepcopy(added)]


def _apply_settings(
    body: Obj, settings: list[Obj], modify_params: dict[int, Obj]
) -> None:
    """Apply each `set-parameter` to the first param with its `param-id` (PRR-018)."""
    first: dict[str, Obj] = {}
    for param in _walk_params(body):
        if isinstance(param.get("id"), str):
            first.setdefault(param["id"], param)
    for setting in settings:
        param_id = setting.get("param-id")
        target = first.get(param_id) if isinstance(param_id, str) else None
        if target is None:
            continue
        modify_params[id(target)] = target
        _set_parameter(setting, target)


def _matcher(removal: Obj) -> Callable[[Obj, str], bool]:
    """Build the test of one `remove` for an object and its item name (PRR-049)."""
    by_id = removal.get("by-id")
    by_name = removal.get("by-name")
    by_ns = removal.get("by-ns")
    by_class = removal.get("by-class")
    by_item = removal.get("by-item-name")

    def matches(item: Obj, kind: str) -> bool:
        if by_id is not None and item.get("id") != by_id:
            return False
        if by_name is not None and item.get("name") != by_name:
            return False
        if by_ns is not None and (
            kind not in ("part", "prop") or item.get("ns", OSCAL_NS) != by_ns
        ):
            return False
        if by_class is not None and item.get("class") != by_class:
            return False
        return by_item is None or kind == by_item

    return matches


def _remove(control: Obj, removal: Obj) -> None:
    """Apply one `remove` to a control, but not to its nested controls (PRR-025)."""
    keys = ("by-id", "by-name", "by-ns", "by-class", "by-item-name")
    if all(removal.get(key) is None for key in keys):
        return
    matches = _matcher(removal)
    kinds = _array_kinds()

    def strip(holder: Obj) -> None:
        for key in list(holder):
            value = holder[key]
            if key == "controls" or not isinstance(value, list):
                continue
            if key in kinds:
                kept = [
                    item
                    for item in value
                    if not (isinstance(item, dict) and matches(item, kinds[key]))
                ]
                if len(kept) != len(value):
                    # PRR-037: an array that loses its last member goes.
                    if kept:
                        holder[key] = kept
                    else:
                        del holder[key]
                value = kept
            for item in value:
                if isinstance(item, dict):
                    strip(item)

    strip(control)


def _find(control: Obj, object_id: str) -> tuple[Obj, str, int] | None:
    """Find the first object with an `id` in a control (PRR-023, PRR-024).

    Returns the array holder, the array name, and the index. The control
    itself is not a result. A nested control and its contents come last.
    """

    def in_array(holder: Obj, key: str) -> tuple[Obj, str, int] | None:
        for index, item in enumerate(objects(holder.get(key))):
            if item.get("id") == object_id:
                return holder, key, index
            if key == "parts":
                nested = in_part(item)
                if nested is not None:
                    return nested
        return None

    def in_part(part: Obj) -> tuple[Obj, str, int] | None:
        for key in ("props", "links", "parts"):
            found = in_array(part, key)
            if found is not None:
                return found
        return None

    for key in ("params", "props", "links", "parts"):
        found = in_array(control, key)
        if found is not None:
            return found
    for index, child in enumerate(objects(control.get("controls"))):
        if child.get("id") == object_id:
            return control, "controls", index
        nested = _find(child, object_id)
        if nested is not None:
            return nested
    return None


def _apply_add_title(target: Obj, add: Obj, array: str) -> None:
    """Apply an explicit add's title to a part or control (PRR-052)."""
    if array in ("parts", "controls") and add.get("title") is not None:
        target["title"] = copy.deepcopy(add["title"])


def _add(control: Obj, add: Obj, modify_params: dict[int, Obj]) -> None:
    """Apply one `add` to a control (PRR-021 to PRR-023, PRR-034, PRR-048)."""
    by_id = add.get("by-id")
    position = add.get("position") if isinstance(add.get("position"), str) else "ending"
    # PRR-021: with no `by-id`, `before` acts as `starting` and `after` as `ending`.
    implicit = {"before": "starting", "after": "ending"}.get(str(position), position)
    content = {key: copy.deepcopy(objects(add.get(key))) for key in _CONTENT}
    modify_params.update((id(param), param) for param in content["params"])

    if not isinstance(by_id, str):
        if add.get("title") is not None:
            control["title"] = copy.deepcopy(add["title"])
        for key, items in content.items():
            if items:
                existing = objects(control.get(key))
                control[key] = (
                    [*items, *existing]
                    if implicit == "starting"
                    else [*existing, *items]
                )
        return

    found = _find(control, by_id)
    if found is None:
        return
    holder, array, index = found
    if position in ("starting", "ending"):
        target = objects(holder.get(array))[index]
        # PRR-052: only a part or a control has a title member in the model.
        _apply_add_title(target, add, array)
        for key, items in content.items():
            if items:
                existing = objects(target.get(key))
                target[key] = (
                    [*items, *existing]
                    if position == "starting"
                    else [*existing, *items]
                )
        return
    before = position == "before"
    for key, items in content.items():
        if not items:
            continue
        siblings = objects(holder.get(key))
        if key == array:
            at = index if before else index + 1
            holder[key] = [*siblings[:at], *items, *siblings[at:]]
        else:
            holder[key] = [*items, *siblings] if before else [*siblings, *items]


def _apply_alters(body: Obj, alters: list[Obj], modify_params: dict[int, Obj]) -> None:
    """Apply each `alter` to the first control with its `control-id` (PRR-020)."""
    first: dict[str, Obj] = {}
    for candidate in _walk_controls(body):
        if isinstance(candidate.get("id"), str):
            first.setdefault(candidate["id"], candidate)
    for alter in alters:
        control_id = alter.get("control-id")
        target = first.get(control_id) if isinstance(control_id, str) else None
        if target is None:
            continue
        # PRR-039: each `remove` comes before each `add`.
        for removal in objects(alter.get("removes")):
            _remove(target, removal)
        for add in objects(alter.get("adds")):
            _add(target, add, modify_params)


def apply_modify(body: Obj, modify: Any, modify_params: dict[int, Obj]) -> None:
    """Apply the `modify` section of a profile to a merged body (PRR-039).

    `modify_params` maps the `id()` of each param that the section names or
    adds to the param. Pruning keeps them (PRR-046). The map holds the param,
    so a param that a later `remove` drops keeps its `id()` until the call ends,
    and no other object can reuse it.
    """
    if not isinstance(modify, dict):
        return
    _apply_settings(body, objects(modify.get("set-parameters")), modify_params)
    _apply_alters(body, objects(modify.get("alters")), modify_params)
