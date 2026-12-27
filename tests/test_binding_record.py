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

"""Tests for the record, the archive file, the hook and the sticker (#103, #128).

They test the rules of ``openspec/specs/binding-conformance-record`` of the change
``adopt-binding-templates-checker``. The test names, not the ``spec`` marker, name its
scenarios, because a new prefix enters the ledger only when the change is archived.

1. The record and the build pin hold one URL and one sha256 (PYB-001).
2. The pre-commit hook rejects an archive that differs from the pin (PYB-002).
3. The corpus result of the record lists the expected failures of the rules (PYB-003).
4. The README shows the sticker of the pinned archive (PYB-004).
5. The git-ignored default path of the archive file (PYB-005).
6. The binding checker of the pinned archive accepts the record.

The tests of the hook and the checker need Node.js 22 or later. They skip when it is
missing, and fail instead when the environment variable ``CI`` is set.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tarfile
import tomllib
from collections import Counter
from pathlib import Path

import pytest
from support.corpus_resolver import yaml_mismatch
from support.expected_failures import expected_detail_failures, expected_failures
from support.scripts import load_script
from support.spec_artifact import (
    SPEC_ARTIFACT,
    SPEC_ARTIFACT_SHA256,
    corpus_root,
    ensure_spec_artifact,
)

fetch_archive = load_script("fetch_archive")
REPO_ROOT = Path(__file__).resolve().parents[1]
RECORD_PATH = REPO_ROOT / "openspec" / "traceability.json"
HOOK_PATH = REPO_ROOT / ".githooks" / "pre-commit"
OWNER_REPO = "cairn-proofs/oscal-bindings-python"
BRANCH = "main"
MIN_NODE_MAJOR = 22

# (link target, image URL) of the badge, as docs/sticker.md of the pinned archive
# writes it. The README holds it as <a><img> in its centered badge row, because
# Markdown does not render inside that HTML block.
STICKER = (
    "https://github.com/cairn-proofs/oscal-bindings-specs",
    (
        "https://img.shields.io/badge/dynamic/json?url="
        "https%3A%2F%2Fraw.githubusercontent.com%2F"
        + OWNER_REPO.replace("/", "%2F")
        + f"%2F{BRANCH}%2Fopenspec%2Ftraceability.json"
        "&query=%24.badge&label=oscal-bindings-specs"
    ),
)
_BADGE_ROW = re.compile(r'<p align="center">(.*?)</p>', re.DOTALL)
_BADGE = re.compile(r'<a href="([^"]+)"><img alt="[^"]*" src="([^"]+)"></a>')


def _record() -> dict:
    return json.loads(RECORD_PATH.read_text("utf-8"))


def _require_node() -> str:
    """Return ``node``, or skip (fail when ``CI`` is set) without Node.js 22."""
    node = shutil.which("node")
    reason = "node is not on the PATH"
    if node is not None:
        result = subprocess.run(  # noqa: S603
            [node, "--version"], capture_output=True, text=True, check=False
        )
        match = re.fullmatch(r"v(\d+)\..*", result.stdout.strip())
        if match and int(match.group(1)) >= MIN_NODE_MAJOR:
            return node
        reason = f"node {result.stdout.strip()!r} is older than {MIN_NODE_MAJOR}"
    if os.environ.get("CI"):
        pytest.fail(reason)
    pytest.skip(reason)


def test_pyb_001_record_and_build_pin_agree() -> None:
    """PYB-001, scenarios 01, 02 and 04: the record and the build hold one pin."""
    pin = _record()["pin"]
    assert pin["archive"] == SPEC_ARTIFACT.url, (
        "pin.archive differs from the URL of SPEC_ARTIFACT in scripts/spec_artifact.py"
    )
    assert pin["sha256"] == SPEC_ARTIFACT_SHA256, (
        "pin.sha256 differs from SPEC_ARTIFACT_SHA256 of scripts/spec_artifact.py"
    )


def test_record_statuses_and_resolve_profile_citation_match_the_pin_move() -> None:
    """The 0.13.0 statuses and the PRR-051 citation follow design D3."""
    record = _record()
    statuses = record["requirements"]
    assert len(statuses) == 189
    assert Counter(statuses.values()) == {
        "implemented": 181,
        "not-implemented": 6,
        "not-offered": 2,
    }
    expected = {
        "PRS-025": "not-implemented",
        "PRS-026": "not-implemented",
        "PRS-027": "not-implemented",
        "PRR-051": "implemented",
        "PRR-052": "not-implemented",
        "PRR-053": "not-implemented",
        "SRF-022": "not-implemented",
        "REF-012": "not-offered",
        "SRF-020": "not-offered",
        "ERR-002": "implemented",
        "ERR-010": "implemented",
        "PRR-003": "implemented",
        "PRR-027": "implemented",
        "PRR-029": "implemented",
        "PRR-032": "implemented",
        "PRR-033": "implemented",
        "PRR-038": "implemented",
        "PRR-041": "implemented",
        "PRR-046": "implemented",
        "REF-009": "implemented",
    }
    assert {ident: statuses[ident] for ident in expected} == expected
    assert all(
        statuses[f"YML-{number:03d}"] == "implemented" for number in range(2, 11)
    )

    resolve_profile = next(
        entry for entry in record["operations"] if entry["name"] == "resolve_profile"
    )
    cited = resolve_profile["requirements"]
    assert cited[cited.index("PRR-050") + 1] == "PRR-051"


@pytest.mark.spec("SRF-018.01")
def test_pyb_003_corpus_expected_lists_the_expected_failures() -> None:
    """PYB-003, scenario 01: ``corpus.expected`` holds each case that a rule selects."""
    cases = json.loads((corpus_root() / "cases.json").read_text("utf-8"))["cases"]
    corpus = _record()["corpus"]
    run = [case for case in cases if not yaml_mismatch(case)]
    assert corpus["cases"] == len(cases)
    assert sorted(corpus["expected"]) == sorted(
        set(expected_failures(run)) | set(expected_detail_failures(run))
    )
    assert corpus["failed"] == []


def test_pyb_004_02_no_second_pin_file() -> None:
    """PYB-004, scenario 02: the repository holds no ``spec-pin.json``."""
    assert not (REPO_ROOT / "spec-pin.json").exists()


def test_pyb_004_01_readme_badge_row_starts_with_the_sticker() -> None:
    """PYB-004, scenario 01: the first badge reads ``$.badge`` of the record."""
    readme = (REPO_ROOT / "README.md").read_text("utf-8")
    row = _BADGE_ROW.search(readme)
    assert row is not None
    badges = _BADGE.findall(row.group(1))
    assert badges[0] == STICKER
    assert not any("spec-pin.json" in image for _, image in badges)


def _matching_archive(tmp_path: Path) -> tuple[Path, str]:
    """Build a small archive with the pinned shape and a stub binding checker.

    The hook checks only the archive hash and the presence of the checker. The
    stub lets a test observe the checker call without the real artifact.
    """
    root = tmp_path / "archive-root"
    checker = root / "templates" / "binding" / "bin" / "check-binding.mjs"
    checker.parent.mkdir(parents=True)
    checker.write_text(
        'import fs from "node:fs";\n'
        'fs.writeFileSync(process.env.HOOK_TEST_CHECKER_CALLED, "checker ran\\n");\n'
        'console.log("stub binding checker: ok");\n',
        encoding="utf-8",
    )
    archive = tmp_path / "matching-archive.tar.gz"
    with tarfile.open(archive, "w:gz") as bundle:
        bundle.add(root, arcname="spec")
    return archive, hashlib.sha256(archive.read_bytes()).hexdigest()


def _run_hook(
    tmp_path: Path,
    archive: Path | None,
    *,
    pin_sha256: str | None = None,
    staged_ledger: bool = False,
    with_openspec: bool = True,
) -> tuple[subprocess.CompletedProcess[str], Path, Path]:
    """Run the pre-commit hook in a temporary repository whose record is staged.

    ``archive`` is the value of ``OSCAL_SPECS_ARCHIVE``, or ``None`` to leave the
    variable out of the environment. ``pin_sha256`` replaces the pin in the staged
    record, so a synthetic archive can match. ``staged_ledger`` adds
    ``openspec/spec-ids.yaml`` to the index. With ``with_openspec`` false, no
    directory of the ``PATH`` holds an ``openspec`` executable.

    A stub ``openspec`` records each call in the first returned path, and the
    checker of a synthetic archive records each call in the second returned path.
    """
    _require_node()
    repo = tmp_path / "repo"
    record_dir = repo / "openspec"
    record_dir.mkdir(parents=True)
    pin = {
        "archive": SPEC_ARTIFACT.url,
        "sha256": _record()["pin"]["sha256"] if pin_sha256 is None else pin_sha256,
    }
    (record_dir / "traceability.json").write_text(
        json.dumps({"pin": pin}), encoding="utf-8"
    )
    if staged_ledger:
        (record_dir / "spec-ids.yaml").write_text(
            "prefixes: {}\nretired: []\n", encoding="utf-8"
        )
    stub_dir = tmp_path / "bin"
    stub_dir.mkdir()
    called = tmp_path / "openspec-called"
    checker_called = tmp_path / "checker-called"
    if with_openspec:
        stub = stub_dir / "openspec"
        stub.write_text(
            '#!/bin/sh\ntouch "$HOOK_TEST_OPENSPEC_CALLED"\n', encoding="utf-8"
        )
        stub.chmod(stub.stat().st_mode | stat.S_IXUSR)
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("GIT_") and key != "OSCAL_SPECS_ARCHIVE"
    }
    if with_openspec:
        env["PATH"] = f"{stub_dir}{os.pathsep}{env['PATH']}"
    else:
        env["PATH"] = os.pathsep.join(
            entry
            for entry in env["PATH"].split(os.pathsep)
            if entry and not (Path(entry) / "openspec").exists()
        )
    env["HOOK_TEST_OPENSPEC_CALLED"] = str(called)
    env["HOOK_TEST_CHECKER_CALLED"] = str(checker_called)
    if archive is not None:
        env["OSCAL_SPECS_ARCHIVE"] = str(archive)
    git = shutil.which("git")
    assert git is not None
    subprocess.run([git, "init", "-q"], cwd=repo, env=env, check=True)  # noqa: S603
    subprocess.run(  # noqa: S603
        [git, "add", "openspec/traceability.json"], cwd=repo, env=env, check=True
    )
    if staged_ledger:
        subprocess.run(  # noqa: S603
            [git, "add", "openspec/spec-ids.yaml"], cwd=repo, env=env, check=True
        )
    result = subprocess.run(  # noqa: S603
        ["sh", str(HOOK_PATH)],  # noqa: S607
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    return result, called, checker_called


def test_pyb_002_01_hook_rejects_an_archive_that_differs_from_the_pin(
    tmp_path: Path,
) -> None:
    """PYB-002, scenario 01: the hook exits non-zero and runs no other check."""
    changed = b"bytes that are not the pinned archive"
    archive = tmp_path / "archive.tar.gz"
    archive.write_bytes(changed)
    result, called, checker_called = _run_hook(tmp_path, archive)
    assert result.returncode != 0
    assert hashlib.sha256(changed).hexdigest() in result.stderr
    assert _record()["pin"]["sha256"] in result.stderr
    assert SPEC_ARTIFACT.url in result.stderr
    assert not called.exists(), "the hook ran a check after the hash check failed"
    assert not checker_called.exists()


def test_pyb_002_03_hook_rejects_a_commit_when_the_variable_is_not_set(
    tmp_path: Path,
) -> None:
    """PYB-002, scenario 03: the hook names the variable and runs no other check."""
    result, called, checker_called = _run_hook(tmp_path, None)
    assert result.returncode != 0
    assert "OSCAL_SPECS_ARCHIVE" in result.stderr
    assert not called.exists(), "the hook ran a check without an archive file"
    assert not checker_called.exists()


def test_pyb_002_hook_rejects_a_variable_that_names_no_file(tmp_path: Path) -> None:
    """PYB-002: a path with no file fails like an unset variable."""
    result, called, checker_called = _run_hook(tmp_path, tmp_path / "missing.tar.gz")
    assert result.returncode != 0
    assert "OSCAL_SPECS_ARCHIVE" in result.stderr
    assert not called.exists()
    assert not checker_called.exists()


def test_pyb_002_02_matching_archive_runs_the_checker_and_openspec(
    tmp_path: Path,
) -> None:
    """PYB-002.02: a matching archive runs the checker and OpenSpec."""
    archive, digest = _matching_archive(tmp_path)
    result, called, checker_called = _run_hook(
        tmp_path, archive, pin_sha256=digest, staged_ledger=True
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert checker_called.exists(), "the hook did not run the binding checker"
    assert called.exists(), "the hook did not run openspec validate"


def test_hook_without_a_staged_ledger_needs_no_openspec(tmp_path: Path) -> None:
    """A matching archive with no staged ledger needs no OpenSpec executable."""
    archive, digest = _matching_archive(tmp_path)
    result, called, checker_called = _run_hook(
        tmp_path, archive, pin_sha256=digest, with_openspec=False
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert checker_called.exists(), "the hook did not run the binding checker"
    assert not called.exists(), "the hook ran openspec without a staged ledger"


def test_hook_staged_ledger_requires_openspec(tmp_path: Path) -> None:
    """A staged ledger makes a missing OpenSpec executable a failed check."""
    archive, digest = _matching_archive(tmp_path)
    result, called, checker_called = _run_hook(
        tmp_path,
        archive,
        pin_sha256=digest,
        staged_ledger=True,
        with_openspec=False,
    )
    assert result.returncode != 0
    assert "openspec is not on the PATH" in result.stderr
    assert "openspec/spec-ids.yaml" in result.stderr
    assert not called.exists()
    assert not checker_called.exists(), "the hook ran the checker before OpenSpec"


@pytest.mark.spec(
    "SRF-010.02",
    "SRF-016.01",
    "SRF-016.03",
    "SRF-016.04",
    "SRF-017.01",
    "SRF-019.01",
    "SRF-019.02",
    "SRF-019.03",
)
def test_the_pinned_checker_accepts_the_record() -> None:
    """The binding checker of the pinned archive exits 0 on this repository."""
    node = _require_node()
    store = ensure_spec_artifact()
    checker = store / "templates" / "binding" / "bin" / "check-binding.mjs"
    result = subprocess.run(  # noqa: S603
        [node, str(checker), "--contract-store", str(store)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_pyb_005_03_git_ignores_the_default_archive_path() -> None:
    """PYB-005, scenario 03: the default path is in the repository and ignored."""
    mise = tomllib.loads((REPO_ROOT / "mise.toml").read_text("utf-8"))
    value = mise["env"]["OSCAL_SPECS_ARCHIVE"]
    assert value.startswith("{{config_root}}/")
    relative = value.removeprefix("{{config_root}}/")
    assert not Path(relative).is_absolute()
    assert ".." not in Path(relative).parts
    git = shutil.which("git")
    assert git is not None
    result = subprocess.run(  # noqa: S603
        [git, "check-ignore", "--quiet", relative],
        cwd=REPO_ROOT,
        check=False,
    )
    assert result.returncode == 0, f"git does not ignore {relative}"
    # The task writes the file that the variable names.
    assert REPO_ROOT / relative == fetch_archive.DEFAULT_DESTINATION
