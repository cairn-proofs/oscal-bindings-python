"""Conformance corpus cases that this binding is known to fail, as rules.

This binding owns the rules. The spec store doesn't track a binding's defects,
so a fix here never needs a store change or release. ``tests/test_conformance.py``
runs each listed case as a strict expected failure: when the defect is fixed,
the case passes unexpectedly and the run fails until its rule is removed. A
literal case id that isn't in the pinned corpus also fails the run.

Each rule reads the fields of the corpus cases, so a pin move changes the
mappings with no hand edit. A fix removes its rule, not a case entry. A case
that the runner skips for its ``yaml`` field has no rule.

1. A ``resolve-profile`` case needs the profile resolution (#114). It fails
   ``test_case``.
2. A ``check-remote-constraints`` case needs the operation and the evaluation of
   the constraints that read another document (#115). It fails ``test_case``.

The evaluation of the metaschema constraints (#102) has no rule: each case with
``expected-constraints`` passes, except the cases of rule 2.
``test_case_detail`` has no item for the operations of rules 1 and 2.
"""

from __future__ import annotations

from typing import Any

from support.corpus_resolver import yaml_mismatch

ISSUES = "https://github.com/cairn-proofs/oscal-bindings-python/issues"
PROFILES_ISSUE = f"{ISSUES}/114"
REMOTE_CONSTRAINTS_ISSUE = f"{ISSUES}/115"


def _issue(case: dict[str, Any]) -> str | None:
    """Give the issue of the rule that selects the case for ``test_case``, if any."""
    operation = case["operation"]
    if operation == "resolve-profile":
        return PROFILES_ISSUE
    if operation == "check-remote-constraints":
        return REMOTE_CONSTRAINTS_ISSUE
    return None


def expected_failures(cases: list[dict[str, Any]]) -> dict[str, str]:
    """Map the id of each case that ``test_case`` fails to the issue that tracks it."""
    return {
        c["id"]: issue
        for c in cases
        if not yaml_mismatch(c) and (issue := _issue(c)) is not None
    }
