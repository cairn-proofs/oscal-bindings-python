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

"""Normalized Path locations for validation failures (PRS-021, CNS-024).

Pydantic writes a location that names the document wrapper class, the members
of a union, and other labels that the input does not hold. For a missing member
or an unknown member it also names the member, not the object that holds it.
This module converts the entries of one validation into one location for each
fault, written as an RFC 9535 Normalized Path. The parsers and
``validate_element`` use it.
"""

from __future__ import annotations

import functools
import re
from typing import Any

from pydantic import BaseModel

from oscal_bindings.v1 import models as _models

#: The entry types whose last location segment is a member name, not a node.
#: ``invalid_key`` is a key that is not a string, in an element only.
_MEMBER_TYPES = frozenset({"missing", "extra_forbidden", "invalid_key"})

#: The entry types that state the shape of a value, not a fault of its content.
_SHAPE_TYPES = frozenset({"model_type", "list_type"})

_ESCAPES = {
    "'": "\\'",
    "\\": "\\\\",
    "\b": "\\b",
    "\f": "\\f",
    "\n": "\\n",
    "\r": "\\r",
    "\t": "\\t",
}


@functools.cache
def field_aliases() -> frozenset[str]:
    """Return the OSCAL name of each field of each model class of ``models``."""
    return frozenset(
        field.alias or key
        for value in vars(_models).values()
        if isinstance(value, type) and issubclass(value, BaseModel)
        for key, field in value.model_fields.items()
    )


_NEEDS_ESCAPE = re.compile(r"['\\\x00-\x1f]")


def _escape(name: str) -> str:
    """Escape a member name for a Normalized Path (RFC 9535, 2.7)."""
    if _NEEDS_ESCAPE.search(name) is None:
        return name
    out = []
    for char in name:
        if char in _ESCAPES:
            out.append(_ESCAPES[char])
        elif char < " ":
            out.append(f"\\u{ord(char):04x}")
        else:
            out.append(char)
    return "".join(out)


def _segment(name: str) -> str:
    """Return ``['name']`` for a member name."""
    return f"['{_escape(name)}']"


@functools.cache
def _alias_segments() -> dict[str, str]:
    """Map each field alias to its segment. Field aliases repeat, so build once.

    A name that only the input holds is never added, so no cache keeps a part
    of the input.
    """
    return {alias: _segment(alias) for alias in field_aliases()}


def normalized_path(segments: tuple[str | int, ...], root: str = "$") -> str:
    """Join ``segments`` after ``root``: ``['name']`` or ``[n]`` for each."""
    known = _alias_segments()
    return root + "".join(
        [
            f"[{part}]" if part.__class__ is int else known.get(part) or _segment(part)  # type: ignore[arg-type]
            for part in segments
        ]
    )


def _strip_labels(entry: dict[str, Any]) -> tuple[str | int, ...]:
    """Step 1 of design D2: drop each segment that is not a field alias."""
    loc = entry["loc"]
    aliases = field_aliases()
    if loc and entry["type"] in _MEMBER_TYPES:
        # The last segment is a member name; keep it, also when it is no alias.
        kept = [p for p in loc[:-1] if p.__class__ is int or p in aliases]
        kept.append(loc[-1])
        return tuple(kept)
    return tuple([p for p in loc if p.__class__ is int or p in aliases])


def _merge(
    group: dict[tuple[str | int, ...], dict[str, Any]],
    others: dict[tuple[str | int, ...], dict[str, Any]],
    path: tuple[str | int, ...],
    entry: dict[str, Any],
) -> None:
    """Add ``entry`` at a ``path`` that ``group`` already holds.

    A member entry (missing, unknown) is a fault of the object, and an entry of
    the value at the same path is a fault of the value, so the two stay apart
    (PRS-022): ``others`` holds the second kind. Of the entries of one fault the
    first one wins, but an entry of the content replaces a shape entry, because
    the union member that gave it accepted the shape.
    """
    kept = group[path]
    if (kept["type"] in _MEMBER_TYPES) is not (entry["type"] in _MEMBER_TYPES):
        group = others
        kept = group.setdefault(path, entry)
    if kept["type"] in _SHAPE_TYPES and entry["type"] not in _SHAPE_TYPES:
        group[path] = entry


def _faults(entries: list[Any]) -> list[tuple[tuple[str | int, ...], dict[str, Any]]]:
    """Steps 1 to 3 of design D2: ``(node path, entry)`` for each fault."""
    # One entry for each path after step 1, and a second one in ``others`` at a
    # path that has a member entry and a value entry. See `_merge`.
    faults: dict[tuple[str | int, ...], dict[str, Any]] = {}
    others: dict[tuple[str | int, ...], dict[str, Any]] = {}
    for entry in entries:
        path = _strip_labels(entry)
        if faults.setdefault(path, entry) is not entry:
            _merge(faults, others, path, entry)
    # A member that accepted the shape of the value makes the shape entry of
    # another member no fault of the value. Look for it only when a shape
    # entry exists.
    shapes = {
        path
        for group in (faults, others)
        for path, e in group.items()
        if e["type"] in _SHAPE_TYPES
    }
    contradicted: set[tuple[str | int, ...]] = set()
    if shapes:
        for path in faults:
            contradicted.update(
                path[:n] for n in range(len(path)) if path[:n] in shapes
            )
    located = []
    for path, first in faults.items():
        for entry in (first, others[path]) if others and path in others else (first,):
            if path in contradicted and entry["type"] in _SHAPE_TYPES:
                continue
            # Step 3: the failing node holds the member of such an entry.
            node = path[:-1] if entry["type"] in _MEMBER_TYPES else path
            located.append((node, entry))
    return located


def locate_faults(
    entries: list[Any], root: str = "$"
) -> list[tuple[str, dict[str, Any]]]:
    """Return one ``(location, entry)`` pair for each fault of one validation.

    ``entries`` are the Pydantic entries of one validation, in order. Each pair
    keeps one entry of its fault (the first one, or the first that does not
    state a shape), and ``location`` is the Normalized Path of the failing node
    under ``root``.
    """
    return [(normalized_path(node, root), entry) for node, entry in _faults(entries)]


def locate_entries(entries: list[Any], root: str = "$") -> list[dict[str, Any]]:
    """Return one entry for each fault, with ``location`` for ``loc`` and ``url``.

    The function consumes ``entries``: it edits each kept dict in place and
    empties the list, so a large error holds no second copy of its entries. The
    entry keeps its other keys (``type``, ``msg``, ``input``, ``ctx``), and
    ``location`` comes last.
    """
    located = []
    for node, entry in _faults(entries):
        entry.pop("loc", None)
        entry.pop("url", None)
        entry["location"] = normalized_path(node, root)
        located.append(entry)
    entries.clear()
    return located
