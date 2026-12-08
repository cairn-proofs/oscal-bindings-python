"""Conformance corpus cases that this binding is known to fail, as rules.

This binding owns the rules. The spec store doesn't track a binding's defects,
so a fix here never needs a store change or release. ``tests/test_conformance.py``
runs each listed case as a strict expected failure: when the defect is fixed,
the case passes unexpectedly and the run fails until its rule is removed. A
literal case id that isn't in the pinned corpus also fails the run.

Each rule reads the fields of the corpus cases, so a pin move changes the
mappings with no hand edit. A fix removes its rule, not a case entry. A case
that the runner skips for its ``yaml`` field has no rule.

1. A case with ``expected-constraints`` needs the evaluation of the metaschema
   constraints (#102). It fails ``test_case`` and ``test_case_detail``. The rule
   leaves out a ``check-remote-constraints`` case, which has rule 4.
2. A ``resolve-import``, ``resolve-link``, or ``resolve-document-link`` case needs
   the operation of reference resolution (#113). It fails ``test_case``.
3. A ``resolve-profile`` case needs the profile resolution (#114). It fails
   ``test_case``.
4. A ``check-remote-constraints`` case needs the operation and the evaluation of
   the constraints that read another document (#115). A case with
   ``expected-constraints`` needs #102 too, and it passes only after both, so it
   gets #115, the later one. It fails ``test_case``.

``test_case_detail`` has no item for the five operations of rules 2 to 4.

``test_record_conforms_to_store_schema`` is a strict expected failure of #103, the
change that moves the traceability record to format 2 (``RECORD_ISSUE``).
"""

from __future__ import annotations

from typing import Any

from support.corpus_resolver import RESOLUTION_OPERATIONS, yaml_mismatch

ISSUES = "https://github.com/cairn-proofs/oscal-bindings-python/issues"
CONSTRAINTS_ISSUE = f"{ISSUES}/102"
RECORD_ISSUE = f"{ISSUES}/103"
REFERENCES_ISSUE = f"{ISSUES}/113"
PROFILES_ISSUE = f"{ISSUES}/114"
REMOTE_CONSTRAINTS_ISSUE = f"{ISSUES}/115"

_REFERENCE_OPERATIONS = frozenset(
    {"resolve-import", "resolve-link", "resolve-document-link"}
)


def _issue(case: dict[str, Any]) -> str | None:
    """Give the issue of the rule that selects the case for ``test_case``, if any."""
    operation = case["operation"]
    if operation in _REFERENCE_OPERATIONS:
        return REFERENCES_ISSUE
    if operation == "resolve-profile":
        return PROFILES_ISSUE
    if operation == "check-remote-constraints":
        return REMOTE_CONSTRAINTS_ISSUE
    return CONSTRAINTS_ISSUE if "expected-constraints" in case else None


def expected_failures(cases: list[dict[str, Any]]) -> dict[str, str]:
    """Map the id of each case that ``test_case`` fails to the issue that tracks it."""
    return {
        c["id"]: issue
        for c in cases
        if not yaml_mismatch(c) and (issue := _issue(c)) is not None
    }


def detail_expected_failures(cases: list[dict[str, Any]]) -> dict[str, str]:
    """Map the id of each case that ``test_case_detail`` fails to its issue."""
    return {
        c["id"]: CONSTRAINTS_ISSUE
        for c in cases
        if "expected-constraints" in c and c["operation"] not in RESOLUTION_OPERATIONS
    }
