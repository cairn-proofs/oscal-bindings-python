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

"""Write the pinned spec artifact archive to the file of the pre-commit hook.

The hook of ``templates/binding/hooks/pre-commit`` reads the archive file from the
environment variable ``OSCAL_SPECS_ARCHIVE`` and checks it against ``pin.sha256`` of the
record. The cache of ``tests/.corpus_cache/`` holds only the extracted tree, so this
script downloads the archive again and keeps the file.

The URL and the sha256 come from ``SPEC_ARTIFACT`` in ``spec_artifact.py``. The script
writes the file only when the sha256 of the download equals the pinned sha256. A failure
leaves the destination as it was. Run it with ``hatch run fetch-archive``, or with
``mise run archive``.
"""

from __future__ import annotations

import hashlib
import os
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

from pinned_archive import FETCH_ERRORS, CorpusError, PinnedArchive, http_get
from spec_artifact import CACHE_ROOT, SPEC_ARTIFACT

if TYPE_CHECKING:
    from collections.abc import Callable

# The path of ``OSCAL_SPECS_ARCHIVE`` in ``mise.toml``. The name has no version, so a
# pin move does not edit ``mise.toml``.
DEFAULT_DESTINATION: Path = CACHE_ROOT / "oscal-bindings-specs.tar.gz"


def fetch_archive_file(
    *,
    archive: PinnedArchive = SPEC_ARTIFACT,
    destination: Path = DEFAULT_DESTINATION,
    fetch: Callable[[str], bytes] = http_get,
) -> Path:
    """Download ``archive`` and write the bytes to ``destination``.

    The bytes go to a temporary file in the directory of ``destination``, and
    ``os.replace`` then moves the file into place. A download error or a sha256 that
    differs from ``archive.sha256`` raises ``CorpusError`` that names the URL and, for a
    mismatch, both sha256 values. In each case ``destination`` keeps its old bytes, or
    stays absent.
    """
    try:
        data = fetch(archive.url)
    except FETCH_ERRORS as exc:
        msg = f"Archive {archive.name!r} at {archive.url}: download failed: {exc}"
        raise CorpusError(msg) from exc
    actual = hashlib.sha256(data).hexdigest()
    if actual != archive.sha256:
        msg = (
            f"Archive {archive.name!r} at {archive.url}: sha256 mismatch: "
            f"expected {archive.sha256}, got {actual}"
        )
        raise CorpusError(msg)
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(
        dir=destination.parent, prefix=f".tmp-{destination.name}-"
    )
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
        Path(temporary).replace(destination)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    return destination


def main() -> int:
    """Write the pinned archive to the default destination and print its path."""
    try:
        destination = fetch_archive_file()
    except CorpusError as exc:
        print(f"fetch_archive: {exc}", file=sys.stderr)
        return 1
    print(destination)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
