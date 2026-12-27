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

"""Tests for the optional YAML parse and serialize operations.

Covers the ``yaml-documents`` contract behavior (YML-002 to YML-010), the
resource-limit rule PRS-010, and the binding-local resource limits (specs
``yaml-resource-limit`` and ``json-resource-limit``). The YAML corpus
cases run from :mod:`tests.test_conformance`. These tests check the scenarios at
the unit level, including the schema-type resolver that the corpus does not
exercise in isolation.

Every test in this module runs once with libyaml's parser and emitter and once
with PyYAML's pure-Python ones (design Decisions 2 and 4). On a PyYAML build
without libyaml, the libyaml cases skip. The base-install and
import-path tests are in :mod:`tests.test_yaml_base_install`.
"""

from __future__ import annotations

import json
import re
import textwrap
import time
import tracemalloc
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
import yaml

import oscal_bindings as ob
import oscal_bindings.extensions as ob_extensions
from oscal_bindings import OscalParseError, OscalReadError
from oscal_bindings.v1.extensions import _yaml_loader
from oscal_bindings.v1.extensions._yaml_loader import _SCHEMA, to_json_text
from oscal_bindings.v1.extensions.yaml_io import (
    ALIAS_CHAR_LIMIT,
    ALIAS_NODE_LIMIT,
    DEPTH_LIMIT,
    parse_oscal_yaml,
    parse_oscal_yaml_file,
    serialize_oscal_yaml,
)
from oscal_bindings.v1.parser import (
    JSON_DEPTH_LIMIT,
    JSON_DIGIT_LIMIT,
    JSON_DIGIT_LIMIT_MSG,
)

if TYPE_CHECKING:
    from pathlib import Path

    from support.corpus import CorpusDoc

HAS_LIBYAML = hasattr(yaml, "CSafeLoader")
PURE_YAML = SimpleNamespace(SafeLoader=yaml.SafeLoader, SafeDumper=yaml.SafeDumper)


@pytest.fixture(autouse=True, params=["libyaml", "python"])
def yaml_parser(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> str:
    """Run each test with each event parser and emitter."""
    if request.param == "libyaml":
        if not HAS_LIBYAML:
            pytest.skip("this PyYAML build has no libyaml")
        module: Any = yaml
    else:
        module = PURE_YAML
    monkeypatch.setattr(_yaml_loader, "_LOADER", _yaml_loader.select_loader(module))
    monkeypatch.setattr(_yaml_loader, "_DUMPER", _yaml_loader.select_dumper(module))
    return str(request.param)


class TestParserSelection:
    def test_a_build_without_libyaml_uses_the_pure_python_parser(self) -> None:
        assert _yaml_loader.select_loader(PURE_YAML) is yaml.SafeLoader
        assert issubclass(_yaml_loader.select_dumper(PURE_YAML), yaml.SafeDumper)

    @pytest.mark.skipif(not HAS_LIBYAML, reason="this PyYAML build has no libyaml")
    def test_a_build_with_libyaml_uses_libyaml(self) -> None:
        assert _yaml_loader.select_loader(yaml) is yaml.CSafeLoader
        assert issubclass(_yaml_loader.select_dumper(yaml), yaml.CSafeDumper)


HEAD = textwrap.dedent(
    """\
    catalog:
      uuid: 7d2b6c1e-3f4a-4b5c-8d6e-9f0a1b2c3d41
      metadata:
        title: T
        last-modified: 2024-01-02T03:04:05Z
        version: "1.0"
        oscal-version: 1.2.3
    """
)

MINIMAL_CATALOG_YAML = HEAD

MINIMAL_CATALOG_JSON = json.dumps(
    {
        "catalog": {
            "uuid": "7d2b6c1e-3f4a-4b5c-8d6e-9f0a1b2c3d41",
            "metadata": {
                "title": "T",
                "last-modified": "2024-01-02T03:04:05Z",
                "version": "1.0",
                "oscal-version": "1.2.3",
            },
        }
    }
)


def _canon(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def _json_value(doc: Any) -> Any:
    return json.loads(doc.model_dump_json(by_alias=True, exclude_none=True))


def _metadata(extra: str) -> Any:
    """Parse the minimal catalog with ``extra`` lines appended to its metadata."""
    doc = parse_oscal_yaml(HEAD + textwrap.indent(textwrap.dedent(extra), "    "))
    return _json_value(doc)["catalog"]["metadata"]


def _yaml_error(text: str | bytes) -> dict[str, Any]:
    """Parse ``text``, require a YAML-layer parse error, and return its entry."""
    with pytest.raises(OscalParseError) as info:
        parse_oscal_yaml(text)
    errors = info.value.errors
    assert len(errors) == 1, errors
    entry = errors[0]
    assert str(entry["type"]).startswith("yaml_"), entry
    return entry


# --- Task 2.1, 2.8: the schema-type resolver (design Decision 1) -----------


class TestSchemaResolver:
    def test_start_is_number_location(self) -> None:
        cd = _SCHEMA.field(_SCHEMA.root, "component-definition")
        components = _SCHEMA.items(_SCHEMA.field(cd, "components"))
        protocols = _SCHEMA.items(_SCHEMA.field(components, "protocols"))
        port_ranges = _SCHEMA.items(_SCHEMA.field(protocols, "port-ranges"))
        start = _SCHEMA.field(port_ranges, "start")
        assert _SCHEMA.base_type(start) in ("number", "integer")

    def test_last_modified_is_string_location(self) -> None:
        catalog = _SCHEMA.field(_SCHEMA.root, "catalog")
        metadata = _SCHEMA.field(catalog, "metadata")
        assert _SCHEMA.base_type(_SCHEMA.field(metadata, "last-modified")) == "string"

    def test_hash_algorithm_is_string_location(self) -> None:
        catalog = _SCHEMA.field(_SCHEMA.root, "catalog")
        bm = _SCHEMA.field(catalog, "back-matter")
        resources = _SCHEMA.items(_SCHEMA.field(bm, "resources"))
        rlinks = _SCHEMA.items(_SCHEMA.field(resources, "rlinks"))
        hashes = _SCHEMA.items(_SCHEMA.field(rlinks, "hashes"))
        assert _SCHEMA.base_type(_SCHEMA.field(hashes, "algorithm")) == "string"

    def test_as_is_is_boolean_location(self) -> None:
        profile = _SCHEMA.field(_SCHEMA.root, "profile")
        merge = _SCHEMA.field(profile, "merge")
        assert _SCHEMA.base_type(_SCHEMA.field(merge, "as-is")) == "boolean"

    def test_no_tie_break_decides_a_location(self) -> None:
        # The resolver takes the first union branch that declares a key, and
        # folds a multi-type location by priority. Against the pinned schema
        # neither rule may decide a result, so a pin move that makes one decide
        # fails here (design Decision 1).
        multi_type: list[str] = []
        split_key: list[str] = []
        pending: list[Any] = [_SCHEMA.root, *_SCHEMA.defs.values()]
        seen: set[int] = set()
        while pending:
            node = pending.pop()
            if isinstance(node, list):
                pending.extend(node)
                continue
            if not isinstance(node, dict) or id(node) in seen:
                continue
            seen.add(id(node))
            pending.extend(node.values())
            locations = list(node.get("properties", {}).items())
            if "items" in node:
                locations.append(("[]", node["items"]))
            for key, sub in locations:
                if len(_SCHEMA.scalar_types(sub)) > 1:
                    multi_type.append(key)
            if "anyOf" in node or "oneOf" in node:
                by_key: dict[str, set[str]] = {}
                for branch in _SCHEMA.branches(node):
                    props = _SCHEMA.deref(branch).get("properties", {})
                    for key, sub in props.items():
                        base = _SCHEMA.base_type(sub)
                        if base is not None:
                            by_key.setdefault(key, set()).add(base)
                split_key += [k for k, types in by_key.items() if len(types) > 1]
        assert not multi_type, f"locations with more than one scalar type: {multi_type}"
        assert not split_key, f"union keys with two scalar types: {split_key}"


# --- Task 2.2: scalar typing (YML-004.01 .. YML-004.10) --------------------


def _component_with_start(start: str) -> str:
    return textwrap.dedent(
        f"""\
        component-definition:
          uuid: 7d2b6c1e-3f4a-4b5c-8d6e-9f0a1b2c3d43
          metadata:
            title: T
            last-modified: 2024-01-02T03:04:05Z
            version: "1.0"
            oscal-version: 1.2.3
          components:
            - uuid: 7d2b6c1e-3f4a-4b5c-8d6e-9f0a1b2c3d44
              type: service
              title: S
              description: d
              protocols:
                - name: https
                  port-ranges:
                    - {{start: {start}, end: 443}}
        """
    )


def _profile_with_as_is(value: str) -> str:
    return textwrap.dedent(
        f"""\
        profile:
          uuid: 7d2b6c1e-3f4a-4b5c-8d6e-9f0a1b2c3d41
          metadata:
            title: T
            last-modified: 2024-01-02T03:04:05Z
            version: "1.0"
            oscal-version: 1.2.3
          imports:
            - href: https://example.com/c.json
              include-all: {{}}
          merge:
            as-is: {value}
        """
    )


START_LOCATION = (
    "$['component-definition']['components'][0]['protocols'][0]"
    "['port-ranges'][0]['start']"
)
END_LOCATION = START_LOCATION.replace("['start']", "['end']")


def _parse_errors(text: str) -> list[dict[str, Any]]:
    with pytest.raises(OscalParseError) as info:
        parse_oscal_yaml(text)
    assert info.value.limit is None
    return list(info.value.errors)


class TestEveryBadScalarIsReported:
    """Issue #36: PRS-006 needs an entry for each failure, not the first."""

    def test_two_bad_numbers_give_two_entries(self) -> None:
        text = _component_with_start("0x10").replace("end: 443", "end: 0x20")
        errors = _parse_errors(text)
        assert [e["type"] for e in errors] == ["yaml_number_grammar"] * 2
        assert [e["location"] for e in errors] == [START_LOCATION, END_LOCATION]
        assert [e["input"] for e in errors] == ["0x10", "0x20"]
        assert all(e["line"] and e["column"] for e in errors)
        assert errors[0]["line"] == errors[1]["line"]
        assert errors[0]["column"] < errors[1]["column"]

    def test_schema_failures_are_merged_with_the_yaml_entries(self) -> None:
        # A missing required field is a schema entry of the JSON step.
        text = _component_with_start("0x10").replace("      description: d\n", "")
        errors = _parse_errors(text)
        assert [e["type"] for e in errors] == ["yaml_number_grammar", "missing"]
        yaml_entry, schema_entry = errors
        # Both entries hold a Normalized Path. A missing member has the path of
        # the object that holds it.
        assert yaml_entry["location"] == START_LOCATION
        assert schema_entry["location"] == "$['component-definition']['components'][0]"
        assert yaml_entry["line"]
        assert "line" not in schema_entry
        with pytest.raises(OscalParseError, match="2 validation error"):
            parse_oscal_yaml(text)

    def test_the_stand_in_adds_no_entry_of_its_own(self) -> None:
        errors = _parse_errors(_component_with_start("0x10"))
        assert len(errors) == 1

    @pytest.mark.parametrize("bad", ["yes", "True", "TRUE", "1", "on", "'false '"])
    def test_a_bad_boolean_is_one_entry(self, bad: str) -> None:
        (entry,) = _parse_errors(_profile_with_as_is(bad))
        assert entry["type"] == "yaml_boolean_grammar"
        assert entry["location"] == "$['profile']['merge']['as-is']"

    def test_a_bad_boolean_merges_with_a_schema_entry(self) -> None:
        # The pinned schema has one boolean location (`merge.as-is`) and one
        # number location pair (`port-ranges`), in different document types, so
        # a bad boolean and a bad number cannot share one document.
        text = _profile_with_as_is("yes").replace("title: T", "title: 5\n    x: 1")
        types = [e["type"] for e in _parse_errors(text)]
        assert types[0] == "yaml_boolean_grammar"
        assert "extra_forbidden" in types[1:]

    def test_a_bad_boolean_gives_no_constraint_entry(self) -> None:
        # The JSON step reads a stand-in for the bad boolean, so the text meets
        # the schema. It also holds a property name that the constraint manifest
        # rejects, and the parse error holds no entry for that (PRS-015).
        text = _profile_with_as_is("yes").replace(
            "title: T", "title: T\n    props:\n      - {name: bogus, value: v}"
        )
        assert [e["type"] for e in _parse_errors(text)] == ["yaml_boolean_grammar"]
        extra = text.replace("title: T", "title: T\n    x: 1")
        types = [e["type"] for e in _parse_errors(extra)]
        assert types[0] == "yaml_boolean_grammar"
        assert "extra_forbidden" in types[1:]
        assert "constraint_failure" not in types

    def test_a_bad_scalar_behind_an_alias_gets_an_entry_for_each_use(self) -> None:
        text = _component_with_start("&n 0x10").replace("end: 443", "end: *n")
        errors = _parse_errors(text)
        assert [e["type"] for e in errors] == ["yaml_number_grammar"] * 2
        assert [e["location"] for e in errors] == [START_LOCATION, END_LOCATION]
        assert [e["input"] for e in errors] == ["0x10", "0x10"]

    def test_a_limit_later_in_the_walk_leaves_one_entry(self) -> None:
        # A bad scalar comes first. The digit limit then stops the walk, and the
        # error holds the limit entry alone.
        text = _component_with_start("0x10").replace(
            "end: 443", "end: " + "9" * (JSON_DIGIT_LIMIT + 1)
        )
        with pytest.raises(OscalParseError) as info:
            parse_oscal_yaml(text)
        assert info.value.limit == "json_digits"
        (entry,) = info.value.errors
        assert entry["type"] == "json_digit_limit"
        assert entry["location"] == END_LOCATION

    def test_the_depth_limit_later_in_the_walk_leaves_one_entry(self) -> None:
        deep = "[" * (DEPTH_LIMIT + 1) + "]" * (DEPTH_LIMIT + 1)
        text = _component_with_start("0x10") + f"  back-matter: {deep}\n"
        with pytest.raises(OscalParseError) as info:
            parse_oscal_yaml(text)
        assert info.value.limit == "yaml_depth"
        assert len(info.value.errors) == 1

    def test_a_limit_from_the_json_step_leaves_one_entry(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        limit = OscalParseError(
            "limit", errors=[{"type": "json_depth_limit"}], limit="json_depth"
        )

        def fail(
            _text: str, *, check_duplicate_keys: bool, check_constraints: bool
        ) -> None:
            assert check_duplicate_keys is False
            # The text holds stand-ins for the bad scalars: no constraint result.
            assert check_constraints is False
            raise limit

        monkeypatch.setattr(_yaml_loader, "_parse_json", fail)
        with pytest.raises(OscalParseError) as info:
            parse_oscal_yaml(_component_with_start("0x10"))
        assert info.value is limit
        assert len(info.value.errors) == 1

    def test_message_counts_the_entries(self) -> None:
        text = _component_with_start("0x10").replace("end: 443", "end: 0x20")
        with pytest.raises(OscalParseError, match="2 validation error"):
            parse_oscal_yaml(text)

    def test_many_bad_scalars_and_schema_errors_are_fast(self) -> None:
        # 10,000 components, each with two bad numbers and no description:
        # 20,000 YAML entries and 10,000 schema entries.
        count = 10_000
        item = (
            "  - {uuid: 7d2b6c1e-3f4a-4b5c-8d6e-9f0a1b2c3d44, type: service, "
            "title: S, protocols: [{name: p, "
            "port-ranges: [{start: 0x1, end: 0x2}]}]}\n"
        )
        head = _component_with_start("1").split("  components:")[0]
        text = head + "  components:\n" + item * count
        started = time.perf_counter()
        errors = _parse_errors(text)
        elapsed = time.perf_counter() - started
        kinds = [e["type"] for e in errors]
        assert kinds.count("yaml_number_grammar") == 2 * count
        assert kinds.count("missing") == count
        assert len(errors) == 3 * count
        assert elapsed < 10, elapsed


class TestScalarTyping:
    def test_number_form_at_string_location_stays_string(self) -> None:
        # YML-004.01.
        assert (
            _metadata("props: [{name: a, ns: urn:x, value: 1.0}]")["props"][0]["value"]
            == "1.0"
        )

    def test_boolean_form_at_string_location_stays_string(self) -> None:
        # YML-004.03.
        assert (
            _metadata("props: [{name: a, ns: urn:x, value: yes}]")["props"][0]["value"]
            == "yes"
        )

    def test_null_forms_at_string_location(self) -> None:
        # YML-004.04: plain null, ~, and empty keep their text.
        md = _metadata(
            """\
            props:
              - {name: a, ns: urn:x, value: x, remarks: null}
              - {name: b, ns: urn:x, value: y, remarks: ~}
              - {name: c, ns: urn:x, value: z, remarks: }
            """
        )
        assert [p["remarks"] for p in md["props"]] == ["null", "~", ""]

    def test_scalar_tag_ignored_at_string_location(self) -> None:
        # YML-004.05: !!int 7 at a string location is the string "7".
        assert (
            _metadata("props: [{name: a, ns: urn:x, value: !!int 7}]")["props"][0][
                "value"
            ]
            == "7"
        )

    def test_quoted_scalar_at_number_location_is_number(self) -> None:
        # YML-004.06.
        doc = parse_oscal_yaml(_component_with_start('"443"'))
        cd = _json_value(doc)["component-definition"]
        assert cd["components"][0]["protocols"][0]["port-ranges"][0]["start"] == 443

    @pytest.mark.parametrize("bad", ["0x1BB", "+443", "007", "1.", ".5", "1e"])
    def test_bad_number_form_is_a_located_grammar_error(self, bad: str) -> None:
        # YML-004.07, YML-004.10, YML-010.01.
        entry = _yaml_error(_component_with_start(bad))
        assert entry["type"] == "yaml_number_grammar"
        assert entry["location"] == START_LOCATION
        assert entry["input"] == bad

    def test_boolean_location_rejects_non_boolean_text(self) -> None:
        # YML-004.08.
        entry = _yaml_error(_profile_with_as_is("yes"))
        assert entry["type"] == "yaml_boolean_grammar"
        assert entry["location"] == "$['profile']['merge']['as-is']"

    def test_true_at_boolean_location_is_boolean(self) -> None:
        merge = _json_value(parse_oscal_yaml(_profile_with_as_is("true")))["profile"][
            "merge"
        ]
        assert merge["as-is"] is True

    def test_alias_is_read_at_its_own_location(self) -> None:
        # YML-009.01: one anchored scalar is a number at `start` and a string at
        # a property `value`.
        text = (
            _component_with_start("&n 443")
            + "      props: [{name: p, ns: urn:x, value: *n}]\n"
        )
        cd = _json_value(parse_oscal_yaml(text))["component-definition"]["components"][
            0
        ]
        assert cd["protocols"][0]["port-ranges"][0]["start"] == 443
        assert cd["props"][0]["value"] == "443"


class TestErrorEntryShape:
    def test_yaml_and_pydantic_entries_share_keys(self) -> None:
        # Task 2.7: one loop handles both kinds of entry.
        grammar = _yaml_error(_component_with_start("0x1BB"))
        with pytest.raises(OscalParseError) as info:
            parse_oscal_yaml(HEAD + "    colour: blue\n")
        pydantic_entry = info.value.errors[0]
        for entry in (grammar, pydantic_entry):
            assert isinstance(entry["type"], str)
            assert isinstance(entry["location"], str)
            assert isinstance(entry["msg"], str)
            assert "input" in entry
        line = _component_with_start("0x1BB").splitlines()[15]
        assert (grammar["line"], grammar["column"]) == (16, line.index("0x1BB") + 1)


# --- Task 2.3: structure rules -----------------------------------------------


class TestStructureRules:
    def test_duplicate_key_is_parse_error(self) -> None:
        # YML-003.
        entry = _yaml_error(HEAD + "    title: B\n")
        assert entry["type"] == "yaml_duplicate_key"
        assert entry["location"] == "$['catalog']['metadata']['title']"

    def test_same_text_keys_are_parse_error(self) -> None:
        # YML-003.03: a plain key and its quoted form share the same text.
        assert _yaml_error(HEAD + '    "title": B\n')["type"] == "yaml_duplicate_key"

    def test_aliased_key_with_same_text_is_parse_error(self) -> None:
        text = HEAD.replace("title: T", "title: &k title") + "    *k : B\n"
        assert _yaml_error(text)["type"] == "yaml_duplicate_key"

    def test_non_scalar_key_is_parse_error(self) -> None:
        # YML-003.02.
        assert (
            _yaml_error("catalog:\n  ? [a, b]\n  : c\n")["type"]
            == "yaml_key_not_scalar"
        )

    def test_merge_key_is_unknown_field(self) -> None:
        # YML-009.04: << is an ordinary key, so Pydantic rejects it as unknown.
        with pytest.raises(OscalParseError) as info:
            parse_oscal_yaml(HEAD + "    <<: {title: X}\n")
        assert [(e["type"], e["location"]) for e in info.value.errors] == [
            ("extra_forbidden", "$['catalog']['metadata']")
        ]

    def test_omap_tag_reads_as_array(self) -> None:
        # YML-009.03.
        doc = parse_oscal_yaml(
            HEAD + "  back-matter:\n    resources: !!omap\n"
            "      - uuid: 7d2b6c1e-3f4a-4b5c-8d6e-9f0a1b2c3d43\n"
        )
        assert isinstance(_json_value(doc)["catalog"]["back-matter"]["resources"], list)

    def test_alias_inside_own_anchored_node_is_parse_error(self) -> None:
        # YML-009.02.
        text = HEAD.replace("  metadata:", "  metadata: &m") + "    extra: *m\n"
        assert _yaml_error(text)["type"] == "yaml_alias_cycle"

    def test_undefined_alias_is_parse_error(self) -> None:
        assert (
            _yaml_error(HEAD + "    remarks: *nope\n")["type"] == "yaml_undefined_alias"
        )

    def test_later_anchor_redefines_an_earlier_one(self) -> None:
        # YAML 1.2: an alias refers to the most recent node with its anchor.
        md = _metadata(
            "remarks: &r first\nprops: [{name: &r a, ns: urn:x, value: *r}]\n"
        )
        assert md["props"][0]["value"] == "a"


# --- Task 2.4: input-stream rules (YML-002) --------------------------------


class TestStreamRules:
    def test_invalid_utf8_is_parse_error(self) -> None:
        entry = _yaml_error(b"catalog:\n  \xff\xfe\n")
        assert entry["type"] == "yaml_encoding"
        assert (entry["line"], entry["column"]) == (2, 3)

    def test_utf16_bytes_are_rejected(self) -> None:
        # YML-002.04.
        assert _yaml_error(HEAD.encode("utf-16"))["type"] == "yaml_encoding"

    def test_no_document_is_parse_error(self) -> None:
        # YML-002.03.
        assert (
            _yaml_error("# only a comment\n")["msg"] == "YAML input holds no document"
        )

    def test_two_documents_is_parse_error(self) -> None:
        # YML-002.02.
        entry = _yaml_error(HEAD + "---\n" + HEAD)
        assert entry["msg"] == "YAML input holds more than one document"

    def test_syntax_error_is_parse_error(self) -> None:
        # YML-002.01.
        assert _yaml_error("catalog: [a, b\n")["type"] == "yaml_syntax"

    def test_nul_character_is_parse_error(self) -> None:
        # Task 9.1: the pure-Python parser rejects a NUL when it is created.
        _yaml_error(HEAD.replace("title: T", "title: a\x00b"))

    def test_lone_surrogate_in_text_is_parse_error(self) -> None:
        # Task 9.1: libyaml rejects a lone surrogate when it encodes the text.
        _yaml_error(HEAD.replace("title: T", "title: a\ud800b"))

    @pytest.mark.parametrize(
        ("data", "line", "column"),
        [
            (b"catalog:\r  \xff\n", 2, 3),
            (b"catalog:\r\n  \xff\n", 2, 3),
            (b"title: \xc3\xa9 \xff\n", 1, 10),
        ],
        ids=["cr", "crlf", "multibyte"],
    )
    def test_encoding_error_names_the_character_position(
        self, data: bytes, line: int, column: int
    ) -> None:
        # Task 9.4: lines break at LF, CR, and CRLF; columns count characters.
        entry = _yaml_error(data)
        assert (entry["line"], entry["column"]) == (line, column)

    @pytest.mark.parametrize("version", ["1.1", "1.2"])
    def test_supported_version_directive_reads_as_yaml_1_2(self, version: str) -> None:
        # YAML 1.2.2 section 6.8.1: a 1.2 processor accepts a 1.1 document.
        text = f"%YAML {version}\n---\n" + HEAD.replace("title: T", "title: yes")
        md = _json_value(parse_oscal_yaml(text))["catalog"]["metadata"]
        assert md["title"] == "yes"

    @pytest.mark.parametrize("version", ["1.0", "1.3", "2.0"])
    def test_other_version_directive_is_parse_error(self, version: str) -> None:
        # Task 9.3: both parsers reject it, so the result does not depend on
        # the installed parser.
        assert _yaml_error(f"%YAML {version}\n---\n{HEAD}")["type"] == "yaml_version"

    def test_surrogate_escape_is_parse_error(self) -> None:
        # Task 9.3: a surrogate is not a Unicode scalar value.
        _yaml_error(HEAD.replace("title: T", 'title: "\\ud83d\\ude00"'))

    def test_astral_escape_is_the_character(self) -> None:
        md = _metadata('remarks: "\\U0001F600"\n')
        assert md["remarks"] == "\U0001f600"


class TestMessageLength:
    """Task 9.2: a message quotes a bounded part of the input."""

    BIG = "9" * 2_000_000

    def test_number_grammar_message_is_short(self) -> None:
        text = _component_with_start("+" + self.BIG)
        with pytest.raises(OscalParseError) as info:
            parse_oscal_yaml(text)
        assert len(str(info.value)) < 300
        assert info.value.errors[0]["input"] == "+" + self.BIG

    def test_duplicate_key_message_is_short(self) -> None:
        key = "k" + self.BIG
        with pytest.raises(OscalParseError) as info:
            # An explicit key: YAML caps an implicit key at 1024 characters.
            parse_oscal_yaml(HEAD + f"    ? {key}\n    : a\n    ? {key}\n    : b\n")
        assert len(str(info.value)) < 300
        assert info.value.errors[0]["type"] == "yaml_duplicate_key"

    def test_undefined_anchor_message_is_short(self) -> None:
        with pytest.raises(OscalParseError) as info:
            parse_oscal_yaml(HEAD + f"    remarks: *a{self.BIG}\n")
        assert len(str(info.value)) < 300
        assert info.value.errors[0]["type"] == "yaml_undefined_alias"


# --- Task 2.6: YAML 1.1 line-break characters are content -----------------

BREAKS = ["\x85", "\u2028", "\u2029"]


class TestYaml11LineBreaks:
    @pytest.mark.parametrize("ch", BREAKS)
    @pytest.mark.parametrize(
        "form",
        ["plain", "single", "double", "literal", "key"],
    )
    def test_character_is_content(self, ch: str, form: str) -> None:
        text = {
            "plain": f"a: x{ch}y\n",
            "single": f"a: 'x{ch}y'\n",
            "double": f'a: "x{ch}y"\n',
            "literal": f"a: |\n  x{ch}y\n",
            "key": f"x{ch}y: a\n",
        }[form]
        expected = {"key": {f"x{ch}y": "a"}, "literal": {"a": f"x{ch}y\n"}}.get(
            form, {"a": f"x{ch}y"}
        )
        assert json.loads(to_json_text(text)) == expected

    @pytest.mark.parametrize("ch", BREAKS)
    def test_parse_equals_the_json_path(self, ch: str) -> None:
        # YML-005: the YAML result equals the JSON result for the same value.
        text = HEAD.replace("title: T", f"title: 'a{ch}b'")
        json_text = MINIMAL_CATALOG_JSON.replace('"T"', json.dumps(f"a{ch}b"))
        assert _json_value(parse_oscal_yaml(text)) == _json_value(
            ob.parse_oscal(json_text)
        )

    def test_escape_that_names_a_private_use_character_keeps_it(self) -> None:
        text = 'a: "\\uE000"\nb: "x\x85y"\nc: "\\U0000E001"\n'
        assert json.loads(to_json_text(text)) == {
            "a": "\ue000",
            "b": "x\x85y",
            "c": "\ue001",
        }

    def test_raw_private_use_characters_survive(self) -> None:
        text = "a: \ue000\ue001\ue002\nb: x\u2028y\n"
        assert json.loads(to_json_text(text)) == {
            "a": "\ue000\ue001\ue002",
            "b": "x\u2028y",
        }

    def test_every_bmp_private_use_character_leaves_placeholders(self) -> None:
        # Task 10.3: the BMP area alone is not the whole candidate set.
        every = "".join(chr(cp) for cp in range(0xE000, 0xF900))
        assert json.loads(to_json_text(f"# {every}\na: x\x85y\n")) == {"a": "x\x85y"}

    def test_supplementary_private_use_characters_survive(self) -> None:
        text = "a: \U000f0000\U0010fffd\nb: x\u2028y\n"
        assert json.loads(to_json_text(text)) == {
            "a": "\U000f0000\U0010fffd",
            "b": "x\u2028y",
        }

    def test_no_free_placeholder_is_parse_error(self) -> None:
        # The documented placeholder limit: an input that holds every candidate.
        every = "".join(
            chr(cp) for r in _yaml_loader.PLACEHOLDER_CANDIDATES for cp in r
        )
        entry = _yaml_error(f"# {every}\nb: x\x85y\n")
        assert entry["type"] == "yaml_line_break_placeholder"
        with pytest.raises(OscalParseError) as info:
            parse_oscal_yaml(f"# {every}\nb: x\x85y\n")
        assert info.value.limit == "yaml_line_break_placeholders"


# --- Task 3.1, 3.2: parse operations ------------------------------------------


class TestParseOscalYaml:
    def test_parses_from_str(self) -> None:
        doc = parse_oscal_yaml(MINIMAL_CATALOG_YAML)
        assert _canon(_json_value(doc)) == _canon(json.loads(MINIMAL_CATALOG_JSON))

    @pytest.mark.spec("YML-005.01")
    def test_parses_from_bytes(self) -> None:
        doc = parse_oscal_yaml(MINIMAL_CATALOG_YAML.encode("utf-8"))
        assert _canon(_json_value(doc)) == _canon(json.loads(MINIMAL_CATALOG_JSON))

    def test_same_result_as_json_parse(self) -> None:
        # YML-005.02.
        yaml_doc = parse_oscal_yaml(MINIMAL_CATALOG_YAML)
        assert _json_value(yaml_doc) == _json_value(
            ob.parse_oscal(MINIMAL_CATALOG_JSON)
        )

    def test_unknown_field_is_parse_error(self) -> None:
        # YML-005.03 / PRS-004.
        with pytest.raises(OscalParseError):
            parse_oscal_yaml(HEAD + "    colour: blue\n")


class TestYamlStructure:
    @pytest.mark.spec("YML-003.01")
    def test_a_sequence_of_mappings_keeps_keys_and_item_order(self) -> None:
        text = HEAD + (
            "    props:\n"
            "      - {name: c, ns: urn:x, value: 1}\n"
            "      - {name: a, ns: urn:x, value: 2}\n"
            "      - {name: b, ns: urn:x, value: 3}\n"
        )
        value = json.loads(to_json_text(text))
        props = value["catalog"]["metadata"]["props"]
        assert isinstance(props, list)
        assert [list(p) for p in props] == [["name", "ns", "value"]] * 3
        assert [p["name"] for p in props] == ["c", "a", "b"]
        assert [p["value"] for p in props] == ["1", "2", "3"]
        assert list(value["catalog"]["metadata"]) == [
            "title",
            "last-modified",
            "version",
            "oscal-version",
            "props",
        ]
        parsed = parse_oscal_yaml(text)
        assert [p.name for p in parsed.root.catalog.metadata.props] == ["c", "a", "b"]


class TestYamlOperationSet:
    @pytest.mark.spec("YML-001.02")
    def test_the_parse_and_serialize_operations_come_together(self) -> None:
        # A binding with the YAML parse operation also has the serialize one,
        # on every import path.
        for module in (ob, ob.v1, ob_extensions, ob.v1.extensions):
            for name in ("parse_oscal_yaml", "serialize_oscal_yaml"):
                assert callable(getattr(module, name)), (module, name)
                assert name in module.__all__
        doc = parse_oscal_yaml(MINIMAL_CATALOG_YAML)
        assert _json_value(parse_oscal_yaml(serialize_oscal_yaml(doc))) == _json_value(
            doc
        )


class TestParseOscalYamlFile:
    @pytest.mark.spec("YML-006.01")
    def test_parses_existing_file(self, tmp_path) -> None:
        path = tmp_path / "catalog.yaml"
        path.write_text(MINIMAL_CATALOG_YAML, encoding="utf-8")
        assert _canon(_json_value(parse_oscal_yaml_file(path))) == _canon(
            json.loads(MINIMAL_CATALOG_JSON)
        )
        assert _json_value(parse_oscal_yaml_file(str(path)))["catalog"]

    @pytest.mark.spec("YML-006.02")
    def test_missing_file_reports_not_found(self, tmp_path) -> None:
        # YML-006 / PRS-002: not-found is distinct from the parse error.
        missing = tmp_path / "nope.yaml"
        with pytest.raises(FileNotFoundError) as info:
            parse_oscal_yaml_file(missing)
        assert str(missing) in str(info.value)
        assert not isinstance(info.value, OscalParseError)

    def test_directory_reports_read_error(self, tmp_path) -> None:
        # ERR-012: a read failure that is not a missing path is a read error.
        with pytest.raises(OscalReadError) as info:
            parse_oscal_yaml_file(tmp_path)
        assert str(tmp_path) in str(info.value)


# --- Task 3.3: serialize_oscal_yaml -------------------------------------------


def _values(value: Any) -> list[Any]:
    pending, out = [value], []
    while pending:
        v = pending.pop()
        out.append(v)
        if isinstance(v, dict):
            pending.extend(v.values())
        elif isinstance(v, list):
            pending.extend(v)
    return out


class TestSerializeOscalYaml:
    @pytest.mark.spec("YML-008.03")
    def test_absent_optional_fields_are_not_written(self) -> None:
        loaded = yaml.safe_load(serialize_oscal_yaml(parse_oscal_yaml(HEAD)))
        assert set(loaded) == {"catalog"}
        assert set(loaded["catalog"]) == {"uuid", "metadata"}
        assert set(loaded["catalog"]["metadata"]) == {
            "title",
            "last-modified",
            "version",
            "oscal-version",
        }

    def test_version_string_survives_round_trip(self) -> None:
        # YML-008.02.
        out = serialize_oscal_yaml(
            parse_oscal_yaml(MINIMAL_CATALOG_YAML.replace('"1.0"', "1.0"))
        )
        assert (
            _json_value(parse_oscal_yaml(out))["catalog"]["metadata"]["version"]
            == "1.0"
        )

    @pytest.mark.spec("YML-008.03")
    def test_output_holds_no_null(self) -> None:
        # YML-008.03: the loaded output holds no None at any depth, including
        # for a document whose string values spell `null`.
        doc = parse_oscal_yaml(
            HEAD + "    props: [{name: a, ns: urn:x, value: null, remarks: ~}]\n"
        )
        loaded = yaml.safe_load(serialize_oscal_yaml(doc))
        assert None not in _values(loaded)

    @pytest.mark.parametrize("ch", BREAKS)
    def test_line_break_character_survives_round_trip(self, ch: str) -> None:
        doc = parse_oscal_yaml(HEAD.replace("title: T", f"title: 'a{ch}b'"))
        out = serialize_oscal_yaml(doc)
        assert ch not in out, "the character must be written as an escape"
        title = _json_value(parse_oscal_yaml(out))["catalog"]["metadata"]["title"]
        assert title == f"a{ch}b"
        assert yaml.safe_load(out)["catalog"]["metadata"]["title"] == f"a{ch}b"


# --- Tasks 4.1, 6.1, 8.1: resource limits -------------------------------------

NODE_LIMIT_MSG = re.escape(f"limit of {ALIAS_NODE_LIMIT:,} nodes")
CHAR_LIMIT_MSG = re.escape(f"limit of {ALIAS_CHAR_LIMIT:,} characters")
DEPTH_LIMIT_MSG = re.escape(f"depth limit of {DEPTH_LIMIT}")


def _wide_alias(width: int, copies: int) -> str:
    """Anchor a sequence of ``width`` scalars and repeat it ``copies`` times.

    Each copy charges ``width + 1`` nodes. The copies sit at string locations,
    so Pydantic reports one error per copy, not one per scalar.
    """
    items = ", ".join(["x"] * width)
    lines = [HEAD, f"    remarks: &w [{items}]\n", "    props:\n"]
    # Each property differs in its value, so no uniqueness constraint fails.
    lines += [
        f"      - {{name: n, ns: urn:x, value: v{i}, remarks: *w}}\n"
        for i in range(copies)
    ]
    return "".join(lines)


def _scalar_alias(size: int, copies: int) -> str:
    """Anchor one scalar of ``size`` characters and repeat it ``copies`` times."""
    lines = [HEAD, f"    remarks: &s {'x' * size}\n", "    props:\n"]
    lines += [
        f"      - {{name: n, ns: urn:x, value: v{i}, remarks: *s}}\n"
        for i in range(copies)
    ]
    return "".join(lines)


def _nested_alias(levels: int, width: int = 10) -> str:
    """A billion-laughs input: each level repeats the level below ``width`` times."""
    lines = [HEAD, "    a0: &a0 [x]\n"]
    for i in range(1, levels + 1):
        refs = ", ".join([f"*a{i - 1}"] * width)
        lines.append(f"    a{i}: &a{i} [{refs}]\n")
    return "".join(lines)


def _nested(depth: int) -> str:
    """A catalog whose `remarks` holds sequences nested to node depth ``depth``.

    Three mappings hold the value of `remarks`: the root, the `catalog` value,
    and the `metadata` value. So the outermost sequence is at depth 3, and the
    innermost one is at depth ``depth``.
    """
    n = depth - 2
    return HEAD + "    remarks: " + "[" * n + "]" * n + "\n"


def _not_a_limit(text: str) -> None:
    """Parse ``text`` and require that no YAML-layer limit rejects it."""
    errors: list[Any] = []
    try:
        parse_oscal_yaml(text)
    except OscalParseError as exc:
        errors = exc.errors
    kinds = {e.get("type") for e in errors}
    assert not kinds & {"yaml_alias_budget", "yaml_depth_limit"}, errors


class TestAliasBudget:
    def test_scalar_alias_bomb_is_rejected_by_the_character_limit(self) -> None:
        # 14 KB of input repeats a 10,000-character scalar 101 times.
        text = _scalar_alias(10_000, 101)
        assert len(text) < 16_000
        with pytest.raises(OscalParseError, match=CHAR_LIMIT_MSG) as info:
            parse_oscal_yaml(text)
        # The entry names the anchored scalar that the 101st alias repeats.
        entry = info.value.errors[0]
        assert (entry["line"], entry["column"]) == (8, 14)
        assert entry["location"] == "$['catalog']['metadata']['props'][100]['remarks']"

    def test_large_scalar_alias_bomb_is_rejected(self) -> None:
        with pytest.raises(OscalParseError, match=CHAR_LIMIT_MSG):
            parse_oscal_yaml(_scalar_alias(10_000, 5_000))

    def test_scalar_aliases_within_the_character_limit_parse(self) -> None:
        md = _json_value(parse_oscal_yaml(_scalar_alias(10_000, 99)))["catalog"][
            "metadata"
        ]
        assert len(md["props"]) == 99
        assert md["props"][0]["remarks"] == "x" * 10_000

    @pytest.mark.spec("PRS-010.03")
    def test_nested_collection_alias_bomb_is_rejected_by_the_node_limit(self) -> None:
        # 30 levels of 10 copies each: about 10**30 nodes from 3 KB of input.
        text = _nested_alias(30)
        assert len(text) < 4_000
        with pytest.raises(OscalParseError, match=NODE_LIMIT_MSG):
            parse_oscal_yaml(text)

    def test_collection_aliases_past_the_node_limit_are_rejected(self) -> None:
        # 101 copies of a 1,000-node sequence charge 101,000 nodes.
        with pytest.raises(OscalParseError, match=NODE_LIMIT_MSG) as info:
            parse_oscal_yaml(_wide_alias(999, 101))
        entry = info.value.errors[0]
        assert entry["type"] == "yaml_alias_budget"
        # The 101st copy passes the limit inside the anchored sequence on line 8.
        assert entry["line"] == 8
        assert entry["location"].startswith("$['catalog']['metadata']['props'][100]")

    def test_collection_aliases_within_the_node_limit_are_not_rejected(self) -> None:
        # 99 copies of a 1,000-node sequence charge 99,000 nodes.
        _not_a_limit(_wide_alias(999, 99))

    def test_alias_to_a_collection_of_about_one_hundred_entries_parses(self) -> None:
        items = "".join(
            f"      - {{name: n{i}, ns: urn:x, value: v}}\n" for i in range(100)
        )
        resources = "".join(
            f"    - uuid: 7d2b6c1e-3f4a-4b5c-8d6e-9f0a1b2c3d5{i}\n      props: *p\n"
            for i in range(3)
        )
        text = (
            HEAD
            + "    props: &p\n"
            + items
            + "  back-matter:\n    resources:\n"
            + resources
        )
        bm = _json_value(parse_oscal_yaml(text))["catalog"]["back-matter"]
        assert [len(r["props"]) for r in bm["resources"]] == [100, 100, 100]

    def test_content_without_aliases_does_not_charge_the_budget(self) -> None:
        # 2,000 written props hold more nodes and characters than the alias
        # limits would admit through aliases, and they parse.
        filler = "y" * 600
        items = "".join(
            f"      - {{name: n{i}, ns: urn:x, value: '{filler}'}}\n"
            for i in range(2_000)
        )
        assert len(items) > ALIAS_CHAR_LIMIT
        md = _json_value(parse_oscal_yaml(HEAD + "    props:\n" + items))["catalog"][
            "metadata"
        ]
        assert len(md["props"]) == 2_000


class TestLimitIdentifier:
    """The ``limit`` of a YAML limit error (spec error-tests)."""

    @staticmethod
    def _limit(text: str) -> str | None:
        with pytest.raises(OscalParseError) as info:
            parse_oscal_yaml(text)
        limit: str | None = info.value.limit
        return limit

    def test_alias_node_limit(self) -> None:
        assert self._limit(_wide_alias(999, 101)) == "yaml_alias_nodes"

    def test_alias_character_limit_within_the_node_limit(self) -> None:
        # 101 aliases charge 101 nodes, far below the node limit.
        assert self._limit(_scalar_alias(10_000, 101)) == "yaml_alias_characters"

    def test_depth_limit(self) -> None:
        assert self._limit(_nested(DEPTH_LIMIT + 1)) == "yaml_depth"

    def test_a_failure_that_is_not_a_limit_has_no_limit(self) -> None:
        text = HEAD + "    remarks: &a [*a]\n"
        assert self._limit(text) is None


class TestDepthLimit:
    def test_input_at_the_depth_limit_is_not_rejected_for_depth(self) -> None:
        assert json.loads(to_json_text(_nested(DEPTH_LIMIT)))
        _not_a_limit(_nested(DEPTH_LIMIT))

    def test_input_past_the_depth_limit_is_rejected(self) -> None:
        with pytest.raises(OscalParseError, match=DEPTH_LIMIT_MSG) as info:
            parse_oscal_yaml(_nested(DEPTH_LIMIT + 1))
        entry = info.value.errors[0]
        assert entry["type"] == "yaml_depth_limit"
        # The innermost `[` sits at depth 129, column 14 + 126 on line 8.
        assert (entry["line"], entry["column"]) == (8, 14 + DEPTH_LIMIT - 2)

    def test_very_deep_input_is_rejected_by_the_documented_limit(self) -> None:
        # No stack limit of the runtime rejects it first (PRS-010).
        with pytest.raises(OscalParseError, match=DEPTH_LIMIT_MSG):
            parse_oscal_yaml(_nested(100_000))

    def test_block_style_deep_input_is_rejected_by_the_documented_limit(self) -> None:
        text = "".join(f"{' ' * i}k:\n" for i in range(2_000)) + " " * 2_000 + "k: v\n"
        with pytest.raises(OscalParseError, match=DEPTH_LIMIT_MSG):
            parse_oscal_yaml(text)

    def test_aliases_that_nest_past_the_limit_are_rejected(self) -> None:
        # The anchored value nests 100 levels, and the alias sits 100 levels
        # deep. Each is within the limit, and the expanded value is not.
        inner = "[" * 100 + "]" * 100
        outer = "[" * 100 + "*d" + "]" * 100
        text = HEAD + f"    remarks: &d {inner}\n    x: {outer}\n"
        assert json.loads(to_json_text(HEAD + f"    remarks: &d {inner}\n"))
        with pytest.raises(OscalParseError, match=DEPTH_LIMIT_MSG) as info:
            parse_oscal_yaml(text)
        # The path names the alias use. The mark names the anchored node that
        # passes the limit there, on line 8.
        entry = info.value.errors[0]
        assert entry["location"].startswith("$['catalog']['metadata']['x']")
        assert entry["line"] == 8
        # The expanded depth is checked in `emit`, not at the compose stage.
        assert info.value.limit == "yaml_depth"


class TestJsonDigitLimit:
    """The JSON digit limit on the YAML path (PRS-010, design D2a)."""

    def _position(self, text: str, token: str) -> tuple[int, int]:
        """Return the 1-based line and column of ``token`` in ``text``."""
        offset = text.index(token)
        line = text.count("\n", 0, offset) + 1
        return line, offset - text.rfind("\n", 0, offset)

    def test_number_past_the_limit_names_the_limit_at_its_yaml_location(
        self, tmp_path: Path
    ) -> None:
        digits = "9" * (JSON_DIGIT_LIMIT + 1)
        text = _component_with_start(digits)
        path = tmp_path / "doc.yaml"
        path.write_text(text, encoding="utf-8")
        for parse in (parse_oscal_yaml, lambda _: parse_oscal_yaml_file(path)):
            with pytest.raises(OscalParseError) as info:
                parse(text)
            (entry,) = info.value.errors
            assert entry["type"] == "json_digit_limit"
            assert info.value.limit == "json_digits"
            assert entry["msg"] == str(info.value) == JSON_DIGIT_LIMIT_MSG
            assert entry["input"] is None
            assert (entry["line"], entry["column"]) == self._position(text, digits)
            assert entry["location"] == START_LOCATION

    def test_sign_does_not_count(self) -> None:
        digits = "-" + "9" * JSON_DIGIT_LIMIT
        with pytest.raises(OscalParseError) as info:
            parse_oscal_yaml(_component_with_start(digits))
        # A negative start fails the schema minimum, not the digit limit.
        assert "json_digit_limit" not in {e["type"] for e in info.value.errors}

    def test_number_at_the_limit_parses(self) -> None:
        digits = "9" * JSON_DIGIT_LIMIT
        doc = _json_value(parse_oscal_yaml(_component_with_start(digits)))
        start = doc["component-definition"]["components"][0]["protocols"][0][
            "port-ranges"
        ][0]["start"]
        assert start == int(digits)

    def test_digits_at_a_string_location_are_text(self) -> None:
        digits = "9" * 5_000
        md = _json_value(parse_oscal_yaml(HEAD.replace("title: T", f"title: {digits}")))
        assert md["catalog"]["metadata"]["title"] == digits

    def test_deep_yaml_input_names_the_yaml_depth_limit(self) -> None:
        assert DEPTH_LIMIT < JSON_DEPTH_LIMIT
        with pytest.raises(OscalParseError) as info:
            parse_oscal_yaml(_nested(JSON_DEPTH_LIMIT + 50))
        assert [e["type"] for e in info.value.errors] == ["yaml_depth_limit"]


class TestNumberBoundary:
    def test_oversized_number_is_a_parse_error_on_both_paths(self) -> None:
        # Task 6.1: a token past CPython's integer-string digit limit.
        digits = "9" * 5_000
        with pytest.raises(OscalParseError):
            parse_oscal_yaml(_component_with_start(digits))
        json_text = to_json_text(_component_with_start("443"))
        assert '"start":443' in json_text
        json_text = json_text.replace('"start":443', f'"start":{digits}')
        with pytest.raises(OscalParseError):
            ob.parse_oscal(json_text)


class TestSchemaCache:
    def test_unknown_keys_do_not_grow_the_cache(self) -> None:
        # Task 10.1: the resolver caches by schema node, never by input key.
        parse_oscal_yaml(HEAD)
        sizes = _SCHEMA.cache_sizes()
        for i in range(20):
            keys = "".join(f"    k{i}x{j}: v\n" for j in range(5_000))
            with pytest.raises(OscalParseError):
                parse_oscal_yaml(HEAD + keys)
        after = _SCHEMA.cache_sizes()
        assert after == sizes


class TestMemory:
    def test_input_without_aliases_stays_within_its_factor(self) -> None:
        # Task 9.5: the limits do not bound input without aliases, so this
        # bounds its cost per input byte. A flow sequence of one-character
        # scalars is the most node-dense input. Design: below 60 times.
        text = HEAD + "    remarks: [" + ", ".join(["x"] * 20_000) + "]\n"
        tracemalloc.start()
        try:
            to_json_text(text)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        assert peak < 60 * len(text), peak / len(text)

    @pytest.mark.parametrize(
        "text",
        [
            pytest.param(_wide_alias(999, 99), id="node-limit"),
            pytest.param(_scalar_alias(10_000, 99), id="character-limit"),
            pytest.param(_nested_alias(4), id="nested"),
        ],
    )
    def test_input_just_under_a_limit_stays_small(self, text: str) -> None:
        # The design bound: below 100 MB of traced memory at a limit.
        tracemalloc.start()
        try:
            _not_a_limit(text)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        assert peak < 100_000_000, peak


def test_large_real_catalog_without_aliases_parses(
    nist_docs: list[CorpusDoc], yaml_parser: str
) -> None:
    # SP 800-53 rev5 has 322,628 nodes and 3,963,105 characters, both past the
    # alias limits, and holds no alias (design Decision 3).
    if yaml_parser != "libyaml":
        pytest.skip("one parser is enough for the size check")
    raw = next(
        d.raw_bytes
        for d in nist_docs
        if d.rel_path.endswith("NIST_SP-800-53_rev5_catalog.json")
    )
    text = yaml.dump(json.loads(raw), Dumper=yaml.CSafeDumper, sort_keys=False)
    events = yaml.parse(text, Loader=yaml.CSafeLoader)
    assert not any(isinstance(e, yaml.AliasEvent) for e in events)
    doc = parse_oscal_yaml(text)
    expected = _json_value(ob.parse_oscal(raw))
    assert _json_value(doc) == expected
    # Task 9.6: the serializer round-trips a publication-sized catalog.
    assert _json_value(parse_oscal_yaml(serialize_oscal_yaml(doc))) == expected


# --- Typed YAML parsers (YML-007, issue #31) -----------------------------------

TYPED_YAML = {
    "catalog": ("parse_catalog_yaml", "CatalogDocument", "a Catalog"),
    "profile": ("parse_profile_yaml", "ProfileDocument", "a Profile"),
    "component-definition": (
        "parse_component_definition_yaml",
        "ComponentDefinitionDocument",
        "a Component Definition",
    ),
    "system-security-plan": (
        "parse_system_security_plan_yaml",
        "SystemSecurityPlanDocument",
        "a System Security Plan",
    ),
    "assessment-plan": (
        "parse_assessment_plan_yaml",
        "AssessmentPlanDocument",
        "an Assessment Plan",
    ),
    "assessment-results": (
        "parse_assessment_results_yaml",
        "AssessmentResultsDocument",
        "Assessment Results",
    ),
    "plan-of-action-and-milestones": (
        "parse_plan_of_action_and_milestones_yaml",
        "PlanOfActionAndMilestonesDocument",
        "a Plan of Action and Milestones",
    ),
    "mapping-collection": (
        "parse_mapping_collection_yaml",
        "MappingCollectionDocument",
        "a Mapping Collection",
    ),
}


def _typed_yaml_text(wrapper_name: str) -> str:
    """Return the YAML text of one small valid document of a wrapper type."""
    from support.model_instances import synthesize_instance

    instance = synthesize_instance(getattr(ob.v1.models, wrapper_name))
    value = json.loads(instance.model_dump_json(by_alias=True, exclude_none=True))
    if wrapper_name == "SystemSecurityPlanDocument":
        # The constraints need one by-component for each implemented requirement.
        plan = value["system-security-plan"]
        component = plan["system-implementation"]["components"][0]["uuid"]
        requirement = plan["control-implementation"]["implemented-requirements"][0]
        requirement["by-components"] = [
            {"component-uuid": component, "uuid": component, "description": "x"}
        ]
    return yaml.safe_dump(value)


class TestTypedYamlParsers:
    """YML-007: one typed YAML parser for each of the eight document types."""

    @pytest.mark.parametrize("key", TYPED_YAML)
    def test_returns_the_wrapper_of_its_type(self, key: str) -> None:
        func_name, wrapper_name, _ = TYPED_YAML[key]
        text = _typed_yaml_text(wrapper_name)
        result = getattr(ob, func_name)(text)
        assert type(result) is getattr(ob.v1.models, wrapper_name)
        assert result == parse_oscal_yaml(text).root

    @pytest.mark.parametrize("key", TYPED_YAML)
    def test_accepts_bytes(self, key: str) -> None:
        func_name, wrapper_name, _ = TYPED_YAML[key]
        text = _typed_yaml_text(wrapper_name)
        assert getattr(ob, func_name)(text.encode()) == getattr(ob, func_name)(text)

    @pytest.mark.spec("YML-007.01")
    @pytest.mark.parametrize("key", TYPED_YAML)
    def test_other_types_report_a_mismatch_naming_the_expected_type(
        self, key: str
    ) -> None:
        func_name, _, expected = TYPED_YAML[key]
        for other, (_, other_wrapper, _) in TYPED_YAML.items():
            if other == key:
                continue
            with pytest.raises(ob.OscalDocumentTypeMismatchError) as info:
                getattr(ob, func_name)(_typed_yaml_text(other_wrapper))
            assert str(info.value) == f"Document is not {expected}"
            assert isinstance(info.value, OscalParseError)

    @pytest.mark.parametrize("key", TYPED_YAML)
    def test_matches_the_typed_json_parser_message(self, key: str) -> None:
        # One narrowing helper serves both formats, so the messages agree.
        func_name = TYPED_YAML[key][0]
        json_name = func_name.removesuffix("_yaml")
        other = next(v[1] for k, v in TYPED_YAML.items() if k != key)
        other_text = _typed_yaml_text(other)
        other_json = json.dumps(yaml.safe_load(other_text))
        with pytest.raises(OscalParseError) as from_yaml:
            getattr(ob, func_name)(other_text)
        with pytest.raises(OscalParseError) as from_json:
            getattr(ob, json_name)(other_json)
        assert str(from_yaml.value) == str(from_json.value)

    @pytest.mark.parametrize("key", TYPED_YAML)
    def test_a_parse_failure_is_not_a_mismatch(self, key: str) -> None:
        func_name = TYPED_YAML[key][0]
        with pytest.raises(OscalParseError) as info:
            getattr(ob, func_name)("catalog: [")
        assert not isinstance(info.value, ob.OscalDocumentTypeMismatchError)
        assert info.value.errors[0]["type"] == "yaml_syntax"

    @pytest.mark.spec("YML-007.02")
    def test_all_eight_are_exported_from_every_path(self) -> None:
        for func_name, _, _ in TYPED_YAML.values():
            func = getattr(ob.v1.extensions.yaml_io, func_name)
            for module in (ob, ob.v1, ob.extensions, ob.v1.extensions):
                assert getattr(module, func_name) is func
                assert func_name in module.__all__


class TestNoSecondScan:
    """The YAML reader rejects duplicate keys, so the JSON step does not scan."""

    def test_the_yaml_parse_runs_no_duplicate_key_scan(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from oscal_bindings.v1 import parser

        def fail(_data: object) -> None:
            raise AssertionError

        monkeypatch.setattr(parser, "_duplicate_key_failure", fail)
        assert parse_oscal_yaml(_component_with_start("1")) is not None
        with pytest.raises(OscalParseError):
            parse_oscal_yaml(_component_with_start("0x10"))


def test_ert_006_03_a_yaml_parse_carries_the_version_property() -> None:
    """ERT-006.03: the version property comes from the derived JSON text."""
    text = HEAD.replace("oscal-version: 1.2.3", "oscal-version: 2.0.0")
    with pytest.raises(OscalParseError) as info:
        parse_oscal_yaml(text)

    assert info.value.version == ob.OscalDeclaredVersion("2.0.0", "1.2.3")


def test_yaml_scalar_failure_uses_the_json_step_version() -> None:
    """D6: a failed JSON step gives its version to the merged YAML error."""
    text = _component_with_start("0x10").replace(
        "oscal-version: 1.2.3", "oscal-version: 2.0.0"
    )
    with pytest.raises(OscalParseError) as info:
        parse_oscal_yaml(text)

    assert info.value.version == ob.OscalDeclaredVersion("2.0.0", "1.2.3")
    assert [entry["type"] for entry in info.value.errors] == [
        "yaml_number_grammar",
        "oscal_version_major",
    ]


def test_yaml_scalar_failure_uses_the_parsed_document_version() -> None:
    """D6: valid derived JSON gives the property of the YAML input."""
    text = _component_with_start("0x10").replace(
        "oscal-version: 1.2.3", "oscal-version: 1.2.2"
    )
    with pytest.raises(OscalParseError) as info:
        parse_oscal_yaml(text)

    assert info.value.version == ob.OscalDeclaredVersion("1.2.2", "1.2.3")
    assert [entry["type"] for entry in info.value.errors] == ["yaml_number_grammar"]
