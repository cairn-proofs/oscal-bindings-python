# Proposal

## Why

Spec artifact `0.11.0+oscal.1.2.3` ships binding templates, a binding checker and a pre-commit hook. The release notes
direct each binding to adopt them through its own issue (#103). This repository has no checker and no hook. Its local
requirements have no identifiers, it has no identifier ledger, and its traceability record is at format 1. The pin is
in two places that nothing links: `scripts/spec_artifact.py` and `spec-pin.json`. The pin move to 0.11.0 (#108) leaves
all of this in place on purpose, and #103 owns it.

## What Changes

1. Vendor the pinned archive in `vendor/oscal-bindings-specs-0.11.0+oscal.1.2.3.tar.gz`. The record, the install
   script and the hook all need an archive in the repository.
2. Run `templates/binding/bin/install.sh` from that archive. It writes `openspec/config.yaml`, `AGENTS.md` and
   `.githooks/pre-commit`, and it moves the record to format 2.
3. Review the three installed files against the old ones. Keep the binding-specific `context`, `rules` and commands of
   `openspec/config.yaml`. Keep the old `AGENTS.md` text in its section "Binding notes".
4. Add `openspec/spec-ids.yaml` with one binding prefix for each capability in `openspec/specs/`. No prefix is a
   prefix of the contract store ledger. Add an identifier to each binding-local requirement and scenario. An OpenSpec
   delta cannot rename a scenario, so this one edit goes directly into the main specs. One requirement of
   `error-tests` is longer than the 500 characters that `openspec validate --all --strict` allows, and the hook runs
   that command. This change splits it in two: the requirement keeps four categories, and a new requirement takes the
   other four. The three scenarios that move get new identifiers, and the ledger retires their old identifiers.
5. Make `openspec/traceability.json` a record of format 2. `pin` holds the vendored archive path and its sha256. Each
   requirement of the store index has one status. The record holds no entry for a generated model type. The checker
   writes `badge`.
6. Delete `spec-pin.json`. Replace `tests/test_spec_pin_sticker.py` with tests of the new pin, the new sticker, the hook,
   the checker and the corpus result. Remove the expected failure of `test_record_conforms_to_store_schema` and its
   `RECORD_ISSUE` constant. Remove the 20 `KNOWN GAP #103` records of `tests/support/spec_not_applicable.py`: each
   scenario gets a citing test or a final reason.
7. Replace the workflow badge of `README.md` with the sticker of `docs/sticker.md` of the archive.
8. Write the corpus result (`corpus`: `cases`, `failed`, `expected`) with `--write --results <file>`. The file comes
   from `OSCAL_CORPUS_RESULTS`, which the conformance runner honors. The count of expected failures in the record
   equals the count of strict expected failures of that run.
9. Make the scenario scan of `tests/support/spec_scenarios.py` ignore the identifiers of the binding prefixes in
   `openspec/spec-ids.yaml` and the delta files of an active change.
10. Update the text that names `spec-pin.json` or the old pin steps: `AGENTS.md`, `DEVELOPING.md` ("Moving the pin to a
   new spec artifact") and the `only-include` list of the sdist in `pyproject.toml`.
11. Run the binding checker and `openspec validate --all --strict`.

**BREAKING**: none for a user of the library. A contributor who wants the hook runs
`git config core.hooksPath .githooks` once, and needs Node.js 22 or later and `openspec` on the `PATH`.

## Capabilities

### New Capabilities

- `binding-conformance-record`: The binding rules that the contract store does not state for the record, the vendored
  archive, the pre-commit hook and the README sticker of this repository.

### Modified Capabilities

None. The ten existing specs get identifiers. The one split of a requirement of `error-tests` changes no behavior and
no category. A delta cannot retire a scenario, so no delta file applies to them.

## Impact

1. New files: `vendor/oscal-bindings-specs-0.11.0+oscal.1.2.3.tar.gz` (about 708 KB), `.githooks/pre-commit`,
   `openspec/spec-ids.yaml`.
2. Changed files: `openspec/config.yaml`, `AGENTS.md`, `openspec/traceability.json`, `README.md`, `DEVELOPING.md`,
   `pyproject.toml`, `openspec/specs/*/spec.md` (headings, and the split of one requirement of `error-tests`), `tests/test_traceability.py`,
   `tests/test_spec_coverage.py`, `tests/support/spec_scenarios.py`, `tests/support/spec_not_applicable.py`,
   `tests/support/expected_failures.py`, and the replacement of `tests/test_spec_pin_sticker.py` by the new
   `tests/test_binding_record.py`.
3. Deleted file: `spec-pin.json`.
4. No change to `src/oscal_bindings`, to `models.py` or to `constraints.json`. The release flow and the CI workflows are
   unchanged.
5. Out of scope: the evaluation of metaschema constraints (#102), and changes to the JSON parser or to error locations.
6. Assumptions:
   1. `scripts/spec_artifact.py` stays the pin that generation and the tests read. The record holds the same sha256, and
      a test compares the two. This keeps one change small. A later change can make the record the only pin.
   2. `.github/workflows/pin-move-check.yml` keeps its `pinned-version` input. It reads
      `SPEC_ARTIFACT_VERSION` from `scripts/spec_artifact.py`, and the file stays.
   3. The install script sets `core.hooksPath` only when the key is unset. The implementer reads the key first and
      does not change a shared Git config without a decision of the user.
