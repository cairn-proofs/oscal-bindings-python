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

"""Tests for ``scripts/fetch_archive.py``, the archive file of the hook (PYB-005).

Each test passes a fake ``fetch`` and a ``tmp_path`` destination, so none touches the
network or the real cache.
"""

from __future__ import annotations

import hashlib
import urllib.error
from typing import TYPE_CHECKING

import pytest
from support.scripts import load_script

if TYPE_CHECKING:
    from pathlib import Path

fetch_archive = load_script("fetch_archive")
pinned = load_script("pinned_archive")

PINNED_BYTES = b"the pinned archive bytes"
ARCHIVE = pinned.PinnedArchive(
    name="test archive",
    url="https://example.invalid/archive.tar.gz",
    sha256=hashlib.sha256(PINNED_BYTES).hexdigest(),
    cache_dir="unused",
)


def test_pyb_005_01_a_clone_with_no_archive_file_receives_it(tmp_path: Path) -> None:
    """PYB-005, scenario 01: the file at the destination has the pinned sha256."""
    destination = tmp_path / "cache" / "archive.tar.gz"
    urls: list[str] = []

    def fetch(url: str) -> bytes:
        urls.append(url)
        return PINNED_BYTES

    result = fetch_archive.fetch_archive_file(
        archive=ARCHIVE, destination=destination, fetch=fetch
    )

    assert result == destination
    assert urls == [ARCHIVE.url]
    assert hashlib.sha256(destination.read_bytes()).hexdigest() == ARCHIVE.sha256
    assert [p.name for p in destination.parent.iterdir()] == [destination.name]


def test_pyb_005_02_a_download_that_differs_from_the_pin_is_not_written(
    tmp_path: Path,
) -> None:
    """PYB-005, scenario 02: an error names both sha256 values; the old file stays."""
    destination = tmp_path / "archive.tar.gz"
    destination.write_bytes(b"the old file")
    other = b"other bytes"

    with pytest.raises(pinned.CorpusError) as caught:
        fetch_archive.fetch_archive_file(
            archive=ARCHIVE, destination=destination, fetch=lambda _url: other
        )

    message = str(caught.value)
    assert ARCHIVE.sha256 in message
    assert hashlib.sha256(other).hexdigest() in message
    assert destination.read_bytes() == b"the old file"
    assert [p.name for p in tmp_path.iterdir()] == [destination.name]


def test_pyb_005_02_a_mismatch_leaves_no_file_when_none_existed(tmp_path: Path) -> None:
    """PYB-005, scenario 02: the destination stays absent."""
    destination = tmp_path / "archive.tar.gz"

    with pytest.raises(pinned.CorpusError):
        fetch_archive.fetch_archive_file(
            archive=ARCHIVE, destination=destination, fetch=lambda _url: b"x"
        )

    assert list(tmp_path.iterdir()) == []


def test_a_download_error_is_a_corpus_error_and_keeps_the_old_file(
    tmp_path: Path,
) -> None:
    destination = tmp_path / "archive.tar.gz"
    destination.write_bytes(b"the old file")

    def fetch(_url: str) -> bytes:
        msg = "no route"
        raise urllib.error.URLError(msg)

    with pytest.raises(pinned.CorpusError, match="download failed"):
        fetch_archive.fetch_archive_file(
            archive=ARCHIVE, destination=destination, fetch=fetch
        )

    assert destination.read_bytes() == b"the old file"


def test_a_second_run_replaces_an_older_file(tmp_path: Path) -> None:
    destination = tmp_path / "archive.tar.gz"
    destination.write_bytes(b"a file from an older pin")

    fetch_archive.fetch_archive_file(
        archive=ARCHIVE, destination=destination, fetch=lambda _url: PINNED_BYTES
    )

    assert destination.read_bytes() == PINNED_BYTES


def test_the_default_destination_and_pin_are_the_build_pin() -> None:
    spec_artifact = load_script("spec_artifact")

    assert fetch_archive.DEFAULT_DESTINATION == (
        spec_artifact.CACHE_ROOT / "oscal-bindings-specs.tar.gz"
    )
    assert fetch_archive.fetch_archive_file.__kwdefaults__["archive"] is (
        spec_artifact.SPEC_ARTIFACT
    )
