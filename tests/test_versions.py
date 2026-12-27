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

"""Tests for the declared OSCAL version and its major number (PRS-025)."""

from __future__ import annotations

import json
from typing import Any

import pytest
from support.spec_artifact import OSCAL_RELEASE, ensure_spec_artifact

from oscal_bindings import v1
from oscal_bindings.v1 import _versions
from oscal_bindings.v1.parser import parse_oscal


def _catalog(
    oscal_version: str = "1.2.3", *, metadata_extra: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Give a minimal catalog with the requested metadata members."""
    metadata = {
        "title": "Test Catalog",
        "last-modified": "2026-01-01T00:00:00Z",
        "version": "1.0",
        "oscal-version": oscal_version,
        **(metadata_extra or {}),
    }
    return {
        "catalog": {
            "uuid": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
            "metadata": metadata,
        }
    }


@pytest.mark.spec("PRS-025.01")
@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("1.0.0-rc2", "1"),
        ("1.2", "1"),
        ("2", "2"),
        ("2.0.0-rc1", "2"),
        ("10.0.0", "10"),
        ("0.9.0", "0"),
        ("0002.0.0", "2"),
        ("000.9", "0"),
    ],
)
def test_major_number_uses_the_leading_ascii_digits(value: str, expected: str) -> None:
    """PRS-025.01: the six example values give their major digit strings."""
    assert _versions.major_digits(value) == expected


@pytest.mark.spec("PRS-025.01")
def test_major_number_of_5000_digits_does_not_call_int() -> None:
    """PRS-025.01: a major number longer than Python's int limit stays text."""
    digits = "9" * 5000
    assert _versions.major_digits(digits) == digits


@pytest.mark.spec("PRS-025.02")
def test_a_value_without_an_ascii_digit_has_no_major_number() -> None:
    """PRS-025.02: ASCII letters and non-ASCII digits give no major number."""
    assert _versions.major_digits("abc") is None
    assert _versions.major_digits("١.0.0") is None  # noqa: RUF001


@pytest.mark.spec("PRS-025.03")
def test_a_revision_does_not_supply_the_declared_version() -> None:
    """PRS-025.03: the metadata member wins over a revisions entry."""
    document = _catalog(
        metadata_extra={"revisions": [{"version": "2", "oscal-version": "2.0.0"}]}
    )
    text = json.dumps(document)
    parsed = parse_oscal(text)

    assert _versions.declared_in_document(parsed) == ("catalog", "1.2.3")
    assert _versions.declared_in_text(text) == ("catalog", "1.2.3")


def test_the_probe_finds_no_declared_version_for_an_ambiguous_shape() -> None:
    """The D1 probe rejects two root keys, a null body, and invalid members."""
    two_roots = json.dumps(
        {
            "catalog": {"metadata": {"oscal-version": "1.2.3"}},
            "profile": {"metadata": {"oscal-version": "1.2.3"}},
        }
    )
    assert _versions.declared_in_text(two_roots) is None
    assert _versions.declared_in_text('{"catalog": null}') is None
    assert _versions.declared_in_text('{"catalog": {"metadata": null}}') is None
    assert _versions.declared_in_text('{"catalog": {"metadata": "invalid"}}') is None
    assert (
        _versions.declared_in_text('{"catalog": {"metadata": {"oscal-version": 1}}}')
        is None
    )
    assert _versions.declared_in_text('["catalog"]') is None
    assert _versions.declared_in_text("{not json") is None


def test_active_release_is_read_at_call_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The one active release comes from the version package on each call."""
    monkeypatch.setattr(v1, "__oscal_schema_version__", "1.2.4")
    assert _versions.active_release() == "1.2.4"
    assert _versions.differs_in_major("1.9.0") is False
    assert _versions.differs_in_major("2.0.0") is True


def test_root_keys_are_the_manifest_body_fields() -> None:
    """The generated root keys equal the document body-field values of names.json."""
    artifact = ensure_spec_artifact()
    manifest = json.loads(
        (artifact / "manifest" / OSCAL_RELEASE / "names.json").read_text(
            encoding="utf-8"
        )
    )
    expected = {
        entry["body-field"]
        for entry in manifest["types"]
        if entry["kind"] == "document"
    }
    assert set(_versions._ROOT_KEYS) == expected  # noqa: SLF001
