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

"""Measure the cost of one `resolve_link` call on the SP 800-53 rev5 catalog.

Each call serializes the document, selects the links of the
`index-back-matter-resource` rules, and looks up the link. The script times
the whole call and its two parts, with the GC enabled and disabled.

Run it with ``hatch run python scripts/bench_resolve_link.py``.
"""

# ruff: noqa: SLF001 - a benchmark times the private serialization and selection steps
from __future__ import annotations

import argparse
import contextlib
import gc
import statistics
import time
from pathlib import Path
from typing import TYPE_CHECKING

from bench_constraints import DEFAULT_CATALOG

from oscal_bindings import OscalAccessError, parse_oscal_file
from oscal_bindings.v1 import _constraints, reference_resolution

if TYPE_CHECKING:
    from collections.abc import Callable

DEFAULT_RUNS = 15


def _median_ms(fn: Callable[[], object], runs: int, *, collect: bool) -> float:
    """Run ``fn`` once untimed, then ``runs`` times; return the median ms."""
    fn()
    samples: list[float] = []
    enabled = gc.isenabled()
    for _ in range(runs):
        gc.collect()
        if not collect:
            gc.disable()
        try:
            start = time.perf_counter()
            fn()
            samples.append((time.perf_counter() - start) * 1000.0)
        finally:
            if enabled:
                gc.enable()
    return statistics.median(samples)


def _path(location: tuple[str | int, ...]) -> str:
    return "$" + "".join(
        f"[{part}]" if isinstance(part, int) else f"['{part}']" for part in location
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--runs", type=int, default=DEFAULT_RUNS)
    args = parser.parse_args(argv)

    document = parse_oscal_file(args.catalog)
    wrapper = reference_resolution._document_wrapper(document)
    index = reference_resolution._INDEX_NAME
    value = reference_resolution._json_value(wrapper)
    selected = sorted(_constraints.index_has_key_locations(value, index), key=str)
    if not selected:
        print("no selected link in this document")
        return 1
    # The call selects the links before it reads the href, so any selected link
    # costs the same, whether or not it names a resource.
    reference = _path(selected[0])

    print(f"selected links: {len(selected)}")
    rows: list[tuple[str, Callable[[], object]]] = [
        ("resolve_link (one call)", lambda: _call(document, reference)),
        (
            "  serialize: model_dump_json + json.loads",
            lambda: reference_resolution._json_value(wrapper),
        ),
        (
            "  select: index_has_key_locations",
            lambda: _constraints.index_has_key_locations(value, index),
        ),
    ]
    print(f"{'step':<46}{'GC on':>10}{'GC off':>10}")
    for name, fn in rows:
        on = _median_ms(fn, args.runs, collect=True)
        off = _median_ms(fn, args.runs, collect=False)
        print(f"{name:<46}{on:>7.1f} ms{off:>7.1f} ms")
    return 0


def _call(document: object, reference: str) -> None:
    with contextlib.suppress(OscalAccessError, FileNotFoundError):
        reference_resolution.resolve_link(document, reference)  # type: ignore[arg-type]


if __name__ == "__main__":
    raise SystemExit(main())
