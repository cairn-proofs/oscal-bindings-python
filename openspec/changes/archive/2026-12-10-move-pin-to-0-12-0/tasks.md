# Tasks

Run every Python command through `hatch`. Pass pytest flags after `--`. Never edit `src/oscal_bindings/v1/models.py`.
Capture the output of a slow command once: `<command> > ./tmp/<name>.log 2>&1; echo "EXIT: $?"`.

## 1. Move the build pin

- [x] 1.1 In `scripts/spec_artifact.py`, set `SPEC_ARTIFACT_VERSION` to `0.12.0+oscal.1.2.3` and `SPEC_ARTIFACT_SHA256`
  to `1121a8555f14edf57bf565aff01e0d8e172b6578ec15c57c9bc20d515fca4f38`. Update the two pin assertions in
  `tests/test_spec_artifact_script.py`. Check with `hatch test -- tests/test_spec_artifact_script.py`.
- [x] 1.2 Run `hatch run generate`. Check that
  `git diff --exit-code -- src/oscal_bindings/v1/models.py src/oscal_bindings/v1/constraints.json` reports no change.
  If a guard fails, stop and report. Do not edit the post-processor.

## 2. Fetch the archive file for the hook

- [x] 2.1 Add `scripts/fetch_archive.py` (design D3), and the script `fetch-archive` in `pyproject.toml` (design D4).
  Add `tests/test_fetch_archive.py` with tests for PYB-005.01 and PYB-005.02. Use a fake fetch function and a temporary
  destination. The mismatch test asserts that the destination keeps its old bytes. Check with
  `hatch test -- tests/test_fetch_archive.py`.
- [x] 2.2 Add `[env]` and `[tasks.archive]` to `mise.toml` (design D2 and D4). Add a test for PYB-005.03 in
  `tests/test_binding_record.py` that reads the default value from `mise.toml` and runs `git check-ignore` on it.
  Check with `hatch test -- tests/test_binding_record.py -k pyb_005`. Then run `mise run archive`, and check that
  `shasum -a 256 tests/.corpus_cache/oscal-bindings-specs.tar.gz` prints the pinned sha256.
- [x] 2.3 Add the test for PYB-001.03 to `tests/test_spec_artifact_script.py`: `ensure_pinned_archive` with a fake
  fetch that returns other bytes raises `CorpusError` that names both sha256 values. Check with
  `hatch test -- tests/test_spec_artifact_script.py`.

## 3. Move the record

- [x] 3.1 Edit `pin.sha256` in `openspec/traceability.json`. With `OSCAL_SPECS_ARCHIVE` set by mise, extract
  `templates/binding/bin/install.sh` from the new archive and run it in the repository root with no `--archive` and no
  `--sha256`. Check that `git diff` shows the new hook, the new template part of `AGENTS.md` with the section "Binding
  notes" unchanged, and `pin.archive` as the `https` URL of the 0.12.0 asset. Add the entries of this binding to
  `openspec/config.yaml` again, as its header states.
- [x] 3.2 Add the status of SRF-021 to `requirements` in the record. Run the install script again. Check that `badge`
  counts the new status and that the pinned checker passes:
  `node <archive>/templates/binding/bin/check-binding.mjs --contract-store <archive>`.
- [x] 3.3 Delete `vendor/`. In `tests/test_binding_record.py`, replace `test_pyb_001_record_archive_and_build_pin_agree`
  with a test that compares `pin.archive` with `SPEC_ARTIFACT.url` and `pin.sha256` with `SPEC_ARTIFACT_SHA256`
  (PYB-001.01, PYB-001.02, PYB-001.04). Change the hook test to set `OSCAL_SPECS_ARCHIVE` and add the test for
  PYB-002.03 (design D6 items 1 and 3). Update the module docstring. Check with
  `hatch test -- tests/test_binding_record.py`.
- [x] 3.4 Cover SRF-021.01 and SRF-021.02 (design D6 item 6). Check with `hatch test -- tests/test_spec_coverage.py`
  that the pinned archive has no uncited scenario and no citation is stale.

## 4. Move PERFORMANCE.md to docs/

- [x] 4.1 Run `git mv PERFORMANCE.md docs/PERFORMANCE.md`. Update each reference:
  1. Relative links to `PERFORMANCE.md` from `docs/README.md`, `docs/limits.md`, `docs/profile-resolution.md` and
     `docs/yaml.md` become `PERFORMANCE.md`, with the anchor kept.
  2. Links in `DEVELOPING.md` and `AGENTS.md` become `docs/PERFORMANCE.md`, with the anchor kept. The rule sentence in
     `AGENTS.md` and the first paragraph of `docs/PERFORMANCE.md` name `docs/` pages other than this file. The tree
     entry in `AGENTS.md` moves under `docs/`.
  3. The two absolute GitHub links in `README.md` end with `blob/main/docs/PERFORMANCE.md`.
  4. Mentions by name in `.agents/summary/components.md` and in the docstring of
     `src/oscal_bindings/v1/extensions/yaml_io.py` become `docs/PERFORMANCE.md`.
  5. Delete `"PERFORMANCE.md"` from `only-include` in `pyproject.toml`, because `"docs"` covers it. Delete
     `"PERFORMANCE.md"` from `_TEXT_FILES` in `tests/support/spec_scenarios.py`, because `"docs"` is in `_TEXT_ROOTS`.
  Check with `git grep -n "PERFORMANCE" -- . ':!openspec/changes/archive' ':!tests/.corpus_cache'`: each hit names
  `docs/PERFORMANCE.md`, or is a relative link inside `docs/`. Check that every relative link and anchor of the touched
  pages resolves. Check with `hatch test -- tests/test_spec_coverage.py tests/test_lint_config.py`. Check that
  `hatch build` puts `docs/PERFORMANCE.md` in the sdist.

## 5. Documents and integration

- [x] 5.1 In `DEVELOPING.md`, rewrite pin-move step 6 and the reviewer items 6 and 7 for the new flow. The flow is:
  edit `spec_artifact.py`, run `mise run archive`, edit `pin.sha256`, run the install script, check the SRF-021 status.
  State `OSCAL_SPECS_ARCHIVE`, `mise run archive`, the worktree limit and the hook behavior. In the binding notes of
  `AGENTS.md`, replace the `vendor/` entries. Update `.agents/summary/` for the deleted `vendor/` and the new script.
  Check with `git grep -n -F "vendor/" -- . ':!openspec/changes/archive' ':!tests/.corpus_cache'` and
  `git grep -n -F "0.11.0+oscal" -- . ':!openspec/changes' ':!tests/.corpus_cache'`. Both find nothing that is stale.
- [x] 5.2 Run `hatch run release > ./tmp/release.log 2>&1; echo "EXIT: $?"`. Check that the exit code is 0. Run
  `git config core.hooksPath` and make a test commit on a scratch branch with `OSCAL_SPECS_ARCHIVE` set, and check
  that the hook runs. Unset the variable and check that the hook fails and names it.
  Run `openspec validate --all --strict`.

## Workflow follow-up

- Archive the change after review, in the pull request that implements it. In the archive commit, set `next: 6` for the
  prefix `PYB` in `openspec/spec-ids.yaml`, and run the binding checker.
- Check out the tag `v0.12.0+oscal.1.2.3` in the registered clone of the contract store
  (`/Users/dfk/workplace/cairn-proofs/oscal-bindings-specs`).
- Close issue #128 when the pull request merges.
