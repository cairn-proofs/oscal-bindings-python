# Performance of oscal-bindings (Python)

This file holds every performance number of the project: parse time, garbage collection, memory, YAML cost, serialization time, and the cost of the constraint check. The README, the other `docs/` pages, `DEVELOPING.md`, and `AGENTS.md` point here and state no number of their own. A pull request that changes a number here updates this file in the same change.

Absolute times depend on the machine, so compare ratios. Each section names its Python version. The document is the NIST SP 800-53 rev5 catalog (10.4 MB of JSON, 7.3 MB of YAML) unless a section says otherwise.

## Contents

- [Parse time and garbage collection](#parse-time-and-garbage-collection)
- [Memory](#memory)
- [YAML cost](#yaml-cost)
- [Serialization](#serialization)
- [Datatype checks](#datatype-checks)
- [Error path: selected union branch](#error-path-selected-union-branch)
- [Duplicate-key check](#duplicate-key-check)
- [Declared version check](#declared-version-check)
- [Constraint evaluation](#constraint-evaluation)
- [Reference resolution](#reference-resolution)
- [Profile resolution](#profile-resolution)
- [OSCAL performance benchmark](#oscal-performance-benchmark)
- [Design changes with a measured effect](#design-changes-with-a-measured-effect)
- [How to measure](#how-to-measure)

## Parse time and garbage collection

These numbers are for the parse before the constraint check of #102. The check adds the time and memory in [Constraint evaluation](#constraint-evaluation).

Python 3.14. A parse of the catalog takes about 60 ms of validation work. It creates about 174,000 objects that Python's cyclic garbage collector tracks. At the default GC threshold, the parse starts about 87 collections. Each collection also scans a part of the objects that the process already holds, so the GC time of a parse increases with the documents that your application keeps:

| Parsed documents that the process holds | Parse time | GC part |
|---|---|---|
| 0 | 85 ms | 28 ms |
| 1 | 113 ms | 58 ms |
| 3 | 195 ms | 139 ms |
| 3, after `gc.freeze()` | 74 ms | 16 ms |
| 1, with `gc.set_threshold(50_000)` | 65 ms | 9 ms |

The library does not change the GC settings, because they apply to the full process and to all of its threads. Your application can change them:

1. After it loads documents that it keeps for a long time, call `gc.freeze()`. The collector then does not scan those objects again.
2. For a batch job that parses many documents, raise the first GC threshold, for example `gc.set_threshold(50_000)`. A higher threshold uses more memory between collections.

## Memory

Peak traced memory of one parse, measured with `tracemalloc` on Python 3.14 (`scripts/bench_memory.py`). The factor is the peak divided by the input size.

| Input | Input size | Peak | Factor |
|---|---|---|---|
| Catalog, `parse_oscal` | 10.4 MB | 80 MB | about 7.7x |
| Catalog, `parse_oscal_yaml` | 7.3 MB | 84 MB | about 11.5x |
| Flow mapping of 150,000 unknown short keys, `parse_oscal` | 2.0 MB | 157 MB | about 79x |
| Flow mapping of 150,000 unknown short keys, `parse_oscal_yaml` | 1.7 MB | 159 MB | about 94x |

The mapping rows include the conversion of error entries to locations (#101); before it, they peaked at 144 MB and 148 MB. The catalog row includes about 10.5 MB for the text of the duplicate-key check, which does not raise the memory of the process (see [Duplicate-key check](#duplicate-key-check)), and about 34 MB for the decoded document and the numbered walk of the constraint check (see [Constraint evaluation](#constraint-evaluation)). Before #102 the two catalog rows were 46 MB and 84 MB.

The limits on alias expansion and nesting depth do not bound the size of the input. Memory grows linearly with the input size, at a higher factor for YAML than for JSON. A node-dense input costs more on both paths:

- A flow sequence of one-character scalars peaks at about 43 times its size. A test keeps that factor below 60. Scalar nodes share one empty `items` list and the walk joins its output in chunks, which cut the factor of the catalog from 16 to 11, and this factor from 81 to 43.
- The flow mapping above is invalid input: every unknown key is one entry of the parse error. Most of its peak is the JSON validation step that both paths share. Since #42 (#46), an error entry whose failing value is an object or an array keeps no copy of that value. The JSON-path peak of this input was 297 MB before that change (about 149 times the input size), and 144 MB after it.
- A catalog without `metadata` left 25.7 MB held after the `OscalParseError` was raised, before #42. The error now holds 1.6 KB.
- An input just under either alias limit peaks below 15 MB, and a test keeps the peak below 100 MB. A design that counted all emitted nodes against 5,000,000, which was rejected, let a 3.5 KB alias bomb reach 334 MB before the parser rejected it.

Cap the size of untrusted input before you parse it.

## YAML cost

For the catalog (7.3 MB of YAML), `parse_oscal_yaml` takes 0.8 s with libyaml (`CSafeLoader`) and 3.4 s with the pure-Python parser, against 0.2 s for `parse_oscal` on the 10.4 MB JSON. These times come from the release of the YAML feature (#32). The parser uses libyaml whenever PyYAML has it. The serializer picks `CSafeDumper` or `SafeDumper` the same way.

## Serialization

`hatch run python scripts/bench_serialization.py`, median of 7 per run; "after" is the median of 3 runs, which varied by up to about 30% on the compact row. Python 3.12.14, pydantic 2.13.5, pydantic-core 2.46.5. These numbers come from the change that made every serialization path emit valid OSCAL (issue #5). The serialize-time regression is accepted as the price of valid OSCAL on every path; parse is unchanged. Before, `model_dump_json()` and `to_json` emitted invalid OSCAL (Python names, `null`s), so those rows are not like-for-like. The per-field `exclude_if` change below (issue #8) removed most of this regression.

| Path | Before ms | After ms | Ratio | Output after |
|------|----------:|---------:|------:|-------------:|
| `parse_oscal(bytes)` | 288.9 | 292.7 | 1.01x | - |
| `serialize_oscal(doc, indent=None)` | 27.3 | 125.6 | 4.6x | 4.88 MB (same) |
| `serialize_oscal(doc)` | 63.1 | 168.4 | 2.7x | 10.44 MB (same) |
| `doc.model_dump_json()` | 66.1 (invalid) | 165.8 | 2.5x | 4.88 MB (was 7.57 MB) |
| `pydantic_core.to_json(doc)` | 63.7 (invalid) | 170.6 | 2.7x | 4.88 MB (was 7.53 MB) |

### Per-field `exclude_if` (issue #8)

`omit_none` as `Field(exclude_if=...)` on each of the 982 fields of the object models (698 optional, 284 required) replaced the wrap `model_serializer` of `OscalBaseModel`, so pydantic-core drops a `None` and no Python callback runs per model node. A required field has it too, so a `None` that a caller sets by `model_construct` or by assignment is dropped as before. Output is byte-identical, and `model_json_schema` is unchanged in both modes: `OscalBaseModel.__get_pydantic_json_schema__` lists the required fields again in the serialization schema, which pydantic otherwise drops for a field with `exclude_if`. The hook runs when a schema is built, not when a value is serialized.

`hatch run python scripts/bench_serialization.py` on the NIST SP 800-53 rev5 catalog (10.4 MB of JSON), median of 7 per run, then the median of 3 runs. The runs of `main` and the branch alternate on one machine. Python 3.13.18, pydantic 2.14.3, pydantic-core 2.50.4.

| Path | Before, GC on ms | After, GC on ms | Before, GC off ms | After, GC off ms | Ratio, GC on |
|---|---:|---:|---:|---:|---:|
| `parse_oscal(bytes)` | 190.0 | 183.7 | 129.3 | 132.4 | 0.97x (noise) |
| `serialize_oscal(doc, indent=None)` | 311.6 | 72.5 | 292.8 | 63.5 | 0.23x |
| `serialize_oscal(doc)` | 341.1 | 100.4 | 329.2 | 95.6 | 0.29x |
| `doc.model_dump_json()` | 327.2 | 77.3 | 314.4 | 69.3 | 0.24x |
| `pydantic_core.to_json(doc)` | 332.6 | 72.3 | 314.6 | 68.0 | 0.22x |

Compact serialization is about 4.3x faster with the GC on and 4.6x with it off. Parse is not touched by the change; its row differs by run-to-run noise. Covering the 284 required fields costs about 5% against a version that covered the 698 optional fields only. The absolute times are higher than in the tables above because this machine and Python are different, so compare the ratios.

### Datetime fraction digits (issue #19)

The date-time fields are `OscalDateTime`, a `datetime` subclass that keeps every fraction digit of the text. A parse of a datetime now calls a Python wrap validator, and a JSON serialization of one calls a Python function. The NIST SP 800-53 rev5 catalog has 8 datetime fields, so the test is whether a parse and a serialization of a real document move.

`hatch run python scripts/bench_serialization.py` on that catalog (10.4 MB of JSON), median of 7 per run, then the median of 3 runs. The runs of `main` (with the `exclude_if` change above) and the branch alternate on one machine. Python 3.13.18, pydantic 2.14.3, pydantic-core 2.50.4.

| Path | Before, GC on ms | After, GC on ms | Before, GC off ms | After, GC off ms |
|---|---:|---:|---:|---:|
| `parse_oscal(bytes)` | 184.1 | 183.3 | 131.2 | 131.7 |
| `serialize_oscal(doc, indent=None)` | 69.5 | 70.0 | 59.2 | 59.9 |
| `serialize_oscal(doc)` | 104.3 | 101.8 | 91.6 | 96.8 |
| `doc.model_dump_json()` | 72.5 | 74.3 | 64.3 | 64.7 |
| `pydantic_core.to_json(doc)` | 76.9 | 74.8 | 62.5 | 63.7 |

No row moves beyond the run-to-run noise of this machine: the largest difference is 6%, in `serialize_oscal(doc)` with the GC off, and the runs of one tree differ by as much. The compact output is 54 bytes longer, because the type writes a datetime as the text wrote it: the catalog writes eight of them with a zero fraction (`.000000`) that the old type dropped. A document with many datetimes pays one Python call for each; the cost for such a document is not measured here.

## Datatype checks

The change that enforces the OSCAL datatype constraints (#77) replaced `AnyUrl`, `EmailStr`, and the unchecked `AwareDatetime` and `str` fields with four hand-written types (`v1/_datatypes.py`). Each value of those types now passes one to three `pattern` steps in pydantic-core (the Rust `regex` engine), and a `datetime` that a caller gives in Python input passes one Python call. The target was no measurable slowdown of a parse of the catalog.

`hatch run python scripts/bench_serialization.py`, median of 7 per run, then the median of 3 runs. The runs of the tree before and after the change alternate on one machine. Python 3.14.8, pydantic 2.14.2, pydantic-core 2.50.2. The catalog has 10.4 MB of JSON.

| Path | Before, GC on ms | After, GC on ms | Before, GC off ms | After, GC off ms |
|---|---:|---:|---:|---:|
| `parse_oscal(bytes)` | 64.0 | 61.1 | 47.2 | 45.6 |
| `serialize_oscal(doc, indent=None)` | 135.6 | 132.7 | 128.8 | 125.7 |
| `serialize_oscal(doc)` | 144.0 | 140.4 | 137.6 | 134.1 |
| `doc.model_dump_json()` | 142.0 | 138.8 | 135.3 | 132.4 |
| `pydantic_core.to_json(doc)` | 143.0 | 138.6 | 136.0 | 132.7 |

The after column is 2 to 5% lower in each row, also in the serialization rows that the change does not touch, so read it as no slowdown, not as a speedup. The validation of the four datatypes costs less than the difference between the runs.

`import oscal_bindings` takes 159.5 ms before and 150.0 ms after (median of 9 fresh processes, `python -X importtime`). The runtime no longer imports `email-validator`.

`scripts/bench_memory.py`: the peak of `parse_oscal` for the catalog is 36.5 MB before and 35.3 MB after. The other three rows of [Memory](#memory) are the same.

## Error path: selected union branch

Python 3.13. A failing parse of a union object keeps only the entries of the selected branch (PRS-014). To find the branch, the error path runs `json.loads` on the input again. A parse that succeeds does not run it. Measured on the NIST SP 800-53 rev4 catalog (about 5 MB as indented JSON) with one added parameter whose `select` has `how-many` set to `seven`. Median of 9 parses, two runs each, with a small script around `parse_oscal`:

| | Before | After |
|---|---|---|
| Parse time, GC enabled | 0.099 s (both runs) | 0.108 s and 0.126 s |
| Parse time, GC disabled | 0.066 s and 0.070 s | 0.082 s and 0.085 s |
| Error entries | 2 | 1 |
| `tracemalloc` peak | 17.3 MB | 17.3 MB |

The failing parse takes about 10% to 25% longer, and the peak does not change.

## Duplicate-key check

Python 3.14.8, pydantic 2.14.2, Apple M4 Max. Since #101, `parse_oscal` and `validate_oscal` scan the text with `json.loads` for an object that has a key twice. The scan uses `object_pairs_hook`, builds no dict and no number, and keeps nothing between objects. It runs only on a document that the validation accepted. The YAML parsers do not run it: the YAML reader rejects a duplicate key itself. Each time is the median of 5 alternating rounds, and each round is a median of 15 JSON runs (7 for the mapping) or 5 YAML runs. The input is the catalog unless the row names another one.

| | Before #101 | Scan before validation | Now: scan after validation |
|---|---:|---:|---:|
| `parse_oscal(bytes)`, GC enabled | 58.4 ms | 79.5 ms | 79.8 ms |
| `parse_oscal(bytes)`, GC disabled | 43.4 ms | 64.6 ms | 64.3 ms |
| `parse_oscal(str)`, GC enabled | 58.6 ms | 84.2 ms | 85.1 ms |
| `parse_oscal(str)`, GC disabled | 43.6 ms | 69.3 ms | 69.9 ms |
| Catalog without `metadata`, GC enabled | 79.7 ms | 102.4 ms | 82.9 ms |
| Catalog without `metadata`, GC disabled | 62.2 ms | 84.9 ms | 65.2 ms |
| 150,000-key invalid mapping, GC enabled | 158 ms | 296 ms | 271 ms |
| 150,000-key invalid mapping, GC disabled | 142 ms | 228 ms | 213 ms |
| `parse_oscal_yaml`, GC enabled | 609 ms | 607 ms | 614 ms |
| `parse_oscal_yaml`, GC disabled | 523 ms | 523 ms | 524 ms |
| `tracemalloc` peak of `parse_oscal(bytes)` | 35.3 MB | 35.3 MB | 45.8 MB |
| Growth of the resident set, one `parse_oscal(bytes)` in a new process (macOS) | 52.7 MB | 63.2 MB | 63.2 MB |

Facts that shaped the design:

1. The scan costs about 15 ms (the scanner alone, with a no-op hook) plus about 4 ms for the hook. Python's `json` builds each string of the document, so the scan cannot be much cheaper. A thread does not help: both the scan and pydantic-core hold the GIL.
2. The scan decodes `bytes` as Latin-1, one byte for each character (about 10 MB for the catalog). The catalog has non-ASCII characters, so a UTF-8 decode needs two bytes for each character (about 21 MB). With a UTF-8 decode after the validation, the traced peak was 66.7 MB, and the scan was about 5 ms slower. Latin-1 is safe because the keys of an accepted document are ASCII field aliases.
3. The scan runs after the validation, because the scanner of `json` recurses on the C stack and only the validation bounds the nesting depth. A scan before the validation ended the process on hostile nesting.
4. The text of the scan is in memory with the model, which adds 10.5 MB to the traced peak. The resident set grows by the same amount in both orders, so the order does not change the memory of the process. A `str` input is not decoded, and its traced peak (45.2 MB) is the same as before #101.
5. A depth check before the scan, made of C-level `bytes` operations, was also measured. Against the scan before the validation it added about 36 ms to a parse of the catalog (GC enabled and disabled) and about 11 MB to the growth of the resident set. Removing the escape sequences from the text was about 23 ms of that time.

A rejected document is not scanned.

The conversion of error entries to locations (`v1/_locations.py`) costs time and memory for an input with very many errors: see the mapping rows above, whose traced peak is 157 MB against 144 MB before #101. The first version of the conversion peaked at 191 MB. These changes cut it: it edits the entries in place and empties the input list, it asks Pydantic for no `url`, it caches the text of each field alias, and it checks for a contradicted shape entry only when one exists.

## Declared version check

Python 3.14.8, pydantic 2.14.2, Apple M4 Max, macOS 26.7.3 on arm64. A small
script, `tmp/bench_declared_version.py` (not committed), reads the rev5 catalog
as bytes. It prints the median of 15 runs of `parse_oscal(bytes)` for the
catalog, the catalog without `metadata`, and the catalog with the member
`"x": 1` added to the body. It runs once with the garbage collector enabled and
once with it disabled, and catches `OscalParseError`. The third input declares
`1.2.2`, so its schema failure runs the declared-version probe and the UTF-8
duplicate-key scan. The second input has no declared version.

| Input | GC | Before (ms) | After (ms) |
|---|---|---:|---:|
| Catalog | enabled | 271.079 | 287.234 |
| Catalog | disabled | 203.023 | 213.259 |
| Catalog without `metadata` | enabled | 109.055 | 119.604 |
| Catalog without `metadata` | disabled | 60.868 | 69.315 |
| Catalog with an unknown body member | enabled | 94.642 | 124.909 |
| Catalog with an unknown body member | disabled | 45.071 | 62.145 |

## Constraint evaluation

Python 3.14.8, pydantic 2.14.2, pydantic-core 2.50.2, Apple M4 Max. Since #102, `parse_oscal`, `validate_oscal`, and the other parse operations check a document that conforms to the schema against the constraint manifest of the pinned spec artifact. The check decodes the JSON text again with `json.loads`, numbers each node of the decoded document in one walk, and runs the 320 entries of the manifest on that walk. It runs only on a document that the validation accepted. The document is the catalog: 10.4 MB, 184,785 nodes, and no constraint failure. Each time is the median of 25 runs after one warm-up (`scripts/bench_constraints.py`).

| Path | GC on | GC off |
|---|---:|---:|
| `parse_oscal(bytes)`, no constraint step (as before #102) | 81.6 ms | 66.1 ms |
| `parse_oscal(bytes)` | 226 ms | 201 ms |
| `validate_oscal(bytes)` | 235 ms | 200 ms |
| Constraint step: JSON decode | 25.0 ms | 21.4 ms |
| Constraint step: numbered walk | 20.6 ms | 20.6 ms |
| Constraint step: all entries, walk included | 113 ms | 108 ms |

| | Before #102 | Now |
|---|---:|---:|
| `tracemalloc` peak of `parse_oscal(bytes)` | 45.3 MB | 77.7 MB |
| First load of the shipped manifest in a process (read and compile of 556 queries) | none | 20 ms |

Facts that shaped the design:
1. The target of the change was a parse of at most 3 times the time before #102. The measured ratio is 2.8 with the GC on and 3.0 with the GC off. The first version took 5.3 times as long (423 ms with the GC on). The changes since then: a filter test runs as a function that is built one time for each run (a member name that exists or that equals a string needs no generic walk); the target nodes of an entry come from one batch selection over all context nodes, not one selection for each context node; the walk that numbers the nodes keeps no parent list (built when a failure needs a location), records only the nodes with the names that a `..['x']` segment uses, and tests a node type with a tuple (`isinstance(value, dict | list)` builds a new union object on each call, and it cost 20 ms in the walk); a key field that is one chain of member names reads the value from the document without a selection.
2. The largest cost of the entries is the evaluation of filter expressions (`[?...]`) on the target nodes of the `allowed-values` entries. The numbered walk costs 21 ms, and a descendant segment (`..['x']`) then finds its nodes by binary search, with no scan of the subtree.
3. A `matches` pattern runs in the Rust `regex` engine of pydantic-core, with one validator for each distinct pattern. A document with no failure never raises the error that a mismatch needs.
4. The second `json.loads` is the reason for 25 ms of the cost and for the decoded document in the peak. The check cannot use the model, because the queries select nodes of the JSON text, and the model has Python names and types.

## Reference resolution

Python 3.14.8. `resolve_link` (#113) takes a `link` location of one typed document and returns the back-matter resource that it names. Each call serializes the whole document (`model_dump_json` and `json.loads`), then selects the links of the `index-back-matter-resource` rules on that JSON, so the cost of one call grows with the size of the document and has no part that depends on the link. The document is the catalog, which has 838 selected links. Each time is the median of 15 runs after one warm-up (`scripts/bench_resolve_link.py`).

| Step | GC on | GC off |
|---|---:|---:|
| `resolve_link`, one call | 74.3 ms | 70.1 ms |
| Serialization of the document | 41.6 ms | 37.6 ms |
| Selection of the links | 32.5 ms | 32.7 ms |

A loop that resolves each of the 838 links takes about 62 s. The library keeps no cache between calls, on purpose: the models are mutable, so a cache that keys on the document would return the links of an earlier state after the caller edits the document. A caller that resolves many links of a document that it does not change can read the back-matter resources once and look up the UUIDs itself.

## Profile resolution

Python 3.14.8, pydantic 2.14.2, pydantic-core 2.50.2, Apple M4 Max. `resolve_profile` (#114) resolves one profile against the catalog. Each call parses the catalog target against the schema, selects the controls, merges, applies the `modify` section, prunes, derives the `uuid`, and checks the result against the schema. The resolver gives the bytes of the catalog from memory, so no time is a file read. The profiles are the four SP 800-53 rev5 baseline profiles of the NIST content. Each imports the rev5 catalog (10.4 MB) and uses `as-is` merging. Each time is the median of 7 runs after one warm-up (`scripts/bench_resolve_profile.py`).

| Baseline | Controls in the result | GC on | GC off |
|---|---:|---:|---:|
| LOW | 149 | 203 ms | 177 ms |
| MODERATE | 287 | 241 ms | 210 ms |
| HIGH | 370 | 260 ms | 230 ms |
| PRIVACY | 102 | 185 ms | 158 ms |

The library keeps no cache between calls. A caller that resolves one profile many times can keep the result.

## OSCAL performance benchmark

`scripts/perf_benchmark.py` runs the draft 0.2.0 of the neutral
[OSCAL performance benchmark](https://github.com/cairn-proofs/oscal-perf-benchmark) at
commit `f39adf8d0407f9a4105b5a822c42c2034d9cd4f1`. The run measured the 14 rows of
`load`, `load-invalid`, and `resolve-profile` in JSON and YAML. Each row used a new
process for its samples and another for its resident memory. The table shows the first
call, the median of 10 samples, and the resident memory before and after one call. The
[result file](perf-benchmark/oscal-bindings-python.json) holds every sample and the
checks that each row declares.

The host was an Apple M4 Max with 16 cores and 64 GiB of memory, macOS 26.7.3 on arm64,
and CPython 3.14.8. The YAML rows used PyYAML 6.0.3 with libyaml. The runner took the
measurements on an idle host. The table states the median of each row, not a combined
score. Compare two rows only when their operation, input, format, checks, and host are
equal, as RSLT-008 states.

| Operation | Input | Format | Outcome | Constraints | First call (ms) | Median (ms) | Before (MiB) | Peak (MiB) |
|---|---|---|---|---|---:|---:|---:|---:|
| load | catalog | json | ok | partial | 287.842 | 245.896 | 58.8 | 185.6 |
| load | catalog | yaml | ok | partial | 853.903 | 802.599 | 56.0 | 180.1 |
| load-invalid | catalog-invalid-early | json | ok | none | 108.515 | 105.723 | 59.1 | 127.5 |
| load-invalid | catalog-invalid-early | yaml | ok | none | 698.586 | 669.840 | 55.9 | 141.8 |
| load-invalid | catalog-invalid-late | json | ok | none | 108.747 | 103.809 | 58.9 | 129.7 |
| load-invalid | catalog-invalid-late | yaml | ok | none | 663.723 | 626.386 | 56.0 | 141.8 |
| load-invalid | catalog-invalid-many | json | ok | none | 109.715 | 100.739 | 59.0 | 159.8 |
| load-invalid | catalog-invalid-many | yaml | ok | none | 670.876 | 616.419 | 56.1 | 151.1 |
| resolve-profile | profile-low | json | ok | none | 227.627 | 199.492 | 64.0 | 166.9 |
| resolve-profile | profile-low | yaml | ok | none | 718.290 | 729.228 | 64.2 | 185.3 |
| resolve-profile | profile-moderate | json | ok | none | 258.153 | 233.197 | 64.0 | 169.4 |
| resolve-profile | profile-moderate | yaml | ok | none | 747.680 | 763.739 | 64.2 | 188.4 |
| resolve-profile | profile-high | json | ok | none | 277.634 | 306.032 | 64.0 | 168.8 |
| resolve-profile | profile-high | yaml | ok | none | 776.814 | 787.720 | 64.0 | 186.1 |

The `load` rows declare `constraints` as `partial` because this binding pins the
constraint manifest of `oscal-bindings-specs` `0.13.0+oscal.1.2.3`, while the
benchmark names `v0.14.0+oscal.1.2.3`. `checksNote` in the result file states
the difference. `resolve-profile` declares `constraints` as `none` because the
binding checks the schema of the catalog and of the result, not their constraints.

The rows in the other sections that disable the garbage collector are diagnostics.
They do not conform to MEAS-009, which requires the default GC settings during a
sample. The benchmark runner keeps those settings and starts a full collection
before each sample.

1. [MEAS-012](https://github.com/cairn-proofs/oscal-perf-benchmark/issues/26)
   asks which PyYAML parser is the default that a user gets. The runner uses the
   parser of the installed PyYAML build, and each YAML row records it in
   `outcomeNote`.

## Design changes with a measured effect

| Change | Effect | Measured on |
|---|---|---|
| Union fields validate `left_to_right` (#43) | About 18% faster parse of the catalog, because validation stops at the first variant that validates, which is the variant that smart mode picks. | The catalog |
| Duplicate-key check after the validation, on Latin-1 text (#101) | Cost, not a gain: +21 ms on the JSON parse of the catalog (58 ms to 80 ms with GC on), +10.5 MB on the traced peak, +10.5 MB on the resident set. | See [Duplicate-key check](#duplicate-key-check) |
| The constraint check on each parse (#102) | Cost, not a gain: +144 ms on the JSON parse of the catalog (82 ms to 226 ms with GC on), +32 MB on the traced peak. | See [Constraint evaluation](#constraint-evaluation) |
| The declared version check (#147) | Cost: the catalog 271.1 to 287.2 ms with GC on and 203.0 to 213.3 ms with GC off; the catalog with an unknown body member 94.6 to 124.9 ms with GC on and 45.1 to 62.1 ms with GC off. | See [Declared version check](#declared-version-check) |
| An error entry keeps no copy of an object or array input (#42) | Peak of the 150,000-key invalid mapping: 297 MB to 144 MB. Held after the raise, for a catalog without `metadata`: 25.7 MB to 1.6 KB. | See [Memory](#memory) |

## How to measure

- `hatch run python scripts/bench_serialization.py` reports parse and serialize time, with the GC enabled and disabled.
- `hatch run python scripts/bench_constraints.py` reports the parse time with and without the constraint step, the time of its stages, and the traced peak, with the GC enabled and disabled.
- `hatch run python scripts/bench_resolve_link.py` reports the cost of one `resolve_link` call and its two steps, with the GC enabled and disabled.
- `hatch run python scripts/bench_resolve_profile.py` reports the cost of one `resolve_profile` call on each of the four SP 800-53 rev5 baseline profiles, with the GC enabled and disabled.
- `hatch run python scripts/bench_memory.py` reports the peak memory of the rows in [Memory](#memory). Both scripts read the catalog from `tests/.corpus_cache/`, which the first run of `hatch test` fills. Pass `--catalog` or `--catalog-dir` to use another copy.
- `hatch run python scripts/perf_benchmark.py --benchmark-dir /path/to/oscal-perf-benchmark-f39adf8`
  runs the 14 rows of the OSCAL performance benchmark and writes the result file and the table
  in [OSCAL performance benchmark](#oscal-performance-benchmark). Run it on an idle host. Before
  the first run, prepare the pinned inputs with
  `hatch run python /path/to/oscal-perf-benchmark-f39adf8/scripts/inputs.py`.
- Timing is not a CI test: four Pythons under xdist make it flaky. A pull request reports before and after numbers instead, with the GC enabled and disabled, and a change that claims a speedup states its numeric target first.
