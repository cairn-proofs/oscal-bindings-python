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

"""Tests for the benchmark controller.

The tests use a temporary git repository for the clone checks and small input
lists and schemas. They do not need the benchmark clone or a full run.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess  # nosec B404 - the clone tests build a temporary git repository
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import pytest
from support.scripts import load_script

if TYPE_CHECKING:
    from pathlib import Path

perf_benchmark = load_script("perf_benchmark")
_parse_args = perf_benchmark._parse_args  # noqa: SLF001 - the test checks the CLI contract

#: The pinned benchmark release, for the declared-value tests.
BENCHMARK_RELEASE = perf_benchmark.BENCHMARK_CONSTRAINTS_RELEASE
#: A release that differs from the benchmark, to check the partial value.
OTHER_RELEASE = "0.13.0+oscal.1.2.3"


def _git(repo: Path, *args: str) -> str:
    """Run one git command in the temporary test repository."""
    git = shutil.which("git")
    assert git is not None
    result = subprocess.run(  # noqa: S603  # nosec B603 - the test passes constant git arguments
        [git, "-C", str(repo), *args],
        capture_output=True,
        check=True,
    )
    return result.stdout.decode().strip()


def _repository(tmp_path: Path) -> tuple[Path, str]:
    """Create a git repository with one committed file and return its commit."""
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.name", "Test")
    _git(tmp_path, "config", "user.email", "test@example.org")
    (tmp_path / "tracked.txt").write_text("clean\n", encoding="utf-8")
    _git(tmp_path, "add", "tracked.txt")
    _git(tmp_path, "commit", "-m", "initial")
    return tmp_path, _git(tmp_path, "rev-parse", "HEAD")


def _write_input_list(
    path: Path,
    inputs: dict[str, dict[str, bytes]],
) -> None:
    """Write an input list that describes each given input and format."""
    entries = []
    for input_id, formats in inputs.items():
        files = {
            fmt: {
                "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
            for fmt, data in formats.items()
        }
        entries.append({"id": input_id, "files": files})
    path.write_text(
        json.dumps({"benchmarkVersion": "0.2.0", "inputs": entries}),
        encoding="utf-8",
    )


def test_declared_values_follow_operation_format_and_pin() -> None:
    """PBR-007 and PBR-010: declarations follow the checks the binding ran."""
    full = perf_benchmark.declared_values(
        "load",
        "json",
        pinned_version=BENCHMARK_RELEASE,
        constraints_release=BENCHMARK_RELEASE,
    )
    assert full["checks"] == {
        "duplicateKeys": "full",
        "structure": "full",
        "datatypes": "full",
        "constraints": "full",
    }
    assert "checksNote" not in full
    assert full["lazy"] is False
    assert full["threads"] == 1

    partial = perf_benchmark.declared_values(
        "load",
        "json",
        pinned_version=OTHER_RELEASE,
        constraints_release=BENCHMARK_RELEASE,
    )
    assert partial["checks"]["constraints"] == "partial"
    assert OTHER_RELEASE in partial["checksNote"]
    assert f"v{BENCHMARK_RELEASE}" in partial["checksNote"]

    invalid_json = perf_benchmark.declared_values(
        "load-invalid",
        "json",
        errors_reported=324,
    )
    assert invalid_json["checks"] == {
        "duplicateKeys": "none",
        "structure": "full",
        "datatypes": "full",
        "constraints": "none",
    }
    assert invalid_json["errorMode"] == "all"
    assert invalid_json["errorsReported"] == 324

    invalid_yaml = perf_benchmark.declared_values(
        "load-invalid",
        "yaml",
        errors_reported=1,
        yaml_version="6.0.3",
        with_libyaml=True,
    )
    assert invalid_yaml["checks"]["duplicateKeys"] == "full"
    assert invalid_yaml["outcomeNote"] == "PyYAML 6.0.3, with libyaml"

    without_libyaml = perf_benchmark.declared_values(
        "load",
        "yaml",
        yaml_version="6.0.3",
        with_libyaml=False,
    )
    assert without_libyaml["checks"]["duplicateKeys"] == "full"
    assert without_libyaml["outcomeNote"] == "PyYAML 6.0.3, without libyaml"

    resolved = perf_benchmark.declared_values("resolve-profile", "yaml")
    assert resolved["checks"] == {
        "duplicateKeys": "full",
        "structure": "full",
        "datatypes": "full",
        "constraints": "none",
    }
    assert resolved["outcomeNote"] == (
        f"PyYAML {perf_benchmark.yaml.__version__}, "
        f"{'with' if perf_benchmark.yaml.__with_libyaml__ else 'without'} libyaml"
    )


def test_rejection_counts_only_with_a_successful_load_of_that_format() -> None:
    """PBR-006: an invalid row has no measurements when its valid load fails."""
    rows: list[dict[str, Any]] = [
        {"operation": "load", "input": "catalog", "format": "json", "outcome": "ok"},
        {
            "operation": "load",
            "input": "catalog",
            "format": "yaml",
            "outcome": "check-failed",
        },
        {
            "operation": "load-invalid",
            "input": "catalog-invalid-early",
            "format": "json",
            "outcome": "ok",
            "inputSha256": "a" * 64,
            "checks": {"constraints": "none"},
            "firstCallMs": 1.0,
            "samplesMs": [1.0] * 10,
            "medianMs": 1.0,
            "memory": {"beforeBytes": 1, "peakBytes": 2},
        },
        {
            "operation": "load-invalid",
            "input": "catalog-invalid-early",
            "format": "yaml",
            "outcome": "ok",
            "inputSha256": "b" * 64,
            "checks": {"constraints": "none"},
            "firstCallMs": 1.0,
            "samplesMs": [1.0] * 10,
            "medianMs": 1.0,
            "memory": {"beforeBytes": 1, "peakBytes": 2},
        },
    ]

    perf_benchmark.apply_rejection_rule(rows)

    assert rows[2]["outcome"] == "ok"
    assert rows[2]["medianMs"] == 1.0
    assert rows[3]["outcome"] == "check-failed"
    assert rows[3]["inputSha256"] == "b" * 64
    assert "samplesMs" not in rows[3]
    assert "memory" not in rows[3]
    assert "checks" not in rows[3]
    assert "yaml" in rows[3]["outcomeNote"]


def test_clone_check_names_another_commit_and_a_changed_file(tmp_path: Path) -> None:
    """PBR-001: the clone check fails on a different commit or tracked change."""
    repo, commit = _repository(tmp_path)
    perf_benchmark.check_clone(repo, expected_commit=commit)

    with pytest.raises(perf_benchmark.PreflightError) as wrong_commit:
        perf_benchmark.check_clone(repo, expected_commit="0" * 40)
    assert commit in str(wrong_commit.value)
    assert "0" * 40 in str(wrong_commit.value)

    (repo / "tracked.txt").write_text("changed\n", encoding="utf-8")
    with pytest.raises(perf_benchmark.PreflightError) as changed:
        perf_benchmark.check_clone(repo, expected_commit=commit)
    assert "tracked.txt" in str(changed.value)


def test_input_check_names_a_missing_and_a_different_file(tmp_path: Path) -> None:
    """PBR-002: the input check names a missing file and a different hash."""
    data = b"catalog bytes"
    inputs_dir = tmp_path / "cache"
    inputs_dir.mkdir()
    catalog = inputs_dir / "catalog.yaml"
    profile = inputs_dir / "profile-high.json"
    catalog.write_bytes(data)
    profile.write_bytes(data)
    inputs_file = tmp_path / "inputs.json"
    _write_input_list(
        inputs_file,
        {"catalog": {"yaml": data}, "profile-high": {"json": data}},
    )
    needed = [("catalog", "yaml"), ("profile-high", "json")]

    found = perf_benchmark.check_inputs(inputs_file, inputs_dir, needed)
    assert found == {
        ("catalog", "yaml"): catalog,
        ("profile-high", "json"): profile,
    }

    catalog.write_bytes(b"other bytes")
    with pytest.raises(perf_benchmark.PreflightError) as different:
        perf_benchmark.check_inputs(inputs_file, inputs_dir, needed)
    assert str(catalog) in str(different.value)
    assert "SHA-256" in str(different.value)

    catalog.write_bytes(data)
    profile.unlink()
    with pytest.raises(perf_benchmark.PreflightError) as missing:
        perf_benchmark.check_inputs(inputs_file, inputs_dir, needed)
    assert str(profile) in str(missing.value)
    assert "missing" in str(missing.value)


def test_schema_check_reports_a_row_with_too_few_samples(tmp_path: Path) -> None:
    """PBR-009: result validation reports the instance path of each failure."""
    schema = tmp_path / "result.schema.json"
    schema.write_text(
        json.dumps(
            {
                "type": "object",
                "properties": {
                    "results": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "samplesMs": {
                                    "type": "array",
                                    "minItems": 10,
                                }
                            },
                        },
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    result = {"results": [{"samplesMs": [1.0] * 9}]}

    failures = perf_benchmark.validate_result(result, schema)

    assert len(failures) == 1
    assert "/results/0/samplesMs" in failures[0]


def test_row_inventory_and_required_inputs_cover_fourteen_rows() -> None:
    """PBR-002 and PBR-003: the row inventory has 14 rows and no XML."""
    assert perf_benchmark.FORMATS == ("json", "yaml")
    assert len(perf_benchmark.ROW_OPERATIONS) == 7
    assert [operation for operation, _ in perf_benchmark.ROW_OPERATIONS] == [
        "load",
        "load-invalid",
        "load-invalid",
        "load-invalid",
        "resolve-profile",
        "resolve-profile",
        "resolve-profile",
    ]

    required = perf_benchmark.required_input_files()
    expected = {
        (input_id, fmt)
        for _, input_id in perf_benchmark.ROW_OPERATIONS
        for fmt in perf_benchmark.FORMATS
    }
    assert len(required) == 14
    assert set(required) == expected
    assert len(set(required)) == len(required)
    assert {fmt for _, fmt in required} == {"json", "yaml"}


def test_resolution_payload_uses_profile_and_catalog_bytes_of_the_format(
    tmp_path: Path,
) -> None:
    """PBR-004: a resolution payload names the catalog of its format."""
    entries = _input_entries()
    profile = tmp_path / "profile-low.yaml"
    catalog = tmp_path / "catalog.yaml"
    paths = {
        ("profile-low", "yaml"): profile,
        ("catalog", "yaml"): catalog,
    }

    payload = perf_benchmark.row_payload(
        "resolve-profile",
        "profile-low",
        "yaml",
        mode="time",
        paths=paths,
        entries=entries,
        samples=10,
    )

    assert payload == {
        "mode": "time",
        "operation": "resolve-profile",
        "format": "yaml",
        "input": "profile-low",
        "paths": {"profile-low": str(profile), "catalog": str(catalog)},
        "expected": entries["profile-low"]["expected"],
        "samples": 10,
        "timestamp": perf_benchmark.TIMESTAMP,
    }

    load = perf_benchmark.row_payload(
        "load",
        "catalog",
        "json",
        mode="memory",
        paths={("catalog", "json"): tmp_path / "catalog.json"},
        entries=entries,
        samples=10,
    )
    assert set(load["paths"]) == {"catalog"}


def test_result_metadata_names_benchmark_commit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PBR-001: the result names the benchmark and tool commits."""
    monkeypatch.setattr(perf_benchmark.metadata, "version", lambda _name: "9.9.9")
    monkeypatch.setattr(
        perf_benchmark,
        "host_info",
        lambda: {
            "os": "test",
            "arch": "test",
            "cpu": "test",
            "cores": 1,
            "memoryBytes": 1,
        },
    )

    result = perf_benchmark.build_result(
        [],
        input_list={"benchmarkVersion": "0.2.0"},
        tool_commit="b" * 40,
        generated_at=datetime(2026, 12, 27, 10, 0, 0, 999999, tzinfo=UTC),
    )

    assert result["benchmarkVersion"] == "0.2.0"
    assert result["benchmarkCommit"] == perf_benchmark.BENCHMARK_COMMIT
    assert result["generatedAt"] == "2026-12-27T10:00:00Z"
    assert result["tool"] == {
        "name": "oscal-bindings",
        "version": "9.9.9",
        "url": "https://github.com/cairn-proofs/oscal-bindings-python",
        "commit": "b" * 40,
    }
    assert result["results"] == []


def test_main_runs_each_row_in_two_processes_and_writes_declared_order(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """PBR-003 and PBR-005: the controller runs both modes for every row."""
    calls: list[dict[str, Any]] = []

    def measured(payload: dict[str, Any]) -> dict[str, Any]:
        calls.append(dict(payload))
        if payload["mode"] == "memory":
            return {
                "outcome": "ok",
                "memory": {"beforeBytes": 10, "peakBytes": 20},
            }
        return _measured_result(payload)

    writes = _prepare_main(monkeypatch, tmp_path, measured)

    rc = perf_benchmark.main(
        [
            "--benchmark-dir",
            str(tmp_path / "benchmark"),
            "--output",
            str(tmp_path / "result.json"),
        ]
    )

    assert rc == 0
    assert len(writes) == 1
    assert writes[0][0] == tmp_path / "result.json"
    rows = writes[0][1]["results"]
    output_order = [
        (operation, input_id, fmt)
        for operation, input_id in perf_benchmark.ROW_OPERATIONS
        for fmt in perf_benchmark.FORMATS
    ]
    assert [(row["operation"], row["input"], row["format"]) for row in rows] == (
        output_order
    )
    assert len(rows) == 14
    assert sum(row["format"] == "json" for row in rows) == 7
    assert sum(row["format"] == "yaml" for row in rows) == 7
    assert all(row["outcome"] == "ok" for row in rows)
    assert all(row["memory"] == {"beforeBytes": 10, "peakBytes": 20} for row in rows)

    phases = {"load": 0, "load-invalid": 1, "resolve-profile": 2}
    execution_order = sorted(output_order, key=lambda item: phases[item[0]])
    expected_calls = [
        (*item, mode) for item in execution_order for mode in ("time", "memory")
    ]
    assert [
        (call["operation"], call["input"], call["format"], call["mode"])
        for call in calls
    ] == expected_calls


def test_main_keeps_recoverable_check_failures_without_measurements(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """PBR-005 and PBR-006: a failed check leaves no timing or memory value."""
    calls: list[dict[str, Any]] = []

    def measured(payload: dict[str, Any]) -> dict[str, Any]:
        calls.append(dict(payload))
        if (payload["input"], payload["format"], payload["mode"]) == (
            "catalog",
            "json",
            "time",
        ):
            return {"outcome": "check-failed", "outcomeNote": "wrong count"}
        if payload["mode"] == "memory":
            if payload["input"] == "catalog" and payload["format"] == "yaml":
                return {"outcome": "check-failed", "outcomeNote": "memory failed"}
            return {
                "outcome": "ok",
                "memory": {"beforeBytes": 10, "peakBytes": 20},
            }
        return _measured_result(payload)

    writes = _prepare_main(monkeypatch, tmp_path, measured)

    rc = perf_benchmark.main(
        [
            "--benchmark-dir",
            str(tmp_path / "benchmark"),
            "--output",
            str(tmp_path / "result.json"),
        ]
    )

    assert rc == 0
    rows = writes[0][1]["results"]
    assert len(rows) == 14
    loads = [row for row in rows if row["operation"] == "load"]
    assert [row["outcome"] for row in loads] == ["check-failed", "check-failed"]
    assert all("firstCallMs" not in row for row in loads)
    assert all("samplesMs" not in row for row in loads)
    assert all("memory" not in row for row in loads)

    invalid = [row for row in rows if row["operation"] == "load-invalid"]
    assert len(invalid) == 6
    assert all(row["outcome"] == "check-failed" for row in invalid)
    assert all(row["outcomeNote"].startswith("The load row in") for row in invalid)
    assert all("firstCallMs" not in row for row in invalid)
    assert all("samplesMs" not in row for row in invalid)
    assert all("memory" not in row for row in invalid)
    assert all("checks" not in row for row in invalid)

    modes = {(call["operation"], call["input"], call["format"]): [] for call in calls}
    for call in calls:
        key = (call["operation"], call["input"], call["format"])
        modes[key].append(call["mode"])
    assert modes[("load", "catalog", "json")] == ["time"]
    assert modes[("load", "catalog", "yaml")] == ["time", "memory"]
    assert modes[("resolve-profile", "profile-low", "json")] == [
        "time",
        "memory",
    ]


def test_main_preflight_failure_writes_no_result(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """PBR-001 and PBR-002: preflight failure writes no result file."""
    calls: list[str] = []

    def fail_clone(_benchmark_dir: Path) -> None:
        message = "benchmark clone is at another commit"
        raise perf_benchmark.PreflightError(message)

    monkeypatch.setattr(perf_benchmark, "check_platform", lambda: None)
    monkeypatch.setattr(perf_benchmark, "check_clone", fail_clone)
    monkeypatch.setattr(
        perf_benchmark,
        "run_row",
        lambda _payload: calls.append("row"),
    )
    monkeypatch.setattr(
        perf_benchmark,
        "write_result",
        lambda _path, _result: calls.append("write"),
    )
    output = tmp_path / "result.json"

    rc = perf_benchmark.main(
        ["--benchmark-dir", str(tmp_path), "--output", str(output)]
    )

    assert rc == 2
    assert calls == []
    assert not output.exists()
    assert "benchmark clone is at another commit" in capsys.readouterr().err


def test_main_row_process_failure_writes_no_result(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """D9: a fatal row-process failure writes no result file."""

    def fail_row(_payload: dict[str, Any]) -> dict[str, Any]:
        message = "row process exited with status 1: boom"
        raise perf_benchmark.RunnerError(message)

    writes = _prepare_main(monkeypatch, tmp_path, fail_row)
    output = tmp_path / "result.json"

    rc = perf_benchmark.main(
        [
            "--benchmark-dir",
            str(tmp_path / "benchmark"),
            "--output",
            str(output),
        ]
    )

    assert rc == 1
    assert writes == []
    assert not output.exists()
    assert "row process exited with status 1: boom" in capsys.readouterr().err


def test_main_schema_failure_writes_no_result(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """PBR-009: a schema failure writes no result file."""
    failures = [
        "result/results/0/samplesMs: [1.0] is too short",
        "result/results/1: required property 'memory' is missing",
    ]
    writes = _prepare_main(
        monkeypatch,
        tmp_path,
        lambda payload: (
            {
                "outcome": "ok",
                "memory": {"beforeBytes": 10, "peakBytes": 20},
            }
            if payload["mode"] == "memory"
            else _measured_result(payload)
        ),
        validate_result=lambda _result, _schema_path: failures,
    )
    output = tmp_path / "result.json"

    rc = perf_benchmark.main(
        [
            "--benchmark-dir",
            str(tmp_path / "benchmark"),
            "--output",
            str(output),
        ]
    )

    assert rc == 1
    assert writes == []
    assert not output.exists()
    error = capsys.readouterr().err
    assert all(failure in error for failure in failures)


def test_write_result_replaces_atomically_and_keeps_old_file_on_failure(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """D8: a failed atomic write leaves the earlier result in place."""
    output = tmp_path / "result.json"
    output.write_text("old result\n", encoding="utf-8")

    perf_benchmark.write_result(output, {"rows": [1]})

    assert output.read_text(encoding="utf-8") == '{\n  "rows": [\n    1\n  ]\n}\n'
    assert set(tmp_path.iterdir()) == {output}

    def fail_dump(*_args: object, **_kwargs: object) -> None:
        message = "disk full"
        raise OSError(message)

    monkeypatch.setattr(perf_benchmark.json, "dump", fail_dump)
    with pytest.raises(OSError, match="disk full"):
        perf_benchmark.write_result(output, {"rows": [2]})

    assert output.read_text(encoding="utf-8") == '{\n  "rows": [\n    1\n  ]\n}\n'
    assert set(tmp_path.iterdir()) == {output}


def test_command_line_rejects_missing_clone_and_too_few_samples(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """D9: argument errors exit with the command-line status."""
    with pytest.raises(SystemExit) as missing:
        _parse_args([])
    assert missing.value.code == 2

    with pytest.raises(SystemExit) as too_few:
        _parse_args(["--benchmark-dir", "benchmark", "--samples", "9"])
    assert too_few.value.code == 2

    with pytest.raises(SystemExit) as not_a_number:
        _parse_args(["--benchmark-dir", "benchmark", "--samples", "many"])
    assert not_a_number.value.code == 2

    args = _parse_args(["--benchmark-dir", "benchmark", "--samples", "10"])
    assert args.samples == 10
    error = capsys.readouterr().err
    assert "--benchmark-dir" in error
    assert "samples must be at least 10" in error
    assert "samples must be an integer" in error


def test_source_platform_and_input_list_failures_name_their_cause(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """D2 and D9: source, platform and input-list errors name their cause."""
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    _repository(repo_dir)
    source = repo_dir / "src" / "measured.txt"
    source.parent.mkdir()
    source.write_text("committed\n", encoding="utf-8")
    _git(repo_dir, "add", "src/measured.txt")
    _git(repo_dir, "commit", "-m", "add source")
    commit = _git(repo_dir, "rev-parse", "HEAD")

    assert perf_benchmark.check_source(repo_dir) == commit
    source.write_text("changed\n", encoding="utf-8")
    with pytest.raises(perf_benchmark.PreflightError) as changed:
        perf_benchmark.check_source(repo_dir)
    assert "src/measured.txt" in str(changed.value)

    monkeypatch.setattr(perf_benchmark.sys, "platform", "win32")
    with pytest.raises(perf_benchmark.PreflightError) as platform:
        perf_benchmark.check_platform()
    assert "win32" in str(platform.value)
    monkeypatch.setattr(perf_benchmark.sys, "platform", "darwin")
    assert perf_benchmark.check_platform() is None
    monkeypatch.setattr(perf_benchmark.sys, "platform", "linux")
    assert perf_benchmark.check_platform() is None

    lists = tmp_path / "lists"
    lists.mkdir()
    malformed = lists / "malformed.json"
    malformed.write_text("{", encoding="utf-8")
    with pytest.raises(perf_benchmark.PreflightError) as bad_json:
        perf_benchmark.read_input_list(malformed)
    assert str(malformed) in str(bad_json.value)

    not_object = lists / "list.json"
    not_object.write_text("[]", encoding="utf-8")
    with pytest.raises(perf_benchmark.PreflightError) as bad_shape:
        perf_benchmark.read_input_list(not_object)
    assert "not a JSON object" in str(bad_shape.value)

    with pytest.raises(perf_benchmark.PreflightError) as missing:
        perf_benchmark.read_input_list(lists / "missing.json")
    assert "missing.json" in str(missing.value)


def test_run_row_rejects_bad_process_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """D9: the controller rejects a row process with no JSON object."""
    result = subprocess.CompletedProcess(
        args=[],
        returncode=0,
        stdout=b'{"outcome":"ok"}',
        stderr=b"",
    )
    monkeypatch.setattr(
        perf_benchmark.subprocess,
        "run",
        lambda *_args, **_kwargs: result,
    )
    assert perf_benchmark.run_row({}) == {"outcome": "ok"}

    for failed, message in (
        (
            subprocess.CompletedProcess(
                args=[],
                returncode=3,
                stdout=b"",
                stderr=b"boom",
            ),
            "row process exited with status 3: boom",
        ),
        (
            subprocess.CompletedProcess(
                args=[],
                returncode=0,
                stdout=b"not JSON",
                stderr=b"",
            ),
            "row process wrote no JSON object",
        ),
        (
            subprocess.CompletedProcess(
                args=[],
                returncode=0,
                stdout=b"[]",
                stderr=b"",
            ),
            "row process wrote a JSON value that is not an object",
        ),
    ):
        monkeypatch.setattr(
            perf_benchmark.subprocess,
            "run",
            lambda *_args, _failed=failed, **_kwargs: _failed,
        )
        with pytest.raises(perf_benchmark.RunnerError) as caught:
            perf_benchmark.run_row({})
        assert message in str(caught.value)

    def fail_start(*_args: object, **_kwargs: object) -> object:
        message = "exec format error"
        raise OSError(message)

    monkeypatch.setattr(perf_benchmark.subprocess, "run", fail_start)
    with pytest.raises(perf_benchmark.RunnerError) as caught:
        perf_benchmark.run_row({})
    assert "cannot start row process" in str(caught.value)
    assert "exec format error" in str(caught.value)


def _input_entries() -> dict[str, dict[str, Any]]:
    """Build the benchmark input entries that the controller reads."""
    entries: dict[str, dict[str, Any]] = {}
    for _, input_id in perf_benchmark.ROW_OPERATIONS:
        files: dict[str, dict[str, Any]] = {}
        for fmt in perf_benchmark.FORMATS:
            data = f"{input_id}.{fmt}".encode()
            files[fmt] = {
                "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        entries[input_id] = {
            "id": input_id,
            "files": files,
            "expected": {
                "counts": {
                    "groups": 0,
                    "controls": 0,
                    "params": 0,
                    "parts": 0,
                    "props": 0,
                    "links": 0,
                    "resources": 0,
                },
                "controls": 0,
                "controlIdsSha256": hashlib.sha256(b"").hexdigest(),
                "controlContents": {
                    "params": 0,
                    "parts": 0,
                    "props": 0,
                    "links": 0,
                },
            },
        }
    return entries


def _measured_result(payload: dict[str, Any]) -> dict[str, Any]:
    """Build a successful timing result for a mocked row process."""
    result: dict[str, Any] = {
        "outcome": "ok",
        "firstCallMs": 1.0,
        "batchSize": 1,
        "samplesMs": [1.0] * payload["samples"],
        "medianMs": 1.0,
    }
    if payload["operation"] == "load-invalid":
        result["errorsReported"] = 1
    return result


def _prepare_main(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    run_row: Any,
    *,
    validate_result: Any = None,
) -> list[tuple[Path, dict[str, Any]]]:
    """Replace the external boundaries of ``main`` and collect written results."""
    entries = _input_entries()
    input_list = {"benchmarkVersion": "0.2.0", "inputs": list(entries.values())}
    paths = {
        (input_id, fmt): tmp_path / f"{input_id}.{fmt}"
        for input_id in entries
        for fmt in perf_benchmark.FORMATS
    }
    writes: list[tuple[Path, dict[str, Any]]] = []

    monkeypatch.setattr(perf_benchmark, "check_platform", lambda: None)
    monkeypatch.setattr(perf_benchmark, "check_clone", lambda _benchmark_dir: None)
    monkeypatch.setattr(perf_benchmark, "check_source", lambda: "c" * 40)
    monkeypatch.setattr(
        perf_benchmark,
        "read_input_list",
        lambda _path: input_list,
    )
    monkeypatch.setattr(
        perf_benchmark,
        "check_inputs",
        lambda _inputs_file, _inputs_dir, _needed: paths,
    )
    monkeypatch.setattr(perf_benchmark, "run_row", run_row)
    monkeypatch.setattr(
        perf_benchmark,
        "validate_result",
        validate_result or (lambda _result, _schema_path: []),
    )
    monkeypatch.setattr(
        perf_benchmark,
        "write_result",
        lambda path, result: writes.append((path, result)),
    )
    monkeypatch.setattr(perf_benchmark.metadata, "version", lambda _name: "9.9.9")
    monkeypatch.setattr(
        perf_benchmark,
        "host_info",
        lambda: {
            "os": "test",
            "arch": "test",
            "cpu": "test",
            "cores": 1,
            "memoryBytes": 1,
        },
    )
    return writes
