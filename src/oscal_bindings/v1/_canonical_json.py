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

"""The canonical JSON form of a resolved catalog, and its `uuid` (PRR-026).

The canonical form is the one of `docs/canonical-json.md` of the spec artifact:
object members sorted by the UTF-16 code units of their keys, no whitespace,
the JSON string escapes of RFC 8785, and the datetime normalization of the
members that carry a datetime. The writer takes JSON-shaped Python values
(`dict`, `list`, `str`, `int`, `bool`, `None`). A catalog holds no float, so a
float raises `TypeError`.
"""

from __future__ import annotations

import json
import re
import uuid
from typing import Any

#: The namespace of PRR-026. It is the UUID version 5 of the URL
#: `https://oscalregistry.org/ns/oscal/resolved-catalog`. The binding does not
#: derive it.
NAMESPACE = uuid.UUID("97163b2a-fc30-5474-beff-01068438979c")

_DATETIME_KEYS = frozenset(
    {
        "collected",
        "date",
        "deadline",
        "end",
        "expires",
        "last-modified",
        "published",
        "start",
    }
)
_DATETIME = re.compile(
    r"^([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2})"
    r"(?:\.([0-9]+))?(Z|[+-][0-9]{2}:[0-9]{2})?\Z"
)
# An integer beyond this limit has no exact form as the double of RFC 8785.
_MAX_SAFE_INTEGER = 2**53


def _normalize_datetime(value: str) -> str:
    """Write a zero offset as `Z` and remove the trailing zeros of the fraction."""
    match = _DATETIME.match(value)
    if not match:
        return value
    base, fraction, offset = match.groups()
    fraction = (fraction or "").rstrip("0")
    if offset in {"+00:00", "-00:00"}:
        offset = "Z"
    return f"{base}{'.' + fraction if fraction else ''}{offset or ''}"


def _write(value: Any, key: str | None) -> str:
    """Write one JSON-shaped value. `key` is the member name that holds it."""
    if value is None or isinstance(value, bool):
        return json.dumps(value)
    if isinstance(value, int):
        if abs(value) > _MAX_SAFE_INTEGER:
            msg = f"integer {value!r} has no exact canonical form"
            raise TypeError(msg)
        return str(value)
    if isinstance(value, str):
        if key in _DATETIME_KEYS:
            value = _normalize_datetime(value)
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return "[" + ",".join(_write(item, None) for item in value) + "]"
    if isinstance(value, dict):
        # The UTF-16 big-endian bytes compare in the order of the UTF-16 code units.
        keys = sorted(value, key=lambda k: k.encode("utf-16-be"))
        members = (
            f"{json.dumps(k, ensure_ascii=False)}:{_write(value[k], k)}" for k in keys
        )
        return "{" + ",".join(members) + "}"
    msg = f"value of type {type(value).__name__} has no canonical JSON form"
    raise TypeError(msg)


def canonical_text(value: Any) -> str:
    """Return the canonical form of a JSON-shaped value, as text."""
    return _write(value, None)


def catalog_uuid(catalog: dict[str, Any]) -> str:
    """Return the `uuid` of a resolved catalog that has no `uuid` member (PRR-026)."""
    return str(uuid.uuid5(NAMESPACE, canonical_text(catalog)))
