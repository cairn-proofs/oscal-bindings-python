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

"""Measure the cost of one `resolve_profile` call on the SP 800-53 rev5 baselines.

Each call resolves one baseline profile (LOW, MODERATE, HIGH, or PRIVACY) of the
cached NIST content against the rev5 catalog. The resolver gives the bytes of
the cached files from memory, so the time holds no file read. The call parses
the catalog, selects the controls, merges, modifies, prunes, builds the `uuid`,
and checks the result against the schema. The script times each call with the GC
enabled and disabled.

Run it with ``hatch run python scripts/bench_resolve_profile.py``.
"""

from __future__ import annotations

import argparse
import gc
import statistics
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from bench_constraints import DEFAULT_CATALOG

from oscal_bindings import parse_oscal_file, resolve_profile

if TYPE_CHECKING:
    from collections.abc import Callable

DEFAULT_RUNS = 7
BASELINES = ("LOW", "MODERATE", "HIGH", "PRIVACY")
BASE_URI = "https://example.org/oscal/nist.gov/SP800-53/rev5/json/profile.json"
TIMESTAMP = "2026-01-02T00:00:00Z"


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


def _count_controls(holder: Any) -> int:
    """Count the controls under a catalog, a group, or a control, at any depth."""
    children = [*(holder.controls or [])]
    total = len(children) + sum(_count_controls(child) for child in children)
    return total + sum(
        _count_controls(group) for group in getattr(holder, "groups", None) or []
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--runs", type=int, default=DEFAULT_RUNS)
    args = parser.parse_args(argv)

    directory = args.catalog.parent
    content = args.catalog.read_bytes()

    def resolver(uri: str) -> tuple[bytes, str]:
        # Each import of a baseline names the rev5 catalog, whatever the URI prefix.
        return content, uri

    print(f"{'baseline':<10}{'controls':>10}{'GC on':>12}{'GC off':>12}")
    for name in BASELINES:
        path = directory / f"NIST_SP-800-53_rev5_{name}-baseline_profile.json"
        document = parse_oscal_file(path)
        result = resolve_profile(document, BASE_URI, resolver, TIMESTAMP)
        count = _count_controls(result)

        def call(document: object = document) -> None:
            resolve_profile(document, BASE_URI, resolver, TIMESTAMP)  # type: ignore[arg-type]

        on = _median_ms(call, args.runs, collect=True)
        off = _median_ms(call, args.runs, collect=False)
        print(f"{name:<10}{count:>10}{on:>9.0f} ms{off:>9.0f} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
