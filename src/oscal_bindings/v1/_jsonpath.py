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

"""Compiler for the JSONPath queries of the constraint manifest (RFC 9535).

The manifest holds 556 distinct query strings. This module compiles the forms
that they use and rejects every other form with `QueryError`, which names the
manifest entry and the query. It is not a general JSONPath library
(design D1, D2 of the change `evaluate-constraint-manifest`).

The supported forms:

1. The root `$`, then segments: a name selector `['x']`, an index selector
   `[0]`, a wildcard `[*]`, a filter `[?f]`, and a descendant segment
   `..['x']`.
2. In a filter `f`: `@`-queries, string literals, `==`, `&&`, `||`, `!`,
   parentheses, an existence test of a relative query (which can hold a filter),
   and `match(@['x'], 'pattern')`.

The module compiles two kinds of query, and the first segment of each is read
as the manifest uses it:

1. A root query (`RootQuery`) runs on the document, or on an array that holds
   only an element. Its first segment is an ordinary segment.
2. An array query (`ArrayQuery`) runs on an array that holds only one node: a
   target query, a key field, or a test query. Its first segment selects that
   node, as `$[0]` or `$[*]` do, or it is a filter `$[?f]` that selects the node
   when `f` holds for it. The rest of the segments start at the node.
"""

from __future__ import annotations

from typing import NamedTuple

# The kinds of a segment. `Segment.arg` holds the name, the index, or the filter.
NAME = 0
INDEX = 1
ALL = 2
FILTER = 3
DESCENDANT = 4

_HEX_DIGITS = 4
_HIGH_SURROGATES = range(0xD800, 0xDC00)
_LOW_SURROGATES = range(0xDC00, 0xE000)

_BLANK = " \t\n\r"
_DIGITS = "0123456789"


class QueryError(ValueError):
    """A query that the evaluator does not support, or that is not valid.

    Attributes:
        entry: The `id` of the manifest entry, or a label for an entry with no `id`.
        query: The query text.
    """

    def __init__(self, entry: str, query: str, reason: str) -> None:
        super().__init__(f"constraint {entry}: unsupported query {query!r}: {reason}")
        self.entry = entry
        self.query = query


class Segment(NamedTuple):
    """One segment of a query: a `kind` constant and its `arg`."""

    kind: int
    arg: str | int | Filter | None


class Or(NamedTuple):
    """A filter that holds when any item holds."""

    items: tuple[Filter, ...]


class And(NamedTuple):
    """A filter that holds when each item holds."""

    items: tuple[Filter, ...]


class Not(NamedTuple):
    """A filter that holds when its item does not hold."""

    item: Filter


class Exists(NamedTuple):
    """A test that holds when the relative query selects one node or more.

    A selected `null` counts as a node.
    """

    segments: tuple[Segment, ...]


class Equals(NamedTuple):
    """A comparison of the value at a singular path with a string.

    The comparison is false for a missing member and for a value that is not a
    string. `path` holds member names and indexes.
    """

    path: tuple[str | int, ...]
    value: str


class Matches(NamedTuple):
    """The function `match()`: the value at a singular path equals a pattern in full.

    The call is false for a missing member and for a value that is not a string.
    `pattern` is an I-Regexp (RFC 9485).
    """

    path: tuple[str | int, ...]
    pattern: str


Filter = Or | And | Not | Exists | Equals | Matches


class RootQuery(NamedTuple):
    """A query on the root: the document, or an array that holds only an element."""

    segments: tuple[Segment, ...]


class ArrayQuery(NamedTuple):
    """A query on an array that holds only one node.

    `first` is the filter of a first segment `[?f]`, or `None` for `[0]` and
    `[*]`. `segments` are the segments after the first one, from the node.
    """

    first: Filter | None
    segments: tuple[Segment, ...]


class _Parser:
    """A recursive-descent parser for one query."""

    def __init__(self, text: str, entry: str) -> None:
        self.text = text
        self.entry = entry
        self.pos = 0

    def fail(self, reason: str) -> QueryError:
        return QueryError(self.entry, self.text, f"{reason} (at offset {self.pos})")

    def peek(self) -> str:
        return self.text[self.pos : self.pos + 1]

    def blank(self) -> None:
        while self.pos < len(self.text) and self.text[self.pos] in _BLANK:
            self.pos += 1

    def take(self, token: str) -> bool:
        if self.text.startswith(token, self.pos):
            self.pos += len(token)
            return True
        return False

    def expect(self, token: str) -> None:
        if not self.take(token):
            raise self.fail(f"expected {token!r}")

    # --- segments ---

    def segments(self) -> list[Segment]:
        """Read segments to the end of the query, or to a `]`, `)`, `,` or blank."""
        found: list[Segment] = []
        while True:
            if self.take(".."):
                if self.peek() != "[":
                    raise self.fail("a descendant segment needs a bracket")
                self.pos += 1
                self.blank()
                if self.peek() not in ("'", '"'):
                    raise self.fail("a descendant segment takes a name selector only")
                name = self.string()
                self.blank()
                self.expect("]")
                found.append(Segment(DESCENDANT, name))
            elif self.peek() == "[":
                self.pos += 1
                self.blank()
                found.append(self.selector())
                self.blank()
                self.expect("]")
            else:
                return found

    def selector(self) -> Segment:
        char = self.peek()
        if char in ("'", '"'):
            name = self.string()
            self.blank()
            if self.peek() == ",":
                raise self.fail("a list of selectors is not supported")
            return Segment(NAME, name)
        if char == "*":
            self.pos += 1
            return Segment(ALL, None)
        if char == "?":
            self.pos += 1
            return Segment(FILTER, self.logical_or())
        if char in _DIGITS:
            return Segment(INDEX, self.index())
        raise self.fail("a negative index, a slice, or an unknown selector")

    def index(self) -> int:
        start = self.pos
        while self.peek() and self.peek() in _DIGITS:
            self.pos += 1
        digits = self.text[start : self.pos]
        if len(digits) > 1 and digits[0] == "0":
            raise self.fail("an index with a leading zero")
        self.blank()
        if self.peek() in (":", ","):
            raise self.fail("a slice or a list of selectors is not supported")
        return int(digits)

    def string(self) -> str:
        """Read a quoted string literal and decode its escapes (RFC 9535, 2.3.1.1)."""
        quote = self.text[self.pos]
        self.pos += 1
        out: list[str] = []
        text = self.text
        while True:
            if self.pos >= len(text):
                raise self.fail("an unterminated string")
            char = text[self.pos]
            self.pos += 1
            if char == quote:
                return "".join(out)
            if char < " ":
                raise self.fail("a control character in a string")
            if char != "\\":
                out.append(char)
                continue
            out.append(self.escape(quote))

    def escape(self, quote: str) -> str:
        char = self.text[self.pos : self.pos + 1]
        self.pos += 1
        simple = {
            "b": "\b",
            "f": "\f",
            "n": "\n",
            "r": "\r",
            "t": "\t",
            "/": "/",
            "\\": "\\",
        }
        if char in simple:
            return simple[char]
        if char == quote:
            return quote
        if char == "u":
            return self.unicode()
        raise self.fail("an unknown escape in a string")

    def hex4(self) -> int:
        digits = self.text[self.pos : self.pos + _HEX_DIGITS]
        if len(digits) != _HEX_DIGITS or any(
            c not in "0123456789abcdefABCDEF" for c in digits
        ):
            raise self.fail("an escape \\u without four hexadecimal digits")
        self.pos += _HEX_DIGITS
        return int(digits, 16)

    def unicode(self) -> str:
        code = self.hex4()
        if code in _LOW_SURROGATES:
            raise self.fail("a low surrogate with no high surrogate")
        if code in _HIGH_SURROGATES:
            if not self.take("\\u"):
                raise self.fail("a high surrogate with no low surrogate")
            low = self.hex4()
            if low not in _LOW_SURROGATES:
                raise self.fail("a high surrogate with no low surrogate")
            code = 0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00)
        return chr(code)

    # --- filters ---

    def logical_or(self) -> Filter:
        items = [self.logical_and()]
        self.blank()
        while self.take("||"):
            items.append(self.logical_and())
            self.blank()
        return items[0] if len(items) == 1 else Or(tuple(items))

    def logical_and(self) -> Filter:
        items = [self.basic()]
        self.blank()
        while self.take("&&"):
            items.append(self.basic())
            self.blank()
        return items[0] if len(items) == 1 else And(tuple(items))

    def basic(self) -> Filter:
        self.blank()
        negations = 0
        while self.peek() == "!":
            if self.text.startswith("!=", self.pos):
                raise self.fail("the operator != is not supported")
            self.pos += 1
            negations += 1
            self.blank()
        node = self.operand()
        for _ in range(negations):
            node = Not(node)
        return node

    def operand(self) -> Filter:
        if self.take("("):
            inner = self.logical_or()
            self.blank()
            self.expect(")")
            return inner
        if self.take("match("):
            return self.match_call()
        if self.peek() == "@":
            return self.relative()
        if self.peek().isalpha():
            raise self.fail("a function other than match() is not supported")
        raise self.fail("a filter operand that is not a relative query or match()")

    def relative(self) -> Filter:
        self.pos += 1  # the "@"
        segments = tuple(self.segments())
        self.blank()
        if self.take("=="):
            self.blank()
            if self.peek() not in ("'", '"'):
                raise self.fail(
                    "a comparison with a value that is not a string literal"
                )
            literal = self.string()
            return Equals(self.singular(segments), literal)
        if self.peek() in ("<", ">", "!", "="):
            raise self.fail("a comparison operator other than ==")
        return Exists(segments)

    def singular(self, segments: tuple[Segment, ...]) -> tuple[str | int, ...]:
        """Return the path of a singular query: member names and indexes only."""
        path: list[str | int] = []
        for kind, arg in segments:
            if kind not in (NAME, INDEX) or not isinstance(arg, (str, int)):
                raise self.fail(
                    "a query that is not singular where one value is needed"
                )
            path.append(arg)
        return tuple(path)

    def match_call(self) -> Filter:
        self.blank()
        if self.peek() != "@":
            raise self.fail("match() takes a relative query as its first argument")
        self.pos += 1
        path = self.singular(tuple(self.segments()))
        self.blank()
        self.expect(",")
        self.blank()
        if self.peek() not in ("'", '"'):
            raise self.fail("match() takes a string literal as its second argument")
        pattern = self.string()
        self.blank()
        self.expect(")")
        return Matches(path, pattern)

    # --- queries ---

    def root(self) -> tuple[Segment, ...]:
        self.expect("$")
        segments = self.segments()
        if self.pos != len(self.text):
            raise self.fail("unexpected text")
        return tuple(segments)


def compile_root_query(text: str, entry: str) -> RootQuery:
    """Compile a query that runs on the document or on an array that holds an element.

    Raises:
        QueryError: The query uses a form that the compiler does not support.
    """
    return RootQuery(_Parser(text, entry).root())


def compile_array_query(text: str, entry: str) -> ArrayQuery:
    """Compile a query that runs on an array that holds only one node.

    The first segment must be `[0]`, `[*]`, or a filter `[?f]` (design D2).

    Raises:
        QueryError: The query uses a form that the compiler does not support, or
            its first segment is another segment.
    """
    segments = _Parser(text, entry).root()
    if not segments:
        raise QueryError(entry, text, "the query selects the array, not its node")
    kind, arg = segments[0]
    if kind == FILTER and not isinstance(arg, (str, int)) and arg is not None:
        return ArrayQuery(arg, segments[1:])
    if kind == ALL or (kind == INDEX and arg == 0):
        return ArrayQuery(None, segments[1:])
    raise QueryError(
        entry,
        text,
        "the first segment must be [0], [*], or a filter, to select the node",
    )
