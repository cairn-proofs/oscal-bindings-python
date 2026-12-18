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

"""Property tests for the license header module (`scripts/headers.py`).

Hypothesis-driven counterpart to the example-based coverage in
`tests/test_headers.py`. The strategies are in `tests/support/header_strategies.py`.

1. Fix round trip: `fix` inserts the header so that `check` passes, and taking
   the header and its empty separator line out returns the original content.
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
# Property 1: fix round trip
# ---------------------------------------------------------------------------


@settings(max_examples=MAX_EXAMPLES, deadline=None)
@given(style=STYLES, shebang=SHEBANGS, body=BODIES)
def test_fix_round_trip(style: Any, shebang: str, body: str) -> None:
    """Feature: license-headers, Property 1: Fix round trip.

    **Validates: Requirements 1.1, 1.3, 3.2, 3.3**
    """
    x = shebang + body
    y, status = headers.fix(x, style)
    header = headers.render(style)

    assert status is headers.FixStatus.INSERTED
    assert headers.check(y, style)
    assert y.startswith(shebang)

    after_shebang = y[len(shebang) :]
    assert after_shebang.startswith(header)
    tail = after_shebang[len(header) :]
    if body == "":
        # No content follows the header, so no empty separator line either.
        assert tail == ""
    else:
        assert tail.startswith("\n")
        tail = tail[1:]
    assert shebang + tail == x
