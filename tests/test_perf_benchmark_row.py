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

from support.profiles import catalog, control, encode, group
from support.scripts import load_script

import oscal_bindings as ob

row = load_script("perf_benchmark_row")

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

    assert row.batch_size_for(50_000_000) == 1
    assert row.batch_size_for(49_000_000) == 2
    assert row.batch_size_for(1_000_000) == 50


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
