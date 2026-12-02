# Tasks

## 1. Move the pin

- [x] 1.1 Download `oscal-bindings-specs-0.10.0+oscal.1.2.3.tar.gz` and `SHA256SUMS` from the release to a temporary
  directory. Run the four checks of "Verify a release" in the store README: `shasum -a 256 -c SHA256SUMS`,
  `gh attestation verify`, `gh release verify-asset`, and `scripts/verify-release.sh v0.10.0+oscal.1.2.3` in a clone of
  the store with its tags. All four must pass, and the sha256 must be
  `7c1df8149fd2e2051056537b62e2c4434632cf72628d51f57fde9d411af4021b`.
- [x] 1.2 Set `SPEC_ARTIFACT_VERSION` and `SPEC_ARTIFACT_SHA256` in `scripts/spec_artifact.py`, `version` in
  `spec-pin.json`, and the two assertions in `tests/test_spec_artifact_script.py`. Verify with
  `hatch test -- tests/test_spec_artifact_script.py tests/test_spec_artifact.py tests/test_spec_pin_sticker.py`.
- [x] 1.3 Run `hatch run generate`. Verify that `git diff --exit-code -- src/oscal_bindings/v1/models.py` reports no
  change.
- [x] 1.4 In `tests/test_hoist_names.py`, skip the two documents with a lone surrogate escape in the corpus walk of
  `_artifact_documents`, and extend the list of skipped files in the assertion. Verify with
  `hatch test -- tests/test_hoist_names.py`.

## 2. Conformance runner

- [x] 2.1 In `tests/test_conformance.py`, add the guard of design D2 item 1: a case fails when its operation, its
  (`operation`, `input-form`) pair, or an `expected*` field is not supported. Add the operations `yaml-parse-file` and
  `yaml-parse-typed`, the input forms of design D2 item 4, and the check of `expected-absent-keys` on the serialized
  YAML. Verify that `yaml-parse-file/missing-file`, `yaml-parse-typed/wrong-document-type`, `round-trip/catalog-bytes`,
  `round-trip/catalog-path`, `yaml-round-trip/profile-path`, and `yaml-round-trip/minimal-catalog` pass. Verify that the
  guard fails on a scratch case with an unknown `expected-foo` field.
- [x] 2.2 Add the category tree check of the corpus README to `test_case`. For each case with `expected-category`, the
  test for that category and for its ancestor is true, and the test for each other category is false. Verify that the
  check fails on a scratch run where `OscalDocumentTypeMismatchError` does not subclass `OscalParseError`.
- [x] 2.3 Add `test_case_detail`, the two helpers, and their unit tests, as design D2 items 2 and 3 state. Verify the
  unit tests with `hatch test -- tests/test_conformance.py -k helper`. Capture the corpus run with
  `hatch test -- tests/test_conformance.py > ./tmp/conformance.log 2>&1; echo "EXIT: $?"`. Verify that the failures are
  exactly these: the 243 constraint cases, the 2 duplicate-key cases, and the detail test of the 30 location cases. Each
  constraint case fails at its first check, so a `parse` case shows `DID NOT RAISE`.

## 3. Expected failures

- [x] 3.1 Replace the empty mapping in `tests/support/expected_failures.py` with the rules of design D3, each with the
  issue URL, and update the module docstring. Update the description of the mapping in `AGENTS.md` and in
  `DEVELOPING.md`: a fix removes a rule, not a case entry. Verify with `hatch test -- tests/test_conformance.py` that
  the run passes. Verify that `test_case` has 245 expected failures (243 for #102, 2 for #101), and that
  `test_case_detail` has 273 (243 for #102, 30 for #101).
- [x] 3.2 Verify that the strict check works. In a scratch copy, remove one case from a mapping and confirm that the
  case fails the run. Then add a case that passes and confirm that the run fails with an unexpected pass.

## 4. Scenario coverage and traceability

- [x] 4.1 In `openspec/traceability.json`, cite the new requirements for the operations that they define, as design D5
  states. Update `test_yaml_operations_cite_the_contract_requirements` in `tests/test_traceability.py` to the new
  citations. Verify with `hatch test -- tests/test_traceability.py`.
- [x] 4.2 Add tests with `@pytest.mark.spec` for SRF-003.05, SRF-009.01, and SRF-009.02 in the existing test modules.
  Verify with `hatch test -- tests/test_traceability.py tests/test_spec_pin_sticker.py`. Break each tested behavior in a
  scratch copy and confirm that its test fails.
- [x] 4.3 Add the 34 store-process scenarios of design D4 to `tests/support/spec_not_applicable.py`, each with a specific
  reason. Add the 27 `KNOWN GAP` entries that name #102 or #103. Update the docstring of the module, so that it also
  holds known gaps. Verify with `hatch test -- tests/test_spec_coverage.py`, which must report no uncited scenario, no
  stale citation, and no scenario that is both recorded and cited.

## 5. Docs

- [x] 5.1 Replace `0.8.0+oscal.1.2.3` with `0.10.0+oscal.1.2.3` in `AGENTS.md`, `DEVELOPING.md`, and
  `.agents/summary/`. Verify that
  `git grep -n "0.8.0+oscal" -- . ':!openspec/changes'` finds nothing.

## 6. Full gate

- [x] 6.1 Run `hatch test --all > ./tmp/test.log 2>&1; echo "EXIT: $?"` and verify `EXIT: 0`.
- [x] 6.2 Run `hatch run release > ./tmp/release.log 2>&1; echo "EXIT: $?"` and verify `EXIT: 0`. Verify that
  `git diff --exit-code -- src/oscal_bindings/v1/models.py` reports no change, and that
  `openspec validate move-pin-to-0-10-0 --strict` passes.

## Workflow follow-up

- Commit the change artifacts first. Then commit each task group as a checkpoint with the updated `tasks.md`, and name
  issue #100 in each message.
- Push only after explicit approval. Open the pull request with `Closes #100`. Leave #101, #102, and #103 open.
- Archive the change in the pull request, with `openspec archive move-pin-to-0-10-0 -y`, before the merge.
