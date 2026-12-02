# Design

## Context

See [proposal.md - Why](proposal.md#why) for the motivation. These facts constrain the approach. They come from a
read-only run of the 0.10.0 corpus against the current binding, with the current runner.

1. The 0.10.0 archive holds the same `oscal_complete_schema.json` and `names.json` as 0.8.0 (same sha256). Generation
   gives the same `models.py`.
2. The corpus grows from 86 to 368 cases. With the current runner, 121 cases pass and 247 fail.
3. The 247 failures have these causes:
   1. 243 cases have `expected-constraints`. They need metaschema constraint evaluation (issue #102). They are 239
      `parse` cases, 2 `validate-element` cases, and 1 case each for `build-hash` and `build-resource`.
   2. 2 `parse` cases (`parse/duplicate-key`, `parse/duplicate-key-escaped`) need duplicate-key rejection (issue #101).
   3. 2 cases use the operations `yaml-parse-file` and `yaml-parse-typed`, which the runner does not know. The binding
      already offers both operations.
4. 30 cases have `expected-locations` (24 `parse`, 6 `validate-element`). They pass today because the runner checks
   only the category. 24 of them also have `expected-max-failures`, which the runner checks today. A prototype that
   converts Pydantic locations to Normalized Paths matched all 30. The binding does not expose such locations yet
   (issue #101).
5. The corpus README states that a runner reports a case as not run, not as passed, when it does not support the
   operation, the `input-form`, or a field whose name starts with `expected`. The current runner checks only the
   operation.
6. The README also states that a case with no `input-form` gives the binding text, not bytes. The current runner gives
   bytes in several operations.
7. The pinned artifact has 404 scenarios. 64 of them have no test citation, no corpus citation, and no record entry.
   `tests/test_spec_coverage.py` fails until each has one, and fails for a scenario that is both recorded and cited.
8. `tests/test_hoist_names.py` validates each parsed corpus document with a JSON Schema validator. The 0.10.0 corpus
   adds two documents with a lone surrogate escape (`lone-high-surrogate.json`, `lone-low-surrogate.json`). The validator
   raises `UnicodeEncodeError` on them.
9. No cited requirement of `openspec/traceability.json` is retired in 0.10.0. `tests/test_traceability.py` asserts the
   exact citations of the YAML operations.
10. The binding rejects an email address that is not an RFC 5321 Mailbox, and the local spec `datatype-constraints`
    requires it. PRS-018 allows only the pattern and the control-character rule. The corpus has no case for this, so the
    runner cannot show it. Issue #104 changes it.
11. `tests/support/expected_failures.py` maps a case id to an issue URL. `tests/test_conformance.py` runs each entry as
    a strict expected failure.

## Goals / Non-Goals

**Goals:**

1. The runner checks every `expected` field of the 0.10.0 corpus. It reports an unsupported operation, input form, or
   `expected*` field as a failure, so that no case passes without its check.
2. `hatch test` passes after the pin move. Each case that the binding fails is a strict expected failure that names the
   issue that implements it.
3. Every scenario of the pinned artifact has a citation or a record entry.

**Non-Goals:**

1. Any change to the behavior of the binding. Issues #101, #102, and #103 own those changes.
2. A new local requirement or a change to a local spec.
3. The rule that the traceability record has no entry for a generated model type. Issue #103 owns it.
4. The email address rule of Context item 10. Issue #104 owns it.

## Decisions

### D1: Move the pin first and record the gaps as strict expected failures

The pin move lands with the runner changes and the expected failures. Issues #101, #102, and #103 then use the new
corpus and remove their own entries.

Alternative: wait for #101 and #102 and move the pin last. Rejected. Both issues need the 0.10.0 corpus and the new
scenario identifiers to prove their work. They are blocked by #100 for this reason.

### D2: The runner checks detail fields in their own test

1. `test_case` keeps the checks that pass today: the category, the failure counts, the validity result, and the
   category tree. It also gets a guard. The guard fails a case whose operation, `input-form` pair, or `expected*` field
   the runner does not support. The supported pairs are the table of the corpus README.
2. A second parametrized test, `test_case_detail`, runs for each case with `expected-locations` or
   `expected-constraints`. It compares the entries with the expected values as multisets, as the README states.
3. The detail test reads the entries through two helpers. The location helper reads the `location` of each entry. The
   constraint helper reads the `id` and the `location`. Each helper raises only `AssertionError`, also for a missing
   field. Unit tests run each helper on synthetic entries, with a repeated pair to prove the multiset.
4. Input forms follow the README. A case with no `input-form` gives text to the binding. A typed parser always gets text.
   The second YAML parse of `yaml-round-trip` uses the form of the first. `yaml-parse-file` checks that the error names
   the path.

Until #101 and #102 add the entry fields, the helpers find none and the detail test fails. That failure is an expected
failure of D3. The checks of item 1 keep running for all cases.

Alternative: one test for each case that holds all checks. Rejected. A strict expected failure of the whole case then
hides the checks that pass today in 24 location cases that also have `expected-max-failures`.

Alternative: skip the detail checks until the fields exist. Rejected. A skipped check is not a pass, and 30 location
cases would pass without a location check.

### D3: Derive the expected failures from the corpus, not from a list of ids

`tests/support/expected_failures.py` builds its mappings with one rule for each cause. Each rule gives the issue URL:

1. A case with `expected-constraints` is an expected failure of `test_case` and of `test_case_detail`, for #102.
2. A case with `expected-locations` is an expected failure of `test_case_detail` only, for #101.
3. The two duplicate-key cases are expected failures of `test_case`, for #101. The mapping names them literally.

The marks use `raises=AssertionError` for `test_case_detail`. A defect of a helper that raises another exception then
fails the run. The existing check still fails the run when a listed case id is not in the pinned corpus, and when a
listed case passes. A fix removes its rule in the pull request that fixes it. The rules read only the corpus fields, so a
pin move changes the mapping without a hand edit.

Alternative: one literal line for each case. Rejected. About 275 lines add no information beyond the rule, and each pin
move would need a hand edit.

### D4: Classify the 64 scenarios once, in this design

A scenario that describes a store process goes to `tests/support/spec_not_applicable.py` with a specific reason. A
scenario that a test of the binding can break gets a test with `@pytest.mark.spec`. A scenario that a binding gap blocks
goes to the record with a reason that starts with `KNOWN GAP` and names the issue. The issue that fixes the gap moves the
entry from the record to a citation in the same pull request. The record docstring says that it also holds known gaps.

| Group | Scenarios |
|---|---|
| Test (3) | SRF-003.05, SRF-009.01, SRF-009.02 |
| Not applicable, store process (34) | SRF-008.01, SRF-008.02, SRF-011.01, SRF-011.02, SRF-011.05, SRF-014.01, SRF-014.02, SRF-014.03, CNS-001.01, CNS-001.02, CNS-002.01, CNS-002.02, CNS-002.03, CNS-003.01, CNS-003.02, CNS-004.01, CNS-004.02, CNS-005.01, CNS-005.02, CNS-019.01, CNS-020.01, CNS-020.02, CNS-020.03, CNS-021.01, CNS-021.02, CNS-022.01, VER-003.06, VER-008.01, VER-008.02, VER-008.03, VER-008.04, VER-008.05, VER-008.06, VER-008.07 |
| KNOWN GAP #102 (12) | CNS-006.01, CNS-007.01, CNS-007.02, CNS-008.01, CNS-012.01, CNS-012.02, CNS-014.02, CNS-015.02, CNS-023.01, CNS-026.02, CNS-026.03, CNS-026.04 |
| KNOWN GAP #103 (15) | SRF-009.03, SRF-009.04, SRF-010.01, SRF-010.02, SRF-011.03, SRF-011.04, SRF-012.01, SRF-012.02, SRF-012.03, SRF-012.04, SRF-013.01, SRF-013.02, SRF-013.03, SRF-013.04, SRF-013.05 |

The two issues can reclassify an entry when their work shows that a scenario does not apply.

Alternative: leave the coverage test red until #102 and #103 land. Rejected. The gate must pass on each commit of main.

### D5: Cite the defining requirement in the traceability record

For each public operation, the entry cites each new requirement that defines it. It does so also when the binding does
not meet the requirement yet. This follows the rule of the existing record: a fix needs no record edit. The tests that
exist check that each identifier resolves, that each public operation has an entry, and the exact citations of the YAML
operations. The change updates the last test to the new citations.

## Risks / Trade-offs

1. [An expected failure passes for any reason] → The detail test uses `raises=AssertionError`, and `test_case` keeps its
   checks for the cases that pass today. Each implementing issue removes its rule and runs the whole corpus, so a case
   that still fails then shows in the run. Constraint cases fail in `test_case` at the first check until #102, so that
   test shows only the first failure.
2. [The helper field names differ from the names that #101 and #102 choose] → The helpers are the only code that reads
   the names. The two issues change them in one place.
3. [A test of group "Test" in D4 passes while its behavior is broken] → The apply task breaks each tested behavior in a
   scratch copy and confirms that the test fails.

## Migration Plan

1. Land this change on the branch of issue #100.
2. Issues #101 and #103 start after the merge. Issue #102 starts after #101.
3. Each issue removes its expected-failure rule and its `KNOWN GAP` record entries in its own pull request.
4. Rollback: revert the pull request. The pin returns to 0.8.0 and the runner returns to its old checks.
