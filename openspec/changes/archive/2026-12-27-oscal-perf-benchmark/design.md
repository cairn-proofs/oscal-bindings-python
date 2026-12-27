# Design

## Context

See [proposal.md](proposal.md#why) for the motivation. The specs of the benchmark are the normative
rules. They are in `openspec/specs/` of `cairn-proofs/oscal-perf-benchmark` at commit
`f39adf8d0407f9a4105b5a822c42c2034d9cd4f1`, the head of its `main` branch when this change was
planned. The spec of this change is
[perf-benchmark-runner](specs/perf-benchmark-runner/spec.md).

Facts about the binding that shape the runner. A probe with `hatch run python` on the inputs of
that commit confirmed items 1 to 4:

1. `parse_oscal` and `parse_oscal_yaml` accept `bytes`. They check the schema (structure and
   datatypes), and then the constraint manifest that the binding ships. `parse_oscal` scans the text
   for a duplicate key only after the schema accepts the document. The YAML reader rejects a
   duplicate key while it reads the whole document, before the schema check.
2. The parse of each of `catalog-invalid-early`, `catalog-invalid-late` and `catalog-invalid-many`
   raises `OscalParseError`, with 1, 1 and 324 entries in JSON and in YAML.
3. `resolve_profile(document, base_uri, resolver, timestamp)` returns a `Catalog`. It reads the
   catalog with the schema check and no constraint check (`check_constraints=False` in
   `v1/profile_resolution.py`), and it checks the result against the schema
   (`check_schema` in `v1/_profile_assembly.py`). It parses the bytes that the resolver gives as JSON
   when the first significant byte is `{`, and as YAML otherwise.
4. The counts, the control identifiers and the control contents of the binding's object model are
   equal to the expected values of `inputs/inputs.json` for each row, in JSON and in YAML.
5. The binding keeps no result that it made from a document between calls. Each
   `functools.cache` in `src/oscal_bindings/v1/` keys on a model class, on a pattern of the manifest,
   or on nothing (`load_manifest`).
6. The binding ships `constraints.json` of `oscal-bindings-specs` `0.13.0+oscal.1.2.3`
   (`SPEC_ARTIFACT_VERSION` in `scripts/spec_artifact.py`). The benchmark names release
   `v0.14.0+oscal.1.2.3` (RSLT-013). The two files have 299 entries each, and 30 entries differ.
7. The default env runs Python 3.14 with PyYAML 6.0.3. Its PyYAML has libyaml
   (`yaml.__with_libyaml__` is `True` on macOS arm64), and the binding uses `CSafeLoader` when PyYAML
   has it.

## Goals / Non-Goals

**Goals:**

1. One command that measures the 14 rows of [PBR-003] and writes a conforming result file.
2. Pure functions for each rule that a test can check without a run of several minutes.

**Non-Goals:**

1. A shared harness for other tools. The benchmark README asks two tools to run the draft first.
2. A run in CI. Times on a shared CI runner do not compare (RSLT-008), and a run takes minutes.
3. A change to the `bench_*.py` scripts.

## Decisions

### D1. Two scripts: a controller and a row process

`scripts/perf_benchmark.py` is the controller. It checks the clone and the inputs, starts the row
processes one at a time, applies [PBR-006], validates the result and writes it.
`scripts/perf_benchmark_row.py` is the row process. It imports the binding and runs one row in one
mode (`time` or `memory`). The controller starts it with
`subprocess.run([sys.executable, <path of perf_benchmark_row.py>, <row JSON>], capture_output=True)`,
so the row process uses the interpreter and the locked packages of the env that runs the
controller. The row JSON holds the mode, the operation, the format, the input id, the paths of the
files that the row reads, the expected values of the input, the number of samples and the
timestamp. The row process writes one JSON object to stdout and its diagnostics to stderr.

The controller does not import the binding's parsers, so it holds no OSCAL document (MEAS-005). Its
own process is idle while a row process runs (MEAS-010).

Alternative: one script that starts itself with a mode argument. Rejected: the row process then
also imports the controller code and its JSON Schema validator, and two files make the boundary of
what a row process holds clear.

### D2. The clone, the commit and the inputs

The caller gives `--benchmark-dir`, the path of a clone of `cairn-proofs/oscal-perf-benchmark`. The
argument is required. The path is a dedicated detached checkout of `BENCHMARK_COMMIT` that no other work
uses (a `git worktree add --detach` of the development clone, task 1.2), because a development clone
moves to other branches. The controller has the constant
`BENCHMARK_COMMIT = "f39adf8d0407f9a4105b5a822c42c2034d9cd4f1"`. It runs git through
`shutil.which("git")` with constant arguments:

1. `git -C <dir> rev-parse HEAD` must give `BENCHMARK_COMMIT` ([PBR-001]).
2. `git -C <dir> status --porcelain --untracked-files=no` must give no line ([PBR-001]). The
   benchmark ignores `cache/`, so prepared inputs are not a change.

`--inputs-dir` defaults to `<benchmark-dir>/cache`, where `scripts/inputs.py` of the clone writes.
The runner does not download or make inputs. The caller runs
`hatch run python <benchmark-dir>/scripts/inputs.py` one time. That script checks each expected
value and each fault against the files (INPUT-006). The runner then reads
`<benchmark-dir>/inputs/inputs.json`, and for each file that a row reads, `<inputs-dir>/<id>.<format>`,
it compares the size and the SHA-256 with the list ([PBR-002]).

The constant pins the rules that the code implements. A new benchmark commit can change a rule, so
a move of the constant is a change of the runner, with its own review.

The runner also reads `git -C <repo> rev-parse HEAD` of this repository for `tool.commit`. It stops
when `git status --porcelain --untracked-files=no -- src` gives a line, because the commit must be
the code that the rows measure.

### D3. The calls of the rows

The row process reads the bytes of each file that the row needs before it makes the starting object
(MEAS-003). For `resolve-profile` it parses the profile bytes with the parse function of the format
(MEAS-006 permits this preparation), and it keeps the catalog bytes for the resolver. The resolver is
`lambda uri: (catalog_bytes, uri)`. The base URI is
`https://example.org/oscal/nist.gov/SP800-53/rev5/json/profile.json`, as in
`scripts/bench_resolve_profile.py`. The relative `href` values of the NIST profiles resolve against
it, and the resolver ignores the URI. The runner does not remove links from the profile: the
resolver gives the bytes of the row format for each link (PROF-002), and the binding detects the
format from the bytes.

The timed call of `load-invalid` catches `OscalParseError` and returns the error. A call that
returns a document gives that document. Any other exception of a call ends the row with the outcome
`check-failed`, and `outcomeNote` gives the exception class and message (the tool ran the
operation, and the outcome is wrong).

### D4. Timing

The clock is `time.perf_counter_ns` (MEAS-011). The row process:

1. Times the first call and keeps its outcome.
2. Runs the check of the operation on that outcome ([PBR-005]). When it fails, the process reports
   `check-failed` with a note, and it takes no sample.
3. Makes warm-up calls until it made at least 3 and their total time is at least 1 s (MEAS-007).
4. Sets the batch size from the fastest warm-up call: 1 when that call took at least 50 ms, else
   `ceil(50 ms / fastest)` (MEAS-008).
5. Takes the samples. Before each sample it calls `gc.collect()` outside the timed region (MEAS-009).
   A sample is the time of the batch divided by the batch size. The default is 10 samples. The
   option `--samples` accepts an integer of 10 or more.

The process drops the outcome of each call after it reads the clock, so the next call starts with
no earlier result in memory. In a batch of more than one call, the release of an outcome is inside
the timed region. A probe with `hatch run python` timed one call of each of the 14 rows at 106 ms
or more on an Apple M4 Max, so each batch holds one call on that host. `medianMs` is `statistics.median` of the samples (RSLT-006).

### D5. Memory

A separate row process measures the memory of each row whose timing check passed (MEAS-013). It
reads the inputs, makes the starting object, calls `gc.collect()`, reads the current resident
memory as `beforeBytes`, makes one call, keeps the outcome, and reads the peak resident memory as
`peakBytes` (MEAS-014). It makes no warm-up call and takes no sample.

The values come from the standard library, so the runner needs no new dependency:

1. Peak: `resource.getrusage(resource.RUSAGE_SELF).ru_maxrss`. macOS gives bytes, and Linux gives
   KiB, which the runner multiplies by 1024.
2. Current on macOS: `task_info(mach_task_self(), MACH_TASK_BASIC_INFO, ...)` through `ctypes`, field
   `resident_size`. A probe with `hatch run python` on macOS arm64 returned 0 and a value close to
   `ru_maxrss`.
3. Current on Linux: the `VmRSS` line of `/proc/self/status`, in KiB.

On another platform the controller stops before the first row with a message that names the
platform.

Alternative: `psutil`. Rejected: a new dependency in a locked env needs lockfile changes, and the
project rules ask for a proposal before one. The standard library covers macOS and Linux, the
platforms of the development machines and of CI.

### D6. Checks of the outcome

The row process counts from the object model (LOAD-002), not from the input text. One function walks
a model: for each field of a `BaseModel` (`type(model).model_fields`), it adds the length of a list
whose alias is a counted name, and it walks each value, list and nested model. A `skip` argument
names aliases that it does not enter. This is the rule of `count` in `scripts/inputs.py` of the
benchmark, applied to the model.

1. `load`: the counts of `groups`, `controls`, `params`, `parts`, `props`, `links` and `resources`
   of the document equal `expected.counts` of `catalog`.
2. `load-invalid`: the outcome is an `OscalParseError` (LOAD-004). [PBR-006] applies after all rows.
3. `resolve-profile`: the set of the `id` values of each control at each depth of the result has
   `expected.controls` members, and the SHA-256 of the sorted identifiers, each with a line feed
   after it, in UTF-8, equals `expected.controlIdsSha256` (PROF-004). The sum over each control of
   the counts of `params`, `parts`, `props` and `links`, with `skip=("controls",)`, equals
   `expected.controlContents` (PROF-006).

### D7. Declared values

The row process does not declare values. The controller adds them to each row with the outcome
`ok`, from one pure function of the operation, the format and the two releases ([PBR-007],
[PBR-010], [PBR-008]):

1. `checks` as [PBR-010] states. The constant
   `BENCHMARK_CONSTRAINTS_RELEASE = "0.14.0+oscal.1.2.3"` holds the release of RSLT-013. When
   `SPEC_ARTIFACT_VERSION` of `scripts/spec_artifact.py` differs, `constraints` of a `load` row is
   `partial`, and `checksNote` is: "The binding evaluates constraints.json of oscal-bindings-specs
   <pinned>, not of v<benchmark release>. The entries that differ between the two releases are not
   evaluated as the benchmark release defines them."
2. `lazy` is `false`: pydantic builds each model during the parse, so MEAS-004 needs no visit.
3. `threads` is 1: the binding and pydantic-core use the calling thread only.
4. A `load-invalid` row has `errorMode` `all`: the schema check of pydantic-core reports each fault,
   and the binding has no limit on the number of entries. `errorsReported` is
   `len(error.errors)`. Its value must be 1 or more, or the schema rejects the file.
5. Each YAML row has `outcomeNote`: "PyYAML <version>, with libyaml" or "PyYAML <version>, without
   libyaml", from `yaml.__version__` and `yaml.__with_libyaml__`. The benchmark rule MEAS-012 does
   not say which parser of PyYAML is the default that a user gets, so the note makes the row
   readable either way.

### D8. The result file

The controller builds the file from these sources:

1. `benchmarkVersion`: `benchmarkVersion` of `inputs/inputs.json` of the clone.
2. `benchmarkCommit`: `BENCHMARK_COMMIT`, which [PBR-001] matched with the clone.
3. `generatedAt`: the UTC time at the end of the run, in the form `2026-12-27T10:00:00Z`.
4. `tool`: `name` `oscal-bindings`, `version` from `importlib.metadata.version("oscal-bindings")`,
   `url` `https://github.com/cairn-proofs/oscal-bindings-python`, and `commit` from D2.
5. `runtime`: `language` `Python`, and `version` from `platform.python_implementation()` and
   `platform.python_version()`, for example `CPython 3.14.8`.
6. `host`: `os` from `platform.platform()`, `arch` from `platform.machine()`, `cores` from
   `os.cpu_count()`, `memoryBytes` from `os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")`,
   and `cpu` from `sysctl -n machdep.cpu.brand_string` on macOS or the first `model name` line of
   `/proc/cpuinfo` on Linux.
7. `results`: the 14 rows in the order of [PBR-003], JSON before YAML for each input. `inputSha256`
   is the SHA-256 of the input of the row, and of the profile for `resolve-profile` (PROF-007).

The controller measures all `load` rows before any `load-invalid` row, and then applies [PBR-006]:
it sets a `load-invalid` row to `check-failed` and removes its times, its memory and its declared
values when the `load` row of its format is not `ok`.

It validates the file with `jsonschema_rs.validator_for` on `schema/result.schema.json` of the
clone, and collects every error with `iter_errors` ([PBR-009]). It writes the file through a
temporary file in the same directory and `os.replace`, with `json.dumps(..., indent=2)` and a final
line feed. `--output` defaults to `docs/perf-benchmark/oscal-bindings-python.json` of this
repository. Last, it prints a Markdown table with one line for each row: operation, input, format,
outcome, `constraints`, first call, median, and the two memory values in MB. That table is the
input of the section in `docs/PERFORMANCE.md`.

### D9. Error handling

| Operation | Failure | Kind | Caller receives | Output |
|---|---|---|---|---|
| Argument parse | Missing `--benchmark-dir`, `--samples` below 10 or not an integer | Fatal | Exit 2 | argparse message on stderr |
| Clone check | No git, not a git directory, other commit, changed tracked file | Fatal | Exit 2, no file | One line that names the cause, the commits or the files |
| Source check | Uncommitted change under `src/` | Fatal | Exit 2, no file | One line that names the files |
| Platform check | Not macOS and not Linux | Fatal | Exit 2, no file | One line that names `sys.platform` |
| Input check | Missing file, other size, other SHA-256 | Fatal | Exit 2, no file | One line for each bad file |
| Row call | The tool raises an unexpected exception, or the check fails | Recoverable | The row has `check-failed` and `outcomeNote` | One stderr line for the row |
| Row process | Non-zero exit, or stdout is not one JSON object | Fatal | Exit 1, no file | The stderr of the row process |
| Schema check | The file does not conform | Fatal | Exit 1, no file | One line for each schema error, with its instance path |
| Write | `OSError` | Fatal | Exit 1, no file at `--output` | The error message |

A run with rows of the outcome `check-failed` writes the file and exits 0. Such a row is a result,
and the printed table shows it. The runner prints one progress line on stderr for each row. It uses
no `logging` configuration.

The row process validates its row JSON: the mode, the operation and the format must be known values.
An unknown value is a defect of the controller, so the process exits 1 with a message.

### D10. Tests

`tests/test_perf_benchmark.py` and `tests/test_perf_benchmark_row.py` load the scripts with
`load_script` of `tests/support/scripts.py`. They use small catalogs and profiles that the tests
build, and a temporary git repository. They do not need the clone of the benchmark.

Unit tests:

1. The count walk: nested groups, controls inside controls, `props` of `metadata`, `resources` of
   `back-matter`, and `skip`.
2. The identifier hash: a known value for an input with an unsorted set.
3. The batch size and the warm-up stop rule, with call times that the test gives.
4. The declared values for each operation and format, for a pin that is and is not the benchmark
   release.
5. [PBR-006] on a list of rows.
6. The clone check: other commit and changed tracked file, in a temporary git repository.
7. The input check: missing file and other SHA-256.
8. The schema check: a row with 9 samples against a small schema that the test gives.
9. The current and peak resident memory on the platform of the test: two positive integers, and the
   peak is not below the current value.

Integration test: one `time` row process and one `memory` row process for `load` of a small JSON
catalog, started as the controller starts them, give 10 samples and two memory values. The warm-up
rule makes this test take about 2 s.

A test docstring cites a requirement as `PBR-001`, never a scenario. Until the archive adds `PBR` to
`openspec/spec-ids.yaml`, `tests/test_spec_coverage.py` reads a scenario token with that prefix as
a citation of the pinned artifact, and fails. For the same reason, no file outside the delta spec
holds a scenario token of `PBR`.

### D11. Documentation

1. `docs/PERFORMANCE.md`: a new section "OSCAL performance benchmark" after "Profile resolution",
   with the benchmark version and commit, the Python version, the host, the table that the runner
   printed, a link to the result file, and the statement that the rows with the garbage collector
   off in the other sections do not conform to the benchmark (MEAS-009), and the list of the issues
   of D12. Add the section to the contents, and the command to "How to measure".
2. `AGENTS.md`, Binding notes only: the two scripts in the directory map, and
   `docs/perf-benchmark/` under `docs/`.
3. `.agents/summary/components.md`: the two scripts in the script table.

### D12. Issues for unclear rules

The build files one issue in `cairn-proofs/oscal-perf-benchmark` for each rule that it found unclear
while it wrote and ran the runner. Source of the decision: issue #152 asks for these issues, the user approved that the build files
them itself with no further approval step (answer A at the build step), and a build that files them meets "Done when" item 2 of that issue in this change. One rule is known to be unclear now: MEAS-012
does not say if PyYAML with libyaml or the pure-Python PyYAML parser is the default that a user
gets (point 2 of issue #152). Each other unclear rule that the build finds also gets an issue.

For each rule:

1. Search with
   `gh issue list --repo cairn-proofs/oscal-perf-benchmark --state all --search "<rule id>"`, and
   read each hit. When an issue already asks the same question, do not file one. Link that issue.
2. Otherwise file it with
   `gh issue create --repo cairn-proofs/oscal-perf-benchmark --title "<RULE-ID>: <question>" --body-file <file>`.
   The title form follows the closed issues of that repository (for example
   "RSLT-005: state if threads includes the threads of the runtime"). The body states the rule, what
   the Python binding does, the reading that the result file uses, and a link to issue #152 of this
   repository. CONTRIBUTING.md of the benchmark asks for an issue when a rule is unclear.
3. Write the body files under `tmp/` of this repository, which git ignores.

The section of D11 lists each issue URL with its rule. The `outcomeNote` and `checksNote` values do
not hold the URLs: the result file states the measurement, not the state of the benchmark.

## Risks / Trade-offs

1. [The benchmark draft moves after this change] → The runner stops at another commit. A move of
   `BENCHMARK_COMMIT` is a change that reads the new rules first.
2. [The host is busy during the run] → The result is still a valid file, but its times do not
   compare (RSLT-008). The PERFORMANCE.md section states the host and asks for an idle host.
3. [`constraints` is `partial` until the pin moves to `0.14.0+oscal.1.2.3`] → [PBR-007] makes the
   value follow the pin with no code change. A rerun after issue #150 gives `full`.
4. [A YAML row measures the pure-Python parser on a platform with no libyaml wheel] → The
   `outcomeNote` of D7 names the parser.
