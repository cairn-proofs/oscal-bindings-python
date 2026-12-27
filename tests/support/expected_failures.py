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
The rules select the remaining gaps of the 0.13.0 profile-resolution rules
(#147). A parse case no longer has an expected-failure rule: the binding reads
the declared version and gives the version property. ``test_case_detail`` has
no item for the five operations of reference resolution, profile resolution,
and remote constraints.
"""

from __future__ import annotations

from typing import Any

_ISSUE_147 = "https://github.com/cairn-proofs/oscal-bindings-python/issues/147"

#: The ``resolve-profile`` cases that fail until #147 applies the new rules.
_RESOLUTION_CASES = (
    "resolve-profile/custom-two-sources",
    "resolve-profile/title-inside",
    "resolve-profile/version-bad",
    "resolve-profile/marker-prop",
)


def expected_failures(cases: list[dict[str, Any]]) -> dict[str, str]:
    """Map the id of each case that ``test_case`` fails to its issue.

    One rule of #147 selects the literal ``resolve-profile`` ids of
    ``_RESOLUTION_CASES``.
    """
    del cases
    return dict.fromkeys(_RESOLUTION_CASES, _ISSUE_147)


def expected_detail_failures(cases: list[dict[str, Any]]) -> dict[str, str]:
    """Return no expected detail failure: the parse rules of #147 now pass."""
    del cases
    return {}
