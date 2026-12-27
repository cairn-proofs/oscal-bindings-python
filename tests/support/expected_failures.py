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

No rule is active. Every case of the pinned corpus that applies to this binding
passes, so ``expected_failures`` and ``expected_detail_failures`` return an
empty mapping. A future defect gets a rule with its issue URL. The spec store
holds no state of this binding, so a fix removes that rule here, not a corpus
case.

``expected_failures`` feeds ``test_case``, and ``expected_detail_failures``
feeds ``test_case_detail``. ``tests/test_conformance.py`` runs each selected
case as a strict expected failure, and ignores any ``known-defects`` field in
the corpus. ``test_case_detail`` has no item for the five operations of
reference resolution, profile resolution, and remote constraints.
"""

from __future__ import annotations

from typing import Any


def expected_failures(cases: list[dict[str, Any]]) -> dict[str, str]:
    """Return no expected failure: no rule is active."""
    del cases
    return {}


def expected_detail_failures(cases: list[dict[str, Any]]) -> dict[str, str]:
    """Return no expected detail failure: no rule is active."""
    del cases
    return {}
