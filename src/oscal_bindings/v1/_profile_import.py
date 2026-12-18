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

"""The import phase of profile resolution (PRR-005 to PRR-011).

The phase selects the controls of each import.

Each phase of profile resolution reads and writes JSON-shaped `dict` and `list`
values with alias keys. This phase gives each import a `Selection` of the
controls of its target, and a pool of the loose params of the target.

An object is identified by `id()`: a selection is a set of the `id()` values of
control dicts. A control that two selectors choose counts once, and exclusion
wins (PRR-009, PRR-010).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, TypeAlias

Obj: TypeAlias = dict[str, Any]


def objects(value: Any) -> list[Obj]:
    """Return the list value of a member, or an empty list when it is absent."""
    return value if isinstance(value, list) else []


def descendants(control: Obj) -> list[Obj]:
    """Return each control nested in `control`, depth-first."""
    found: list[Obj] = []
    for child in objects(control.get("controls")):
        found.append(child)
        found.extend(descendants(child))
    return found


def keep_always(item: Obj) -> bool:
    """Tell whether an object has a `prop` of name `keep` and value `always`."""
    return any(
        prop.get("name") == "keep" and prop.get("value") == "always"
        for prop in objects(item.get("props"))
    )


def glob_regex(pattern: str) -> re.Pattern[str]:
    """Translate a glob over a whole `id` (PRR-007).

    `*` matches zero or more characters and `?` matches one. Each other
    character matches itself, so `[`, `]`, `.`, and `\\` have no special meaning.
    """
    parts = [
        ".*" if char == "*" else "." if char == "?" else re.escape(char)
        for char in pattern
    ]
    return re.compile("".join(parts), re.DOTALL)


@dataclass(eq=False)
class PoolParam:
    """One loose param of an imported catalog, with the group that holds it, if any."""

    param: Obj
    group: Obj | None


@dataclass(eq=False)
class Imported:
    """The target of one import, its selection, and its loose params."""

    catalog: Obj
    selection: Selection
    loose: list[PoolParam]
    groups: list[Obj]
    #: The `oscal-version` of the target, and of each profile in its chain.
    versions: list[str] = field(default_factory=list)


def collect_loose(catalog: Obj) -> list[PoolParam]:
    """List the loose params of a catalog in document order (PRR-011, PRR-045)."""
    pool = [PoolParam(param, None) for param in objects(catalog.get("params"))]

    def walk(group: Obj) -> None:
        pool.extend(PoolParam(param, group) for param in objects(group.get("params")))
        for child in objects(group.get("groups")):
            walk(child)

    for group in objects(catalog.get("groups")):
        walk(group)
    return pool


def collect_groups(catalog: Obj) -> list[Obj]:
    """List each group of a catalog, depth-first."""
    found: list[Obj] = []

    def walk(group: Obj) -> None:
        found.append(group)
        for child in objects(group.get("groups")):
            walk(child)

    for group in objects(catalog.get("groups")):
        walk(group)
    return found


class Selection:
    """The controls that one import includes (PRR-005 to PRR-010)."""

    def __init__(self, catalog: Obj, node: Obj) -> None:
        """Select from `catalog` with the `include` and `exclude` members of `node`."""
        self.included: set[int] = set()
        self.parent_control: dict[int, Obj | None] = {}
        self.controls: list[Obj] = []
        self._holds_included: set[int] = set()
        self._walk(catalog)

        included: dict[int, Obj] = {}
        if node.get("include-all") is not None:
            included.update((id(control), control) for control in self.controls)
        for selector in objects(node.get("include-controls")):
            included.update((id(control), control) for control in self.select(selector))
        excluded: set[int] = set()
        for selector in objects(node.get("exclude-controls")):
            excluded.update(id(control) for control in self.select(selector))
        self.included = {key for key in included if key not in excluded}
        # PRR-010: the inclusion of a control includes each ancestor control, unless
        # an `exclude-controls` excludes the ancestor.
        for key in list(self.included):
            parent = self.parent_control.get(key)
            while parent is not None:
                if id(parent) not in excluded:
                    self.included.add(id(parent))
                parent = self.parent_control.get(id(parent))
        self._mark_groups(catalog)

    def _walk(self, catalog: Obj) -> None:
        """Record the controls of a catalog in depth-first order, with their parents."""

        def walk_control(control: Obj, parent: Obj | None) -> None:
            self.parent_control[id(control)] = parent
            self.controls.append(control)
            for child in objects(control.get("controls")):
                walk_control(child, control)

        def walk_group(group: Obj) -> None:
            for control in objects(group.get("controls")):
                walk_control(control, None)
            for child in objects(group.get("groups")):
                walk_group(child)

        for control in objects(catalog.get("controls")):
            walk_control(control, None)
        for group in objects(catalog.get("groups")):
            walk_group(group)

    def _mark_groups(self, catalog: Obj) -> None:
        """Find each group that holds an included control at any depth (PRR-005)."""

        def control_holds(control: Obj) -> bool:
            found = id(control) in self.included
            for child in objects(control.get("controls")):
                found = control_holds(child) or found
            return found

        def group_holds(group: Obj) -> bool:
            found = False
            for control in objects(group.get("controls")):
                found = control_holds(control) or found
            for child in objects(group.get("groups")):
                found = group_holds(child) or found
            if found:
                self._holds_included.add(id(group))
            return found

        for group in objects(catalog.get("groups")):
            group_holds(group)

    def select(self, selector: Obj) -> list[Obj]:
        """Return the controls of one `with-ids` and `matching` selector.

        With `with-child-controls` of `yes`, the result also holds the
        descendants of each selected control (PRR-006 to PRR-008).
        """
        ids = {
            item for item in objects(selector.get("with-ids")) if isinstance(item, str)
        }
        patterns = [
            glob_regex(entry["pattern"])
            for entry in objects(selector.get("matching"))
            if isinstance(entry.get("pattern"), str)
        ]
        base = [
            control
            for control in self.controls
            if isinstance(control.get("id"), str)
            and (
                control["id"] in ids
                or any(pattern.fullmatch(control["id"]) for pattern in patterns)
            )
        ]
        if selector.get("with-child-controls") != "yes":
            return base
        chosen = {id(control): control for control in base}
        for control in base:
            chosen.update((id(item), item) for item in descendants(control))
        return list(chosen.values())

    def select_included(self, selector: Obj) -> list[Obj]:
        """Return the controls of a selector that the import included (PRR-016)."""
        return [item for item in self.select(selector) if id(item) in self.included]

    def group_included(self, group: Obj) -> bool:
        """Tell whether a group holds an included control at any depth."""
        return id(group) in self._holds_included

    def order_index(self) -> dict[int, int]:
        """Map each control to its depth-first position, for the order `keep`."""
        return {id(control): index for index, control in enumerate(self.controls)}


def import_target(catalog: Obj, node: Obj, versions: list[str]) -> Imported:
    """Build the `Imported` value of a catalog body and its import `node`."""
    return Imported(
        catalog=catalog,
        selection=Selection(catalog, node),
        loose=collect_loose(catalog),
        groups=collect_groups(catalog),
        versions=versions,
    )
