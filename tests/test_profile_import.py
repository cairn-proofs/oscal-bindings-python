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

"""Tests for the import phase of profile resolution (PRR-005 to PRR-011)."""

from __future__ import annotations

import pytest
from support.profiles import (
    KEEP,
    catalog,
    control,
    group,
    ids,
    include,
    include_all,
    profile,
    recorder,
    resolve,
)

from oscal_bindings.v1._profile_import import Selection, glob_regex

_CATALOG = {
    "controls": [
        control("ac-1"),
        control("ac-2", control("ac-2.1", control("ac-2.1.1")), control("ac-2.2")),
        control("au-1"),
    ],
    "groups": [group("g1", controls=[control("sc-1")])],
}


def _included(node: dict, source: dict | None = None) -> list[str]:
    """List the ids of the controls that an import includes, depth-first."""
    body = source or _CATALOG
    selection = Selection(body, node)
    return [c["id"] for c in selection.controls if id(c) in selection.included]


def test_include_all_includes_each_control_and_nested_control() -> None:
    assert _included({"include-all": {}}) == [
        "ac-1",
        "ac-2",
        "ac-2.1",
        "ac-2.1.1",
        "ac-2.2",
        "au-1",
        "sc-1",
    ]


def test_with_ids_selects_the_control_with_that_id_only() -> None:
    assert _included({"include-controls": [{"with-ids": ["au-1", "none"]}]}) == ["au-1"]


@pytest.mark.parametrize(
    ("pattern", "expected"),
    [
        ("ac-*", ["ac-1", "ac-2", "ac-2.1", "ac-2.1.1", "ac-2.2"]),
        ("ac-?", ["ac-1", "ac-2"]),
        ("*-1", ["ac-1", "au-1", "sc-1"]),
        ("ac-2.?", ["ac-2.1", "ac-2.2"]),
    ],
)
def test_matching_glob_selects_the_whole_id(pattern: str, expected: list[str]) -> None:
    node = {"include-controls": [{"matching": [{"pattern": pattern}]}]}
    chosen = _included(node)
    # An ancestor of a selected control is included too (PRR-010).
    assert [item for item in chosen if item in expected] == expected


def test_matching_without_a_pattern_selects_no_control() -> None:
    assert _included({"include-controls": [{"matching": [{}]}]}) == []


def test_with_child_controls_yes_adds_each_descendant() -> None:
    node = {"include-controls": [{"with-ids": ["ac-2"], "with-child-controls": "yes"}]}
    assert _included(node) == ["ac-2", "ac-2.1", "ac-2.1.1", "ac-2.2"]


def test_with_child_controls_no_and_absent_add_no_descendant() -> None:
    assert _included({"include-controls": [{"with-ids": ["ac-2"]}]}) == ["ac-2"]
    node = {"include-controls": [{"with-ids": ["ac-2"], "with-child-controls": "no"}]}
    assert _included(node) == ["ac-2"]


def test_exclusion_wins_and_applies_with_child_controls() -> None:
    node = {
        "include-all": {},
        "exclude-controls": [{"with-ids": ["ac-2"], "with-child-controls": "yes"}],
    }
    assert _included(node) == ["ac-1", "au-1", "sc-1"]


def test_an_excluded_ancestor_is_not_added_back() -> None:
    node = {
        "include-controls": [{"with-ids": ["ac-2.1.1"]}],
        "exclude-controls": [{"with-ids": ["ac-2.1"]}],
    }
    assert _included(node) == ["ac-2", "ac-2.1.1"]


def test_the_inclusion_of_a_control_includes_each_ancestor() -> None:
    assert _included({"include-controls": [{"with-ids": ["ac-2.1.1"]}]}) == [
        "ac-2",
        "ac-2.1",
        "ac-2.1.1",
    ]


def test_group_holding_an_included_control_at_any_depth_is_included() -> None:
    body = {
        "groups": [
            group("outer", groups=[group("inner", controls=[control("x-1")])]),
            group("none", controls=[control("y-1")]),
        ]
    }
    selection = Selection(body, {"include-controls": [{"with-ids": ["x-1"]}]})
    outer, none = body["groups"]
    assert selection.group_included(outer)
    assert selection.group_included(outer["groups"][0])
    assert not selection.group_included(none)


@pytest.mark.parametrize(
    ("pattern", "text", "matches"),
    [
        ("a[1]", "a[1]", True),
        ("a[1]", "a1", False),
        ("a[!1]", "a[!1]", True),
        ("a.c", "a.c", True),
        ("a.c", "abc", False),
        ("a\\c", "a\\c", True),
        ("a\\*", "a\\xyz", True),
        ("a]b", "a]b", True),
        ("*", "", True),
        ("?", "", False),
        ("a*", "a\nb", True),
    ],
)
def test_glob_translation_reads_only_star_and_question_mark(
    pattern: str, text: str, matches: bool
) -> None:
    assert (glob_regex(pattern).fullmatch(text) is not None) is matches


def test_separate_imports_of_one_catalog_keep_separate_selections() -> None:
    resolver = recorder(c=catalog(controls=[control("ac-1"), control("ac-2")]))
    document = profile(include("ac-1"), include("ac-2"))
    result = resolve(document, resolver)
    assert ids(result["controls"]) == ["ac-1", "ac-2"]
    assert resolver.requests == ["https://example.org/c.json"] * 2


def test_loose_params_of_a_dropped_group_go_under_catalog() -> None:
    source = catalog(
        groups=[
            group(
                "g1",
                params=[{"id": "p1", "props": [KEEP]}],
                controls=[control("ac-1")],
            )
        ]
    )
    result = resolve(profile(include_all()), recorder(c=source))
    assert ids(result["params"]) == ["p1"]
    assert "groups" not in result


def test_loose_param_of_a_dropped_subgroup_goes_under_catalog() -> None:
    source = catalog(
        groups=[
            group(
                "outer",
                groups=[
                    group("inner", params=[{"id": "p1", "props": [KEEP]}]),
                    group("held", controls=[control("ac-1")]),
                ],
            )
        ]
    )
    document = profile(include_all(), merge={"as-is": True})
    result = resolve(document, recorder(c=source))
    assert ids(result["params"]) == ["p1"]
    assert ids(result["groups"][0]["groups"]) == ["held"]


def test_loose_param_stays_in_its_group_and_not_under_catalog() -> None:
    source = catalog(
        groups=[
            group(
                "g1", params=[{"id": "p1", "props": [KEEP]}], controls=[control("ac-1")]
            )
        ]
    )
    document = profile(include_all(), merge={"as-is": True})
    result = resolve(document, recorder(c=source))
    assert ids(result["groups"][0]["params"]) == ["p1"]
    assert "params" not in result
