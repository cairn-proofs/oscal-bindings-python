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

"""Benchmark the evaluation of the constraint manifest on one OSCAL document.

Reports the median of N timed runs (after one untimed warm-up), with cyclic GC
enabled and with cyclic GC disabled, for:

- ``parse_oscal(bytes)`` without the constraint step: the parse as it was before
  the evaluator (the schema validation and the duplicate-key check).
- ``parse_oscal(bytes)``: the parse now.
- ``validate_oscal(bytes)``.
- The stages of the constraint step: the JSON decode, the walk that numbers the
  nodes, and the evaluation of the manifest entries.
- The first load of the shipped manifest (compile of every query), which a
  process pays one time.

It also reports the peak traced memory of ``parse_oscal(bytes)`` with and
without the constraint step.

The timing rules are those of ``scripts/bench_serialization.py``: the result of
each run is dropped after its time is read, and each run starts after a full
collection.

Usage::

    hatch run python scripts/bench_constraints.py [--catalog PATH] [--runs N]
"""

from __future__ import annotations

import argparse
import gc
import platform
import statistics
import sys
import time
import tracemalloc
from pathlib import Path
from typing import TYPE_CHECKING

import pydantic
import pydantic_core

from oscal_bindings import parse_oscal, validate_oscal
from oscal_bindings.v1 import _constraints
from oscal_bindings.v1.parser import _parse_json

if TYPE_CHECKING:
    from collections.abc import Callable

# The SP 800-53 rev5 catalog from the pinned NIST corpus cache (populated by the
# test suite; see tests/support/corpus.py).
DEFAULT_CATALOG = (
    Path(__file__).resolve().parent.parent
    / "tests"
    / ".corpus_cache"
    / "oscal-content-78650f02ad9321bb7b817846f8fbd4f2bcd620de"
    / "nist.gov"
    / "SP800-53"
    / "rev5"
    / "json"
    / "NIST_SP-800-53_rev5_catalog.json"
)
DEFAULT_RUNS = 7


def _median_ms(fn: Callable[[], object], runs: int, *, collect: bool) -> float:
    """Run ``fn`` once untimed, then ``runs`` times; return the median ms."""
    fn()  # warm-up
    samples: list[float] = []
    enabled = gc.isenabled()
    for _ in range(runs):
        gc.collect()
        if not collect:
            gc.disable()
        try:
            start = time.perf_counter()
            result = fn()
            samples.append((time.perf_counter() - start) * 1000.0)
        finally:
            if enabled:
                gc.enable()
        del result
    return statistics.median(samples)


def _peak_mb(fn: Callable[[], object]) -> float:
    """Return the peak traced memory of one call, in MB."""
    fn()  # warm-up: caches that the process keeps are not part of the peak
    gc.collect()
    tracemalloc.start()
    try:
        result = fn()
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    del result
    return peak / 1_000_000


def _first_load_ms() -> float:
    """Time the first load of the shipped manifest (read and compile)."""
    _constraints.load_manifest.cache_clear()
    start = time.perf_counter()
    _constraints.load_manifest()
    return (time.perf_counter() - start) * 1000.0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--runs", type=int, default=DEFAULT_RUNS)
    args = parser.parse_args(argv)
    if args.runs < 1:
        print("--runs must be >= 1", file=sys.stderr)
        return 2
    if not args.catalog.is_file():
        print(
            f"Catalog not found: {args.catalog}\n"
            "Populate the corpus cache by running the test suite, or pass --catalog.",
            file=sys.stderr,
        )
        return 2
    raw = args.catalog.read_bytes()
    print(f"Document: {args.catalog.name} ({len(raw):,} B)")
    print(
        f"Python {platform.python_version()}, pydantic {pydantic.VERSION}, "
        f"pydantic-core {pydantic_core.__version__}"
    )
    print(f"First load of the manifest: {_first_load_ms():.1f} ms")
    print(f"Median of {args.runs} runs after 1 warm-up\n")

    manifest = _constraints.load_manifest()
    decoded = _constraints.json_load(raw)
    tree = _constraints._Tree(decoded, manifest.descendant_names)  # noqa: SLF001 -- the script times the stages
    failures = _constraints.check_document(decoded)
    print(f"Nodes: {len(tree.values):,}. Constraint failures: {len(failures)}\n")
    del tree

    def run() -> object:
        return _constraints._Run(decoded, None, manifest).run()  # noqa: SLF001

    width = len("parse_oscal(bytes), no constraint step")
    print(f"| {'Path':<{width}} | {'GC on ms':>9} | {'GC off ms':>9} |")
    print(f"|{'-' * (width + 2)}|{'-' * 11}|{'-' * 11}|")

    def row(name: str, fn: Callable[[], object]) -> None:
        on = _median_ms(fn, args.runs, collect=True)
        off = _median_ms(fn, args.runs, collect=False)
        print(f"| {name:<{width}} | {on:>9.1f} | {off:>9.1f} |")

    row(
        "parse_oscal(bytes), no constraint step",
        lambda: _parse_json(raw, check_duplicate_keys=True, check_constraints=False),
    )
    row("parse_oscal(bytes)", lambda: parse_oscal(raw))
    row("validate_oscal(bytes)", lambda: validate_oscal(raw))
    row("  constraint step: JSON decode", lambda: _constraints.json_load(raw))
    row(
        "  constraint step: numbered walk",
        lambda: _constraints._Tree(decoded, manifest.descendant_names),  # noqa: SLF001
    )
    row("  constraint step: entries (walk included)", run)
    print()
    before = _peak_mb(
        lambda: _parse_json(raw, check_duplicate_keys=True, check_constraints=False)
    )
    after = _peak_mb(lambda: parse_oscal(raw))
    print(f"Peak traced memory of parse_oscal(bytes): {before:.1f} MB without the")
    print(f"constraint step, {after:.1f} MB with it")
    return 0


if __name__ == "__main__":
    sys.exit(main())
