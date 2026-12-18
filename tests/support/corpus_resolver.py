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

"""Helpers of the conformance runner for the whole spec corpus.

The module holds the parts of ``tests/test_conformance.py`` that do not depend on
the operations of the binding:

1. The resolver that a case builds from its ``resolver`` table (corpus README,
   Cases item 7.13), and the comparison of the recorded requests with
   ``expected-requests``.
2. The constant that states whether the binding offers YAML. The runner skips a
   case whose ``yaml`` field does not match it, and ``tests/support/spec_scenarios.py``
   reads it, so the runner and the scenario check use one answer.
3. The writer of the corpus result file (``OSCAL_CORPUS_RESULTS``), which
   ``tests/conftest.py`` calls at the end of a session. The file holds the arrays
   ``failed`` and ``expected`` of case ids, the input of the binding checker
   (``--write --results <file>``).

``tests/support/corpus.py`` downloads the NIST and AWS corpora and has no part in
the spec corpus.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

from oscal_bindings import OscalReadError

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

#: Whether the binding offers YAML. A case with ``"yaml": false`` runs only in a binding
#: with no YAML, and a case with ``"yaml": true`` only in a binding with YAML.
BINDING_OFFERS_YAML = True

#: The operations that resolve a reference or a profile, or that read another document.
RESOLUTION_OPERATIONS = frozenset(
    {
        "resolve-import",
        "resolve-link",
        "resolve-document-link",
        "resolve-profile",
        "check-remote-constraints",
    }
)

#: The environment variable that names the corpus result file.
RESULTS_ENV = "OSCAL_CORPUS_RESULTS"

#: The fixtures that give a test one corpus case.
CASE_FIXTURES = ("case", "detail_case", "yaml_case")

#: The name of the user property that carries the case id of a test report.
CASE_PROPERTY = "corpus-case"


def yaml_mismatch(case: dict[str, Any]) -> bool:
    """Say whether the ``yaml`` field of the case does not match the binding.

    A case with no ``yaml`` field has the same result in each binding.
    """
    return case.get("yaml", BINDING_OFFERS_YAML) is not BINDING_OFFERS_YAML


class Resolved(NamedTuple):
    """The result of a resolver: the bytes and the retrieval URI."""

    content: bytes
    retrieval_uri: str


@dataclass
class CorpusResolver:
    """A resolver built from the ``resolver`` table of a case.

    ``requests`` holds each URI that the resolver received, in order.
    """

    table: Mapping[str, Mapping[str, str]]
    root: Path
    requests: list[str] = field(default_factory=list)

    def __call__(self, uri: str) -> Resolved:
        """Give the result of the entry for ``uri``, or raise its category.

        An entry with ``input`` gives the bytes of that corpus file, with the URI as
        retrieval URI, or the entry's ``retrieval-uri``. The category ``not-found``
        raises ``FileNotFoundError``, and ``read-error`` raises ``OscalReadError``.
        A URI that is not in the table gives not-found.
        """
        self.requests.append(uri)
        entry = self.table.get(uri)
        if entry is None or entry.get("category") == "not-found":
            raise FileNotFoundError(uri)
        if entry.get("category") == "read-error":
            raise OscalReadError(uri)
        content = (self.root / entry["input"]).read_bytes()
        return Resolved(content, entry.get("retrieval-uri", uri))


def build_resolver(
    table: Mapping[str, Mapping[str, str]], root: Path
) -> CorpusResolver:
    """Build the resolver of a ``resolver`` table. ``root`` is the corpus directory."""
    return CorpusResolver(table, root)


def check_requests(case: dict[str, Any], requests: list[str]) -> None:
    """Compare the recorded URIs with ``expected-requests``, in order.

    A case with no ``expected-requests`` skips the comparison. An empty list
    asserts that the operation made no call.
    """
    if "expected-requests" not in case:
        return
    assert requests == case["expected-requests"], f"requests {requests}"


def corpus_results(outcomes: Iterable[tuple[str, str]]) -> dict[str, list[str]]:
    """Give the ``failed`` and ``expected`` arrays of the outcomes.

    An outcome is a pair of a case id and one of ``passed``, ``failed``,
    ``expected`` (a strict expected failure), or ``skipped``. A case with more than
    one outcome appears once. A case with a failed outcome is in ``failed`` only.
    A skipped case is in neither array. Each array is sorted.
    """
    pairs = list(outcomes)
    failed = {case_id for case_id, outcome in pairs if outcome == "failed"}
    expected = {case_id for case_id, outcome in pairs if outcome == "expected"}
    return {"failed": sorted(failed), "expected": sorted(expected - failed)}


def write_corpus_results(path: Path, outcomes: Iterable[tuple[str, str]]) -> None:
    """Write the result file of the outcomes to ``path``."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(corpus_results(outcomes), indent=2) + "\n"
    path.write_text(text, encoding="utf-8")


def write_results_in_controller(
    config: object,
    outcomes: Iterable[tuple[str, str]],
    environ: Mapping[str, str] | None = None,
) -> Path | None:
    """Write the result file when this process is the controller of the session.

    A pytest-xdist worker has a ``workerinput`` attribute on its config, and it
    writes nothing, so it cannot leave a partial file. The controller receives the
    reports of all workers. Nothing is written when the variable ``RESULTS_ENV`` is
    not set. Returns the path that it wrote, or ``None``.
    """
    if hasattr(config, "workerinput"):
        return None
    name = (os.environ if environ is None else environ).get(RESULTS_ENV)
    if not name:
        return None
    path = Path(name)
    write_corpus_results(path, outcomes)
    return path


def outcome_of(report: Any) -> str:
    """Classify a test report as ``passed``, ``failed``, ``expected``, or ``skipped``.

    A strict expected failure is a skipped report with ``wasxfail``. An unexpected
    pass of a strict expected failure is a failed report.
    """
    if report.failed:
        return "failed"
    if report.skipped:
        return "expected" if hasattr(report, "wasxfail") else "skipped"
    return "passed"


def corpus_case_id(item: Any) -> str | None:
    """Give the case id of a test item with a corpus case fixture, or ``None``."""
    callspec = getattr(item, "callspec", None)
    if callspec is None:
        return None
    for name in CASE_FIXTURES:
        case = callspec.params.get(name)
        if isinstance(case, dict) and isinstance(case.get("id"), str):
            return str(case["id"])
    return None
