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

"""Check, and in fix mode insert, the license header of the owned source files.

Every Owned_Source_File of this repository must begin with the Rendered_Header:
the Public_Header_Text (Apache-2.0, with an SPDX line) as line comments in the
comment style of the file type. A file that starts with a shebang line keeps
that line first, and the header begins on the line after it. One empty line
separates the header from the rest of the file.

Usage (from any directory)::

    python scripts/headers.py          # check; exit 1 and name each failing file
    python scripts/headers.py --fix    # insert the header where a file has none

The module reads only ``git ls-files`` output and file contents, and it makes no
network calls. It uses the standard library only. ``scripts/`` is not a package,
so a test loads it with ``tests/support/scripts.py``::

    headers = load_script("headers")

Scope. ``classify`` decides what the check does with a tracked file:

* A path under a THIRD_PARTY_PATHS prefix must not hold the Copyright_Line. The
  fixer never edits it.
* A path under an EXCLUDED_PATHS prefix is ignored. Tools outside the repository
  write those directories.
* A path with a slash-style or hash-style extension, or with no extension and a
  shebang first line, is an Owned_Source_File.
* Any other path is out of scope.

Fix mode never writes a second header. A file that already holds a Header_Marker
(``copyright`` or ``spdx-license-identifier`` in its first 1000 bytes) but does
not begin with the Rendered_Header is "altered". The fixer leaves it unchanged
and names it, so that a person can reconcile it.
"""

from __future__ import annotations

import argparse
import enum
import os
import re
import shutil
import subprocess  # nosec B404 - runs git to list the tracked files
import sys
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from collections.abc import Sequence

#: The year of first publication. A fixed year keeps every header byte-identical.
COPYRIGHT_LINE = "Copyright 2026 Always August, LLC"

#: The Public_Header_Text, one entry per line. An empty entry is an empty line.
HEADER_TEXT: tuple[str, ...] = (
    COPYRIGHT_LINE,
    "SPDX-License-Identifier: Apache-2.0",
    "",
    'Licensed under the Apache License, Version 2.0 (the "License");',
    "you may not use this file except in compliance with the License.",
    "You may obtain a copy of the License at",
    "",
    "    http://www.apache.org/licenses/LICENSE-2.0",
    "",
    "Unless required by applicable law or agreed to in writing, software",
    'distributed under the License is distributed on an "AS IS" BASIS,',
    "WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.",
    "See the License for the specific language governing permissions and",
    "limitations under the License.",
)

#: Extensions of the slash comment style (``//``).
SLASH_EXT: frozenset[str] = frozenset({".ts", ".js", ".mjs", ".cjs", ".go", ".dfy"})
#: Extensions of the hash comment style (``#``).
HASH_EXT: frozenset[str] = frozenset({".py", ".sh"})

#: Path prefixes that tools outside the repository write.
EXCLUDED_PATHS: tuple[str, ...] = (".claude/", ".kiro/", ".agents/", ".mise/")
#: Path prefixes of content that Always August does not own. None in this repository.
THIRD_PARTY_PATHS: tuple[str, ...] = ()

#: The file that lists the commits that ``git blame`` skips.
IGNORE_REVS_FILE = ".git-blame-ignore-revs"

#: A Header_Marker must lie within this many leading bytes of a file.
MARKER_WINDOW_BYTES = 1000
_MARKERS: tuple[bytes, ...] = (b"copyright", b"spdx-license-identifier")
_FULL_SHA = re.compile(r"[0-9a-f]{40}")


class Style(enum.StrEnum):
    """The comment style of a file type."""

    HASH = "hash"
    SLASH = "slash"

    @property
    def marker(self) -> str:
        """Return the line-comment marker of the style."""
        return "#" if self is Style.HASH else "//"


class Kind(enum.StrEnum):
    """What the check does with a tracked file."""

    THIRD_PARTY = "third-party"
    EXCLUDED = "excluded"
    OWNED = "owned"
    OUT_OF_SCOPE = "out-of-scope"


class FixStatus(enum.StrEnum):
    """The result of ``fix`` for one file."""

    UNCHANGED = "unchanged"
    INSERTED = "inserted"
    ALTERED = "altered"


class Classification(NamedTuple):
    """The kind of a path, and the comment style when the kind is OWNED."""

    kind: Kind
    style: Style | None = None


class GitError(RuntimeError):
    """Raised when ``git ls-files`` cannot list the tracked files."""


def render(style: Style) -> str:
    """Return the Rendered_Header: HEADER_TEXT as line comments of ``style``."""
    marker = style.marker
    return "".join(
        (f"{marker} {line}" if line else marker) + "\n" for line in HEADER_TEXT
    )


def split_shebang(content: str) -> tuple[str, str]:
    """Split ``content`` into its shebang line and the rest.

    The shebang line keeps its line feed, and gets one when the file has no
    other line. The shebang is empty when ``content`` does not start with ``#!``.
    """
    if not content.startswith("#!"):
        return "", content
    first, _, rest = content.partition("\n")
    return first + "\n", rest


def has_marker(content: str) -> bool:
    """Return whether a Header_Marker lies in the first 1000 bytes of ``content``."""
    head = content.encode("utf-8", errors="replace")[:MARKER_WINDOW_BYTES].lower()
    return any(marker in head for marker in _MARKERS)


def check(content: str, style: Style) -> bool:
    """Return whether ``content`` begins with the Rendered_Header of ``style``.

    The header follows the shebang line, when there is one. The header ends the
    file, or an empty line follows it.
    """
    _, rest = split_shebang(content)
    header = render(style)
    if not rest.startswith(header):
        return False
    tail = rest[len(header) :]
    return tail == "" or tail.startswith("\n")


def fix(content: str, style: Style) -> tuple[str, FixStatus]:
    """Return ``content`` with the header inserted, and what happened.

    UNCHANGED: the header is already there. ALTERED: a Header_Marker is there but
    the header is not, so the content is returned as it came. INSERTED: the
    header, and one empty line when the file has more content, follow the
    shebang line. The rest of the file stays byte for byte.
    """
    if check(content, style):
        return content, FixStatus.UNCHANGED
    if has_marker(content):
        return content, FixStatus.ALTERED
    shebang, rest = split_shebang(content)
    separator = "" if rest == "" else "\n"
    return shebang + render(style) + separator + rest, FixStatus.INSERTED


def classify(
    path: str,
    first_line: str,
    *,
    third_party_paths: Sequence[str] = THIRD_PARTY_PATHS,
    excluded_paths: Sequence[str] = EXCLUDED_PATHS,
) -> Classification:
    """Classify a tracked path, given as a ``/``-separated path from the root.

    ``first_line`` matters only for a path with no extension: a ``#!`` start
    makes it an Owned_Source_File of the hash style. The path prefixes of
    ``third_party_paths`` win over those of ``excluded_paths``.
    """
    if path.startswith(tuple(third_party_paths)):
        return Classification(Kind.THIRD_PARTY)
    if path.startswith(tuple(excluded_paths)):
        return Classification(Kind.EXCLUDED)
    suffix = PurePosixPath(path).suffix
    if suffix in SLASH_EXT:
        return Classification(Kind.OWNED, Style.SLASH)
    if suffix in HASH_EXT or (suffix == "" and first_line.startswith("#!")):
        return Classification(Kind.OWNED, Style.HASH)
    return Classification(Kind.OUT_OF_SCOPE)


@dataclass
class Report:
    """What one pass over the tracked files found.

    Each list holds ``/``-separated paths, except ``bad_revs``, which holds
    ``<file>:<line number>: <line>`` entries.
    """

    inserted: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    altered: list[str] = field(default_factory=list)
    third_party: list[str] = field(default_factory=list)
    unreadable: list[str] = field(default_factory=list)
    bad_revs: list[str] = field(default_factory=list)
    #: The comment styles of the files in ``missing`` and ``altered``.
    styles: set[Style] = field(default_factory=set)

    @property
    def ok(self) -> bool:
        """Return whether nothing failed."""
        return not (
            self.missing
            or self.altered
            or self.third_party
            or self.unreadable
            or self.bad_revs
        )


def tracked_files(root: Path) -> list[str]:
    """Return the paths that ``git ls-files -z`` lists in the checkout at ``root``.

    Raises GitError when git cannot list them. A check that cannot run must
    not pass. Untracked and git-ignored files are not listed.
    """
    git = shutil.which("git")
    if git is None:
        msg = "git is not on the PATH"
        raise GitError(msg)
    try:
        result = subprocess.run(  # noqa: S603  # nosec B603 - git path from shutil.which, constant arguments
            [git, "-C", str(root), "ls-files", "-z"],
            capture_output=True,
            check=False,
        )
    except OSError as exc:
        msg = f"cannot run git: {exc}"
        raise GitError(msg) from exc
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        msg = detail or f"git ls-files exited with status {result.returncode}"
        raise GitError(msg)
    return [os.fsdecode(raw) for raw in result.stdout.split(b"\0") if raw]


def _first_line(path: Path) -> str:
    with path.open("rb") as handle:
        return handle.readline().decode("utf-8", errors="replace")


def _scan_file(  # noqa: PLR0913
    root: Path,
    rel: str,
    *,
    fix_mode: bool,
    third_party_paths: Sequence[str],
    excluded_paths: Sequence[str],
    report: Report,
) -> None:
    full = root / rel
    if full.is_symlink() or full.is_dir():
        return
    kwargs = {"third_party_paths": third_party_paths, "excluded_paths": excluded_paths}
    found = classify(rel, "", **kwargs)
    if found.kind is Kind.OUT_OF_SCOPE and PurePosixPath(rel).suffix == "":
        found = classify(rel, _first_line(full), **kwargs)
    if found.kind is Kind.THIRD_PARTY:
        if COPYRIGHT_LINE.encode("utf-8") in full.read_bytes():
            report.third_party.append(rel)
        return
    if found.kind is not Kind.OWNED or found.style is None:
        return
    content = full.read_bytes().decode("utf-8")
    new_content, status = fix(content, found.style)
    if status is FixStatus.INSERTED and fix_mode:
        full.write_bytes(new_content.encode("utf-8"))
        report.inserted.append(rel)
    elif status is FixStatus.INSERTED:
        report.missing.append(rel)
        report.styles.add(found.style)
    elif status is FixStatus.ALTERED:
        report.altered.append(rel)
        report.styles.add(found.style)


def _check_ignore_revs(root: Path, report: Report) -> None:
    path = root / IGNORE_REVS_FILE
    if not path.is_file():
        return
    try:
        text = path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        report.unreadable.append(IGNORE_REVS_FILE)
        return
    for number, line in enumerate(text.split("\n"), start=1):
        if line == "" or line.startswith("#") or _FULL_SHA.fullmatch(line):
            continue
        report.bad_revs.append(f"{IGNORE_REVS_FILE}:{number}: {line!r}")


def scan(
    root: Path,
    *,
    fix_mode: bool = False,
    third_party_paths: Sequence[str] = THIRD_PARTY_PATHS,
    excluded_paths: Sequence[str] = EXCLUDED_PATHS,
) -> Report:
    """Check the tracked files under ``root``, and insert headers in fix mode.

    Raises GitError when git cannot list the files. In fix mode only an
    Owned_Source_File with no Header_Marker changes.
    """
    report = Report()
    for rel in tracked_files(root):
        try:
            _scan_file(
                root,
                rel,
                fix_mode=fix_mode,
                third_party_paths=third_party_paths,
                excluded_paths=excluded_paths,
                report=report,
            )
        except (OSError, UnicodeDecodeError):
            report.unreadable.append(rel)
    _check_ignore_revs(root, report)
    return report


def format_failure(report: Report) -> str:
    """Return the failure text: each failing path on its own line, then headers.

    The text ends with the Rendered_Header of each comment style that a named
    header failure uses, so that a contributor can paste it.
    """
    sections = (
        ("Owned source files with no license header:", report.missing),
        (
            (
                "Owned source files that hold a copyright or SPDX marker but do not "
                "begin with the expected header (fix by hand):"
            ),
            report.altered,
        ),
        (
            f"Third-party files that hold the line '{COPYRIGHT_LINE}':",
            report.third_party,
        ),
        ("Files that cannot be read as UTF-8 text or written:", report.unreadable),
        (
            (
                f"Lines of {IGNORE_REVS_FILE} that are not empty, a '#' comment, "
                "or a 40-character lowercase hexadecimal SHA:"
            ),
            report.bad_revs,
        ),
    )
    lines = ["License header check failed."]
    for title, entries in sections:
        if entries:
            lines += ["", title, *(f"  {entry}" for entry in entries)]
    for style in sorted(report.styles, key=list(Style).index):
        lines += [
            "",
            f"Expected header, {style.value} comment style ({style.marker}):",
            render(style).rstrip("\n"),
        ]
    return "\n".join(lines) + "\n"


def run(
    repo_root: Path,
    fix_mode: bool = False,
    *,
    third_party_paths: Sequence[str] = THIRD_PARTY_PATHS,
    excluded_paths: Sequence[str] = EXCLUDED_PATHS,
) -> int:
    """Check, or fix, the repository at ``repo_root``. Return the exit code.

    Returns 0 when nothing failed and 1 otherwise. Fix mode still returns 1
    when an altered file, a third-party copyright line, an unreadable file or a
    bad line of the Ignore_Revs_File remains.
    """
    try:
        report = scan(
            repo_root,
            fix_mode=fix_mode,
            third_party_paths=third_party_paths,
            excluded_paths=excluded_paths,
        )
    except GitError as exc:
        print(f"headers: {exc}", file=sys.stderr)
        return 1
    if report.inserted:
        print(f"Inserted the license header into {len(report.inserted)} file(s):")
        for rel in report.inserted:
            print(f"  {rel}")
    if not report.ok:
        print(format_failure(report), end="", file=sys.stderr)
        return 1
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Run the check, or the fixer with ``--fix``, on this repository."""
    parser = argparse.ArgumentParser(
        description="Check or insert the license header of the owned source files."
    )
    parser.add_argument(
        "--fix",
        action="store_true",
        help="insert the header into each owned source file that has none",
    )
    args = parser.parse_args(argv)
    return run(Path(__file__).resolve().parent.parent, args.fix)


if __name__ == "__main__":
    raise SystemExit(main())
