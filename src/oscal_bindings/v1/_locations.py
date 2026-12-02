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


def _escape(name: str) -> str:
    """Escape a member name for a Normalized Path (RFC 9535, 2.7)."""
    out = []
    for char in name:
        if char in _ESCAPES:
            out.append(_ESCAPES[char])
        elif char < " ":
            out.append(f"\\u{ord(char):04x}")
        else:
            out.append(char)
    return "".join(out)


def normalized_path(segments: tuple[str | int, ...], root: str = "$") -> str:
    """Join ``segments`` after ``root``: ``['name']`` or ``[n]`` for each."""
    return root + "".join(
        f"[{part}]" if isinstance(part, int) else f"['{_escape(part)}']"
        for part in segments
    )


def _strip_labels(entry: dict[str, Any]) -> tuple[str | int, ...]:
    """Step 1 of design D2: drop each segment that is not a field alias."""
    loc: tuple[str | int, ...] = tuple(entry["loc"])
    aliases = field_aliases()
    last = len(loc) - 1
    keep_last = entry["type"] in _MEMBER_TYPES
    return tuple(
        part
        for index, part in enumerate(loc)
        if isinstance(part, int) or part in aliases or (keep_last and index == last)
    )


def locate_faults(
    entries: list[Any], root: str = "$"
) -> list[tuple[str, dict[str, Any]]]:
    """Return one ``(location, entry)`` pair for each fault of one validation.

    ``entries`` are the Pydantic entries of one validation, in order. Each pair
    keeps the first entry of its fault, and ``location`` is the Normalized Path
    of the failing node under ``root``.
    """
    # Step 1 and the first part of step 2: one entry for each path.
    faults: dict[tuple[str | int, ...], dict[str, Any]] = {}
    for entry in entries:
        faults.setdefault(_strip_labels(entry), entry)
    # Second part of step 2: a member that accepted the shape of the value
    # makes the shape entry of another member no fault of the value.
    below = {path[:n] for path in faults for n in range(len(path))}
    located = []
    for path, entry in faults.items():
        if entry["type"] in _SHAPE_TYPES and path in below:
            continue
        # Step 3: the failing node holds the member of such an entry.
        node = path[:-1] if entry["type"] in _MEMBER_TYPES else path
        located.append((normalized_path(node, root), entry))
    return located


def locate_entries(entries: list[Any], root: str = "$") -> list[dict[str, Any]]:
    """Return one entry for each fault, with ``location`` for ``loc`` and ``url``.

    The entry keeps its other keys (``type``, ``msg``, ``input``, ``ctx``).
    """
    return [
        {
            "type": entry["type"],
            "location": location,
            **{k: v for k, v in entry.items() if k not in ("type", "loc", "url")},
        }
        for location, entry in locate_faults(entries, root)
    ]
