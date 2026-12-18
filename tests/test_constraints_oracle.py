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

"""The verified evaluator of the spec artifact as a test oracle (#102, design D10).

The pinned spec artifact ships a Dafny-proved evaluator in `evaluator/python/`.
The binding keeps no copy of it. This module copies the directory into a
temporary package, joins the six functions of `docs/evaluator.md`, and compares
the `(id, location)` pairs with the binding on each JSON document of the
conformance corpus and of the NIST and AWS corpora. The comparison is by
multiset, as `check_constraints` of the conformance runner does, because an id
can repeat at one location.

The comparison covers the entries that the shipped evaluator checks. It leaves
out the `matches` entries with a pattern that the shipped evaluator does not
support (the date, date-time, IPv4, and IPv6 entries), and the element
operations, which the shipped evaluator does not offer.
"""

from __future__ import annotations

import importlib
import json
import shutil
import sys
from collections import Counter
from typing import TYPE_CHECKING, Any

import pytest
from support.corpus import AWS_CORPUS, NIST_CORPUS, load_corpus_docs
from support.spec_artifact import corpus_root, ensure_spec_artifact

from oscal_bindings.v1._constraints import (
    BigInt,
    check_document,
    json_load,
    load_manifest,
)
from oscal_bindings.v1.models import OscalDocument

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

PACKAGE = "constraints_oracle_pkg"
#: A document over this many bytes takes the shipped evaluator seconds to check
#: (about 40 s for the SP 800-53 rev5 catalog, which is 10 MB, and more under
#: coverage), so it runs on one Python version of the matrix only (the open
#: question of the design). The documents below the size run on each version.
LARGE_DOCUMENT_BYTES = 300_000
LARGE_DOCUMENT_PYTHON = (3, 14)
#: The shipped evaluator recurses to the depth of the document (docs/evaluator.md).
RECURSION_LIMIT = 10_000


class Oracle:
    """The shipped evaluator, with the manifest entries built once."""

    def __init__(self, package: str, raw: dict[str, Any]) -> None:
        module = importlib.import_module(f"{package}.evaluator")
        self.dafny = importlib.import_module(f"{package}.evaluator._dafny")
        self.spec = importlib.import_module(f"{package}.evaluator.Spec")
        self.parser = importlib.import_module(f"{package}.evaluator.Parser")
        self.api = importlib.import_module(f"{package}.evaluator.Api")
        assert module is not None
        self.lists: dict[str, list[Any]] = {
            kind: []
            for kind in (
                "allowed-values",
                "has-cardinality",
                "is-unique",
                "index",
                "index-has-key",
                "expect",
                "matches",
            )
        }
        #: The ids of the `matches` entries that the shipped evaluator does not check.
        self.unsupported: set[str] = set()
        for entry in raw["entries"]:
            self._add(entry)

    # --- Dafny values ---

    def string(self, text: str) -> Any:
        return self.dafny.SeqWithoutIsStrInference(map(self.dafny.CodePoint, text))

    def seq(self, items: Any) -> Any:
        return self.dafny.Seq(list(items))

    def json(self, value: Any) -> Any:  # noqa: PLR0911 -- one branch for each JSON type
        spec = self.spec
        if value is None:
            return spec.Json_JNull()
        if isinstance(value, bool):
            return spec.Json_JBool(value)
        if isinstance(value, BigInt):
            return spec.Json_JNum(self.string(value.text))
        if isinstance(value, int | float):
            return spec.Json_JNum(self.string(repr(value)))
        if isinstance(value, str):
            return spec.Json_JStr(self.string(value))
        if isinstance(value, list):
            return spec.Json_JArr(self.seq(self.json(v) for v in value))
        return spec.Json_JObj(
            self.seq(
                spec.Member_Member(self.string(k), self.json(v))
                for k, v in value.items()
            )
        )

    def option(self, value: Any, wrap: Callable[[Any], Any] = lambda v: v) -> Any:
        if value is None:
            return self.spec.Option_None()
        return self.spec.Option_Some(wrap(value))

    def key_field(self, field: dict[str, Any]) -> Any:
        built = self.parser.default__.BuildKeyField(
            self.seq(map(self.string, field["target"])),
            self.option(field.get("prefix"), self.string),
        )
        assert built.is_Ok, built
        return built.value

    # --- The entries ---

    def _add(self, entry: dict[str, Any]) -> None:
        build = self.parser.default__
        kind = entry["kind"]
        ident = self.option(entry["id"], self.string)
        context = self.seq(map(self.string, entry["context"]["document"]))
        target = self.seq(map(self.string, entry["target"]))
        fields = [self.key_field(f) for f in entry.get("key-fields", [])]
        name = self.string(entry.get("index-name", ""))
        if kind == "matches":
            built = build.BuildMatchesEntry(
                ident, context, target, self.string(entry["pattern"])
            )
            if built.is_Ok:
                self.lists[kind].append(built.value)
            else:
                self.unsupported.add(str(entry["id"]))
            return
        if kind == "allowed-values":
            built = build.BuildEntry(
                ident,
                context,
                target,
                self.seq(map(self.string, entry["values"])),
                entry["allow-other"],
            )
        elif kind == "has-cardinality":
            built = build.BuildCardEntry(
                ident,
                context,
                target,
                self.option(entry.get("min-occurs")),
                self.option(entry.get("max-occurs")),
            )
        elif kind == "is-unique":
            built = build.BuildUniqEntry(ident, context, target, self.seq(fields))
        elif kind == "index":
            built = build.BuildIndexEntry(
                ident,
                name,
                context,
                target,
                self.seq(fields),
                entry.get("partial") is True,
            )
        elif kind == "expect":
            built = build.BuildExpectEntry(
                ident, context, target, self.string(entry["test"])
            )
        else:
            built = build.BuildHasKeyEntry(
                ident, name, context, target, self.seq(fields)
            )
        assert built.is_Ok, built
        self.lists[kind].append(built.value)

    # --- The comparison ---

    def failures(self, document: Any) -> Counter[tuple[str, tuple[str | int, ...]]]:
        """Run the six functions and join the failures, as the guide states."""
        api = self.api.default__
        doc = self.json(document)
        lists = self.lists
        found = [
            *api.Check(self.seq(lists["allowed-values"]), doc),
            *api.CheckCardinality(self.seq(lists["has-cardinality"]), doc),
            *api.CheckIsUnique(self.seq(lists["is-unique"]), doc),
            *api.CheckIndexes(
                self.seq(lists["index"]), self.seq(lists["index-has-key"]), doc
            ),
            *api.CheckExpect(self.seq(lists["expect"]), doc),
            *api.CheckMatches(self.seq(lists["matches"]), doc),
        ]
        return Counter(
            (
                "".join(f.id_.v) if f.id_.is_Some else "<no id>",
                tuple("".join(s.k) if s.is_SKey else int(s.i) for s in f.location),
            )
            for f in found
        )


@pytest.fixture(scope="module")
def oracle(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Oracle]:
    """Copy `evaluator/python/` of the pinned artifact into a temporary package."""
    source = ensure_spec_artifact() / "evaluator" / "python"
    root: Path = tmp_path_factory.mktemp("oracle")
    shutil.copytree(
        source,
        root / PACKAGE / "evaluator",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    (root / PACKAGE / "__init__.py").write_text("")
    sys.path.insert(0, str(root))
    limit = sys.getrecursionlimit()
    sys.setrecursionlimit(max(limit, RECURSION_LIMIT))
    try:
        raw = json.loads(
            (
                ensure_spec_artifact() / "manifest" / "1.2.3" / "constraints.json"
            ).read_bytes()
        )
        yield Oracle(PACKAGE, raw)
    finally:
        sys.setrecursionlimit(limit)
        sys.path.remove(str(root))
        for name in [n for n in sys.modules if n.split(".")[0] == PACKAGE]:
            del sys.modules[name]


def binding_failures(
    document: Any, skip: set[str]
) -> Counter[tuple[str, tuple[str | int, ...]]]:
    return Counter(
        (f.id, f.location) for f in check_document(document) if f.id not in skip
    )


def compare(oracle: Oracle, text: str | bytes, name: str) -> None:
    try:
        OscalDocument.model_validate_json(text)
    except ValueError:
        pytest.skip(f"{name} does not conform to the schema")
    document = json_load(text)
    expected = oracle.failures(document)
    got = binding_failures(document, oracle.unsupported)
    assert got == expected, (
        f"{name}: binding minus oracle {sorted((got - expected).items())}, "
        f"oracle minus binding {sorted((expected - got).items())}"
    )


def _corpus_documents() -> list[Path]:
    root = corpus_root() / "documents"
    return sorted(root.rglob("*.json"))


def test_the_oracle_does_not_check_exactly_the_five_documented_entries(
    oracle: Oracle,
) -> None:
    """docs/evaluator.md: the matches entries that the evaluator does not check."""
    assert oracle.unsupported == {
        "oscal-component-release-date-value-datatype",
        "oscal-component-prop-isa-date-value-datatype",
        "oscal-back-matter-resource-prop-published-datatype",
        "oscal-component-prop-ipv4address-value-datatype",
        "oscal-component-prop-ipv6address-value-datatype",
    }
    assert {e.id for e in load_manifest().entries} >= oracle.unsupported


@pytest.mark.parametrize(
    "path", _corpus_documents(), ids=lambda p: str(p.relative_to(corpus_root()))
)
def test_the_binding_agrees_with_the_oracle_on_a_conformance_document(
    oracle: Oracle, path: Path
) -> None:
    compare(oracle, path.read_bytes(), str(path.relative_to(corpus_root())))


def _remote_documents() -> list[Any]:
    """The NIST and AWS documents. A large one runs on one Python version only."""
    large = pytest.mark.skipif(
        sys.version_info[:2] != LARGE_DOCUMENT_PYTHON,
        reason=(
            f"a document over {LARGE_DOCUMENT_BYTES:,} bytes takes the shipped "
            f"evaluator too long: it runs on Python {LARGE_DOCUMENT_PYTHON[0]}."
            f"{LARGE_DOCUMENT_PYTHON[1]} only"
        ),
    )
    docs = [*load_corpus_docs(NIST_CORPUS), *load_corpus_docs(AWS_CORPUS)]
    return [
        pytest.param(
            d,
            id=f"{d.corpus_name}:{d.rel_path}",
            marks=[large] if len(d.raw_bytes) > LARGE_DOCUMENT_BYTES else [],
        )
        for d in docs
    ]


@pytest.mark.parametrize("doc", _remote_documents())
def test_the_binding_agrees_with_the_oracle_on_a_corpus_document(
    oracle: Oracle, doc: Any
) -> None:
    compare(oracle, doc.raw_bytes, f"{doc.corpus_name}:{doc.rel_path}")
