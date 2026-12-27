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

"""Scenarios of the pinned spec artifact that no test of this binding cites.

Each entry maps a scenario identifier to the reason. ``tests/test_spec_coverage.py``
fails when a listed scenario is also cited by a test or a corpus case, or when
an identifier is not a scenario of the pinned artifact (a retired scenario, for
example). A scenario that applies to this binding and that the binding meets
gets a test with ``@pytest.mark.spec("<id>")`` instead of an entry here.

An entry has one of two kinds. A scenario that does not apply says why in a
specific statement, for example that it describes a process of the contract
store, or that all its corpus cases apply to a binding without YAML (the runner
skips them, so they do not count as coverage). A known gap starts its reason
with ``KNOWN GAP`` and names the issue that implements the behavior. That issue
removes the entry and cites the scenario with a test or a corpus case in the
same pull request.

The sections follow the capabilities of the artifact, so that a change to one
capability touches one section.
"""

from __future__ import annotations

NOT_APPLICABLE: dict[str, str] = {
    # -- backmatter-builders ------------------------------------------------------
    # -- binding-surface ----------------------------------------------------------
    "SRF-010.01": (
        "The binding checker of the pinned archive implements the rule, and this "
        "binding runs that checker without a change. No test of this binding "
        "gives it a requirement with a prefix of the contract store."
    ),
    "SRF-002.01": (
        "A rule that classifies an example operation: this binding exposes "
        "no asynchronous or other adaptation function, and its traceability "
        "record holds no binding-local entry."
    ),
    "SRF-003.02": (
        "The binding exposes no binding-local operation, so its "
        "traceability record has no binding-local entry to check."
    ),
    "SRF-005.01": (
        "The binding declares no binding-local operation, so no operation "
        "of it is promoted to a contract requirement."
    ),
    "SRF-005.02": (
        "The binding declares no binding-local operation, so no promoted "
        "operation exists that could need deprecation."
    ),
    "SRF-015.01": (
        "The binding checker of the pinned archive validates the record against "
        "the JSON Schema of the archive, and this binding runs that checker "
        "without a change. No test of this binding gives it a record without a pin."
    ),
    "SRF-015.02": (
        "The binding checker of the pinned archive validates the record against "
        "the JSON Schema of the archive, and this binding runs that checker "
        "without a change. No test of this binding gives it a record without a "
        "corpus result, and the record of this binding has one."
    ),
    "SRF-016.02": (
        "The binding checker of the pinned archive rejects a status for an "
        "identifier that the index lacks, and this binding runs that checker "
        "without a change. No test of this binding gives it such a status."
    ),
    "SRF-016.05": (
        "The binding checker of the pinned archive rejects `not-offered` for a "
        "requirement that the index does not mark conditional, and this binding "
        "runs that checker without a change. No test of this binding gives it "
        "such a status."
    ),
    "SRF-016.06": (
        "The binding offers no resolver, so it gives REF-012 `not-offered`, as "
        "SRF-016 requires. The scenario gives a resolver to a binding, and this "
        "binding has none."
    ),
    "SRF-017.02": (
        "The binding checker of the pinned archive computes the badge of a record "
        "without a corpus result, and this binding runs that checker without a "
        "change. The record of this binding has a corpus result."
    ),
    "SRF-017.03": (
        "The binding checker of the pinned archive computes the pass share and "
        "the number of expected failures, and this binding runs that checker "
        "without a change. No test of this binding gives it the counts of the "
        "scenario."
    ),
    "SRF-017.04": (
        "The binding checker of the pinned archive rounds each share down, and "
        "this binding runs that checker without a change. No test of this binding "
        "gives it the statuses of the scenario."
    ),
    "SRF-017.05": (
        "The binding checker of the pinned archive gives 0 for a record without "
        "statuses, and this binding runs that checker without a change. The "
        "record of this binding has a status for each requirement."
    ),
    "SRF-017.06": (
        "The binding checker of the pinned archive computes the share, and this "
        "binding runs that checker without a change. No test of this binding "
        "gives it a record with 95 `implemented`, 3 `not-offered` and 2 "
        "`not-implemented` statuses."
    ),
    "SRF-017.07": (
        "The binding offers YAML, so it does not give `not-offered` to each "
        "conditional requirement."
    ),
    "SRF-018.02": (
        "The binding checker of the pinned archive accepts a record without a "
        "corpus member, and this binding runs that checker without a change. The "
        "record of this binding has a corpus member."
    ),
    "SRF-020.01": (
        "Optional rule (SRF-020): the binding keeps no copy of the shipped "
        "evaluator, so its record has no member evaluator."
    ),
    "SRF-020.02": (
        "Optional rule (SRF-020): the binding keeps no copy of the shipped "
        "evaluator, so its record has no member evaluator."
    ),
    "SRF-020.03": (
        "Optional rule (SRF-020): the binding keeps no copy of the shipped "
        "evaluator, so there is no copy that could differ from the pinned "
        "directory."
    ),
    "SRF-022.01": (
        "KNOWN GAP: the binding does not document the provenance mechanism of "
        "its released artifacts, and no test builds a package on a developer "
        "machine. https://github.com/cairn-proofs/oscal-bindings-python/issues/149"
    ),
    "SRF-022.02": (
        "KNOWN GAP: no test of the release process runs the conformance corpus "
        "and stops a release on an unexpected failure. "
        "https://github.com/cairn-proofs/oscal-bindings-python/issues/149"
    ),
    "SRF-022.03": (
        "KNOWN GAP: the binding does not document how a consumer checks a "
        "published artifact, and no test checks one. "
        "https://github.com/cairn-proofs/oscal-bindings-python/issues/149"
    ),
    "SRF-022.04": (
        "KNOWN GAP: the binding documents no provenance statement for a "
        "registry without signature support. "
        "https://github.com/cairn-proofs/oscal-bindings-python/issues/149"
    ),
    "SRF-022.05": (
        "KNOWN GAP: no test of the release process checks that a conformance "
        "run covered each case that applies to the binding. "
        "https://github.com/cairn-proofs/oscal-bindings-python/issues/149"
    ),
    # -- constraint-validation ----------------------------------------------------
    # -- document-facade ----------------------------------------------------------
    # -- document-parsing ---------------------------------------------------------
    "PRS-010.01": (
        "The binding documents no limit on the bytes of a JSON input (docs/limits.md: "
        "no limit bounds the input size), so the scenario's "
        "precondition never holds."
    ),
    "PRS-011.01": (
        "Optional rule (PRS-011): the binding documents no limit on the number "
        "of structured entries of a parse error, so no entry limit stops a "
        "parse."
    ),
    "PRS-011.02": (
        "Optional rule (PRS-011): the binding documents no limit on the number "
        "of structured entries of a parse error, so there is no entry limit to "
        "stay within."
    ),
    "PRS-011.03": (
        "Optional rule (PRS-011): the binding documents no limit on the number "
        "of structured entries of a parse error, so there is no entry limit to "
        "reach."
    ),
    "PRS-012.02": (
        "The binding documents no limit on validation time, so no such limit "
        "stops a parse after a short list of entries."
    ),
    "PRS-012.03": (
        "The binding documents no limit on the bytes of a JSON input, so no "
        "byte limit applies to an invalid document."
    ),
    "PRS-025.01": (
        "KNOWN GAP: the binding reads no major number of a declared version. "
        "https://github.com/cairn-proofs/oscal-bindings-python/issues/147"
    ),
    "PRS-025.02": (
        "KNOWN GAP: the binding reads no major number of a declared version, "
        "so it does not distinguish a value that has none. "
        "https://github.com/cairn-proofs/oscal-bindings-python/issues/147"
    ),
    "PRS-025.03": (
        "KNOWN GAP: the binding does not read the declared version of the "
        "document metadata, so a revisions entry cannot change it. "
        "https://github.com/cairn-proofs/oscal-bindings-python/issues/147"
    ),
    "PRS-026.06": (
        "KNOWN GAP: the binding does not read the declared version, so it does "
        "not distinguish a revisions entry of another major version from the "
        "declared version. "
        "https://github.com/cairn-proofs/oscal-bindings-python/issues/147"
    ),
    "PRS-027.06": (
        "KNOWN GAP: the binding has no version property to withhold from a "
        "limit error. #147 adds the property and the check that a limit error "
        "does not carry it. "
        "https://github.com/cairn-proofs/oscal-bindings-python/issues/147"
    ),
    # -- element-validation -------------------------------------------------------
    "ELV-004.01": (
        "The scenario starts from a binding that documents a failure limit for element "
        "validation; this binding has no limit on the number of failures (its only "
        "documented limit for element validation is the depth limit, which ELV-004.02 "
        "covers), and ELV-004.03 pins that it lists every failure."
    ),
    # -- error-model --------------------------------------------------------------
    "ERR-001.08": (
        "The scenario compares two bindings in different languages; a single "
        "binding cannot show agreement between a raising binding and a "
        "returning binding."
    ),
    "ERR-010.01": (
        "The scenario compares two bindings in different languages; a single "
        "binding cannot show agreement between a raising binding and a "
        "returning binding."
    ),
    # -- generated-models ---------------------------------------------------------
    "GEN-005.01": (
        "The scenario compares two bindings in different languages, a Go binding "
        "and a Rust binding; a single binding cannot show that they agree. This "
        "binding takes each canonical name from the manifest (GEN-005.02)."
    ),
    # -- profile-resolution -------------------------------------------------------
    "PRR-027.05": (
        "KNOWN GAP: the binding rejects a version that is not "
        "`MAJOR.MINOR.PATCH` before it chooses the result version, so a "
        "profile value of `abc` gives a resolution error, not the active "
        "release. https://github.com/cairn-proofs/oscal-bindings-python/issues/147"
    ),
    "PRR-027.06": (
        "KNOWN GAP: the binding rejects a version part with a leading zero, so "
        "it does not keep the profile version as the result version. "
        "https://github.com/cairn-proofs/oscal-bindings-python/issues/147"
    ),
    "PRR-041.03": (
        "KNOWN GAP: the format check of the binding raises before the major "
        "comparison for `2.0.0-rc1`, so the major-version rule does not give "
        "the resolution error. "
        "https://github.com/cairn-proofs/oscal-bindings-python/issues/147"
    ),
    "PRR-041.05": (
        "KNOWN GAP: the major-version check of the binding gives a resolution "
        "error to an imported document of another major version that parsed, "
        "and no test covers the limit case. "
        "https://github.com/cairn-proofs/oscal-bindings-python/issues/147"
    ),
    "PRR-053.01": (
        "KNOWN GAP: the binding reads an insert marker in any string value, "
        "including the value of a prop, and does not limit a markup value to a "
        "markup member. "
        "https://github.com/cairn-proofs/oscal-bindings-python/issues/147"
    ),
    # -- reference-resolution -----------------------------------------------------
    "REF-006.06": (
        "The corpus cases of this scenario apply to a binding without YAML, and "
        "this binding offers YAML."
    ),
    "REF-006.08": (
        "The corpus cases of this scenario apply to a binding without YAML, and "
        "this binding offers YAML."
    ),
    "REF-006.09": (
        "The corpus cases of this scenario apply to a binding without YAML, and "
        "this binding offers YAML."
    ),
    "REF-009.04": (
        "The corpus cases of this scenario apply to a binding without YAML, and "
        "this binding offers YAML."
    ),
    "REF-012.01": (
        "Optional rule (REF-012): the binding offers no resolver. It accepts "
        "only a resolver from the caller, so no resolver of this binding "
        "refuses a URI scheme."
    ),
    # -- schema-versioning --------------------------------------------------------
    # -- serialization ------------------------------------------------------------
    # -- yaml-documents -----------------------------------------------------------
    "YML-001.01": (
        "The scenario describes a binding that exposes no YAML operation; this binding "
        "offers the whole YAML capability and runs the YAML corpus cases."
    ),
    "YML-005.05": (
        "The scenario needs a documented limit on YAML input bytes; this binding "
        "documents none (docs/limits.md states that no limit bounds the input size), "
        "so no such limit exists."
    ),
}
