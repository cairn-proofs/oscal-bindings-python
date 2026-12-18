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

"""Tests for the constraint manifest that the package ships (#102).

The scenarios are those of the change spec ``constraint-manifest-data``. The
shipped file ``oscal_bindings/v1/constraints.json`` is a byte copy of
``manifest/<release>/constraints.json`` of the pinned spec artifact, written by
``hatch run generate`` (``scripts/ship_constraints.py``).
"""

from __future__ import annotations

import importlib.resources
import json
import pathlib
from typing import TYPE_CHECKING

from support import corpus
from support.scripts import load_script
from support.spec_artifact import ensure_spec_artifact

import oscal_bindings

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

ship = load_script("ship_constraints")
pin = load_script("spec_artifact")


def _shipped_bytes() -> bytes:
    """Read the shipped file the way an installed package does."""
    resource = importlib.resources.files("oscal_bindings.v1") / "constraints.json"
    return resource.read_bytes()


def _pinned_path() -> Path:
    constraints: Path = pin.artifact_paths(ensure_spec_artifact()).constraints
    return constraints


def test_shipped_data_equals_the_pinned_file() -> None:
    """The data equals the pinned file: the two files have the same bytes."""
    assert _shipped_bytes() == _pinned_path().read_bytes()


def test_shipped_release_is_the_release_of_the_package() -> None:
    """The release of the data is the release of the package."""
    manifest = json.loads(_shipped_bytes())
    assert manifest["oscal-release"] == oscal_bindings.__oscal_schema_version__
    assert manifest["oscal-release"] == pin.OSCAL_RELEASE


def test_shipped_data_loads_with_no_artifact_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A wheel with no spec artifact: the data needs no cache and no network."""

    def no_network(_url: str, **_kwargs: object) -> bytes:
        msg = "the package must make no network request"
        raise AssertionError(msg)

    monkeypatch.setattr(corpus, "_http_get", no_network)
    monkeypatch.setattr(pin, "CACHE_ROOT", tmp_path / "missing-cache")
    manifest = json.loads(_shipped_bytes())
    assert len(manifest["entries"]) > 0
    assert not (tmp_path / "missing-cache").exists()


def test_ship_copies_the_bytes(tmp_path: Path) -> None:
    """A generation writes the manifest of the source, byte for byte."""
    source = tmp_path / "source.json"
    source.write_bytes(b'{"format": 1, "entries": []}\r\n\x00')
    output = tmp_path / "constraints.json"
    output.write_bytes(b"old")
    assert ship.main(["--source", str(source), "--output", str(output)]) == 0
    assert output.read_bytes() == source.read_bytes()
    assert [p.name for p in tmp_path.iterdir() if p.name.startswith(".")] == []


def test_ship_copies_the_pinned_manifest(tmp_path: Path) -> None:
    """With no ``--source``, the step copies the manifest of the pinned artifact."""
    output = tmp_path / "constraints.json"
    output.write_bytes(b"old")
    assert ship.main(["--output", str(output)]) == 0
    assert output.read_bytes() == _pinned_path().read_bytes()


def test_a_failed_step_leaves_the_file_unchanged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A failed step: non-zero status, and the committed file is not changed."""
    output = tmp_path / "constraints.json"
    output.write_bytes(b"committed")
    status = ship.main(
        ["--source", str(tmp_path / "missing.json"), "--output", str(output)]
    )
    assert status == 1
    assert "missing.json" in capsys.readouterr().out
    assert output.read_bytes() == b"committed"
    assert [p.name for p in tmp_path.iterdir()] == ["constraints.json"]


def test_a_failed_write_leaves_the_file_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failure after the read removes the temporary file and keeps the output."""
    source = tmp_path / "source.json"
    source.write_bytes(b"new")
    output = tmp_path / "constraints.json"
    output.write_bytes(b"committed")

    def failing_replace(_self: object, _target: object) -> None:
        msg = "disk full"
        raise OSError(msg)

    monkeypatch.setattr(pathlib.Path, "replace", failing_replace)
    assert ship.main(["--source", str(source), "--output", str(output)]) == 1
    assert output.read_bytes() == b"committed"
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "constraints.json",
        "source.json",
    ]
