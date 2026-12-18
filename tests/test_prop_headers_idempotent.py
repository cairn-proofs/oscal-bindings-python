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

"""Property test for the idempotence of `fix` in `scripts/headers.py`.

Hypothesis-driven counterpart to the example-based coverage in
`tests/test_headers.py`. The strategies are in `tests/support/header_strategies.py`.

2. Fix is idempotent: a second `fix` returns the content of the first one and
   reports it as unchanged.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from hypothesis import given, settings
from support.header_strategies import BODIES, MAX_EXAMPLES, SHEBANGS, STYLES
from support.scripts import load_script

if TYPE_CHECKING:
    from types import ModuleType

headers: ModuleType = load_script("headers")


# ---------------------------------------------------------------------------
# Property 2: fix is idempotent
# ---------------------------------------------------------------------------


@settings(max_examples=MAX_EXAMPLES, deadline=None)
@given(style=STYLES, shebang=SHEBANGS, body=BODIES)
def test_fix_is_idempotent(style: Any, shebang: str, body: str) -> None:
    """Feature: license-headers, Property 2: Fix is idempotent.

    **Validates: Requirements 3.4**
    """
    x = shebang + body
    y, _ = headers.fix(x, style)

    # Both the generated content and the content after `fix` are inputs.
    for content in (x, y):
        once, _ = headers.fix(content, style)
        twice, status = headers.fix(once, style)
        assert twice == once
        assert status is headers.FixStatus.UNCHANGED
