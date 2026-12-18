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

"""Tests for the query compiler of the constraint manifest (#102, design D2).

The compiler (`oscal_bindings.v1._jsonpath`) accepts the forms of the manifest and
rejects each other form with an error that names the entry and the query. The
tests check the semantics of each form through the evaluator, which runs the
compiled segments on a numbered tree.
"""

from __future__ import annotations

from typing import Any

import pytest

from oscal_bindings.v1._constraints import (
    ManifestError,
    _Tree,
    compile_manifest,
    full_match,
    load_manifest,
)
from oscal_bindings.v1._jsonpath import (
    QueryError,
    compile_array_query,
    compile_root_query,
)
from oscal_bindings.v1._locations import normalized_path

DOC: dict[str, Any] = {
    "a": {"b": [{"n": "x", "v": "1"}, {"n": "y", "v": "2"}, {"n": "x"}], "c": None},
    "d": [[1, 2], [3]],
    "n": "top",
    "e": {"b": [{"n": "deep"}]},
}


def select(text: str, doc: Any = DOC) -> list[str]:
    """Run a root query on ``doc`` and give the Normalized Path of each node."""
    tree = _Tree(doc)
    query = compile_root_query(text, "test")
    nodes = tree.select([0], query.segments)
    return [normalized_path(tree.location(n)) for n in nodes]


def select_array(text: str, node: Any) -> list[str]:
    """Run an array query on an array that holds only ``node``."""
    tree = _Tree([node])
    query = compile_array_query(text, "test")
    return [normalized_path(tree.location(n)) for n in tree.select_array(query, 1)]


# --- The forms ---


def test_name_selector() -> None:
    assert select("$['a']['c']") == ["$['a']['c']"]
    assert select("$['a']['missing']") == []
    assert select("$['d']['a']") == []


def test_index_selector() -> None:
    assert select("$['d'][1][0]") == ["$['d'][1][0]"]
    assert select("$['d'][0][1]") == ["$['d'][0][1]"]
    assert select("$['d'][5]") == []
    assert select("$['a'][0]") == []


def test_wildcard_selector() -> None:
    assert select("$['d'][*][*]") == [
        "$['d'][0][0]",
        "$['d'][0][1]",
        "$['d'][1][0]",
    ]
    assert select("$['a'][*]") == ["$['a']['b']", "$['a']['c']"]
    assert select("$['n'][*]") == []


def test_descendant_segment() -> None:
    assert sorted(select("$..['n']")) == [
        "$['a']['b'][0]['n']",
        "$['a']['b'][1]['n']",
        "$['a']['b'][2]['n']",
        "$['e']['b'][0]['n']",
        "$['n']",
    ]
    assert sorted(select("$['a']..['n']")) == [
        "$['a']['b'][0]['n']",
        "$['a']['b'][1]['n']",
        "$['a']['b'][2]['n']",
    ]
    assert select("$..['missing']") == []


def test_descendant_selects_each_node_once() -> None:
    doc = {"x": {"x": {"x": 1}}}
    assert sorted(select("$..['x']", doc)) == [
        "$['x']",
        "$['x']['x']",
        "$['x']['x']['x']",
    ]
    # Two nodes that nest select the inner nodes once each.
    assert sorted(select("$..['x']..['x']", doc)) == [
        "$['x']['x']",
        "$['x']['x']['x']",
    ]


def test_descendant_then_wildcard() -> None:
    assert select("$..['b'][*]") == [
        "$['a']['b'][0]",
        "$['a']['b'][1]",
        "$['a']['b'][2]",
        "$['e']['b'][0]",
    ]


def test_filter_with_equality() -> None:
    assert select("$['a']['b'][?@['n'] == 'x']") == [
        "$['a']['b'][0]",
        "$['a']['b'][2]",
    ]
    assert select("$['a']['b'][?@['n'] == 'x']['v']") == ["$['a']['b'][0]['v']"]


def test_filter_with_and_or_not_and_parentheses() -> None:
    base = "$['a']['b']"
    assert select(f"{base}[?@['n'] == 'x' && @['v'] == '1']") == [f"{base}[0]"]
    assert select(f"{base}[?@['n'] == 'y' || @['v'] == '1']") == [
        f"{base}[0]",
        f"{base}[1]",
    ]
    assert select(f"{base}[?!@['v']]") == [f"{base}[2]"]
    assert select(f"{base}[?!(@['n'] == 'x')]") == [f"{base}[1]"]
    assert select(f"{base}[?(@['n'] == 'x' || @['n'] == 'y') && !@['v']]") == [
        f"{base}[2]"
    ]
    assert select(f"{base}[?!((@['n'] == 'x'))]") == [f"{base}[1]"]
    # && binds tighter than ||.
    assert select(f"{base}[?@['n'] == 'y' || @['n'] == 'x' && @['v'] == '1']") == [
        f"{base}[0]",
        f"{base}[1]",
    ]


def test_nested_existence_test() -> None:
    doc = {
        "items": [
            {"props": [{"name": "k", "value": "v"}]},
            {"props": [{"name": "other"}]},
            {"props": []},
            {},
        ]
    }
    got = select("$['items'][?@['props'][?@['name'] == 'k']]", doc)
    assert got == ["$['items'][0]"]
    got = select("$['items'][?@['props'][*]]", doc)
    assert got == ["$['items'][0]", "$['items'][1]"]


def test_existence_test_selects_a_null() -> None:
    doc = {"items": [{"x": None}, {"y": 1}]}
    assert select("$['items'][?@['x']]", doc) == ["$['items'][0]"]


def test_match_function() -> None:
    doc = {"links": [{"href": "#a"}, {"href": "http://x"}, {"href": 3}, {}]}
    assert select("$['links'][?match(@['href'], '#.*')]", doc) == ["$['links'][0]"]
    assert select("$['links'][?!(match(@['href'], '#.*'))]", doc) == [
        "$['links'][1]",
        "$['links'][2]",
        "$['links'][3]",
    ]


def test_match_is_a_full_match() -> None:
    assert full_match("[0-9]+", "123")
    assert not full_match("[0-9]+", "123a")
    assert not full_match("[0-9]+", "a123")
    assert not full_match("[0-9]+", "")


def test_array_query_first_segment() -> None:
    node = {"props": [{"name": "a"}, {"name": "b"}], "ns": "x"}
    assert select_array("$[0]", node) == ["$[0]"]
    assert select_array("$[*]", node) == ["$[0]"]
    assert select_array("$[0]['props'][*]", node) == [
        "$[0]['props'][0]",
        "$[0]['props'][1]",
    ]
    assert select_array("$[?@['ns'] == 'x']['props'][0]", node) == ["$[0]['props'][0]"]
    assert select_array("$[?@['ns'] == 'y']['props'][0]", node) == []
    assert select_array("$[?!@['missing']]", node) == ["$[0]"]


# --- Strings ---


@pytest.mark.parametrize(
    ("literal", "decoded"),
    [
        (r"'a\'b'", "a'b"),
        (r"'a\\b'", "a\\b"),
        (r"'a\/b'", "a/b"),
        (r"'\b\f\n\r\t'", "\b\f\n\r\t"),
        (r"'\u00e9'", "\u00e9"),
        (r"'\ud83d\ude00'", "\U0001f600"),
        (r"'\uD83D\uDE00'", "\U0001f600"),
        ("'say \"hi\"'", 'say "hi"'),
        ('"it\'s"', "it's"),
        (r'"a\"b"', 'a"b'),
    ],
)
def test_string_escapes(literal: str, decoded: str) -> None:
    doc = {"v": [{"k": decoded}, {"k": "other"}]}
    assert select(f"$['v'][?@['k'] == {literal}]", doc) == ["$['v'][0]"]
    assert len(select(f"$[{literal}]", {decoded: 1})) == 1


def test_name_selector_decodes_escapes() -> None:
    assert select(r"$['a\'b']", {"a'b": 1}) == ["$['a\\'b']"]
    assert select(r"$['\u00e9']", {"\u00e9": 1}) == ["$['\u00e9']"]


# --- Comparison ---


def test_comparison_of_a_missing_member_is_false() -> None:
    doc = {"v": [{"k": "x"}, {}]}
    assert select("$['v'][?@['k'] == 'x']", doc) == ["$['v'][0]"]
    assert select("$['v'][?!(@['k'] == 'x')]", doc) == ["$['v'][1]"]


def test_comparison_of_a_value_that_is_not_a_string_is_false() -> None:
    doc = {"v": [{"k": 1}, {"k": True}, {"k": None}, {"k": ["x"]}, {"k": {"a": "x"}}]}
    assert select("$['v'][?@['k'] == '1']", doc) == []
    assert select("$['v'][?@['k'] == 'true']", doc) == []
    assert select("$['v'][?@['k'] == 'x']", doc) == []


def test_match_on_a_value_that_is_not_a_string_is_false() -> None:
    doc = {"v": [{"k": 1}, {"k": None}]}
    assert select("$['v'][?match(@['k'], '.*')]", doc) == []


# --- Rejection ---


@pytest.mark.parametrize(
    "query",
    [
        "$['a'][1:3]",
        "$['a'][::2]",
        "$['a'][-1]",
        "$['a'][0,1]",
        "$['a','b']",
        "$.a",
        "$.*",
        "$['a'][?@['n'] != 'x']",
        "$['a'][?search(@['n'], 'x')]",
        "$['a'][?length(@['n']) == 1]",
        "$['a'][?@['n'] == 1]",
        "$['a'][?@['n'] > 'x']",
        "$['a'][?@['n'] == @['m']]",
        "$['a'][?@[*] == 'x']",
        "$['a'][?@..['n'] == 'x']",
        "$..[*]",
        "$..['a','b']",
        "$['a'",
        "$['a'][?@['n'] == 'x'",
        "$['a'][?@['n'] == 'x\\q']",
        "$['a'][?@['n'] == '\\ud83d']",
        "$['a'][?@['n'] == '\\ude00']",
        "$['a'][?@['n'] == '\\u12']",
        "$['a'][01]",
        "['a']",
        "$['a'] extra",
        "$['a'][?]",
        "$['a'][?true]",
        "$['a'][?match(@['n'])]",
        "$['a'][?match(@['n'], 3)]",
        "$['a'][?match(@[*], 'x')]",
    ],
)
def test_unsupported_query_is_rejected(query: str) -> None:
    with pytest.raises(QueryError) as info:
        compile_root_query(query, "my-entry")
    assert info.value.entry == "my-entry"
    assert info.value.query == query
    assert "my-entry" in str(info.value)
    assert repr(query) in str(info.value)


@pytest.mark.parametrize(
    "query",
    [
        "$",
        "$['a']",
        "$..['a']",
        "$[1]",
        "$[-1]",
        "$[0:1]",
    ],
)
def test_array_query_must_start_at_its_node(query: str) -> None:
    with pytest.raises(QueryError, match="my-entry"):
        compile_array_query(query, "my-entry")


# --- The manifest ---


def test_every_query_of_the_shipped_manifest_compiles() -> None:
    manifest = load_manifest()
    assert len(manifest.entries) == 319
    queries = {
        q.segments
        for entry in manifest.entries
        for q in (
            *entry.document_context,
            *(q for qs in entry.element_context.values() for q in qs),
        )
    }
    assert len(queries) > 100
    for entry in manifest.entries:
        assert entry.targets
        assert all(q.segments is not None for q in entry.targets)


def _manifest(**entry: Any) -> dict[str, Any]:
    base = {
        "id": "unsupported-entry",
        "kind": "has-cardinality",
        "reportable": True,
        "min-occurs": 1,
        "context": {"document": ["$..['x'][*]"], "elements": {"hash": ["$[0]"]}},
        "target": ["$[0]['props'][*]"],
    }
    return {"format": 1, "oscal-release": "1.2.3", "entries": [{**base, **entry}]}


def test_a_manifest_with_a_slice_is_not_loaded() -> None:
    with pytest.raises(QueryError) as info:
        compile_manifest(_manifest(target=["$[0]['props'][1:3]"]))
    assert info.value.entry == "unsupported-entry"
    assert info.value.query == "$[0]['props'][1:3]"


def test_each_query_group_of_an_entry_is_checked() -> None:
    bad_document = _manifest(context={"document": ["$[1:2]"], "elements": {}})
    bad_element = _manifest(context={"document": [], "elements": {"hash": ["$[?@.x]"]}})
    bad_key_field = _manifest(
        kind="is-unique", target=["$[0]"], **{"key-fields": [{"target": ["$..['a']"]}]}
    )
    bad_test = _manifest(kind="expect", target=["$[0]"], test="$[?@['a'] != 'b']")
    for manifest in (bad_document, bad_element, bad_key_field, bad_test):
        with pytest.raises(QueryError, match="unsupported-entry"):
            compile_manifest(manifest)


def test_an_entry_with_no_id_is_named_by_its_position() -> None:
    manifest = _manifest(target=["$[0]['a'][1:2]"])
    manifest["entries"][0]["id"] = None
    with pytest.raises(QueryError, match=r"\(entry 0, no id\)"):
        compile_manifest(manifest)


def test_an_unknown_format_or_kind_is_not_loaded() -> None:
    with pytest.raises(ManifestError, match="format"):
        compile_manifest({"format": 2, "entries": []})
    with pytest.raises(ManifestError, match="unknown-entry"):
        compile_manifest(_manifest(id="unknown-entry", kind="frobnicate"))
