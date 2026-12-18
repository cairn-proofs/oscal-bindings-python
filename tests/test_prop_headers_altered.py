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

"""Property test for altered headers in `scripts/headers.py`.
Hypothesis-driven counterpart to the example-based coverage in
`tests/test_headers.py`. The strategies are in `tests/support/header_strategies.py`.
3. An altered header is rejected and left alone: `check` fails on a header with
   one edit, and `fix` returns the content unchanged with the status `altered`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from hypothesis import given, settings
from hypothesis import strategies as st
from support.header_strategies import BODIES, MAX_EXAMPLES, STYLES, mutated_headers
from support.scripts import load_script

if TYPE_CHECKING:
    from types import ModuleType

headers: ModuleType = load_script("headers")


# ---------------------------------------------------------------------------
# Property 3: an altered header is rejected and left alone
# ---------------------------------------------------------------------------


@st.composite
def _styled_mutations(draw: st.DrawFn) -> tuple[Any, str]:
    """Draw a style and a mutation of the Rendered_Header of that style."""
    style = draw(STYLES)
    return style, draw(mutated_headers(style))


@settings(max_examples=MAX_EXAMPLES, deadline=None)
@given(styled=_styled_mutations(), body=BODIES)
def test_altered_header_is_rejected_and_left_alone(
    styled: tuple[Any, str], body: str
) -> None:
    """Feature: license-headers, Property 3:
    An altered header is rejected and left alone.

    **Validates: Requirements 1.2, 3.5**
    """
    style, mutation = styled
    z = mutation + "\n" + body
    fixed, status = headers.fix(z, style)
    assert not headers.check(z, style)
    assert status is headers.FixStatus.ALTERED
    assert fixed == z
