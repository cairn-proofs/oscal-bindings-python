# Proposal

## Why

The [OSCAL performance benchmark](https://github.com/cairn-proofs/oscal-perf-benchmark) (draft 0.2)
is a neutral benchmark that any OSCAL tool can run. Issue #152 asks the Python binding to run the
draft first. The benchmark scripts of the binding (`scripts/bench_*.py`) cannot produce a result
file that conforms to the draft. They use other inputs, one process for all rows, one warm-up call,
7 samples of which they keep only the median, and `tracemalloc` in place of the resident memory.
They write a Markdown table, not a result file.

## What Changes

1. Add a runner, `scripts/perf_benchmark.py` with its row process `scripts/perf_benchmark_row.py`.
   It runs the operations `load`, `load-invalid` and `resolve-profile` of the benchmark in JSON and
   in YAML with the binding, and writes a result file that conforms to
   `schema/result.schema.json` of the benchmark.
2. The runner implements the rules of one benchmark commit,
   `f39adf8d0407f9a4105b5a822c42c2034d9cd4f1`. It reads a clone of the benchmark at that commit,
   and the inputs that `scripts/inputs.py` of that clone prepares.
3. Commit the first result file at `docs/perf-benchmark/oscal-bindings-python.json`, and add a
   section to `docs/PERFORMANCE.md` that shows the median of each row and links the file.
4. Open one issue in [oscal-perf-benchmark](https://github.com/cairn-proofs/oscal-perf-benchmark/issues)
   for each rule that the runner found unclear, with no duplicate of an existing issue, and link
   each issue from the new section of `docs/PERFORMANCE.md`.
5. Keep the `bench_*.py` scripts unchanged. Their rows with the garbage collector off do not conform
   to the benchmark (MEAS-009), and they stay as a diagnostic, as issue #152 states.

Decisions and their sources:

1. Scope is `load`, `load-invalid` and `resolve-profile`, in JSON and YAML. Source: "Done when" of
   issue #152. The draft also has `serialize`, `validate-schema` and `validate-constraints`, and
   each operation of the draft is optional.
2. The result file has no XML row. Source: RSLT-002 lets a result file leave out an unsupported row,
   and the binding reads no XML.
3. The runner pins one benchmark commit. Source: RSLT-001 requires the files of one commit without
   change, and the binding pins each external input that it builds or tests from.
4. The result file and its summary stay in this repository. Source: the benchmark has no place for
   result files, and issue #152 asks for no pull request to the benchmark repository.
5. A `load` row declares `constraints` as `partial` while the pinned spec artifact is not
   `0.14.0+oscal.1.2.3`. Source: RSLT-013 names the constraint manifest of
   `oscal-bindings-specs` `v0.14.0+oscal.1.2.3`, and the binding ships the manifest of
   `0.13.0+oscal.1.2.3`, which differs in 30 of its 299 entries. Issue #150 moves the pin.
6. The build files the issues of What Changes item 4 itself with `gh issue create`, after a
   search of the open and closed issues of the benchmark. Source: issue #152 asks for one issue for
   each unclear rule ("Done when" item 2), the user approved that the build files them with no
   further approval step, and a build that files them meets that item in this change.
7. The runner uses no new dependency. Source: the Python standard library gives the resident
   memory on macOS and Linux, and the project rules ask for a proposal before a new dependency.

## Capabilities

### New Capabilities

- `perf-benchmark-runner`: the runner that measures the binding with the OSCAL performance
  benchmark and writes its result file.

### Modified Capabilities

None.

## Impact

1. New files: `scripts/perf_benchmark.py`, `scripts/perf_benchmark_row.py`,
   `tests/test_perf_benchmark.py`, `tests/test_perf_benchmark_row.py`,
   `docs/perf-benchmark/oscal-bindings-python.json`.
2. Changed documents: `docs/PERFORMANCE.md`, the Binding notes of `AGENTS.md` (directory map) and
   `.agents/summary/components.md` (script table).
3. No change to `src/`, to the public API, to `openspec/traceability.json` or to a dependency. The
   runner is not a public operation, so it has no entry in the traceability record.
4. New issues in `cairn-proofs/oscal-perf-benchmark`. No file of that repository changes.
5. A run needs a local clone of `cairn-proofs/oscal-perf-benchmark` and the network for the first
   download of the inputs. A run takes several minutes. Neither CI nor `hatch test` runs it.
