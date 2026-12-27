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

"""Release provenance of the pipeline and the consumer page (issue #149).

The tests read ``build.yml`` and ``release.yml`` with ``yaml.safe_load``, the
pytest configuration of ``pyproject.toml``, and ``docs/provenance.md``. Each test
fails when the job graph, a step, or the page stops meeting its scenario. No
test calls ``gh`` or the network, because the CI test jobs have no release to
check.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
import yaml

if TYPE_CHECKING:
    from collections.abc import Mapping

ROOT = Path(__file__).resolve().parents[1]
BUILD_WORKFLOW = ROOT / ".github" / "workflows" / "build.yml"
RELEASE_WORKFLOW = ROOT / ".github" / "workflows" / "release.yml"
PROVENANCE_PAGE = ROOT / "docs" / "provenance.md"
REPOSITORY = "cairn-proofs/oscal-bindings-python"
SIGNER_WORKFLOW = f"{REPOSITORY}/.github/workflows/build.yml"


def _load_workflow(path: Path) -> dict[str, Any]:
    """Parse a workflow file. A missing file or invalid YAML fails the test."""
    return yaml.safe_load(path.read_text("utf-8"))


def _step(workflow: Mapping[str, Any], job: str, name: str) -> Mapping[str, Any]:
    """Return the step ``name`` of ``job``. A missing step fails with its name."""
    for step in workflow["jobs"][job]["steps"]:
        if step.get("name") == name:
            return step
    raise AssertionError(job, name)


def _steps_named(
    workflow: Mapping[str, Any], name: str
) -> list[tuple[str, Mapping[str, Any]]]:
    """Return the job name and the step for each step with the name ``name``."""
    return [
        (job_name, step)
        for job_name, job in workflow["jobs"].items()
        for step in job.get("steps", [])
        if step.get("name") == name
    ]


def _option(run: str, name: str) -> str:
    """Return the value of the long option ``name`` in a shell command."""
    match = re.search(rf"{re.escape(name)}\s+([^\s\\]+)", run)
    assert match is not None, f"{name} is missing from:\n{run}"
    return match.group(1)


def _fenced_blocks(text: str) -> list[str]:
    """Return the fenced code blocks of a Markdown page, without the fence markers."""
    return text.split("```")[1::2]


@pytest.mark.spec("SRF-022.01")
def test_pypi_gets_only_the_files_that_ci_built_and_signed() -> None:
    """The release workflow uploads the signed release assets, and nothing else."""
    release = _load_workflow(RELEASE_WORKFLOW)
    job = release["jobs"]["pypi-publish"]

    assert [step.get("name") for step in job["steps"]] == [
        "Download release assets",
        "Verify assets match the tag",
        "Verify build provenance",
        "Publish package distributions to PyPI",
    ]
    assert job["permissions"]["id-token"] == "write"
    assert job["environment"]["name"] == "pypi"

    verify_steps = _steps_named(release, "Verify build provenance")
    assert {job_name for job_name, _ in verify_steps} == {
        "pypi-publish",
        "pages-deploy",
    }
    for _, step in verify_steps:
        run = step["run"]
        assert "gh attestation verify" in run
        assert _option(run, "--repo") == REPOSITORY
        assert _option(run, "--signer-workflow") == SIGNER_WORKFLOW
        assert _option(run, "--source-ref") == '"refs/tags/$TAG"'
        assert _option(run, "--source-digest") == '"$digest"'

    build = _load_workflow(BUILD_WORKFLOW)
    attest = _step(build, "attest", "Attest build provenance")
    subject_paths = [
        line.strip()
        for line in attest["with"]["subject-path"].splitlines()
        if line.strip()
    ]
    assert subject_paths == ["dist/*.whl", "dist/*.tar.gz", "dist/api-docs.zip"]


@pytest.mark.spec("SRF-022.02")
def test_a_failed_or_cancelled_check_stops_the_release() -> None:
    """A failed or cancelled check stops the build, the attestation, and the release."""
    build = _load_workflow(BUILD_WORKFLOW)
    jobs = build["jobs"]

    assert jobs["build"]["needs"] == ["tag-check", "checks", "test"]
    assert jobs["attest"]["needs"] == "build"
    assert jobs["draft-release"]["needs"] == ["build", "attest"]

    for name in ("checks", "test"):
        assert "if" not in jobs[name]
        assert "continue-on-error" not in jobs[name]

    require = _step(build, "build", "Require upstream jobs")
    assert '*" failure "*|*" cancelled "*)' in require["run"]
    assert "exit 1" in require["run"]

    for name in ("attest", "draft-release"):
        condition = jobs[name]["if"]
        for status_function in ("always()", "failure()", "cancelled()"):
            assert status_function not in condition


@pytest.mark.spec("SRF-022.05")
def test_ci_runs_every_test_of_the_suite() -> None:
    """The CI test command and the pytest options select no subset of the tests."""
    build = _load_workflow(BUILD_WORKFLOW)
    job = build["jobs"]["test"]
    test_step = _step(build, "test", "Test")

    assert test_step["run"] == 'hatch test $COVER --python "$PYTHON"'
    assert "HATCH_TEST_ARGS" not in BUILD_WORKFLOW.read_text("utf-8")
    for env in (build.get("env"), job.get("env"), test_step.get("env")):
        assert "HATCH_TEST_ARGS" not in (env or {})

    with (ROOT / "pyproject.toml").open("rb") as stream:
        config = tomllib.load(stream)
    addopts = config["tool"]["pytest"]["ini_options"]["addopts"]
    for option in addopts:
        assert not option.startswith(("-k", "-m", "--deselect", "--ignore"))
    assert config["tool"]["pytest"]["ini_options"]["testpaths"] == ["tests"]

    hatch_test = config["tool"]["hatch"]["envs"]["hatch-test"]
    assert "HATCH_TEST_ARGS" not in hatch_test.get("env-vars", {})
    scripts = hatch_test["scripts"]
    assert scripts["run"] == "pytest{env:HATCH_TEST_ARGS:} {args}"
    assert scripts["run-cov"] == "coverage run -m pytest{env:HATCH_TEST_ARGS:} {args}"


@pytest.mark.spec("SRF-022.01")
def test_the_release_verifies_every_artifact_before_it_publishes() -> None:
    """Each published artifact is downloaded from the release and verified first."""
    release = _load_workflow(RELEASE_WORKFLOW)
    for job_name, artifacts in (
        ("pypi-publish", ("dist/*.whl", "dist/*.tar.gz")),
        ("pages-deploy", ("dist/api-docs.zip",)),
    ):
        job = release["jobs"][job_name]
        for step in job["steps"]:
            assert "if" not in step, f"{job_name}: {step.get('name')} can be skipped"
        verify = _step(release, job_name, "Verify build provenance")
        for artifact in artifacts:
            assert artifact in verify["run"]

    pypi_download = _step(release, "pypi-publish", "Download release assets")
    assert "gh release download" in pypi_download["run"]
    for pattern in ('--pattern "*.whl"', '--pattern "*.tar.gz"'):
        assert pattern in pypi_download["run"]

    docs_download = _step(release, "pages-deploy", "Download API docs")
    assert "gh release download" in docs_download["run"]
    assert '--pattern "api-docs.zip"' in docs_download["run"]

    publish = _step(release, "pypi-publish", "Publish package distributions to PyPI")
    assert publish["with"]["attestations"] is True


@pytest.mark.spec("SRF-022.03")
def test_the_page_gives_the_check_that_release_yml_runs() -> None:
    """The consumer page documents the repository and signer that the release checks."""
    release = _load_workflow(RELEASE_WORKFLOW)
    verify_runs = [
        step["run"] for _, step in _steps_named(release, "Verify build provenance")
    ]
    assert verify_runs

    page = PROVENANCE_PAGE.read_text("utf-8")
    blocks = _fenced_blocks(page)
    verify_blocks = [block for block in blocks if "gh attestation verify" in block]
    assert verify_blocks
    for block in verify_blocks:
        for run in verify_runs:
            assert f"--repo {_option(run, '--repo')}" in block
            assert f"--signer-workflow {_option(run, '--signer-workflow')}" in block
        assert "--source-ref refs/tags/v" in block

    download_blocks = [block for block in blocks if "gh release download" in block]
    assert download_blocks
    for block in download_blocks:
        for pattern in ("'*.whl'", "'*.tar.gz'", "'api-docs.zip'"):
            assert pattern in block

    assert "sourceRepositoryDigest" in page
    readme = (ROOT / "README.md").read_text("utf-8")
    assert f"https://github.com/{REPOSITORY}/blob/main/docs/provenance.md" in readme
    docs_index = (ROOT / "docs" / "README.md").read_text("utf-8")
    assert "[Release provenance](provenance.md)" in docs_index


@pytest.mark.spec("SRF-022.03")
def test_the_page_gives_the_tagged_commit_and_rejects_a_changed_file() -> None:
    """The page reads the repository, tag and commit, and states the digest check."""
    page = PROVENANCE_PAGE.read_text("utf-8")
    blocks = _fenced_blocks(page)

    json_blocks = [
        block
        for block in blocks
        if "gh attestation verify" in block and "--format json" in block
    ]
    assert json_blocks
    for block in json_blocks:
        assert "--jq" in block
        for field in (
            "sourceRepositoryURI",
            "sourceRepositoryRef",
            "sourceRepositoryDigest",
        ):
            assert field in block

    commit_blocks = [block for block in blocks if "gh api " in block]
    assert any(
        f"repos/{REPOSITORY}/commits/v<version>" in block and "--jq .sha" in block
        for block in commit_blocks
    )
    assert "Exit code 0" in page
    assert "one changed byte fails" in page
