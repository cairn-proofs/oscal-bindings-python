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
    # -- constraint-validation ----------------------------------------------------
    "CNS-027.01": (
        "KNOWN GAP #115: the binding runs no link query of an index entry that "
        "reads another document yet, so no test shows that the link queries of "
        "the system security plan entry select the link of a leveraged "
        "authorization and no other node."
    ),
    "CNS-027.02": (
        "KNOWN GAP #115: the binding runs no target query of an index entry that "
        "reads another document yet, so no test shows that the target queries of "
        "the system security plan entry select both by-component objects."
    ),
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
    "REF-011.02": (
        "KNOWN GAP #113: the binding has no operation that resolves a link to a "
        "back-matter resource yet, so no test shows the not-found category for a "
        "reference link with no resource."
    ),
    "REF-012.01": (
        "KNOWN GAP #113: the binding offers no resolver yet, so no test shows "
        "that a resolver reports the read-error category for a refused scheme."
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
