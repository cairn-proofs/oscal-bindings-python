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

"""The traceability record covers the public surface and cites resolvable ids.

The record (`openspec/traceability.json`) holds one entry for each public
operation in `oscal_bindings.v1.__all__`, excluding generated model types, which
``binding-surface`` SRF-001.03 exempts. Each entry cites the contract
requirement(s) that define the operation (SRF-003), and each cited identifier
must resolve in ``openspec/requirements.json`` of the pinned spec artifact
(SRF-004). The JSON Schema of the store forbids an entry that mixes a contract
identifier with a binding-local identifier.
"""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema_rs
import pytest
from support.spec_artifact import ensure_spec_artifact

from oscal_bindings import v1
from oscal_bindings.v1 import models

# The record lives in the binding's own openspec directory.
_RECORD_PATH = Path(__file__).resolve().parent.parent / "openspec" / "traceability.json"


def _artifact_openspec() -> Path:
    return ensure_spec_artifact() / "openspec"


def _load_record() -> dict:
    return json.loads(_RECORD_PATH.read_text("utf-8"))


def _index_ids() -> set[str]:
    index = json.loads((_artifact_openspec() / "requirements.json").read_text("utf-8"))
    return {entry["id"] for entry in index["requirements"]}


def _public_operations() -> set[str]:
    """Public names in ``v1.__all__`` that need a record entry.

    A generated model type (and ``DocumentId``, a generated scalar alias) is
    exempt under SRF-001.03: it comes from ``v1.models`` and is governed by the
    generated-models capability and the naming manifest, not by SRF-003.
    """
    ops: set[str] = set()
    for name in v1.__all__:
        obj = getattr(v1, name)
        generated = hasattr(models, name) and getattr(models, name, None) is obj
        if not generated:
            ops.add(name)
    return ops


@pytest.mark.spec("SRF-021.01")
def test_record_conforms_to_store_schema() -> None:
    """The record validates against the JSON Schema of the store.

    SRF-021.01: `pin.archive` of the record is an `https` URL.
    """
    assert _load_record()["pin"]["archive"].startswith("https://")
    errors = list(_store_validator().iter_errors(_load_record()))
    assert not errors, [str(e) for e in errors]


@pytest.mark.spec("SRF-021.02")
def test_record_with_a_file_path_as_the_archive_does_not_conform() -> None:
    """SRF-021.02: a record whose `pin.archive` is a file path is invalid."""
    record = _load_record()
    record["pin"]["archive"] = "vendor/specs.tar.gz"
    errors = list(_store_validator().iter_errors(record))
    assert errors, "the schema accepted a file path in pin.archive"
    assert any("archive" in str(e) for e in errors)


def _missing_entries(record: dict) -> list[str]:
    """Return the public operations that have no entry in ``record``."""
    recorded = {op["name"] for op in record["operations"]}
    return sorted(_public_operations() - recorded)


def _unresolved_identifiers(record: dict) -> list[str]:
    """Return the cited identifiers of ``record`` that the pinned index lacks."""
    ids = _index_ids()
    return [
        req
        for op in record["operations"]
        for req in op.get("requirements", [])
        if req not in ids
    ]


@pytest.mark.spec("SRF-003.04", "SRF-001.02")
def test_every_public_operation_has_an_entry() -> None:
    """SRF-003.04: a public operation without an entry fails conformance."""
    missing = _missing_entries(_load_record())
    assert not missing, f"public operations without a record entry: {missing}"


@pytest.mark.spec("SRF-003.05")
def test_a_generated_model_type_has_no_entry() -> None:
    """SRF-003.05: the record has no entry for an exported generated type."""
    assert v1.CatalogDocument is models.CatalogDocument
    assert "CatalogDocument" in v1.__all__
    recorded = {op["name"] for op in _load_record()["operations"]}
    generated = {
        name for name in v1.__all__ if getattr(models, name, None) is getattr(v1, name)
    }
    assert "CatalogDocument" in generated
    assert sorted(recorded & generated) == []


def test_no_entry_for_a_name_outside_the_surface() -> None:
    """Each entry names a current public operation, so the record cannot rot."""
    recorded = {op["name"] for op in _load_record()["operations"]}
    extra = sorted(recorded - set(v1.__all__))
    assert not extra, f"record entries not in v1.__all__: {extra}"


def test_each_entry_names_one_public_operation_once() -> None:
    names = [op["name"] for op in _load_record()["operations"]]
    assert len(names) == len(set(names)), "an operation name occurs in two entries"


@pytest.mark.spec("SRF-004.01")
def test_cited_identifiers_resolve_in_the_pinned_index() -> None:
    """SRF-004: each contract identifier resolves in the requirement index."""
    unresolved = _unresolved_identifiers(_load_record())
    assert not unresolved, f"cited identifiers not in the pinned index: {unresolved}"


def test_yaml_operations_cite_the_contract_requirements() -> None:
    """The YAML operations cite YML-005 to YML-008 and the parse failure rules."""
    by_name = {op["name"]: op for op in _load_record()["operations"]}
    assert by_name["parse_oscal_yaml"].get("requirements") == [
        "YML-005",
        "PRS-013",
        "PRS-015",
        "PRS-021",
        "PRS-022",
        "PRS-025",
        "PRS-026",
        "PRS-027",
    ]
    file_op = by_name["parse_oscal_yaml_file"]
    assert file_op.get("requirements") == [
        "YML-006",
        "PRS-013",
        "PRS-015",
        "PRS-021",
        "PRS-022",
        "PRS-025",
        "PRS-026",
        "PRS-027",
    ]
    assert by_name["serialize_oscal_yaml"].get("requirements") == ["YML-008"]
    typed = (
        "parse_catalog_yaml",
        "parse_profile_yaml",
        "parse_component_definition_yaml",
        "parse_system_security_plan_yaml",
        "parse_assessment_plan_yaml",
        "parse_assessment_results_yaml",
        "parse_plan_of_action_and_milestones_yaml",
        "parse_mapping_collection_yaml",
    )
    for name in typed:
        assert by_name[name].get("requirements") == ["YML-007"], name


# --- Guards that the test itself detects each failure (self-verification) ---


@pytest.mark.spec("SRF-003.04")
def test_detects_a_removed_entry() -> None:
    """Removing an entry for a public operation is caught (SRF-003.04)."""
    record = _load_record()
    record["operations"] = [
        op for op in record["operations"] if op["name"] != "parse_oscal"
    ]
    assert _missing_entries(record) == ["parse_oscal"]


@pytest.mark.spec("SRF-004.02")
def test_detects_an_unresolvable_identifier() -> None:
    """A cited identifier absent from the index is caught (SRF-004.02)."""
    record = _load_record()
    # A retired/nonexistent identifier of the right shape.
    record["operations"][0]["requirements"].append("MDL-004")
    assert _unresolved_identifiers(record) == ["MDL-004"]


@pytest.mark.spec("SRF-004.03")
def test_detects_a_requirement_that_the_contract_store_implements() -> None:
    """A requirement of the contract store has no index entry (SRF-004.03)."""
    assert "STO-053" not in _index_ids()
    record = _load_record()
    record["operations"][0]["requirements"].append("STO-053")
    assert _unresolved_identifiers(record) == ["STO-053"]


# A valid record of format 2, without an operation. The entry under test is the only
# fault of a record that a test builds from it.
_SHELL: dict = {
    "format": 2,
    "pin": {
        "archive": (
            "https://example.com/oscal-bindings-specs-0.0.0%2Boscal.1.2.3.tar.gz"
        ),
        "sha256": "0" * 64,
    },
    "operations": [],
    "requirements": {},
    "badge": "0.0.0+oscal.1.2.3 | 0% implemented",
}


def _store_validator() -> jsonschema_rs.Validator:
    schema = json.loads(
        (_artifact_openspec() / "traceability.schema.json").read_text("utf-8")
    )
    return jsonschema_rs.validator_for(schema)


def test_the_shell_of_a_record_is_valid() -> None:
    """The shell of ``test_schema_rejects_malformed_entries`` is valid alone."""
    validator = _store_validator()
    assert validator.is_valid(_SHELL)
    assert validator.is_valid(
        {**_SHELL, "operations": [{"name": "x", "requirements": ["PRS-001"]}]}
    )
    assert validator.is_valid(
        {**_SHELL, "operations": [{"name": "x", "binding-local": "YRL-001"}]}
    )


@pytest.mark.parametrize(
    "entry",
    [
        {"name": "x", "requirements": ["PRS-001"], "binding-local": "YRL-001"},
        {"name": "x", "requirements": ["PRS-001.01"]},
        {"name": "x"},
    ],
)
def test_schema_rejects_malformed_entries(entry: dict) -> None:
    """Mixed id kinds, a scenario id, and a missing id are all invalid."""
    validator = _store_validator()
    assert validator.is_valid(_SHELL)
    bad = {**_SHELL, "operations": [entry]}
    assert not validator.is_valid(bad)
