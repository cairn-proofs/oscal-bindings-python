# Tasks

All Python commands run through `hatch`. Capture a slow command with `> tmp/<name>.log 2>&1; echo "EXIT: $?"`. Each
commit message names issue #103 and says which checks passed.

## 1. Vendor the archive and install the templates

- [x] 1.1 Download the release archive of `0.11.0+oscal.1.2.3` with the URL in `scripts/spec_artifact.py` to
  `vendor/oscal-bindings-specs-0.11.0+oscal.1.2.3.tar.gz`. Verify that its sha256 equals `SPEC_ARTIFACT_SHA256`
  (`shasum -a 256`).
- [x] 1.2 Read `git config --get core.hooksPath`. Extract `templates/binding/bin/install.sh` from the vendored archive
  and run it in the repository root with `--archive vendor/<file> --sha256 <pin>`. Unset `core.hooksPath` if the script
  set it. Verify that `openspec/traceability.json` has `"format": 2` with the old `operations`, and that
  `.githooks/pre-commit` is executable. The installed record now passes `test_record_conforms_to_store_schema`, so remove
  `RECORD_ISSUE` from `tests/support/expected_failures.py` and its import, the strict `xfail` of that test in
  `tests/test_traceability.py` and the docstring lines that name them (decision 11 of the design).
- [x] 1.3 Diff the new `openspec/config.yaml` against the old one and restore the binding text of the `context` and
  `rules` entries (decision 4 of the design). Verify with `openspec validate --all --strict`.
- [x] 1.4 Edit "Binding notes" of the new `AGENTS.md`: keep the old text and replace each mention of `spec-pin.json`.
  Verify with `grep -n "spec-pin" AGENTS.md`, which prints nothing.
- [x] 1.5 Commit the vendored archive, the installed files and the two test files of task 1.2 with the hook inactive,
  because the ledger and the record are not complete yet. Verify with `git status --short`, which shows no change of
  these files.

## 2. Identifiers and the ledger

- [x] 2.1 Make `tests/support/spec_scenarios.py` ignore a token whose prefix is in `openspec/spec-ids.yaml`, and ignore
  each file under `openspec/changes/*/specs/` (decision 10 of the design). Add unit tests in
  `tests/test_spec_coverage.py` with a made-up ledger and a made-up change directory: a token with a binding prefix is
  ignored, a delta file of an active change is ignored, and a token with an unknown prefix in another file still fails.
  Verify with `hatch test -- tests/test_spec_coverage.py`.
- [x] 2.2 Write `openspec/spec-ids.yaml` with the ten prefixes of decision 5 of the design (not `PYB`), each with
  `capability` and `next`. Add the identifier to each requirement heading and each scenario heading of the ten main
  specs. Verify that `grep -c "^### Requirement: [A-Z]\{3\}-[0-9]\{3\} "` over each file equals its number of requirements,
  and that the same holds for the scenarios.
- [x] 2.3 Run the binding checker (`node <extracted archive>/templates/binding/bin/check-binding.mjs --contract-store
  <extracted archive>`) and fix each report on the specs with the smallest edit (decision 6 of the design). Verify that
  the checker reports no identifier, order or citation failure. The record failures from the missing statuses can remain
  until group 3.
- [x] 2.4 Run `hatch test --all > tmp/test.log 2>&1; echo "EXIT: $?"`. Verify exit 0, then commit the ledger, the
  identifiers and the scanner change. A failure of `test_spec_coverage.py` that names a git-ignored file under
  `.agents/` is not caused by this change: report it and do not edit those files.

- [x] 2.5 Split the first requirement of `error-tests` (decision 15 of the design). Verify with `openspec validate --all
  --strict` and with the checker, which both exit 0. Commit with the task 3.6 commit.
## 3. Record, hook and tests

- [x] 3.1 Set one status for each requirement of `openspec/requirements.json` of the archive, with the rule of decision
  7 of the design. Remove from `operations` each citation of a requirement that is `not-implemented`. Run the checker
  with `--write`, so that `badge` matches the statuses. Verify with the checker that no status, citation or badge
  failure remains.
- [x] 3.2 Delete `spec-pin.json`. Remove it from `only-include` in `pyproject.toml`. Delete
  `tests/test_spec_pin_sticker.py`. Replace the first badge of the `README.md` badge row with the sticker URL of
  `docs/sticker.md` of the archive (decision 12 of the design).
- [x] 3.3 Add `tests/test_binding_record.py` with tests 9.1 to 9.4 of decision 9 of the design. Verify with
  `hatch test -- tests/test_binding_record.py`. Verify that the hook test fails when the stub archive hash is made to
  match, by reading the test once with the hash check removed from a temporary copy of the hook.
- [x] 3.4 Handle the `KNOWN GAP #103` records (decision 11 of the design). Cite or re-record each of the 20 scenarios.
  Then apply decision 7 again: a requirement whose scenarios no longer have a `KNOWN GAP` record is `implemented`. Run
  the checker with `--write`. Verify with `hatch test -- tests/test_spec_coverage.py tests/test_traceability.py
  tests/test_conformance.py tests/test_binding_record.py`, and with the checker, which reports no failure.
- [x] 3.5 Update `DEVELOPING.md` ("Moving the pin to a new spec artifact", step 6, and the reviewer list) and the
  directory map and the pin paragraph of `AGENTS.md` (decision 14 of the design). Remove the sentence of `AGENTS.md` that
  says `test_record_conforms_to_store_schema` is a strict xfail of #103. State the one command that turns the hook
  on. Verify with `grep -rn "spec-pin" --include=*.md . --exclude-dir=.git --exclude-dir=node_modules --exclude-dir=archive`,
  which prints no live reference.
- [x] 3.6 Run `hatch test --all > tmp/test.log 2>&1; echo "EXIT: $?"`. Verify exit 0, then commit with
  `git -c core.hooksPath=.githooks commit`. Verify that the hook ran and passed.

## 4. README sticker and corpus result

- [ ] 4.1 Run `OSCAL_CORPUS_RESULTS=tmp/corpus-results.json hatch test --all > tmp/corpus.log 2>&1; echo "EXIT: $?"`.
  Verify that the file has the arrays `failed` and `expected`, and that `failed` is empty.
- [ ] 4.2 Run the checker with `--write --results tmp/corpus-results.json`. Verify that the record has `corpus` and
  `badge`, and that the number of `expected` entries equals the number of strict expected failures that
  `tmp/corpus.log` reports for `test_case` and `test_case_detail` (PYB-003). Add test 9.5 of decision 9 of the design to
  `tests/test_binding_record.py` and verify with `hatch test -- tests/test_binding_record.py`.
- [ ] 4.3 Check the first badge of `README.md` (task 3.2). Verify that the `badge` test of
  `tests/test_binding_record.py` passes, and that the URL decodes to `cairn-proofs/oscal-bindings-python`, branch `main`, path `openspec/traceability.json`, query `$.badge`.

## 5. Integration checks

- [ ] 5.1 Run the checker without `--write` and verify exit 0 with Node.js 22 or later and no installed package.
- [ ] 5.2 Run `openspec validate --all --strict` and verify exit 0.
- [ ] 5.3 Run `hatch run release > tmp/release.log 2>&1; echo "EXIT: $?"` and verify exit 0 and no change in
  `src/oscal_bindings/v1/models.py` or `constraints.json`. Commit the record, the README and the results with
  `git -c core.hooksPath=.githooks commit`.

## Workflow follow-up

- Archive the change after review. The archive commit writes the `PYB` entry (`next: 5`) to `openspec/spec-ids.yaml`.
- Report to the user: the 708 KB archive in `vendor/`, the hook that stays off until `git config core.hooksPath
  .githooks`, and the store clone that is not checked out at the tag `v0.11.0+oscal.1.2.3`.
