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

"""Small OSCAL profiles and catalogs for the tests of profile resolution.

A document here is a JSON-shaped ``dict`` with alias keys. ``resolve`` parses a
profile with ``parse_oscal``, resolves it against a table of documents, and
gives the resolved catalog as a ``dict``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import oscal_bindings as ob

BASE = "https://example.org/p/profile.json"
TIMESTAMP = "2026-01-02T00:00:00Z"
PROFILE_UUID = "00000000-0000-4000-8000-000000000001"
CATALOG_UUID = "00000000-0000-4000-8000-000000000002"
KEEP = {"name": "keep", "value": "always"}


def metadata(title: str, oscal_version: str = "1.2.3", **extra: Any) -> dict[str, Any]:
    """Give the required members of a metadata object."""
    return {
        "title": title,
        "last-modified": "2024-01-02T03:04:05Z",
        "version": "1",
        "oscal-version": oscal_version,
        **extra,
    }


def control(
    control_id: str, *controls: dict[str, Any], **members: Any
) -> dict[str, Any]:
    """Give a control with its title and some members."""
    item: dict[str, Any] = {"id": control_id, "title": control_id.upper(), **members}
    if controls:
        item["controls"] = list(controls)
    return item


def group(group_id: str, **members: Any) -> dict[str, Any]:
    """Give a group. Pass `controls` or `groups` as a member."""
    return {"id": group_id, "title": group_id.upper(), **members}


def catalog(
    title: str = "catalog", oscal_version: str = "1.2.3", **members: Any
) -> dict[str, Any]:
    """Give a catalog document. Pass `controls`, `groups`, or `params`."""
    return {
        "catalog": {
            "uuid": CATALOG_UUID,
            "metadata": metadata(title, oscal_version, **members.pop("meta", {})),
            **members,
        }
    }


def profile(
    *imports: dict[str, Any],
    oscal_version: str = "1.2.3",
    profile_uuid: str = PROFILE_UUID,
    **members: Any,
) -> dict[str, Any]:
    """Give a profile document. Pass `merge`, `modify`, or `back-matter` as members."""
    return {
        "profile": {
            "uuid": profile_uuid,
            "metadata": metadata("profile", oscal_version),
            "imports": list(imports),
            **members,
        }
    }


def include_all(
    href: str = "https://example.org/c.json", **members: Any
) -> dict[str, Any]:
    """Give an import of `href` with `include-all`."""
    return {"href": href, "include-all": {}, **members}


def include(
    *ids: str, href: str = "https://example.org/c.json", **members: Any
) -> dict[str, Any]:
    """Give an import of `href` that includes the controls with `ids`."""
    return {"href": href, "include-controls": [{"with-ids": list(ids)}], **members}


def encode(document: dict[str, Any]) -> bytes:
    """Write a document as JSON bytes."""
    return json.dumps(document).encode()


@dataclass
class Recorder:
    """A resolver over a table of documents, with the URIs that it received."""

    table: dict[str, bytes] = field(default_factory=dict)
    retrieval: dict[str, str] = field(default_factory=dict)
    requests: list[str] = field(default_factory=list)

    def add(self, uri: str, document: dict[str, Any]) -> Recorder:
        """Add a document to the table."""
        self.table[uri] = encode(document)
        return self

    def __call__(self, uri: str) -> tuple[bytes, str]:
        """Give the bytes of `uri`, or raise `FileNotFoundError`."""
        self.requests.append(uri)
        if uri not in self.table:
            raise FileNotFoundError(uri)
        return self.table[uri], self.retrieval.get(uri, uri)


def recorder(**documents: dict[str, Any]) -> Recorder:
    """Build a resolver that maps `https://example.org/<name>.json` to a document."""
    found = Recorder()
    for name, document in documents.items():
        found.add(f"https://example.org/{name}.json", document)
    return found


def resolve_model(
    document: dict[str, Any],
    resolver: Recorder,
    base_uri: str | None = BASE,
    timestamp: str = TIMESTAMP,
    *,
    parsed: bool = True,
) -> ob.Catalog:
    """Resolve a profile document and give the `Catalog` model.

    With ``parsed=False`` the profile goes to `OscalDocument.model_validate`
    instead of the parse operation. That reaches the PRR-041 checks for a
    profile whose declared major version differs from the active release,
    which `parse_oscal` rejects first.
    """
    parsed_document = (
        ob.parse_oscal(json.dumps(document))
        if parsed
        else ob.OscalDocument.model_validate(document)
    )
    return ob.resolve_profile(parsed_document, base_uri, resolver, timestamp)


def resolve(
    document: dict[str, Any],
    resolver: Recorder,
    base_uri: str | None = BASE,
    timestamp: str = TIMESTAMP,
    *,
    parsed: bool = True,
) -> dict[str, Any]:
    """Resolve a profile document and give the catalog as a `dict`."""
    result = resolve_model(document, resolver, base_uri, timestamp, parsed=parsed)
    value: dict[str, Any] = json.loads(result.model_dump_json())
    return value


def ids(items: list[dict[str, Any]] | None) -> list[str]:
    """List the `id` of each object."""
    return [item["id"] for item in items or []]
