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

"""Shared fixtures-as-data for the ``major-version-namespace`` move.

The published public-surface snapshot and the artifact schema lookup are
asserted from two places — the example-based back-compat suite
(``tests/test_oscal_bindings.py``) and the property suite
(``tests/test_prop_version_package.py``). They live here so there is exactly one
snapshot of record: two copies would eventually disagree, and a disagreement
between them would be indistinguishable from the drift they exist to catch.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING

from support.spec_artifact import schema_path

if TYPE_CHECKING:
    from pathlib import Path

#: The published top-level ``__all__``. The move properties (Property 3/4)
#: assert that the compatibility shim and the version package both expose
#: exactly this set. It began as the snapshot taken immediately before the
#: ``v1`` move. Deliberately a literal rather than something derived at
#: runtime: derived expectations drift with the code they are meant to pin. An
#: intentional surface change updates this set in the same commit, so an
#: unintentional addition still fails. The ``add-yaml-io`` change (#7) added
#: ``parse_oscal_yaml``, ``parse_oscal_yaml_file``, and ``serialize_oscal_yaml``. The
#: typed YAML parsers (YML-007, #31) added the eight ``parse_<type>_yaml``.
PUBLISHED_ALL = frozenset(
    {
        "AssessmentPlanDocument",
        "AssessmentResultsDocument",
        "CatalogDocument",
        "ComponentDefinitionDocument",
        "DocumentId",
        "ElementValidationError",
        "ElementValidationResult",
        "MappingCollectionDocument",
        "OscalAccessError",
        "OscalBody",
        "OscalBuilderError",
        "OscalDateTime",
        "OscalDeclaredVersion",
        "OscalDoc",
        "OscalDocument",
        "OscalDocumentTypeMismatchError",
        "OscalIntegrityError",
        "OscalLimitExceededError",
        "OscalParseError",
        "OscalReadError",
        "OscalReferenceError",
        "OscalResolutionError",
        "OscalUnknownElementTypeError",
        "OscalWrapper",
        "PlanOfActionAndMilestonesDocument",
        "ProfileDocument",
        "SystemSecurityPlanDocument",
        "check_remote_constraints",
        "get_supported_element_types",
        "make_hash",
        "make_resource",
        "make_rlink",
        "parse_assessment_plan",
        "parse_assessment_results",
        "parse_catalog",
        "parse_component_definition",
        "parse_mapping_collection",
        "parse_oscal",
        "parse_oscal_file",
        "parse_oscal_yaml",
        "parse_oscal_yaml_file",
        "parse_catalog_yaml",
        "parse_profile_yaml",
        "parse_component_definition_yaml",
        "parse_system_security_plan_yaml",
        "parse_assessment_plan_yaml",
        "parse_assessment_results_yaml",
        "parse_plan_of_action_and_milestones_yaml",
        "parse_mapping_collection_yaml",
        "parse_plan_of_action_and_milestones",
        "parse_profile",
        "parse_system_security_plan",
        "resolve_document_link",
        "resolve_import",
        "resolve_link",
        "resolve_profile",
        "serialize_oscal",
        "serialize_oscal_yaml",
        "validate_element",
        "validate_oscal",
    }
)

#: major.minor.patch, and nothing else (Req 6.2).
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")


def active_schema_path() -> Path:
    """The complete schema of the pinned spec artifact, which codegen reads.

    Resolved through ``support.spec_artifact``, so the fetch goes through
    ``support.corpus`` and shares one cache with the corpus tests.
    """
    return schema_path()


def schema_release(path: Path) -> str:
    """The release element of a schema ``$id``.

    The ``$id`` is ``.../ns/oscal/<namespace>/<release>/oscal-complete-schema.json``,
    so the release is the path element before the filename — the namespace
    (``1.0``) is major-scoped and deliberately *not* what we read here.
    """
    schema_id: str = json.loads(path.read_text())["$id"]
    return schema_id.rstrip("/").split("/")[-2]
