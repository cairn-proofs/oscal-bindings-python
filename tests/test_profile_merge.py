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

"""Tests for the merge phase of profile resolution.

The phase covers PRR-012 to PRR-017, PRR-032, PRR-033, and PRR-043 to PRR-047.
"""

from __future__ import annotations

from typing import Any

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

SOURCE = catalog(
    controls=[control("top")],
    groups=[
        group(
            "g1",
            params=[{"id": "gp", "props": [KEEP]}],
            props=[{"name": "gp-prop", "value": "1"}],
            controls=[
                control("ac-1"),
                control("ac-2", control("ac-2.1", control("ac-2.1.1"))),
            ],
        ),
        group("g2", controls=[control("au-1")]),
        group("empty"),
    ],
)


def _run(
    merge: dict[str, Any] | None, *imports: dict[str, Any], source: Any = SOURCE
) -> dict[str, Any]:
    members = {} if merge is None else {"merge": merge}
    document = profile(*(imports or (include_all(),)), **members)
    return resolve(document, recorder(c=source))


def _flat(items: list[dict[str, Any]]) -> list[str]:
    """List the ids of controls with each nested control after its parent."""
    found: list[str] = []
    for item in items:
        found.append(item["id"])
        found.extend(_flat(item.get("controls", [])))
    return found


# --- flat, as-is, and the default ---------------------------------------------


def test_prr_017_no_merge_and_flat_and_as_is_false_give_the_same_result() -> None:
    results = [
        _run(None),
        _run({"flat": {}}),
        _run({"as-is": False}),
        _run({"combine": {}, "flat": {}}),
    ]
    assert results[0]["controls"] == results[1]["controls"]
    assert all(result["controls"] == results[0]["controls"] for result in results)
    assert "groups" not in results[0]
    assert ids(results[0]["controls"]) == ["top", "ac-1", "ac-2", "au-1"]


def test_prr_013_flat_discards_a_group_with_keep_always() -> None:
    source = catalog(groups=[group("g", props=[KEEP], controls=[control("ac-1")])])
    result = _run({"flat": {}}, source=source)
    assert ids(result["controls"]) == ["ac-1"]
    assert "groups" not in result


def test_prr_043_a_control_that_no_import_included_is_not_in_the_result() -> None:
    result = _run(None, include("ac-2"))
    assert _flat(result["controls"]) == ["ac-2"]


def test_prr_014_as_is_keeps_groups_with_their_non_control_members() -> None:
    result = _run({"as-is": True}, include_all())
    first = result["groups"][0]
    assert first["id"] == "g1"
    assert first["props"] == [{"name": "gp-prop", "value": "1"}]
    assert first["params"] == [{"id": "gp", "props": [KEEP]}]
    assert ids(result["groups"]) == ["g1", "g2"]
    assert ids(result["controls"]) == ["top"]


def test_prr_014_included_child_of_an_excluded_control_moves_up_to_its_container() -> (
    None
):
    node = include(
        "ac-2.1.1", **{"exclude-controls": [{"with-ids": ["ac-2", "ac-2.1"]}]}
    )
    result = _run({"as-is": True}, node)
    assert ids(result["groups"][0]["controls"]) == ["ac-2.1.1"]


def test_prr_044_two_groups_with_one_id_stay_separate() -> None:
    result = _run({"as-is": True}, include_all(), include_all())
    assert ids(result["groups"]) == ["g1", "g2", "g1", "g2"]


def test_prr_012_two_included_controls_with_one_id_are_both_kept() -> None:
    result = _run(None, include("ac-1"), include("ac-1"))
    assert ids(result["controls"]) == ["ac-1", "ac-1"]


# --- custom --------------------------------------------------------------------


def test_prr_015_custom_holds_only_the_declared_groups() -> None:
    merge = {
        "custom": {
            "groups": [
                {
                    "id": "cg",
                    "title": "Custom",
                    "insert-controls": [{"include-all": {}}],
                }
            ]
        }
    }
    result = _run(merge)
    assert ids(result["groups"]) == ["cg"]
    assert "insert-controls" not in result["groups"][0]
    assert "controls" not in result


def test_prr_015_custom_with_no_groups_and_a_direct_insert_controls() -> None:
    merge = {
        "custom": {"insert-controls": [{"include-controls": [{"with-ids": ["au-1"]}]}]}
    }
    result = _run(merge)
    assert ids(result["controls"]) == ["au-1"]
    assert "groups" not in result


def test_prr_032_included_group_replaces_title_and_class_and_adds_arrays() -> None:
    source = catalog(
        groups=[
            group(
                "g1",
                **{"class": "source"},
                props=[{"name": "p2", "value": "2"}],
                params=[{"id": "gp", "props": [KEEP]}],
                controls=[control("ac-1")],
            )
        ]
    )
    merge = {
        "custom": {
            "groups": [
                {
                    "id": "g1",
                    "title": "Custom",
                    "class": "custom",
                    "props": [{"name": "marking", "value": "1"}],
                    "insert-controls": [{"include-all": {}}],
                }
            ]
        }
    }
    item = _run(merge, source=source)["groups"][0]
    assert item["title"] == "G1"
    assert item["class"] == "source"
    assert [prop["name"] for prop in item["props"]] == ["marking", "p2"]
    assert ids(item["params"]) == ["gp"]


def test_prr_032_a_group_with_no_included_control_does_not_merge() -> None:
    source = catalog(
        groups=[
            group(
                "g1", props=[{"name": "p2", "value": "2"}], controls=[control("ac-1")]
            )
        ]
    )
    merge = {
        "custom": {
            "groups": [
                {
                    "id": "g1",
                    "title": "Custom",
                    "insert-controls": [{"include-all": {}}],
                }
            ]
        }
    }
    document = profile(include("zz-9"), merge=merge)
    item = resolve(document, recorder(c=source))["groups"][0]
    assert item["title"] == "Custom"
    assert "props" not in item


def test_prr_015_a_nested_custom_group_merges_with_its_included_group() -> None:
    merge = {
        "custom": {
            "groups": [
                {
                    "id": "outer",
                    "title": "Outer",
                    "groups": [
                        {
                            "id": "g2",
                            "title": "Inner",
                            "insert-controls": [{"include-all": {}}],
                        }
                    ],
                }
            ]
        }
    }
    outer = _run(merge)["groups"][0]
    assert outer["groups"][0]["title"] == "G2"
    assert ids(outer["groups"][0]["controls"]) == ["top", "ac-1", "ac-2", "au-1"]


def test_prr_032_03_two_included_groups_with_the_id_both_contribute() -> None:
    """PRR-032.03: the last title wins, the last class stays, props append."""
    first = catalog(
        groups=[
            group(
                "g1",
                title="S1",
                **{"class": "c1"},
                props=[{"name": "p-a", "value": "a"}],
                controls=[control("ac-1")],
            )
        ]
    )
    second = catalog(
        groups=[
            group(
                "g1",
                title="S2",
                props=[{"name": "p-b", "value": "b"}],
                controls=[control("ac-2")],
            )
        ]
    )
    document = profile(
        include_all("https://example.org/a.json"),
        include_all("https://example.org/b.json"),
        merge={
            "custom": {
                "groups": [
                    {
                        "id": "g1",
                        "title": "Custom",
                        "props": [{"name": "p-c", "value": "c"}],
                    }
                ]
            }
        },
    )
    result = resolve(document, recorder(a=first, b=second), parsed=False)

    (merged,) = result["groups"]
    assert merged["title"] == "S2"
    assert merged["class"] == "c1"
    assert [prop["name"] for prop in merged["props"]] == ["p-c", "p-a", "p-b"]


def test_prr_032_each_copied_array_and_each_same_source_group_contributes() -> None:
    """PRR-032.03: each array of each matching group appends in order."""
    first = group(
        "g1",
        title="S1",
        params=[{"id": "p-a"}],
        props=[{"name": "marking", "value": "a"}],
        links=[{"href": "https://example.org/a", "rel": "reference"}],
        parts=[{"id": "part-a", "name": "item"}],
        controls=[control("ac-1")],
    )
    second = group(
        "g1",
        title="S2",
        params=[{"id": "p-b"}],
        props=[{"name": "sort-id", "value": "b"}],
        links=[{"href": "https://example.org/b", "rel": "reference"}],
        parts=[{"id": "part-b", "name": "item"}],
        controls=[control("ac-2")],
    )
    source = catalog(groups=[first, second])
    document = profile(
        include_all(),
        merge={
            "custom": {
                "groups": [
                    {
                        "id": "g1",
                        "title": "Custom",
                        "params": [{"id": "p-c"}],
                        "props": [{"name": "label", "value": "c"}],
                        "links": [
                            {"href": "https://example.org/c", "rel": "reference"}
                        ],
                        "parts": [{"id": "part-c", "name": "item"}],
                    }
                ]
            }
        },
    )
    result = resolve(document, recorder(c=source), parsed=False)

    (merged,) = result["groups"]
    assert merged["title"] == "S2"
    assert ids(merged["params"]) == ["p-c", "p-a", "p-b"]
    assert [prop["name"] for prop in merged["props"]] == [
        "label",
        "marking",
        "sort-id",
    ]
    assert [link["href"] for link in merged["links"]] == [
        "https://example.org/c",
        "https://example.org/a",
        "https://example.org/b",
    ]
    assert [part["id"] for part in merged["parts"]] == [
        "part-c",
        "part-a",
        "part-b",
    ]


def test_prr_032_an_excluded_group_of_the_id_does_not_contribute() -> None:
    """PRR-032: a same-id group with no included control is not copied."""
    source = catalog(
        groups=[
            group(
                "g1",
                title="Included",
                props=[{"name": "included", "value": "yes"}],
                controls=[control("ac-1")],
            ),
            group(
                "g1",
                title="Excluded",
                props=[{"name": "excluded", "value": "no"}],
                controls=[control("zz-1")],
            ),
        ]
    )
    document = profile(
        include("ac-1"),
        merge={"custom": {"groups": [{"id": "g1", "title": "Custom"}]}},
    )
    result = resolve(document, recorder(c=source))

    (merged,) = result["groups"]
    assert merged["title"] == "Included"
    assert [prop["name"] for prop in merged["props"]] == ["included"]


def test_prr_016_insert_controls_selects_only_included_controls() -> None:
    merge = {
        "custom": {
            "insert-controls": [{"include-controls": [{"with-ids": ["ac-1", "zz-9"]}]}]
        }
    }
    result = _run(merge, include("ac-1", "au-1"))
    assert ids(result["controls"]) == ["ac-1"]


def test_prr_016_insert_controls_exclude_removes_a_control() -> None:
    merge = {
        "custom": {
            "insert-controls": [
                {"include-all": {}, "exclude-controls": [{"with-ids": ["top", "ac-2"]}]}
            ]
        }
    }
    assert _flat(_run(merge)["controls"]) == ["ac-1", "ac-2.1", "ac-2.1.1", "au-1"]


def test_prr_047_selected_descendants_nest_under_the_nearest_selected_ancestor() -> (
    None
):
    merge = {
        "custom": {
            "insert-controls": [
                {"include-controls": [{"with-ids": ["ac-2", "ac-2.1.1"]}]}
            ]
        }
    }
    result = _run(merge, include("ac-2", "ac-2.1.1"))
    assert ids(result["controls"]) == ["ac-2"]
    assert ids(result["controls"][0]["controls"]) == ["ac-2.1.1"]


# --- order ---------------------------------------------------------------------


def _ids_of(source_ids: list[str], order: str | None) -> list[str]:
    source = catalog(controls=[control(item) for item in source_ids])
    node: dict[str, Any] = {"include-all": {}}
    if order is not None:
        node["order"] = order
    return ids(_run({"custom": {"insert-controls": [node]}}, source=source)["controls"])


@pytest.mark.parametrize(
    ("order", "expected"),
    [
        (None, ["ac-2", "ac-1", "AC-1"]),
        ("keep", ["ac-2", "ac-1", "AC-1"]),
        ("ascending", ["AC-1", "ac-1", "ac-2"]),
        ("descending", ["ac-2", "ac-1", "AC-1"]),
    ],
)
def test_prr_033_orders(order: str | None, expected: list[str]) -> None:
    assert _ids_of(["ac-2", "ac-1", "AC-1"], order) == expected


def test_prr_033_code_point_order_puts_a_bmp_character_before_a_supplementary_one() -> (
    None
):
    assert _ids_of(["\U0001d400", "\uff21"], "ascending") == ["\uff21", "\U0001d400"]
    assert _ids_of(["\uff21", "\U0001d400"], "descending") == ["\U0001d400", "\uff21"]


def test_prr_033_ascending_sorts_the_controls_of_all_imports_together() -> None:
    resolver = recorder(
        a=catalog(controls=[control("ac-2")]), b=catalog(controls=[control("ac-1")])
    )
    document = profile(
        include_all("https://example.org/a.json"),
        include_all("https://example.org/b.json"),
        merge={
            "custom": {"insert-controls": [{"include-all": {}, "order": "ascending"}]}
        },
    )
    assert ids(resolve(document, resolver)["controls"]) == ["ac-1", "ac-2"]


def test_prr_033_children_sort_inside_their_parent() -> None:
    source = catalog(controls=[control("a", control("a-2"), control("a-1"))])
    merge = {"custom": {"insert-controls": [{"include-all": {}, "order": "ascending"}]}}
    result = _run(merge, source=source)
    assert ids(result["controls"][0]["controls"]) == ["a-1", "a-2"]


# --- document order ------------------------------------------------------------


def test_prr_045_document_order_puts_controls_before_groups() -> None:
    source = catalog(
        controls=[control("c-top")],
        groups=[group("g", controls=[control("c-group")])],
    )
    result = _run(None, source=source)
    assert ids(result["controls"]) == ["c-top", "c-group"]
