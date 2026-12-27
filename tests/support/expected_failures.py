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

"""Conformance corpus cases that this binding is known to fail, as rules.

This binding owns the rules. The spec store doesn't track a binding's defects,
so a fix here never needs a store change or release. ``tests/test_conformance.py``
runs each listed case as a strict expected failure: when the defect is fixed,
the case passes unexpectedly and the run fails until its rule is removed. A
literal case id that isn't in the pinned corpus also fails the run.

``expected_failures`` feeds ``test_case``; ``expected_detail_failures`` feeds
``test_case_detail``. Each rule gives the URL of the issue that fixes the gap.
The rules select the gaps of the 0.13.0 pin: the declared OSCAL version of a
parse error (#147), and the changed rules of profile resolution (#147). The
detail cases cite a PRS-026 scenario and have ``expected-category``: the binding
accepts each declared major version, so ``test_case_detail`` reaches no failure
entry. ``test_case_detail`` has no item for the five operations of reference
resolution, profile resolution, and remote constraints.
"""

from __future__ import annotations

from typing import Any

_ISSUE_147 = "https://github.com/cairn-proofs/oscal-bindings-python/issues/147"

#: The ``resolve-profile`` cases that fail until #147 applies the new rules.
_RESOLUTION_CASES = (
    "resolve-profile/custom-two-sources",
    "resolve-profile/title-inside",
    "resolve-profile/version-bad",
    "resolve-profile/major-schema-fault",
    "resolve-profile/marker-prop",
)


def expected_failures(cases: list[dict[str, Any]]) -> dict[str, str]:
    """Map the id of each case that ``test_case`` fails to its issue.

    Two rules of #147 select the cases. A ``parse`` case whose
    ``expected-version-property`` is an object fails, because the binding has no
    version property. Each literal ``resolve-profile`` id of
    ``_RESOLUTION_CASES`` fails on a changed profile resolution rule.
    """
    selected = {
        case["id"]: _ISSUE_147
        for case in cases
        if case["operation"] == "parse"
        and isinstance(case.get("expected-version-property"), dict)
    }
    selected.update(dict.fromkeys(_RESOLUTION_CASES, _ISSUE_147))
    return selected


def expected_detail_failures(cases: list[dict[str, Any]]) -> dict[str, str]:
    """Map the id of each case that ``test_case_detail`` fails to its issue.

    A ``parse`` case that cites a PRS-026 scenario and has ``expected-category``
    fails its location comparison until #147: the binding accepts the declared
    major version, so the detail run reaches no failure entries.
    """
    return {
        case["id"]: _ISSUE_147
        for case in cases
        if case["operation"] == "parse"
        and "expected-category" in case
        and any(
            requirement.startswith("PRS-026.")
            for requirement in case.get("requirements", [])
        )
    }
