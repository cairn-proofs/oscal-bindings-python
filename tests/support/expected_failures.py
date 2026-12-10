"""Conformance corpus cases that this binding is known to fail, as rules.

This binding owns the rules. The spec store doesn't track a binding's defects,
so a fix here never needs a store change or release. ``tests/test_conformance.py``
runs each listed case as a strict expected failure: when the defect is fixed,
the case passes unexpectedly and the run fails until its rule is removed. A
literal case id that isn't in the pinned corpus also fails the run.

The binding currently has no rule. The evaluation of the metaschema
constraints (#102) and the remote constraint checks (#115) pass each case.
``test_case_detail`` has no item for the five operations of reference
resolution, profile resolution, and remote constraints.
"""

from __future__ import annotations

from typing import Any


def expected_failures(cases: list[dict[str, Any]]) -> dict[str, str]:
    """Map the id of each case that ``test_case`` fails to its issue, if any."""
    del cases  # no rule selects a case
    return {}
