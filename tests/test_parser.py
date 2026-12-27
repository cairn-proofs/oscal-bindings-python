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

"""Tests for OSCAL parsing, serialization, and validation utilities."""

import copy
import gc
import json
import os
import pickle  # nosec B403 - the test pickles its own error entries
import subprocess  # nosec B404 - the test runs this interpreter on its own script
import sys
import tempfile
import tracemalloc
import types
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel
from support.scripts import load_script
from support.spec_artifact import corpus_root, ensure_spec_artifact

from oscal_bindings import OscalDoc, parse_oscal_yaml, validate_element
from oscal_bindings.parser import (
    OscalDeclaredVersion,
    OscalDocument,
    OscalDocumentTypeMismatchError,
    OscalParseError,
    OscalReadError,
    parse_catalog,
    parse_component_definition,
    parse_oscal,
    parse_oscal_file,
    parse_profile,
    serialize_oscal,
    validate_oscal,
)
from oscal_bindings.v1 import _branches, models, parser
from oscal_bindings.v1._branches import branch_properties, select_branch_errors
from oscal_bindings.v1.extensions.yaml_io import DEPTH_LIMIT
from oscal_bindings.v1.parser import (
    JSON_DEPTH_LIMIT,
    JSON_DEPTH_LIMIT_MSG,
    JSON_DIGIT_LIMIT,
    JSON_DIGIT_LIMIT_MSG,
    _narrow_document,
    _reject_duplicate_keys,
)

# Minimal valid OSCAL catalog document
MINIMAL_CATALOG = json.dumps(
    {
        "catalog": {
            "uuid": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
            "metadata": {
                "title": "Test Catalog",
                "last-modified": "2026-01-01T00:00:00Z",
                "version": "1.0",
                "oscal-version": "1.2.1",
            },
        }
    }
)

# Minimal valid OSCAL profile document
MINIMAL_PROFILE = json.dumps(
    {
        "profile": {
            "uuid": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
            "metadata": {
                "title": "Test Profile",
                "last-modified": "2026-01-01T00:00:00Z",
                "version": "1.0",
                "oscal-version": "1.2.1",
            },
            "imports": [
                {
                    "href": "https://example.com/catalog.json",
                    "include-all": {},
                }
            ],
        }
    }
)

# Catalog with all optional fields populated
CATALOG_ALL_FIELDS = json.dumps(
    {
        "catalog": {
            "uuid": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
            "metadata": {
                "title": "Full Catalog",
                "last-modified": "2026-01-01T00:00:00Z",
                "version": "1.0",
                "oscal-version": "1.2.1",
            },
            "params": [{"id": "p1"}],
            "controls": [
                {
                    "id": "c1",
                    "title": "Control 1",
                    # A control needs a statement part, or a withdrawn status.
                    "parts": [{"name": "statement"}],
                }
            ],
            "groups": [{"id": "g1", "title": "Group 1"}],
        }
    }
)


class TestParseOscal:
    """Tests for the parse_oscal function."""

    def test_parse_valid_catalog(self):
        result = parse_oscal(MINIMAL_CATALOG)
        assert result is not None
        assert isinstance(result, OscalDocument)

    def test_parse_valid_profile(self):
        result = parse_oscal(MINIMAL_PROFILE)
        assert result is not None
        assert isinstance(result, OscalDocument)

    def test_parse_invalid_json(self):
        with pytest.raises(OscalParseError):
            parse_oscal("not valid json {{{")

    def test_parse_invalid_oscal(self):
        with pytest.raises(OscalParseError, match="validation error"):
            parse_oscal('{"invalid": "document"}')

    def test_parse_empty_object(self):
        with pytest.raises(OscalParseError):
            parse_oscal("{}")

    def test_parse_error_contains_details(self):
        with pytest.raises(OscalParseError) as exc_info:
            parse_oscal('{"catalog": {}}')
        assert exc_info.value.errors


class TestParseOscalBytes:
    """parse_oscal accepts bytes directly."""

    def test_parse_valid_catalog_bytes(self):
        result = parse_oscal(MINIMAL_CATALOG.encode("utf-8"))
        assert isinstance(result, OscalDocument)
        assert result.root.catalog.uuid == "f47ac10b-58cc-4372-a567-0e02b2c3d479"

    def test_parse_valid_profile_bytes(self):
        result = parse_oscal(MINIMAL_PROFILE.encode("utf-8"))
        assert isinstance(result, OscalDocument)

    @pytest.mark.spec("PRS-001.02")
    def test_str_and_bytes_produce_equal_models(self):
        from_str = parse_oscal(MINIMAL_CATALOG)
        from_bytes = parse_oscal(MINIMAL_CATALOG.encode("utf-8"))
        assert from_str == from_bytes

    def test_invalid_utf8_raises_oscal_parse_error(self):
        # Lone continuation byte; invalid UTF-8.
        with pytest.raises(OscalParseError):
            parse_oscal(b"\xff\xfe not utf-8")

    def test_invalid_json_bytes_raises_oscal_parse_error(self):
        with pytest.raises(OscalParseError):
            parse_oscal(b"not valid json {{{")


class TestParseOscalFile:
    """Tests for the parse_oscal_file function."""

    @pytest.mark.spec("PRS-002.01")
    def test_parse_file(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            f.write(MINIMAL_CATALOG)
            f.flush()
            result = parse_oscal_file(Path(f.name))
            assert result is not None
            assert isinstance(result, OscalDocument)

    def test_parse_file_not_found(self):
        with pytest.raises(FileNotFoundError):
            parse_oscal_file(Path("/nonexistent/path/oscal.json"))

    def test_parse_file_with_string_path(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            f.write(MINIMAL_CATALOG)
            f.flush()
            result = parse_oscal_file(f.name)
            assert result is not None

    def test_parse_file_reads_as_bytes(self):
        # Round-trip a UTF-8-encoded document through the file path to
        # exercise the read_bytes branch.
        with tempfile.NamedTemporaryFile(mode="wb", suffix=".json", delete=False) as f:
            f.write(MINIMAL_CATALOG.encode("utf-8"))
            f.flush()
            result = parse_oscal_file(f.name)
            assert result.root.catalog.uuid == ("f47ac10b-58cc-4372-a567-0e02b2c3d479")


class TestParseOscalFileReadFailures:
    """A file-path parse finds a read failure category from the read (ERR-012)."""

    needs_non_root = pytest.mark.skipif(
        os.geteuid() == 0, reason="root reads files that deny permission"
    )

    @pytest.mark.spec("ERR-012.03")
    def test_directory_is_a_read_error(self, tmp_path):
        with pytest.raises(OscalReadError) as info:
            parse_oscal_file(tmp_path)
        error = info.value
        assert isinstance(error, OSError)
        assert not isinstance(error, OscalParseError)
        assert not isinstance(error, FileNotFoundError)
        assert error.filename == str(tmp_path)
        assert str(tmp_path) in str(error)

    @needs_non_root
    @pytest.mark.spec("ERR-012.02")
    def test_file_without_read_permission_is_a_read_error(self, tmp_path):
        path = tmp_path / "locked.json"
        path.write_text(MINIMAL_CATALOG, encoding="utf-8")
        path.chmod(0o000)
        try:
            with pytest.raises(OscalReadError) as info:
                parse_oscal_file(path)
        finally:
            path.chmod(0o600)
        assert str(path) in str(info.value)

    def test_symbolic_link_loop_is_a_read_error(self, tmp_path):
        first, second = tmp_path / "first.json", tmp_path / "second.json"
        first.symlink_to(second)
        second.symlink_to(first)
        with pytest.raises(OscalReadError) as info:
            parse_oscal_file(first)
        assert str(first) in str(info.value)

    @needs_non_root
    def test_unsearchable_directory_is_a_read_error(self, tmp_path):
        directory = tmp_path / "closed"
        directory.mkdir()
        path = directory / "catalog.json"
        path.write_text(MINIMAL_CATALOG, encoding="utf-8")
        directory.chmod(0o000)
        try:
            with pytest.raises(OscalReadError) as info:
                parse_oscal_file(path)
        finally:
            directory.chmod(0o700)
        assert str(path) in str(info.value)

    def test_path_below_a_regular_file_is_not_found(self, tmp_path):
        regular = tmp_path / "regular.json"
        regular.write_text(MINIMAL_CATALOG, encoding="utf-8")
        path = regular / "catalog.json"
        with pytest.raises(FileNotFoundError) as info:
            parse_oscal_file(path)
        assert not isinstance(info.value, OscalReadError)
        assert str(path) in str(info.value)

    def test_path_with_a_nul_byte_is_not_found(self):
        with pytest.raises(FileNotFoundError) as info:
            parse_oscal_file("catalog\x00.json")
        assert isinstance(info.value.__cause__, ValueError)
        assert not isinstance(info.value, OscalReadError)

    def test_alias_module_exports_the_same_class(self):
        import oscal_bindings.v1

        assert OscalReadError is oscal_bindings.v1.OscalReadError


class TestSerializeOscal:
    """Tests for the serialize_oscal function."""

    def test_roundtrip_catalog(self):
        model = parse_oscal(MINIMAL_CATALOG)
        json_output = serialize_oscal(model)
        reparsed = parse_oscal(json_output)
        assert reparsed is not None

    def test_roundtrip_profile(self):
        model = parse_oscal(MINIMAL_PROFILE)
        json_output = serialize_oscal(model)
        reparsed = parse_oscal(json_output)
        assert reparsed is not None

    def test_serialize_compact(self):
        model = parse_oscal(MINIMAL_CATALOG)
        json_output = serialize_oscal(model, indent=None)
        assert "\n" not in json_output

    def test_serialize_pretty(self):
        model = parse_oscal(MINIMAL_CATALOG)
        json_output = serialize_oscal(model, indent=2)
        assert "\n" in json_output

    @pytest.mark.spec("SER-001.01")
    def test_serialize_uses_aliases(self):
        """Verify serialization uses JSON field names (hyphenated), not Python names."""
        model = parse_oscal(MINIMAL_CATALOG)
        json_output = serialize_oscal(model)
        parsed = json.loads(json_output)
        assert "catalog" in parsed
        metadata = parsed["catalog"]["metadata"]
        assert "last-modified" in metadata
        assert "oscal-version" in metadata


class TestValidateOscal:
    """Tests for the validate_oscal function."""

    @pytest.mark.spec("ERR-002.01")
    def test_valid_document(self):
        assert validate_oscal(MINIMAL_CATALOG) is True

    @pytest.mark.spec("ERR-002.02")
    def test_invalid_json(self):
        assert validate_oscal("not json") is False

    def test_invalid_oscal(self):
        assert validate_oscal('{"invalid": "document"}') is False

    def test_empty_object(self):
        assert validate_oscal("{}") is False

    def test_valid_bytes(self):
        assert validate_oscal(MINIMAL_CATALOG.encode("utf-8")) is True

    def test_invalid_utf8_bytes(self):
        assert validate_oscal(b"\xff\xfe not utf-8") is False


class TestTypedDeserialization:
    """Tests for strongly-typed field access on parsed models."""

    def test_catalog_typed_fields(self):
        result = parse_oscal(MINIMAL_CATALOG)
        catalog = result.root.catalog
        assert catalog.uuid == "f47ac10b-58cc-4372-a567-0e02b2c3d479"
        assert catalog.metadata.title == "Test Catalog"
        assert catalog.metadata.oscal_version == "1.2.1"

    def test_profile_typed_fields(self):
        result = parse_oscal(MINIMAL_PROFILE)
        profile = result.root.profile
        assert profile.uuid == "f47ac10b-58cc-4372-a567-0e02b2c3d479"
        assert profile.metadata.title == "Test Profile"
        assert len(profile.imports) == 1

    def test_roundtrip_catalog_preserves_typed_fields(self):
        model = parse_oscal(MINIMAL_CATALOG)
        json_output = serialize_oscal(model)
        reparsed = parse_oscal(json_output)
        assert reparsed.root.catalog.uuid == model.root.catalog.uuid
        assert reparsed.root.catalog.metadata.title == model.root.catalog.metadata.title

    def test_roundtrip_profile_preserves_typed_fields(self):
        model = parse_oscal(MINIMAL_PROFILE)
        json_output = serialize_oscal(model)
        reparsed = parse_oscal(json_output)
        assert reparsed.root.profile.uuid == model.root.profile.uuid
        assert reparsed.root.profile.metadata.title == model.root.profile.metadata.title


class TestOptionalFields:
    """Tests for documents with optional fields missing or populated."""

    def test_catalog_optional_fields_missing(self):
        result = parse_oscal(MINIMAL_CATALOG)
        catalog = result.root.catalog
        assert catalog.groups is None
        assert catalog.controls is None
        assert catalog.params is None
        assert catalog.back_matter is None

    def test_catalog_all_fields_populated(self):
        result = parse_oscal(CATALOG_ALL_FIELDS)
        catalog = result.root.catalog
        assert catalog.groups is not None
        assert len(catalog.groups) == 1
        assert catalog.controls is not None
        assert len(catalog.controls) == 1
        assert catalog.params is not None
        assert len(catalog.params) == 1


class TestErrorMessages:
    """Tests verifying error messages are descriptive."""

    def test_invalid_json_error_message(self):
        with pytest.raises(OscalParseError) as exc_info:
            parse_oscal("not valid json {{{")
        assert "validation error" in str(exc_info.value) or "Invalid JSON" in str(
            exc_info.value
        )

    def test_validation_error_includes_count(self):
        with pytest.raises(OscalParseError) as exc_info:
            parse_oscal('{"catalog": {}}')
        assert "validation error" in str(exc_info.value)

    def test_validation_error_has_error_list(self):
        with pytest.raises(OscalParseError) as exc_info:
            parse_oscal('{"catalog": {}}')
        assert len(exc_info.value.errors) > 0

    def test_file_not_found_includes_path(self):
        with pytest.raises(FileNotFoundError) as exc_info:
            parse_oscal_file(Path("/nonexistent/specific/path.json"))
        assert "/nonexistent/specific/path.json" in str(exc_info.value)


class TestTypedParsers:
    """Tests for typed convenience parser functions."""

    def test_parse_catalog_valid(self):
        result = parse_catalog(MINIMAL_CATALOG)
        assert result.catalog.uuid == "f47ac10b-58cc-4372-a567-0e02b2c3d479"
        assert result.catalog.metadata.title == "Test Catalog"

    def test_parse_catalog_wrong_type(self):
        with pytest.raises(OscalParseError, match="not a Catalog"):
            parse_catalog(MINIMAL_PROFILE)

    @pytest.mark.spec("ERR-009.01")
    def test_wrong_type_is_a_document_type_mismatch(self):
        with pytest.raises(
            OscalDocumentTypeMismatchError, match="not a Catalog"
        ) as excinfo:
            parse_catalog(MINIMAL_PROFILE)
        assert isinstance(excinfo.value, OscalParseError)

    @pytest.mark.spec("ERR-009.02")
    def test_invalid_json_is_not_a_document_type_mismatch(self):
        with pytest.raises(OscalParseError) as excinfo:
            parse_catalog("{not json")
        assert not isinstance(excinfo.value, OscalDocumentTypeMismatchError)

    def test_mismatch_error_is_the_same_class_on_both_paths(self):
        import oscal_bindings.parser as legacy
        from oscal_bindings import v1

        assert (
            legacy.OscalDocumentTypeMismatchError is v1.OscalDocumentTypeMismatchError
        )

    def test_parse_profile_valid(self):
        result = parse_profile(MINIMAL_PROFILE)
        assert result.profile.uuid == "f47ac10b-58cc-4372-a567-0e02b2c3d479"
        assert result.profile.metadata.title == "Test Profile"

    def test_parse_profile_wrong_type(self):
        with pytest.raises(OscalParseError, match="not a Profile"):
            parse_profile(MINIMAL_CATALOG)

    def test_parse_catalog_accepts_bytes(self):
        result = parse_catalog(MINIMAL_CATALOG.encode("utf-8"))
        assert result.catalog.uuid == "f47ac10b-58cc-4372-a567-0e02b2c3d479"

    def test_parse_profile_accepts_bytes(self):
        result = parse_profile(MINIMAL_PROFILE.encode("utf-8"))
        assert result.profile.uuid == "f47ac10b-58cc-4372-a567-0e02b2c3d479"


# --- JSON resource limits (PRS-010, local spec json-resource-limit) ---------
#
# These tests run against the installed pydantic-core, with no mock. A lock
# update that moves a limit or changes its error text fails them (design D4).


def _deep_catalog(levels: int) -> str:
    """A conformant catalog whose groups nest ``levels`` levels deep.

    The root object, the catalog object, and two containers for each level
    (the `groups` array and the group object) hold the innermost title. So the
    title of the deepest group sits at depth ``2 + 2 * levels``, and the group
    object at one level less.
    """
    group: dict[str, object] = {"title": "g"}
    for _ in range(levels - 1):
        group = {"title": "g", "groups": [group]}
    doc = json.loads(MINIMAL_CATALOG)
    doc["catalog"]["groups"] = [group]
    return json.dumps(doc)


# Groups nested 99 levels put the deepest title at depth 200, the limit. A
# 100th level adds a group object at depth 201.
AT_DEPTH_LIMIT = (JSON_DEPTH_LIMIT - 2) // 2
PAST_DEPTH_LIMIT = AT_DEPTH_LIMIT + 1


def _component(start: str) -> str:
    """A conformant component definition whose port-range start is ``start``."""
    doc = {
        "component-definition": {
            "uuid": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
            "metadata": json.loads(MINIMAL_CATALOG)["catalog"]["metadata"],
            "components": [
                {
                    "uuid": "f47ac10b-58cc-4372-a567-0e02b2c3d480",
                    "type": "service",
                    "title": "S",
                    "description": "d",
                    "protocols": [
                        {"name": "https", "port-ranges": [{"start": 0, "end": 443}]}
                    ],
                }
            ],
        }
    }
    return json.dumps(doc).replace('"start": 0', f'"start": {start}')


def _unknown_key(value: str) -> str:
    """The minimal catalog with an unknown key ``x`` that holds ``value``.

    The root object and the catalog object hold ``value``, so it sits at
    depth 2.
    """
    return MINIMAL_CATALOG[:-2] + f', "x": {value}' + "}}"


AT_DIGIT_LIMIT = "9" * JSON_DIGIT_LIMIT
PAST_DIGIT_LIMIT = "9" * (JSON_DIGIT_LIMIT + 1)


def _json_parsers(tmp_path: Path) -> dict[str, Callable[[str], object]]:
    """Each JSON operation that the JSON limits apply to, on text."""

    def from_file(text: str) -> object:
        path = tmp_path / "doc.json"
        path.write_text(text, encoding="utf-8")
        return parse_oscal_file(path)

    def doc_from_file(text: str) -> object:
        path = tmp_path / "doc.json"
        path.write_text(text, encoding="utf-8")
        return OscalDoc.from_file(path)

    return {
        "parse_oscal": parse_oscal,
        "parse_oscal(bytes)": lambda text: parse_oscal(text.encode()),
        "parse_oscal_file": from_file,
        "OscalDoc.from_json": OscalDoc.from_json,
        "OscalDoc.from_file": doc_from_file,
    }


def _limit_error(parse: Callable[[str], object], text: str) -> dict[str, Any]:
    """Parse ``text``, require a JSON limit error, and return its one entry."""
    with pytest.raises(OscalParseError) as info:
        parse(text)
    errors = info.value.errors
    assert len(errors) == 1, errors
    entry: dict[str, Any] = errors[0]
    assert str(info.value) == entry["msg"]
    return entry


JSON_LIMIT_KINDS = {"json_depth_limit", "json_digit_limit", "json_invalid"}


def _kinds(error: OscalParseError) -> set[str]:
    return {e["type"] for e in error.errors}


class TestNarrowDocument:
    """`_narrow_document` is the helper of the typed JSON and YAML parsers."""

    def test_returns_the_root_when_it_is_the_wrapper(self):
        doc = parse_oscal(MINIMAL_CATALOG)
        assert _narrow_document(doc, models.CatalogDocument, "a Catalog") is doc.root

    def test_raises_a_mismatch_naming_the_expected_type(self):
        doc = parse_oscal(MINIMAL_PROFILE)
        with pytest.raises(OscalDocumentTypeMismatchError) as info:
            _narrow_document(doc, models.CatalogDocument, "a Catalog")
        assert str(info.value) == "Document is not a Catalog"
        assert info.value.errors == []

    def test_each_wrapper_matches_only_its_own_type(self):
        wrappers = [
            c
            for c in vars(models).values()
            if isinstance(c, type) and c.__name__.endswith("Document")
        ]
        doc = parse_oscal(MINIMAL_PROFILE)
        for wrapper in wrappers:
            if wrapper is models.ProfileDocument:
                assert _narrow_document(doc, wrapper, "x") is doc.root
            elif wrapper is not models.OscalDocument:
                with pytest.raises(OscalDocumentTypeMismatchError):
                    _narrow_document(doc, wrapper, "x")


class TestJsonDepthLimit:
    def test_limit_value(self) -> None:
        assert JSON_DEPTH_LIMIT == 200
        assert DEPTH_LIMIT < JSON_DEPTH_LIMIT

    def test_conformant_document_at_the_limit_parses_on_each_operation(
        self, tmp_path: Path
    ) -> None:
        text = _deep_catalog(AT_DEPTH_LIMIT)
        for name, parse in _json_parsers(tmp_path).items():
            assert parse(text) is not None, name
        assert parse_catalog(text).catalog.groups
        assert validate_oscal(text) is True

    @pytest.mark.spec("PRS-010.02", "ERR-004.03", "ERR-002.03")
    def test_conformant_document_past_the_limit_is_rejected_on_each_operation(
        self, tmp_path: Path
    ) -> None:
        text = _deep_catalog(PAST_DEPTH_LIMIT)
        parsers = {**_json_parsers(tmp_path), "parse_catalog": parse_catalog}
        for name, parse in parsers.items():
            entry = _limit_error(parse, text)
            assert entry["type"] == "json_depth_limit", name
            assert entry["msg"] == JSON_DEPTH_LIMIT_MSG
        assert validate_oscal(text) is False

    @pytest.mark.parametrize(
        ("opener", "closer"), [("[", "]"), ('{"a":', "}")], ids=["arrays", "objects"]
    )
    def test_arrays_and_objects_count_the_same(self, opener: str, closer: str) -> None:
        # Two objects hold the value of `x`, so n containers put the scalar at
        # depth 2 + n.
        def nested(n: int) -> str:
            return _unknown_key(opener * n + "1" + closer * n)

        at = nested(JSON_DEPTH_LIMIT - 2)
        with pytest.raises(OscalParseError) as info:
            parse_oscal(at)
        assert "extra_forbidden" in _kinds(info.value)
        assert not _kinds(info.value) & JSON_LIMIT_KINDS
        entry = _limit_error(parse_oscal, nested(JSON_DEPTH_LIMIT - 1))
        assert entry["type"] == "json_depth_limit"
        assert (entry["location"], entry["line"]) == ("$", 1)
        assert isinstance(entry["column"], int)


class TestJsonDigitLimit:
    def test_limit_value(self) -> None:
        assert JSON_DIGIT_LIMIT == 4300

    def test_number_at_the_limit_parses_on_each_operation(self, tmp_path: Path) -> None:
        text = _component(AT_DIGIT_LIMIT)
        for name, parse in _json_parsers(tmp_path).items():
            assert parse(text) is not None, name
        doc = parse_component_definition(text)
        start = doc.component_definition.components[0].protocols[0].port_ranges[0].start
        assert start == int(AT_DIGIT_LIMIT)
        assert validate_oscal(text) is True

    def test_number_past_the_limit_is_rejected_on_each_operation(
        self, tmp_path: Path
    ) -> None:
        text = _component(PAST_DIGIT_LIMIT)
        parsers = {
            **_json_parsers(tmp_path),
            "parse_component_definition": parse_component_definition,
        }
        for name, parse in parsers.items():
            entry = _limit_error(parse, text)
            assert entry["type"] == "json_digit_limit", name
            assert entry["msg"] == JSON_DIGIT_LIMIT_MSG
        assert validate_oscal(text) is False

    @pytest.mark.parametrize(
        "number",
        [
            "-" + AT_DIGIT_LIMIT,
            AT_DIGIT_LIMIT + "." + "9" * 20_000,
            AT_DIGIT_LIMIT + "e" + "9" * 10,
            "1e5000",
        ],
        ids=["sign", "fraction", "exponent", "large-exponent"],
    )
    def test_sign_fraction_and_exponent_do_not_count(self, number: str) -> None:
        with pytest.raises(OscalParseError) as info:
            parse_oscal(_unknown_key(number))
        assert "extra_forbidden" in _kinds(info.value)
        assert not _kinds(info.value) & JSON_LIMIT_KINDS

    def test_limit_applies_at_any_location(self) -> None:
        entry = _limit_error(parse_oscal, _unknown_key(PAST_DIGIT_LIMIT))
        assert entry["type"] == "json_digit_limit"

    def test_schema_invalid_document_over_the_limit_gets_one_limit_entry(
        self,
    ) -> None:
        doc = json.loads(_component("1"))
        component = doc["component-definition"]["components"][0]
        component["title"] = 5
        del component["description"]
        text = json.dumps(doc).replace('"start": 1', f'"start": {PAST_DIGIT_LIMIT}')
        entry = _limit_error(parse_oscal, text)
        assert entry["type"] == "json_digit_limit"


class TestLimitIdentifier:
    """The ``limit`` of an ``OscalParseError`` (spec error-tests)."""

    @staticmethod
    def _error(
        text: str, parse: Callable[[str], object] = parse_oscal
    ) -> OscalParseError:
        with pytest.raises(OscalParseError) as info:
            parse(text)
        return info.value

    def test_json_depth(self) -> None:
        assert self._error(_deep_catalog(PAST_DEPTH_LIMIT)).limit == "json_depth"

    def test_json_digits(self) -> None:
        assert self._error(_component(PAST_DIGIT_LIMIT)).limit == "json_digits"

    @pytest.mark.spec("ERR-010.02")
    def test_schema_failure_has_no_limit(self) -> None:
        text = json.dumps({"catalog": {"uuid": "f47ac10b-58cc-4372-a567-0e02b2c3d479"}})
        assert self._error(text).limit is None

    def test_invalid_json_has_no_limit(self) -> None:
        assert self._error("{not json").limit is None

    def test_document_type_mismatch_has_no_limit(self) -> None:
        error = self._error(MINIMAL_PROFILE, parse_catalog)
        assert isinstance(error, OscalDocumentTypeMismatchError)
        assert error.limit is None

    def test_a_yaml_alias_cycle_has_no_limit(self) -> None:
        from oscal_bindings.v1 import parse_oscal_yaml

        head = (
            "catalog:\n  uuid: f47ac10b-58cc-4372-a567-0e02b2c3d479\n"
            "  metadata:\n    title: T\n"
        )
        error = self._error(head + "    remarks: &a [*a]\n", parse_oscal_yaml)
        assert error.limit is None


class TestJsonLimitErrorShape:
    @pytest.mark.parametrize(
        "text",
        [_deep_catalog(PAST_DEPTH_LIMIT), _component(PAST_DIGIT_LIMIT)],
        ids=["depth", "digits"],
    )
    def test_error_holds_no_input_text(self, text: str) -> None:
        assert len(text) > 1_000
        with pytest.raises(OscalParseError) as info:
            parse_oscal(text)
        error = info.value
        (entry,) = error.errors
        assert set(entry) == {"type", "location", "msg", "input", "line", "column"}
        assert entry["input"] is None
        assert not any(isinstance(v, str) and len(v) > 200 for v in entry.values())
        # No exception in the chain keeps the ValidationError and its input.
        assert error.__cause__ is None
        assert error.__context__ is None

    def test_the_two_limits_have_different_types(self) -> None:
        depth = _limit_error(parse_oscal, _deep_catalog(PAST_DEPTH_LIMIT))
        digits = _limit_error(parse_oscal, _component(PAST_DIGIT_LIMIT))
        assert depth["type"] != digits["type"]

    def test_column_counts_bytes(self) -> None:
        # Each `é` is one character and two UTF-8 bytes. Five of them before
        # the number move the reported column by 10, not by 5.
        plain = _limit_error(parse_oscal, _unknown_key(PAST_DIGIT_LIMIT))
        accented = MINIMAL_CATALOG.replace("Test Catalog", "Test Catalog" + "é" * 5)
        text = accented[:-2] + f', "x": {PAST_DIGIT_LIMIT}' + "}}"
        entry = _limit_error(parse_oscal, text)
        assert entry["column"] == plain["column"] + 5 * 2


# ---------------------------------------------------------------------------
# Document type selection (spec document-type-selection)
# ---------------------------------------------------------------------------


NO_ROOT_KEY = "Not an OSCAL document: no known root key"


def _catalog_with_control_id(control_id: object) -> str:
    data = json.loads(MINIMAL_CATALOG)
    data["catalog"]["controls"] = [{"id": control_id, "title": "C"}]
    return json.dumps(data)


def _parse_errors(text: str) -> list[dict[str, Any]]:
    with pytest.raises(OscalParseError) as info:
        parse_oscal(text)
    errors: list[dict[str, Any]] = info.value.errors
    return errors


class TestDocumentTypeSelection:
    @pytest.mark.parametrize(
        ("root_key", "cls"),
        [
            ("catalog", models.CatalogDocument),
            ("profile", models.ProfileDocument),
            ("component-definition", models.ComponentDefinitionDocument),
            ("system-security-plan", models.SystemSecurityPlanDocument),
            ("assessment-plan", models.AssessmentPlanDocument),
            ("assessment-results", models.AssessmentResultsDocument),
            ("plan-of-action-and-milestones", models.PlanOfActionAndMilestonesDocument),
            ("mapping-collection", models.MappingCollectionDocument),
        ],
    )
    def test_each_document_type_parses_to_its_type_and_round_trips(
        self, root_key: str, cls: type
    ) -> None:
        path = corpus_root() / "documents" / "valid" / f"{root_key}.json"
        parsed = parse_oscal(path.read_bytes())
        assert type(parsed.root) is cls
        assert parse_oscal(serialize_oscal(parsed)) == parsed

    def test_a_fault_reports_only_errors_of_the_selected_type(self) -> None:
        errors = _parse_errors(_catalog_with_control_id(5))
        assert [(e["type"], e["location"]) for e in errors] == [
            ("string_type", "$['catalog']['controls'][0]['id']")
        ]

    def test_two_root_keys_select_the_first_one(self) -> None:
        data = json.loads(MINIMAL_CATALOG)
        data["profile"] = json.loads(MINIMAL_PROFILE)["profile"]
        errors = _parse_errors(json.dumps(data))
        assert [(e["type"], e["location"]) for e in errors] == [
            ("extra_forbidden", "$")
        ]
        profile_first = {"profile": data["profile"], "catalog": data["catalog"]}
        errors = _parse_errors(json.dumps(profile_first))
        assert [(e["type"], e["location"]) for e in errors] == [
            ("extra_forbidden", "$")
        ]

    @pytest.mark.parametrize(
        ("text", "msg"),
        [
            ("{}", NO_ROOT_KEY),
            ("[]", NO_ROOT_KEY),
            ('"catalog"', NO_ROOT_KEY),
            ("5", NO_ROOT_KEY),
            ("null", NO_ROOT_KEY),
            ('{"metadata": {}}', f"{NO_ROOT_KEY} (found: 'metadata')"),
            ('{"a": 1, "b": 2}', f"{NO_ROOT_KEY} (found: 'a', 'b')"),
        ],
        ids=["empty", "array", "string", "number", "null", "one-key", "two-keys"],
    )
    def test_no_root_key_reports_one_error(self, text: str, msg: str) -> None:
        (entry,) = _parse_errors(text)
        assert entry["type"] == "oscal_document_type"
        assert entry["location"] == "$"
        assert entry["msg"] == msg

    def test_name_keyed_root_key_is_named(self) -> None:
        path = corpus_root() / "documents" / "valid" / "assessment-plan.json"
        data = json.loads(path.read_bytes())
        data["assessment_plan"] = data.pop("assessment-plan")
        (entry,) = _parse_errors(json.dumps(data))
        assert entry["type"] == "oscal_document_type"
        assert entry["location"] == "$"
        assert entry["msg"] == f"{NO_ROOT_KEY} (found: 'assessment_plan')"

    def test_validity_check_returns_false_for_no_root_key(self) -> None:
        assert validate_oscal('{"metadata": {}}') is False

    def test_a_document_value_is_accepted_as_the_root(self) -> None:
        catalog = parse_oscal(MINIMAL_CATALOG).root
        assert models.OscalDocument(root=catalog).root is catalog
        assert models.OscalDocument.model_validate(catalog).root is catalog


# ---------------------------------------------------------------------------
# Parse error entries (spec parse-error-entries)
# ---------------------------------------------------------------------------

OMITTED = OscalParseError.OMITTED_INPUT


def _catalog_without_metadata() -> str:
    data = json.loads(MINIMAL_CATALOG)
    del data["catalog"]["metadata"]
    return json.dumps(data)


def _schema_error(text: str | bytes) -> OscalParseError:
    with pytest.raises(OscalParseError) as info:
        parse_oscal(text)
    return info.value


class TestParseErrorEntries:
    def test_a_missing_field_has_the_sentinel_input(self) -> None:
        (entry,) = _schema_error(_catalog_without_metadata()).errors
        assert entry["type"] == "missing"
        assert entry["location"] == "$['catalog']"
        assert entry["input"] is OMITTED

    def test_a_scalar_input_is_kept(self) -> None:
        (entry,) = _schema_error(_catalog_with_control_id(5)).errors
        assert entry["input"] == 5

    def test_an_unknown_key_with_an_array_value_has_the_sentinel_input(self) -> None:
        data = json.loads(MINIMAL_CATALOG)
        data["catalog"]["bogus"] = [1, 2, 3]
        (entry,) = _schema_error(json.dumps(data)).errors
        assert entry["type"] == "extra_forbidden"
        assert entry["input"] is OMITTED

    def test_no_root_key_names_the_keys_and_has_the_sentinel_input(self) -> None:
        (entry,) = _schema_error('{"metadata": {}}').errors
        assert entry["type"] == "oscal_document_type"
        assert entry["msg"] == f"{NO_ROOT_KEY} (found: 'metadata')"
        assert entry["input"] is OMITTED

    def test_the_sentinel_survives_a_copy(self) -> None:
        errors = _schema_error(_catalog_without_metadata()).errors
        assert repr(OMITTED) == "<omitted input>"
        assert copy.copy(OMITTED) is OMITTED
        assert copy.deepcopy(errors)[0]["input"] is OMITTED
        # Pickling a module-level singleton from the binding is safe here.
        assert pickle.loads(pickle.dumps(errors))[0]["input"] is OMITTED  # noqa: S301

    def test_no_exception_in_the_chain(self) -> None:
        error = _schema_error(_catalog_without_metadata())
        assert error.__cause__ is None
        assert error.__context__ is None

    def test_the_error_holds_little_memory(self, nist_docs: list[Any]) -> None:
        (doc,) = [
            d
            for d in nist_docs
            if d.rel_path.endswith("NIST_SP-800-53_rev5_catalog.json")
        ]
        data = json.loads(doc.raw_bytes)
        del data["catalog"]["metadata"]
        text = json.dumps(data).encode()
        del data
        # Measure what dropping the error frees. pydantic-core's string cache
        # keeps memory of its own across parses, so the total grows without it.
        tracemalloc.start()
        try:
            try:
                parse_oscal(text)
            except OscalParseError as caught:
                error = caught
            gc.collect()
            with_error, _ = tracemalloc.get_traced_memory()
            count = len(error.errors)
            del error
            gc.collect()
            without_error, _ = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        held = with_error - without_error
        assert count == 1
        assert held < len(text) / 10, f"{held:,} B held for {len(text):,} B of input"


def _catalog_with_params(params: list[dict[str, Any]]) -> str:
    data = json.loads(MINIMAL_CATALOG)
    data["catalog"]["params"] = params
    return json.dumps(data)


_PARAMETER = "$['catalog']['params']"


def _locations(text: str) -> set[str]:
    return {e["location"] for e in _schema_error(text).errors}


class TestSelectedBranchErrors:
    """PRS-014: only the failures of the selected nested-union branch."""

    def test_a_select_object_reports_only_the_select_branch(self) -> None:
        text = _catalog_with_params([{"id": "p", "select": {"how-many": "seven"}}])
        (entry,) = _schema_error(text).errors
        assert entry["location"] == f"{_PARAMETER}[0]['select']['how-many']"

    def test_a_values_object_reports_only_the_values_branch(self) -> None:
        text = _catalog_with_params([{"id": "p", "values": [1]}])
        assert _locations(text) == {f"{_PARAMETER}[0]['values'][0]"}

    def test_the_count_in_the_message_follows_the_kept_entries(self) -> None:
        text = _catalog_with_params([{"id": "p", "select": {"how-many": "seven"}}])
        assert "1 validation error(s)" in str(_schema_error(text))

    def test_the_bytes_input_selects_the_branch_too(self) -> None:
        text = _catalog_with_params([{"id": "p", "select": {"how-many": "seven"}}])
        assert len(_schema_error(text.encode()).errors) == 1

    def test_an_object_with_both_properties_keeps_every_branch(self) -> None:
        text = _catalog_with_params(
            [{"id": "p", "select": {"how-many": "seven"}, "values": ["x"]}]
        )
        assert _locations(text) == {
            f"{_PARAMETER}[0]",
            f"{_PARAMETER}[0]['select']['how-many']",
        }

    def test_an_object_with_neither_property_keeps_every_branch(self) -> None:
        # Both branches reject the same node, so the entries are one fault.
        assert _locations(_catalog_with_params([{"id": 5}])) == {
            f"{_PARAMETER}[0]['id']"
        }

    def test_each_parameter_selects_its_own_branch(self) -> None:
        text = _catalog_with_params(
            [
                {"id": "a", "select": {"how-many": "seven"}},
                {"id": "b", "values": [1]},
            ]
        )
        assert _locations(text) == {
            f"{_PARAMETER}[0]['select']['how-many']",
            f"{_PARAMETER}[1]['values'][0]",
        }

    def test_a_failing_parse_never_has_zero_entries(self) -> None:
        for text in (
            _catalog_with_params([{"id": "p", "select": {"how-many": "seven"}}]),
            _catalog_with_params([{"id": 5}]),
            _catalog_with_params([{"id": "p", "select": {}, "values": [1]}]),
        ):
            assert _schema_error(text).errors

    def test_a_recursive_group_selects_a_branch_at_each_level(self) -> None:
        data = json.loads(MINIMAL_CATALOG)
        data["catalog"]["groups"] = [
            {
                "id": "g",
                "title": "G",
                "groups": [
                    {"id": "h", "title": "H", "controls": [{"id": "c", "title": 5}]}
                ],
            }
        ]
        (entry,) = _schema_error(json.dumps(data)).errors
        assert entry["location"] == (
            "$['catalog']['groups'][0]['groups'][0]['controls'][0]['title']"
        )

    def test_the_three_branch_merge_selects_one_branch(self) -> None:
        data = json.loads(MINIMAL_PROFILE)
        data["profile"]["merge"] = {"flat": 5}
        (entry,) = _schema_error(json.dumps(data)).errors
        assert entry["location"] == "$['profile']['merge']['flat']"

    def test_a_profile_group_selects_its_branch_inside_a_merge(self) -> None:
        data = json.loads(MINIMAL_PROFILE)
        data["profile"]["merge"] = {
            "custom": {
                "groups": [
                    {
                        "title": "t",
                        "insert-controls": [{"order": "bogus", "include-all": {}}],
                    }
                ]
            }
        }
        (entry,) = _schema_error(json.dumps(data)).errors
        assert entry["location"] == (
            "$['profile']['merge']['custom']['groups'][0]['insert-controls'][0]"
            "['order']"
        )

    def test_the_yaml_path_selects_the_branch_too(self) -> None:
        text = (
            "catalog:\n"
            "  uuid: f47ac10b-58cc-4372-a567-0e02b2c3d479\n"
            "  metadata: {title: T, last-modified: '2026-01-01T00:00:00Z',"
            " version: '1', oscal-version: 1.2.3}\n"
            "  params:\n"
            "    - id: p\n"
            "      select: {how-many: seven}\n"
        )
        with pytest.raises(OscalParseError) as info:
            parse_oscal_yaml(text)
        (entry,) = info.value.errors
        assert entry["location"] == f"{_PARAMETER}[0]['select']['how-many']"

    def test_the_json_module_depth_is_not_reachable_through_parse_oscal(self) -> None:
        # pydantic-core stops at depth 200, far below the recursion limit of
        # the json module, so the fallback is tested on the function.
        def too_deep() -> Any:
            raise RecursionError

        entries = [{"loc": ("ParameterWithSelect",)}, {"loc": ("ParameterWithValues",)}]
        assert select_branch_errors(entries, too_deep) == entries

    def test_the_input_is_not_loaded_without_a_branch_in_the_entries(self) -> None:
        def fail() -> Any:
            raise AssertionError

        entries = [{"loc": ("CatalogDocument", "catalog", "uuid")}]
        assert select_branch_errors(entries, fail) == entries

    def test_the_distinguishing_properties_equal_the_manifest(self) -> None:
        pin = load_script("spec_artifact")
        names = json.loads(pin.artifact_paths(ensure_spec_artifact()).names.read_text())
        expected = {
            v["type"]: v["property"]
            for entry in names["types"]
            if entry["kind"] == "union"
            for v in entry["variants"]
        }
        derived = {
            branch: properties[branch]
            for branch, properties in branch_properties().items()
        }
        assert derived == expected

    def test_a_union_without_one_unique_property_is_left_out(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        class Same1(BaseModel):
            a: int | None = None

        class Same2(BaseModel):
            a: int | None = None

        class One(BaseModel):
            a: int | None = None

        class Two(BaseModel):
            a: int | None = None
            b: int | None = None
            c: int | None = None

        class Good1(BaseModel):
            x: int | None = None

        class Good2(BaseModel):
            y: int | None = None

        fake = types.SimpleNamespace(
            No=Same1 | Same2, Several=One | Two, Good=Good1 | Good2
        )
        monkeypatch.setattr(_branches, "_models", fake)
        branch_properties.cache_clear()
        try:
            # Same1/Same2: no unique property. One has none, Two has two.
            # Only the union whose branches each have one is kept.
            assert set(branch_properties()) == {"Good1", "Good2"}
        finally:
            monkeypatch.undo()
            branch_properties.cache_clear()


def _catalog_with_group(group: dict[str, Any]) -> dict[str, Any]:
    data = json.loads(MINIMAL_CATALOG)
    data["catalog"]["groups"] = [group]
    return data


class TestObjectWithoutDistinguishingProperty:
    """PRS-024: a group with neither `groups` nor `controls` conforms to each branch."""

    @pytest.mark.spec("PRS-024.01")
    def test_prs_024_a_group_with_a_title_only_parses_without_a_failure(self) -> None:
        group = {"id": "g1", "title": "Group with a title only"}
        document = parse_oscal(json.dumps(_catalog_with_group(group)))
        assert isinstance(document.root, models.CatalogDocument)

        # A fault outside the group is the only failure, and no branch is selected.
        data = _catalog_with_group(group)
        del data["catalog"]["metadata"]["title"]
        (entry,) = _schema_error(json.dumps(data)).errors
        assert entry["location"] == "$['catalog']['metadata']"
        assert entry["type"] == "missing"


class TestValidateElementSelectedBranch:
    """PRS-014 applies to validate_element, an operation of the parse family."""

    def test_a_select_parameter_reports_only_the_select_branch(self) -> None:
        result = validate_element(
            {"id": "p", "select": {"how-many": "seven"}}, "parameter"
        )
        assert result.valid is False
        assert result.errors is not None
        assert [e.location for e in result.errors] == ["$[0]['select']['how-many']"]

    def test_a_values_parameter_reports_only_the_values_branch(self) -> None:
        result = validate_element({"id": "p", "values": [1]}, "parameter")
        assert result.errors
        assert {e.location for e in result.errors} == {"$[0]['values'][0]"}

    def test_an_object_with_neither_property_keeps_every_branch(self) -> None:
        result = validate_element({"id": 5}, "parameter")
        assert result.errors
        assert {e.location for e in result.errors} == {"$[0]['id']"}

    def test_an_object_type_without_a_union_is_unchanged(self) -> None:
        result = validate_element({"href": 5}, "back-matter-resource-rlink")
        assert result.errors


# --- Duplicate keys (issue #101) ---

_TITLE_TWICE = MINIMAL_CATALOG.replace(
    '"title": "Test Catalog"', '"title": "Test Catalog", "title": "Other"'
)
DUPLICATE_KEY_MSG = "Invalid JSON: an object has two members with the same key"


def _duplicate_error(parse: Callable[[str], object], text: str) -> OscalParseError:
    """Parse ``text``, require a parse error, and return it."""
    with pytest.raises(OscalParseError) as info:
        parse(text)
    return info.value


class TestDuplicateKeys:
    def test_precondition_the_document_is_otherwise_conformant(self) -> None:
        assert _TITLE_TWICE != MINIMAL_CATALOG
        assert json.loads(_TITLE_TWICE) == json.loads(MINIMAL_CATALOG) | {
            "catalog": json.loads(MINIMAL_CATALOG)["catalog"]
            | {
                "metadata": json.loads(MINIMAL_CATALOG)["catalog"]["metadata"]
                | {"title": "Other"}
            }
        }

    @pytest.mark.spec("PRS-020.01", "PRS-020.03", "ERR-004.06")
    def test_a_duplicate_key_is_a_parse_error_with_no_entries(self) -> None:
        error = _duplicate_error(parse_oscal, _TITLE_TWICE)
        assert str(error) == DUPLICATE_KEY_MSG
        assert error.errors == []
        assert error.limit is None
        assert error.__cause__ is None
        assert error.__context__ is None

    @pytest.mark.spec("PRS-020.02", "ERR-004.06")
    def test_keys_that_differ_only_by_an_escape_are_duplicates(self) -> None:
        text = MINIMAL_CATALOG.replace(
            '"title": "Test Catalog"', '"title": "A", "\\u0074itle": "B"'
        )
        assert str(_duplicate_error(parse_oscal, text)) == DUPLICATE_KEY_MSG

    def test_keys_that_differ_by_a_surrogate_pair_escape_are_duplicates(self) -> None:
        # No OSCAL object accepts an astral key, so the scan runs on its own.
        with pytest.raises(OscalParseError) as info:
            _reject_duplicate_keys('{"\U0001f600": 1, "\\ud83d\\ude00": 2}')
        assert str(info.value) == DUPLICATE_KEY_MSG

    def test_a_duplicate_key_in_a_nested_object(self) -> None:
        text = MINIMAL_CATALOG.replace(
            '"version": "1.0"', '"version": "1.0", "remarks": "a", "remarks": "b"'
        )
        assert str(_duplicate_error(parse_oscal, text)) == DUPLICATE_KEY_MSG

    def test_a_schema_fault_gives_the_schema_entries_only(self) -> None:
        text = MINIMAL_CATALOG.replace('"version": "1.0"', '"version": 1, "version": 2')
        error = _duplicate_error(parse_oscal, text)
        assert str(error) != DUPLICATE_KEY_MSG
        assert error.errors

    def test_a_document_over_the_depth_limit_gets_the_limit_error(self) -> None:
        text = _unknown_key(
            '{"a": 1, "a": 2, "b": '
            + "[" * JSON_DEPTH_LIMIT
            + "1"
            + "]" * JSON_DEPTH_LIMIT
            + "}"
        )
        assert _limit_error(parse_oscal, text)["type"] == "json_depth_limit"

    @pytest.mark.parametrize("failure", [RecursionError, ValueError])
    def test_the_scan_fails_closed(
        self, monkeypatch: pytest.MonkeyPatch, failure: type[Exception]
    ) -> None:
        # Since Python 3.12 the C scanner counts its own recursion, so
        # `sys.setrecursionlimit` cannot reach this branch on each version.
        def broken(*_args: object, **_kwargs: object) -> None:
            raise failure

        monkeypatch.setattr(json, "loads", broken)
        error = _duplicate_error(parse_oscal, MINIMAL_CATALOG)
        assert str(error) == "Invalid JSON: the check for duplicate keys did not finish"
        assert error.errors == []
        assert error.__cause__ is None
        assert error.__context__ is None
        assert validate_oscal(MINIMAL_CATALOG) is False

    def test_a_lowered_integer_digit_setting_does_not_reject_a_valid_document(
        self,
    ) -> None:
        text = _component("9" * 1000)
        old = sys.get_int_max_str_digits()
        sys.set_int_max_str_digits(640)
        try:
            assert parse_oscal(text) is not None
            assert validate_oscal(text) is True
        finally:
            sys.set_int_max_str_digits(old)

    def test_each_operation_rejects_a_duplicate_key(self, tmp_path: Path) -> None:
        parsers = {
            **_json_parsers(tmp_path),
            "parse_catalog": parse_catalog,
            "parse_catalog(bytes)": lambda text: parse_catalog(text.encode()),
        }
        for name, parse in parsers.items():
            assert str(_duplicate_error(parse, _TITLE_TWICE)) == DUPLICATE_KEY_MSG, name
        assert validate_oscal(_TITLE_TWICE) is False
        assert validate_oscal(_TITLE_TWICE.encode()) is False


# The scanner of `json` recurses on the C stack. With a raised recursion limit
# (Python 3.11) or in a thread with a small stack (3.12 and 3.13), a scan of
# this input ends the process.
_HOSTILE_NESTING = """
import sys, threading
from oscal_bindings import OscalParseError, parse_oscal, validate_oscal

def run():
    data = "[" * 100_000
    try:
        parse_oscal(data)
    except OscalParseError as error:
        print(error.limit, validate_oscal(data))

sys.setrecursionlimit(10_000_000)
threading.stack_size(512 * 1024)
thread = threading.Thread(target=run)
thread.start()
thread.join()
"""


class TestDuplicateKeyScanOrder:
    """The scan reads only a document that validation accepted (design D1)."""

    @pytest.mark.parametrize(
        "text",
        ["[" * (JSON_DEPTH_LIMIT + 2), "{", '{"catalog": {"uuid": 1, "uuid": 2}}'],
        ids=["too-deep", "not-json", "schema-fault"],
    )
    def test_a_rejected_document_is_not_scanned(
        self, monkeypatch: pytest.MonkeyPatch, text: str
    ) -> None:
        def scan(_data: str | bytes) -> None:
            pytest.fail("the scan read a rejected document")

        monkeypatch.setattr(parser, "_duplicate_key_failure", scan)
        with pytest.raises(OscalParseError):
            parse_oscal(text)
        assert validate_oscal(text) is False

    def test_hostile_nesting_does_not_end_the_process(self) -> None:
        result = subprocess.run(  # noqa: S603  # nosec B603 - a constant script
            [sys.executable, "-c", _HOSTILE_NESTING],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        assert (result.returncode, result.stdout) == (0, "json_depth False\n"), (
            result.stderr
        )


class TestDuplicateKeyScanText:
    """The scan reads bytes as Latin-1."""

    TEXT = "caf\u00e9 \u20ac \U0001f600"

    def _catalog(self, title: str, extra: str = "") -> bytes:
        text = MINIMAL_CATALOG.replace(
            '"title": "Test Catalog"', f'"title": {title}{extra}'
        )
        return text.encode()

    def test_a_document_with_non_ascii_text_parses(self) -> None:
        data = self._catalog(json.dumps(self.TEXT, ensure_ascii=False))
        doc = parse_oscal(data)
        assert doc.root.catalog.metadata.title == self.TEXT  # type: ignore[union-attr]
        assert validate_oscal(data) is True

    @pytest.mark.parametrize("escaped", [False, True], ids=["raw", "escaped-key"])
    def test_a_duplicate_key_beside_non_ascii_text_is_found(
        self, escaped: bool
    ) -> None:
        key = '"\\u0074itle"' if escaped else '"title"'
        data = self._catalog(json.dumps(self.TEXT, ensure_ascii=False), f', {key}: "x"')
        assert str(_duplicate_error(parse_oscal, data.decode())) == DUPLICATE_KEY_MSG
        with pytest.raises(OscalParseError, match="same key"):
            parse_oscal(data)
        assert validate_oscal(data) is False

    @pytest.mark.parametrize("data", [None, 5, memoryview(b"{}")])
    def test_an_input_that_is_no_text_is_a_parse_error(self, data: Any) -> None:
        with pytest.raises(OscalParseError):
            parse_oscal(data)
        assert validate_oscal(data) is False

    def test_invalid_utf8_gets_its_own_error(self) -> None:
        data = self._catalog('"x"') + b"\xff"
        with pytest.raises(OscalParseError) as info:
            parse_oscal(data)
        assert "same key" not in str(info.value)


def _catalog_with_version(version: str) -> dict[str, Any]:
    """Give the minimal catalog with ``metadata.oscal-version`` set."""
    document = json.loads(MINIMAL_CATALOG)
    document["catalog"]["metadata"]["oscal-version"] = version
    return document


def test_pee_003_01_and_ert_006_01_another_major_version_has_one_entry() -> None:
    """PEE-003.01 and ERT-006.01: a valid 2.0.0 catalog has one version entry."""
    text = json.dumps(_catalog_with_version("2.0.0"))
    with pytest.raises(OscalParseError) as info:
        parse_oscal(text)
    error = info.value

    assert error.version == OscalDeclaredVersion("2.0.0", "1.2.3")
    assert len(error.errors) == 1
    entry = error.errors[0]
    assert entry["type"] == "oscal_version_major"
    assert entry["location"] == "$['catalog']['metadata']['oscal-version']"
    assert entry["input"] == "2.0.0"
    assert "2.0.0" in entry["msg"]
    assert "1.2.3" in entry["msg"]


def test_pee_003_02_version_entry_joins_the_other_schema_faults() -> None:
    """PEE-003.02: the version entry follows a missing-title entry."""
    document = _catalog_with_version("2.0.0")
    del document["catalog"]["metadata"]["title"]
    with pytest.raises(OscalParseError) as info:
        parse_oscal(json.dumps(document))
    entries = info.value.errors

    assert any(
        entry["type"] == "missing" and entry["location"] == "$['catalog']['metadata']"
        for entry in entries
    )
    version_entries = [
        entry for entry in entries if entry["type"] == "oscal_version_major"
    ]
    assert len(version_entries) == 1
    assert version_entries[0]["location"] == (
        "$['catalog']['metadata']['oscal-version']"
    )


def test_pee_003_03_a_pattern_fault_is_the_one_entry_of_the_value() -> None:
    """PEE-003.03: a trailing space gives the pattern entry, not a second one."""
    with pytest.raises(OscalParseError) as info:
        parse_oscal(json.dumps(_catalog_with_version("2.0.0 ")))
    entries = info.value.errors

    assert len(entries) == 1
    assert entries[0]["location"] == "$['catalog']['metadata']['oscal-version']"
    assert entries[0]["type"] != "oscal_version_major"
    assert info.value.version == OscalDeclaredVersion("2.0.0 ", "1.2.3")


def test_ert_006_02_a_document_type_mismatch_carries_the_property() -> None:
    """ERT-006.02: the typed catalog parser reports the profile's version."""
    document = json.loads(MINIMAL_PROFILE)
    document["profile"]["metadata"]["oscal-version"] = "1.2.2"
    with pytest.raises(OscalDocumentTypeMismatchError) as info:
        parse_catalog(json.dumps(document))
    assert info.value.version == OscalDeclaredVersion("1.2.2", "1.2.3")


def test_ert_006_04_a_duplicate_key_clears_the_version_property() -> None:
    """ERT-006.04: a schema fault and a duplicate key give no version property."""
    document = _catalog_with_version("1.2.2")
    document["catalog"]["unknown-member"] = True
    text = json.dumps(document)
    uuid = document["catalog"]["uuid"]
    needle = f'"uuid": "{uuid}",'
    text = text.replace(needle, f"{needle} {needle}", 1)
    with pytest.raises(OscalParseError) as info:
        parse_oscal(text)

    assert info.value.version is None


@pytest.mark.spec("PRS-026.06")
def test_a_revision_of_another_major_version_parses() -> None:
    """PRS-026.06: a revisions entry does not decide the major-version check."""
    document = _catalog_with_version("1.2.3")
    document["catalog"]["metadata"]["revisions"] = [
        {"version": "2", "oscal-version": "2.0.0"}
    ]
    assert parse_oscal(json.dumps(document)).root.catalog.metadata.oscal_version == (
        "1.2.3"
    )


@pytest.mark.spec("PRS-027.06")
def test_a_limit_error_has_no_version_property() -> None:
    """PRS-027.06: a document of another major stopped by the depth limit."""
    document = _catalog_with_version("2.0.0")
    nested: Any = 1
    for _ in range(250):
        nested = [nested]
    document["catalog"]["unknown-member"] = nested
    with pytest.raises(OscalParseError) as info:
        parse_oscal(json.dumps(document))

    assert info.value.limit == "json_depth"
    assert info.value.version is None


def test_a_5000_digit_major_version_is_a_version_entry_without_int() -> None:
    """A major number above Python's int limit does not raise ValueError."""
    declared = "1" * 5000 + ".0.0"
    with pytest.raises(OscalParseError) as info:
        parse_oscal(json.dumps(_catalog_with_version(declared)))
    entries = info.value.errors

    assert len(entries) == 1
    assert entries[0]["type"] == "oscal_version_major"
    assert entries[0]["input"] == declared


def test_validate_oscal_applies_the_major_rule_only_to_a_number() -> None:
    """A major number other than 1 is invalid; a value with none is valid."""
    assert validate_oscal(json.dumps(_catalog_with_version("2.0.0"))) is False
    assert validate_oscal(json.dumps(_catalog_with_version("abc"))) is True


def test_a_parse_error_of_the_active_release_has_no_version_property() -> None:
    """A schema fault of a 1.2.3 document carries no version property."""
    document = _catalog_with_version("1.2.3")
    document["catalog"]["unknown-member"] = True
    with pytest.raises(OscalParseError) as info:
        parse_oscal(json.dumps(document))

    assert info.value.version is None


def test_a_major_mismatch_with_a_duplicate_key_has_no_version_property() -> None:
    """D4: a duplicate key suppresses the property, not the version entry."""
    document = _catalog_with_version("2.0.0")
    document["catalog"]["unknown-member"] = True
    text = json.dumps(document)
    uuid = document["catalog"]["uuid"]
    needle = f'"uuid": "{uuid}",'
    text = text.replace(needle, f"{needle} {needle}", 1)
    with pytest.raises(OscalParseError) as info:
        parse_oscal(text)

    error = info.value
    assert error.version is None
    assert any(entry["type"] == "extra_forbidden" for entry in error.errors)
    version_entries = [
        entry for entry in error.errors if entry["type"] == "oscal_version_major"
    ]
    assert len(version_entries) == 1
    assert version_entries[0]["location"] == (
        "$['catalog']['metadata']['oscal-version']"
    )


def test_escaped_non_ascii_duplicate_keys_clear_the_version_on_bytes() -> None:
    """D4: the UTF-8 scan equates a raw key with its JSON escape."""
    document = _catalog_with_version("2.0.0")
    document["catalog"]["unknown-member"] = True
    text = json.dumps(document, ensure_ascii=False)
    needle = '"unknown-member": true'
    text = text.replace(needle, f'{needle}, "é": 1, "\\u00e9": 2', 1)
    with pytest.raises(OscalParseError) as info:
        parse_oscal(text.encode("utf-8"))

    assert info.value.version is None
    assert any(entry["type"] == "oscal_version_major" for entry in info.value.errors)
