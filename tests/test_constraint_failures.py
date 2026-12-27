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

"""Tests for the fields of a constraint failure (#102).

The scenarios are those of the change spec `constraint-failure-fields`: a
constraint failure entry of a parse error holds the `id` of its manifest entry,
the entry `type`, the `location`, a `msg` that names the `id`, and an `input`.
The corpus cases check the `id` and the `location` of each failure of the
manifest (`tests/test_conformance.py`).
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import pytest
from support import corpus
from support.corpus import NIST_CORPUS, load_corpus_docs
from support.schema_parse import parse_schema_only
from support.scripts import load_script
from support.spec_artifact import corpus_root

import oscal_bindings as ob
from oscal_bindings import (
    OscalParseError,
    parse_oscal,
    parse_oscal_yaml,
    validate_oscal,
)
from oscal_bindings.v1 import _constraints
from oscal_bindings.v1.extensions.validate_element import ValidationError

if TYPE_CHECKING:
    from pathlib import Path

UUID = "5b4b3cd8-f1ee-4aae-93c7-8d3f6d5f0f3a"
HASH_ID = "oscal-check-hash-length-SHA2-3-256"
#: The test reads the small documents only: the evaluation of a large one takes
#: seconds under coverage, and each document that fails the manifest is small.
MAX_DOCUMENT_BYTES = 300_000


def control(control_id: str, **extra: Any) -> dict[str, Any]:
    """A control that meets the manifest: it has a statement part."""
    return {
        "id": control_id,
        "title": control_id,
        "parts": [{"name": "statement"}],
        **extra,
    }


def catalog(*controls: dict[str, Any], **body: Any) -> dict[str, Any]:
    return {
        "catalog": {
            "uuid": UUID,
            "metadata": {
                "title": "T",
                "last-modified": "2024-01-02T03:04:05Z",
                "version": "1",
                "oscal-version": "1.2.3",
            },
            "controls": list(controls) or [control("c1")],
            **body,
        }
    }


def parse_error(document: dict[str, Any]) -> OscalParseError:
    with pytest.raises(OscalParseError) as info:
        parse_oscal(json.dumps(document))
    return info.value


def bogus_property(control_id: str = "c1") -> dict[str, Any]:
    return control(control_id, props=[{"name": "bogus", "value": "v"}])


def by_id(error: OscalParseError, entry_id: str) -> list[dict[str, Any]]:
    return [e for e in error.errors if e.get("id") == entry_id]


# --- The entry ---


def test_a_property_name_that_the_manifest_rejects() -> None:
    error = parse_error(catalog(bogus_property()))
    (entry,) = by_id(error, "oscal-control-prop-name")
    assert entry["type"] == "constraint_failure"
    assert entry["location"] == "$['catalog']['controls'][0]['props'][0]['name']"
    assert entry["input"] == "bogus"
    assert set(entry) == {"type", "location", "msg", "input", "id"}
    assert list(entry) == ["type", "location", "msg", "input", "id"]


def test_the_message_names_the_id() -> None:
    error = parse_error(catalog(bogus_property()))
    assert error.errors
    for entry in error.errors:
        assert entry["id"] in entry["msg"]


def test_a_yaml_input_gives_the_same_entry() -> None:
    import yaml

    text = yaml.safe_dump(catalog(bogus_property()))
    with pytest.raises(OscalParseError) as info:
        parse_oscal_yaml(text)
    assert info.value.errors == parse_error(catalog(bogus_property())).errors


def test_typed_parsers_and_the_facade_give_the_same_entry() -> None:
    text = json.dumps(catalog(bogus_property()))
    expected = parse_error(catalog(bogus_property())).errors
    for parse in (ob.parse_catalog, ob.OscalDoc.from_json):
        with pytest.raises(OscalParseError) as info:
            parse(text)
        assert info.value.errors == expected


def test_a_schema_failure_has_no_id() -> None:
    document = catalog(bogus_property())
    del document["catalog"]["metadata"]
    error = parse_error(document)
    assert error.errors
    assert all("id" not in entry for entry in error.errors)
    assert all(entry["type"] != "constraint_failure" for entry in error.errors)


@pytest.mark.spec("PRS-015.02")
def test_a_document_that_fails_the_schema_gives_schema_entries_only() -> None:
    document = catalog(bogus_property(), unknown_member=1)
    error = parse_error(document)
    assert error.errors
    assert {e["type"] for e in error.errors} == {"extra_forbidden"}
    assert error.limit is None


def test_a_limit_gives_no_constraint_entry() -> None:
    depth = "[" * 300 + "]" * 300
    with pytest.raises(OscalParseError) as info:
        parse_oscal('{"catalog": {"x": ' + depth + "}}")
    assert info.value.limit == "json_depth"
    assert [e["type"] for e in info.value.errors] == ["json_depth_limit"]


def test_the_message_gives_the_number_of_entries() -> None:
    hashes = [
        {"algorithm": "SHA-256", "value": "a" * 63},
        {"algorithm": "SHA-512", "value": "a" * 127},
    ]
    resource = {
        "uuid": UUID,
        "rlinks": [{"href": "https://example.com/a", "hashes": hashes}],
    }
    error = parse_error(catalog(**{"back-matter": {"resources": [resource]}}))
    assert len(error.errors) == 2
    assert str(error) == "Failed to parse OSCAL document: 2 validation error(s)"


def test_the_input_of_a_scalar_node_is_its_value() -> None:
    error = parse_error(catalog(bogus_property()))
    assert {e["input"] for e in by_id(error, "oscal-control-prop-name")} == {"bogus"}


def test_the_input_of_an_object_node_is_the_omitted_marker() -> None:
    path = corpus_root() / "documents/invalid/constraints"
    text = (path / "oscal-activity-type-cardinality.json").read_text("utf-8")
    with pytest.raises(OscalParseError) as info:
        parse_oscal(text)
    (entry,) = by_id(info.value, "oscal-activity-type-cardinality")
    assert entry["location"].endswith("['activities'][0]")
    assert entry["input"] is OscalParseError.OMITTED_INPUT
    assert json.dumps(info.value.errors, default=repr)


def test_the_entries_are_in_the_order_of_their_locations() -> None:
    controls = [control(f"c{i}") for i in range(11)]
    controls[10] = bogus_property("c10")
    controls[2] = bogus_property("c2")
    error = parse_error(catalog(*controls))
    locations = [e["location"] for e in error.errors]
    assert locations[0].startswith("$['catalog']['controls'][2]")
    assert locations[-1].startswith("$['catalog']['controls'][10]")
    indexes = [int(loc.split("[")[3].rstrip("]")) for loc in locations]
    assert indexes == sorted(indexes)


def test_two_entries_for_one_location_follow_the_order_of_the_manifest() -> None:
    nested = control("c2", parts=[{"name": "statement"}, {"name": "bogus"}])
    error = parse_error(catalog(control("c1", controls=[nested])))
    path = "$['catalog']['controls'][0]['controls'][0]['parts'][1]['name']"
    pairs = [(e["id"], e["location"]) for e in error.errors]
    assert pairs == [
        ("oscal-control-part-name", path),
        ("oscal-control-statement-part-name", path),
    ]
    positions = [
        next(e.position for e in _constraints.load_manifest().entries if e.id == i)
        for i, _ in pairs
    ]
    assert positions == sorted(positions)


# --- The validity check ---


@pytest.mark.spec("PRS-015.03")
def test_the_validity_check_returns_false_for_a_constraint_failure() -> None:
    text = json.dumps(catalog(bogus_property()))
    assert validate_oscal(text) is False
    assert validate_oscal(text.encode()) is False
    assert validate_oscal(json.dumps(catalog())) is True


# --- The data of the package ---


def test_a_wheel_with_no_spec_artifact_reports_the_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The manifest comes from the package data: no cache, no network."""
    pin = load_script("spec_artifact")

    def no_network(_url: str, **_kwargs: object) -> bytes:
        msg = "the package must make no network request"
        raise AssertionError(msg)

    monkeypatch.setattr(corpus, "_http_get", no_network)
    monkeypatch.setattr(pin, "CACHE_ROOT", tmp_path / "missing-cache")
    _constraints.load_manifest.cache_clear()
    try:
        error = parse_error(catalog(bogus_property()))
    finally:
        _constraints.load_manifest.cache_clear()
    assert by_id(error, "oscal-control-prop-name")
    assert not (tmp_path / "missing-cache").exists()


# --- The documents of the NIST corpus ---


def test_a_corpus_document_that_fails_the_manifest_has_constraint_entries_only() -> (
    None
):
    """The SP 800-53 rev4 content has names and references that the manifest rejects."""
    failing = []
    for doc in load_corpus_docs(NIST_CORPUS):
        if len(doc.raw_bytes) > MAX_DOCUMENT_BYTES:
            continue
        parse_schema_only(doc.raw_bytes)
        if validate_oscal(doc.raw_bytes):
            continue
        with pytest.raises(OscalParseError) as info:
            parse_oscal(doc.raw_bytes)
        assert info.value.errors, doc.rel_path
        assert {e["type"] for e in info.value.errors} == {"constraint_failure"}, (
            doc.rel_path
        )
        failing.append(doc.rel_path)
    assert failing, "the pinned NIST corpus holds no document that fails the manifest"
    assert any("rev4" in path for path in failing)


# --- Elements ---


def element_ids(result: Any) -> list[tuple[str | None, str]]:
    return [(e.id, e.location) for e in result.errors or []]


def test_a_hash_with_the_wrong_length_fails_with_the_id_of_its_entry() -> None:
    result = ob.validate_element({"algorithm": "SHA-256", "value": "a" * 63}, "hash")
    assert result.valid is False
    assert element_ids(result) == [(HASH_ID, "$[0]['value']")]
    (error,) = result.errors or []
    assert HASH_ID in error.message
    ok = ob.validate_element({"algorithm": "SHA-256", "value": "a" * 64}, "hash")
    assert ok.valid is True
    assert ok.errors is None


def test_a_failure_of_the_schema_has_no_id() -> None:
    selection = {"how-many": "seven"}
    result = ob.validate_element(selection, "parameter-selection")
    assert result.valid is False
    assert result.errors
    assert [e.id for e in result.errors] == [None] * len(result.errors)


def test_an_element_that_fails_the_schema_lists_no_constraint_failure() -> None:
    result = ob.validate_element({"algorithm": 5, "value": "a" * 63}, "hash")
    assert result.valid is False
    assert result.errors
    assert all(e.id is None for e in result.errors)


def test_the_id_defaults_to_none_for_an_existing_construction() -> None:
    error = ValidationError("$[0]", "message")
    assert error.id is None
    assert ValidationError("$[0]", "message", id="x").id == "x"


def test_a_failure_in_an_item_of_a_list_has_the_index_of_the_item() -> None:
    path = corpus_root() / "elements/mapping-collection-mappings-list.json"
    items = json.loads(path.read_text("utf-8"))
    assert len(items) == 2
    result = ob.validate_element(items, "mapping-collection-mappings")
    assert result.valid is False
    assert element_ids(result) == [
        ("oscal-metadata-prop-name-values", "$[0][1]['props'][0]['name']")
    ]
    # One item has the same failure at `$[0]`, the location of the item.
    single = ob.validate_element(items[1], "mapping-collection-mappings")
    assert element_ids(single) == [
        ("oscal-metadata-prop-name-values", "$[0]['props'][0]['name']")
    ]
    assert ob.validate_element(items[:1], "mapping-collection-mappings").valid is True


def test_an_index_entry_is_not_applied_to_an_element() -> None:
    """CNS-018: a reference in an element names a party that the element lacks."""
    party = "11111111-1111-4111-8111-111111111111"
    element = {"role-id": "r", "party-uuids": [party]}
    assert ob.validate_element(element, "responsible-party").valid is True


def test_each_element_type_of_the_manifest_is_a_supported_element_type() -> None:
    types = {
        name
        for entry in _constraints.load_manifest().entries
        for name in entry.element_context
    }
    assert types
    assert types <= set(ob.get_supported_element_types())


# --- Builders ---


def test_a_hash_builder_reports_each_constraint_failure() -> None:
    with pytest.raises(ob.OscalBuilderError) as info:
        ob.make_hash("a" * 63)
    (entry,) = info.value.errors
    assert entry["type"] == "constraint_failure"
    assert entry["id"] == HASH_ID
    assert entry["loc"] == ("value",)
    assert entry["input"] == "a" * 63
    assert HASH_ID in entry["msg"]
    assert str(info.value) == "Invalid Hash: 1 validation error"
    assert info.value.__cause__ is None
    assert isinstance(info.value, ValueError)
    assert not isinstance(info.value, OscalParseError)


def test_a_builder_failure_in_a_nested_hash_has_the_path_of_the_hash() -> None:
    bad = ob.v1.models.Hash.model_construct(algorithm="SHA-256", value="a" * 63)
    with pytest.raises(ob.OscalBuilderError) as info:
        ob.make_rlink("https://example.com/a", hashes=[bad])
    (entry,) = [e for e in info.value.errors if e["id"] == HASH_ID]
    assert entry["loc"] == ("hashes", 0, "value")


def test_a_resource_with_two_rlinks_of_one_target_is_rejected() -> None:
    rlink = ob.make_rlink("https://example.com/a")
    with pytest.raises(ob.OscalBuilderError) as info:
        ob.make_resource(rlinks=[rlink, rlink])
    entries = info.value.errors
    assert [e["type"] for e in entries] == ["constraint_failure"]
    assert entries[0]["id"] == "oscal-unique-resource-rlink-href"
    assert entries[0]["loc"][:2] == ("rlinks", 1)
    other = ob.make_rlink("https://example.com/a", media_type="text/plain")
    assert ob.make_resource(rlinks=[rlink, other])


def test_a_builder_failure_of_the_schema_keeps_the_pydantic_entries() -> None:
    with pytest.raises(ob.OscalBuilderError) as info:
        ob.make_hash("a" * 64, algorithm=" SHA-256")
    assert info.value.errors
    assert all("id" not in e for e in info.value.errors)
    assert info.value.__cause__ is not None


def test_another_major_version_gets_no_constraint_entry() -> None:
    """CNS-017: a document that fails the schema gets no constraint result."""
    document = catalog(bogus_property())
    document["catalog"]["metadata"]["oscal-version"] = "2.0.0"
    error = parse_error(document)

    assert [entry["type"] for entry in error.errors] == ["oscal_version_major"]
    assert all("id" not in entry for entry in error.errors)
    assert error.version == ob.OscalDeclaredVersion("2.0.0", "1.2.3")
    assert validate_oscal(json.dumps(document)) is False


def test_an_earlier_release_constraint_failure_has_version_property() -> None:
    """D4 item 1: a constraint failure keeps the version of another release."""
    document = catalog(bogus_property())
    document["catalog"]["metadata"]["oscal-version"] = "1.2.2"
    error = parse_error(document)

    assert error.errors
    assert all(entry["type"] == "constraint_failure" for entry in error.errors)
    assert any(
        entry["id"] == "oscal-metadata-prop-name-values" for entry in error.errors
    )
    assert error.version == ob.OscalDeclaredVersion("1.2.2", "1.2.3")
