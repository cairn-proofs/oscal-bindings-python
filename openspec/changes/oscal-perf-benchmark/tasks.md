# Tasks

All Python runs through `hatch`. Do not write a scenario identifier of the prefix `PBR` (a
requirement identifier, a dot and two digits) in any file outside the delta spec
([design D10](design.md#d10-tests)).

## 1. Setup

- [x] 1.1 Check that `git branch --show-current` gives `152-run-draft-of-the-oscal-performance-benchmark`.
  Stage only `openspec/changes/oscal-perf-benchmark/` (not `.gitignore` or other unrelated files)
  and commit the planning artifacts with a message that holds `#152` and states that no code is
  tested yet. Verify with `git log -1 --stat`.
- [x] 1.2 Create a dedicated detached checkout of the benchmark, which no other work uses, because the
  development clone `/Users/dfk/workplace/cairn-proofs/oscal-perf-benchmark` has other branches checked out:
  `git -C /Users/dfk/workplace/cairn-proofs/oscal-perf-benchmark worktree add --detach /Users/dfk/workplace/cairn-proofs/oscal-perf-benchmark-f39adf8 f39adf8d0407f9a4105b5a822c42c2034d9cd4f1`
  (skip this command when `/Users/dfk/workplace/cairn-proofs/oscal-perf-benchmark-f39adf8` already exists). Check that
  `git -C /Users/dfk/workplace/cairn-proofs/oscal-perf-benchmark-f39adf8 rev-parse HEAD` gives `f39adf8d0407f9a4105b5a822c42c2034d9cd4f1` and that
  `git -C /Users/dfk/workplace/cairn-proofs/oscal-perf-benchmark-f39adf8 status --porcelain --untracked-files=no` gives no line. Run
  `hatch run python /Users/dfk/workplace/cairn-proofs/oscal-perf-benchmark-f39adf8/scripts/inputs.py` and verify that it prints that the inputs are
  correct in its `cache/` directory.

## 2. Row process

- [x] 2.1 Create `scripts/perf_benchmark_row.py` with the Apache-2.0 header of the other scripts, as
  [design D1](design.md#d1-two-scripts-a-controller-and-a-row-process),
  [D3](design.md#d3-the-calls-of-the-rows), [D4](design.md#d4-timing),
  [D5](design.md#d5-memory) and [D6](design.md#d6-checks-of-the-outcome) state: the row JSON
  argument and its validation, the calls of the three operations, the count walk and the identifier
  hash, the warm-up and batch rules, `gc.collect()` before each sample, the memory mode with the
  macOS and Linux readers, and one JSON object on stdout.
- [x] 2.2 Create `tests/test_perf_benchmark_row.py` with the unit tests 1, 2, 3 and 9 and the
  integration test of [design D10](design.md#d10-tests), on small catalogs and profiles that the
  tests build. Each test docstring cites its requirement (for example `PBR-005`). Verify with
  `hatch test tests/test_perf_benchmark_row.py` and `hatch run lint`.

## 3. Controller

- [x] 3.1 Create `scripts/perf_benchmark.py` with the Apache-2.0 header, as
  [design D2](design.md#d2-the-clone-the-commit-and-the-inputs),
  [D7](design.md#d7-declared-values), [D8](design.md#d8-the-result-file) and
  [D9](design.md#d9-error-handling) state: the options `--benchmark-dir` (required),
  `--inputs-dir`, `--output` and `--samples`, the constants `BENCHMARK_COMMIT` and
  `BENCHMARK_CONSTRAINTS_RELEASE`, the clone, source, platform and input checks, the row processes
  one at a time with each `load` row first, the rule that a rejection counts only with a `load` of
  the same format, the declared values, the validation with `jsonschema_rs`, the atomic write and
  the printed Markdown table. Read `SPEC_ARTIFACT_VERSION` from `scripts/spec_artifact.py` by a
  sibling import. Mark each `subprocess` import and call with `# nosec` and `# noqa` comments and a
  reason, as `scripts/headers.py` does.
- [x] 3.2 Create `tests/test_perf_benchmark.py` with the unit tests 4 to 8 of
  [design D10](design.md#d10-tests), with a temporary git repository and a small schema that the
  tests give. Verify with `hatch test tests/test_perf_benchmark.py tests/test_perf_benchmark_row.py`,
  `hatch run lint` and `hatch run security`.
- [ ] 3.3 Commit the two scripts and the two test modules with a message that holds `#152` and
  states the test result of 3.2 and of the matrix run below, so that `tool.commit` of the result file names a commit that holds
  the runner. Before the commit, run `hatch test --all > ./tmp/test.log 2>&1; echo "EXIT: $?"` and verify
  that the exit status is 0. Verify after the commit with `git status --porcelain -- scripts tests`
  (no line for these four files).

## 4. First result file

- [x] 4.1 Run `hatch run python scripts/perf_benchmark.py --benchmark-dir /Users/dfk/workplace/cairn-proofs/oscal-perf-benchmark-f39adf8 > ./tmp/perf_benchmark.log 2>&1; echo "EXIT: $?"`
  on an idle host, and read the log. Verify that the exit status is 0, that
  `docs/perf-benchmark/oscal-bindings-python.json` holds 14 rows (7 in JSON, 7 in YAML), that each
  row has the outcome `ok`, and that the `load` rows declare `constraints` as `partial`, because the
  pin is `0.13.0+oscal.1.2.3`. When a row has another outcome, fix the cause in the scripts, rerun
  2.2 and 3.2, commit, and run 4.1 again.

## 5. Issues for unclear rules

- [x] 5.1 For the MEAS-012 question of [design D12](design.md#d12-issues-for-unclear-rules), and
  for each other rule that the work of groups 2 to 4 found unclear, search
  `gh issue list --repo cairn-proofs/oscal-perf-benchmark --state all --search "<rule id>"` and read
  each hit. File one issue (the user approved the filing, see
  [design D12](design.md#d12-issues-for-unclear-rules)) with
  `gh issue create --repo cairn-proofs/oscal-perf-benchmark` only
  when no issue asks the same question, with the title form and body of D12 (body file under
  `tmp/`). Record each rule with its issue URL, new or existing, in `tmp/perf_benchmark_issues.md`.
  Verify each URL with `gh issue view <url> --json url,title`.

## 6. Documentation

- [x] 6.1 Add the section "OSCAL performance benchmark" to `docs/PERFORMANCE.md` as
  [design D11](design.md#d11-documentation) states, with the table that 4.1 printed, the link to
  the result file, the statement about the rows with the garbage collector off, and the list of the
  issues of 5.1. Add the entry to the contents and the command to "How to measure". Update the
  directory map of the Binding notes of `AGENTS.md` (outside the contract store markers) and the
  script table of `.agents/summary/components.md`. Verify with
  `hatch test tests/test_spec_coverage.py tests/test_readme_examples.py` and `hatch run docs`.

## 7. Integration checks

- [ ] 7.1 Run `openspec validate --all --strict`, `hatch run lint` and `hatch run security`, and
  verify that each passes. Run `hatch run release > ./tmp/release.log 2>&1; echo "EXIT: $?"` and
  verify that the exit status is 0. Commit the result file and the documents with a message that holds
  `#152`, lists the issue URLs of 5.1, and states the checks that passed. The pre-commit hook must
  pass (no `--no-verify`).

## Workflow follow-up

- Archive the change after review. In the archive commit, add the prefix `PBR` for
  `perf-benchmark-runner` to `openspec/spec-ids.yaml` with `next: 11`, and run the binding checker.
- Close issue #152 when the pull request merges.
