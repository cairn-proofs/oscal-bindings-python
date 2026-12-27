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

"""Tests for the assembly phase of profile resolution.

They cover the metadata, the back-matter, the pruning, the schema check, and the
`uuid` (PRR-002, PRR-026 to PRR-030, PRR-035 to PRR-038, PRR-041, PRR-046, PRR-050).
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from support.profiles import (
    BASE,
    KEEP,
    PROFILE_UUID,
    TIMESTAMP,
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
from support.spec_artifact import schema_path

import oscal_bindings as ob
from oscal_bindings import v1
from oscal_bindings.v1 import _profile_assembly

R1 = "00000000-0000-4000-8000-0000000000e1"
R2 = "00000000-0000-4000-8000-0000000000e2"
R3 = "00000000-0000-4000-8000-0000000000e3"


def _links(*uuids: str) -> list[dict[str, str]]:
    return [{"href": f"#{item}", "rel": "reference"} for item in uuids]


def _one(
    version: str, imported: str = "1.2.3", *, parsed: bool = True, **members: Any
) -> dict[str, Any]:
    document = profile(include_all(), oscal_version=version, **members)
    return resolve(document, recorder(c=catalog(oscal_version=imported)), parsed=parsed)


# --- the oscal-version -----------------------------------------------------------


@pytest.mark.parametrize(
    ("own", "imported", "expected"),
    [
        ("1.2.3", "1.1.0", "1.2.3"),
        ("1.1.0", "1.2.3", "1.2.3"),
        ("1.2.0", "1.2.3", "1.2.3"),
        ("1.2.3", "1.2.10", "1.2.3"),
        ("1.0.0", "1.0.0", "1.0.0"),
        ("1.3.0", "1.3.1", "1.2.3"),
        ("1.10.0", "1.2.0", "1.2.3"),
    ],
)
def test_prr_027_oscal_version_is_the_highest_capped_at_the_active_release(
    own: str, imported: str, expected: str
) -> None:
    assert _one(own, imported)["metadata"]["oscal-version"] == expected


@pytest.mark.spec("PRR-027.07")
def test_prr_027_the_comparison_reads_each_part_as_a_number() -> None:
    assert _one("1.0.9", "1.0.10")["metadata"]["oscal-version"] == "1.0.10"


@pytest.mark.parametrize(
    "skipped",
    ["1.0.0-rc2", "1.2", "1.2.3.4", "1.2.x", "v1.2.3", "١.2.3"],  # noqa: RUF001
)
@pytest.mark.spec("PRR-027.04")
def test_prr_027_a_version_that_is_not_comparable_is_skipped(skipped: str) -> None:
    assert _one("1.2.3", skipped)["metadata"]["oscal-version"] == "1.2.3"


@pytest.mark.spec("PRR-027.05")
def test_prr_027_no_comparable_value_gives_the_active_release() -> None:
    assert _one("abc", "1.0.0-rc2")["metadata"]["oscal-version"] == "1.2.3"


def test_prr_027_a_huge_comparable_version_does_not_call_int() -> None:
    """D8: numeric order and the cap stay above the int-string limit."""
    assert _one("1.2.3", "1.2." + "9" * 5000)["metadata"]["oscal-version"] == ("1.2.3")


@pytest.mark.spec("PRR-027.06")
def test_prr_027_a_part_with_a_leading_zero_is_not_comparable() -> None:
    assert _one("1.1.0", "1.02.0")["metadata"]["oscal-version"] == "1.1.0"


@pytest.mark.spec("PRR-041.03")
def test_prr_041_a_non_comparable_value_of_another_major_is_an_error() -> None:
    with pytest.raises(ob.OscalResolutionError):
        _one("2.0.0-rc1", parsed=False)


@pytest.mark.parametrize(
    ("own", "imported"), [("2.0.0", "2.0.0"), ("1.2.3", "2.0.0"), ("0.9.0", "1.2.3")]
)
@pytest.mark.spec("PRR-041.01")
def test_prr_041_a_major_version_that_differs_is_a_resolution_error(
    own: str, imported: str
) -> None:
    with pytest.raises(ob.OscalResolutionError):
        _one(own, imported, parsed=False)


def test_prr_027_the_active_release_is_read_at_call_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(v1, "__oscal_schema_version__", "1.1.0")
    assert _one("1.0.0", "1.1.0")["metadata"]["oscal-version"] == "1.1.0"
    assert _one("1.0.0", "1.0.5")["metadata"]["oscal-version"] == "1.0.5"
    monkeypatch.setattr(v1, "__oscal_schema_version__", "2.0.0")
    with pytest.raises(ob.OscalResolutionError):
        _one("1.0.0", "1.0.0", parsed=False)


# --- the metadata ----------------------------------------------------------------


def test_prr_028_metadata_holds_exactly_the_listed_members() -> None:
    result = _one("1.2.3")
    assert set(result["metadata"]) == {
        "title",
        "last-modified",
        "version",
        "oscal-version",
        "links",
    }
    assert result["metadata"]["title"] == "profile"
    assert result["metadata"]["version"] == "1"
    assert result["metadata"]["last-modified"] == TIMESTAMP


def test_prr_035_source_profile_link_has_the_base_uri_without_its_fragment() -> None:
    result = resolve(
        profile(include_all()), recorder(c=catalog()), base_uri=BASE + "#frag"
    )
    assert result["metadata"]["links"] == [{"href": BASE, "rel": "source-profile"}]


def test_prr_035_with_no_base_uri_a_prop_holds_the_profile_uuid() -> None:
    result = resolve(profile(include_all()), recorder(c=catalog()), base_uri=None)
    assert result["metadata"]["props"] == [
        {"name": "source-profile-uuid", "value": PROFILE_UUID}
    ]
    assert "links" not in result["metadata"]


def test_prr_036_roles_and_parties_with_keep_always_are_copied_in_import_order() -> (
    None
):
    def source(tag: str) -> dict[str, Any]:
        return catalog(
            meta={
                "roles": [
                    {"id": f"r{tag}-1", "title": "R", "props": [KEEP]},
                    {"id": f"r{tag}-2", "title": "R"},
                ],
                "parties": [
                    {
                        "uuid": f"00000000-0000-4000-8000-00000000000{tag}",
                        "type": "person",
                        "props": [KEEP],
                    },
                    {
                        "uuid": f"00000000-0000-4000-8000-0000000000{tag}{tag}",
                        "type": "person",
                    },
                ],
            }
        )

    resolver = recorder(a=source("1"), b=source("2"))
    document = profile(
        include_all("https://example.org/a.json"),
        include_all("https://example.org/b.json"),
    )
    metadata = resolve(document, resolver)["metadata"]
    assert ids(metadata["roles"]) == ["r1-1", "r2-1"]
    assert [party["uuid"][-1] for party in metadata["parties"]] == ["1", "2"]


def test_prr_036_the_roles_of_an_imported_profile_come_from_its_resolved_catalog() -> (
    None
):
    inner = profile(
        include_all("https://example.org/c.json"),
        profile_uuid="00000000-0000-4000-8000-00000000000b",
    )
    resolver = recorder(
        b=inner,
        c=catalog(
            meta={
                "roles": [
                    {"id": "kept", "title": "K", "props": [KEEP]},
                    {"id": "dropped", "title": "D"},
                ]
            }
        ),
    )
    metadata = resolve(profile(include_all("https://example.org/b.json")), resolver)[
        "metadata"
    ]
    assert ids(metadata["roles"]) == ["kept"]


# --- the back-matter -------------------------------------------------------------


def _with_resources(
    *resources: dict[str, Any], link_to: tuple[str, ...] = ()
) -> dict[str, Any]:
    members = {"links": _links(*link_to)} if link_to else {}
    return catalog(
        controls=[control("ac-1", **members)],
        **{"back-matter": {"resources": list(resources)}},
    )


def _titles(result: dict[str, Any]) -> list[str]:
    return [
        resource["title"]
        for resource in result.get("back-matter", {}).get("resources", [])
    ]


def test_prr_029_resources_of_the_imports_come_first_and_the_profile_last() -> None:
    resolver = recorder(
        a=_with_resources({"uuid": R1, "title": "A"}, link_to=(R1,)),
        b=_with_resources({"uuid": R2, "title": "B"}, link_to=(R2,)),
    )
    document = profile(
        include_all("https://example.org/a.json"),
        include_all("https://example.org/b.json"),
        **{"back-matter": {"resources": [{"uuid": R3, "title": "P"}]}},
    )
    document["profile"]["modify"] = {
        "alters": [{"control-id": "ac-1", "adds": [{"links": _links(R3)}]}]
    }
    assert _titles(resolve(document, resolver)) == ["A", "B", "P"]


def test_prr_029_a_later_resource_with_the_uuid_replaces_the_earlier_one_in_place() -> (
    None
):
    resolver = recorder(
        a=_with_resources(
            {"uuid": R1, "title": "R1"}, {"uuid": R2, "title": "R2"}, link_to=(R1, R2)
        ),
        b=_with_resources({"uuid": R1, "title": "R1-b"}, link_to=(R1,)),
    )
    document = profile(
        include_all("https://example.org/a.json"),
        include_all("https://example.org/b.json"),
    )
    assert _titles(resolve(document, resolver)) == ["R1-b", "R2"]


def test_prr_029_keep_always_is_not_replaced_unless_the_later_resource_has_it_too() -> (
    None
):
    kept = {"uuid": R1, "title": "kept", "props": [KEEP]}
    other = {"uuid": R1, "title": "other"}
    again = {"uuid": R1, "title": "again", "props": [KEEP]}
    for first, second, expected in [
        (kept, other, "kept"),
        (kept, again, "again"),
        (other, kept, "kept"),
    ]:
        resolver = recorder(a=_with_resources(first), b=_with_resources(second))
        document = profile(
            include_all("https://example.org/a.json"),
            include_all("https://example.org/b.json"),
        )
        assert _titles(resolve(document, resolver)) == [expected]


def test_prr_029_a_resource_of_the_profile_replaces_one_of_an_import() -> None:
    resolver = recorder(
        c=_with_resources({"uuid": R1, "title": "import"}, link_to=(R1,))
    )
    document = profile(
        include_all(),
        **{"back-matter": {"resources": [{"uuid": R1, "title": "profile"}]}},
    )
    assert _titles(resolve(document, resolver)) == ["profile"]


# --- references and pruning ------------------------------------------------------


def _pruned(source: dict[str, Any], **members: Any) -> dict[str, Any]:
    return resolve(profile(include_all(), **members), recorder(c=source))


def test_prr_030_an_unused_loose_param_and_an_unused_resource_go() -> None:
    source = catalog(
        params=[{"id": "p1"}],
        controls=[control("ac-1")],
        **{"back-matter": {"resources": [{"uuid": R1, "title": "R"}]}},
    )
    result = _pruned(source)
    assert "params" not in result
    assert "back-matter" not in result


def test_prr_030_keep_always_params_and_resources_stay() -> None:
    source = catalog(
        params=[{"id": "p1", "props": [KEEP]}],
        controls=[control("ac-1")],
        **{"back-matter": {"resources": [{"uuid": R1, "title": "R", "props": [KEEP]}]}},
    )
    result = _pruned(source)
    assert ids(result["params"]) == ["p1"]
    assert _titles(result) == ["R"]


_MARKUP_DEFINITIONS = frozenset({"MarkupLineDatatype", "MarkupMultilineDatatype"})


def _is_markup_schema(
    schema: Any, definitions: dict[str, Any], seen: frozenset[str] = frozenset()
) -> bool:
    """Return whether a property schema resolves to a markup value."""
    if not isinstance(schema, dict):
        return False
    reference = schema.get("$ref")
    if isinstance(reference, str) and reference.startswith("#/definitions/"):
        name = reference.removeprefix("#/definitions/")
        if name in _MARKUP_DEFINITIONS:
            return True
        if name in seen:
            return False
        return _is_markup_schema(definitions.get(name), definitions, seen | {name})
    if schema.get("type") == "array":
        return _is_markup_schema(schema.get("items"), definitions, seen)
    return any(
        _is_markup_schema(child, definitions, seen)
        for key in ("allOf", "anyOf", "oneOf")
        for child in schema.get(key, [])
    )


def _member_schema_kinds() -> dict[str, set[bool]]:
    """Map each member name of the catalog schema to its markup verdicts."""
    path = schema_path().with_name("oscal_catalog_schema.json")
    schema = json.loads(path.read_text(encoding="utf-8"))
    definitions = schema.get("definitions", {})
    found: dict[str, set[bool]] = {}

    def walk(node: Any) -> None:
        if isinstance(node, list):
            for entry in node:
                walk(entry)
            return
        if not isinstance(node, dict):
            return
        properties = node.get("properties")
        if isinstance(properties, dict):
            for name, child in properties.items():
                found.setdefault(name, set()).add(_is_markup_schema(child, definitions))
        for key, child in node.items():
            if key != "properties":
                walk(child)

    walk(schema)
    return found


@pytest.mark.spec("PRR-053.01")
def test_prr_053_01_a_markup_value_uses_one_of_the_eight_member_names() -> None:
    """PRR-053.01: prose is markup, and a prop value is not."""
    item = control(
        "c1",
        parts=[{"name": "statement", "prose": "A"}],
        props=[{"name": "p", "value": "B"}],
    )
    pairs = [
        (text, markup)
        for text, markup in _profile_assembly._strings(item, "control")  # noqa: SLF001
        if text in {"A", "B"}
    ]
    assert pairs == [("A", True), ("B", False)]


def test_prr_053_the_catalog_schema_defines_the_markup_member_names() -> None:
    """The eight markup names come from the pinned catalog schema."""
    kinds = _member_schema_kinds()
    markup_names = {name for name, verdicts in kinds.items() if True in verdicts}
    other_names = {name for name, verdicts in kinds.items() if False in verdicts}

    assert markup_names == set(_profile_assembly._MARKUP_KEYS)  # noqa: SLF001
    assert markup_names.isdisjoint(other_names)


@pytest.mark.spec("PRR-038.04")
def test_prr_038_04_a_marker_in_a_prop_value_does_not_keep_a_param() -> None:
    """PRR-038.04: a prop value is not markup, so its marker names nothing."""
    source = catalog(
        params=[{"id": "p1"}],
        controls=[
            control(
                "ac-1",
                props=[{"name": "marker", "value": "{{insert:param,p1}}"}],
            )
        ],
    )
    assert "params" not in _pruned(source)


def test_prr_038_an_insert_marker_names_a_param_with_optional_whitespace() -> None:
    texts = [
        "{{insert:param,p1}}",
        "{{ insert : param , p1 }}",
        "{{\tinsert:\nparam,\tp1\n}}",
    ]
    for text in texts:
        source = catalog(
            params=[{"id": "p1"}, {"id": "p2"}],
            controls=[control("ac-1", parts=[{"name": "statement", "prose": text}])],
        )
        assert ids(_pruned(source)["params"]) == ["p1"], text


@pytest.mark.parametrize(
    "text",
    [
        "{{ insert: param p1 }}",
        "{{ insert: control, p1 }}",
        "{ insert: param, p1 }",
        "insert: param, p1",
    ],
)
def test_prr_038_text_that_is_not_an_insert_marker_names_nothing(text: str) -> None:
    source = catalog(
        params=[{"id": "p1"}],
        controls=[control("ac-1", parts=[{"name": "statement", "prose": text}])],
    )
    assert "params" not in _pruned(source)


def test_prr_038_a_hash_reference_names_the_resource_with_that_uuid() -> None:
    source = _with_resources(
        {"uuid": R1, "title": "R1"}, {"uuid": R2, "title": "R2"}, link_to=(R2,)
    )
    assert _titles(_pruned(source)) == ["R2"]


def test_prr_038_the_longest_identifier_wins() -> None:
    source = catalog(
        params=[{"id": "p1"}, {"id": "p1-b"}],
        controls=[control("ac-1", links=[{"href": "#p1-b"}])],
    )
    assert ids(_pruned(source)["params"]) == ["p1-b"]
    source = catalog(
        params=[{"id": "p"}],
        controls=[control("ac-1", links=[{"href": "#p-long"}]), control("p-long")],
    )
    assert "params" not in _pruned(source)


def test_prr_038_a_reference_in_the_middle_of_a_string_counts() -> None:
    source = catalog(
        params=[{"id": "p1"}],
        controls=[
            control(
                "ac-1",
                parts=[{"name": "statement", "prose": "see [x](#p1) and (#none)"}],
            )
        ],
    )
    assert ids(_pruned(source)["params"]) == ["p1"]


def test_prr_046_two_unused_objects_that_name_each_other_both_go() -> None:
    source = catalog(
        params=[
            {"id": "p1", "links": [{"href": "#p2"}]},
            {"id": "p2", "links": [{"href": "#p1"}]},
        ],
        controls=[control("ac-1")],
    )
    assert "params" not in _pruned(source)


def test_prr_046_an_object_reachable_through_a_kept_object_stays() -> None:
    source = catalog(
        params=[{"id": "p1", "links": [{"href": f"#{R1}"}]}],
        controls=[
            control(
                "ac-1",
                parts=[{"name": "statement", "prose": "{{ insert: param, p1 }}"}],
            )
        ],
        **{
            "back-matter": {
                "resources": [
                    {
                        "uuid": R1,
                        "title": "R",
                        "citation": {"text": "t", "links": [{"href": f"#{R2}"}]},
                    },
                    {"uuid": R2, "title": "R2"},
                ]
            }
        },
    )
    result = _pruned(source)
    assert ids(result["params"]) == ["p1"]
    assert _titles(result) == ["R", "R2"]


def test_prr_046_a_reference_from_a_dropped_control_does_not_count() -> None:
    source = catalog(
        params=[{"id": "p1"}],
        controls=[
            control("ac-1"),
            control(
                "ac-2",
                parts=[{"name": "statement", "prose": "{{ insert: param, p1 }}"}],
            ),
        ],
    )
    document = profile(include("ac-1"))
    assert "params" not in resolve(document, recorder(c=source))


def test_prr_046_a_reference_from_the_group_that_appears_counts() -> None:
    source = catalog(
        groups=[group("g", links=[{"href": f"#{R1}"}], controls=[control("ac-1")])],
        **{"back-matter": {"resources": [{"uuid": R1, "title": "R"}]}},
    )
    result = _pruned(source, merge={"as-is": True})
    assert _titles(result) == ["R"]


def test_prr_046_a_param_of_a_custom_group_is_kept() -> None:
    merge = {
        "custom": {
            "groups": [
                {
                    "id": "cg",
                    "title": "C",
                    "params": [{"id": "cp"}],
                    "insert-controls": [{"include-all": {}}],
                }
            ]
        }
    }
    result = _pruned(catalog(controls=[control("ac-1")]), merge=merge)
    assert ids(result["groups"][0]["params"]) == ["cp"]


def test_prr_050_a_prop_that_no_reference_names_is_not_pruned() -> None:
    source = catalog(
        params=[{"id": "p1"}],
        controls=[control("ac-1", props=[{"name": "label", "value": "x"}])],
    )
    result = _pruned(source)
    assert "params" not in result
    assert result["controls"][0]["props"] == [{"name": "label", "value": "x"}]


def test_prr_037_the_last_resource_takes_the_back_matter_with_it() -> None:
    source = _with_resources({"uuid": R1, "title": "R"})
    assert "back-matter" not in _pruned(source)


def test_a_resource_of_the_profile_that_an_alter_references_stays_after_pruning() -> (
    None
):
    source = catalog(
        controls=[control("ac-1")],
        **{"back-matter": {"resources": [{"uuid": R1, "title": "R"}]}},
    )
    document = profile(
        include_all(),
        modify={"alters": [{"control-id": "ac-1", "adds": [{"links": _links(R2)}]}]},
        **{"back-matter": {"resources": [{"uuid": R2, "title": "P"}]}},
    )
    assert _titles(resolve(document, recorder(c=source))) == ["P"]


# --- the schema check (PRR-002) --------------------------------------------------


def test_prr_002_two_controls_with_one_id_are_schema_valid() -> None:
    result = resolve(
        profile(include("ac-1"), include("ac-1")),
        recorder(c=catalog(controls=[control("ac-1")])),
    )
    assert ids(result["controls"]) == ["ac-1", "ac-1"]


_SELECT = catalog(
    controls=[control("ac-1", params=[{"id": "p", "select": {"choice": ["a"]}}])]
)


def test_prr_002_a_set_parameter_that_makes_a_param_invalid_is_a_resolution_error() -> (
    None
):
    document = profile(
        include_all(), modify={"set-parameters": [{"param-id": "p", "values": ["v"]}]}
    )
    with pytest.raises(ob.OscalResolutionError) as caught:
        resolve(document, recorder(c=_SELECT))
    assert caught.value.__cause__ is not None


def test_prr_002_an_imported_profile_is_checked_when_the_import_excludes_it() -> None:
    inner = profile(
        include_all("https://example.org/c.json"),
        modify={"set-parameters": [{"param-id": "p", "values": ["v"]}]},
        profile_uuid="00000000-0000-4000-8000-00000000000b",
    )
    resolver = recorder(b=inner, c=_SELECT)
    document = profile(
        include_all(
            "https://example.org/b.json",
            **{"exclude-controls": [{"with-ids": ["ac-1"]}]},
        )
    )
    with pytest.raises(ob.OscalResolutionError):
        resolve(document, resolver)


# --- the uuid (PRR-026) ----------------------------------------------------------


def _uuid(
    document: dict[str, Any], source: dict[str, Any], timestamp: str = TIMESTAMP
) -> str:
    return str(resolve(document, recorder(c=source), timestamp=timestamp)["uuid"])


def test_prr_026_the_same_resolution_gives_the_same_uuid() -> None:
    source = catalog(controls=[control("ac-1")])
    assert _uuid(profile(include_all()), source) == _uuid(
        profile(include_all()), source
    )


def test_prr_026_another_timestamp_gives_another_uuid_and_last_modified() -> None:
    source = catalog(controls=[control("ac-1")])
    first = resolve(profile(include_all()), recorder(c=source))
    second = resolve(
        profile(include_all()), recorder(c=source), timestamp="2026-01-03T00:00:00Z"
    )
    assert first["uuid"] != second["uuid"]
    assert first["metadata"]["last-modified"] != second["metadata"]["last-modified"]


def test_prr_026_other_content_gives_another_uuid() -> None:
    first = _uuid(profile(include_all()), catalog(controls=[control("ac-1")]))
    second = _uuid(
        profile(include_all()),
        catalog(controls=[control("ac-1", props=[{"name": "label", "value": "x"}])]),
    )
    assert first != second


def test_prr_026_the_uuid_is_the_version_5_uuid_of_the_canonical_catalog() -> None:
    result = resolve(
        profile(include_all()), recorder(c=catalog(controls=[control("ac-1")]))
    )
    body = {key: value for key, value in result.items() if key != "uuid"}
    from oscal_bindings.v1._canonical_json import catalog_uuid

    assert result["uuid"] == catalog_uuid(json.loads(json.dumps(body)))
    assert result["uuid"][14] == "5"


@pytest.mark.spec("PRR-026.04")
def test_prr_026_the_uuid_of_a_small_catalog() -> None:
    document = profile(
        include_all("https://example.org/rp-small.json"),
        profile_uuid="00000000-0000-4000-8000-000000000001",
    )
    document["profile"]["metadata"]["title"] = "P"
    resolver = recorder(**{"rp-small": catalog(controls=[control("ac-1")])})
    result = resolve(
        document,
        resolver,
        base_uri="https://example.org/p/profile.json",
        timestamp="2026-01-02T00:00:00Z",
    )
    assert result["uuid"] == "5baeecf4-8287-5d31-8cdf-cba771b23982"
