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

"""Example and edge-case tests for the license header check (`scripts/headers.py`).

The tests run the check on fixture trees in temporary git repositories, so they
do not depend on the headers of this repository's own files. The one exception
is the generated `models.py`, whose start the last test pins.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from support.scripts import load_script

if TYPE_CHECKING:
    from collections.abc import Mapping
    from types import ModuleType

headers: ModuleType = load_script("headers")

REPO_ROOT = Path(__file__).resolve().parent.parent
MODELS_PATH = REPO_ROOT / "src" / "oscal_bindings" / "v1" / "models.py"

HASH_HEADER: str = headers.render(headers.Style.HASH)
SLASH_HEADER: str = headers.render(headers.Style.SLASH)
SHEBANG = "#!/bin/sh\n"

#: A fixture third-party prefix. The module has none of its own.
THIRD_PARTY = ("vendor/",)


def _git(root: Path, *args: str) -> None:
    git = shutil.which("git")
    if git is None:
        pytest.skip("git is not on the PATH")
    subprocess.run(  # noqa: S603
        [git, "-C", str(root), *args], check=True, capture_output=True
    )


def _write(root: Path, rel: str, content: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content.encode("utf-8"))


def _make_repo(root: Path, files: Mapping[str, str]) -> Path:
    """Create a git repository at ``root`` that tracks exactly ``files``."""
    _git(root, "init", "--quiet")
    for rel, content in files.items():
        _write(root, rel, content)
    if files:
        _git(root, "add", "--", *files)
    return root


def _snapshot(root: Path, rels: Mapping[str, str]) -> dict[str, bytes]:
    return {rel: (root / rel).read_bytes() for rel in rels}


def _run(root: Path, *, fix_mode: bool = False) -> int:
    return int(
        headers.run(
            root,
            fix_mode=fix_mode,
            third_party_paths=THIRD_PARTY,
        )
    )


# --- Requirement 1.4: a non-empty line directly after the header -------------


@pytest.mark.parametrize("style", [headers.Style.HASH, headers.Style.SLASH])
def test_non_empty_line_after_header_fails(style: object) -> None:
    header = headers.render(style)
    assert not headers.check(header + "x = 1\n", style)
    assert not headers.check(header + " \nx = 1\n", style)


@pytest.mark.parametrize("style", [headers.Style.HASH, headers.Style.SLASH])
def test_empty_line_or_end_of_file_after_header_passes(style: object) -> None:
    header = headers.render(style)
    assert headers.check(header + "\nx = 1\n", style)
    assert headers.check(header, style)


def test_non_empty_line_after_header_fails_the_run_and_names_the_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    files = {
        "good.py": HASH_HEADER + "\nx = 1\n",
        "glued.py": HASH_HEADER + "x = 1\n",
    }
    root = _make_repo(tmp_path, files)

    assert _run(root) == 1

    err = capsys.readouterr().err
    assert "glued.py" in err
    assert "good.py" not in err


# --- Requirements 1.2 and 1.5: the failure output ----------------------------


def test_failure_output_names_each_file_and_prints_each_style_in_use(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    files = {
        "ok.py": HASH_HEADER + "\nx = 1\n",
        "no_header.py": "x = 1\n",
        "scripts/no_header.sh": SHEBANG + "echo hi\n",
        "pkg/no_header.go": "package pkg\n",
    }
    root = _make_repo(tmp_path, files)

    assert _run(root) == 1

    err = capsys.readouterr().err
    for name in ("no_header.py", "scripts/no_header.sh", "pkg/no_header.go"):
        assert name in err
    assert "ok.py" not in err
    assert HASH_HEADER.rstrip("\n") in err
    assert SLASH_HEADER.rstrip("\n") in err


def test_failure_output_prints_only_the_styles_in_use(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _make_repo(tmp_path, {"no_header.py": "x = 1\n"})

    assert _run(root) == 1

    err = capsys.readouterr().err
    assert HASH_HEADER.rstrip("\n") in err
    assert SLASH_HEADER.rstrip("\n") not in err


def test_passing_run_prints_nothing_to_stderr(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _make_repo(tmp_path, {"ok.py": HASH_HEADER + "\nx = 1\n"})

    assert _run(root) == 0

    assert capsys.readouterr().err == ""


# --- Requirements 2.1 and 2.2: the classification table ----------------------


@pytest.mark.parametrize("ext", [".ts", ".js", ".mjs", ".cjs", ".go", ".dfy"])
def test_slash_extensions_are_owned_with_the_slash_style(ext: str) -> None:
    found = headers.classify(f"src/file{ext}", "")
    assert found.kind is headers.Kind.OWNED
    assert found.style is headers.Style.SLASH


@pytest.mark.parametrize("ext", [".py", ".sh"])
def test_hash_extensions_are_owned_with_the_hash_style(ext: str) -> None:
    found = headers.classify(f"src/file{ext}", "")
    assert found.kind is headers.Kind.OWNED
    assert found.style is headers.Style.HASH


def test_extensionless_shebang_file_is_owned_with_the_hash_style() -> None:
    found = headers.classify(".githooks/pre-commit", SHEBANG)
    assert found.kind is headers.Kind.OWNED
    assert found.style is headers.Style.HASH


def test_extensionless_file_without_a_shebang_is_out_of_scope() -> None:
    assert headers.classify("Makefile", "all:\n").kind is headers.Kind.OUT_OF_SCOPE
    assert headers.classify("NOTICE", "").kind is headers.Kind.OUT_OF_SCOPE


@pytest.mark.parametrize("path", ["README.md", "data/x.json", "pyproject.toml"])
def test_other_extensions_are_out_of_scope(path: str) -> None:
    assert headers.classify(path, "").kind is headers.Kind.OUT_OF_SCOPE


@pytest.mark.parametrize(
    "path",
    [".claude/agents/a.py", ".kiro/steering/s.sh", ".agents/x.js", ".mise/t.py"],
)
def test_excluded_path_files_are_excluded(path: str) -> None:
    assert headers.classify(path, "").kind is headers.Kind.EXCLUDED


def test_third_party_path_file_is_third_party_through_the_keyword_override() -> None:
    assert headers.classify("vendor/lib.js", "").kind is headers.Kind.OWNED
    found = headers.classify("vendor/lib.js", "", third_party_paths=THIRD_PARTY)
    assert found.kind is headers.Kind.THIRD_PARTY


def test_excluded_paths_keyword_override_replaces_the_default() -> None:
    found = headers.classify("gen/x.py", "", excluded_paths=("gen/",))
    assert found.kind is headers.Kind.EXCLUDED
    assert headers.classify(".claude/x.py", "", excluded_paths=("gen/",)).kind is (
        headers.Kind.OWNED
    )


# --- Requirement 2.3: the Copyright_Line in a third-party file ---------------


def test_third_party_file_with_the_copyright_line_fails_and_is_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    files = {
        "vendor/claims.js": f"// {headers.COPYRIGHT_LINE}\nvar a = 1;\n",
        "vendor/clean.js": "var b = 2;\n",
    }
    root = _make_repo(tmp_path, files)

    assert _run(root) == 1

    err = capsys.readouterr().err
    assert "vendor/claims.js" in err
    assert "vendor/clean.js" not in err


def test_third_party_files_without_the_copyright_line_pass(tmp_path: Path) -> None:
    root = _make_repo(
        tmp_path,
        {"vendor/clean.js": "// Copyright 2020 Someone Else\nvar b = 2;\n"},
    )

    assert _run(root) == 0


# --- Requirements 3.1 and 3.6: fix mode on a fixture tree --------------------


def test_fix_mode_inserts_into_owned_files_and_leaves_the_others_alone(
    tmp_path: Path,
) -> None:
    owned = {
        "pkg/mod.py": "x = 1\n",
        "web/app.ts": "export const a = 1;\n",
        "bin/tool": SHEBANG + "echo hi\n",
        "tools/run.sh": SHEBANG + "echo hi\n",
        "empty.py": "",
    }
    untouched = {
        ".claude/agents/a.py": "x = 1\n",
        ".kiro/steering/s.sh": "echo hi\n",
        "vendor/lib.js": "var a = 1;\n",
        "vendor/vendored.py": "y = 2\n",
        "README.md": "# Title\n",
        "Makefile": "all:\n",
    }
    root = _make_repo(tmp_path, {**owned, **untouched})
    before = _snapshot(root, untouched)

    assert _run(root, fix_mode=True) == 0

    assert (root / "pkg/mod.py").read_text("utf-8") == HASH_HEADER + "\nx = 1\n"
    assert (root / "web/app.ts").read_text("utf-8") == (
        SLASH_HEADER + "\nexport const a = 1;\n"
    )
    for rel in ("bin/tool", "tools/run.sh"):
        assert (root / rel).read_text("utf-8") == (
            SHEBANG + HASH_HEADER + "\necho hi\n"
        )
    assert (root / "empty.py").read_text("utf-8") == HASH_HEADER
    assert _snapshot(root, untouched) == before
    assert _run(root) == 0


# --- Requirement 2.4: untracked and git-ignored files ------------------------


def test_untracked_and_ignored_files_do_not_change_a_passing_result(
    tmp_path: Path,
) -> None:
    files = {
        ".gitignore": "ignored.py\nbuild/\n",
        "good.py": HASH_HEADER + "\nx = 1\n",
    }
    root = _make_repo(tmp_path, files)
    assert _run(root) == 0

    _write(root, "untracked.py", "x = 1\n")
    _write(root, "untracked.go", "package x\n")
    _write(root, "ignored.py", "x = 1\n")
    _write(root, "build/gen.ts", "export {};\n")
    _write(root, "vendor/untracked.js", f"// {headers.COPYRIGHT_LINE}\n")

    assert _run(root) == 0


def test_untracked_and_ignored_files_do_not_change_a_failing_result(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    files = {
        ".gitignore": "ignored.py\n",
        "good.py": HASH_HEADER + "\nx = 1\n",
        "bad.py": "x = 1\n",
    }
    root = _make_repo(tmp_path, files)
    assert _run(root) == 1
    expected = capsys.readouterr().err

    _write(root, "untracked.py", "x = 1\n")
    _write(root, "ignored.py", "x = 1\n")

    assert _run(root) == 1
    assert capsys.readouterr().err == expected
    assert "untracked.py" not in expected
    assert "ignored.py" not in expected


def test_fix_mode_leaves_untracked_and_ignored_files_alone(tmp_path: Path) -> None:
    root = _make_repo(tmp_path, {".gitignore": "ignored.py\n", "tracked.py": "x = 1\n"})
    _write(root, "untracked.py", "x = 1\n")
    _write(root, "ignored.py", "x = 1\n")

    assert _run(root, fix_mode=True) == 0

    assert (root / "tracked.py").read_text("utf-8").startswith(HASH_HEADER)
    assert (root / "untracked.py").read_text("utf-8") == "x = 1\n"
    assert (root / "ignored.py").read_text("utf-8") == "x = 1\n"


# --- Requirement 8.3: the Ignore_Revs_File -----------------------------------

SHA_A = "0123456789abcdef0123456789abcdef01234567"
SHA_B = "fedcba9876543210fedcba9876543210fedcba98"


@pytest.mark.parametrize(
    ("bad_line", "label"),
    [
        (SHA_A[:7], "short SHA"),
        (SHA_A[:39], "39-character SHA"),
        (SHA_A.upper(), "uppercase SHA"),
        (SHA_A + "0", "41-character SHA"),
        ("oops", "stray word"),
        (f" {SHA_A}", "indented SHA"),
    ],
)
def test_bad_ignore_revs_line_fails_and_is_named(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    bad_line: str,
    label: str,
) -> None:
    text = f"# Insert the license headers (#1)\n{SHA_A}\n\n{bad_line}\n"
    root = _make_repo(
        tmp_path,
        {"ok.py": HASH_HEADER + "\nx = 1\n", headers.IGNORE_REVS_FILE: text},
    )

    assert _run(root) == 1, label

    err = capsys.readouterr().err
    assert f"{headers.IGNORE_REVS_FILE}:4:" in err
    assert repr(bad_line) in err


def test_ignore_revs_file_of_comments_empty_lines_and_full_shas_passes(
    tmp_path: Path,
) -> None:
    text = f"# Insert the license headers (#1)\n{SHA_A}\n\n# Another commit\n{SHA_B}\n"
    root = _make_repo(
        tmp_path,
        {"ok.py": HASH_HEADER + "\nx = 1\n", headers.IGNORE_REVS_FILE: text},
    )

    assert _run(root) == 0


def test_missing_ignore_revs_file_is_not_an_error(tmp_path: Path) -> None:
    root = _make_repo(tmp_path, {"ok.py": HASH_HEADER + "\nx = 1\n"})

    assert not (root / headers.IGNORE_REVS_FILE).exists()
    assert _run(root) == 0


# --- Requirements 4.1 and 4.2: the generated models.py -----------------------


def test_generated_models_start_with_the_header_then_one_empty_line_then_banner() -> (
    None
):
    content = MODELS_PATH.read_text("utf-8")

    prefix = HASH_HEADER + "\n"
    assert content.startswith(prefix)
    assert content[len(prefix) :].startswith("# generated by datamodel-codegen:")


# --- Requirement 7.1: the check runs on this repository ----------------------


def test_repository_headers(capsys: pytest.CaptureFixture[str]) -> None:
    """Every owned source file of this repository carries the header.

    Running the check under `hatch test` puts it in the Check_Entry_Point, so CI
    fails when a new owned file lacks the header.
    """
    code = int(headers.run(REPO_ROOT))

    captured = capsys.readouterr()
    assert code == 0, captured.err or captured.out
