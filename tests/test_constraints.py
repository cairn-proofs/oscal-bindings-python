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

"""Tests for the evaluator of the constraint manifest (#102).

The corpus cases with `expected-constraints` check the entries of the shipped
manifest (`tests/test_conformance.py`). The tests here check the binding
scenarios that the corpus does not cite, and the rules of the design: the
applicable set, the keys, the order, and the patterns. Most tests give the
evaluator a small manifest that holds only the entries that they need.
"""

from __future__ import annotations

import itertools
import re
import sys
from typing import Any

import pytest

from oscal_bindings.v1._constraints import (
    BigInt,
    Manifest,
    ManifestError,
    _Run,
    check_document,
    check_document_remote,
    check_element,
    compile_manifest,
    failure_message,
    full_match,
    json_load,
    load_manifest,
    to_rust_pattern,
)
from oscal_bindings.v1._jsonpath import And, Exists, Matches, Not, Or, QueryError
from oscal_bindings.v1._locations import normalized_path

CTX = "$['root']"


def entry(  # noqa: PLR0913
    kind: str,
    entry_id: str | None,
    target: str,
    *,
    context: str = CTX,
    elements: dict[str, list[str]] | None = None,
    reportable: bool = True,
    **extra: Any,
) -> dict[str, Any]:
    """Build one raw manifest entry."""
    return {
        "id": entry_id,
        "kind": kind,
        "level": "ERROR",
        "reportable": reportable,
        "context": {"document": [context], "elements": elements or {}},
        "target": [target],
        **extra,
    }


def closed(entry_id: str | None, values: list[str], **kwargs: Any) -> dict[str, Any]:
    kwargs.setdefault("target", "$[0]['v']")
    return entry(
        "allowed-values", entry_id, **kwargs, **{"values": values, "allow-other": False}
    )


def opened(entry_id: str | None, values: list[str], **kwargs: Any) -> dict[str, Any]:
    kwargs.setdefault("target", "$[0]['v']")
    kwargs.setdefault("reportable", False)
    return entry(
        "allowed-values", entry_id, **kwargs, **{"values": values, "allow-other": True}
    )


def manifest(*entries: dict[str, Any]) -> Manifest:
    return compile_manifest(
        {"format": 1, "oscal-release": "1.2.3", "entries": list(entries)}
    )


def found(m: Manifest, document: Any) -> list[tuple[str, str]]:
    return [(f.id, normalized_path(f.location)) for f in check_document(document, m)]


def found_element(
    m: Manifest, element: Any, element_type: str
) -> list[tuple[str, str]]:
    return [
        (f.id, normalized_path(f.location))
        for f in check_element(element, element_type, m)
    ]


def doc(*values: Any) -> dict[str, Any]:
    """A document whose context node `$['root']` holds the members `v`."""
    return {"root": values[0] if len(values) == 1 else list(values)}


# --- CNS-006, CNS-007: queries ---


@pytest.mark.spec("CNS-006.01")
def test_two_queries_that_select_one_node_give_it_once() -> None:
    raw = closed("e", ["ok"], target="$[0]['v']")
    raw["context"]["document"] = ["$['root']", "$..['root']"]
    raw["target"] = ["$[0]['v']", "$[?@['v']]['v']"]
    assert found(manifest(raw), doc({"v": "bad"})) == [("e", "$['root']['v']")]


@pytest.mark.spec("CNS-007.02")
def test_element_context_queries_of_a_type_select_the_context_nodes() -> None:
    m = manifest(closed("e", ["ok"], elements={"thing": ["$[0]"]}))
    assert found_element(m, {"v": "bad"}, "thing") == [("e", "$[0]['v']")]
    assert found_element(m, {"v": "ok"}, "thing") == []
    # An element of another type has no context queries in the entry.
    assert found_element(m, {"v": "bad"}, "other") == []


@pytest.mark.spec("CNS-007.02")
def test_the_shipped_manifest_checks_a_hash_element() -> None:
    element = {"algorithm": "SHA-256", "value": "a" * 63}
    got = [(f.id, normalized_path(f.location)) for f in check_element(element, "hash")]
    assert got == [("oscal-check-hash-length-SHA2-3-256", "$[0]['value']")]
    assert check_element({"algorithm": "SHA-256", "value": "a" * 64}, "hash") == []


def test_an_element_type_with_no_entry_gives_no_failure() -> None:
    assert check_element({"anything": 1}, "hash-algorithm") == []
    assert check_element("SHA-256", "hash-algorithm") == []


def test_an_entry_with_no_element_context_for_the_type_is_skipped() -> None:
    """CNS-018.03: the entry on a parent of the element has no queries for it."""
    m = manifest(closed("parent", ["marking"], elements={"parent": ["$[0]"]}))
    assert found_element(m, {"v": "sort-id"}, "child") == []


def test_an_index_entry_does_not_apply_to_an_element() -> None:
    key = {"key-fields": [{"target": ["$[0]['k']"]}], "index-name": "ids"}
    elements = {"thing": ["$[0]"]}
    index = entry(
        "index", "i", "$[0]['parts'][*]", elements=elements, partial=False, **key
    )
    has_key = entry(
        "index-has-key",
        "h",
        "$[0]['refs'][*]",
        elements=elements,
        partial=False,
        **key,
    )
    element = {"parts": [{"k": "a"}, {"k": "a"}], "refs": [{"k": "zzz"}]}
    assert found_element(manifest(index, has_key), element, "thing") == []
    document = {"root": element}
    both = manifest(
        {**index, "context": {"document": [CTX], "elements": {}}},
        {**has_key, "context": {"document": [CTX], "elements": {}}},
    )
    assert sorted(found(both, document)) == [
        ("h", "$['root']['refs'][0]"),
        ("i", "$['root']['parts'][1]"),
    ]


@pytest.mark.spec("CNS-023.01")
def test_the_element_queries_apply_to_each_item_of_a_list() -> None:
    m = manifest(
        closed("e", ["ok"], elements={"item": ["$[0]"]}),
        entry(
            "has-cardinality",
            "c",
            "$[0]['w'][*]",
            elements={"item": ["$[0]"]},
            **{"min-occurs": 1},
        ),
    )
    items = [{"v": "ok", "w": [1]}, {"v": "bad"}, {"v": "ok"}]
    assert found_element(m, items, "item") == [
        ("c", "$[0][1]"),
        ("e", "$[0][1]['v']"),
        ("c", "$[0][2]"),
    ]
    assert found_element(m, [], "item") == []


# --- CNS-008, CNS-025: allowed values ---


@pytest.mark.spec("CNS-008.01")
def test_an_open_entry_that_lists_the_value_saves_the_node() -> None:
    """The open entry has `reportable` false and still joins the applicable set."""
    closed_entry = closed("closed", ["subject"])
    open_entry = opened("open", ["objective"])
    assert open_entry["reportable"] is False
    m = manifest(closed_entry, open_entry)
    assert found(m, doc({"v": "objective"})) == []
    assert found(m, doc({"v": "subject"})) == []
    assert found(m, doc({"v": "other"})) == [("closed", "$['root']['v']")]


def test_the_node_gives_one_failure_for_each_closed_entry_of_its_set() -> None:
    m = manifest(closed("one", ["a"]), closed("two", ["b"]), opened("open", ["c"]))
    assert found(m, doc({"v": "z"})) == [
        ("one", "$['root']['v']"),
        ("two", "$['root']['v']"),
    ]
    # An entry of the set that lists the value saves the node from both.
    assert found(m, doc({"v": "a"})) == []
    assert found(m, doc({"v": "b"})) == []


def test_a_closed_entry_that_is_not_reportable_gives_no_failure() -> None:
    m = manifest(closed("hidden", ["x"], reportable=False), closed("shown", ["y"]))
    assert found(m, doc({"v": "x"})) == []
    assert found(m, doc({"v": "z"})) == [("shown", "$['root']['v']")]


def test_entries_with_other_context_nodes_are_not_in_the_set() -> None:
    other = closed("other", ["z"], context="$['elsewhere']")
    m = manifest(closed("e", ["a"]), other)
    assert found(m, {"root": {"v": "z"}, "elsewhere": {"v": "z"}}) == [
        ("e", "$['root']['v']")
    ]


def test_a_value_that_is_not_a_string_gives_no_failure() -> None:
    m = manifest(closed("e", ["a"]))
    for value in (1, True, None, ["a"], {"a": "a"}):
        assert found(m, doc({"v": value})) == []


@pytest.mark.spec("CNS-025.01")
def test_the_comparison_is_character_for_character() -> None:
    m = manifest(closed("e", ["TEST", "caf\u00e9"]))
    assert found(m, doc({"v": "test"})) == [("e", "$['root']['v']")]
    assert found(m, doc({"v": "TEST"})) == []
    assert found(m, doc({"v": "TEST "})) == [("e", "$['root']['v']")]
    assert found(m, doc({"v": "caf\u00e9"})) == []
    assert found(m, doc({"v": "cafe\u0301"})) == [("e", "$['root']['v']")]


# --- CNS-010: matches ---


def test_a_matches_entry_fails_a_value_that_is_not_a_string() -> None:
    m = manifest(entry("matches", "m", "$[0]['v']", pattern="[0-9]+"))
    assert found(m, doc({"v": "123"})) == []
    assert found(m, doc({"v": "12a"})) == [("m", "$['root']['v']")]
    for value in (123, True, None, ["1"], {"a": "1"}):
        assert found(m, doc({"v": value})) == [("m", "$['root']['v']")]


def test_the_dot_of_a_pattern_excludes_the_two_line_breaks() -> None:
    """D6: an I-Regexp `.` matches neither U+000A nor U+000D."""
    assert full_match("a.b", "axb")
    assert not full_match("a.b", "a\rb")
    assert not full_match("a.b", "a\nb")
    assert full_match("a.b", "a\u2028b")
    assert full_match("[.]", ".")
    assert not full_match("[.]", "x")
    assert not full_match("\\.", "x")
    assert full_match("#(.|\\n|\\r)*", "#a\r\nb")


def test_a_pattern_matches_all_of_the_value() -> None:
    """D6: the pattern is anchored at both ends, and `\\z` allows no final line feed."""
    assert not full_match("[a-z]+", "abc\n")
    assert not full_match("[a-z]+", "abc\r")
    assert not full_match("[a-z]+", "1abc")
    assert not full_match("a|b", "ab")
    assert full_match("a|b", "b")
    assert full_match("", "")
    assert not full_match("", "a")


def test_a_dollar_and_class_operators_are_plain_characters() -> None:
    assert full_match("a$", "a$")
    assert not full_match("a$", "a")
    assert full_match("[$&~]+", "$&&~~")
    assert full_match("[a-z&&b]+", "a&b")
    assert full_match("[^&~]+", "abc")
    assert not full_match("[^&~]+", "a&")
    assert to_rust_pattern("a.b") == "\\A(?:a[^\\n\\r]b)\\z"


# --- CNS-011: cardinality ---


def test_cardinality_counts_the_target_nodes_of_each_context_node() -> None:
    low = entry("has-cardinality", "min", "$[0]['w'][*]", **{"min-occurs": 1})
    high = entry("has-cardinality", "max", "$[0]['w'][*]", **{"max-occurs": 1})
    both = entry(
        "has-cardinality",
        "both",
        "$[0]['w'][*]",
        **{"min-occurs": 1, "max-occurs": 2},
    )
    m = manifest(low, high, both)
    assert found(m, doc({})) == [("min", "$['root']"), ("both", "$['root']")]
    assert found(m, doc({"w": []})) == [("min", "$['root']"), ("both", "$['root']")]
    assert found(m, doc({"w": [1]})) == []
    assert found(m, doc({"w": [1, 2]})) == [("max", "$['root']")]
    assert found(m, doc({"w": [1, 2, 3]})) == [
        ("max", "$['root']"),
        ("both", "$['root']"),
    ]


def test_cardinality_counts_a_node_once() -> None:
    raw = entry("has-cardinality", "max", "$[0]['w']", **{"max-occurs": 1})
    raw["target"] = ["$[0]['w']", "$[?@['w']]['w']"]
    assert found(manifest(raw), doc({"w": 1})) == []


def test_cardinality_fails_at_each_context_node() -> None:
    raw = entry(
        "has-cardinality",
        "c",
        "$[0]['w'][*]",
        context="$['root'][*]",
        **{"min-occurs": 1},
    )
    document = {"root": [{"w": [1]}, {}, {"w": []}]}
    assert found(manifest(raw), document) == [
        ("c", "$['root'][1]"),
        ("c", "$['root'][2]"),
    ]


# --- CNS-012, CNS-013: keys and is-unique ---


def unique(**extra: Any) -> dict[str, Any]:
    return entry(
        "is-unique",
        "u",
        "$[0]['items'][*]",
        **{"key-fields": [{"target": ["$[0]['k']"]}]},
        **extra,
    )


def test_three_nodes_with_one_key_give_two_failures() -> None:
    items = [{"k": "a"}, {"k": "a"}, {"k": "a"}, {"k": "b"}]
    assert found(manifest(unique()), doc({"items": items})) == [
        ("u", "$['root']['items'][1]"),
        ("u", "$['root']['items'][2]"),
    ]


@pytest.mark.spec("CNS-012.01")
def test_a_node_without_a_key_value_has_no_key() -> None:
    items = [{}, {}, {"k": "a"}, {"k": None}, {"k": None}]
    assert found(manifest(unique()), doc({"items": items})) == []


@pytest.mark.spec("CNS-012.02")
def test_a_key_field_with_a_prefix_drops_the_prefix() -> None:
    parts = entry(
        "index",
        "i",
        "$[0]['parts'][*]",
        **{"index-name": "ids", "partial": False},
        **{"key-fields": [{"target": ["$[0]['id']"]}]},
    )
    refs = entry(
        "index-has-key",
        "h",
        "$[0]['refs'][*]",
        **{"index-name": "ids", "partial": False},
        **{"key-fields": [{"target": ["$[0]['ref']"], "prefix": "#"}]},
    )
    m = manifest(parts, refs)
    document = doc(
        {
            "parts": [{"id": "a1b2"}, {}],
            "refs": [
                {"ref": "#a1b2"},
                {"ref": "#zzzz"},
                {"ref": "a1b2"},  # no prefix: the key is null, so it has no key
                {"ref": 5},
                {},
            ],
        }
    )
    assert found(m, document) == [("h", "$['root']['refs'][1]")]


def test_keys_compare_character_for_character_and_by_json_type() -> None:
    items = [{"k": "a"}, {"k": "A"}, {"k": "1"}, {"k": 1}, {"k": 1.0}, {"k": True}]
    assert found(manifest(unique()), doc({"items": items})) == []
    same = [{"k": 1}, {"k": 1}, {"k": True}, {"k": True}]
    assert found(manifest(unique()), doc({"items": same})) == [
        ("u", "$['root']['items'][1]"),
        ("u", "$['root']['items'][3]"),
    ]


def test_is_unique_compares_the_nodes_of_one_context_node() -> None:
    raw = unique(context="$['root'][*]")
    raw["target"] = ["$[0]['items'][*]"]
    document = {
        "root": [
            {"items": [{"k": "a"}, {"k": "a"}]},
            {"items": [{"k": "a"}]},
        ]
    }
    assert found(manifest(raw), document) == [("u", "$['root'][0]['items'][1]")]


def test_a_key_of_two_fields_is_a_list_of_both_values() -> None:
    raw = entry(
        "is-unique",
        "u",
        "$[0]['items'][*]",
        **{"key-fields": [{"target": ["$[0]['a']"]}, {"target": ["$[0]['b']"]}]},
    )
    items = [
        {"a": "1", "b": "x"},
        {"a": "1", "b": "y"},
        {"a": "1", "b": "x"},
        {"a": "1"},
    ]
    assert found(manifest(raw), doc({"items": items})) == [
        ("u", "$['root']['items'][2]")
    ]


# --- CNS-014, CNS-015: indexes ---


def index_pair(*, partial: bool = False, name: str = "ids") -> list[dict[str, Any]]:
    parts = entry(
        "index",
        "i",
        "$[0]['parts'][*]",
        **{"index-name": name, "partial": partial},
        **{"key-fields": [{"target": ["$[0]['id']"]}]},
    )
    refs = entry(
        "index-has-key",
        "h",
        "$[0]['refs'][*]",
        **{"index-name": name, "partial": partial},
        **{"key-fields": [{"target": ["$[0]['ref'][*]"]}]},
    )
    return [parts, refs]


def test_the_index_holds_each_node_once_and_fails_the_later_node() -> None:
    m = manifest(index_pair()[0])
    parts = [{"id": "a"}, {"id": "b"}, {"id": "a"}]
    assert found(m, doc({"parts": parts})) == [("i", "$['root']['parts'][2]")]


def test_nodes_with_one_key_are_in_location_order_not_document_order() -> None:
    """The node in member `b` comes first in the document and fails (CNS-014.03)."""
    raw = entry(
        "index",
        "i",
        "$[0][*]",
        **{"index-name": "n", "partial": False},
        **{"key-fields": [{"target": ["$[0]['id']"]}]},
    )
    document = {"root": {"b": {"id": "k"}, "a": {"id": "k"}}}
    assert found(manifest(raw), document) == [("i", "$['root']['b']")]


@pytest.mark.spec("CNS-014.02")
def test_a_partial_index_is_marked_and_its_entries_give_no_failure() -> None:
    remote = {
        "remote": {"link": ["$[0]['links'][*]"], "target": ["$[0]['parts'][*]"]},
    }
    parts, refs = index_pair(partial=True)
    parts.update(remote)
    m = manifest(parts, refs)
    assert m.partial_names == {"ids"}
    document = doc({"parts": [{"id": "a"}], "refs": [{"ref": ["a", "missing"]}]})
    assert found(m, document) == []
    # The same index with no partial mark gives the failure.
    complete = manifest(*index_pair())
    assert complete.partial_names == frozenset()
    assert found(complete, document) == [("h", "$['root']['refs'][0]")]
    # A partial index still fails a duplicate key of its own nodes.
    dup = doc({"parts": [{"id": "a"}, {"id": "a"}], "refs": []})
    assert found(m, dup) == [("i", "$['root']['parts'][1]")]


@pytest.mark.spec("CNS-015.02")
def test_a_reference_into_another_document_gives_no_failure() -> None:
    parts, refs = index_pair(partial=True)
    parts["remote"] = {
        "link": ["$[0]['links'][*]"],
        "target": ["$[0]['parts'][*]"],
    }
    refs["reportable"] = False
    document = doc({"parts": [], "refs": [{"ref": ["held-by-the-leveraged-ssp"]}]})
    assert found(manifest(parts, refs), document) == []


def test_the_shipped_manifest_has_partial_indexes() -> None:
    names = load_manifest().partial_names
    assert names
    by_name = {e.index_name: e for e in load_manifest().by_kind["index"]}
    assert all(by_name[n].partial for n in names)


# --- CNS-027 to CNS-030: the remote part of a partial index ---


def remote_index_pair(*, reportable: bool = False) -> list[dict[str, Any]]:
    """An `index` entry with a remote part and its `index-has-key` entry."""
    parts = entry(
        "index",
        "i",
        "$[0]['parts'][*]",
        partial=True,
        **{
            "index-name": "ids",
            "key-fields": [{"target": ["$[0]['id']"]}],
            "remote": {
                "link": ["$[0]['links'][*]"],
                "target": ["$[0]['parts'][*]"],
            },
        },
    )
    refs = entry(
        "index-has-key",
        "h",
        "$[0]['refs'][*]",
        partial=True,
        reportable=reportable,
        **{
            "index-name": "ids",
            "key-fields": [{"target": ["$[0]['ref']"]}],
        },
    )
    return [parts, refs]


def remote_found(
    m: Manifest,
    document: Any,
    load: Any,
    unresolved: tuple[type[Exception], ...] = (),
) -> list[tuple[str, str]]:
    return [
        (f.id, normalized_path(f.location))
        for f in check_document_remote(document, load, unresolved, m)
    ]


def shipped_remote_entry() -> Any:
    found = [e for e in load_manifest().entries if e.remote is not None]
    assert [e.id for e in found] == ["oscal-ssp-by-component-uuid-index"]
    return found[0]


def test_the_shipped_manifest_has_remote_on_one_index_entry() -> None:
    """CMD-003: the manifest compiler reads the remote queries of an index."""
    assert shipped_remote_entry().remote is not None


def test_an_index_entry_has_partial_and_remote_together() -> None:
    with pytest.raises(ManifestError, match="partial index"):
        manifest(entry("index", "i", "$[0]['parts'][*]", partial=True))
    with pytest.raises(ManifestError, match="not partial"):
        manifest(
            entry(
                "index",
                "i",
                "$[0]['parts'][*]",
                partial=False,
                remote={"link": ["$[0]['links'][*]"], "target": ["$[0]"]},
            )
        )
    # An index-has-key entry has `partial` and never `remote`.
    assert manifest(*remote_index_pair()).partial_names == {"ids"}


def test_a_remote_member_on_a_non_index_entry_is_a_manifest_error() -> None:
    raw = entry(
        "index-has-key",
        "k",
        "$[0]['parts'][*]",
        remote={"link": ["$[0]['links'][*]"], "target": ["$[0]"]},
    )
    with pytest.raises(ManifestError, match="only valid on an index"):
        manifest(raw)


def test_a_remote_query_with_a_slice_names_the_entry() -> None:
    raw = entry(
        "index",
        "remote-entry",
        "$[0]['parts'][*]",
        partial=True,
        remote={
            "link": ["$[0]['links'][0:1]"],
            "target": ["$[0]['parts'][*]"],
        },
    )
    with pytest.raises(QueryError) as raised:
        manifest(raw)
    assert "remote-entry" in str(raised.value)
    assert "slice" in str(raised.value)


@pytest.mark.spec("CNS-027.01")
def test_the_shipped_remote_link_query_selects_only_the_leveraged_link() -> None:
    body = {
        "system-implementation": {
            "leveraged-authorizations": [
                {
                    "links": [
                        {"href": "u:leveraged", "rel": "system-security-plan"},
                        {"href": "u:other", "rel": "other"},
                    ]
                }
            ],
            "components": [
                {"links": [{"href": "u:component", "rel": "system-security-plan"}]}
            ],
        }
    }
    remote = shipped_remote_entry()
    run = _Run({"system-security-plan": body}, None, load_manifest())
    selected = [
        run.location(node)
        for context in run.contexts(remote)
        for query in remote.remote.links
        for node in run.tree.select_array(query, context)
    ]
    assert selected == [
        (
            "system-security-plan",
            "system-implementation",
            "leveraged-authorizations",
            0,
            "links",
            0,
        )
    ]


@pytest.mark.spec("CNS-027.02")
def test_the_shipped_remote_target_query_selects_both_by_components() -> None:
    body = {
        "control-implementation": {
            "implemented-requirements": [
                {
                    "by-components": [{"uuid": "in-requirement"}],
                    "statements": [{"by-components": [{"uuid": "in-statement"}]}],
                }
            ]
        }
    }
    remote = shipped_remote_entry()
    run = _Run([body], None, load_manifest())
    selected = [
        run.tree.values[node]["uuid"]
        for query in remote.remote.targets
        for node in run.tree.select_array(query, 1)
    ]
    assert selected == ["in-requirement", "in-statement"]


@pytest.mark.spec("CNS-028.01", "CNS-015.03")
def test_a_remote_key_completes_the_partial_index() -> None:
    m = manifest(*remote_index_pair())
    document = doc(
        {"parts": [], "refs": [{"ref": "remote"}], "links": [{"href": "u:l"}]}
    )
    calls: list[tuple[str | int, ...]] = []

    def load(location: tuple[str | int, ...]) -> Any:
        calls.append(location)
        return {"parts": [{"id": "remote"}]}

    assert remote_found(m, document, load) == []
    assert calls == [("root", "links", 0)]


@pytest.mark.spec("CNS-029.01")
def test_a_local_key_and_a_remote_key_do_not_collide() -> None:
    m = manifest(*remote_index_pair())
    document = doc(
        {
            "parts": [{"id": "same"}],
            "refs": [{"ref": "same"}],
            "links": [{"href": "u:l"}],
        }
    )

    def load(_location: tuple[str | int, ...]) -> Any:
        return {"parts": [{"id": "same"}]}

    assert remote_found(m, document, load) == []


@pytest.mark.spec("CNS-028.03")
def test_no_document_link_calls_load_zero_times() -> None:
    m = manifest(*remote_index_pair())
    document = doc({"parts": [], "refs": [{"ref": "missing"}]})

    def load(_location: tuple[str | int, ...]) -> Any:
        raise AssertionError

    # The index is complete, so the local failure is reportable.
    assert remote_found(m, document, load) == [("h", "$['root']['refs'][0]")]


def test_a_non_reportable_partial_has_key_entry_reports_once_when_complete() -> None:
    parts, refs = remote_index_pair()
    assert refs["reportable"] is False
    m = manifest(parts, refs)
    document = doc(
        {
            "parts": [{"id": "known"}],
            "refs": [{"ref": "known"}, {"ref": "missing"}],
        }
    )
    assert remote_found(m, document, lambda _: {}) == [("h", "$['root']['refs'][1]")]


@pytest.mark.spec("CNS-030.05")
def test_one_unresolved_link_silences_the_index_although_one_resolves() -> None:
    m = manifest(*remote_index_pair())
    document = doc(
        {
            "parts": [],
            "refs": [{"ref": "remote"}],
            "links": [{"href": "u:first"}, {"href": "u:second"}],
        }
    )
    calls: list[tuple[str | int, ...]] = []

    def load(location: tuple[str | int, ...]) -> Any:
        calls.append(location)
        if location[-1] == 0:
            return {"parts": [{"id": "remote"}]}
        raise FileNotFoundError(location)

    assert remote_found(m, document, load, (OSError,)) == []
    assert [location[-1] for location in calls] == [0, 1]


@pytest.mark.spec("CNS-030.06")
def test_the_first_exception_in_location_order_propagates_with_no_unresolved() -> None:
    m = manifest(*remote_index_pair())
    document = doc(
        {
            "parts": [],
            "refs": [],
            "links": [{"href": "u:first"}, {"href": "u:second"}],
        }
    )
    calls: list[tuple[str | int, ...]] = []

    def load(location: tuple[str | int, ...]) -> Any:
        calls.append(location)
        if location[-1] == 0:
            msg = "first"
            raise FileNotFoundError(msg)
        msg = "second"
        raise RuntimeError(msg)

    with pytest.raises(FileNotFoundError, match="first"):
        remote_found(m, document, load)
    assert [location[-1] for location in calls] == [0]


def test_an_exception_outside_the_unresolved_types_propagates() -> None:
    m = manifest(*remote_index_pair())
    document = doc({"parts": [], "refs": [], "links": [{"href": "u:l"}]})

    def load(_location: tuple[str | int, ...]) -> Any:
        msg = "not an unresolved category"
        raise RuntimeError(msg)

    with pytest.raises(RuntimeError, match="not an unresolved category"):
        remote_found(m, document, load, (OSError,))


def test_a_key_field_with_several_values_gives_one_key_for_each_value() -> None:
    m = manifest(*index_pair())
    ok = doc({"parts": [{"id": "a"}, {"id": "b"}], "refs": [{"ref": ["a", "b"]}]})
    assert found(m, ok) == []
    one = doc({"parts": [{"id": "a"}], "refs": [{"ref": ["a", "x", "b"]}]})
    assert found(m, one) == [("h", "$['root']['refs'][0]")] * 2
    both = doc({"parts": [], "refs": [{"ref": ["x", "y"]}]})
    assert found(m, both) == [("h", "$['root']['refs'][0]")] * 2
    same = doc({"parts": [], "refs": [{"ref": ["x", "x"]}]})
    assert found(m, same) == [("h", "$['root']['refs'][0]")]


def test_a_node_without_a_key_gives_no_failure_of_has_key() -> None:
    m = manifest(*index_pair())
    document = doc({"parts": [], "refs": [{}, {"ref": []}, {"ref": [None]}]})
    assert found(m, document) == []


# --- CNS-016: expect ---


def test_an_expect_entry_fails_a_node_that_its_test_does_not_select() -> None:
    raw = entry(
        "expect",
        "x",
        "$[0]['items'][*]",
        test="$[?@['a'] == 'yes' || @['b']]",
    )
    items = [{"a": "yes"}, {"b": 1}, {"a": "no"}, {}]
    assert found(manifest(raw), doc({"items": items})) == [
        ("x", "$['root']['items'][2]"),
        ("x", "$['root']['items'][3]"),
    ]


# --- CNS-017: one failure for one location ---


@pytest.mark.spec("CNS-017.03")
def test_a_node_that_two_context_nodes_select_gives_one_failure() -> None:
    raw = closed(
        "e",
        ["ok"],
        context="$..['controls'][*]",
        target="$[0]..['parts'][*]['name']",
    )
    document = {
        "controls": [
            {"id": "1", "controls": [{"id": "2", "parts": [{"name": "bogus"}]}]}
        ]
    }
    assert found(manifest(raw), document) == [
        ("e", "$['controls'][0]['controls'][0]['parts'][0]['name']")
    ]


def test_two_entries_with_one_id_give_a_failure_each() -> None:
    m = manifest(closed("same", ["a"]), closed("same", ["b"]))
    assert found(m, doc({"v": "z"})) == [("same", "$['root']['v']")] * 2


# --- CNS-026: the order of the failures ---


@pytest.mark.spec("CNS-026.02")
def test_names_compare_by_code_point() -> None:
    raw = closed("e", ["ok"], context="$['root'][*]")
    document = {"root": {"a": {"v": "bad"}, "B": {"v": "bad"}}}
    assert found(manifest(raw), document) == [
        ("e", "$['root']['B']['v']"),
        ("e", "$['root']['a']['v']"),
    ]


@pytest.mark.spec("CNS-026.03")
def test_names_outside_the_basic_multilingual_plane_compare_by_code_point() -> None:
    raw = closed("e", ["ok"], context="$['root'][*]")
    high, low = "\U0001f600", "\uff5e"
    document = {"root": {high: {"v": "bad"}, low: {"v": "bad"}}}
    got = [(i, p) for i, p in found(manifest(raw), document)]
    assert [path for _, path in got] == [
        f"$['root']['{low}']['v']",
        f"$['root']['{high}']['v']",
    ]


@pytest.mark.spec("CNS-026.04")
def test_a_location_that_is_a_prefix_comes_first() -> None:
    value = closed("value", ["ok"], context="$['a']", target="$[0]['b']")
    count = entry(
        "has-cardinality",
        "count",
        "$[0]['c'][*]",
        context="$['a']",
        **{"min-occurs": 1},
    )
    document = {"a": {"b": "bad"}}
    assert found(manifest(value, count), document) == [
        ("count", "$['a']"),
        ("value", "$['a']['b']"),
    ]


def test_indexes_compare_as_numbers() -> None:
    raw = closed("e", ["ok"], context="$['root'][*]")
    document = {"root": [{"v": "bad"} for _ in range(11)]}
    paths = [p for _, p in found(manifest(raw), document)]
    assert paths[:3] == [f"$['root'][{i}]['v']" for i in range(3)]
    assert paths[-1] == "$['root'][10]['v']"


def test_failures_at_one_location_follow_the_order_of_the_manifest() -> None:
    m = manifest(closed("second", ["a"]), closed("first", ["b"]))
    assert [i for i, _ in found(m, doc({"v": "z"}))] == ["second", "first"]


# --- The document and the numbers ---


def test_an_integer_over_the_digit_limit_is_a_number_not_an_error() -> None:
    text = '{"root": {"v": ' + "9" * 700 + "}}"
    old = sys.get_int_max_str_digits()
    sys.set_int_max_str_digits(640)
    try:
        document = json_load(text)
        value = document["root"]["v"]
        assert isinstance(value, BigInt)
        assert value == BigInt("9" * 700)
        m = manifest(entry("matches", "m", "$[0]['v']", pattern="[0-9]+"))
        (failure,) = check_document(document, m)
    finally:
        sys.set_int_max_str_digits(old)
    assert failure.value == BigInt("9" * 700)
    assert repr(value) == "9" * 700
    assert json_load("[1, 1.5, -2]") == [1, 1.5, -2]
    assert json_load(b'{"a": 1}') == {"a": 1}


def test_a_failure_message_names_the_id() -> None:
    m = manifest(
        closed("c-id", ["a"]),
        entry("matches", "m-id", "$[0]['v']", pattern="x"),
        entry("has-cardinality", "h-id", "$[0]['w']", **{"min-occurs": 1}),
    )
    for failure in check_document(doc({"v": "z"}), m):
        assert failure.id in failure_message(failure)


# --- The patterns of the manifest, against `re` ---

#: One sample that each pattern of the shipped manifest matches.
GOOD = {
    "[+-]?[0-9]+": ["7", "-12", "+3"],
    "UUID": ["5b4b3cd8-f1ee-4aae-93c7-8d3f6d5f0f3a"],
    "DATE": ["2024-02-29", "2023-12-31Z", "1999-01-01+05:30"],
    "DATE-TIME": ["2024-02-29T23:59:59Z", "2023-12-31T00:00:00.5-05:00"],
    "DATE-TIME-ZONE": ["2024-02-29T23:59:59Z", "2023-12-31T00:00:00.5-05:00"],
    "IPV4": ["10.0.0.1", "255.255.255.0"],
    "IPV6": [
        "::1",
        "2001:db8::1",
        "fe80::1%eth0",
        "1:2:3:4:5:6:7:8",
        "::ffff:10.0.0.1",
    ],
    "URI": ["https://example.com/a b", "urn:x:y", "ab:c"],
    "URI-REFERENCE": ["a", "#frag", "../x y", "x"],
    "FRAGMENT": ["abc", "a%2Fb", "x-y_z"],
    "[0-9a-fA-F]{56}": ["a" * 56],
    "[0-9a-fA-F]{64}": ["0" * 64],
    "[0-9a-fA-F]{96}": ["F" * 96],
    "[0-9a-fA-F]{128}": ["1" * 128],
    "[A-Z]{2}": ["US", "DE"],
    "#(.|\\n|\\r)*": ["#", "#abc", "#a\nb\r"],
}

#: The patterns of the manifest that the table names, so that the table stays short.
ALIASES = {
    "UUID": lambda p: p.startswith("[0-9A-Fa-f]{8}-"),
    "DATE": lambda p: (
        p.endswith(
            "(Z|(-((0[0-9]|1[0-2]):00|0[39]:30)|\\+((0[0-9]|1[0-4]):00|(0[34569]|10):30|(0[58]|12):45)))?"
        )
        and "T(" not in p
    ),
    "DATE-TIME": lambda p: "T(2[0-3]" in p and p.endswith("12):45)))?"),
    "DATE-TIME-ZONE": lambda p: "T(2[0-3]" in p and p.endswith("12):45)))"),
    "IPV4": lambda p: p.startswith("((25[0-5]") and p.endswith("[0-9])"),
    "IPV6": lambda p: p.startswith("(([0-9a-fA-F]{1,4}:){7,7}"),
    "URI": lambda p: p.startswith("[a-zA-Z][a-zA-Z0-9+"),
    "URI-REFERENCE": lambda p: p.startswith("[^ \\t\\n\\r](.*"),
    "FRAGMENT": lambda p: p.startswith("(([0-9a-zA-Z._~/?!$&'()*+;=:@-]|,)"),
}


def _python_pattern(pattern: str) -> str:
    """Write an I-Regexp for `re`: a dot outside a class excludes CR and LF."""

    def replace(match: re.Match[str]) -> str:
        return match.group(1) or "[^\\n\\r]"

    return re.sub(r"(\\.|\[(?:\\.|[^\]\\])*\])|\.", replace, pattern)


def _filter_patterns(node: Any) -> set[str]:
    if isinstance(node, Matches):
        return {node.pattern}
    if isinstance(node, And | Or):
        return {p for item in node.items for p in _filter_patterns(item)}
    if isinstance(node, Not):
        return _filter_patterns(node.item)
    if isinstance(node, Exists):
        return {
            p
            for segment in node.segments
            if segment.kind == 3
            for p in _filter_patterns(segment.arg)
        }
    return set()


def _manifest_patterns() -> set[str]:
    m = load_manifest()
    found_patterns = {e.pattern for e in m.by_kind["matches"] if e.pattern}
    for e in m.entries:
        queries = [*e.targets, *e.document_context]
        queries += [q for qs in e.element_context.values() for q in qs]
        if e.test is not None:
            queries.append(e.test)
        for q in queries:
            for segment in (*getattr(q, "segments", ()),):
                if segment.kind == 3:
                    found_patterns |= _filter_patterns(segment.arg)
            if getattr(q, "first", None) is not None:
                found_patterns |= _filter_patterns(q.first)
    return found_patterns


def _samples(pattern: str) -> list[str]:
    for name, test in ALIASES.items():
        if test(pattern):
            return GOOD[name]
    return GOOD[pattern]


def _variants(sample: str) -> set[str]:
    """The sample, with a line break at each end, and with each character changed."""
    out = {sample, sample + "\n", sample + "\r", "\n" + sample, "", sample + sample}
    for i in range(len(sample)):
        out.add(sample[:i] + sample[i + 1 :])
        for char in ("\r", "\n", "x", "0", ":", "-"):
            out.add(sample[:i] + char + sample[i + 1 :])
    return out


def test_the_table_names_a_sample_for_each_pattern_of_the_manifest() -> None:
    patterns = _manifest_patterns()
    assert len(patterns) >= 15
    for pattern in patterns:
        assert _samples(pattern), pattern


def test_each_pattern_of_the_manifest_agrees_with_re() -> None:
    for pattern in sorted(_manifest_patterns()):
        python = re.compile(_python_pattern(pattern))
        samples = _samples(pattern)
        for sample in samples:
            assert full_match(pattern, sample), (pattern, sample)
        alphabet = [
            *dict.fromkeys(c for c in pattern if c.isalnum() or c in "-.:+/#%")
        ][:10]
        alphabet += ["\r", "\n", " "]
        values = {
            "".join(chars)
            for n in range(4)
            for chars in itertools.product(alphabet, repeat=n)
        }
        for sample in samples:
            values |= _variants(sample)
        for value in values:
            want = python.fullmatch(value) is not None
            assert full_match(pattern, value) is want, (pattern, value)
