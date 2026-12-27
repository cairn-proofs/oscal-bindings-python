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

"""Tests for the modify phase of profile resolution.

The phase covers PRR-018 to PRR-025, PRR-034, PRR-037, PRR-039, PRR-048, and
PRR-049.
"""

from __future__ import annotations

from typing import Any

import pytest
from support.profiles import (
    catalog,
    control,
    group,
    include_all,
    profile,
    recorder,
    resolve,
)

from oscal_bindings import models

OSCAL = "http://csrc.nist.gov/ns/oscal"
LABEL = {"name": "label", "value": "x"}
MARK = {"name": "marking", "value": "m"}


def _source() -> dict[str, Any]:
    return catalog(
        params=[{"id": "loose", "label": "loose"}],
        controls=[
            control(
                "ac-1",
                params=[
                    {"id": "p1", "label": "one", "values": ["a", "b"]},
                    {
                        "id": "p2",
                        "label": "two",
                        "props": [
                            {
                                "name": "x",
                                "value": "old",
                                "uuid": "00000000-0000-4000-8000-0000000000a1",
                            }
                        ],
                    },
                ],
                props=[
                    LABEL,
                    {"name": "sort-id", "value": "1", "ns": "http://example.org/ns"},
                ],
                links=[{"href": "#a", "rel": "reference"}],
                parts=[
                    {
                        "id": "ac-1_smt",
                        "name": "statement",
                        "props": [LABEL],
                        "parts": [{"id": "ac-1_smt.a", "name": "item", "prose": "A"}],
                    },
                    {"id": "ac-1_gdn", "name": "guidance", "prose": "G"},
                ],
            ),
            control("ac-2", control("ac-2.1", props=[LABEL])),
        ],
    )


def _modify(
    modify: dict[str, Any], source: dict[str, Any] | None = None
) -> dict[str, Any]:
    document = profile(include_all(), modify=modify)
    return resolve(document, recorder(c=source or _source()))


def _control(result: dict[str, Any], control_id: str = "ac-1") -> dict[str, Any]:
    found = next(item for item in result["controls"] if item["id"] == control_id)
    assert isinstance(found, dict)
    return found


def _alter(
    *,
    removes: list[dict[str, Any]] | None = None,
    adds: list[dict[str, Any]] | None = None,
    control_id: str = "ac-1",
) -> dict[str, Any]:
    alter: dict[str, Any] = {"control-id": control_id}
    if removes is not None:
        alter["removes"] = removes
    if adds is not None:
        alter["adds"] = adds
    return {"alters": [alter]}


# --- set-parameter -------------------------------------------------------------


def test_prr_018_set_parameter_finds_a_loose_param() -> None:
    result = _modify({"set-parameters": [{"param-id": "loose", "label": "new"}]})
    assert result["params"] == [{"id": "loose", "label": "new"}]


def test_prr_018_a_param_id_with_no_param_is_ignored() -> None:
    result = _modify({"set-parameters": [{"param-id": "none", "label": "new"}]})
    assert [p["label"] for p in _control(result)["params"]] == ["one", "two"]


def test_prr_019_each_scalar_member_replaces_the_existing_member() -> None:
    result = _modify(
        {
            "set-parameters": [
                {
                    "param-id": "p1",
                    "label": "new",
                    "usage": "u",
                    "class": "c",
                    "depends-on": "p2",
                    "values": ["z"],
                }
            ]
        }
    )
    param = _control(result)["params"][0]
    assert (param["label"], param["usage"], param["class"]) == ("new", "u", "c")
    assert (param["depends-on"], param["values"]) == ("p2", ["z"])


def test_prr_019_select_is_copied_and_a_value_does_not_remove_it() -> None:
    result = _modify(
        {
            "set-parameters": [
                {"param-id": "p2", "select": {"how-many": "one", "choice": ["a"]}}
            ]
        }
    )
    assert _control(result)["params"][1]["select"] == {
        "how-many": "one",
        "choice": ["a"],
    }


def test_prr_019_props_replace_by_uuid_and_add_otherwise() -> None:
    uuid = "00000000-0000-4000-8000-0000000000a1"
    result = _modify(
        {
            "set-parameters": [
                {
                    "param-id": "p2",
                    "props": [{"name": "marking", "value": "new", "uuid": uuid}, MARK],
                }
            ]
        }
    )
    props = _control(result)["params"][1]["props"]
    assert [(p["name"], p["value"]) for p in props] == [
        ("marking", "new"),
        ("marking", "m"),
    ]


def test_prr_019_links_constraints_and_guidelines_add() -> None:
    setting = {
        "param-id": "p1",
        "links": [{"href": "#x"}],
        "constraints": [{"tests": [{"expression": "e"}]}],
        "guidelines": [{"prose": "g"}],
    }
    existing = {
        "id": "p1",
        "links": [{"href": "#y"}],
        "constraints": [{"tests": [{"expression": "f"}]}],
        "guidelines": [{"prose": "h"}],
    }
    source = catalog(controls=[control("ac-1", params=[existing])])
    param = _control(_modify({"set-parameters": [setting]}, source))["params"][0]
    assert [link["href"] for link in param["links"]] == ["#y", "#x"]
    assert len(param["constraints"]) == len(param["guidelines"]) == 2


def test_prr_046_a_param_that_set_parameter_names_is_not_pruned() -> None:
    result = _modify({"set-parameters": [{"param-id": "loose", "usage": "u"}]})
    assert result["params"][0]["id"] == "loose"
    assert "params" not in _modify({})


# --- add -----------------------------------------------------------------------


def test_prr_021_an_add_without_by_id_replaces_the_title_and_appends() -> None:
    result = _modify(
        _alter(adds=[{"title": "New", "props": [MARK], "params": [{"id": "p3"}]}])
    )
    item = _control(result)
    assert item["title"] == "New"
    assert [p["name"] for p in item["props"]] == ["label", "sort-id", "marking"]
    assert [p["id"] for p in item["params"]] == ["p1", "p2", "p3"]


@pytest.mark.parametrize(
    ("position", "first"),
    [
        ("starting", "marking"),
        ("before", "marking"),
        ("ending", "label"),
        ("after", "label"),
        (None, "label"),
    ],
)
def test_prr_021_position_of_an_add_without_by_id(
    position: str | None, first: str
) -> None:
    add: dict[str, Any] = {"props": [MARK]}
    if position:
        add["position"] = position
    props = _control(_modify(_alter(adds=[add])))["props"]
    assert props[0]["name"] == first


def test_prr_023_an_add_with_by_id_applies_to_the_object_and_not_the_control() -> None:
    add = {
        "by-id": "ac-1_smt",
        "position": "starting",
        "parts": [{"name": "item", "id": "new"}],
    }
    item = _control(_modify(_alter(adds=[add])))
    assert [p["id"] for p in item["parts"][0]["parts"]] == ["new", "ac-1_smt.a"]
    assert [p["id"] for p in item["parts"]] == ["ac-1_smt", "ac-1_gdn"]


def test_prr_023_an_add_to_a_nested_part_finds_the_first_object_in_document_order() -> (
    None
):
    add = {"by-id": "ac-1_smt.a", "props": [MARK]}
    item = _control(_modify(_alter(adds=[add])))
    assert item["parts"][0]["parts"][0]["props"] == [MARK]


def test_prr_023_an_unknown_by_id_makes_the_add_inoperative() -> None:
    before = _modify({})
    after = _modify(_alter(adds=[{"by-id": "none", "props": [MARK]}]))
    assert _control(after) == _control(before)


def test_prr_034_starting_and_ending_create_the_array_when_the_target_has_none() -> (
    None
):
    add = {"by-id": "ac-1_gdn", "position": "ending", "props": [MARK]}
    assert _control(_modify(_alter(adds=[add])))["parts"][1]["props"] == [MARK]
    add = {"by-id": "ac-1_gdn", "position": "starting", "links": [{"href": "#x"}]}
    assert _control(_modify(_alter(adds=[add])))["parts"][1]["links"] == [
        {"href": "#x"}
    ]


def test_prr_034_ending_puts_the_contents_after_the_existing_items() -> None:
    add = {"by-id": "ac-1_smt", "position": "ending", "props": [MARK]}
    props = _control(_modify(_alter(adds=[add])))["parts"][0]["props"]
    assert [p["name"] for p in props] == ["label", "marking"]


def test_prr_048_before_and_after_put_a_part_beside_the_target() -> None:
    new = {"name": "item", "id": "new"}
    before = _control(
        _modify(
            _alter(adds=[{"by-id": "ac-1_gdn", "position": "before", "parts": [new]}])
        )
    )
    after = _control(
        _modify(
            _alter(adds=[{"by-id": "ac-1_smt", "position": "after", "parts": [new]}])
        )
    )
    assert [p["id"] for p in before["parts"]] == ["ac-1_smt", "new", "ac-1_gdn"]
    assert [p["id"] for p in after["parts"]] == ["ac-1_smt", "new", "ac-1_gdn"]


def test_prr_048_contents_of_another_kind_go_to_the_parent_array() -> None:
    before = _control(
        _modify(
            _alter(adds=[{"by-id": "ac-1_gdn", "position": "before", "props": [MARK]}])
        )
    )
    after = _control(
        _modify(
            _alter(adds=[{"by-id": "ac-1_gdn", "position": "after", "props": [MARK]}])
        )
    )
    assert before["props"][0] == MARK
    assert after["props"][-1] == MARK


@pytest.mark.spec("PRR-052.01")
def test_prr_052_01_a_title_inside_a_part() -> None:
    """PRR-052.01: `starting` gives the part a title, not the control."""
    add = {"by-id": "ac-1_smt", "position": "starting", "title": "New"}
    item = _control(_modify(_alter(adds=[add])))

    assert item["parts"][0]["title"] == "New"
    assert item["title"] == "AC-1"


@pytest.mark.spec("PRR-052.02")
def test_prr_052_02_a_title_for_a_param_is_ignored() -> None:
    """PRR-052.02: the param gets the prop and no title."""
    add = {
        "by-id": "p1",
        "position": "starting",
        "title": "New",
        "props": [MARK],
    }
    item = _control(_modify(_alter(adds=[add])))
    param = item["params"][0]

    assert param["props"][-1] == MARK
    assert "title" not in param
    assert item["title"] == "AC-1"


@pytest.mark.spec("PRR-052.03")
def test_prr_052_03_a_title_after_a_part_is_ignored() -> None:
    """PRR-052.03: `after` inserts the part and changes no title."""
    new = {"id": "new", "name": "item"}
    add = {
        "by-id": "ac-1_smt",
        "position": "after",
        "title": "New",
        "parts": [new],
    }
    item = _control(_modify(_alter(adds=[add])))

    assert [part["id"] for part in item["parts"]] == [
        "ac-1_smt",
        "new",
        "ac-1_gdn",
    ]
    assert "title" not in item["parts"][1]
    assert item["parts"][0].get("title") is None
    assert item["title"] == "AC-1"


def test_prr_052_ending_replaces_the_title_of_a_part() -> None:
    """PRR-052 item 1: `ending` replaces an existing part title."""
    source = _source()
    source["catalog"]["controls"][0]["parts"][0]["title"] = "Old"
    add = {"by-id": "ac-1_smt", "position": "ending", "title": "New"}
    item = _control(_modify(_alter(adds=[add]), source))

    assert item["parts"][0]["title"] == "New"
    assert item["title"] == "AC-1"


def test_prr_052_ending_replaces_the_title_of_a_control() -> None:
    """PRR-052 item 1: `ending` replaces a nested control title."""
    source = catalog(controls=[control("ac-1", control("ac-2", title="Old"))])
    add = {"by-id": "ac-2", "position": "ending", "title": "New"}
    result = _modify(_alter(adds=[add]), source)

    assert result["controls"][0]["controls"][0]["title"] == "New"
    assert result["controls"][0]["title"] == "AC-1"


@pytest.mark.parametrize("name", ["Part", "Control"])
def test_prr_052_only_a_part_and_a_control_have_a_title_member(name: str) -> None:
    """Design fact 11: only Part and Control define `title`."""
    assert "title" in getattr(models, name).model_fields


@pytest.mark.parametrize(
    "name", ["Property", "Link", "ParameterWithSelect", "ParameterWithValues"]
)
def test_prr_052_the_other_targets_have_no_title_member(name: str) -> None:
    """Design fact 11: params, props, and links have no `title` member."""
    assert "title" not in getattr(models, name).model_fields


def test_prr_024_an_alter_applies_to_a_nested_control() -> None:
    result = _modify(_alter(control_id="ac-2.1", adds=[{"props": [MARK]}]))
    assert _control(result, "ac-2")["controls"][0]["props"][-1] == MARK
    add = {"by-id": "ac-2.1", "position": "ending", "props": [MARK]}
    result = _modify(_alter(control_id="ac-2", adds=[add]))
    assert _control(result, "ac-2")["controls"][0]["props"][-1] == MARK


def test_prr_020_an_alter_applies_to_the_first_control_with_the_id_only() -> None:
    document = profile(
        include_all(), include_all(), modify=_alter(adds=[{"title": "first"}])
    )
    result = resolve(document, recorder(c=_source()))
    assert [item["title"] for item in result["controls"] if item["id"] == "ac-1"] == [
        "first",
        "AC-1",
    ]


# --- remove --------------------------------------------------------------------


def test_prr_025_by_item_name_removes_at_any_depth_but_not_nested_controls() -> None:
    result = _modify(_alter(control_id="ac-1", removes=[{"by-item-name": "prop"}]))
    item = _control(result)
    assert "props" not in item
    assert "props" not in item["parts"][0]
    assert "props" not in item["params"][1]
    result = _modify(_alter(control_id="ac-2", removes=[{"by-item-name": "prop"}]))
    assert _control(result, "ac-2")["controls"][0]["props"] == [LABEL]


def test_prr_037_an_emptied_array_is_removed_and_a_partly_emptied_array_stays() -> None:
    item = _control(_modify(_alter(removes=[{"by-name": "sort-id"}])))
    assert item["props"] == [LABEL]
    item = _control(_modify(_alter(removes=[{"by-item-name": "link"}])))
    assert "links" not in item


def test_prr_049_by_ns_matches_the_oscal_namespace_for_an_object_with_no_ns() -> None:
    item = _control(_modify(_alter(removes=[{"by-ns": OSCAL, "by-item-name": "prop"}])))
    assert [p["name"] for p in item["props"]] == ["sort-id"]
    item = _control(_modify(_alter(removes=[{"by-ns": "http://example.org/ns"}])))
    assert [p["name"] for p in item["props"]] == ["label"]


def test_prr_049_by_ns_applies_only_to_parts_and_props() -> None:
    item = _control(_modify(_alter(removes=[{"by-ns": OSCAL}])))
    assert len(item["params"]) == 2
    assert "links" in item
    assert "parts" not in item
    assert [p["name"] for p in item["props"]] == ["sort-id"]


def test_prr_049_each_criterion_must_match() -> None:
    item = _control(
        _modify(_alter(removes=[{"by-item-name": "part", "by-id": "ac-1_gdn"}]))
    )
    assert [p["id"] for p in item["parts"]] == ["ac-1_smt"]
    item = _control(
        _modify(_alter(removes=[{"by-item-name": "param", "by-class": "none"}]))
    )
    assert len(item["params"]) == 2


def test_prr_049_by_id_and_by_class_match_id_and_class() -> None:
    source = catalog(
        controls=[
            control(
                "ac-1",
                parts=[
                    {"id": "x", "name": "n", "class": "c"},
                    {"id": "y", "name": "n", "class": "d"},
                ],
            )
        ]
    )
    item = _control(_modify(_alter(removes=[{"by-class": "c"}]), source))
    assert [p["id"] for p in item["parts"]] == ["y"]


def test_prr_025_a_remove_with_no_criterion_removes_nothing() -> None:
    item = _control(_modify(_alter(removes=[{}])))
    assert len(item["props"]) == 2


def test_prr_039_a_remove_comes_before_an_add_in_one_alter() -> None:
    alter = _alter(
        removes=[{"by-id": "ac-1_gdn"}],
        adds=[{"parts": [{"id": "ac-1_gdn", "name": "guidance", "prose": "new"}]}],
    )
    item = _control(_modify(alter))
    assert [p["id"] for p in item["parts"]] == ["ac-1_smt", "ac-1_gdn"]
    assert item["parts"][1]["prose"] == "new"


def test_a_removed_part_takes_its_nested_parts_with_it() -> None:
    item = _control(_modify(_alter(removes=[{"by-id": "ac-1_smt"}])))
    assert [p["id"] for p in item["parts"]] == ["ac-1_gdn"]


# --- the order of set-parameter and alter (design D6) --------------------------


def test_set_parameters_run_before_alters_in_the_model_order() -> None:
    """A param that an alter adds is not a target of a set-parameter."""
    modify = {
        "set-parameters": [{"param-id": "p3", "label": "set"}],
        **_alter(adds=[{"params": [{"id": "p3", "label": "added"}]}]),
    }
    params = _control(_modify(modify))["params"]
    assert params[-1] == {"id": "p3", "label": "added"}


def test_a_set_parameter_changes_a_param_before_an_alter_removes_it() -> None:
    modify = {
        "set-parameters": [{"param-id": "p1", "label": "set"}],
        **_alter(removes=[{"by-id": "p1"}]),
    }
    assert [p["id"] for p in _control(_modify(modify))["params"]] == ["p2"]


def test_set_parameter_targets_a_param_of_a_group() -> None:
    source = catalog(
        groups=[group("g", params=[{"id": "gp"}], controls=[control("ac-1")])]
    )
    document = profile(
        include_all(),
        merge={"as-is": True},
        modify={"set-parameters": [{"param-id": "gp", "label": "L"}]},
    )
    assert resolve(document, recorder(c=source))["groups"][0]["params"] == [
        {"id": "gp", "label": "L"}
    ]
