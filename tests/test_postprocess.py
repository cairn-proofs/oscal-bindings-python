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

"""Tests for the codegen post-processor (`scripts/postprocess_models.py`).

The post-processor completes the codegen output of the hoisted schema: phase 1
(scalar collapse and pattern fixes), the union aliases, `OscalDocument`,
`MappingCollectionMappings`, and the scalar names. Then three guards compare
the module with the naming manifest. The tests run the steps on small copies
of generated source with a small manifest, and they check the committed
`models.py` against the released manifest.
"""

from __future__ import annotations

import functools
import importlib.util
import json
import sys
import typing
from typing import TYPE_CHECKING, Any

import pydantic_core
import pytest
from pydantic import RootModel, Tag, TypeAdapter, ValidationError
from support.scripts import load_script
from support.spec_artifact import ensure_spec_artifact
from support.spec_artifact import schema_path as _artifact_schema_path

from oscal_bindings.v1 import models

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path
    from types import ModuleType

pp: ModuleType = load_script("postprocess_models")
#: What a plain ``x: T | None = None`` field becomes (issue #8).
NONE_FIELD = " = Field(default=None, exclude_if=omit_none)"
PostprocessError = pp.PostprocessError

HEADER = (
    "from __future__ import annotations\n"
    "\n"
    "from enum import Enum\n"
    "from typing import Annotated\n"
    "\n"
    "from oscal_bindings.v1._base import OscalBaseModel\n"
    "from pydantic import ConfigDict, EmailStr, Field, RootModel\n"
)

#: A schema whose namespaced definition keys name the scalar aliases.
SCHEMA: dict[str, Any] = {
    "definitions": {
        "oscal-complete-oscal-metadata:location-uuid": {"type": "string"},
        "oscal-complete-oscal-metadata:email-address": {"type": "string"},
        "TokenDatatype": {"type": "string"},
    }
}


def _object(name: str, *fields: str) -> str:
    body = "".join(f"    {field}\n" for field in fields) or "    pass\n"
    return f"\n\nclass {name}(OscalBaseModel):\n{body}"


def _enum(name: str, *values: str) -> str:
    body = "".join(f"    {v} = '{v}'\n" for v in values)
    return f"\n\nclass {name}(Enum):\n{body}"


#: The codegen output for the small manifest below, before post-processing.
RAW = (
    HEADER
    + _enum("HashAlgorithm", "sha")
    + _object("Mapping", "uuid: str")
    + "\n\nclass OscalCompleteOscalMetadataLocationUuid(RootModel[str]):\n"
    "    root: Annotated[str, Field(pattern='^[0-9a-f]+$', title='Location')]\n"
    + "\n\nclass TokenDatatype(RootModel[str]):\n"
    "    root: Annotated[str, Field(pattern='^\\\\S+$')]\n"
    + "\n\nclass MappingCollectionMappings1(RootModel[list[Mapping]]):\n"
    "    root: Annotated[list[Mapping], Field(min_length=1)]\n"
    + _object("GroupWithControls", "controls: list[str]")
    + _object(
        "GroupWithGroups",
        "groups: list[GroupWithControls | GroupWithGroups] | None = None",
        "location: OscalCompleteOscalMetadataLocationUuid | None = None",
    )
    + _object(
        "Catalog",
        "groups: Annotated[\n"
        "        list[GroupWithGroups | GroupWithControls] | None,\n"
        "        Field(min_length=1),\n"
        "    ] = None",
        "algorithm: TokenDatatype | HashAlgorithm | None = None",
    )
    + _object("MappingCollection", "mappings: Mapping | MappingCollectionMappings1")
    + _object("CatalogDocument", "catalog: Catalog")
    + _object(
        "MappingCollectionDocument",
        "mapping_collection: "
        "Annotated[MappingCollection, Field(alias='mapping-collection')]",
    )
    + "\n\nclass Model(RootModel[CatalogDocument | MappingCollectionDocument]):\n"
    "    root: CatalogDocument | MappingCollectionDocument\n"
    + "\n\nGroupWithGroups.model_rebuild()\n"
)


def _manifest(*extra: dict[str, Any]) -> dict[str, Any]:
    types: list[dict[str, Any]] = [
        {"name": "HashAlgorithm", "kind": "enum", "closed": False},
        {"name": "Mapping", "kind": "object"},
        {
            "name": "MappingCollectionMappings",
            "kind": "single-or-many",
            "item": "Mapping",
        },
        {"name": "GroupWithControls", "kind": "object"},
        {"name": "GroupWithGroups", "kind": "object"},
        {
            "name": "Group",
            "kind": "union",
            "variants": [
                {"type": "GroupWithControls", "property": "controls"},
                {"type": "GroupWithGroups", "property": "groups"},
            ],
        },
        {"name": "Catalog", "kind": "object"},
        {"name": "MappingCollection", "kind": "object"},
        {"name": "CatalogDocument", "kind": "document", "body-field": "catalog"},
        {
            "name": "MappingCollectionDocument",
            "kind": "document",
            "body-field": "mapping-collection",
        },
        {
            "name": "OscalDocument",
            "kind": "document-union",
            "members": ["CatalogDocument", "MappingCollectionDocument"],
        },
    ]
    return {"format": 1, "types": [*types, *extra]}


@functools.cache
def _artifact_schema() -> dict[str, Any]:
    """The artifact schema that the committed ``models.py`` was generated from."""
    schema: dict[str, Any] = json.loads(_artifact_schema_path().read_bytes())
    return schema


@pytest.fixture(scope="module")
def done() -> str:
    result: str = pp.postprocess(RAW, _manifest(), SCHEMA)
    return result


def _failures(content: str, manifest: dict[str, Any] | None = None) -> list[str]:
    with pytest.raises(PostprocessError) as info:
        pp.postprocess(content, manifest or _manifest(), SCHEMA)
    failures: list[str] = info.value.failures
    return failures


@pytest.fixture(scope="module")
def generated(done: str, tmp_path_factory: pytest.TempPathFactory) -> Iterator[Any]:
    """The post-processed small module, imported from a file."""
    path = tmp_path_factory.mktemp("generated") / "generated_under_test.py"
    path.write_text(done)
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
        yield module
    finally:
        del sys.modules[spec.name]


# ---------------------------------------------------------------------------
# Added types
# ---------------------------------------------------------------------------


class TestUnionAliases:
    def test_alias_lists_the_variants_in_manifest_order(self, done: str) -> None:
        assert "Group: TypeAlias = GroupWithControls | GroupWithGroups\n" in done

    def test_alias_follows_the_last_variant_class(self, done: str) -> None:
        lines = done.split("\n")
        alias = lines.index("Group: TypeAlias = GroupWithControls | GroupWithGroups")
        last_variant = lines.index("class GroupWithGroups(OscalBaseModel):")
        catalog = lines.index("class Catalog(OscalBaseModel):")
        assert last_variant < alias < catalog

    def test_inline_unions_of_the_variant_set_use_the_alias(self, done: str) -> None:
        """The match ignores the order of the names and keeps ``None``."""
        field = "Annotated[Group, Field(union_mode='left_to_right')]"
        assert (
            f"groups: list[{field}] | None = Field(default=None, exclude_if=omit_none)"
            in done
        )
        assert f"list[{field}] | None,\n" in done
        assert "Group: TypeAlias = GroupWithControls | GroupWithGroups" in done
        assert "GroupWithGroups | GroupWithControls" not in done
        assert "GroupWithControls | GroupWithGroups]" not in done

    def test_union_fields_select_the_first_variant_that_validates(
        self, generated: Any
    ) -> None:
        value = generated.GroupWithGroups.model_validate(
            {"groups": [{"groups": [{"controls": ["b"]}]}, {"controls": ["c"]}]}
        )
        assert [type(g).__name__ for g in value.groups] == [
            "GroupWithGroups",
            "GroupWithControls",
        ]
        assert isinstance(value.groups[0], generated.Group)

    def test_type_alias_is_imported(self, done: str) -> None:
        assert "from typing import Annotated, TypeAlias\n" in done

    def test_a_partial_or_larger_set_stays_inline(self) -> None:
        source = (
            RAW
            + _object("Other", "x: GroupWithControls | None = None")
            + _object("Wider", "y: GroupWithControls | GroupWithGroups | Mapping")
        )
        manifest = _manifest(
            {"name": "Other", "kind": "object"}, {"name": "Wider", "kind": "object"}
        )
        result = pp.postprocess(source, manifest, SCHEMA)
        assert "x: GroupWithControls | None" + NONE_FIELD in result
        assert "y: GroupWithControls | GroupWithGroups | Mapping" in result

    def test_a_long_alias_is_wrapped(self) -> None:
        text = pp._alias_text("Name", ["A" * 40, "B" * 40])  # noqa: SLF001
        assert text == f"Name: TypeAlias = (\n    {'A' * 40}\n    | {'B' * 40}\n)"

    def test_a_missing_variant_class_fails(self) -> None:
        source = RAW.replace(
            "class GroupWithControls(OscalBaseModel):",
            "class Elsewhere(OscalBaseModel):",
        )
        failures = _failures(source)
        assert any("GroupWithControls are not defined" in f for f in failures)

    def test_the_generated_module_resolves_the_alias(self, generated: Any) -> None:
        catalog = generated.Catalog.model_validate(
            {"groups": [{"controls": ["a"]}, {"groups": [{"controls": ["b"]}]}]}
        )
        assert type(catalog.groups[0]).__name__ == "GroupWithControls"
        assert type(catalog.groups[1]).__name__ == "GroupWithGroups"


class TestOscalDocument:
    def test_root_model_over_the_documents_takes_the_manifest_name(
        self, done: str
    ) -> None:
        assert "class OscalDocument(RootModel[CatalogDocument | " in done
        assert "class Model(" not in done

    def test_no_matching_root_model_fails(self) -> None:
        source = RAW.replace(
            "class Model(RootModel[CatalogDocument | MappingCollectionDocument]):",
            "class Model(RootModel[CatalogDocument]):",
        )
        failures = _failures(source)
        assert any(
            "OscalDocument: expected one RootModel over the 2 document types" in f
            for f in failures
        )

    def test_root_field_is_discriminated_on_the_body_field(self, done: str) -> None:
        assert (
            "    root: Annotated[\n"
            "        Annotated[CatalogDocument, Tag('CatalogDocument')]\n"
            "        | Annotated[MappingCollectionDocument, "
            "Tag('MappingCollectionDocument')],\n"
            "        root_key_discriminator(\n"
            "            {\n"
            "                'catalog': 'CatalogDocument',\n"
            "                'mapping-collection': 'MappingCollectionDocument',\n"
            "            }\n"
            "        ),\n"
            "    ]\n"
        ) in done
        assert (
            "from pydantic import ConfigDict, EmailStr, Field, RootModel, Tag\n"
        ) in done
        assert (
            "from oscal_bindings.v1._base import OscalBaseModel, "
            "omit_none, root_key_discriminator\n"
        ) in done

    def test_a_long_tagged_member_is_split_as_black_splits_it(self) -> None:
        text = pp.root_field_text(
            ["A", "PlanOfActionAndMilestonesDocument"],
            {"a": "A", "poam": "PlanOfActionAndMilestonesDocument"},
        )
        assert (
            "        | Annotated[\n"
            "            PlanOfActionAndMilestonesDocument, "
            "Tag('PlanOfActionAndMilestonesDocument')\n"
            "        ],\n"
        ) in text
        assert all(len(line) <= pp.LINE_LENGTH for line in text.split("\n"))

    def test_the_generated_module_selects_the_member_by_root_key(
        self, generated: Any
    ) -> None:
        doc = generated.OscalDocument.model_validate(
            {"mapping-collection": {"mappings": {"uuid": "u"}}}
        )
        assert type(doc.root).__name__ == "MappingCollectionDocument"
        with pytest.raises(ValidationError) as info:
            generated.OscalDocument.model_validate({"catalog": {"groups": "x"}})
        assert {e["loc"][0] for e in info.value.errors()} == {"CatalogDocument"}

    def test_the_generated_module_rejects_no_known_root_key(
        self, generated: Any
    ) -> None:
        with pytest.raises(ValidationError) as info:
            generated.OscalDocument.model_validate({"metadata": {}})
        assert [(e["type"], e["loc"]) for e in info.value.errors()] == [
            ("oscal_document_type", ())
        ]

    @staticmethod
    def _documents(**body_fields: str | None) -> dict[str, Any]:
        """The manifest with the given body-field per document (None: absent)."""
        manifest = _manifest()
        for entry in manifest["types"]:
            if entry["name"] in body_fields:
                entry.pop("body-field", None)
                if body_fields[entry["name"]] is not None:
                    entry["body-field"] = body_fields[entry["name"]]
        return manifest

    def test_member_without_body_field_fails(self) -> None:
        failures = _failures(RAW, self._documents(CatalogDocument=None))
        assert (
            "OscalDocument: the member CatalogDocument has no document entry with "
            "a body-field"
        ) in failures

    def test_member_without_document_entry_fails(self) -> None:
        manifest = _manifest()
        manifest["types"] = [
            e for e in manifest["types"] if e["name"] != "MappingCollectionDocument"
        ]
        failures = _failures(RAW, manifest)
        assert (
            "OscalDocument: the member MappingCollectionDocument has no document "
            "entry with a body-field"
        ) in failures

    def test_two_members_with_one_body_field_fail(self) -> None:
        manifest = self._documents(MappingCollectionDocument="catalog")
        failures = _failures(RAW, manifest)
        assert (
            "OscalDocument: the members CatalogDocument and MappingCollectionDocument "
            "have the same body-field 'catalog'"
        ) in failures

    @pytest.mark.parametrize(
        ("body_field", "source"),
        [
            pytest.param("mapping_collection", RAW, id="name-not-alias"),
            pytest.param(
                "mapping-collection",
                RAW.replace(
                    "Field(alias='mapping-collection')]\n",
                    "Field(alias='mapping-collection')] = None\n",
                ),
                id="optional",
            ),
        ],
    )
    def test_body_field_that_is_no_required_key_fails(
        self, body_field: str, source: str
    ) -> None:
        manifest = self._documents(MappingCollectionDocument=body_field)
        failures = _failures(source, manifest)
        assert (
            "OscalDocument: the member class MappingCollectionDocument has no "
            f"required field with the key {body_field!r}"
        ) in failures

    def test_root_field_that_is_no_plain_union_fails(self) -> None:
        source = RAW.replace(
            "    root: CatalogDocument | MappingCollectionDocument\n",
            "    root: Annotated[CatalogDocument | MappingCollectionDocument, 1]\n",
        )
        failures = _failures(source)
        assert (
            "OscalDocument: expected a root field of a plain union of the 2 members"
        ) in failures


class TestMappingCollectionMappings:
    def test_root_model_of_one_item_or_a_list(self, done: str) -> None:
        assert (
            "class MappingCollectionMappings(RootModel[Mapping | list[Mapping]]):\n"
            "    root: Mapping | Annotated[list[Mapping], Field(min_length=1)]\n"
        ) in done
        assert "MappingCollectionMappings1" not in done

    def test_field_takes_the_entry_name(self, done: str) -> None:
        assert (
            "mappings: MappingCollectionMappings = Field(exclude_if=omit_none)\n"
            in done
        )

    def test_one_item_or_a_non_empty_list_validates(self, generated: Any) -> None:
        cls = generated.MappingCollection
        one = cls.model_validate({"mappings": {"uuid": "u"}})
        many = cls.model_validate({"mappings": [{"uuid": "u"}, {"uuid": "v"}]})
        assert one.model_dump()["mappings"] == {"uuid": "u"}
        assert many.model_dump()["mappings"] == [{"uuid": "u"}, {"uuid": "v"}]
        with pytest.raises(ValidationError):
            cls.model_validate({"mappings": []})

    def test_no_list_root_model_fails(self) -> None:
        source = RAW.replace(
            "mappings: Mapping | MappingCollectionMappings1", "mappings: Mapping"
        )
        failures = _failures(source)
        assert any(
            "MappingCollectionMappings: expected one RootModel of list[Mapping]" in f
            for f in failures
        )


class TestScalarAliases:
    def test_namespaced_scalar_keeps_its_local_name(self, done: str) -> None:
        assert "LocationUuid = Annotated[str, Field(pattern=" in done
        assert "location: LocationUuid | None" + NONE_FIELD in done
        assert "OscalCompleteOscal" not in done

    def test_scalar_without_a_prefix_keeps_its_name(self, done: str) -> None:
        assert "TokenDatatype = Annotated[str, Field(pattern=" in done

    def test_open_enum_field_keeps_the_base_alias(self, done: str) -> None:
        assert "algorithm: TokenDatatype | HashAlgorithm | None" + NONE_FIELD in done

    @pytest.mark.parametrize(
        ("local", "published"),
        [("2fa-code", "2faCode"), ("x_y", "X_y"), ("caf\u00e9", "Caf\u00e9")],
    )
    def test_a_published_name_that_is_not_pascal_case_fails(
        self, local: str, published: str
    ) -> None:
        key = f"oscal-complete-oscal-metadata:{local}"
        codegen = "OscalCompleteOscalMetadata" + published
        schema = {"definitions": {**SCHEMA["definitions"], key: {"type": "string"}}}
        source = RAW + f"\n\n{codegen} = Annotated[str, Field(min_length=1)]\n"
        failures: list[str] = []
        renames = pp.scalar_renames(source, schema, _manifest(), failures)
        assert codegen not in renames
        assert failures == [
            (
                f"the scalar alias {codegen} cannot take the name {published!r}: "
                "it is not a PascalCase identifier"
            )
        ]

    def test_a_published_name_bound_by_an_import_fails(self) -> None:
        key = "oscal-complete-oscal-metadata:field"
        schema = {"definitions": {**SCHEMA["definitions"], key: {"type": "string"}}}
        source = RAW + "\n\nOscalCompleteOscalMetadataField = Annotated[str, Field()]\n"
        with pytest.raises(PostprocessError) as info:
            pp.postprocess(source, _manifest(), schema)
        assert info.value.failures == [
            (
                "the scalar alias OscalCompleteOscalMetadataField cannot take the name "
                "'Field': an import statement binds it"
            )
        ]

    def test_only_scalar_aliases_are_renamed(self) -> None:
        """A class with a namespaced name is not renamed, so guard 2 reports it."""
        source = RAW + (
            "\n\nclass OscalCompleteOscalMetadataEmailAddress(OscalBaseModel):\n"
            "    x: str\n"
        )
        failures = _failures(source)
        assert any(
            "OscalCompleteOscalMetadataEmailAddress" in f and "[guard 2]" in f
            for f in failures
        )


# ---------------------------------------------------------------------------
# Phase 1
# ---------------------------------------------------------------------------


class TestPhase1:
    def test_scalar_root_model_collapses_to_annotated(self) -> None:
        source = (
            "class Token(RootModel[str]):\n"
            "    root: Annotated[str, Field(pattern='^x$')]\n"
        )
        assert pp.collapse_scalar_root_models(source).startswith(
            "Token = Annotated[str, Field(pattern='^x$')]"
        )

    def test_multi_line_scalar_root_model_collapses(self) -> None:
        source = (
            "class Token(\n    RootModel[str]\n):\n"
            "    root: Annotated[\n        str, Field(pattern='^x$')\n    ]\n"
        )
        result = pp.collapse_scalar_root_models(source)
        assert result.startswith("Token = Annotated[\n        str, Field(")

    def test_preserved_and_union_root_models_stay(self) -> None:
        source = (
            "class Keep(RootModel[str]):\n    root: str\n\n\n"
            "class Either(RootModel[A | B]):\n    root: A | B\n"
        )
        result = pp.collapse_scalar_root_models(source, frozenset({"Keep"}))
        assert result == source


def _annotated(base: str, *fields: str) -> str:
    """A field of ``base`` with a multi-line ``Field``, as codegen writes it."""
    body = "".join(f"        {field},\n" for field in fields)
    return f"x: Annotated[\n    {base},\n    Field(\n{body}    ),\n]"


class TestPlacePatterns:
    """D1: a pattern stays, goes, or fails by the base of its ``Annotated``."""

    @staticmethod
    def _place(source: str) -> tuple[str, list[str]]:
        failures: list[str] = []
        return pp.place_patterns(source, failures), failures

    def test_string_pattern_stays_and_is_translated(self) -> None:
        source = _annotated("str", "pattern='^\\\\S(.*\\\\S)?$'", "title='T'")
        result, failures = self._place(source)
        assert failures == []
        assert "pattern='^[^" in result
        assert "(.*" not in result
        assert result.count("title='T'") == 1

    def test_optional_string_pattern_stays(self) -> None:
        source = _annotated("str | None", "pattern='^d$'", "title='T'")
        assert self._place(source) == (source, [])

    @pytest.mark.parametrize("word", ["integrity", "point", "float", "int", "bool"])
    def test_a_type_name_in_a_description_does_not_remove_a_string_pattern(
        self, word: str
    ) -> None:
        # The line scan took the substring "int" of "integrity" for the base type
        # and removed the pattern of 23 str fields (#77).
        source = _annotated(
            "str", f"description='Keeps the {word} of the point.'", "pattern='^d$'"
        )
        assert self._place(source) == (source, [])

    def test_pattern_on_a_number_goes(self) -> None:
        for base in ("int", "float", "int | None", "float | None"):
            source = _annotated(base, "description='D'", "pattern='^d$'", "title='T'")
            result, failures = self._place(source)
            assert failures == []
            assert "pattern" not in result
            assert ast_parses(result)
            assert "description='D'" in result
            assert "title='T'" in result

    @pytest.mark.parametrize(
        ("source", "expected"),
        [
            ("x: Annotated[int, Field(pattern='^d$')]", "x: Annotated[int, Field()]"),
            (
                "x: Annotated[int, Field(pattern='^d$', title='T')]",
                "x: Annotated[int, Field(title='T')]",
            ),
            (
                "x: Annotated[int, Field(title='T', pattern='^d$')]",
                "x: Annotated[int, Field(title='T')]",
            ),
            (
                "x: Annotated[int, Field(pattern='^d$',)]",
                "x: Annotated[int, Field()]",
            ),
        ],
    )
    def test_removal_leaves_valid_source(self, source: str, expected: str) -> None:
        assert self._place(source) == (expected, [])

    def test_removal_keeps_non_ascii_text_in_place(self) -> None:
        source = _annotated(
            "float", "description='Größe é'", "pattern='^d$'", "title='é'"
        )
        result, failures = self._place(source)
        assert failures == []
        assert "description='Größe é'" in result
        assert "title='é'" in result
        assert "pattern" not in result

    def test_a_pattern_on_another_base_fails_and_names_the_site(self) -> None:
        source = (
            "class A(OscalBaseModel):\n"
            "    flag: Annotated[bool, Field(pattern='^d$')]\n"
            "    when: Annotated[AwareDatetime, Field(pattern='^d$')]\n"
            "    mixed: Annotated[str | int, Field(pattern='^d$')]\n"
            "    many: Annotated[list[str], Field(pattern='^d$')]\n"
            "    typed: Annotated[AnyUrl | None, Field(pattern='^d$')]\n"
            "\n\nAlias = Annotated[bool, Field(pattern='^d$')]\n"
        )
        failures: list[str] = []
        result = pp.place_patterns(source, failures)
        assert result == source
        assert len(failures) == 6
        for site in ("A.flag", "A.when", "A.mixed", "A.many", "A.typed", "Alias"):
            assert sum(f.startswith(f"{site}: ") for f in failures) == 1
        assert any("bool" in f for f in failures)
        assert any("str | int" in f for f in failures)
        assert any("AwareDatetime" in f for f in failures)

    def test_a_pattern_outside_an_annotated_fails(self) -> None:
        source = "class A(OscalBaseModel):\n    name: str = Field(pattern='^d$')\n"
        failures: list[str] = []
        pp.place_patterns(source, failures)
        assert len(failures) == 1
        assert "line 2" in failures[0]

    def test_a_pattern_that_cannot_be_translated_fails(self) -> None:
        source = _annotated("str", "pattern='(?=a)b'")
        failures: list[str] = []
        assert pp.place_patterns(source, failures) == source
        assert len(failures) == 1
        assert "x: " in failures[0] or "(?=a)b" in failures[0]

    def test_one_run_reports_each_failure_and_writes_no_output(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        raw = (
            RAW + "\n\nclass Bad(OscalBaseModel):\n"
            "    flag: Annotated[bool, Field(pattern='^d$')]\n"
            "    when: Annotated[AwareDatetime, Field(pattern='^d$')]\n"
        )
        failures = _failures(raw)
        assert sum("Bad.flag" in f for f in failures) == 1
        assert sum("Bad.when" in f for f in failures) == 1
        monkeypatch.setattr(pp, "load_manifest", lambda _schema: _manifest())
        (tmp_path / "schema.json").write_text(json.dumps(SCHEMA))
        (tmp_path / "models.py").write_text(raw)
        output = tmp_path / "out.py"
        status = pp.main(
            [
                "--models",
                str(tmp_path / "models.py"),
                "--schema",
                str(tmp_path / "schema.json"),
                "--output",
                str(output),
            ]
        )
        assert status == 1
        assert not output.exists()


def ast_parses(source: str) -> bool:
    import ast

    ast.parse(source)
    return True


# ---------------------------------------------------------------------------
# Guards
# ---------------------------------------------------------------------------


class TestGuards:
    def test_output_of_the_small_manifest_passes(self, done: str) -> None:
        assert pp.guard_failures(done, _manifest(), SCHEMA) == []

    def test_every_missing_manifest_name_is_listed(self, done: str) -> None:
        manifest = _manifest(
            {"name": "Absent", "kind": "object"},
            {"name": "AlsoAbsent", "kind": "union", "variants": []},
        )
        failures = pp.guard_failures(done, manifest, SCHEMA)
        assert failures == [
            "[guard 1] the manifest name Absent (object) is missing",
            "[guard 1] the manifest name AlsoAbsent (union) is missing",
        ]

    def test_a_name_in_the_wrong_form_fails(self, done: str) -> None:
        manifest = _manifest()
        for entry in manifest["types"]:
            if entry["name"] == "Mapping":
                entry["kind"] = "enum"
        failures = pp.guard_failures(done, manifest, SCHEMA)
        assert failures == ["[guard 1] Mapping (enum) is defined as class, not as enum"]

    def test_every_class_outside_the_manifest_is_listed(self, done: str) -> None:
        content = done + _object("Stray", "x: str") + _enum("StrayEnum", "a")
        failures = pp.guard_failures(content, _manifest(), SCHEMA)
        assert len(failures) == 2
        assert failures[0].startswith("[guard 2] Stray (line ")
        assert failures[0].endswith(") is defined as class outside the manifest")
        assert failures[1].startswith("[guard 2] StrayEnum (line ")
        assert failures[1].endswith(") is defined as enum outside the manifest")

    def test_every_scalar_alias_with_a_manifest_name_is_listed(self) -> None:
        manifest = _manifest(
            {"name": "LocationUuid", "kind": "object"},
            {"name": "TokenDatatype", "kind": "object"},
        )
        failures = _failures(RAW, manifest)
        scalar = [f for f in failures if "has a manifest name" in f]
        assert len(scalar) == 2
        assert "the scalar alias LocationUuid" in scalar[0]
        assert "the scalar alias TokenDatatype" in scalar[1]

    def test_every_duplicate_name_is_listed(self, done: str) -> None:
        content = (
            done
            + _object("Catalog", "again: str")
            + _object("Mapping", "again: str")
            + _object("Mapping", "third: str")
        )
        failures = pp.guard_failures(content, _manifest(), SCHEMA)
        duplicates = [f for f in failures if "is defined" in f]
        assert len(duplicates) == 2
        assert duplicates[0].startswith("[guard 3] Catalog is defined 2 times")
        assert duplicates[1].startswith("[guard 3] Mapping is defined 3 times")

    def test_every_scalar_alias_outside_the_schema_is_listed(self, done: str) -> None:
        content = (
            done
            + "\n\nFoo1 = Annotated[str, Field(min_length=1)]\n"
            + "\n\nBar = Annotated[int, Field(ge=0)]\n"
        )
        failures = pp.guard_failures(content, _manifest(), SCHEMA)
        assert len(failures) == 2, failures
        assert failures[0].startswith("[guard 2] the scalar alias Foo1 (line ")
        assert failures[0].endswith(") names no scalar definition of the schema")
        assert failures[1].startswith("[guard 2] the scalar alias Bar (line ")

    def test_a_scalar_alias_of_a_site_key_is_outside_the_schema(
        self, done: str
    ) -> None:
        """A definition key that is a manifest site is not a scalar definition."""
        manifest = _manifest()
        manifest["types"][1]["sites"] = ["#/definitions/TokenDatatype"]
        failures = pp.guard_failures(done, manifest, SCHEMA)
        assert len(failures) == 1, failures
        assert failures[0].startswith("[guard 2] the scalar alias TokenDatatype ")

    def test_a_manifest_name_bound_by_an_import_fails(self, done: str) -> None:
        manifest = _manifest({"name": "Field", "kind": "object"})
        failures = pp.guard_failures(done, manifest, SCHEMA)
        assert "[guard 3] the manifest name Field is bound by an import statement" in (
            failures
        )

    def test_a_scalar_alias_bound_by_an_import_fails(self) -> None:
        content = (
            HEADER
            + "\n\nimport json as TokenDatatype\n"
            + ("\n\nTokenDatatype = Annotated[str, Field(min_length=1)]\n")
        )
        failures = pp.guard_failures(content, {"types": []}, SCHEMA)
        assert len(failures) == 1, failures
        assert failures[0].startswith("[guard 3] the scalar alias TokenDatatype ")
        assert failures[0].endswith("is bound by an import statement")

    def test_import_bindings_cover_names_and_asnames(self) -> None:
        source = (
            "import os.path\nimport json as j\nfrom typing import Any, Final as F\n"
            "def f():\n    import sys\n"
        )
        assert pp.import_bindings(source) == {"os", "j", "Any", "F"}

    def test_all_guards_report_in_one_error(self) -> None:
        source = RAW + _object("Stray", "x: str") + _object("Catalog", "again: str")
        manifest = _manifest({"name": "Absent", "kind": "object"})
        failures = _failures(source, manifest)
        assert [f[:9] for f in failures] == ["[guard 1]", "[guard 2]", "[guard 3]"]


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


class TestCli:
    def test_defaults_resolve_independently(self, tmp_path: Path) -> None:
        models_path = tmp_path / "models.py"
        args = pp.parse_args(["--models", str(models_path)])
        assert args.models == models_path
        assert args.output == models_path
        assert args.schema is None
        args = pp.parse_args([])
        assert args.models == pp.DEFAULT_MODELS_PATH
        assert args.output == pp.DEFAULT_MODELS_PATH
        assert args.schema is None
        schema_path = tmp_path / "schema.json"
        args = pp.parse_args(["--schema", str(schema_path)])
        assert args.schema == schema_path
        output = tmp_path / "out.py"
        args = pp.parse_args(["--models", str(models_path), "--output", str(output)])
        assert args.output == output

    def test_defaults_point_at_existing_files(self) -> None:
        assert pp.DEFAULT_MODELS_PATH.exists()

    def test_artifact_schema_path_is_the_schema_of_the_pin(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        pin = load_script("spec_artifact")
        monkeypatch.setattr(pin, "ensure_spec_artifact", ensure_spec_artifact)
        assert pp.artifact_schema_path() == _artifact_schema_path()
        assert pp.artifact_schema_path().is_file()

    def test_import_does_not_fetch_the_artifact(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """D1: an import resolves no artifact. Only a call fetches it."""
        pin = load_script("spec_artifact")
        root = ensure_spec_artifact()
        calls: list[dict[str, object]] = []

        def recording_ensure(**kwargs: object) -> Path:
            calls.append(kwargs)
            return root

        monkeypatch.setattr(pin, "ensure_spec_artifact", recording_ensure)
        name = "postprocess_models_import_probe"
        spec = importlib.util.spec_from_file_location(name, pp.__file__)
        assert spec is not None
        assert spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        # dataclasses look up the module of each class in sys.modules.
        monkeypatch.setitem(sys.modules, name, module)
        spec.loader.exec_module(module)
        assert calls == []
        # The probe is live: a call goes through the patched fetch.
        assert module.artifact_schema_path() == pin.artifact_paths(root).schema
        assert calls == [{}]

    def test_load_manifest_checks_the_schema_hash(self) -> None:
        """The manifest must record the sha256 of the given schema bytes."""
        manifest_error = load_script("manifest").ManifestError
        with pytest.raises(manifest_error, match=r"schema\.sha256"):
            pp.load_manifest(json.dumps(SCHEMA).encode())
        schema_bytes = _artifact_schema_path().read_bytes()
        with pytest.raises(manifest_error, match=r"schema\.sha256"):
            pp.load_manifest(schema_bytes + b"\n")
        assert pp.load_manifest(schema_bytes)["types"]

    @pytest.fixture
    def files(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
        monkeypatch.setattr(pp, "load_manifest", lambda _schema: _manifest())
        (tmp_path / "schema.json").write_text(json.dumps(SCHEMA))
        (tmp_path / "models.py").write_text(RAW)
        return tmp_path

    def _run(self, files: Path, *extra: str) -> int:
        status: int = pp.main(
            [
                "--models",
                str(files / "models.py"),
                "--schema",
                str(files / "schema.json"),
                *extra,
            ]
        )
        return status

    def test_main_writes_the_completed_module(
        self, files: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert self._run(files) == 0
        written = (files / "models.py").read_text()
        assert "Group: TypeAlias = GroupWithControls | GroupWithGroups" in written
        assert str(files / "models.py") in capsys.readouterr().out
        assert sorted(p.name for p in files.iterdir()) == ["models.py", "schema.json"]

    def test_main_writes_the_output_and_keeps_the_input(self, files: Path) -> None:
        output = files / "out.py"
        output.write_text("old\n")
        output.chmod(0o640)
        assert self._run(files, "--output", str(output)) == 0
        assert (files / "models.py").read_text() == RAW
        assert "Group: TypeAlias" in output.read_text()
        assert output.stat().st_mode & 0o777 == 0o640
        assert sorted(p.name for p in files.iterdir()) == [
            "models.py",
            "out.py",
            "schema.json",
        ]

    def test_main_writes_nothing_to_the_output_on_a_guard_failure(
        self, files: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (files / "models.py").write_text(RAW + _object("Stray", "x: str"))
        output = files / "out.py"
        output.write_text("committed\n")
        assert self._run(files, "--output", str(output)) == 1
        assert output.read_text() == "committed\n"
        assert f"{output} was not written" in capsys.readouterr().err
        assert sorted(p.name for p in files.iterdir()) == [
            "models.py",
            "out.py",
            "schema.json",
        ]

    def test_a_failed_write_leaves_no_temporary_file(
        self, files: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        output = files / "out.py"
        output.write_text("committed\n")

        def fail(*_args: object) -> None:
            msg = "disk full"
            raise OSError(msg)

        monkeypatch.setattr(pp.Path, "replace", fail)
        assert self._run(files, "--output", str(output)) == 1
        assert output.read_text() == "committed\n"
        assert sorted(p.name for p in files.iterdir()) == [
            "models.py",
            "out.py",
            "schema.json",
        ]

    def test_main_writes_nothing_on_a_guard_failure(
        self, files: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        before = RAW + _object("Stray", "x: str") + _object("Lost", "y: str")
        (files / "models.py").write_text(before)
        assert self._run(files) == 1
        assert (files / "models.py").read_text() == before
        err = capsys.readouterr().err
        assert "Stray" in err
        assert "Lost" in err
        assert "was not written" in err

    @pytest.mark.parametrize("absent", ["models.py", "schema.json"])
    def test_a_missing_path_fails_with_its_name(
        self, files: Path, absent: str, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (files / absent).unlink()
        before = {p.name: p.read_text() for p in files.iterdir()}
        assert self._run(files) == 1
        assert str(files / absent) in capsys.readouterr().err
        assert {p.name: p.read_text() for p in files.iterdir()} == before

    @pytest.fixture
    def checked(
        self,
        files: Path,  # noqa: ARG002 - its load_manifest patch must come first
        monkeypatch: pytest.MonkeyPatch,
    ) -> list[bytes]:
        """The schema bytes that each ``load_manifest`` call gets."""
        checked: list[bytes] = []

        def recording_load(schema_bytes: bytes) -> dict[str, Any]:
            checked.append(schema_bytes)
            return _manifest()

        monkeypatch.setattr(pp, "load_manifest", recording_load)
        return checked

    def test_main_checks_the_bytes_that_it_parses(
        self, files: Path, checked: list[bytes]
    ) -> None:
        """One read: ``load_manifest`` gets the bytes of the ``--schema`` file."""
        assert self._run(files) == 0
        assert checked == [(files / "schema.json").read_bytes()]

    def test_main_resolves_the_default_schema_from_the_artifact(
        self, files: Path, checked: list[bytes], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        schema_path = files / "schema.json"
        monkeypatch.setattr(pp, "artifact_schema_path", lambda: schema_path)
        assert pp.main(["--models", str(files / "models.py")]) == 0
        assert checked == [schema_path.read_bytes()]

    def test_main_reports_an_artifact_failure_and_writes_nothing(
        self,
        files: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        corpus_error = load_script("pinned_archive").CorpusError

        def fail() -> Path:
            msg = "cannot fetch the spec artifact"
            raise corpus_error(msg)

        monkeypatch.setattr(pp, "artifact_schema_path", fail)
        before = (files / "models.py").read_text()
        assert pp.main(["--models", str(files / "models.py")]) == 1
        assert (files / "models.py").read_text() == before
        err = capsys.readouterr().err
        assert "cannot fetch the spec artifact" in err
        assert "was not written" in err


# ---------------------------------------------------------------------------
# The committed models.py
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def released_manifest() -> dict[str, Any]:
    manifest_mod = load_script("manifest")
    pin = load_script("spec_artifact")
    manifest: dict[str, Any] = manifest_mod.load_validated_manifest(
        pin.artifact_paths(ensure_spec_artifact())
    )
    return manifest


class TestCommittedModels:
    def test_passes_the_guards(self, released_manifest: dict[str, Any]) -> None:
        content = pp.DEFAULT_MODELS_PATH.read_text()
        assert pp.guard_failures(content, released_manifest, _artifact_schema()) == []

    def test_each_union_alias_is_the_union_of_its_variants(
        self, released_manifest: dict[str, Any]
    ) -> None:
        for entry in released_manifest["types"]:
            if entry["kind"] != "union":
                continue
            alias = getattr(models, entry["name"])
            variants = [getattr(models, v["type"]) for v in entry["variants"]]
            assert list(typing.get_args(alias)) == variants, entry["name"]

    def test_mapping_collection_mappings_is_a_root_model(self) -> None:
        cls = models.MappingCollectionMappings
        assert issubclass(cls, RootModel)
        field = models.MappingCollection.model_fields["mappings"]
        assert field.annotation is cls

    def test_oscal_document_is_the_root_model_of_the_documents(
        self, released_manifest: dict[str, Any]
    ) -> None:
        (entry,) = [
            e for e in released_manifest["types"] if e["kind"] == "document-union"
        ]
        root = models.OscalDocument.model_fields["root"].annotation
        members = {}
        for tagged in typing.get_args(root):
            cls, tag = typing.get_args(tagged)
            assert isinstance(tag, Tag)
            members[tag.tag] = cls.__name__
        assert members == {name: name for name in entry["members"]}

    def test_oscal_document_selects_each_member_by_its_body_field(
        self, released_manifest: dict[str, Any]
    ) -> None:
        body_fields = {
            e["name"]: e["body-field"]
            for e in released_manifest["types"]
            if e["kind"] == "document"
        }
        for name, body_field in body_fields.items():
            with pytest.raises(ValidationError) as info:
                models.OscalDocument.model_validate({body_field: {}})
            assert {e["loc"][0] for e in info.value.errors()} == {name}

    def test_union_alias_validates_each_variant(self) -> None:
        adapter = TypeAdapter(models.CatalogGroup)
        group = adapter.validate_python(
            {
                "id": "g",
                "title": "G",
                "groups": [
                    {"id": "h", "title": "H", "controls": [{"id": "c", "title": "C"}]}
                ],
            }
        )
        assert isinstance(group, models.CatalogGroupWithGroups)


# ---------------------------------------------------------------------------
# Drift between the committed models.py and the released manifest
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def committed() -> str:
    """The source of the committed ``models.py``."""
    return pp.DEFAULT_MODELS_PATH.read_text()


def _without(manifest: dict[str, Any], name: str) -> dict[str, Any]:
    return {**manifest, "types": [t for t in manifest["types"] if t["name"] != name]}


class TestRealDrift:
    """The guards on the real module and manifest, with one change each."""

    @pytest.mark.parametrize(
        ("name", "form"),
        [
            ("Catalog", "class"),
            ("CatalogDocument", "class"),
            ("HashAlgorithm", "enum"),
            ("CatalogGroup", "type alias"),
            ("MappingCollectionMappings", "root model"),
            ("OscalDocument", "root model"),
        ],
    )
    def test_a_manifest_without_an_entry_names_its_definition(
        self, committed: str, released_manifest: dict[str, Any], name: str, form: str
    ) -> None:
        failures = pp.guard_failures(
            committed, _without(released_manifest, name), _artifact_schema()
        )
        assert len(failures) == 1, failures
        assert failures[0].startswith(f"[guard 2] {name} (line ")
        assert failures[0].endswith(f") is defined as {form} outside the manifest")

    def test_a_renamed_class_is_missing_and_stray(
        self, committed: str, released_manifest: dict[str, Any]
    ) -> None:
        renamed = pp.rename_names(
            committed, {"CatalogGroupWithControls": "CatalogGroupWithControls1"}
        )
        failures = pp.guard_failures(renamed, released_manifest, _artifact_schema())
        assert len(failures) == 2, failures
        assert failures[0] == (
            "[guard 1] the manifest name CatalogGroupWithControls (object) is missing"
        )
        assert failures[1].startswith("[guard 2] CatalogGroupWithControls1 (line ")

    def test_a_manifest_entry_of_another_kind_fails(
        self, committed: str, released_manifest: dict[str, Any]
    ) -> None:
        manifest = {
            **released_manifest,
            "types": [
                {**t, "kind": "union", "variants": []}
                if t["name"] == "HashAlgorithm"
                else t
                for t in released_manifest["types"]
            ],
        }
        assert pp.guard_failures(committed, manifest, _artifact_schema()) == [
            "[guard 1] HashAlgorithm (union) is defined as enum, not as type alias"
        ]

    def test_a_second_definition_of_a_manifest_name_fails(
        self, committed: str, released_manifest: dict[str, Any]
    ) -> None:
        content = committed + _object("HashAlgorithm", "x: str")
        failures = pp.guard_failures(content, released_manifest, _artifact_schema())
        assert len(failures) == 1, failures
        assert failures[0].startswith("[guard 3] HashAlgorithm is defined 2 times")


# ---------------------------------------------------------------------------
# A second run on the post-processed output
# ---------------------------------------------------------------------------


class TestRerun:
    """A second run is rejected: two steps need the codegen form.

    The committed module holds ``MappingCollectionMappings`` as a ``RootModel``
    of ``Mapping | list[Mapping]`` already, so no ``RootModel[list[Mapping]]``
    is left to convert. Its ``OscalDocument.root`` is a tagged union already,
    not the plain union of the members.
    """

    EXPECTED: typing.ClassVar[list[str]] = [
        (
            "MappingCollectionMappings: expected one RootModel of list[Mapping] in a "
            "field union with Mapping, found 0"
        ),
        "OscalDocument: expected a root field of a plain union of the 8 members",
    ]

    def test_postprocess_of_its_own_output_raises(
        self, released_manifest: dict[str, Any]
    ) -> None:
        schema = _artifact_schema()
        with pytest.raises(PostprocessError) as info:
            pp.postprocess(
                pp.DEFAULT_MODELS_PATH.read_text(), released_manifest, schema
            )
        assert info.value.failures == self.EXPECTED

    def test_main_on_its_own_output_writes_nothing(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        released_manifest: dict[str, Any],
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.setattr(pp, "load_manifest", lambda _schema: released_manifest)
        monkeypatch.setattr(
            load_script("spec_artifact"), "ensure_spec_artifact", ensure_spec_artifact
        )
        models_path = tmp_path / "models.py"
        before = pp.DEFAULT_MODELS_PATH.read_bytes()
        models_path.write_bytes(before)
        # No --schema: main resolves the schema of the pinned spec artifact.
        status = pp.main(["--models", str(models_path)])
        assert status == 1
        assert models_path.read_bytes() == before
        err = capsys.readouterr().err
        assert self.EXPECTED[0] in err
        assert f"{models_path} was not written" in err


class TestExcludeIf:
    """`add_exclude_if` drops each ``None`` in pydantic-core (issue #8)."""

    @staticmethod
    def _run(body: str) -> tuple[str, list[str]]:
        failures: list[str] = []
        return pp.add_exclude_if(HEADER + _object("A", body), failures), failures

    def test_annotated_field_gets_the_argument(self) -> None:
        result, failures = self._run(
            "x: Annotated[str | None, Field(title='X', min_length=1)] = None"
        )
        assert "Field(title='X', min_length=1, exclude_if=omit_none)" in result
        assert failures == []

    def test_multi_line_field_gets_its_own_line(self) -> None:
        result, _ = self._run(
            "x: Annotated[\n        str | None,\n        Field(\n"
            "            title='X',\n            min_length=1,\n        ),\n"
            "    ] = None"
        )
        assert "min_length=1,\n            exclude_if=omit_none,\n" in result

    def test_plain_none_field_becomes_a_field_call(self) -> None:
        result, _ = self._run("x: str | None = None")
        assert "x: str | None = Field(default=None, exclude_if=omit_none)" in result

    def test_required_annotated_field_gets_the_argument(self) -> None:
        result, failures = self._run("x: Annotated[str, Field(title='X')]")
        assert "Field(title='X', exclude_if=omit_none)" in result
        assert failures == []

    def test_required_plain_field_becomes_a_field_call(self) -> None:
        result, _ = self._run("x: str")
        assert "x: str = Field(exclude_if=omit_none)" in result

    @pytest.mark.parametrize(
        ("body", "expected"),
        [
            ("x: str | None = Field(None, title='X')", "title='X', exclude_if"),
            ("x: str | None = Field(default=None)", "default=None, exclude_if"),
            ("x: str | None = Field()", "Field(exclude_if=omit_none)"),
            ("x: str | None = Field(None)", "Field(None, exclude_if=omit_none)"),
        ],
    )
    def test_a_field_call_as_the_default_gets_the_argument(
        self, body: str, expected: str
    ) -> None:
        result, failures = self._run(body)
        assert expected in result
        assert failures == []

    def test_a_field_that_has_it_is_left_alone(self) -> None:
        body = "x: Annotated[str | None, Field(exclude_if=omit_none)] = None"
        result, _ = self._run(body)
        assert result.count("exclude_if=omit_none") == 1

    def test_annotated_field_without_a_field_is_a_failure(self) -> None:
        _, failures = self._run("x: Annotated[str | None, 'note'] = None")
        assert failures == ["A.x: an Annotated field without a Field"]

    def test_a_default_that_is_not_none_is_a_failure(self) -> None:
        _, failures = self._run("x: int = 3")
        assert failures == ["A.x: a default that is not None and not a Field"]

    def test_failure_reaches_postprocess(self) -> None:
        source = RAW + _object("Other", "x: int = 3")
        manifest = _manifest(
            {"name": "Other", "kind": "object"},
        )
        with pytest.raises(PostprocessError, match=r"Other\.x"):
            pp.postprocess(source, manifest, SCHEMA)

    def test_root_models_are_left_alone(self) -> None:
        source = HEADER + "\n\nclass R(RootModel[int]):\n    root: int\n"
        assert pp.add_exclude_if(source, []) == source

    def test_result_is_valid_python_and_idempotent(self) -> None:
        once, _ = self._run("x: str | None = None\n    y: str")
        assert pp.add_exclude_if(once, []) == once

    def test_every_field_of_the_committed_models_has_it(self) -> None:
        """No field of an `OscalBaseModel` subclass keeps a ``None`` in its output."""
        missing = [
            f"{cls.__name__}.{name}"
            for cls in vars(models).values()
            if isinstance(cls, type)
            and issubclass(cls, models.OscalBaseModel)
            and cls.__module__ == models.__name__
            for name, field in cls.model_fields.items()
            if field.exclude_if is not models.omit_none
        ]
        assert missing == []

    def test_none_in_a_required_field_is_dropped(self) -> None:
        """`model_construct` and an assignment can put ``None`` in a required field."""
        rlink = models.BackMatterResourceRlink.model_construct(href=None)
        assert rlink.model_dump_json() == "{}"
        assert rlink.model_dump() == {}
        rlink = models.BackMatterResourceRlink(href="https://example.com/x")
        rlink.href = None  # type: ignore[assignment]
        assert rlink.model_dump() == {}
        assert pydantic_core.to_json(rlink) == b"{}"

    def test_serialization_schema_keeps_the_required_fields(self) -> None:
        """`exclude_if` drops ``required`` from the schema; the hook restores it."""
        schema = models.BackMatterResourceRlink.model_json_schema(mode="serialization")
        assert schema["required"] == ["href"]
        by_name = models.BackMatterResourceRlink.model_json_schema(
            mode="serialization", by_alias=False
        )
        assert by_name["required"] == ["href"]
        validation = models.Hash.model_json_schema(mode="validation")
        assert validation["required"] == ["algorithm", "value"]

    def test_every_required_field_is_required_in_the_serialization_schema(
        self,
    ) -> None:
        wrong = []
        for cls in vars(models).values():
            if not (
                isinstance(cls, type)
                and issubclass(cls, models.OscalBaseModel)
                and cls.__module__ == models.__name__
            ):
                continue
            required = [
                f.alias or name
                for name, f in cls.model_fields.items()
                if f.is_required()
            ]
            schema = cls.model_json_schema(mode="serialization")
            if "$ref" in schema:  # a recursive model: the body is under $defs
                schema = schema["$defs"][schema["$ref"].rsplit("/", 1)[-1]]
            listed = schema.get("required", [])
            if listed != required:
                wrong.append(cls.__name__)
        assert wrong == []
