# Test step report — profile-resolution-rules-change

Result: complete. The test commit is `test: cover declared-version and profile-resolution edge paths (#147)`; its final hash is reported by the workflow step. This file is part of that commit.

## Review input

- `code-review.md`: `REVIEW: PASS`. There are no `Code` or `Security` findings and no fixed finding that needs a regression test.
- `fix-review.md`: `FIX: NONE`. No review finding was fixed, left open, or rejected.
- The review notes the remaining risks as the failed-parse version probe, the extra UTF-8 duplicate-key scan, and full-suite verification. Depth-limit tests already existed. A new bytes test now covers the UTF-8 scan.

## Existing test inventory and requirement map

The checkout has 1467 test definitions in `tests/test_*.py`. The branch already had 37 change-added test definitions. The 12 test modules touched by the change held 485 test definitions before this step. The pinned conformance corpus adds 572 cases, including 13 with `expected-version-property`.

| Requirement or path | Existing test that covers it |
|---|---|
| ERT-006.01, ERT-006.02, ERT-006.04 | `tests/test_parser.py`: another-major entry/property, typed-parser mismatch property, duplicate-key property suppression. |
| ERT-006.03 | `tests/test_yaml_io.py`: clean YAML parse of another major version. |
| ERT-006.05, PSL-006.05 | `tests/test_profile_resolution.py`: schema-failing imported catalog becomes a cause-free `OscalResolutionError`. |
| PEE-003.01 to PEE-003.03 | `tests/test_parser.py`: one version entry, version entry beside another schema fault, existing pattern entry at the same location. |
| PRS-025.01 to PRS-025.03 | `tests/test_versions.py`: six major-number examples, 5000-digit value, no-major values, revisions do not supply the declared version, probe shapes, active release, manifest root keys. Leading-zero and malformed-JSON cases were added here. |
| PRS-026.01 to PRS-026.05 | Pinned parse corpus cases `parse/oscal-version-major-*`; `tests/test_parser.py::test_validate_oscal_applies_the_major_rule_only_to_a_number`. |
| PRS-026.06, PRS-027.06 | `tests/test_parser.py`: revisions of another major are accepted; a depth-limit error has no version property. |
| PRS-027.01 to PRS-027.05 | Corpus cases for valid another-major, earlier-release schema fault, active-release fault, invalid JSON, missing version; `tests/test_parser.py` also checks another-major and active-release properties directly. |
| PRR-027.01 to PRR-027.07 | `tests/test_profile_assembly.py`: highest/capped result, numeric order, non-comparable values, no comparable value, leading zero, active-release patch at call time. A non-ASCII-digit case and huge-number case were added here. |
| PRR-041.01, PRR-041.03 | `tests/test_profile_assembly.py`: major mismatch from a model-validated profile and non-comparable `2.0.0-rc1`. |
| PRR-041.02 | Pinned `resolve-profile` corpus cases and `tests/test_profile_resolution.py::test_psl_006_05_and_ert_006_05_a_schema_fault_of_another_major`. |
| PRR-041.04 | `tests/test_profile_resolution.py::test_psl_006_05_and_ert_006_05_a_schema_fault_of_another_major`. |
| PRR-041.05 | `tests/test_profile_resolution.py`: depth limit stays an `OscalParseError` with no version property. Duplicate-key, lone-surrogate and same-major cases were added here. |
| PRR-052.01 to PRR-052.03 | `tests/test_profile_modify.py`: starting part title, param title ignored, after title ignored, model-field checks. `ending` part and control cases were added here. |
| PRR-032.03 | `tests/test_profile_merge.py`: two imports with the same group id contribute title/class/props in order. Same-source groups, every copied array and exclusion were added here. |
| PRR-053.01, PRR-038.04 | `tests/test_profile_assembly.py`: direct prose/prop classification, schema-derived markup names, marker in a prop value does not retain a param. |
| CNS-017 | `tests/test_constraint_failures.py`: another-major document has only its version entry and no constraint `id`; the version property and `validate_oscal` result are now asserted too. |
| D4 accepted-schema failure path | New `tests/test_constraint_failures.py::test_an_earlier_release_constraint_failure_has_version_property`: schema-accepted constraint failure with declared `1.2.2` carries the property and only constraint entries. |
| D4 schema-failure duplicate path | New parser tests: major mismatch plus duplicate key suppresses the property but keeps the version entry; raw non-ASCII and escaped keys in `bytes` are found by the UTF-8 scan. PEE-003.03 now also asserts the property. |
| D5 reference-target mismatch | `test_import_type_mismatch_message_names_allowed_types` now asserts `OscalDeclaredVersion("1.2.2", "1.2.3")`. |
| D6 YAML scalar-failure branches | New YAML tests cover both branches: the inner JSON error supplies the version, or the valid derived document supplies it. |
| D7 import rethrow/conversion branches | New profile-resolution tests cover same-major parse errors, duplicate keys and lone surrogates. |
| D8 comparable version ordering | New huge-patch test compares and caps a 5000-digit part without `int`; non-ASCII digits are added to the non-comparable cases. |
| D9 markup classification | Existing direct prose/prop test and schema-derived set test cover the changed membership rule. No extra case was needed. |
| D10 ending-title behavior | New part and control tests cover `ending`; existing tests cover `starting`, `before`/`after`, and a param target. |
| D11 custom-group copy loop | New tests cover all four arrays, multiple matching groups in one source, and an excluded same-id group. |

No requirement in the three delta specs is left without a test. PRS-026.01 to PRS-026.05 and the base PRS-027.01 to PRS-027.05 scenarios are covered by the pinned corpus rather than duplicated as unit tests. No new stub is left skipped or todo.

## Tests added and strengthened

13 new test functions and 3 additional parameter cases were added. Three existing tests were strengthened without changing their purpose.

| File | New tests / cases | Finding or path covered |
|---|---|---|
| `tests/test_parser.py` | 2 functions: `test_a_major_mismatch_with_a_duplicate_key_has_no_version_property`, `test_escaped_non_ascii_duplicate_keys_clear_the_version_on_bytes` | D4 item 2; UTF-8 duplicate-key risk noted by review. |
| `tests/test_constraint_failures.py` | 1 function: `test_an_earlier_release_constraint_failure_has_version_property` | D4 item 1. |
| `tests/test_yaml_io.py` | 2 functions: `test_yaml_scalar_failure_uses_the_json_step_version`, `test_yaml_scalar_failure_uses_the_parsed_document_version` | D6 both scalar-failure branches. |
| `tests/test_profile_resolution.py` | 3 functions: `test_prr_041_same_major_schema_fault_stays_a_parse_error`, `test_prr_041_a_duplicate_key_stays_a_parse_error`, `test_prr_041_a_lone_surrogate_stays_a_parse_error` | D7 / PRR-041 exceptions. |
| `tests/test_profile_assembly.py` | 1 function: `test_prr_027_a_huge_comparable_version_does_not_call_int`; 1 new parameter case for non-ASCII digits | D8 / PRR-027 comparable values. |
| `tests/test_profile_merge.py` | 2 functions: `test_prr_032_each_copied_array_and_each_same_source_group_contributes`, `test_prr_032_an_excluded_group_of_the_id_does_not_contribute` | D11 / PRR-032.03 copy set and inclusion. |
| `tests/test_profile_modify.py` | 2 functions: `test_prr_052_ending_replaces_the_title_of_a_part`, `test_prr_052_ending_replaces_the_title_of_a_control` | PRR-052 item 1 `ending` path. |
| `tests/test_versions.py` | 2 parameter cases for leading zeros; malformed JSON and null metadata assertions | PRS-025 / D1 canonicalization and probe failures. |
| `tests/test_parser.py` (existing) | `test_pee_003_03_a_pattern_fault_is_the_one_entry_of_the_value` now asserts `version.declared == "2.0.0 "` | D4 schema-failure property. |
| `tests/test_constraint_failures.py` (existing) | `test_another_major_version_gets_no_constraint_entry` now asserts the property and `validate_oscal(...) is False` | CNS-017 / D4. |
| `tests/test_reference_resolution.py` (existing) | `test_import_type_mismatch_message_names_allowed_types` now asserts the mismatch version property | D5. |

No production file was edited by this step.

## Failures and repairs

1. `test_an_earlier_release_constraint_failure_has_version_property`, first scoped run: exit 1.
   - Output: `AssertionError: assert ['constraint_...aint_failure'] == ['constraint_failure']`; the fixture has two constraint entries, not one.
   - Cause: the test assumed the bogus property was the only manifest failure. This was a test error, not a production defect.
   - Repair: assert that all entries are constraint failures and that the expected property-name constraint id is present. The repaired test passed in the formatted test run.
2. `test_prr_032_each_copied_array_and_each_same_source_group_contributes`, first scoped run: exit 1.
   - Output: `OscalParseError: Failed to parse OSCAL document: 2 validation error(s)`, then after the fixture adjustment `1 validation error(s)`.
   - Cause: the synthetic profile used custom prop names and `#` links that the constraint manifest rejects. Existing PRR-032 tests use the schema-only `parsed=False` path for exactly this reason. This was a test fixture error, not a production defect.
   - Repair: pass `parsed=False`; the merge behavior under test is unchanged. `hatch test tests/test_profile_merge.py` then exited 0 with 26 passed.
3. `hatch run release`, first run: exit 1.
   - Output: `RUF001 String contains ambiguous '١' (ARABIC-INDIC DIGIT ONE)` at `tests/test_profile_assembly.py:93`.
   - Cause: the new non-ASCII-digit test case needed the same lint exemption used in `test_versions.py`.
   - Repair: add `# noqa: RUF001`; scoped test rerun passed. The release was rerun.
4. `hatch run lint` after that repair: exit 1.
   - Output: six test files would be reformatted by Ruff.
   - Cause: formatting of the newly written test code.
   - Repair: run `hatch run ruff format` on the six test files, run those modules once (667 passed, 1 skipped), and rerun lint (exit 0). The release was then rerun.

No failure exposed a production defect. There is no production fix, uncorrected defect, environment blocker, or transient-command rerun to record.

## Scoped verification

Each touched module was run during authoring. Final scoped results, including reruns after test repairs, are:

| Command / log | Exit | Result |
|---|---|---|
| `hatch test tests/test_versions.py` | 0 | 14 passed. |
| `hatch test tests/test_parser.py` | 0 | 161 passed. |
| `hatch test tests/test_constraint_failures.py` | 0 in the formatted batch | Initial assertion failure repaired; all passed in the 667-test batch. |
| `hatch test tests/test_yaml_io.py` | 0 | 359 passed, 1 skipped. |
| `hatch test tests/test_profile_resolution.py` | 0 | 33 passed. |
| `hatch test tests/test_profile_assembly.py` | 0 | 60 passed; rerun after the lint exemption also 0, 60 passed. |
| `hatch test tests/test_profile_merge.py` | 0 after repair | 26 passed. |
| `hatch test tests/test_profile_modify.py` | 0 | 45 passed. |
| `hatch test tests/test_reference_resolution.py` | 0 | 106 passed. |
| Six formatted modules together | 0 | 667 passed, 1 skipped. |
| `hatch run lint` after formatting | 0 | Ruff check and format check passed. |

Logs are in this directory as `scoped-*.log`, `scoped-formatted-tests.log`, and `lint-after-format.log`.

## Full run

| Command | Run | Exit | Result |
|---|---|---:|---|
| `hatch test --all` | Full matrix, once | 0 | 6408 passed, 244 skipped in 13.02 s. Log: `full-test.log`. |
| `hatch run release` | First attempt | 1 | Generation passed; lint stopped on the new test's ambiguous Unicode literal. Log: `release.log`. |
| `hatch run lint` | After RUF001 repair | 1 | Ruff check passed; format check found six files. Log: `lint-rerun.log`. |
| `hatch run lint` | After formatting | 0 | All checks passed. Log: `lint-after-format.log`. |
| `hatch run release` | Rerun after the test-only repairs | 0 | Generate, lint, format check, mypy, bandit/pip-audit, full coverage matrix and docs all completed. Log: `release-rerun.log`. |

The successful release rerun's `hatch test --all --cover` matrix summaries were:

- 6589 passed, 63 skipped in 26.50 s.
- 6589 passed, 63 skipped in 22.95 s.
- 6589 passed, 63 skipped in 23.16 s.
- 6612 passed, 40 skipped in 121.43 s.
- 6408 passed, 244 skipped in 13.02 s.

The release also regenerated `models.py` and `constraints.json` with no diff. No generated file is staged.

TEST: PASS