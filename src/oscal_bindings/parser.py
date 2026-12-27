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

"""Top-level module path for the OSCAL parser helpers.

The parser lives in `oscal_bindings.v1.parser`; this module re-exports its
public surface so that ``from oscal_bindings.parser import parse_oscal``
resolves. Re-export binds the same objects, so type identity holds across
both paths.

An explicit alias module rather than ``sys.modules`` aliasing: it is greppable
and survives static analysis, ``mypy``, and ``pdoc`` without special cases.

Unlike the ``extensions`` and top-level re-exports, the names are listed explicitly
here because `oscal_bindings.v1.parser` declares no ``__all__`` of its own —
a star-import would drag in its module-level imports alongside the API.
"""

from oscal_bindings.v1.parser import (
    AssessmentPlanDocument,
    AssessmentResultsDocument,
    CatalogDocument,
    ComponentDefinitionDocument,
    MappingCollectionDocument,
    OscalDeclaredVersion,
    OscalDocument,
    OscalDocumentTypeMismatchError,
    OscalParseError,
    OscalReadError,
    PlanOfActionAndMilestonesDocument,
    ProfileDocument,
    SystemSecurityPlanDocument,
    parse_assessment_plan,
    parse_assessment_results,
    parse_catalog,
    parse_component_definition,
    parse_mapping_collection,
    parse_oscal,
    parse_oscal_file,
    parse_plan_of_action_and_milestones,
    parse_profile,
    parse_system_security_plan,
    serialize_oscal,
    validate_oscal,
)

__all__ = [
    "AssessmentPlanDocument",
    "AssessmentResultsDocument",
    "CatalogDocument",
    "ComponentDefinitionDocument",
    "MappingCollectionDocument",
    "OscalDeclaredVersion",
    "OscalDocument",
    "OscalDocumentTypeMismatchError",
    "OscalParseError",
    "OscalReadError",
    "PlanOfActionAndMilestonesDocument",
    "ProfileDocument",
    "SystemSecurityPlanDocument",
    "parse_assessment_plan",
    "parse_assessment_results",
    "parse_catalog",
    "parse_component_definition",
    "parse_mapping_collection",
    "parse_oscal",
    "parse_oscal_file",
    "parse_plan_of_action_and_milestones",
    "parse_profile",
    "parse_system_security_plan",
    "serialize_oscal",
    "validate_oscal",
]
