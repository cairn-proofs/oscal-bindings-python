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

"""Shared pytest configuration for the test suite.

Registers Hypothesis profiles at import time so every property module picks
them up without per-test ``@settings`` boilerplate. Select a profile with the
``HYPOTHESIS_PROFILE`` environment variable (default ``ci``).

Also provides the session-scoped corpus fixtures the property modules sample
from. Each corpus is fetched/parsed once per session (and shared across xdist
workers through the on-disk cache). Every fixture that feeds
``st.sampled_from`` asserts non-emptiness: an empty corpus or partition is a
hard failure, never a skip (Req 5.4).
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

import pytest
from hypothesis import HealthCheck, settings
from support.corpus import (
    AWS_CORPUS,
    NIST_CORPUS,
    CorpusDoc,
    load_corpus_docs,
    load_local_corpus_docs,
)
from support.corpus_resolver import (
    CASE_PROPERTY,
    corpus_case_id,
    outcome_of,
    write_results_in_controller,
)

if TYPE_CHECKING:
    from collections.abc import Generator

# --- Hypothesis profiles -----------------------------------------------------

settings.register_profile(
    "ci",
    max_examples=100,  # >= 100 iterations per property
    deadline=None,  # corpus parsing can be slow; no per-example deadline
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture],
    print_blob=True,  # surface reproducible counterexamples
)
settings.register_profile("dev", max_examples=50)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "ci"))

# --- Corpus fixtures ---------------------------------------------------------

AP_AR_KEYS = frozenset({"assessment-plan", "assessment-results"})
"""Root keys of the document types that define ``assessment_period()``."""


@pytest.fixture(scope="session")
def nist_docs() -> list[CorpusDoc]:
    """NIST oscal-content documents at the pinned SHA."""
    return load_corpus_docs(NIST_CORPUS)


@pytest.fixture(scope="session")
def aws_docs() -> list[CorpusDoc]:
    """AWS component-definition documents at the pinned SHA."""
    return load_corpus_docs(AWS_CORPUS)


@pytest.fixture(scope="session")
def local_corpus_docs() -> list[CorpusDoc]:
    """Opt-in local documents named by ``OSCAL_BINDINGS_LOCAL_CORPUS``.

    ``[]`` when the variable is unset. When set but invalid or empty,
    ``CorpusError`` propagates and errors every dependent test (Req 11.11, 11.12).
    """
    return load_local_corpus_docs()


@pytest.fixture(scope="session")
def all_corpus_docs(
    nist_docs: list[CorpusDoc],
    aws_docs: list[CorpusDoc],
    local_corpus_docs: list[CorpusDoc],
) -> list[CorpusDoc]:
    """Every corpus document: remote corpora plus any local ones (Req 11.14)."""
    docs = [*nist_docs, *aws_docs, *local_corpus_docs]
    assert docs, "corpus is empty — cannot sample (fail-loud, Req 5.4)"
    return docs


@pytest.fixture(scope="session")
def ap_ar_docs(all_corpus_docs: list[CorpusDoc]) -> list[CorpusDoc]:
    """Assessment Plan and Assessment Results documents only (Req 7.2)."""
    docs = [d for d in all_corpus_docs if d.root_key in AP_AR_KEYS]
    assert docs, "no Assessment Plan / Assessment Results documents in corpus"
    return docs


@pytest.fixture(scope="session")
def non_ap_ar_docs(all_corpus_docs: list[CorpusDoc]) -> list[CorpusDoc]:
    """The other six document types, incl. any local mapping-collection (Req 7.3)."""
    docs = [d for d in all_corpus_docs if d.root_key not in AP_AR_KEYS]
    assert docs, "no non-AP/AR documents in corpus"
    return docs


# --- Corpus result file ------------------------------------------------------
# The conformance runner writes the ids of the failed cases and of the strict
# expected failures when OSCAL_CORPUS_RESULTS names a file (design D10).
# Each worker adds the case id to its reports, and the controller writes the file.
_CORPUS_OUTCOMES: list[tuple[str, str]] = []


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item,
) -> Generator[None, pytest.TestReport, pytest.TestReport]:
    """Add the corpus case id to the report of each test with a corpus case."""
    report = yield
    case_id = corpus_case_id(item)
    if case_id is not None:
        report.user_properties.append((CASE_PROPERTY, case_id))
    return report


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    """Record the outcome of each corpus case test.

    The call phase always counts. A setup or teardown phase counts when it did not
    pass: a skip mark ends in the setup phase, and a fixture error fails the case.
    """
    case_id = dict(report.user_properties).get(CASE_PROPERTY)
    if case_id is None:
        return
    if report.when == "call" or not report.passed:
        _CORPUS_OUTCOMES.append((case_id, outcome_of(report)))


def pytest_sessionfinish(session: pytest.Session) -> None:
    """Write the corpus result file in the controller process only."""
    write_results_in_controller(session.config, _CORPUS_OUTCOMES)
