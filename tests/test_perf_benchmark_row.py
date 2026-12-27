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

"""Tests for the one-row benchmark process.

The unit tests use small OSCAL models built in this file. The integration test
starts the row process twice for one small JSON catalog: once for time and once
for memory, as the controller does.
"""

from __future__ import annotations

import json
import subprocess  # nosec B404 - the integration test starts its own row script
import sys
from pathlib import Path
from typing import Any

import pytest
from support.profiles import (
    catalog,
    control,
    encode,
    group,
    include_all,
    profile,
)
from support.scripts import load_script

import oscal_bindings as ob

row = load_script("perf_benchmark_row")
_operation_call = row._operation_call  # noqa: SLF001 - the tests check the row contract
_validate_outcome = row._validate_outcome  # noqa: SLF001 - outcome checks are the contract
_timed_call = row._timed_call  # noqa: SLF001 - the tests check the timing stages
_iter_controls = row._iter_controls  # noqa: SLF001 - the tests check resolution traversal

CATALOG = catalog(
    params=[{"id": "p-1", "label": "Parameter"}],
    meta={"props": [{"name": "marking", "value": "one"}]},
    groups=[
        group(
            "g-1",
            controls=[
                control(
                    "ac-1",
                    control(
                        "ac-1.1",
                        parts=[
                            {
                                "id": "ac-1.1_smt",
                                "name": "statement",
                                "prose": "P",
                            }
                        ],
                        props=[{"name": "label", "value": "one"}],
                    ),
                    parts=[{"id": "ac-1_smt", "name": "statement", "prose": "P"}],
                )
            ],
        ),
        group(
            "g-2",
            controls=[
                control(
                    "ac-2",
                    links=[{"href": "#ac-1", "rel": "related"}],
                    parts=[{"id": "ac-2_smt", "name": "statement", "prose": "P"}],
                )
            ],
        ),
    ],
    **{
        "back-matter": {
            "resources": [
                {"uuid": "00000000-0000-4000-8000-000000000011", "title": "R1"},
                {"uuid": "00000000-0000-4000-8000-000000000012", "title": "R2"},
            ]
        }
    },
)


def _parsed_catalog() -> ob.OscalDocument:
    return ob.parse_oscal(encode(CATALOG))


def _payload(directory: Path) -> dict[str, object]:
    path = directory / "catalog.json"
    path.write_bytes(encode(CATALOG))
    parsed = _parsed_catalog()
    return {
        "mode": "time",
        "operation": "load",
        "format": "json",
        "input": "catalog",
        "paths": {"catalog": str(path)},
        "expected": {"counts": row.count_model(parsed)},
        "samples": 10,
        "timestamp": row.TIMESTAMP,
    }


def test_count_walk_reads_aliases_at_every_depth_and_honors_skip() -> None:
    """PBR-005: the object-model count includes nested members and skips named ones."""
    counts = row.count_model(_parsed_catalog())
    assert counts == {
        "groups": 2,
        "controls": 3,
        "params": 1,
        "parts": 3,
        "props": 2,
        "links": 1,
        "resources": 2,
    }

    without_controls = row.count_model(_parsed_catalog(), skip=("controls",))
    assert without_controls["controls"] == 0
    assert without_controls["parts"] == 0
    assert without_controls["props"] == 1
    assert without_controls["groups"] == 2

    from_dict = row.count_model(
        {
            "groups": [
                {
                    "controls": [
                        {"controls": [{"id": "ac-1.1"}]},
                        {"id": "ac-2"},
                    ]
                }
            ],
            "metadata": {"props": [{"name": "marking", "value": "one"}]},
        }
    )
    assert from_dict["groups"] == 1
    assert from_dict["controls"] == 3
    assert from_dict["props"] == 1


def test_identifier_hash_sorts_unique_values_and_uses_line_feeds() -> None:
    """PBR-005: the control identifier hash follows PROF-004."""
    assert (
        row.hash_control_ids(["ac-2", "ac-1", "ac-2"])
        == row.hashlib.sha256(b"ac-1\nac-2\n").hexdigest()
    )


def test_warmup_and_batch_rules_use_the_call_times() -> None:
    """PBR-005: warm-up needs three calls and one second, and short calls batch."""
    assert row.warmups_needed([600_000_000, 600_000_000, 1]) == 3
    assert row.warmups_needed([1_000_000] * 1000) == 1000
    assert row.warmups_needed([5_000_000_000, 1, 1]) == 3
    with pytest.raises(ValueError, match="did not reach"):
        row.warmups_needed([1, 1])

    assert row.batch_size_for(50_000_000) == 1
    assert row.batch_size_for(49_000_000) == 2
    assert row.batch_size_for(1_000_000) == 50
    with pytest.raises(ValueError, match="must be positive"):
        row.batch_size_for(0)
    with pytest.raises(ValueError, match="must be positive"):
        row.batch_size_for(-1)


def test_current_and_peak_resident_memory_are_positive_bytes() -> None:
    """PBR-005: the platform readers return current and peak resident bytes."""
    current = row.current_rss_bytes()
    peak = row.peak_rss_bytes()
    assert current > 0
    assert peak > 0
    assert peak >= current


def test_row_processes_report_time_and_memory(tmp_path: Path) -> None:
    """PBR-005: one time process and one memory process measure a load row."""
    payload = _payload(tmp_path)
    script = (
        Path(__file__).resolve().parent.parent / "scripts" / "perf_benchmark_row.py"
    )

    time_run = subprocess.run(  # noqa: S603  # nosec B603 - this test starts its own row script
        [sys.executable, str(script), json.dumps(payload)],
        capture_output=True,
        check=False,
        cwd=script.parent.parent,
    )
    assert time_run.returncode == 0, time_run.stderr.decode()
    timed = json.loads(time_run.stdout)
    assert timed["outcome"] == "ok"
    assert len(timed["samplesMs"]) == 10
    assert timed["firstCallMs"] > 0
    assert timed["medianMs"] > 0
    assert timed["batchSize"] >= 1

    payload["mode"] = "memory"
    memory_run = subprocess.run(  # noqa: S603  # nosec B603 - this test starts its own row script
        [sys.executable, str(script), json.dumps(payload)],
        capture_output=True,
        check=False,
        cwd=script.parent.parent,
    )
    assert memory_run.returncode == 0, memory_run.stderr.decode()
    measured = json.loads(memory_run.stdout)
    assert measured["outcome"] == "ok"
    assert measured["memory"]["beforeBytes"] > 0
    assert measured["memory"]["peakBytes"] >= measured["memory"]["beforeBytes"]


def test_load_calls_the_public_parser_of_each_format(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PBR-004: load calls the public parser of the row format on its bytes."""
    json_bytes = encode(CATALOG)
    yaml_bytes = ob.serialize_oscal_yaml(ob.parse_oscal(json_bytes)).encode()
    calls: list[tuple[str, bytes]] = []
    real_json = row.parse_oscal
    real_yaml = row.parse_oscal_yaml

    def json_spy(data: bytes) -> object:
        calls.append(("json", data))
        return real_json(data)

    def yaml_spy(data: bytes) -> object:
        calls.append(("yaml", data))
        return real_yaml(data)

    monkeypatch.setattr(row, "parse_oscal", json_spy)
    monkeypatch.setattr(row, "parse_oscal_yaml", yaml_spy)

    json_call = _operation_call(
        _operation_payload("load", "json"),
        {"catalog": json_bytes},
    )
    yaml_call = _operation_call(
        _operation_payload("load", "yaml"),
        {"catalog": yaml_bytes},
    )

    assert calls == []
    assert json_call() == ob.parse_oscal(json_bytes)
    assert yaml_call() == ob.parse_oscal(json_bytes)
    assert calls == [("json", json_bytes), ("yaml", yaml_bytes)]


def test_invalid_load_returns_only_parse_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PBR-004: load-invalid returns a parse error, not an unexpected failure."""
    payload = _operation_payload("load-invalid", "json")

    outcome = _operation_call(payload, {"catalog": b"{}"})()

    assert isinstance(outcome, ob.OscalParseError)
    assert outcome.errors

    yaml_payload = _operation_payload("load-invalid", "yaml")
    yaml_outcome = _operation_call(yaml_payload, {"catalog": b"catalog: ["})()
    assert isinstance(yaml_outcome, ob.OscalParseError)
    assert yaml_outcome.errors

    def fail_parse(_data: bytes) -> object:
        message = "unexpected parser failure"
        raise RuntimeError(message)

    monkeypatch.setattr(row, "parse_oscal", fail_parse)
    with pytest.raises(RuntimeError, match="unexpected parser failure"):
        _operation_call(payload, {"catalog": b"{}"})()


def test_yaml_resolution_preloads_profile_and_supplies_yaml_catalog_bytes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PBR-004: the YAML resolver gives the catalog YAML bytes for every URI."""
    profile_bytes = ob.serialize_oscal_yaml(
        ob.parse_oscal(encode(profile(include_all())))
    ).encode()
    catalog_bytes = ob.serialize_oscal_yaml(ob.parse_oscal(encode(CATALOG))).encode()
    parsed_profile = ob.parse_oscal_yaml(profile_bytes)
    payload = {
        "mode": "time",
        "operation": "resolve-profile",
        "format": "yaml",
        "input": "profile-low",
        "paths": {"profile-low": "profile-low.yaml", "catalog": "catalog.yaml"},
        "expected": {},
        "samples": 10,
        "timestamp": row.TIMESTAMP,
    }
    parse_calls: list[bytes] = []
    resolve_calls: list[tuple[object, str, str]] = []
    resolver_results: list[tuple[bytes, str]] = []
    real_yaml = row.parse_oscal_yaml

    def yaml_spy(data: bytes) -> object:
        parse_calls.append(data)
        return real_yaml(data)

    def fake_resolve(
        document: object,
        base_uri: str,
        resolver: object,
        timestamp: str,
    ) -> str:
        resolve_calls.append((document, base_uri, timestamp))
        first = "https://example.org/first.json"
        second = "https://example.org/second.json"
        resolver_results.extend([resolver(first), resolver(second)])  # type: ignore[operator]
        return "resolved"

    monkeypatch.setattr(row, "parse_oscal_yaml", yaml_spy)
    monkeypatch.setattr(row, "resolve_profile", fake_resolve)

    call = _operation_call(
        payload,
        {"profile-low": profile_bytes, "catalog": catalog_bytes},
    )

    assert parse_calls == [profile_bytes]
    assert resolve_calls == []
    assert call() == "resolved"
    assert resolve_calls == [(parsed_profile, row.BASE_URI, row.TIMESTAMP)]
    assert resolver_results == [
        (catalog_bytes, "https://example.org/first.json"),
        (catalog_bytes, "https://example.org/second.json"),
    ]


def test_failed_outcome_check_has_no_time_or_memory(tmp_path: Path) -> None:
    """PBR-005: an outcome-check failure holds no measurement."""
    payload = _payload(tmp_path)
    expected = payload["expected"]
    assert isinstance(expected, dict)
    expected["counts"]["controls"] += 1

    result = row.run_time(payload)

    assert result["outcome"] == "check-failed"
    assert "load counts differ" in result["outcomeNote"]
    assert set(result) == {"outcome", "outcomeNote"}


def test_invalid_load_time_reports_parse_error_count(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """PBR-008: errorsReported is the number of entries in the parse error."""
    path = tmp_path / "catalog-invalid.json"
    path.write_bytes(b"{}")
    payload = {
        "mode": "time",
        "operation": "load-invalid",
        "format": "json",
        "input": "catalog-invalid-early",
        "paths": {"catalog-invalid-early": str(path)},
        "expected": {},
        "samples": 10,
        "timestamp": row.TIMESTAMP,
    }
    real_timed_call = _timed_call
    timed_calls = 0

    def fast_warmup(call: object) -> tuple[int, object]:
        nonlocal timed_calls
        timed_calls += 1
        if timed_calls == 1:
            return real_timed_call(call)  # type: ignore[arg-type]
        return 600_000_000, call()  # type: ignore[operator]

    monkeypatch.setattr(row, "_timed_call", fast_warmup)

    result = row.run_time(payload)

    try:
        ob.parse_oscal(b"{}")
    except ob.OscalParseError as error:
        error_count = len(error.errors)
    else:  # pragma: no cover - the invalid input above always fails
        pytest.fail("the invalid input unexpectedly parsed")
    assert result["outcome"] == "ok"
    assert result["errorsReported"] == error_count
    assert len(result["samplesMs"]) == 10


def test_time_keeps_gc_defaults_and_collects_before_every_sample(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PBR-005: samples preserve the GC setting and collect before each sample."""
    collections: list[bool] = []
    was_enabled = row.gc.isenabled()

    def operation(_payload: object, _contents: object) -> object:
        def result() -> object:
            return object()

        return result

    monkeypatch.setattr(row, "_read_inputs", lambda _paths: {})
    monkeypatch.setattr(row, "_operation_call", operation)
    monkeypatch.setattr(row, "_validate_outcome", lambda _payload, _outcome: None)
    monkeypatch.setattr(
        row,
        "_timed_call",
        lambda _call: (600_000_000, object()),
    )
    monkeypatch.setattr(
        row.gc,
        "collect",
        lambda: collections.append(row.gc.isenabled()),
    )
    payload = _operation_payload("load", "json")
    payload["samples"] = 10

    result = row.run_time(payload)

    assert result["outcome"] == "ok"
    assert len(collections) == 10
    assert collections == [was_enabled] * 10
    assert row.gc.isenabled() is was_enabled


def test_time_error_paths_return_check_failed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """D9: first-call, warm-up and sample exceptions become check-failed."""
    monkeypatch.setattr(row, "_read_inputs", lambda _paths: {})
    monkeypatch.setattr(row, "_operation_call", lambda _payload, _contents: object())
    monkeypatch.setattr(row, "_validate_outcome", lambda _payload, _outcome: None)

    def first_failure(_call: object) -> tuple[int, object]:
        message = "first call failed"
        raise RuntimeError(message)

    monkeypatch.setattr(row, "_timed_call", first_failure)
    first = row.run_time(_operation_payload("load", "json"))
    assert first == {
        "outcome": "check-failed",
        "outcomeNote": "RuntimeError: first call failed",
    }

    timed_calls = 0

    def warmup_failure(_call: object) -> tuple[int, object]:
        nonlocal timed_calls
        timed_calls += 1
        if timed_calls == 1:
            return 1, object()
        message = "warm-up failed"
        raise RuntimeError(message)

    monkeypatch.setattr(row, "_timed_call", warmup_failure)
    warmup = row.run_time(_operation_payload("load", "json"))
    assert warmup == {
        "outcome": "check-failed",
        "outcomeNote": "RuntimeError: warm-up failed",
    }

    def sample_failure() -> object:
        message = "sample failed"
        raise RuntimeError(message)

    monkeypatch.setattr(
        row,
        "_operation_call",
        lambda _payload, _contents: sample_failure,
    )
    monkeypatch.setattr(
        row,
        "_timed_call",
        lambda _call: (600_000_000, object()),
    )
    sample = row.run_time(_operation_payload("load", "json"))
    assert sample == {
        "outcome": "check-failed",
        "outcomeNote": "RuntimeError: sample failed",
    }
    assert all("samplesMs" not in result for result in (first, warmup, sample))


def test_resolution_outcome_checks_reject_wrong_count_ids_and_contents() -> None:
    """PBR-005: resolution checks reject count, identifier and content changes."""
    source_catalog = catalog(
        controls=[
            control(
                "ac-1",
                parts=[{"id": "ac-1_smt", "name": "statement", "prose": "P"}],
                props=[{"name": "label", "value": "one"}],
                links=[{"href": "#ac-2", "rel": "related"}],
            )
        ]
    )
    profile_document = profile(include_all())
    outcome = ob.resolve_profile(
        ob.parse_oscal(encode(profile_document)),
        row.BASE_URI,
        lambda uri: (encode(source_catalog), uri),
        row.TIMESTAMP,
    )

    expected = _resolution_expected(outcome)
    payload = {"operation": "resolve-profile", "expected": expected}
    assert _validate_outcome(payload, outcome) is None

    wrong_count = _resolution_expected(outcome)
    wrong_count["controls"] += 1
    assert "control count differs" in _validate_outcome(
        {"operation": "resolve-profile", "expected": wrong_count},
        outcome,
    )

    wrong_ids = _resolution_expected(outcome)
    wrong_ids["controlIdsSha256"] = "0" * 64
    assert "identifiers differ" in _validate_outcome(
        {"operation": "resolve-profile", "expected": wrong_ids},
        outcome,
    )

    wrong_contents = _resolution_expected(outcome)
    wrong_contents["controlContents"]["parts"] += 1
    assert "contents differ" in _validate_outcome(
        {"operation": "resolve-profile", "expected": wrong_contents},
        outcome,
    )


def test_memory_failure_and_dispatch_omit_the_document(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """D5 and D9: memory failures are recoverable and never serialize a document."""
    payload = _operation_payload("load", "json")

    def fail_operation() -> object:
        message = "memory call failed"
        raise RuntimeError(message)

    monkeypatch.setattr(row, "_read_inputs", lambda _paths: {})
    monkeypatch.setattr(
        row,
        "_operation_call",
        lambda _payload, _contents: fail_operation,
    )
    failed = row.run_memory(payload)
    assert failed == {
        "outcome": "check-failed",
        "outcomeNote": "RuntimeError: memory call failed",
    }

    outcome = object()
    monkeypatch.setattr(
        row,
        "run_memory",
        lambda _payload: {
            "outcome": "ok",
            "memory": {"beforeBytes": 1, "peakBytes": 2},
            "_outcome": outcome,
        },
    )
    measured = row.run(dict(payload, mode="memory"))
    assert measured == {
        "outcome": "ok",
        "memory": {"beforeBytes": 1, "peakBytes": 2},
    }
    assert "_outcome" not in measured


def test_payload_and_cli_validation_reject_undefined_rows(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """D9: row payload and command-line validation reject undefined rows."""
    payload = _payload(tmp_path)
    assert row.validate_payload(payload) is payload

    cases = []

    def unknown_mode(value: dict[str, object]) -> None:
        value["mode"] = "other"

    def unknown_operation(value: dict[str, object]) -> None:
        value["operation"] = "other"

    def unknown_format(value: dict[str, object]) -> None:
        value["format"] = "xml"

    def missing_path(value: dict[str, object]) -> None:
        value["paths"] = {}

    def bad_paths(value: dict[str, object]) -> None:
        value["paths"] = {"catalog": 1}

    def missing_catalog(value: dict[str, object]) -> None:
        value["operation"] = "resolve-profile"
        value["input"] = "profile-low"
        value["paths"] = {"profile-low": "profile-low.yaml"}

    def bad_samples(value: dict[str, object]) -> None:
        value["samples"] = 9

    def boolean_samples(value: dict[str, object]) -> None:
        value["samples"] = True

    def bad_expected(value: dict[str, object]) -> None:
        value["expected"] = []

    def bad_timestamp(value: dict[str, object]) -> None:
        value["operation"] = "resolve-profile"
        value["paths"] = {"profile-low": "p.yaml", "catalog": "c.yaml"}
        value["timestamp"] = None

    cases.extend(
        [
            (unknown_mode, ValueError, "unknown mode"),
            (unknown_operation, ValueError, "unknown operation"),
            (unknown_format, ValueError, "unknown format"),
            (missing_path, ValueError, "paths has no entry"),
            (bad_paths, TypeError, "paths must be an object"),
            (missing_catalog, ValueError, "paths has no catalog"),
            (bad_samples, TypeError, "samples must be an integer"),
            (boolean_samples, TypeError, "samples must be an integer"),
            (bad_expected, TypeError, "expected must be an object"),
            (bad_timestamp, TypeError, "timestamp must be a string"),
        ]
    )
    for change, error_type, message in cases:
        candidate = dict(payload)
        candidate["paths"] = dict(payload["paths"])  # type: ignore[arg-type]
        change(candidate)
        with pytest.raises(error_type, match=message):
            row.validate_payload(candidate)

    assert row.main([]) == 1
    assert row.main(["{}", "{}"]) == 1
    assert row.main(["not JSON"]) == 1
    assert row.main(["[]"]) == 1
    error = capsys.readouterr().err
    assert "usage: perf_benchmark_row.py ROW_JSON" in error
    assert "row argument must be a JSON object" in error


def _operation_payload(operation: str, fmt: str) -> dict[str, Any]:
    """Build a row payload whose calls do not need input files."""
    return {
        "mode": "time",
        "operation": operation,
        "format": fmt,
        "input": "catalog",
        "paths": {"catalog": "catalog.json"},
        "expected": {},
        "samples": 10,
        "timestamp": row.TIMESTAMP,
    }


def _resolution_expected(outcome: object) -> dict[str, Any]:
    """Build the expected values that one resolved catalog actually has."""
    identifiers: list[str] = []
    totals = dict.fromkeys(row.CONTENT_NAMES, 0)
    for control_item in _iter_controls(outcome):
        identifier = getattr(control_item, "id", None)
        if isinstance(identifier, str):
            identifiers.append(identifier)
        counts = row.count_model(
            control_item,
            row.CONTENT_NAMES,
            skip=("controls",),
        )
        for name in row.CONTENT_NAMES:
            totals[name] += counts[name]
    return {
        "controls": len(set(identifiers)),
        "controlIdsSha256": row.hash_control_ids(identifiers),
        "controlContents": totals,
    }
