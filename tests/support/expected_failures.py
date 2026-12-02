"""Conformance corpus cases that this binding is known to fail, as rules.

This binding owns the rules. The spec store doesn't track a binding's defects,
so a fix here never needs a store change or release. ``tests/test_conformance.py``
runs each listed case as a strict expected failure: when the defect is fixed,
the case passes unexpectedly and the run fails until its rule is removed. A
literal case id that isn't in the pinned corpus also fails the run.

Each rule reads the fields of the corpus cases, so a pin move changes the
mappings with no hand edit. A fix removes its rule, not a case entry.

1. A case with ``expected-constraints`` needs the evaluation of the metaschema
   constraints (#102). It fails ``test_case`` and ``test_case_detail``.
"""

from __future__ import annotations

from typing import Any

ISSUES = "https://github.com/cairn-proofs/oscal-bindings-python/issues"

CONSTRAINTS_ISSUE = f"{ISSUES}/102"


def expected_failures(cases: list[dict[str, Any]]) -> dict[str, str]:
    """Map the id of each case that ``test_case`` fails to the issue that tracks it."""
    return {c["id"]: CONSTRAINTS_ISSUE for c in cases if "expected-constraints" in c}


def detail_expected_failures(cases: list[dict[str, Any]]) -> dict[str, str]:
    """Map the id of each case that ``test_case_detail`` fails to its issue."""
    return {c["id"]: CONSTRAINTS_ISSUE for c in cases if "expected-constraints" in c}
