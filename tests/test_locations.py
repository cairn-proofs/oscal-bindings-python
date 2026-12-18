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

"""Tests for the Normalized Path location of a failure (issue #101).

The unit tests cover each step of the conversion of `v1/_locations.py`. The
scenario tests cover the capability `failure-locations` and the location rules
of PRS-021, PRS-022, and ELV-006 for the JSON parsers, the YAML parsers, and
`validate_element`.
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest
from support.spec_artifact import corpus_root

from oscal_bindings import (
    get_supported_element_types,
    parse_oscal,
    parse_oscal_yaml,
    validate_element,
)
from oscal_bindings.v1 import models
from oscal_bindings.v1._locations import (
    _alias_segments,
    field_aliases,
    locate_entries,
    locate_faults,
    normalized_path,
)
from oscal_bindings.v1.parser import OscalParseError

UUID = "f47ac10b-58cc-4372-a567-0e02b2c3d479"
METADATA = {
    "title": "T",
    "last-modified": "2026-01-01T00:00:00Z",
    "version": "1",
    "oscal-version": "1.2.3",
}


def _entry(kind: str, *loc: str | int, msg: str = "m") -> dict[str, Any]:
    return {"type": kind, "loc": loc, "msg": msg, "input": None, "url": "u"}


def _locations(entries: list[dict[str, Any]]) -> list[str]:
    return [location for location, _ in locate_faults(entries)]


def _catalog(**catalog: Any) -> dict[str, Any]:
    return {"catalog": {"uuid": UUID, "metadata": dict(METADATA), **catalog}}


def _parse_error(document: dict[str, Any] | str) -> OscalParseError:
    text = document if isinstance(document, str) else json.dumps(document)
    with pytest.raises(OscalParseError) as info:
        parse_oscal(text)
    return info.value


class TestConversionSteps:
    def test_labels_are_removed(self) -> None:
        entry = _entry("string_type", "CatalogDocument", "catalog", "controls", 0, "id")
        assert _locations([entry]) == ["$['catalog']['controls'][0]['id']"]

    @pytest.mark.parametrize(
        "label", ["constrained-str", "enum[HashAlgorithm]", "list[Mapping]", "str"]
    )
    def test_each_kind_of_label_is_removed(self, label: str) -> None:
        entry = _entry("enum", "catalog", label, "metadata")
        assert _locations([entry]) == ["$['catalog']['metadata']"]

    def test_the_last_segment_of_a_member_entry_is_kept_then_removed(self) -> None:
        # `Metadata` is a class name, not an alias, but it names a member here.
        entry = _entry("extra_forbidden", "CatalogDocument", "catalog", "Metadata")
        assert _locations([entry]) == ["$['catalog']"]

    @pytest.mark.parametrize("kind", ["missing", "extra_forbidden", "invalid_key"])
    def test_a_member_entry_gets_the_path_of_its_parent(self, kind: str) -> None:
        entry = _entry(kind, "catalog", "metadata", "title")
        assert _locations([entry]) == ["$['catalog']['metadata']"]

    def test_a_member_entry_at_the_root_is_at_the_root(self) -> None:
        assert _locations([_entry("extra_forbidden", "profile")]) == ["$"]

    def test_entries_with_one_path_are_one_fault(self) -> None:
        entries = [
            _entry("string_type", "catalog", "ParameterWithSelect", "id"),
            _entry("string_type", "catalog", "ParameterWithValues", "id"),
        ]
        faults = locate_faults(entries)
        assert [(loc, e) for loc, e in faults] == [("$['catalog']['id']", entries[0])]

    def test_a_member_entry_and_a_value_entry_at_one_path_are_two_faults(
        self,
    ) -> None:
        entries = [
            _entry("extra_forbidden", "catalog", "A", "groups"),
            _entry("list_type", "catalog", "B", "groups"),
        ]
        assert _locations(entries) == ["$['catalog']", "$['catalog']['groups']"]

    def test_an_entry_of_the_content_wins_over_a_shape_entry(self) -> None:
        entries = [_entry("model_type", "A"), _entry("too_short", "list[Mapping]")]
        assert locate_faults(entries) == [("$", entries[1])]

    def test_two_missing_members_of_one_object_are_two_faults(self) -> None:
        entries = [
            _entry("missing", "catalog", "uuid"),
            _entry("missing", "catalog", "metadata"),
        ]
        assert _locations(entries) == ["$['catalog']", "$['catalog']"]

    def test_the_shape_entry_of_a_contradicted_member_is_dropped(self) -> None:
        entries = [
            _entry("model_type", "catalog", "A", "metadata"),
            _entry("extra_forbidden", "catalog", "B", "metadata", "y"),
        ]
        assert _locations(entries) == ["$['catalog']['metadata']"]
        # The surviving entry is the one of the member below the node.
        assert locate_faults(entries)[0][1] is entries[1]

    def test_a_shape_entry_with_nothing_below_it_stays(self) -> None:
        entries = [
            _entry("model_type", "catalog", "A", "metadata"),
            _entry("model_type", "catalog", "B", "metadata"),
        ]
        assert _locations(entries) == ["$['catalog']['metadata']"]

    def test_the_empty_location_is_the_root(self) -> None:
        assert _locations([_entry("oscal_document_type")]) == ["$"]

    def test_integer_and_string_segments(self) -> None:
        assert normalized_path(("a", 3, "b")) == "$['a'][3]['b']"
        assert normalized_path((0, "a"), root="$[0]") == "$[0][0]['a']"

    @pytest.mark.parametrize(
        ("name", "escaped"),
        [
            ("a'b", "a\\'b"),
            ("a\\b", "a\\\\b"),
            ("\b\f\n\r\t", "\\b\\f\\n\\r\\t"),
            ("\x00\x1f", "\\u0000\\u001f"),
            ("\u00e9\U0001f600", "\u00e9\U0001f600"),
        ],
    )
    def test_names_are_escaped(self, name: str, escaped: str) -> None:
        assert normalized_path((name,)) == f"$['{escaped}']"

    def test_locate_entries_replaces_loc_and_url(self) -> None:
        (entry,) = locate_entries([_entry("string_type", "catalog", "uuid")])
        assert list(entry) == ["type", "msg", "input", "location"]
        assert entry["location"] == "$['catalog']['uuid']"

    def test_a_name_of_the_input_is_not_cached(self) -> None:
        name = "no-such-alias"
        assert normalized_path((name,)) == f"$['{name}']"
        assert name not in _alias_segments()

    def test_locate_entries_consumes_its_list(self) -> None:
        entries = [_entry("string_type", "catalog", "uuid")]
        kept = locate_entries(entries)
        assert entries == []
        assert [e["location"] for e in kept] == ["$['catalog']['uuid']"]


class TestAliases:
    def test_no_alias_needs_an_escape(self) -> None:
        bad = [a for a in field_aliases() if re.search(r"['\\\x00-\x1f]", a)]
        assert bad == []

    def test_no_alias_equals_a_label_of_pydantic(self) -> None:
        classes = {name for name, v in vars(models).items() if isinstance(v, type)}
        bad = [
            a
            for a in field_aliases()
            if a in classes
            or a in {"str", "constrained-str"}
            or a.startswith(("enum[", "list["))
        ]
        assert bad == []


def _resolve(document: Any, location: str) -> bool:
    """Tell whether ``location`` names a node that exists in ``document``."""
    node = document
    for name, index in re.findall(r"\['((?:[^'\\]|\\.)*)'\]|\[(\d+)\]", location):
        if index:
            if not (isinstance(node, list) and int(index) < len(node)):
                return False
            node = node[int(index)]
        else:
            key = name.replace("\\'", "'")
            if not (isinstance(node, dict) and key in node):
                return False
            node = node[key]
    return True


class TestCorpus:
    def test_each_invalid_corpus_document_has_only_names_of_the_input(self) -> None:
        checked = 0
        for path in sorted((corpus_root() / "documents" / "invalid").glob("*.json")):
            try:
                text = path.read_text("utf-8")
                document = json.loads(text)
            except ValueError:
                continue
            try:
                parse_oscal(text)
            except OscalParseError as error:
                for entry in error.errors:
                    if not entry["location"].startswith("$["):
                        continue
                    assert _resolve(document, entry["location"]), (path.name, entry)
                    checked += 1
        assert checked > 20


class TestGuardInputs:
    """Inputs that the corpus does not hold (design D2, verification 3)."""

    @pytest.mark.spec("PRS-021.01", "PRS-021.02")
    def test_an_open_enum_fault_is_one_entry_at_the_value(self) -> None:
        resource = {
            "uuid": UUID,
            "rlinks": [
                {
                    "href": "https://example.com/a",
                    "hashes": [{"algorithm": 123, "value": "abc"}],
                }
            ],
        }
        error = _parse_error(_catalog(**{"back-matter": {"resources": [resource]}}))
        (entry,) = error.errors
        assert entry["location"] == (
            "$['catalog']['back-matter']['resources'][0]['rlinks'][0]"
            "['hashes'][0]['algorithm']"
        )

    def test_a_list_element_is_one_entry_at_the_item(self) -> None:
        path = corpus_root() / "elements" / "mapping-collection-mappings-list.json"
        mappings = json.loads(path.read_text("utf-8"))
        del mappings[1]["source-resource"]
        result = validate_element(mappings, "mapping-collection-mappings")
        assert result.errors is not None
        assert [e.location for e in result.errors] == ["$[0][1]"]

    @pytest.mark.spec("PRS-022.01")
    def test_a_fault_of_a_value_stays_beside_an_unknown_member(self) -> None:
        # The group holds both distinguishing properties, so the entries of
        # both branches stay.
        group = {"title": "g", "controls": 5, "groups": 5}
        error = _parse_error(_catalog(groups=[group]))
        at = "$['catalog']['groups'][0]"
        assert sorted((e["type"], e["location"]) for e in error.errors) == [
            ("extra_forbidden", at),
            ("extra_forbidden", at),
            ("list_type", f"{at}['controls']"),
            ("list_type", f"{at}['groups']"),
        ]

    def test_an_empty_list_element_reports_its_length(self) -> None:
        result = validate_element([], "mapping-collection-mappings")
        assert result.errors is not None
        (failure,) = result.errors
        assert failure.location == "$[0]"
        assert "at least 1 item" in failure.message

    def test_a_key_that_is_not_a_string_is_at_its_object(self) -> None:
        result = validate_element({"href": "#a", 1: "x"}, "link")
        assert result.errors is not None
        assert [e.location for e in result.errors] == ["$[0]"]

    def test_a_value_that_fails_three_members_is_one_entry(self) -> None:
        task = {"uuid": UUID, "type": "action", "title": "t", "timing": 5}
        result = validate_element(task, "task")
        assert result.errors is not None
        assert [e.location for e in result.errors] == ["$[0]['timing']"]

    def test_an_unknown_member_named_like_a_class_is_at_its_object(self) -> None:
        error = _parse_error(_catalog(Metadata={}))
        (entry,) = error.errors
        assert (entry["type"], entry["location"]) == ("extra_forbidden", "$['catalog']")

    def test_a_control_selection_with_no_include_all_gives_two_entries(self) -> None:
        profile = {
            "profile": {
                "uuid": UUID,
                "metadata": dict(METADATA),
                "imports": [{"href": "https://example.com/c.json"}],
            }
        }
        error = _parse_error(profile)
        locations = [e["location"] for e in error.errors]
        assert locations == ["$['profile']['imports'][0]"] * 2


def _nodes(
    value: Any, prefix: tuple[str | int, ...] = ()
) -> list[tuple[str | int, ...]]:
    found = [prefix]
    if isinstance(value, dict):
        for key, item in value.items():
            found += _nodes(item, (*prefix, key))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            found += _nodes(item, (*prefix, index))
    return found


def _set(document: Any, path: tuple[str | int, ...], value: Any) -> Any:
    if not path:
        return value
    node = document
    for part in path[:-1]:
        node = node[part]
    node[path[-1]] = value
    return document


class TestMutationSweep:
    """Mutations of the valid corpus documents (design D2, verification)."""

    @staticmethod
    def _documents() -> list[dict[str, Any]]:
        paths = sorted((corpus_root() / "documents" / "valid").glob("*.json"))
        return [
            json.loads(p.read_text("utf-8")) for p in paths if p.stat().st_size < 60_000
        ]

    def test_a_number_in_place_of_a_node_gives_one_entry_at_the_node(self) -> None:
        mutations = 0
        for document in self._documents():
            for path in _nodes(document):
                if not path:
                    continue
                mutated = _set(json.loads(json.dumps(document)), path, 5)
                try:
                    parse_oscal(json.dumps(mutated))
                except OscalParseError as error:
                    # A number that violates a union may fail at the object
                    # that holds it; the sweep needs one entry at the node.
                    (entry,) = error.errors
                    assert entry["location"] == normalized_path(path), path
                    mutations += 1
        assert mutations > 500

    def test_an_unknown_member_gives_one_entry_at_the_object(self) -> None:
        for document in self._documents():
            for path in _nodes(document):
                node = document
                for part in path:
                    node = node[part]
                if not isinstance(node, dict):
                    continue
                mutated = json.loads(json.dumps(document))
                target = mutated
                for part in path:
                    target = target[part]
                target["zzz"] = 1
                with pytest.raises(OscalParseError) as info:
                    parse_oscal(json.dumps(mutated))
                (entry,) = info.value.errors
                assert entry["location"] == normalized_path(path), path
                assert _resolve(mutated, entry["location"])

    @pytest.mark.parametrize("element_type", get_supported_element_types())
    def test_each_element_type_gives_one_failure_for_a_number(
        self, element_type: str
    ) -> None:
        result = validate_element(5, element_type)
        assert result.valid is False
        assert result.errors is not None
        assert [e.location for e in result.errors] == ["$[0]"]


class TestScenarios:
    @pytest.mark.spec("PRS-021.01")
    def test_a_value_that_the_schema_rejects(self) -> None:
        document = _catalog()
        document["catalog"]["metadata"]["last-modified"] = "2026-01-01T00:00:00z"
        (entry,) = _parse_error(document).errors
        assert entry["location"] == "$['catalog']['metadata']['last-modified']"

    @pytest.mark.spec("PRS-021.02")
    def test_an_entry_has_no_pydantic_location(self) -> None:
        document = _catalog()
        del document["catalog"]["metadata"]
        (entry,) = _parse_error(document).errors
        assert "loc" not in entry
        assert "url" not in entry
        assert entry["location"] == "$['catalog']"

    @pytest.mark.spec("PRS-021.03")
    def test_a_yaml_input(self) -> None:
        text = (
            "catalog:\n  uuid: not-a-uuid\n  metadata:\n    title: T\n"
            "    last-modified: '2026-01-01T00:00:00Z'\n    version: '1'\n"
            "    oscal-version: 1.2.3\n"
        )
        with pytest.raises(OscalParseError) as info:
            parse_oscal_yaml(text)
        (entry,) = info.value.errors
        assert entry["location"] == "$['catalog']['uuid']"
        assert "loc" not in entry

    def test_a_yaml_key_that_needs_an_escape(self) -> None:
        text = "catalog:\n  uuid: " + UUID + '\n  "a\'b": 1\n  "a\'b": 2\n'
        with pytest.raises(OscalParseError) as info:
            parse_oscal_yaml(text)
        (entry,) = info.value.errors
        assert entry["type"] == "yaml_duplicate_key"
        assert entry["location"] == "$['catalog']['a\\'b']"

    @pytest.mark.spec("ELV-006.01")
    def test_an_element_value_that_the_schema_rejects(self) -> None:
        result = validate_element({"how-many": "seven"}, "parameter-selection")
        assert result.errors is not None
        assert [e.location for e in result.errors] == ["$[0]['how-many']"]

    @pytest.mark.spec("ELV-006.02")
    def test_an_element_that_is_not_an_object(self) -> None:
        result = validate_element(5, "observation")
        assert result.errors is not None
        assert [e.location for e in result.errors] == ["$[0]"]

    def test_a_failure_has_no_path(self) -> None:
        result = validate_element({"uuid": UUID}, "observation")
        assert result.errors
        assert not hasattr(result.errors[0], "path")
