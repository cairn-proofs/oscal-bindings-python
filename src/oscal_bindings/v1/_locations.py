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
_MEMBER_TYPES = frozenset({"missing", "extra_forbidden"})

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


@functools.lru_cache(maxsize=4096)
def _segment(name: str) -> str:
    """Return ``['name']`` for a member name. Field aliases repeat, so cache it."""
    return f"['{_escape(name)}']"


def normalized_path(segments: tuple[str | int, ...], root: str = "$") -> str:
    """Join ``segments`` after ``root``: ``['name']`` or ``[n]`` for each."""
    return root + "".join(
        [f"[{part}]" if part.__class__ is int else _segment(part) for part in segments]  # type: ignore[arg-type]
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


def _faults(entries: list[Any]) -> list[tuple[tuple[str | int, ...], dict[str, Any]]]:
    """Steps 1 to 3 of design D2: ``(node path, entry)`` for each fault."""
    # One entry for each path after step 1 (the first one wins).
    faults: dict[tuple[str | int, ...], dict[str, Any]] = {}
    for entry in entries:
        faults.setdefault(_strip_labels(entry), entry)
    # A member that accepted the shape of the value makes the shape entry of
    # another member no fault of the value. Look for it only when a shape
    # entry exists.
    shapes = {path for path, e in faults.items() if e["type"] in _SHAPE_TYPES}
    contradicted: set[tuple[str | int, ...]] = set()
    if shapes:
        for path in faults:
            contradicted.update(
                path[:n] for n in range(len(path)) if path[:n] in shapes
            )
    located = []
    for path, entry in faults.items():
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
    keeps the first entry of its fault, and ``location`` is the Normalized Path
    of the failing node under ``root``.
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
