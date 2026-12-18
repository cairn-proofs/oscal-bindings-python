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

"""Evaluator of the constraint manifest of the pinned spec artifact (CNS-006 to 026).

The manifest (`constraints.json`, shipped in this package) lists the rules of the
OSCAL Metaschema that the JSON Schema cannot state. This module compiles the
manifest once and evaluates it on a decoded JSON document, or on an element. It
reads no other source of constraints. It follows the design of the change
`evaluate-constraint-manifest`:

1. One walk of the input numbers each node in document order, and it records the
   parent, the key, and the end of the subtree of each node, and the numbers of
   the values of each member name (D4). A descendant segment `..['x']` then finds
   the values with the name `x` inside a subtree by binary search.
2. A location is a tuple of member names and indexes. Python orders two such
   tuples as CNS-026 does (D3).
3. Each kind of entry follows its requirement. An entry that is not `reportable`
   gives no failure, and its entry still joins the applicable set of an
   `allowed-values` node (D5).
4. A pattern runs in the Rust `regex` engine of pydantic-core, as a full match
   (D6).

`check_document` and `check_element` are the entry points. Both return the
failures, ordered by location and then by the position of the entry in the
manifest.
"""

from __future__ import annotations

import bisect
import functools
import importlib.resources
import itertools
import json
from typing import TYPE_CHECKING, Any, NamedTuple, cast

from pydantic_core import SchemaValidator, ValidationError, core_schema

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

from oscal_bindings.v1._jsonpath import (
    ALL,
    DESCENDANT,
    FILTER,
    INDEX,
    NAME,
    And,
    ArrayQuery,
    Equals,
    Exists,
    Filter,
    Not,
    Or,
    RootQuery,
    Segment,
    compile_array_query,
    compile_root_query,
)

#: The member `format` of the manifest that this module reads.
MANIFEST_FORMAT = 1

#: The kinds of entry, in the order that `Run.run` evaluates them.
KINDS = (
    "allowed-values",
    "matches",
    "has-cardinality",
    "is-unique",
    "expect",
    "index",
    "index-has-key",
)

#: The kinds that an element does not take (CNS-018).
_DOCUMENT_ONLY = frozenset({"index", "index-has-key"})

_MISSING: Any = object()
#: The types of a node that has members. A tuple is faster than `dict | list`.
_CONTAINERS = (dict, list)
_PAIR = 2


class ManifestError(ValueError):
    """The manifest has a format or a kind that this module does not read."""


class Failure(NamedTuple):
    """One constraint failure.

    Attributes:
        id: The `id` of the manifest entry that fails.
        location: The location of the failing node (of the context node for a
            `has-cardinality` entry): member names and indexes after the root.
        value: The value of that node.
        kind: The kind of the entry.
    """

    id: str
    location: tuple[str | int, ...]
    value: Any
    kind: str


class KeyField(NamedTuple):
    """A key field of an `is-unique`, `index`, or `index-has-key` entry."""

    targets: tuple[ArrayQuery, ...]
    prefix: str | None


class Remote(NamedTuple):
    """The queries of an `index` entry that reads another document (CNS-027).

    `links` selects the document links of the entry. `targets` selects the
    target nodes of a resolved target, on an array that holds only the value of
    its root key.
    """

    links: tuple[ArrayQuery, ...]
    targets: tuple[ArrayQuery, ...]


class Entry(NamedTuple):
    """One compiled manifest entry. `position` is its index in the manifest."""

    position: int
    id: str | None
    kind: str
    reportable: bool
    document_context: tuple[RootQuery, ...]
    element_context: dict[str, tuple[RootQuery, ...]]
    targets: tuple[ArrayQuery, ...]
    values: frozenset[str]
    allow_other: bool
    pattern: str | None
    minimum: int | None
    maximum: int | None
    key_fields: tuple[KeyField, ...]
    index_name: str | None
    partial: bool
    remote: Remote | None
    test: ArrayQuery | None


class Manifest(NamedTuple):
    """The compiled manifest."""

    entries: tuple[Entry, ...]
    by_kind: dict[str, tuple[Entry, ...]]
    #: The names of the indexes that an `index` entry states as partial.
    partial_names: frozenset[str]
    #: The element types that at least one entry has element context queries for.
    element_types: frozenset[str]
    #: The names of the descendant segments `..['x']` of all queries: the tree
    #: records the nodes of these names only.
    descendant_names: frozenset[str]


# --- Loading ---


def compile_manifest(raw: dict[str, Any]) -> Manifest:
    """Compile a decoded manifest.

    Raises:
        ManifestError: The `format` is not 1, or an entry has an unknown kind.
        QueryError: A query uses a form that the compiler does not support. The
            error names the entry `id` and the query. No query is skipped.
    """
    if raw.get("format") != MANIFEST_FORMAT:
        msg = f"unsupported constraint manifest format: {raw.get('format')!r}"
        raise ManifestError(msg)
    roots: dict[tuple[str, str], RootQuery] = {}
    arrays: dict[tuple[str, str], ArrayQuery] = {}
    entries = []
    for position, item in enumerate(raw["entries"]):
        label = item.get("id") or f"(entry {position}, no id)"
        if item["kind"] not in KINDS:
            msg = f"constraint {label}: unknown kind {item['kind']!r}"
            raise ManifestError(msg)

        def root(text: str, label: str = label) -> RootQuery:
            return roots.setdefault((label, text), compile_root_query(text, label))

        def array(text: str, label: str = label) -> ArrayQuery:
            return arrays.setdefault((label, text), compile_array_query(text, label))

        context = item["context"]
        test = item.get("test")
        partial = bool(item.get("partial", False))
        remote_value = item.get("remote")
        if item["kind"] != "index":
            if remote_value is not None:
                msg = f"constraint {label}: remote is only valid on an index entry"
                raise ManifestError(msg)
        elif partial != (remote_value is not None):
            if partial:
                msg = f"constraint {label}: a partial index entry has no remote"
            else:
                msg = f"constraint {label}: an index entry with remote is not partial"
            raise ManifestError(msg)
        remote = (
            Remote(
                tuple(array(q) for q in remote_value["link"]),
                tuple(array(q) for q in remote_value["target"]),
            )
            if remote_value is not None
            else None
        )
        entries.append(
            Entry(
                position=position,
                id=item.get("id"),
                kind=item["kind"],
                reportable=bool(item.get("reportable", True)),
                document_context=tuple(root(q) for q in context["document"]),
                element_context={
                    name: tuple(root(q) for q in queries)
                    for name, queries in context["elements"].items()
                },
                targets=tuple(array(q) for q in item["target"]),
                values=frozenset(item.get("values", ())),
                allow_other=bool(item.get("allow-other", False)),
                pattern=item.get("pattern"),
                minimum=item.get("min-occurs"),
                maximum=item.get("max-occurs"),
                key_fields=tuple(
                    KeyField(
                        tuple(array(q) for q in field["target"]), field.get("prefix")
                    )
                    for field in item.get("key-fields", ())
                ),
                index_name=item.get("index-name"),
                partial=partial,
                remote=remote,
                test=array(test) if test is not None else None,
            )
        )
    by_kind = {kind: tuple(e for e in entries if e.kind == kind) for kind in KINDS}
    return Manifest(
        entries=tuple(entries),
        by_kind=by_kind,
        partial_names=frozenset(
            e.index_name for e in by_kind["index"] if e.partial and e.index_name
        ),
        element_types=frozenset(name for e in entries for name in e.element_context),
        descendant_names=frozenset(
            str(segment.arg)
            for query in _segment_holders(entries)
            for segment in query
            if segment.kind == DESCENDANT
        ),
    )


def _segment_holders(entries: list[Entry]) -> Iterator[tuple[Segment, ...]]:
    """Yield the segments of each query of the tree, for the entries."""
    for entry in entries:
        for root in entry.document_context:
            yield root.segments
        for roots in entry.element_context.values():
            for root in roots:
                yield root.segments
        queries = list(entry.targets)
        for field in entry.key_fields:
            queries.extend(field.targets)
        if entry.remote is not None:
            queries.extend(entry.remote.links)
            queries.extend(entry.remote.targets)
        if entry.test is not None:
            queries.append(entry.test)
        for query in queries:
            yield query.segments


@functools.cache
def load_manifest() -> Manifest:
    """Read, check, and compile the shipped manifest once for the process.

    The data is the file `constraints.json` of this package, read with
    `importlib.resources`: it needs no spec artifact and no network.
    """
    resource = importlib.resources.files("oscal_bindings.v1") / "constraints.json"
    return compile_manifest(json.loads(resource.read_bytes()))


# --- Patterns (D6) ---


def to_rust_pattern(pattern: str) -> str:
    """Rewrite an I-Regexp (RFC 9485) for the Rust `regex` engine, as a full match.

    1. An unescaped `.` outside a character class becomes `[^\\n\\r]`, because
       I-Regexp excludes the two line breaks and the Rust `.` excludes only `\\n`.
    2. An unescaped `$` outside a class becomes `\\$`: it is a normal character in
       I-Regexp and an anchor in Rust.
    3. Inside a class, `&` and `~` get a backslash, so that no run of them is a
       set operation of Rust.
    4. The result is wrapped in `\\A(?:...)\\z`, because pydantic-core searches
       for the pattern, and RFC 9535 `match()` and CNS-010 need a full match.
    """
    out: list[str] = []
    in_class = False
    i = 0
    while i < len(pattern):
        char = pattern[i]
        if char == "\\":
            out.append(pattern[i : i + 2])
            i += 2
            continue
        if in_class:
            if char == "]":
                in_class = False
                out.append(char)
            elif char in "&~":
                out.append("\\" + char)
            else:
                out.append(char)
        elif char == "[":
            in_class = True
            out.append(char)
            if pattern[i + 1 : i + 2] == "^":
                out.append("^")
                i += 1
        elif char == ".":
            out.append("[^\\n\\r]")
        elif char == "$":
            out.append("\\$")
        else:
            out.append(char)
        i += 1
    return "\\A(?:" + "".join(out) + ")\\z"


@functools.cache
def _validator(pattern: str) -> SchemaValidator:
    """Build the validator of one pattern: the Rust engine of pydantic-core."""
    return SchemaValidator(core_schema.str_schema(pattern=to_rust_pattern(pattern)))


def full_match(pattern: str, value: str) -> bool:
    """Tell whether the I-Regexp ``pattern`` matches all of ``value``."""
    try:
        _validator(pattern).validate_python(value)
    except ValidationError:
        return False
    return True


# --- The numbers of a JSON document that exceed the integer digit limit ---


class BigInt:
    """A JSON integer that `int` cannot build under `sys.set_int_max_str_digits`.

    It keeps the digit text. `json_load` builds it, so a digit limit of the
    application cannot turn a valid input into an exception.
    """

    __slots__ = ("text",)

    def __init__(self, text: str) -> None:
        self.text = text

    def __eq__(self, other: object) -> bool:
        return isinstance(other, BigInt) and other.text == self.text

    def __hash__(self) -> int:
        return hash(("BigInt", self.text))

    def __repr__(self) -> str:
        return self.text


def _parse_int(text: str) -> int | BigInt:
    try:
        return int(text)
    except ValueError:
        return BigInt(text)


def json_load(data: str | bytes) -> Any:
    """Decode JSON text, with an integer hook that never raises."""
    return json.loads(
        data.decode("utf-8") if isinstance(data, bytes) else data,
        parse_int=_parse_int,
    )


# --- Evaluation of a filter on a value ---


def _walk_path(value: Any, path: tuple[str | int, ...]) -> Any:
    """Follow member names and indexes from ``value``, or give `_MISSING`."""
    for step in path:
        if step.__class__ is str:
            if not isinstance(value, dict) or step not in value:
                return _MISSING
        elif not isinstance(value, list) or cast("int", step) >= len(value):
            return _MISSING
        value = value[step]
    return value


def _holds(test: Filter, value: Any) -> bool:
    """Tell whether the filter holds, with ``value`` as `@`."""
    if isinstance(test, Equals):
        found = _walk_path(value, test.path)
        return isinstance(found, str) and found == test.value
    if isinstance(test, And):
        return all(_holds(item, value) for item in test.items)
    if isinstance(test, Or):
        return any(_holds(item, value) for item in test.items)
    if isinstance(test, Not):
        return not _holds(test.item, value)
    if isinstance(test, Exists):
        return bool(_select_values([value], test.segments))
    found = _walk_path(value, test.path)
    return isinstance(found, str) and full_match(test.pattern, found)


def _compile_filter(test: Filter) -> Callable[[Any], bool]:
    """Build a function that tells whether ``test`` holds for one value.

    It answers as `_holds` does. The common forms of the manifest, a member name
    that exists or that equals a string, skip the generic walk.
    """
    if isinstance(test, Not):
        item = _compile_filter(test.item)
        return lambda value: not item(value)
    if isinstance(test, And | Or):
        return _compile_combination(test)
    return _compile_leaf(test)


def _compile_leaf(test: Filter) -> Callable[[Any], bool]:
    """Build the function of an `Equals` or `Exists` test, or of another leaf."""
    if (
        isinstance(test, Equals)
        and len(test.path) == 1
        and test.path[0].__class__ is str
    ):
        key, expected = test.path[0], test.value

        def equals(value: Any) -> bool:
            return isinstance(value, dict) and value.get(key) == expected

        return equals
    if (
        isinstance(test, Exists)
        and len(test.segments) == 1
        and test.segments[0].kind == NAME
    ):
        name = test.segments[0].arg

        def exists(value: Any) -> bool:
            return isinstance(value, dict) and name in value

        return exists
    return lambda value: _holds(test, value)


def _compile_combination(test: And | Or) -> Callable[[Any], bool]:
    """Build the function of an `And` or an `Or`: the items run in order."""
    items = tuple(_compile_filter(item) for item in test.items)
    if isinstance(test, And):
        if len(items) == _PAIR:
            first, second = items
            return lambda value: first(value) and second(value)
        return lambda value: all(item(value) for item in items)
    if len(items) == _PAIR:
        first, second = items
        return lambda value: first(value) or second(value)
    return lambda value: any(item(value) for item in items)


def _children_values(value: Any) -> list[Any]:
    if isinstance(value, dict):
        return list(value.values())
    if isinstance(value, list):
        return value
    return []


def _descendant_values(current: list[Any], name: str) -> list[Any]:
    """Select the member ``name`` of each value and of each value below it."""
    out: list[Any] = []
    for value in current:
        stack = [value]
        while stack:
            node = stack.pop()
            if isinstance(node, dict):
                if name in node:
                    out.append(node[name])
                stack.extend(node.values())
            elif isinstance(node, list):
                stack.extend(node)
    return out


def _select_values(current: list[Any], segments: tuple[Segment, ...]) -> list[Any]:
    """Select values (not nodes) from ``current``, for a filter or a test query."""
    for kind, arg in segments:
        if kind == NAME:
            out = [v[arg] for v in current if isinstance(v, dict) and arg in v]
        elif kind == INDEX:
            index = cast("int", arg)
            out = [v[index] for v in current if isinstance(v, list) and index < len(v)]
        elif kind == ALL:
            out = [c for v in current for c in _children_values(v)]
        elif kind == FILTER:
            test = cast("Filter", arg)
            out = [c for v in current for c in _children_values(v) if _holds(test, c)]
        else:  # DESCENDANT
            out = _descendant_values(current, cast("str", arg))
        if not out:
            return out
        current = out
    return current


# --- The numbered tree of one input (D4) ---


class _Tree:
    """The nodes of one input, numbered in document order."""

    __slots__ = ("_parents", "_predicates", "by_name", "ends", "keys", "values")

    def __init__(self, root: Any, names: frozenset[str] | None = None) -> None:
        """Number the nodes of ``root``.

        ``names`` are the member names that a descendant segment looks for. The
        walk lists the nodes of these names only. ``None`` lists every name.
        """
        self._predicates: dict[int, Callable[[Any], bool]] = {}
        self._parents: list[int] | None = None
        values: list[Any] = []
        keys: list[str | int | None] = []
        ends: list[int] = []
        by_name: dict[str, list[int]] = {name: [] for name in names or ()}
        add_value, add_key, add_end = values.append, keys.append, ends.append
        # One loop with an explicit stack of the open containers, so that the
        # depth of the input does not use the Python stack. The end of a
        # container is known when its members are done.
        open_members: list[Iterator[tuple[str | int | None, Any]]] = []
        open_parents: list[int] = []
        members: Iterator[tuple[str | int | None, Any]] = iter(((None, root),))
        parent = -1
        while True:
            for key, value in members:
                number = len(values)
                add_value(value)
                add_key(key)
                if key in by_name:
                    by_name[key].append(number)  # type: ignore[index]
                if isinstance(value, _CONTAINERS):
                    add_end(0)
                    open_members.append(members)
                    open_parents.append(parent)
                    members = iter(
                        value.items() if isinstance(value, dict) else enumerate(value)
                    )
                    parent = number
                    break
                add_end(number + 1)
            else:
                if parent >= 0:
                    ends[parent] = len(values)
                if not open_members:
                    break
                members = open_members.pop()
                parent = open_parents.pop()
        if names is None:
            for number, key in enumerate(keys):
                if key.__class__ is str:
                    by_name.setdefault(key, []).append(number)  # type: ignore[arg-type]
        self.values = values
        self.keys = keys
        self.ends = ends
        self.by_name = by_name

    def parents(self) -> list[int]:
        """Give the parent of each node, built one time. Only a failure needs it."""
        found = self._parents
        if found is None:
            ends = self.ends
            found = [-1] * len(ends)
            open_nodes = [0]  # the root ends after every other node
            for node in range(1, len(ends)):
                while ends[open_nodes[-1]] <= node:
                    open_nodes.pop()
                found[node] = open_nodes[-1]
                if ends[node] > node + 1:
                    open_nodes.append(node)
            self._parents = found
        return found

    def location(self, node: int) -> tuple[str | int, ...]:
        """Return the location of ``node``: the keys from the root, without the root."""
        parts: list[str | int] = []
        parents, keys = self.parents(), self.keys
        while node > 0:
            parts.append(keys[node])  # type: ignore[arg-type]
            node = parents[node]
        parts.reverse()
        return tuple(parts)

    def _predicate(self, test: Filter) -> Callable[[Any], bool]:
        """Give the compiled form of ``test``, built one time for each run."""
        found = self._predicates.get(id(test))
        if found is None:
            found = self._predicates[id(test)] = _compile_filter(test)
        return found

    def _children(self, nodes: list[int]) -> list[int]:
        """Give the children of each node."""
        ends = self.ends
        out = []
        for n in nodes:
            child, end = n + 1, ends[n]
            while child < end:
                out.append(child)
                child = ends[child]
        return out

    def _named(self, nodes: list[int], name: str) -> list[int]:
        values, keys, ends = self.values, self.keys, self.ends
        out = []
        for n in nodes:
            if isinstance(values[n], dict) and name in values[n]:
                child = n + 1
                while keys[child] != name:
                    child = ends[child]
                out.append(child)
        return out

    def _indexed(self, nodes: list[int], index: int) -> list[int]:
        values, ends = self.values, self.ends
        out = []
        for n in nodes:
            if isinstance(values[n], list) and index < len(values[n]):
                child = n + 1
                for _ in range(index):
                    child = ends[child]
                out.append(child)
        return out

    def _descendants(self, nodes: list[int], name: str) -> list[int]:
        names = self.by_name.get(name)
        if not names:
            return []
        out: list[int] = []
        for n in nodes:
            low = bisect.bisect_right(names, n)
            high = bisect.bisect_left(names, self.ends[n], low)
            out.extend(names[low:high])
        # Nested nodes select a value more than once.
        return list(dict.fromkeys(out)) if len(nodes) > 1 else out

    def select(self, nodes: list[int], segments: tuple[Segment, ...]) -> list[int]:
        """Select nodes from ``nodes`` with ``segments``. Each node comes once."""
        for kind, arg in segments:
            if kind == NAME:
                nodes = self._named(nodes, cast("str", arg))
            elif kind == INDEX:
                nodes = self._indexed(nodes, cast("int", arg))
            elif kind == ALL:
                nodes = self._children(nodes)
            elif kind == FILTER:
                holds = self._predicate(cast("Filter", arg))
                values, ends = self.values, self.ends
                found = []
                for n in nodes:
                    child, end = n + 1, ends[n]
                    while child < end:
                        if holds(values[child]):
                            found.append(child)
                        child = ends[child]
                nodes = found
            else:  # DESCENDANT
                nodes = self._descendants(nodes, cast("str", arg))
            if not nodes:
                return nodes
        return nodes

    def select_batch(self, query: ArrayQuery, nodes: list[int]) -> list[int]:
        """Run an array query on the array of each node, and join the results.

        It gives the nodes that `select_array` gives for each node, one node
        after another, and does the work for all of them in one pass.
        """
        if query.first is not None:
            holds = self._predicate(query.first)
            values = self.values
            nodes = [n for n in nodes if holds(values[n])]
        if not query.segments:
            return nodes
        return self.select(nodes, query.segments)

    def select_array(self, query: ArrayQuery, node: int) -> list[int]:
        """Run an array query on an array that holds only ``node``."""
        if query.first is not None and not self._predicate(query.first)(
            self.values[node]
        ):
            return []
        if not query.segments:
            return [node]
        return self.select([node], query.segments)


# --- Keys ---


def _normalize(value: Any) -> Any:
    """Give a hashable key part that tells the JSON types apart (D5.3).

    A string stays as it is. Another scalar keeps its type, so `1`, `1.0`, and
    `true` are three values. `None` is a null.
    """
    if value is None or value.__class__ is str or isinstance(value, str):
        return value
    if isinstance(value, _CONTAINERS):
        return (dict, json.dumps(value, sort_keys=True, default=repr))
    return (value.__class__, value)


class _Index:
    """The index of one name: its keys and the nodes that hold each key (CNS-014)."""

    __slots__ = ("groups", "keys", "owners")

    def __init__(self) -> None:
        self.groups: dict[tuple[Any, ...], list[int]] = {}
        self.owners: dict[int, Entry] = {}
        self.keys: set[tuple[Any, ...]] = set()


# --- One evaluation ---


class _Run:
    """The evaluation of the manifest on one input."""

    def __init__(
        self,
        root: Any,
        element_type: str | None,
        manifest: Manifest,
        include_unreportable: bool = False,
    ) -> None:
        self.tree = _Tree(root, manifest.descendant_names)
        self.element_type = element_type
        self.manifest = manifest
        self.include_unreportable = include_unreportable
        self.found: list[tuple[Entry, int]] = []
        self.seen: set[tuple[int, int, Any]] = set()
        self._roots: dict[RootQuery, list[int]] = {}
        self._nodes: dict[int, list[int]] = {}
        self._indexes: dict[str, _Index] = {}
        self._locations: dict[int, tuple[str | int, ...]] = {}
        self._paths: dict[int, tuple[str, ...] | None] = {}

    # Context and targets (CNS-006, CNS-007)

    def active(self, entry: Entry) -> bool:
        """Tell whether the entry applies: an element needs queries for its type."""
        if self.element_type is None:
            return True
        return (
            entry.kind not in _DOCUMENT_ONLY
            and self.element_type in entry.element_context
        )

    def contexts(self, entry: Entry) -> list[int]:
        queries = (
            entry.document_context
            if self.element_type is None
            else entry.element_context.get(self.element_type, ())
        )
        selected = []
        for query in queries:
            nodes = self._roots.get(query)
            if nodes is None:
                nodes = self._roots[query] = self.tree.select([0], query.segments)
            selected.append(nodes)
        if len(selected) == 1:
            return selected[0]
        return list(dict.fromkeys(itertools.chain.from_iterable(selected)))

    def targets(self, entry: Entry, context: int) -> list[int]:
        found = [self.tree.select_array(q, context) for q in entry.targets]
        if len(found) == 1:
            return found[0]
        return list(dict.fromkeys(itertools.chain.from_iterable(found)))

    def entry_nodes(self, entry: Entry) -> list[int]:
        """The target nodes of all context nodes of the entry, each node once."""
        nodes = self._nodes.get(entry.position)
        if nodes is None:
            contexts = self.contexts(entry)
            found = [self.tree.select_batch(q, contexts) for q in entry.targets]
            if len(found) == 1:
                nodes = found[0]
            else:
                nodes = list(dict.fromkeys(itertools.chain.from_iterable(found)))
            self._nodes[entry.position] = nodes
        return nodes

    def fail(self, entry: Entry, node: int, extra: Any = None) -> None:
        """Record a failure. An entry gives one for a location and a key (CNS-017)."""
        mark = (entry.position, node, extra)
        if (entry.reportable or self.include_unreportable) and mark not in self.seen:
            self.seen.add(mark)
            self.found.append((entry, node))

    def location(self, node: int) -> tuple[str | int, ...]:
        found = self._locations.get(node)
        if found is None:
            found = self._locations[node] = self.tree.location(node)
        return found

    def ordered(self, nodes: list[int]) -> list[int]:
        """Sort nodes by location (CNS-026)."""
        return sorted(nodes, key=self.location)

    # Keys (CNS-012)

    def _simple_path(self, field: KeyField) -> tuple[str, ...] | None:
        """Give the member names of a key field that is one chain of names, or None."""
        found = self._paths.get(id(field), _MISSING)
        if found is _MISSING:
            found = None
            if len(field.targets) == 1:
                query = field.targets[0]
                if query.first is None and all(
                    segment.kind == NAME for segment in query.segments
                ):
                    found = tuple(str(segment.arg) for segment in query.segments)
            self._paths[id(field)] = found
        return cast("tuple[str, ...] | None", found)

    def keys(self, entry: Entry, node: int) -> list[tuple[Any, ...]]:
        """The keys of a target node. A field with several values gives several keys."""
        fields = entry.key_fields
        if len(fields) == 1:
            return [(v,) for v in self._field_keys(fields[0], node) if v is not None]
        keys = itertools.product(*(self._field_keys(f, node) for f in fields))
        return [key for key in keys if any(part is not None for part in key)]

    def _field_keys(self, field: KeyField, node: int) -> list[Any]:
        """The normalized values of one key field of a node, or `[None]` for none."""
        path = self._simple_path(field)
        if path is not None:
            # One chain of member names: it selects at most one value.
            found = _walk_path(self.tree.values[node], path)
            values = [] if found is _MISSING else [found]
        else:
            selected: dict[int, None] = {}
            for query in field.targets:
                selected.update(dict.fromkeys(self.tree.select_array(query, node)))
            values = [self.tree.values[n] for n in selected]
        prefix = field.prefix
        if prefix is not None:
            values = [
                v[len(prefix) :]
                if isinstance(v, str) and v.startswith(prefix)
                else None
                for v in values
            ]
        return [_normalize(v) for v in values] or [None]

    # The kinds

    def run(self) -> list[tuple[Entry, int]]:
        by_kind = self.manifest.by_kind
        self.allowed_values([e for e in by_kind["allowed-values"] if self.active(e)])
        for entry in by_kind["matches"]:
            if entry.reportable and self.active(entry):
                self.matches(entry)
        for entry in by_kind["has-cardinality"]:
            if entry.reportable and self.active(entry):
                self.cardinality(entry)
        for entry in by_kind["is-unique"]:
            if entry.reportable and self.active(entry):
                self.unique(entry)
        for entry in by_kind["expect"]:
            if entry.reportable and self.active(entry):
                self.expect(entry)
        if self.element_type is None:
            for name in dict.fromkeys(e.index_name for e in by_kind["index"]):
                self.index_failures(self.index(str(name)))
            for entry in by_kind["index-has-key"]:
                if entry.reportable and str(entry.index_name) not in (
                    self.manifest.partial_names
                ):
                    self.has_key(entry)
        return self.found

    def allowed_values(self, entries: list[Entry]) -> None:
        """CNS-008, CNS-025: a node fails when no entry of its set lists the value."""
        values = self.tree.values
        suspects: set[int] = set()
        for entry in entries:
            if entry.allow_other:
                continue
            for node in self.entry_nodes(entry):
                value = values[node]
                if isinstance(value, str) and value not in entry.values:
                    suspects.add(node)
        if not suspects:
            return
        applicable: dict[int, list[Entry]] = {}
        for entry in entries:
            for node in self.entry_nodes(entry):
                if node in suspects:
                    applicable.setdefault(node, []).append(entry)
        for node in sorted(suspects):
            entries_of_node = applicable[node]
            if any(values[node] in e.values for e in entries_of_node):
                continue
            for entry in entries_of_node:
                if not entry.allow_other:
                    self.fail(entry, node)

    def matches(self, entry: Entry) -> None:
        """CNS-010: each target node holds a string that the pattern matches in full."""
        values = self.tree.values
        pattern = str(entry.pattern)
        for node in self.entry_nodes(entry):
            value = values[node]
            if not (isinstance(value, str) and full_match(pattern, value)):
                self.fail(entry, node)

    def cardinality(self, entry: Entry) -> None:
        """CNS-011: a context node fails when its count is out of bounds."""
        for context in self.contexts(entry):
            count = len(self.targets(entry, context))
            if (entry.minimum is not None and count < entry.minimum) or (
                entry.maximum is not None and count > entry.maximum
            ):
                self.fail(entry, context)

    def unique(self, entry: Entry) -> None:
        """CNS-013: in one context node, each node after the first of a key fails."""
        for context in self.contexts(entry):
            groups: dict[tuple[Any, ...], list[int]] = {}
            for node in self.targets(entry, context):
                for key in self.keys(entry, node):
                    groups.setdefault(key, []).append(node)
            for nodes in groups.values():
                if len(nodes) > 1:
                    for node in self.ordered(nodes)[1:]:
                        self.fail(entry, node)

    def expect(self, entry: Entry) -> None:
        """CNS-016: a target node fails when its test query selects no node."""
        test = entry.test
        if test is None:
            return
        for node in self.entry_nodes(entry):
            if not self.tree.select_array(test, node):
                self.fail(entry, node)

    def index(self, name: str) -> _Index:
        """CNS-014: the keys of the `index` entries with the name, over the document."""
        found = self._indexes.get(name)
        if found is None:
            found = self._indexes[name] = _Index()
            for entry in self.manifest.by_kind["index"]:
                if entry.index_name != name:
                    continue
                for node in self.entry_nodes(entry):
                    if node in found.owners:
                        continue
                    found.owners[node] = entry
                    for key in self.keys(entry, node):
                        found.groups.setdefault(key, []).append(node)
                        found.keys.add(key)
        return found

    def index_failures(self, index: _Index) -> None:
        """The nodes with one key are in location order. Each after the first fails."""
        for nodes in index.groups.values():
            if len(nodes) > 1:
                for node in self.ordered(nodes)[1:]:
                    self.fail(index.owners[node], node)

    def has_key(self, entry: Entry) -> None:
        """CNS-015: a key that is not in the index gives one failure."""
        known = self.index(str(entry.index_name)).keys
        for node in self.entry_nodes(entry):
            for key in self.keys(entry, node):
                if key not in known:
                    self.fail(entry, node, key)


# --- The entry points ---


def _result(
    run: _Run,
    found: list[tuple[Entry, int]],
    prefix: tuple[str | int, ...] = (),
    skip: int = 0,
) -> list[Failure]:
    """Order the failures by location, then by entry, and give them as `Failure`.

    ``found`` holds the ``(entry, node)`` pairs of one evaluation, in the order
    that the evaluation recorded them. The location of a failure is ``prefix``
    followed by the location in the run without its first ``skip`` segments.
    """
    ordered = sorted(
        ((run.location(node), entry, node) for entry, node in found),
        key=lambda item: (item[0], item[1].position),
    )
    values = run.tree.values
    return [
        Failure(str(entry.id), prefix + location[skip:], values[node], entry.kind)
        for location, entry, node in ordered
    ]


def index_has_key_locations(
    document: Any, index_name: str, manifest: Manifest | None = None
) -> set[tuple[str | int, ...]]:
    """Return the locations that the `index-has-key` entries of an index select.

    The result holds the target locations of each entry whose `index-name` is
    ``index_name``. It does not run the key test, so a selected location can
    name a target that has no key in the index.
    """
    manifest = manifest or load_manifest()
    run = _Run(document, None, manifest)
    return {
        run.location(node)
        for entry in manifest.by_kind["index-has-key"]
        if entry.index_name == index_name
        for node in run.entry_nodes(entry)
    }


def _remote_links(
    run: _Run, manifest: Manifest
) -> dict[tuple[str | int, ...], list[Entry]]:
    """Select the document links of each index entry with a remote part."""
    links: dict[tuple[str | int, ...], list[Entry]] = {}
    for entry in manifest.by_kind["index"]:
        if entry.remote is None:
            continue
        for context in run.contexts(entry):
            selected = [
                run.tree.select_array(query, context) for query in entry.remote.links
            ]
            if len(selected) == 1:
                nodes = selected[0]
            else:
                nodes = list(dict.fromkeys(itertools.chain.from_iterable(selected)))
            for node in nodes:
                entries = links.setdefault(run.location(node), [])
                if all(known.position != entry.position for known in entries):
                    entries.append(entry)
    return links


def check_document_remote(
    document: Any,
    load: Callable[[tuple[str | int, ...]], Any],
    unresolved: tuple[type[Exception], ...],
    manifest: Manifest | None = None,
) -> list[Failure]:
    """Evaluate the `index-has-key` entries that read another document.

    ``load`` takes the location of one document link and returns the value of
    the root key of its resolved target, or raises. When it raises one of the
    exception types in ``unresolved``, the index that the link completes stays
    incomplete and gives no failure (CNS-030). Each other exception propagates.
    With ``unresolved`` empty, the exception of the first link in location order
    propagates. The remote target nodes add keys only: they give no failure of
    their own (CNS-029).

    ``document`` is a decoded OSCAL document, and ``manifest`` is the shipped
    manifest unless a test gives another one.
    """
    manifest = manifest or load_manifest()
    run = _Run(document, None, manifest, include_unreportable=True)
    links = _remote_links(run, manifest)
    incomplete: set[str] = set()
    for location in sorted(links):
        entries = links[location]
        try:
            body = load(location)
        except unresolved:
            incomplete.update(str(entry.index_name) for entry in entries)
            continue
        sub = _Run([body], None, manifest)
        for entry in entries:
            index = run.index(str(entry.index_name))
            for query in entry.remote.targets if entry.remote else ():
                for node in sub.tree.select_array(query, 1):
                    for key in sub.keys(entry, node):
                        index.keys.add(key)
    for entry in manifest.by_kind["index-has-key"]:
        name = str(entry.index_name)
        if name in manifest.partial_names and name not in incomplete:
            run.has_key(entry)
    return _result(run, run.found)


def check_document(document: Any, manifest: Manifest | None = None) -> list[Failure]:
    """Evaluate the manifest on a decoded OSCAL document (CNS-017).

    Each location starts after the root `$`, for example `("catalog", "metadata")`.
    ``manifest`` is the shipped manifest unless a test gives another one.
    """
    run = _Run(document, None, manifest or load_manifest())
    return _result(run, run.run())


def check_element(
    element: Any, element_type: str, manifest: Manifest | None = None
) -> list[Failure]:
    """Evaluate the manifest on a decoded element of an element type (CNS-018).

    ``element_type`` is the type whose element queries apply. For an element that
    is a list (a `single-or-many` type), pass the item type: each item runs on
    an array that holds only the item, and the location of a failure is `$[0][k]`
    followed by the part after `$[0]` in that array (CNS-023). Each location
    starts with the index 0, as the array that holds only the element has it.
    ``manifest`` is the shipped manifest unless a test gives another one.
    """
    manifest = manifest or load_manifest()
    if element_type not in manifest.element_types:
        return []
    if not isinstance(element, list):
        run = _Run([element], element_type, manifest)
        return _result(run, run.run())
    failures: list[Failure] = []
    for k, item in enumerate(element):
        run = _Run([item], element_type, manifest)
        failures.extend(_result(run, run.run(), prefix=(0, k), skip=1))
    return failures


_MESSAGES = {
    "allowed-values": "Value is not allowed (constraint {id})",
    "matches": "Value does not match the required pattern (constraint {id})",
    "has-cardinality": "Number of nodes is out of bounds (constraint {id})",
    "is-unique": "Value is not unique (constraint {id})",
    "index": "Key is not unique in its index (constraint {id})",
    "index-has-key": "Reference has no target (constraint {id})",
    "expect": "Expectation is not met (constraint {id})",
}


def failure_message(failure: Failure) -> str:
    """Return the message of a failure. It names the `id` of the manifest entry."""
    return _MESSAGES[failure.kind].format(id=failure.id)
