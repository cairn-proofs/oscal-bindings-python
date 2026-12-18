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

"""Ship the constraint manifest of the pinned spec artifact in the package.

The package reads ``constraints.json`` from ``oscal_bindings.v1`` at run time, so
an installed wheel needs no copy of the spec artifact and no network. This
script copies ``manifest/<release>/constraints.json`` of the pinned artifact,
byte for byte, to ``src/oscal_bindings/v1/constraints.json``. ``hatch run
generate`` runs it as its last step. The artifact comes from
``ensure_spec_artifact``, which checks the sha256 of the pin.

The copy goes through a temporary file in the directory of the output and
``Path.replace``, so a reader never sees a partial file. When the step fails, it
writes nothing to the output: the committed file stays as it is.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import stat
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

from pinned_archive import CorpusError
from spec_artifact import REPO_ROOT, artifact_paths, ensure_spec_artifact

if TYPE_CHECKING:
    from collections.abc import Sequence

OUTPUT = Path("src") / "oscal_bindings" / "v1" / "constraints.json"


def ship(source: Path, output: Path) -> None:
    """Copy the bytes of ``source`` to ``output`` through a temporary file.

    ``Path.replace`` moves the complete file into place. An existing file keeps its
    permission bits. A failure leaves ``output`` as it was and removes the
    temporary file.

    Raises:
        OSError: ``source`` cannot be read, or ``output`` cannot be written.
    """
    data = source.read_bytes()
    mode = stat.S_IMODE(output.stat().st_mode) if output.exists() else 0o644
    fd, tmp_name = tempfile.mkstemp(
        dir=output.parent, prefix=f".{output.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        Path(tmp_name).chmod(mode)
        Path(tmp_name).replace(output)
    except BaseException:
        with contextlib.suppress(OSError):
            Path(tmp_name).unlink()
        raise


def main(argv: Sequence[str] | None = None) -> int:
    """Ship the manifest. Return the exit status."""
    parser = argparse.ArgumentParser(
        description="Copy the constraint manifest of the pinned spec artifact "
        "to the package data."
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=None,
        help="the manifest to copy (default: constraints.json of the pinned artifact)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=OUTPUT,
        help="the file to write, relative to the repository root "
        "(default: src/oscal_bindings/v1/constraints.json)",
    )
    args = parser.parse_args(argv)
    output: Path = REPO_ROOT / args.output
    try:
        source: Path = (
            args.source
            if args.source is not None
            else artifact_paths(ensure_spec_artifact()).constraints
        )
        ship(source, output)
    except (CorpusError, OSError) as exc:
        print(f"ship_constraints: {exc}")
        return 1
    print(f"{output}: {output.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
