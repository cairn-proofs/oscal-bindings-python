# Tasks

Shared values of the tasks:

1. `<A>` is the extracted pinned artifact
   `tests/.corpus_cache/oscal-bindings-specs-0.13.0+oscal.1.2.3-753f001dc640`.
2. The corpus result command is `OSCAL_CORPUS_RESULTS=./tmp/corpus-results.json hatch test
   tests/test_conformance.py > ./tmp/conformance.log 2>&1; echo "EXIT: $?"`.
3. The record refresh command is `node <A>/templates/binding/bin/check-binding.mjs --contract-store
   <A> --write --results ./tmp/corpus-results.json`. After it, `node
   <A>/templates/binding/bin/check-binding.mjs --contract-store <A>` prints `binding check: ok`.
4. Each commit stages only the files that its group changed, names issue #147, and states which
   tests ran and passed. The pre-commit hook reads `OSCAL_SPECS_ARCHIVE`, which `mise.toml` sets.
   Do not use `--no-verify`.

## 1. Planning commit

- [x] 1.1 Check that `git branch --show-current` names the branch of issue #147, not `main`. Commit
  `openspec/changes/profile-resolution-rules-change/` as the first commit of the branch, with the
  message `Plan the declared OSCAL version and the 0.13.0 profile rules (#147), not tested: planning
  artifacts only`. Verify that `git status --porcelain --
  openspec/changes/profile-resolution-rules-change` prints no line.

## 2. Baseline of the failed parse

- [x] 2.1 Before any change under `src/`, write `tmp/bench_declared_version.py` (not committed). It
  reads `tests/.corpus_cache/oscal-content-78650f02ad9321bb7b817846f8fbd4f2bcd620de/nist.gov/SP800-53/rev5/json/NIST_SP-800-53_rev5_catalog.json`
  and prints the median of 15 runs of `parse_oscal(bytes)`, with the GC enabled and with the GC
  disabled, for 3 inputs ([design D14](design.md#d14-the-record-the-documents-and-the-measured-cost)):
  the catalog, the catalog without `metadata`, and the catalog with the member `"x": 1` added to the
  body. A failed parse catches `OscalParseError`. Run `hatch run python tmp/bench_declared_version.py
  > ./tmp/bench-before.log 2>&1; echo "EXIT: $?"`. Verify that the exit status is 0 and that the log
  holds 6 values.

## 3. The declared version module

- [x] 3.1 Add `src/oscal_bindings/v1/_versions.py` with the functions and the probe models of
  [design D1](design.md#d1-one-private-module-defines-the-declared-version). Add the line of the
  module to the directory map of `AGENTS.md` (outside the contract store block) and to
  `.agents/summary/components.md`. Run `hatch run python scripts/headers.py --fix`.
- [x] 3.2 Add `tests/test_versions.py`. It cites with `@pytest.mark.spec` PRS-025.01 (the 6 values
  and their major digit strings, and a value of 5000 digits, which gives a digit string and no error),
  PRS-025.02 (`abc` gives `None`, and so does a value with a non-ASCII digit such as `١.0.0`) and
  PRS-025.03 (`declared_in_document` of a parsed catalog and `declared_in_text` of its text give
  `1.2.3` when a `revisions` entry has `2.0.0`). It also checks the probe cases of D1 item 5 (two
  root keys, a `null` body, a `metadata` that is not an object, a number in `oscal-version`, a JSON
  array), that `active_release()` follows a patch of `v1.__oscal_schema_version__`, and that the 8
  root keys equal the `body-field` values of the `document` entries of `names.json` in the pinned
  artifact (`manifest/1.2.3/names.json` of `<A>`). Remove the records of PRS-025.01, PRS-025.02
  and PRS-025.03 from `tests/support/spec_not_applicable.py`. Verify that `hatch test
  tests/test_versions.py tests/test_headers.py tests/test_spec_coverage.py`, `hatch run lint` and
  `hatch run typing` pass.
- [x] 3.3 Commit groups 2 and 3 (the script of 2.1 stays uncommitted) and verify with `git status
  --porcelain -- src tests AGENTS.md .agents` that no changed file of the group is left.

## 4. The parse check, the version property and PRR-041

- [ ] 4.1 In `v1/parser.py`, add `OscalDeclaredVersion` and the keyword `version` of
  `OscalParseError` ([design D3](design.md#d3-the-version-property-is-the-attribute-version-an-oscaldeclaredversion-or-none)).
  Add the check and the entry of [design D2](design.md#d2-the-parse-check-runs-after-the-duplicate-key-scan-and-before-the-constraint-check)
  to `_parse_json` and `validate_oscal`, and the property rule of
  [design D4](design.md#d4-each-raise-path-of-a-parse-sets-version-by-one-rule). Set `version` in
  `_narrow_document` ([design D5](design.md#d5-a-document-type-mismatch-carries-the-property)).
  Update the docstrings of `OscalParseError`, `parse_oscal` and `validate_oscal`. Re-export
  `OscalDeclaredVersion` from `v1/__init__.py` (import and `__all__`) and from
  `src/oscal_bindings/parser.py`.
- [ ] 4.2 Set `version` in `_check_target` of `v1/reference_resolution.py` (D5), and pass the
  version to `_failure` of `v1/extensions/_yaml_loader.py`
  ([design D6](design.md#d6-a-yaml-parse-uses-the-property-of-its-derived-json-text)).
- [ ] 4.3 In `_read_import` of `v1/profile_resolution.py`, turn a parse error of another major
  version into `OscalResolutionError`, raised after the `except` block
  ([design D7](design.md#d7-resolve_profile-turns-a-parse-error-of-another-major-version-into-a-resolution-error)).
  Update the `Raises` section of the `resolve_profile` docstring.
- [ ] 4.4 Add the tests of the parse rules. Mark each contract scenario with `@pytest.mark.spec`,
  and name each binding-local scenario (ERT, PEE, PSL) in the docstring of its test
  ([design D13](design.md#d13-tests-that-change-and-tests-that-are-new) item 6). In
  `tests/test_parser.py`: PEE-003.01 to PEE-003.03,
  ERT-006.01, ERT-006.02, ERT-006.04, PRS-026.06, PRS-027.06 (a catalog with `2.0.0` and an array of
  250 nested arrays in an unknown member: `limit` is `json_depth`, `version` is `None`), one entry
  for the value `2.0.0 ` (it also fails the pattern, PEE-003.03; its `type` is not
  `oscal_version_major`), a catalog with the `oscal-version` `"1" * 5000 + ".0.0"` gives an
  `OscalParseError` with one `oscal_version_major` entry and no `ValueError`, `validate_oscal` gives `False` for `2.0.0`
  and `True` for `abc`, and a parse error of a `1.2.3` document has `version` `None`. In
  `tests/test_yaml_io.py`: ERT-006.03. In `tests/test_constraint_failures.py`: a catalog of
  `2.0.0` with `bogus_property()` has one entry of `type` `oscal_version_major` and no entry with
  `id` ([design D12](design.md#d12-no-code-for-prr-003-prr-029-prr-033-prr-046-prr-051-and-cns-017)).
- [ ] 4.5 Add the tests of PRR-041. Add the keyword `parsed: bool = True` to `resolve_model` and
  `resolve` of `tests/support/profiles.py`. With `parsed=False` they give the profile as
  `OscalDocument.model_validate` of the dict. Use it in
  `test_prr_041_a_major_version_that_differs_is_a_resolution_error` and in the last assertion of
  `test_prr_027_the_active_release_is_read_at_call_time` in `tests/test_profile_assembly.py`. In
  `tests/test_profile_resolution.py`, add an imported catalog with the `oscal-version`
  `"1" * 5000 + ".0.0"` (it raises `OscalResolutionError`), PSL-006.05, ERT-006.05 and PRR-041.05 (an imported catalog
  of `2.0.0` with 250 nested arrays raises `OscalParseError` with `limit` `json_depth`).
- [ ] 4.6 Replace the body of `_version_property` in `tests/test_conformance.py`, as
  [design D13](design.md#d13-tests-that-change-and-tests-that-are-new) item 3 states. In
  `tests/support/expected_failures.py`, remove the rule of the `expected-version-property` object,
  the detail rule of PRS-026 (`expected_detail_failures` returns `{}`), and
  `resolve-profile/major-schema-fault` from `_RESOLUTION_CASES`. Update the module docstring and the
  two rule tests of `tests/test_corpus_runner.py` to match. In `tests/support/spec_not_applicable.py`,
  remove the records of PRS-026.06, PRS-027.06 and PRR-041.05.
- [ ] 4.7 In `openspec/traceability.json`, set `implemented` for PRS-025, PRS-026 and PRS-027, and
  add the parse citations and the entry `OscalDeclaredVersion` of design D14 item 1. In
  `test_record_statuses_and_resolve_profile_citation_match_the_pin_move` of
  `tests/test_binding_record.py`, expect 184 `implemented`, 3 `not-implemented` and 2
  `not-offered`, and `implemented` for PRS-025, PRS-026 and PRS-027. Run the corpus result command,
  and verify that `failed` is empty and `expected` holds the 4 ids
  `resolve-profile/custom-two-sources`, `title-inside`, `version-bad` and `marker-prop`. Run the
  record refresh command, and verify that `badge` is `0.13.0+oscal.1.2.3 | 98% implemented | 100%
  pass (4 expected failures)`.
- [ ] 4.8 Document the parse rules: the version check, the entry and the attribute `version` in
  `docs/errors.md` and `docs/parsing.md` (a **Breaking change** line, as for the constraint check),
  the YAML rule of D6 in `docs/yaml.md`, the imported-document rule of D7 in the Errors section of
  `docs/profile-resolution.md`, and `OscalParseError.version` in `.agents/summary/interfaces.md`.
- [ ] 4.9 Verify that `hatch test tests/test_parser.py tests/test_yaml_io.py
  tests/test_constraint_failures.py tests/test_profile_assembly.py tests/test_profile_resolution.py
  tests/test_reference_resolution.py tests/test_document.py tests/test_corpus_runner.py
  tests/test_spec_coverage.py tests/test_traceability.py tests/test_binding_record.py
  tests/test_oscal_bindings.py tests/test_readme_examples.py`, `hatch run lint` and `hatch run
  typing` pass. Commit the group.

## 5. The result version of PRR-027

- [ ] 5.1 Apply [design D8](design.md#d8-prr-027-compares-only-comparable-values) in
  `v1/_profile_assembly.py`, and update the `Raises` section of the `resolve_profile` docstring.
- [ ] 5.2 In `tests/test_profile_assembly.py`, change
  `test_prr_027_a_version_that_is_not_numeric_is_a_resolution_error` as design D13 item 1 states,
  with `@pytest.mark.spec("PRR-027.04")`. Add PRR-027.05 (profile `abc`, import `1.0.0-rc2`, result
  `1.2.3`), PRR-027.06 (profile `1.1.0`, import `1.02.0`, result `1.1.0`) and PRR-041.03 (a profile
  of `2.0.0-rc1` given with `parsed=False` raises `OscalResolutionError`). Remove the records of
  PRR-027.05, PRR-027.06 and PRR-041.03 from `tests/support/spec_not_applicable.py`, and
  `resolve-profile/version-bad` from `_RESOLUTION_CASES` and from the rule test of
  `tests/test_corpus_runner.py`.
- [ ] 5.3 Describe the result version and its errors in `docs/profile-resolution.md`, and correct
  item 3 of "Error categories" in `docs/errors.md`, which names `MAJOR.MINOR.PATCH` as an error.
- [ ] 5.4 Run the corpus result command, and verify that `failed` is empty and that `expected`
  holds 3 ids. Run the record refresh command, and verify that `badge` ends with `(3 expected
  failures)`. Verify that `hatch test tests/test_profile_assembly.py tests/test_profile_resolution.py
  tests/test_corpus_runner.py tests/test_spec_coverage.py tests/test_binding_record.py`, `hatch run
  lint` and `hatch run typing` pass. Commit the group.

## 6. The modify, merge and pruning rules

- [ ] 6.1 Apply [design D10](design.md#d10-the-title-of-an-add-with-by-id-applies-to-a-part-or-a-control)
  in `_add` of `v1/_profile_modify.py`. In `tests/test_profile_modify.py`, add one test for each of
  PRR-052.01 to PRR-052.03 with `@pytest.mark.spec`, and the test of fact 11 of the design.
- [ ] 6.2 Apply [design D11](design.md#d11-a-custom-group-copies-each-included-group-of-its-id) in
  `_custom_group` of `v1/_profile_merge.py`. In `tests/test_profile_merge.py`, add a test with the
  data of PRR-032.03 (title `S2`, class `c1`, props `p-c`, `p-a`, `p-b`).
- [ ] 6.3 Apply [design D9](design.md#d9-a-markup-value-is-a-string-under-one-of-8-member-names) in
  `v1/_profile_assembly.py`. In `tests/test_profile_assembly.py`, add PRR-053.01 (the `(text,
  markup)` pairs of a control with the `prose` `A` and a `prop` `value` `B`), PRR-038.04 (a marker
  in a `prop` `value` does not keep `p1`), and the schema test of D9, which reads
  `oscal_catalog_schema.json` next to `schema_path()` of `tests/support/spec_artifact.py`. Remove
  the record of PRR-053.01 from `tests/support/spec_not_applicable.py`.
- [ ] 6.4 Remove the last 3 ids of `_RESOLUTION_CASES`. `expected_failures` then returns `{}`, and
  the module docstring of `tests/support/expected_failures.py` states that no rule is active.
  Update the rule test of `tests/test_corpus_runner.py` to expect `{}`. Rewrite the sentence of the
  current rules in `DEVELOPING.md` ("Expected conformance failures belong to this binding") and in
  the bullet "Expected conformance failures are local" of `AGENTS.md`: no rule is active.
- [ ] 6.5 In `openspec/traceability.json`, set `implemented` for PRR-052 and PRR-053, and add them
  to the `requirements` of `resolve_profile`, after PRR-051. In `tests/test_binding_record.py`,
  expect 186 `implemented`, 1 `not-implemented` (SRF-022) and 2 `not-offered`, and `implemented`
  for PRR-052 and PRR-053. Run the corpus result command, and verify that `failed` and `expected`
  are empty. Run the record refresh command, and verify that `badge` is `0.13.0+oscal.1.2.3 | 99%
  implemented | 100% pass`.
- [ ] 6.6 Describe PRR-032, PRR-052 and the markup rule of PRR-053 in `docs/profile-resolution.md`.
- [ ] 6.7 Verify that `hatch test tests/test_profile_modify.py tests/test_profile_merge.py
  tests/test_profile_assembly.py tests/test_profile_resolution.py tests/test_conformance.py
  tests/test_corpus_runner.py tests/test_spec_coverage.py tests/test_binding_record.py
  tests/test_traceability.py`, `hatch run lint` and `hatch run typing` pass. Commit the group.

## 7. The measured cost

- [ ] 7.1 Run `hatch run python tmp/bench_declared_version.py > ./tmp/bench-after.log 2>&1; echo
  "EXIT: $?"`. Verify that the exit status is 0. Add the section "Declared version check" to
  `docs/PERFORMANCE.md` with the before values of task 2.1 and the after values, GC enabled and
  disabled, the host, the Python and pydantic versions, and the method. Add a row to "Design changes
  with a measured effect", and a link to the section in the table of contents of the page.
- [ ] 7.2 Verify that `git -C /Users/dfk/workplace/cairn-proofs/oscal-perf-benchmark-f39adf8
  rev-parse HEAD` gives `f39adf8d0407f9a4105b5a822c42c2034d9cd4f1`, that `git status --porcelain
  --untracked-files=no -- src` of this repository prints no line, and that `hatch run python
  /Users/dfk/workplace/cairn-proofs/oscal-perf-benchmark-f39adf8/scripts/inputs.py` exits 0. On an
  idle host, run `hatch run python scripts/perf_benchmark.py --benchmark-dir
  /Users/dfk/workplace/cairn-proofs/oscal-perf-benchmark-f39adf8 > ./tmp/perf_benchmark.log 2>&1;
  echo "EXIT: $?"`. Verify that the exit status is 0, that
  `docs/perf-benchmark/oscal-bindings-python.json` holds 14 rows with the outcome `ok`, and that the
  table of "OSCAL performance benchmark" in `docs/PERFORMANCE.md` shows the new values.
- [ ] 7.3 Commit the group, and put the before and after values of 7.1 and of the `load-invalid`
  rows in the commit message, for the pull request.

## 8. Integration checks

- [ ] 8.1 Verify that `hatch run docs > ./tmp/docs.log 2>&1; echo "EXIT: $?"` gives exit status 0,
  so the docstrings of `OscalDeclaredVersion` and `OscalParseError` build.
- [ ] 8.2 Verify that `openspec validate --all --strict` and `node
  <A>/templates/binding/bin/check-binding.mjs --contract-store <A>` both exit 0, and that `grep -rn
  "issues/147" tests src docs DEVELOPING.md AGENTS.md` prints no line.

## Workflow follow-up

- The test step of the workflow runs `hatch test --all` and `hatch run release` (work item 11 of
  #147).
- Archive the change after review, in the pull request that implements it. The archive updates
  `next` of ERT and PEE in `openspec/spec-ids.yaml`.
