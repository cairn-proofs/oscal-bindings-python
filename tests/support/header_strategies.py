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

"""Hypothesis strategies for the property tests of `scripts/headers.py`.

The three header properties (fix round trip, fix idempotence, altered header
rejected) draw from the same inputs, so the strategies live here and each
property has its own test file:

- `STYLES`: the hash or the slash comment style.
- `SHEBANGS`: no shebang line, or ``#!/bin/sh``.
- `BODIES`: text that is empty or ends in a line feed, with no Header_Marker.
- `mutated_headers(style)`: the Rendered_Header with one edit that keeps at
  least one Header_Marker and leaves the header different.
"""

from __future__ import annotations

import string
from typing import TYPE_CHECKING, Any

from hypothesis import strategies as st

from support.scripts import load_script

if TYPE_CHECKING:
    from types import ModuleType

headers: ModuleType = load_script("headers")

#: Property tests draw this many examples per property.
MAX_EXAMPLES = 200

#: The text of a body line and of a generated header line. A line feed is the
#: only line break, and a body can hold it, a generated header line cannot.
_BODY_ALPHABET = string.ascii_letters + " #/*\n"
_LINE_ALPHABET = string.ascii_letters + " #/*"

#: The longest generated line, in characters.
MAX_LINE_LENGTH = 80
_MAX_BODY_LENGTH = 300


def _end_with_line_feed(text: str) -> str:
    return text if text == "" or text.endswith("\n") else text + "\n"


STYLES: st.SearchStrategy[Any] = st.sampled_from(list(headers.Style))

SHEBANGS: st.SearchStrategy[str] = st.sampled_from(["", "#!/bin/sh\n"])

BODIES: st.SearchStrategy[str] = (
    st.text(alphabet=_BODY_ALPHABET, max_size=_MAX_BODY_LENGTH)
    .map(_end_with_line_feed)
    .filter(lambda body: not headers.has_marker(body))
)

#: One generated line of one to 80 characters, with no line feed. An empty line
#: is not drawn: appended after the header it would read as the empty separator
#: line that the check accepts.
_LINES: st.SearchStrategy[str] = st.text(
    alphabet=_LINE_ALPHABET, min_size=1, max_size=MAX_LINE_LENGTH
)
_CHARS: st.SearchStrategy[str] = st.sampled_from(_LINE_ALPHABET)


@st.composite
def _mutations(draw: st.DrawFn, lines: list[str]) -> list[str]:
    """Return ``lines`` with one line or one character replaced, deleted or inserted."""
    kind = draw(
        st.sampled_from(
            ["replace", "delete", "insert", "char-change", "char-insert", "char-delete"]
        )
    )
    if kind == "insert":
        at = draw(st.integers(min_value=0, max_value=len(lines)))
        return [*lines[:at], draw(_LINES), *lines[at:]]
    index = draw(st.integers(min_value=0, max_value=len(lines) - 1))
    line = lines[index]
    if kind == "replace":
        return [*lines[:index], draw(_LINES), *lines[index + 1 :]]
    if kind == "delete":
        return [*lines[:index], *lines[index + 1 :]]
    if kind == "char-insert":
        at = draw(st.integers(min_value=0, max_value=len(line)))
        edited = line[:at] + draw(_CHARS) + line[at:]
    else:
        at = draw(st.integers(min_value=0, max_value=len(line) - 1))
        tail = line[at + 1 :]
        edited = line[:at] + (draw(_CHARS) if kind == "char-change" else "") + tail
    return [*lines[:index], edited, *lines[index + 1 :]]


def mutated_headers(style: Any) -> st.SearchStrategy[str]:
    """Return the Rendered_Header of ``style`` with one edit.

    The edit replaces one line, deletes one line, inserts one generated line, or
    changes, inserts or deletes one character inside a line. A result that equals
    the header, or that holds no Header_Marker, is discarded.
    """
    rendered: str = headers.render(style)
    header_lines = rendered.removesuffix("\n").split("\n")
    return (
        _mutations(header_lines)
        .map(lambda lines: "".join(line + "\n" for line in lines))
        .filter(lambda text: text != rendered and headers.has_marker(text))
    )
