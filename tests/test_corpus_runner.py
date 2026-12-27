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

"""The parts of the conformance runner for the whole spec corpus, tested alone.

``tests/test_conformance.py`` runs the cases of the pinned corpus. The tests here
check its parts with synthetic input and with fake operations, so a defect of the
runner shows even when the binding offers no operation yet:

1. The resolver that a case builds from its ``resolver`` table, and the comparison
   of the recorded requests (``tests/support/corpus_resolver.py``).
2. The adapters of the five operations of reference resolution, profile resolution,
   and remote constraints, with fake operations, and the lookup of an operation
   by name.
3. The skip of a case by its ``yaml`` field, and the detail test.
4. The corpus result file, and the guard that only the controller writes it.
"""

from __future__ import annotations

import contextlib
import json
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
import test_conformance as conformance
from support.corpus_resolver import (
    RESOLUTION_OPERATIONS,
    RESULTS_ENV,
    CorpusResolver,
    Resolved,
    build_resolver,
    check_requests,
    corpus_case_id,
    corpus_results,
    outcome_of,
    write_corpus_results,
    write_results_in_controller,
    yaml_mismatch,
)
from support.expected_failures import (
    expected_detail_failures,
    expected_failures,
)
from support.spec_artifact import corpus_root

import oscal_bindings as ob
from oscal_bindings import OscalReadError

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

load_cases = conformance._load_cases  # noqa: SLF001
has_detail = conformance._has_detail  # noqa: SLF001


def _all_cases() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = json.loads(
        (corpus_root() / "cases.json").read_text("utf-8")
    )["cases"]
    return cases


# --- The resolver --------------------------------------------------------------


@pytest.fixture
def resolver_root(tmp_path: Path) -> Path:
    (tmp_path / "a.json").write_bytes(b'{"a": 1}')
    (tmp_path / "b.json").write_bytes(b'{"b": 2}')
    return tmp_path


def test_an_entry_with_input_gives_the_bytes_and_the_uri_as_retrieval_uri(
    resolver_root: Path,
) -> None:
    resolver = build_resolver(
        {"https://example.org/a.json": {"input": "a.json"}}, resolver_root
    )
    assert resolver("https://example.org/a.json") == Resolved(
        b'{"a": 1}', "https://example.org/a.json"
    )


def test_an_entry_with_a_retrieval_uri_gives_that_retrieval_uri(
    resolver_root: Path,
) -> None:
    resolver = build_resolver(
        {
            "https://example.org/a.json": {
                "input": "b.json",
                "retrieval-uri": "https://example.org/moved/b.json",
            }
        },
        resolver_root,
    )
    assert resolver("https://example.org/a.json") == Resolved(
        b'{"b": 2}', "https://example.org/moved/b.json"
    )


def test_the_category_not_found_raises_file_not_found(resolver_root: Path) -> None:
    resolver = build_resolver(
        {"https://example.org/x": {"category": "not-found"}}, resolver_root
    )
    with pytest.raises(FileNotFoundError):
        resolver("https://example.org/x")


def test_the_category_read_error_raises_a_read_error(resolver_root: Path) -> None:
    resolver = build_resolver(
        {"https://example.org/x": {"category": "read-error"}}, resolver_root
    )
    with pytest.raises(OscalReadError) as raised:
        resolver("https://example.org/x")
    # A read error is not a not-found error.
    assert not isinstance(raised.value, FileNotFoundError)


def test_a_uri_that_is_not_in_the_table_is_not_found(resolver_root: Path) -> None:
    resolver = build_resolver({}, resolver_root)
    with pytest.raises(FileNotFoundError):
        resolver("https://example.org/missing")
    # The request of an unknown URI is recorded too.
    assert resolver.requests == ["https://example.org/missing"]


def test_the_resolver_records_each_uri_in_order(resolver_root: Path) -> None:
    resolver = build_resolver(
        {
            "https://example.org/a": {"input": "a.json"},
            "https://example.org/b": {"category": "read-error"},
        },
        resolver_root,
    )
    with pytest.raises(OscalReadError):
        resolver("https://example.org/b")
    resolver("https://example.org/a")
    with pytest.raises(FileNotFoundError):
        resolver("u:missing")
    assert resolver.requests == [
        "https://example.org/b",
        "https://example.org/a",
        "u:missing",
    ]


def test_expected_requests_compare_in_order() -> None:
    case = {"expected-requests": ["u:1", "u:2"]}
    check_requests(case, ["u:1", "u:2"])
    with pytest.raises(AssertionError):
        check_requests(case, ["u:2", "u:1"])
    with pytest.raises(AssertionError):
        check_requests(case, ["u:1"])


def test_an_empty_expected_requests_asserts_that_the_operation_made_no_call() -> None:
    case: dict[str, Any] = {"expected-requests": []}
    check_requests(case, [])
    with pytest.raises(AssertionError):
        check_requests(case, ["u:1"])


def test_an_absent_expected_requests_skips_the_comparison() -> None:
    check_requests({}, [])
    check_requests({}, ["u:1", "u:2"])


# --- The corpus result file ----------------------------------------------------


def test_a_results_file_holds_the_failed_and_expected_ids_sorted(
    tmp_path: Path,
) -> None:
    path = tmp_path / "out" / "results.json"
    write_corpus_results(
        path,
        [
            ("b", "expected"),
            ("a", "expected"),
            ("d", "failed"),
            ("c", "passed"),
            ("e", "skipped"),
        ],
    )
    assert json.loads(path.read_text("utf-8")) == {
        "failed": ["d"],
        "expected": ["a", "b"],
    }


def test_a_case_with_two_expected_outcomes_appears_once_in_expected() -> None:
    results = corpus_results([("x", "expected"), ("x", "expected"), ("y", "expected")])
    assert results == {"failed": [], "expected": ["x", "y"]}


def test_a_case_with_a_failed_and_an_expected_outcome_is_in_failed_only() -> None:
    results = corpus_results([("x", "expected"), ("x", "failed"), ("x", "failed")])
    assert results == {"failed": ["x"], "expected": []}


def test_a_case_with_a_passed_and_an_expected_outcome_is_expected() -> None:
    assert corpus_results([("x", "passed"), ("x", "expected")]) == {
        "failed": [],
        "expected": ["x"],
    }


def test_no_outcome_gives_two_empty_arrays() -> None:
    assert corpus_results([]) == {"failed": [], "expected": []}


def test_the_outcome_of_a_report() -> None:
    passed = SimpleNamespace(failed=False, skipped=False)
    failed = SimpleNamespace(failed=True, skipped=False)
    skipped = SimpleNamespace(failed=False, skipped=True)
    expected = SimpleNamespace(failed=False, skipped=True, wasxfail="known defect")
    assert [outcome_of(r) for r in (passed, failed, skipped, expected)] == [
        "passed",
        "failed",
        "skipped",
        "expected",
    ]


def test_the_case_id_of_a_test_item() -> None:
    def item(**params: object) -> SimpleNamespace:
        return SimpleNamespace(callspec=SimpleNamespace(params=params))

    assert corpus_case_id(item(case={"id": "one"})) == "one"
    assert corpus_case_id(item(detail_case={"id": "two"})) == "two"
    assert corpus_case_id(item(yaml_case={"id": "three"})) == "three"
    assert corpus_case_id(item(other={"id": "four"})) is None
    assert corpus_case_id(item(case="not a case")) is None
    assert corpus_case_id(SimpleNamespace()) is None


# --- The guard of the controller ---------------------------------------------------


def test_a_worker_config_writes_no_file(tmp_path: Path) -> None:
    path = tmp_path / "results.json"
    worker = SimpleNamespace(workerinput={"workerid": "gw0"})
    written = write_results_in_controller(
        worker, [("x", "failed")], {RESULTS_ENV: str(path)}
    )
    assert written is None
    assert not path.exists()


def test_a_controller_config_writes_the_file(tmp_path: Path) -> None:
    path = tmp_path / "results.json"
    controller = SimpleNamespace()
    written = write_results_in_controller(
        controller, [("x", "failed"), ("y", "expected")], {RESULTS_ENV: str(path)}
    )
    assert written == path
    assert json.loads(path.read_text("utf-8")) == {"failed": ["x"], "expected": ["y"]}


def test_a_controller_writes_no_file_when_the_variable_is_not_set(
    tmp_path: Path,
) -> None:
    assert write_results_in_controller(SimpleNamespace(), [("x", "failed")], {}) is None
    assert list(tmp_path.iterdir()) == []


# --- The skip by the yaml field ------------------------------------------------------


def test_a_case_is_skipped_when_its_yaml_field_does_not_match_the_binding() -> None:
    assert yaml_mismatch({"yaml": False}) is True
    assert yaml_mismatch({"yaml": True}) is False
    assert yaml_mismatch({}) is False


def test_the_runner_skips_exactly_the_cases_with_yaml_false() -> None:
    skipped = {
        param.id
        for param in load_cases()
        if any(mark.name == "skip" for mark in param.marks)
    }
    assert skipped == {c["id"] for c in _all_cases() if c.get("yaml") is False}
    assert skipped, "the pinned corpus has no case with yaml false"


def test_a_skipped_case_has_no_expected_failure_rule() -> None:
    cases = _all_cases()
    skipped = {c["id"] for c in cases if c.get("yaml") is False}
    assert skipped.isdisjoint(expected_failures(cases))


def test_test_case_detail_has_no_item_for_the_five_operations() -> None:
    items = {param.id for param in load_cases(detail=True)}
    operations = {c["id"]: c["operation"] for c in _all_cases()}
    assert items.isdisjoint(
        {i for i, op in operations.items() if op in RESOLUTION_OPERATIONS}
    )
    # Each other case with locations or constraints keeps its item.
    assert items == {
        c["id"]
        for c in _all_cases()
        if c["operation"] not in RESOLUTION_OPERATIONS
        and ("expected-locations" in c or "expected-constraints" in c)
    }
    assert not has_detail(
        {"operation": "check-remote-constraints", "expected-constraints": []}
    )
    assert has_detail({"operation": "parse", "expected-constraints": []})


# --- The rules by operation ----------------------------------------------------------


def test_the_expected_failure_rules_select_the_013_gaps() -> None:
    cases = [
        {"id": "i", "operation": "resolve-import"},
        {"id": "l", "operation": "resolve-link", "expected-category": "x"},
        {"id": "d", "operation": "resolve-document-link"},
        {"id": "p", "operation": "resolve-profile"},
        {
            "id": "r",
            "operation": "check-remote-constraints",
            "expected-constraints": [],
        },
        {"id": "r2", "operation": "check-remote-constraints"},
        {"id": "c", "operation": "parse", "expected-constraints": []},
        {"id": "n", "operation": "parse", "expected-locations": []},
        {"id": "y", "operation": "resolve-import", "yaml": False},
        {"id": "t", "operation": "resolve-import", "yaml": True},
        {
            "id": "v",
            "operation": "parse",
            "expected-version-property": {"declared": "2.0.0", "release": "1.2.3"},
        },
        {"id": "null", "operation": "parse", "expected-version-property": None},
        {
            "id": "other-op",
            "operation": "resolve-import",
            "expected-version-property": {"declared": "2.0.0", "release": "1.2.3"},
        },
    ]
    issue = "https://github.com/cairn-proofs/oscal-bindings-python/issues/147"
    assert expected_failures(cases) == {
        "v": issue,
        "resolve-profile/custom-two-sources": issue,
        "resolve-profile/major-schema-fault": issue,
        "resolve-profile/marker-prop": issue,
        "resolve-profile/title-inside": issue,
        "resolve-profile/version-bad": issue,
    }


def test_the_detail_rule_selects_only_parse_cases_with_a_category_and_prs026() -> None:
    cases = [
        {
            "id": "selected",
            "operation": "parse",
            "expected-category": "oscal-version-major",
            "requirements": ["PRS-026.02"],
        },
        {
            "id": "no-category",
            "operation": "parse",
            "requirements": ["PRS-026.02"],
        },
        {
            "id": "other-scenario",
            "operation": "parse",
            "expected-category": "x",
            "requirements": ["PRS-027.01"],
        },
        {
            "id": "other-operation",
            "operation": "resolve-profile",
            "expected-category": "x",
            "requirements": ["PRS-026.02"],
        },
    ]
    assert expected_detail_failures(cases) == {
        "selected": "https://github.com/cairn-proofs/oscal-bindings-python/issues/147"
    }


# --- The adapters with fake operations ---------------------------------------

_NAMES = {
    "resolve-import": "resolve_import",
    "resolve-link": "resolve_link",
    "resolve-document-link": "resolve_document_link",
    "resolve-profile": "resolve_profile",
    "check-remote-constraints": "check_remote_constraints",
}


def _first(operation: str, field: str) -> dict[str, Any]:
    """Give the first case of the operation that has ``field`` and is not skipped."""
    for case in _all_cases():
        if (
            case["operation"] == operation
            and field in case
            and not yaml_mismatch(case)
            and case.get("expected-requests") != []
        ):
            return case
    msg = f"the pinned corpus has no {operation} case with {field}"
    raise AssertionError(msg)


def _read_requests(case: dict[str, Any], resolver: CorpusResolver) -> None:
    for uri in case.get("expected-requests", []):
        resolver(uri)


def _fake_for(case: dict[str, Any], calls: list[tuple[Any, ...]]) -> Callable[..., Any]:
    """Build a fake operation that gives the expected result of the case."""
    operation = case["operation"]

    def target(*args: Any) -> Any:
        calls.append(args)
        _read_requests(case, args[3])
        expected = (corpus_root() / case["expected"]).read_text("utf-8")
        return ob.parse_oscal(expected), case.get("expected-base-uri")

    def link(*args: Any) -> Any:
        calls.append(args)
        return SimpleNamespace(
            model_dump_json=lambda: json.dumps(case["expected-element"])
        )

    def profile(*args: Any) -> Any:
        calls.append(args)
        _read_requests(case, args[2])
        expected = (corpus_root() / case["expected"]).read_text("utf-8")
        return SimpleNamespace(model_dump_json=lambda: expected)

    def remote(*args: Any) -> Any:
        calls.append(args)
        _read_requests(case, args[2])
        return list(case["expected-constraints"])

    return {
        "resolve-import": target,
        "resolve-document-link": target,
        "resolve-link": link,
        "resolve-profile": profile,
        "check-remote-constraints": remote,
    }[operation]


def _run(case: dict[str, Any]) -> None:
    conformance.OPERATIONS[case["operation"]](case, corpus_root() / case["input"])


_POSITIVE = [
    ("resolve-import", "expected"),
    ("resolve-document-link", "expected"),
    ("resolve-link", "expected-element"),
    ("resolve-profile", "expected"),
    ("check-remote-constraints", "expected-constraints"),
]


@pytest.mark.parametrize(("operation", "field"), _POSITIVE)
def test_an_adapter_passes_a_fake_operation_that_gives_the_expected_result(
    monkeypatch: pytest.MonkeyPatch, operation: str, field: str
) -> None:
    case = _first(operation, field)
    calls: list[tuple[Any, ...]] = []
    monkeypatch.setattr(ob, _NAMES[operation], _fake_for(case, calls), raising=False)
    _run(case)
    assert len(calls) == 1


def test_the_adapters_give_the_arguments_in_the_order_of_the_corpus_readme(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for operation, field in _POSITIVE:
        case = _first(operation, field)
        calls: list[tuple[Any, ...]] = []
        monkeypatch.setattr(
            ob, _NAMES[operation], _fake_for(case, calls), raising=False
        )
        _run(case)
        (args,) = calls
        # The first argument is the parsed input.
        assert not isinstance(args[0], str)
        base = case.get("base-uri")
        if operation in {"resolve-import", "resolve-document-link"}:
            assert (args[1], args[2]) == (case["reference"], base)
            assert isinstance(args[3], CorpusResolver)
            assert len(args) == 4
        elif operation == "resolve-link":
            assert args[1:] == (case["reference"],)
        elif operation == "resolve-profile":
            assert (args[1], args[3]) == (base, case["timestamp"])
            assert isinstance(args[2], CorpusResolver)
            assert len(args) == 4
        else:
            assert (args[1], args[3]) == (base, case["strict"])
            assert isinstance(args[2], CorpusResolver)
            assert len(args) == 4


@pytest.mark.parametrize("operation", sorted(RESOLUTION_OPERATIONS))
def test_a_missing_operation_name_is_an_expected_assertion_failure(
    monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    monkeypatch.delattr(ob, _NAMES[operation], raising=False)
    case = next(c for c in _all_cases() if c["operation"] == operation)
    with pytest.raises(conformance.OperationNotOffered) as raised:
        _run(case)
    assert _NAMES[operation] in str(raised.value)
    # The strict expected failures use raises=AssertionError.
    assert isinstance(raised.value, AssertionError)


def test_an_adapter_fails_a_wrong_base_uri(monkeypatch: pytest.MonkeyPatch) -> None:
    case = _first("resolve-import", "expected-base-uri")
    fake = _fake_for(case, [])

    def wrong(*args: Any) -> Any:
        document, _ = fake(*args)
        return document, "https://example.org/other.json"

    monkeypatch.setattr(ob, "resolve_import", wrong, raising=False)
    with pytest.raises(AssertionError):
        _run(case)


def test_an_adapter_fails_a_wrong_target(monkeypatch: pytest.MonkeyPatch) -> None:
    case = _first("resolve-import", "expected")
    # The input of the case is a profile, so it is not the expected target.
    other = ob.parse_oscal((corpus_root() / case["input"]).read_text("utf-8"))

    def wrong(*args: Any) -> Any:
        _read_requests(case, args[3])
        return other, case.get("expected-base-uri")

    monkeypatch.setattr(ob, "resolve_import", wrong, raising=False)
    with pytest.raises(AssertionError):
        _run(case)


def test_an_adapter_fails_requests_that_differ_from_expected_requests(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = _first("resolve-import", "expected")
    fake = _fake_for(case, [])

    def extra(document: Any, reference: str, base: Any, resolver: Any) -> Any:
        result = fake(document, reference, base, resolver)
        with pytest.raises(FileNotFoundError):
            resolver("https://example.org/not-in-the-table")
        return result

    monkeypatch.setattr(ob, "resolve_import", extra, raising=False)
    with pytest.raises(AssertionError):
        _run(case)


def test_an_adapter_passes_an_operation_that_reports_the_category(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = next(
        c
        for c in _all_cases()
        if c["operation"] == "resolve-import"
        and c.get("expected-category") == "not-found"
        and not yaml_mismatch(c)
    )

    def missing(*args: Any) -> Any:
        # The resolver reports not-found, and the operation passes it on.
        _read_requests(case, args[3])
        raise FileNotFoundError(args[1])

    monkeypatch.setattr(ob, "resolve_import", missing, raising=False)
    _run(case)

    # An error of another category is not the expected category.
    def unreadable(*args: Any) -> Any:
        # The resolver reports not-found. The fake reports read-error.
        with contextlib.suppress(FileNotFoundError):
            _read_requests(case, args[3])
        raise OscalReadError(args[1])

    monkeypatch.setattr(ob, "resolve_import", unreadable, raising=False)
    with pytest.raises(AssertionError):
        _run(case)


def test_an_adapter_fails_an_operation_that_reports_no_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = next(
        c
        for c in _all_cases()
        if c["operation"] == "resolve-link" and "expected-category" in c
    )
    monkeypatch.setattr(ob, "resolve_link", lambda *_: object(), raising=False)
    with pytest.raises(AssertionError):
        _run(case)


def test_an_adapter_fails_constraints_that_differ(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = _first("check-remote-constraints", "expected-constraints")
    wrong = [{"id": "no-such-constraint", "location": "$"}]

    def remote(*args: Any) -> Any:
        _read_requests(case, args[2])
        return wrong

    monkeypatch.setattr(ob, "check_remote_constraints", remote, raising=False)
    with pytest.raises(AssertionError):
        _run(case)
