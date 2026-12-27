# Design

## Context

See proposal.md, "Why". The facts below come from the archive
`oscal-bindings-specs-0.13.0+oscal.1.2.3.tar.gz` (sha256 `753f001d…dfde`) and from a run of the
current conformance runner against its corpus and its constraint manifest.

1. The OSCAL schemas, `names.json` and the evaluator do not change. `hatch run generate` therefore
   gives the same `src/oscal_bindings/v1/models.py`. Only `src/oscal_bindings/v1/constraints.json`
   changes: 320 entries in place of 319.
2. With the new manifest, the cases `round-trip/system-security-plan-fragment-links` and
   `parse/constraint/oscal-system-implementation-validation-index` pass.
3. Thirteen `parse` cases have the new field `expected-version-property`: eight give `null` and five
   give an object. The runner does not support the field, so it fails all thirteen cases.
4. The binding accepts the four cases `parse/oscal-version-major-0`, `-10`, `-2` and `-2-rc` (no
   parse error). These cases also have `expected-locations`, so `test_case_detail` fails them.
5. Five `resolve-profile` cases fail: `custom-two-sources` (PRR-032.03), `title-inside`
   (PRR-052.01), `version-bad` (PRR-027.04), `major-schema-fault` (PRR-041.04) and `marker-prop`
   (PRR-038.04). The case `version-bad` fails with `OscalResolutionError`, not with
   `AssertionError`.
6. The cases of PRR-051 (`set-added-param`, `set-then-remove`) and the other new `resolve-profile`
   cases pass.
7. The record holds 182 statuses, all `implemented`. The index of 0.13.0 holds 189. The record cites
   11 changed requirements from operation entries: ERR-002, ERR-010, PRR-003, PRR-027, PRR-029,
   PRR-032, PRR-033, PRR-038, PRR-041, PRR-046 and REF-009. The entry `resolve_profile` cites each
   requirement from PRR-001 to PRR-050.
8. `tests/test_spec_coverage.py` reports 23 scenarios of 0.13.0 that no test, no corpus case and no
   record covers. It also reports stale citations in files under `.agents/tasks/`. `.gitignore`
   ignores that directory, and it holds local copies of store files.
9. Tests and documents state values that the move makes wrong: `tests/test_jsonpath.py` (319
   manifest entries), `docs/PERFORMANCE.md` ("the 319 entries"),
   `tests/test_spec_artifact_script.py` (the pin), `DEVELOPING.md`, the binding notes of
   `AGENTS.md`, six pages of `.agents/summary/`, and the docstring of
   `tests/support/expected_failures.py` ("no rule").
10. The 0.13.0 install script copies the hook template, which has no license header. The header
    check (`scripts/headers.py`, run by `tests/test_headers.py`) requires one in
    `.githooks/pre-commit`.

## Goals / Non-Goals

**Goals:**

1. The pin, the record and the generated files name 0.13.0, and the binding checker of 0.13.0
   passes.
2. Each corpus case passes, or is a strict expected failure with the URL of its follow-up issue.
3. Each scenario of 0.13.0 has a test citation, a corpus citation or a record with a reason.

**Non-Goals:**

1. The behavior of the new and changed requirements. The follow-up issues of proposal.md add it.
2. `install.sh --openspec`, and any change to the `references` entry of `openspec/config.yaml`. The
   option writes a store directory outside this repository.
3. A checkout of the release tag in the registered contract store clone. The clone is a different
   repository, so this change does not touch it.

## Decisions

### D1. Pin, generation and archive file

Set `SPEC_ARTIFACT_VERSION` and `SPEC_ARTIFACT_SHA256` together, and update the two assertions of
`test_script_and_test_support_share_one_pin_and_one_cache`. `__oscal_schema_version__` stays
`1.2.3`. Run `hatch run generate`. `models.py` must not change, because the schemas and `names.json`
are byte-equal. Then run `mise run archive`, so that the file of `OSCAL_SPECS_ARCHIVE` is the new
archive. Change the count in `tests/test_jsonpath.py` to 320 and the count in `docs/PERFORMANCE.md`
to 320. The count in `docs/PERFORMANCE.md` is a fact about the manifest, not a measurement, so the
change needs no new benchmark run.

### D2. Install script, hook and AGENTS.md

Edit `pin.sha256`, then run the extracted `install.sh` in the repository root with no `--archive`
and no `--sha256`. mise sets `OSCAL_SPECS_ARCHIVE`, and the script reads it. The default `--record`
and `--hooks-dir` are the values of the first install. The script exits 0 when the checker reports a
failure, so the first run writes the files while the statuses are still missing.

1. `AGENTS.md` has no marker line and has the line `## Binding notes`. The script replaces the text
   above that line with the marked block, and keeps the section "Binding notes". Source: item 6.3 of
   the script header.
2. The script copies the hook template. Run `hatch run python scripts/headers.py --fix` after each
   run of the script to put the license header back. Source: `tests/test_headers.py` fails on an
   owned file without the header.
3. The new hook runs `openspec validate` only when the staged files hold `openspec/spec-ids.yaml`.
   This repository commits that file, so PYB-002.02 stays true and no local spec changes.

### D3. Requirement statuses and citations

Each status below follows the issue task, read together with SRF-016 and the rule that an operation
entry cites every requirement that defines the operation:

1. PRS-025, PRS-026, PRS-027: `not-implemented`. The binding does not read the declared version
   (#147).
2. PRR-051: `implemented`, and cited by `resolve_profile`. Its corpus cases pass, and the entry
   cites each other PRR requirement.
3. PRR-052, PRR-053: `not-implemented`, not cited. Their cases `title-inside` and `marker-prop` fail
   (#147). SRF-016 forbids a citation of a requirement that is not `implemented`, so #147 adds the
   citation when it meets the rule.
4. SRF-022: `not-implemented` (#149).
5. REF-012, SRF-020: `not-offered`. The binding offers no built-in resolver and runs no shipped
   evaluator. SRF-016 requires `not-offered` for a conditional requirement of a feature that the
   binding does not offer.
6. YML-002 to YML-010: `implemented`. The binding offers YAML, and SRF-016 allows `not-offered` for
   no other requirement.
7. The 11 cited changed requirements of Context item 7: keep `implemented` and keep each citation.
   Decision 1 of the issue analysis, answered by the user with option A, selects this. Task 7 of
   the issue is therefore not followed for them. The repository rule is that an operation entry
   cites every requirement that defines the operation, and the checker fails on a citation of a
   requirement that is not `implemented`. ERR-010 (five `parse` cases with an object
   `expected-version-property`), PRR-027 (`version-bad`; PRR-027.05, PRR-027.06), PRR-032
   (`custom-two-sources`), PRR-038 (`marker-prop`) and PRR-041 (`major-schema-fault`; PRR-041.03,
   PRR-041.05) are known overstatements. ERR-002, PRR-003, PRR-029, PRR-033, PRR-046 and REF-009
   have no known gap. Expected failures and `KNOWN GAP` records show each gap.

The record then holds 189 statuses: 181 `implemented`, 6 `not-implemented`, 2 `not-offered`.

### D4. The runner reads `expected-version-property`

Add `expected-version-property` to the `parse` fields of `_EXPECTED_FIELDS` in
`tests/test_conformance.py`. In `_parse`, when the case has the field, compare the version property
of the parse error with the field: `None` for `null`, and a mapping equal to the object otherwise.

A new helper `_version_property(error)` gives the property. The binding has no version property, so
the helper returns `None`, and its docstring names #147. ERR-010 lets each binding choose how a
caller tests a property, and #147 chooses it. The runner therefore does not fix a public attribute
name before #147. #147 replaces the body of the helper.

Result: the eight `null` cases pass. The five object cases fail with `AssertionError`.

### D5. An unexpected error of a resolution operation is a failed check

In `_resolution`, when the case has no `expected-category`, run the operation through a new helper
`_returned(run)`. The helper returns the result, or raises `AssertionError` from the exception, with
its category and message. `_raised` already does the same for the opposite case. A strict expected
failure accepts only `AssertionError`, so without this helper `version-bad` fails the run instead of
being an expected failure.

### D6. Expected-failure rules for each test

`tests/support/expected_failures.py` gets two functions. Each maps a case id to the URL of its
issue.

1. `expected_failures(cases)` for `test_case`:
   1. A `parse` case whose `expected-version-property` is an object: #147.
   2. The five `resolve-profile` case ids of Context item 5, as literal ids: #147.
2. `expected_detail_failures(cases)` for `test_case_detail`: a `parse` case that cites a scenario of
   PRS-026 in `requirements` and has `expected-category`: #147. It selects the four
   `parse/oscal-version-major-*` cases.

`_load_cases(detail=True)` uses the second function.
`test_every_expected_failure_names_a_corpus_case` checks the ids of both.
`test_pyb_003_corpus_expected_lists_the_expected_failures` compares `corpus.expected` with the union
of both, because the runner writes each case id once. The two sets give 10 ids, because the detail
ids are a subset.

Alternative: literal ids only. A field rule selects each later case of the same rule with no edit,
so the field rule is the choice where a field identifies the gap.

### D7. Scenario coverage

1. Test citations (`@pytest.mark.spec`):
   1. SRF-016.04 on `test_the_pinned_checker_accepts_the_record`. The record gives REF-012
      `not-offered`, the binding offers no resolver, and the checker passes.
   2. PRR-041.01 on `test_prr_041_a_major_version_that_differs_is_a_resolution_error`, which has the
      pair `2.0.0`/`2.0.0`. PRR-041.01 lost its corpus case. Add no `2.0.0-rc1` pair: the format
      check of `_profile_assembly.py` raises for it before the major comparison, so the test would
      pass with the major check deleted, and PRR-041.03 is a `KNOWN GAP` of #147.
   3. REF-009.05 on a new test in `tests/test_reference_resolution.py`, next to
      `test_json_after_whitespace_and_a_bom`. It resolves an import whose bytes are `EF BB BF` then
      a JSON catalog, with `oscal_bindings.v1.extensions.yaml_io._parse_oscal_yaml` patched to
      fail, and asserts that the target is a `CatalogDocument`. The patch makes the test fail when
      the selection sends the bytes to the YAML path. `resolve_import` and `resolve_document_link`
      share `_parse_target`, so one test is enough.
   4. PRR-027.07 on `test_prr_027_the_comparison_reads_each_part_as_a_number`.
2. Records with a reason in `tests/support/spec_not_applicable.py`, as the issue states:
   1. SRF-016.05: the pinned checker refuses the input, and no test of this binding gives it.
   2. SRF-016.06: the binding offers no resolver.
   3. SRF-017.06: the pinned checker computes the share, and no test of this binding gives it a
      record with 95 `implemented`, 3 `not-offered` and 2 `not-implemented` statuses.
   4. SRF-017.07: the binding offers YAML, so it does not give `not-offered` to each conditional
      requirement.
3. `KNOWN GAP` records:
   1. #147: PRS-025.01, PRS-025.02, PRS-025.03, PRS-026.06, PRS-027.06, PRR-027.05, PRR-027.06,
      PRR-041.03, PRR-041.05, PRR-053.01.
   2. #149: SRF-022.01 to SRF-022.05.
4. The text scan of `tests/support/spec_scenarios.py` skips paths under `.agents/tasks/`.
   `.gitignore` ignores that directory, so a clone and CI do not have it. Without the skip, local
   copies of store files there fail the check on each machine that has them.

### D8. Corpus result and badge

Run `tests/test_conformance.py` with `OSCAL_CORPUS_RESULTS=./tmp/corpus-results.json`. Copy `failed`
(empty) and `expected` (10 ids) to the `corpus` member, and set `corpus.cases` to 572. Run
`install.sh` again to refresh `badge`. The expected text is `0.13.0+oscal.1.2.3 | 96% implemented |
100% pass (10 expected failures)`: 181 of 187 counted statuses, and 562 of 562 counted cases.

### D9. Documents

1. `DEVELOPING.md`: the pin in step 1 of the generate pipeline; step 6 of the pin-move procedure (no
   rewrite of `openspec/config.yaml`, the contract store block of `AGENTS.md`, `headers.py --fix`,
   the index file `openspec/requirements.json` of the archive); the hook paragraph (`openspec` only
   with a staged ledger); the expected-failures paragraph (the two rule functions, the current
   rules).
2. `AGENTS.md` binding notes: the pin in "Code Generation Pipeline" item 1, and the bullet "Expected
   conformance failures are local".
3. `.agents/summary/`: the pin in `architecture.md`, `components.md`, `dependencies.md`, `index.md`,
   `review_notes.md` and `workflows.md`.
4. The docstrings of `tests/support/expected_failures.py` and `tests/test_conformance.py`.

## Risks / Trade-offs

1. [The badge shows 96% while ERR-010, PRR-027, PRR-032, PRR-038 and PRR-041 are known
   overstatements] → The user chose option A of Decision 1, so issue task 7 is not followed for the
   11 cited changed requirements. The badge counts statuses, and its text shows the 10 expected
   failures. Each gap has a strict expected failure or a `KNOWN GAP` record that names its issue.
2. [`_version_property` returns `None` for each error] → A strict expected failure fails the run
   when a case passes, so #147 must change the helper and delete the rule in one pull request.
3. [`test_prr_027_a_version_that_is_not_numeric_is_a_resolution_error` tests the 0.12.0 rule] → It
   cites no scenario, and it passes with the current code. #147 changes it when it applies PRR-027.

## Migration Plan

Each clone and worktree runs `mise run archive` after it pulls the change, because the hook checks
the file of `OSCAL_SPECS_ARCHIVE` against the new `pin.sha256`. To roll back, revert the commits.
The old archive is still a release asset.
