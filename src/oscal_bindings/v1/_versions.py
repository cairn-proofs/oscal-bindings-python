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

"""The declared OSCAL version of a document and its major number (PRS-025).

The parsers and profile resolution share these functions. They read the active
release at call time, so a caller can select one active release without a second
implementation of the version rule.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any, Final

from pydantic import BaseModel, ConfigDict, Field, ValidationError, create_model

from oscal_bindings import v1
from oscal_bindings.v1.models import (
    AssessmentPlanDocument,
    AssessmentResultsDocument,
    CatalogDocument,
    ComponentDefinitionDocument,
    MappingCollectionDocument,
    PlanOfActionAndMilestonesDocument,
    ProfileDocument,
    SystemSecurityPlanDocument,
)

if TYPE_CHECKING:
    from oscal_bindings.v1.models import OscalDocument

#: The match of the major number: ASCII digits only, at the start of the value.
_LEADING_ASCII_DIGITS: Final = re.compile(r"[0-9]+")


class _MetadataProbe(BaseModel):
    """The one metadata member that the declared-version probe reads."""

    model_config = ConfigDict(extra="ignore")

    oscal_version: str | None = Field(default=None, alias="oscal-version")


class _BodyProbe(BaseModel):
    """The metadata member of one document body; other members are ignored."""

    model_config = ConfigDict(extra="ignore")

    metadata: _MetadataProbe | None = None


def _body_field(wrapper: type[BaseModel]) -> tuple[str, str]:
    """Return the Python field name and root key of one document wrapper.

    A wrapper has one body field beside its optional ``$schema`` field. The
    naming manifest names the root key as the alias when the Python name uses
    underscores. A wrapper with another shape breaks the generator invariant,
    so this raises `RuntimeError`.
    """
    body_fields = [
        (name, field)
        for name, field in wrapper.model_fields.items()
        if field.alias != "$schema"
    ]
    if len(body_fields) != 1:
        raise RuntimeError(f"{wrapper.__name__} does not have exactly one body field")
    name, field = body_fields[0]
    return name, field.alias or name


#: The eight generated wrapper classes, in the order of the document union.
_WRAPPER_MODELS: Final = (
    CatalogDocument,
    MappingCollectionDocument,
    ProfileDocument,
    ComponentDefinitionDocument,
    SystemSecurityPlanDocument,
    AssessmentPlanDocument,
    AssessmentResultsDocument,
    PlanOfActionAndMilestonesDocument,
)

#: The body field name and OSCAL root key of each wrapper. The names come from
#: the generated models, not from a second hand-written list.
_BODY_FIELDS: Final = {wrapper: _body_field(wrapper) for wrapper in _WRAPPER_MODELS}

#: The root key of each document type.
_ROOT_KEYS: Final = tuple(root_key for _, root_key in _BODY_FIELDS.values())

#: Python field name -> root key, for `declared_in_text`.
_ROOT_KEY_BY_FIELD: Final = dict(_BODY_FIELDS.values())


def _probe_model() -> type[BaseModel]:
    """Build the probe with one optional field for each generated root key."""
    fields: dict[str, Any] = {
        field_name: (
            _BodyProbe | None,
            Field(default=None, alias=root_key),
        )
        for field_name, root_key in _BODY_FIELDS.values()
    }
    return create_model(
        "_DocumentProbe",
        __config__=ConfigDict(extra="ignore"),
        **fields,
    )


_PROBE_MODEL: Final = _probe_model()


def active_release() -> str:
    """Return the active OSCAL release, read at call time (PRS-025)."""
    return v1.__oscal_schema_version__


def major_digits(value: str) -> str | None:
    """Return the leading ASCII digits of ``value`` as a canonical integer.

    Leading zeros are removed, and an all-zero prefix gives ``"0"``. A value
    that starts with no ASCII digit gives ``None``. The result stays a string:
    `int` raises `ValueError` above Python's digit limit, while a version value
    is untrusted text of any length. ``\\d`` is not used because it matches
    non-ASCII digits.
    """
    match = _LEADING_ASCII_DIGITS.match(value)
    if match is None:
        return None
    return match.group().lstrip("0") or "0"


def differs_in_major(value: str) -> bool:
    """Return whether ``value`` has a major number other than the active one.

    A value with no major number does not differ. Equal major numbers compare
    as equal after `major_digits` removes leading zeros.
    """
    major = major_digits(value)
    if major is None:
        return False
    return major != major_digits(active_release())


def _declared_from_body(root_key: str, body: object) -> tuple[str, str] | None:
    """Read ``metadata.oscal-version`` from one validated body, or give None."""
    metadata = getattr(body, "metadata", None)
    if metadata is None:
        return None
    declared = getattr(metadata, "oscal_version", None)
    if not isinstance(declared, str):
        return None
    return root_key, declared


def declared_in_document(doc: OscalDocument) -> tuple[str, str] | None:
    """Return the root key and declared version of a parsed document.

    The version is ``metadata.oscal-version`` when it is a string. A document
    with no body, no metadata, or a non-string version has no declared version.
    A ``revisions`` entry never supplies it (PRS-025).
    """
    body_root = doc.root
    present = [
        name
        for name in body_root.model_fields_set
        if name in _ROOT_KEY_BY_FIELD and hasattr(body_root, name)
    ]
    if len(present) != 1:
        return None
    field_name = present[0]
    return _declared_from_body(
        _ROOT_KEY_BY_FIELD[field_name], getattr(body_root, field_name)
    )


def declared_in_text(data: str | bytes) -> tuple[str, str] | None:
    """Return the root key and declared version of a JSON text.

    This probe is for input that failed full validation. It builds values only
    for the root key, the body metadata, and ``oscal-version``; all other
    members are ignored. It gives ``None`` for invalid JSON, more than one
    known root key, a null body, metadata of another type, or a non-string
    version. Each of these inputs has no declared version under PRS-025.
    """
    try:
        probe = _PROBE_MODEL.model_validate_json(data)
    except (ValidationError, ValueError):
        return None
    present = [name for name in probe.model_fields_set if name in _ROOT_KEY_BY_FIELD]
    if len(present) != 1:
        return None
    field_name = present[0]
    body = getattr(probe, field_name)
    if body is None:
        return None
    return _declared_from_body(_ROOT_KEY_BY_FIELD[field_name], body)
