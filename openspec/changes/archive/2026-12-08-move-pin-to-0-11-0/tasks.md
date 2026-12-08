# Tasks

Run every Python command through `hatch`, with the worktree as the working directory. Pass pytest flags after `--`.
Never edit `src/oscal_bindings/v1/models.py`.

## 1. Check the archive and move the pin

- [x] 1.1 Download `oscal-bindings-specs-0.11.0+oscal.1.2.3.tar.gz` and `SHA256SUMS` from the release to `tmp/`. Run the
  four checks of design D1. Check that checks 1 to 3 pass and that the digest is
  `a6daf77513360edb80389f087bc2589fe82486b0e8ef20f901119b404cd7a268`. Write each result in the commit message of 1.2,
  and state if check 4 did not run. Before the pin move, run
  `hatch test --all > ./tmp/g1-pin-move-baseline.log 2>&1; echo "EXIT: $?"` and
  `hatch test -- tests/test_conformance.py`. Write the `skipped` and `xfailed` totals of each Python version of the
  first run, and the `xfailed` total of the second run, in the commit message of 1.2. Task 5.1 compares with them.
- [x] 1.2 Edit `scripts/spec_artifact.py`, `spec-pin.json`, the two pin assertions in
  `tests/test_spec_artifact_script.py`, and each mention of the old pin in `AGENTS.md`, `DEVELOPING.md`, and
  `.agents/summary/*.md` (design D2). Check with
  `hatch test -- tests/test_spec_artifact.py tests/test_spec_artifact_script.py`, and check that
  `git grep -n -F "0.10.0+oscal" -- . ':!openspec/changes' ':!tests/.corpus_cache'` finds nothing.
- [x] 1.3 Run `hatch run generate`. Check that `git diff --exit-code -- src/oscal_bindings/v1/models.py` reports no
  change. If a guard fails, change the script and not `models.py`.

## 2. Runner for the whole corpus

- [x] 2.1 Add `tests/support/corpus_resolver.py` with the resolver builder, the request comparison, and the writer of
  the results file (design D6 items 4, 5, and 7, and D10). Add `tests/test_corpus_runner.py` with a unit test for each
  case below. Check with `hatch test -- tests/test_corpus_runner.py`.
  1. An entry with `input`, and an entry with `retrieval-uri`.
  2. The categories `not-found` and `read-error`, and a URI that is not in the table.
  3. The order of the recorded URIs, an empty `expected-requests`, and an absent `expected-requests`.
  4. A results file from synthetic outcomes.
  5. A case with two expected outcomes appears once in `expected`. A case with one failed outcome and one expected
     outcome is in `failed` only.
- [x] 2.2 In `tests/test_conformance.py`, add the five operations, their adapters, and their `expected*` fields. Add
  the lookup by name with `OperationNotOffered`. Add the skip of a case whose `yaml` field is `false`. Exclude the five
  operations from `_has_detail` (design D6 items 1 to 3, 6, and 8). Add unit tests in `tests/test_corpus_runner.py`.
  They run the adapters with fake operations. They show the `OperationNotOffered` failure for a missing name.
  They assert that the skipped set equals the set of cases with `"yaml": false`, and that `test_case_detail` has no
  item for the five new operations.
  Check with `hatch test -- tests/test_corpus_runner.py`.
- [x] 2.3 In `tests/support/expected_failures.py`, add the rules of design D7 and the URL constant of design D3. Add
  the strict expected failure to `test_record_conforms_to_store_schema`. Update the docstring of the module and the
  description of the rules in `AGENTS.md` and `DEVELOPING.md`. Check with
  `hatch test -- tests/test_conformance.py::test_case` that the summary line is 127 passed, 5 skipped, and 414 xfailed
  (546 items). Check with `hatch test -- tests/test_conformance.py::test_case_detail` that the summary line is 30
  passed and 243 xfailed (273 items) and nothing else. In a scratch copy, delete a case from a rule and check that the
  run fails. In a scratch copy, add a passing case to a rule and check that the run fails.
- [x] 2.4 Change `test_every_category_is_mapped` as design D8 states. Check with
  `hatch test -- tests/test_conformance.py -k category`.
- [x] 2.5 Add the `required-keys.json` test and its unit test (design D9). Check with
  `hatch test -- tests/test_conformance.py -k required_keys`.
- [x] 2.6 Add the hook of design D10 to `tests/conftest.py`. Run
  `OSCAL_CORPUS_RESULTS=tmp/corpus-results.json hatch test -- tests/test_conformance.py` and check that the file
  holds `failed` as an empty array. Check that `expected` holds the case ids of 2.3, each id once. Add unit tests in
  `tests/test_corpus_runner.py` for the controller guard (design D10 item 3). A config with `workerinput` writes no
  file. A config without it writes the file. Check with `hatch test -- tests/test_corpus_runner.py`.

## 3. Retired identifiers and scenario coverage

- [x] 3.1 Follow each retired or moved identifier by the rules of design D4, in `tests/`, `scripts/`, `pyproject.toml`,
  `AGENTS.md`, `DEVELOPING.md`, and `.agents/summary/`. A capability name that the pinned archive lacks
  (`model-derivation`, `naming-manifest`) changes to `generated-models` (design D4 item 5). Read each test before it
  cites a replacement scenario. Build the invalid record of `test_schema_rejects_malformed_entries` from a valid
  format 2 shell. Assert that the shell alone is valid (design D3 item 4). Check with
  `git grep -n -E "(MDL|NAM)-[0-9]{3}|STO-0(19|42|47|71)|SRF-0(06|07|08|09|11|12|13|14)|VER-00[3468]|CNS-0(0[1-5]|09|19|2[0-2])|SER-006|YML-011" -- . ':!openspec/changes' ':!tests/.corpus_cache'`,
  which lists the retired requirement identifiers of the archive. It finds only two fixtures, which name `MDL-004` as
  a retired identifier on purpose. They are `tests/test_traceability.py` in `test_detects_an_unresolvable_identifier`,
  and `tests/test_spec_surface_versioning.py` in its `retired_ids` assertion. Check with
  `git grep -n -E "model-derivation|naming-manifest" -- . ':!openspec/changes' ':!tests/.corpus_cache'`, which finds
  nothing. Check with `hatch test -- tests/test_model_derivation.py tests/test_manifest.py
  tests/test_manifest_scenarios.py tests/test_hoist_names.py tests/test_spec_pin_sticker.py tests/test_traceability.py
  tests/test_spec_surface_versioning.py`.
- [x] 3.2 Classify each scenario that `tests/test_spec_coverage.py` reports by the four rules of design D5. Add the
  records to `tests/support/spec_not_applicable.py`, update its docstring if needed, and add a citing test for each
  scenario of rule 2. Change `corpus_citations()` in `tests/support/spec_scenarios.py` to ignore a case that the runner
  skips for its `yaml` field, and add its unit test (design D5). Record REF-009.04, REF-006.06, REF-006.08, and
  REF-006.09 with the reason of design D5. Break each tested behavior in a scratch copy and check that its new
  test fails. Check with `hatch test -- tests/test_spec_coverage.py`, which reports no uncited scenario, no stale
  citation, and no scenario that is both recorded and cited.

## 4. PRS-024

- [x] 4.1 Add the test of design D11 to `tests/test_parser.py`, with a name that holds `prs_024`. Break the behavior
  in a scratch copy (a group type that requires `groups`) and check that both assertions of the test fail. Check with
  `hatch test -- tests/test_parser.py -k prs_024`, and check that the corpus case
  `round-trip/group-without-distinguishing-property` passes in `hatch test -- tests/test_conformance.py`.
  If the corpus case fails, apply D11 item 5 and run `hatch run generate`.

## 5. Full gate

- [x] 5.1 Run `hatch test --all > ./tmp/g1-pin-move-test.log 2>&1; echo "EXIT: $?"`. Check `EXIT: 0` in the log. In the
  summary of each Python version, check that `skipped` is the baseline value of 1.1 plus 5. Check that `xfailed` is
  the baseline value, minus the baseline `xfailed` total of `tests/test_conformance.py`, plus 414 + 243 + 1 (design D7
  item 5.3).
- [x] 5.2 Run `hatch run lint` and `hatch run typing`. Check that both exit 0.
- [x] 5.3 Run `hatch run release > ./tmp/g1-pin-move-release.log 2>&1; echo "EXIT: $?"`. Check `EXIT: 0` in the log,
  and check that `git diff --exit-code -- src/oscal_bindings/v1/models.py` reports no change and that
  `openspec validate move-pin-to-0-11-0 --strict` passes.
  Note: `hatch run release` as a whole exits 1 only because of the pre-existing `filelock==4.2.4` finding in
  `security:scan-deps` (`requirements/requirements-security.txt`, not touched by this change; the fix goes on a
  separate branch off `main`). All other steps exit 0: `generate` (no `models.py` drift), `lint`, `typing`,
  `security:scan-code`, `hatch test --all --cover`, and `docs`. `scan-deps` was skipped for this reason.

## Workflow follow-up

- Commit by task group with the updated `tasks.md`. Name issues #108, #109, #111, and #112 in each message, and state
  what ran. The commits of groups 1 to 4 state the targeted tests that ran. The full suite runs first at 5.1.
- The pull request body writes `Refs #112`, not `Closes #112`. Before the pull request, add the record member
  `corpus` to the scope of #103. Add its acceptance check too (scope item 5 and acceptance item 2 of #112).
- Push only after explicit approval. Do not archive the change until a reviewer approves the pull request.
