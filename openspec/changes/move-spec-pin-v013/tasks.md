# Tasks

Run every Python command through `hatch`. Pass pytest flags after `--`. Never edit
`src/oscal_bindings/v1/models.py`. Capture the output of a slow command once: `<command> >
./tmp/<name>.log 2>&1; echo "EXIT: $?"`. "Design Dn" names a decision of design.md.

## 1. Move the build pin

- [x] 1.1 In `./tmp/v013/`, download the release assets with `gh release download
  'v0.13.0+oscal.1.2.3' --repo cairn-proofs/oscal-bindings-specs --clobber`. Run the three checks of
  "Verify a release" in the store README: `shasum -a 256 -c SHA256SUMS`, `gh attestation verify`
  with `--cert-identity` for the tag and the `release-promotion/v1` predicate type, and `gh release
  verify-asset`. Each check exits 0, and the sha256 is
  `753f001dc6403294e017cae1d73bf0544cb7346fcd64e32a94968e688b89dfde`.
- [x] 1.2 In `scripts/spec_artifact.py`, set `SPEC_ARTIFACT_VERSION` to `0.13.0+oscal.1.2.3` and
  `SPEC_ARTIFACT_SHA256` to `753f001dc6403294e017cae1d73bf0544cb7346fcd64e32a94968e688b89dfde`.
  Update the two pin assertions in `tests/test_spec_artifact_script.py`. Keep
  `__oscal_schema_version__` at `1.2.3`. Check with `hatch test --
  tests/test_spec_artifact_script.py`.
- [x] 1.3 Run `hatch run generate`. Check that `git diff --exit-code --
  src/oscal_bindings/v1/models.py` reports no change, and that
  `src/oscal_bindings/v1/constraints.json` changes. If a guard fails, stop and report. Set the count
  in `tests/test_jsonpath.py` to 320 and "the 319 entries" in `docs/PERFORMANCE.md` to "the 320
  entries" (design D1). Check with `hatch test -- tests/test_jsonpath.py
  tests/test_constraints_data.py tests/test_constraints_oracle.py`.
- [x] 1.4 Run `mise run archive`. Check that `shasum -a 256
  tests/.corpus_cache/oscal-bindings-specs.tar.gz` prints the new sha256.
- [x] 1.5 Change the pin `0.12.0+oscal.1.2.3` to `0.13.0+oscal.1.2.3` in step 1 of "Code Generation
  Pipeline" of `DEVELOPING.md`, in item 1 of "Code Generation Pipeline" of the binding notes of
  `AGENTS.md`, and in `.agents/summary/architecture.md`, `components.md`, `dependencies.md`,
  `index.md`, `review_notes.md` and `workflows.md`. Check that `git grep -n -F "0.12.0" -- .
  ':!openspec/changes' ':!openspec/traceability.json'` finds nothing.

## 2. Move the record

- [x] 2.1 Copy `openspec/config.yaml` and `openspec/spec-ids.yaml` to `./tmp/v013/before/`. Edit
  `pin.sha256` in `openspec/traceability.json` to the new sha256. Extract
  `templates/binding/bin/install.sh` from the new archive to `./tmp/v013/`, and run it in the
  repository root with no `--archive` and no `--sha256` (design D2). Then run `hatch run python
  scripts/headers.py --fix`. Check that `git diff` shows the new `.githooks/pre-commit` with the
  license header, the marked contract store block at the top of `AGENTS.md` with the section
  "Binding notes" unchanged, and `pin.archive` as the URL of the 0.13.0 asset. Check with `cmp` that
  `openspec/config.yaml` and `openspec/spec-ids.yaml` equal the copies. Run `hatch test --
  tests/test_headers.py` and `hatch test -- tests/test_binding_record.py -k "pyb_001 or pyb_002"`.
  Both pass.
- [x] 2.2 Add the statuses of design D3 to `requirements` in the record: `not-implemented` for
  PRS-025, PRS-026, PRS-027, PRR-052, PRR-053 and SRF-022, `implemented` for PRR-051, and
  `not-offered` for REF-012 and SRF-020. Add PRR-051 to the `requirements` of the `resolve_profile`
  entry, after PRR-050. Keep every other status and citation. Check that the record holds 189
  statuses (181 `implemented`, 6 `not-implemented`, 2 `not-offered`), and that the pinned checker
  (`node <archive>/templates/binding/bin/check-binding.mjs --contract-store <archive>`) reports no
  `[record-requirements]` failure.
- [x] 2.3 In `DEVELOPING.md`, rewrite step 6 of "Moving the pin to a new spec artifact" for the
  0.13.0 script: it writes the hook, the contract store block of `AGENTS.md` and `pin.archive`, and
  it does not write `openspec/config.yaml` or `openspec/spec-ids.yaml`. Add the run of `hatch run
  python scripts/headers.py --fix` after each run of the script. Rewrite the hook paragraph: the
  hook needs `openspec` on the `PATH` only when the staged files hold `openspec/spec-ids.yaml`, and
  this repository commits that file. Check that each command in the new text exists
  (`scripts/headers.py`, `mise run archive`, the script path in the archive).

## 3. Teach the conformance runner the 0.13.0 corpus

- [x] 3.1 In `tests/test_conformance.py`, add `expected-version-property` to the `parse` fields of
  `_EXPECTED_FIELDS`, add `_version_property(error)` (returns `None`, docstring names #147), and
  compare it in `_parse` (design D4). Check with `hatch test -- tests/test_conformance.py -k
  every_corpus_case_is_supported`: the test passes.
- [x] 3.2 In `_resolution`, run the operation through a new `_returned(run)` when the case has no
  `expected-category` (design D5). Add a unit test that `_returned` turns an `OscalResolutionError`
  into `AssertionError` and returns the value of a run that does not raise. Check with `hatch test
  -- tests/test_conformance.py -k returned`.
- [x] 3.3 In `tests/support/expected_failures.py`, add the rules of design D6: `expected_failures`
  selects each `parse` case with an object `expected-version-property`, and the five literal
  `resolve-profile` ids, each with
  `https://github.com/cairn-proofs/oscal-bindings-python/issues/147`. Add `expected_detail_failures`
  for the `parse` cases that cite a PRS-026 scenario and have `expected-category`. Use it in
  `_load_cases(detail=True)`. Extend `test_every_expected_failure_names_a_corpus_case` to both
  functions. In `tests/test_binding_record.py`, compare `corpus.expected` with the union of both
  functions. Update the docstrings of `expected_failures.py` and `tests/test_conformance.py`, the
  expected-failures paragraph of `DEVELOPING.md`, and the bullet "Expected conformance failures are
  local" of the binding notes of `AGENTS.md`. Check with `hatch test -- tests/test_conformance.py`:
  no test fails, and the summary shows 14 xfailed (10 in `test_case`, 4 in `test_case_detail`).

## 4. Cover each scenario of 0.13.0

- [x] 4.1 Add the test citations of design D7 item 1: SRF-016.04 on
  `test_the_pinned_checker_accepts_the_record`, PRR-041.01 on
  `test_prr_041_a_major_version_that_differs_is_a_resolution_error` (no new pair), and PRR-027.07 on
  `test_prr_027_the_comparison_reads_each_part_as_a_number`. Check with `hatch test --
  tests/test_profile_assembly.py -k "prr_041 or prr_027"`. In `tests/test_reference_resolution.py`,
  add a test next to `test_json_after_whitespace_and_a_bom` that cites REF-009.05: it resolves an
  import whose bytes are the UTF-8 byte order mark then a JSON catalog, patches
  `oscal_bindings.v1.extensions.yaml_io._parse_oscal_yaml` to fail, and asserts a `CatalogDocument`
  target (design D7 item 1.3). Check with `hatch test -- tests/test_reference_resolution.py -k bom`.
- [x] 4.2 Add the records of design D7 items 2 and 3 to `tests/support/spec_not_applicable.py`, in
  the sections of their capabilities. Each `KNOWN GAP` reason names its issue URL (#147 or
  #149). PRR-041.03 is a #147 gap.
- [x] 4.3 In `tests/support/spec_scenarios.py`, skip the paths under `.agents/tasks/` in the text
  scan (design D7 item 4). Check with `hatch test -- tests/test_spec_coverage.py`: no uncited
  scenario and no stale citation.

## 5. Corpus result and badge

- [x] 5.1 Run `OSCAL_CORPUS_RESULTS=./tmp/corpus-results.json hatch test --
  tests/test_conformance.py`. Check that the file has `failed` empty and the 10 `expected` ids of
  design D8. Copy both arrays to `corpus` in the record, and set `corpus.cases` to 572.
- [x] 5.2 Run `./tmp/v013/install.sh` again as in task 2.1, then `hatch run python
  scripts/headers.py --fix`. Check that `badge` is `0.13.0+oscal.1.2.3 | 96% implemented | 100% pass
  (10 expected failures)`, that the pinned checker exits 0, and that `hatch test --
  tests/test_binding_record.py tests/test_headers.py` passes.
- [x] 5.3 Run `openspec validate --all --strict`. It exits 0.

## Workflow follow-up

- [x] The test step of the workflow runs `hatch test --all` and `hatch run release`.
- Archive the change after review, in the pull request that implements it.
- Close issue #135 when the pull request merges.
