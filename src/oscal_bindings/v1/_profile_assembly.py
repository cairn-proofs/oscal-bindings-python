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

"""The assembly phase of profile resolution.

The phase covers PRR-002, PRR-026 to PRR-030, PRR-035 to PRR-038, PRR-041,
PRR-046, and PRR-050.

The phase builds the metadata, merges the back-matter resources, prunes the
loose params and the resources that no reference reaches, gives the catalog its
`uuid`, and checks the catalog against the schema.
"""

from __future__ import annotations

import copy
import re
from collections import deque
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from pydantic import ValidationError

from oscal_bindings.v1._canonical_json import catalog_uuid
from oscal_bindings.v1._errors import OscalResolutionError
from oscal_bindings.v1._profile_import import Imported, Obj, keep_always, objects
from oscal_bindings.v1._versions import active_release, differs_in_major
from oscal_bindings.v1.models import Catalog

if TYPE_CHECKING:
    from collections.abc import Container, Iterator

_COMPARABLE_VERSION = re.compile(
    r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\Z"
)
_INSERT_MARKER = re.compile(r"\{\{\s*insert\s*:\s*param\s*,\s*([^\s}]+?)\s*\}\}")
#: The OSCAL member names whose strings are markup values (PRR-053).
_MARKUP_KEYS = frozenset(
    {
        "choice",
        "description",
        "label",
        "prose",
        "remarks",
        "text",
        "title",
        "usage",
    }
)
# A catalog member that holds the objects of a `group`, and a `control`.
_SKIPPED_KEYS = {
    "control": frozenset({"controls"}),
    "group": frozenset({"params", "controls", "groups"}),
    "other": frozenset(),
}


def _comparable(text: str) -> tuple[str, str, str] | None:
    """Read three ASCII-digit parts with no leading zero, or give None.

    PRR-027 compares only this form. A milestone, a missing part, a leading
    zero, or a non-ASCII digit takes no part in the result version.
    """
    match = _COMPARABLE_VERSION.match(text)
    if match is None:
        return None
    major, minor, patch = match.groups()
    return major, minor, patch


def _version_key(version: tuple[str, str, str]) -> tuple[tuple[int, str], ...]:
    """Give the numeric order of a comparable version without ``int``.

    The pattern allows no leading zero, so the longer digit string is the
    larger number. This order stays correct above Python's int-string limit.
    """
    return tuple((len(part), part) for part in version)


def build_metadata(
    profile: Obj,
    imported: list[Imported],
    versions: list[str],
    timestamp: str,
    base: str | None,
) -> Obj:
    """Build the metadata of the result (PRR-027, PRR-028, PRR-035, PRR-036, PRR-041).

    `versions` holds the `oscal-version` of the profile and of each imported
    document.

    Raises:
        OscalResolutionError: An `oscal-version` has a major number that
            differs from the active release, or the active release itself is
            not comparable. A value that is not three ASCII-digit numbers with
            no leading zero takes no part in the result version.
    """
    release = active_release()
    active = _comparable(release)
    if active is None:  # pragma: no cover - the tests pin the release literal
        msg = f"the active release {release!r} is not MAJOR.MINOR.PATCH"
        raise OscalResolutionError(msg)
    for text in versions:
        if differs_in_major(text):
            msg = (
                "the major version of an oscal-version differs from the active release"
            )
            raise OscalResolutionError(msg)
    parsed = [
        version for text in versions if (version := _comparable(text)) is not None
    ]
    highest = max(parsed, key=_version_key, default=active)
    if _version_key(highest) > _version_key(active):
        highest = active
    source = profile.get("metadata")
    source = source if isinstance(source, dict) else {}
    metadata: Obj = {
        "title": copy.deepcopy(source.get("title")),
        "last-modified": timestamp,
        "version": copy.deepcopy(source.get("version")),
        "oscal-version": ".".join(highest),
    }
    if base is not None:
        metadata["links"] = [{"href": base, "rel": "source-profile"}]
    else:
        metadata["props"] = [
            {"name": "source-profile-uuid", "value": str(profile.get("uuid", ""))}
        ]
    roles: list[Obj] = []
    parties: list[Obj] = []
    for item in imported:
        meta = item.catalog.get("metadata")
        meta = meta if isinstance(meta, dict) else {}
        roles.extend(
            copy.deepcopy(role)
            for role in objects(meta.get("roles"))
            if keep_always(role)
        )
        parties.extend(
            copy.deepcopy(party)
            for party in objects(meta.get("parties"))
            if keep_always(party)
        )
    if roles:
        metadata["roles"] = roles
    if parties:
        metadata["parties"] = parties
    return metadata


def _resources_of(holder: Obj) -> list[Obj]:
    """List the back-matter resources of a catalog or a profile."""
    back_matter = holder.get("back-matter")
    return (
        objects(back_matter.get("resources")) if isinstance(back_matter, dict) else []
    )


def merge_resources(profile: Obj, imported: list[Imported]) -> list[Obj]:
    """Merge the resources of the imports, then of the profile (PRR-029)."""
    everything = [
        resource for item in imported for resource in _resources_of(item.catalog)
    ]
    everything.extend(_resources_of(profile))
    merged: list[Obj] = []
    positions: dict[str, int] = {}
    for resource in everything:
        uuid = resource.get("uuid")
        index = positions.get(uuid, -1) if isinstance(uuid, str) else -1
        if index < 0:
            if isinstance(uuid, str):
                positions[uuid] = len(merged)
            merged.append(copy.deepcopy(resource))
        elif not keep_always(merged[index]) or keep_always(resource):
            merged[index] = copy.deepcopy(resource)
    return merged


@dataclass(eq=False)
class _Prunable:
    """A loose param or a back-matter resource, which pruning can remove."""

    item: Obj
    is_param: bool
    key: str | None


def _prunables(body: Obj) -> list[_Prunable]:
    """List the loose params, then the resources, of a catalog body (PRR-050)."""
    found: list[_Prunable] = []

    def add_params(holder: Obj) -> None:
        for param in objects(holder.get("params")):
            key = param.get("id")
            found.append(_Prunable(param, True, key if isinstance(key, str) else None))

    def walk(group: Obj) -> None:
        add_params(group)
        for child in objects(group.get("groups")):
            walk(child)

    add_params(body)
    for group in objects(body.get("groups")):
        walk(group)
    for resource in _resources_of(body):
        key = resource.get("uuid")
        found.append(_Prunable(resource, False, key if isinstance(key, str) else None))
    return found


def _strings(item: Obj, kind: str) -> list[tuple[str, bool]]:
    """List each string and whether its nearest member name holds markup.

    Arrays keep the member name above them. A dict gives each child its own
    name. Members that start another root stay out. PRR-053 makes a string a
    markup value exactly when that nearest name is in ``_MARKUP_KEYS``.
    """
    skipped = _SKIPPED_KEYS[kind]
    found: list[tuple[str, bool]] = []

    def walk(value: Any, key: str) -> None:
        if isinstance(value, str):
            found.append((value, key in _MARKUP_KEYS))
        elif isinstance(value, list):
            for entry in value:
                walk(entry, key)
        elif isinstance(value, dict):
            for child_key, child in value.items():
                walk(child, child_key)

    for key, child in item.items():
        if key not in skipped:
            walk(child, key)
    return found


def _identifiers(body: Obj) -> tuple[set[str], list[int]]:
    """Collect each `id` and `uuid` of the result, and the lengths of them (PRR-038)."""
    found: set[str] = set()

    def walk(value: Any) -> None:
        if isinstance(value, list):
            for entry in value:
                walk(entry)
        elif isinstance(value, dict):
            for key in ("id", "uuid"):
                if isinstance(value.get(key), str) and value[key]:
                    found.add(value[key])
            for child in value.values():
                walk(child)

    walk(body)
    return found, sorted({len(text) for text in found}, reverse=True)


def _root_items(
    body: Obj,
    prunables: list[_Prunable],
    custom_params: Container[int],
    modify_params: Container[int],
) -> tuple[list[tuple[Obj, str]], list[_Prunable]]:
    """List the roots of the reachability pass, and the prunable objects among them.

    The roots are the included controls and groups, each role and party with
    `keep` `always`, and each loose param or resource that has `keep` `always`,
    that the `custom` section holds, or that `modify` names or adds (PRR-046).
    """
    roots: list[tuple[Obj, str]] = []

    def control_roots(control: Obj) -> None:
        roots.append((control, "control"))
        for child in objects(control.get("controls")):
            control_roots(child)

    def group_roots(group: Obj) -> None:
        roots.append((group, "group"))
        for control in objects(group.get("controls")):
            control_roots(control)
        for child in objects(group.get("groups")):
            group_roots(child)

    for control in objects(body.get("controls")):
        control_roots(control)
    for group in objects(body.get("groups")):
        group_roots(group)
    kept = [
        prunable
        for prunable in prunables
        if keep_always(prunable.item)
        or id(prunable.item) in custom_params
        or id(prunable.item) in modify_params
    ]
    metadata = body.get("metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    roots.extend(
        (entry, "other")
        for entry in (
            *objects(metadata.get("roles")),
            *objects(metadata.get("parties")),
        )
        if keep_always(entry)
    )
    return roots, kept


def _named_by(
    text: str,
    markup: bool,
    by_key: dict[str, list[_Prunable]],
    identifiers: set[str],
    lengths: list[int],
) -> Iterator[_Prunable]:
    """Yield each prunable object that a string names (PRR-038).

    An insert marker names a param only in a markup value (PRR-053). A `#`
    names the objects with the longest identifier of the result that follows
    it, in each string.
    """
    if markup:
        for marker in _INSERT_MARKER.finditer(text):
            for prunable in by_key.get(marker.group(1), ()):
                if prunable.is_param:
                    yield prunable
    at = text.find("#")
    while at >= 0:
        for length in lengths:
            named = text[at + 1 : at + 1 + length]
            if named in identifiers:
                yield from by_key.get(named, ())
                break
        at = text.find("#", at + 1)


def _reachable(
    body: Obj,
    prunables: list[_Prunable],
    custom_params: Container[int],
    modify_params: Container[int],
) -> set[int]:
    """Give the ids of the prunable objects that a reference reaches (PRR-046)."""
    by_key: dict[str, list[_Prunable]] = {}
    for prunable in prunables:
        if prunable.key is not None:
            by_key.setdefault(prunable.key, []).append(prunable)
    identifiers, lengths = _identifiers(body)
    used: set[int] = set()
    roots, kept = _root_items(body, prunables, custom_params, modify_params)
    queue: deque[tuple[Obj, str]] = deque(roots)

    def mark(prunable: _Prunable) -> None:
        if id(prunable.item) not in used:
            used.add(id(prunable.item))
            queue.append((prunable.item, "other"))

    for prunable in kept:
        mark(prunable)
    scanned: set[int] = set()
    while queue:
        item, kind = queue.popleft()
        if id(item) in scanned:
            continue
        scanned.add(id(item))
        for text, markup in _strings(item, kind):
            for prunable in _named_by(text, markup, by_key, identifiers, lengths):
                mark(prunable)
    return used


def _keep_used(holder: Obj, key: str, used: set[int]) -> None:
    """Keep the members of an array that a reference reaches (PRR-037).

    An array that has no member left goes.
    """
    kept = [item for item in objects(holder.get(key)) if id(item) in used]
    if kept:
        holder[key] = kept
    else:
        holder.pop(key, None)


def prune(
    body: Obj, custom_params: Container[int], modify_params: Container[int]
) -> None:
    """Remove each loose param and each resource that nothing uses (PRR-030, PRR-050).

    A reference counts only when the object that holds it is a root, or is
    reachable from a root (PRR-046). The roots are the included controls and
    groups, the objects with `keep` `always`, the params of the `custom`
    section, and the params that `modify` names or adds. The pass marks objects
    by reachability, so two unused objects that name each other both go.
    """
    used = _reachable(body, _prunables(body), custom_params, modify_params)

    def filter_groups(group: Obj) -> None:
        _keep_used(group, "params", used)
        for child in objects(group.get("groups")):
            filter_groups(child)

    _keep_used(body, "params", used)
    for group in objects(body.get("groups")):
        filter_groups(group)
    back_matter = body.get("back-matter")
    if isinstance(back_matter, dict):
        _keep_used(back_matter, "resources", used)
        if not back_matter:
            del body["back-matter"]


def check_schema(catalog: Obj) -> Catalog:
    """Check a catalog dict against the schema of the active release (PRR-002).

    Raises:
        OscalResolutionError: The catalog is not schema-valid. The error is
            chained from the `ValidationError`.
    """
    try:
        return Catalog.model_validate(catalog)
    except ValidationError as exc:
        msg = f"the resolved catalog is not schema-valid: {exc.error_count()} error(s)"
        raise OscalResolutionError(msg) from exc


def assemble(body: Obj) -> tuple[Obj, Catalog]:
    """Give a catalog body its `uuid` (PRR-026), and check it (PRR-002).

    Returns the catalog dict, with `uuid` first, and the validated model.
    """
    catalog: Obj = {"uuid": catalog_uuid(body), **body}
    return catalog, check_schema(catalog)
