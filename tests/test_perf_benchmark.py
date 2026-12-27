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
from typing import TYPE_CHECKING, Any

import pytest
from support.scripts import load_script

if TYPE_CHECKING:
    from pathlib import Path

perf_benchmark = load_script("perf_benchmark")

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


def _input_list(path: Path, data: bytes) -> None:
    """Write an input list whose catalog entry describes ``data``."""
    path.write_text(
        json.dumps(
            {
                "benchmarkVersion": "0.2.0",
                "inputs": [
                    {
                        "id": "catalog",
                        "files": {
                            "json": {
                                "bytes": len(data),
                                "sha256": hashlib.sha256(data).hexdigest(),
                            }
                        },
                    }
                ],
            }
        ),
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
    catalog = inputs_dir / "catalog.json"
    catalog.write_bytes(data)
    inputs_file = tmp_path / "inputs.json"
    _input_list(inputs_file, data)

    found = perf_benchmark.check_inputs(
        inputs_file,
        inputs_dir,
        [("catalog", "json")],
    )
    assert found == {("catalog", "json"): catalog}

    catalog.write_bytes(b"other bytes")
    with pytest.raises(perf_benchmark.PreflightError) as different:
        perf_benchmark.check_inputs(
            inputs_file,
            inputs_dir,
            [("catalog", "json")],
        )
    assert str(catalog) in str(different.value)

    catalog.unlink()
    with pytest.raises(perf_benchmark.PreflightError) as missing:
        perf_benchmark.check_inputs(
            inputs_file,
            inputs_dir,
            [("catalog", "json")],
        )
    assert str(catalog) in str(missing.value)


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
