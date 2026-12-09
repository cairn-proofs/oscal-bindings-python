# Tasks

Keep tokens of the form `PSL-NNN.NN` out of `src/`, `tests/`, `docs/`, and `openspec/` text outside the `specs/`
delta files, until `PSL` is in `openspec/spec-ids.yaml`: `tests/test_spec_coverage.py` reports each one as a scenario
that the pinned artifact lacks. Tasks 2.2 to 6.2 are one commit group: `tests/test_traceability.py` and the strict
expected failures of `resolve-profile` fail until task 6.2, so the full suite is red inside the group.

Run each Python command through `hatch`. Select a corpus case in `tests/test_conformance.py` with `-k` on its case id.
To run a `resolve-profile` case before its expected-failure rule is removed, add `--runxfail` after `--`. The file
`cases.json` of the pinned archive in `tests/.corpus_cache/` lists each case with its `requirements`.

## 1. Canonical form and import hook

- [ ] 1.1 Create `src/oscal_bindings/v1/_canonical_json.py` with the canonical writer of design D8 and the `uuid`
  helper: `NAMESPACE = uuid.UUID("97163b2a-fc30-5474-beff-01068438979c")` and a function that returns
  `uuid.uuid5(NAMESPACE, canonical_text)`. Add `tests/test_profile_uuid.py`. It compares the writer with
  `tests/support/canonical_json.py` on generated dict, list, string, integer, boolean, and null values (Hypothesis,
  as in `tests/test_prop_*.py`), and checks the vector of PRR-026.04 (`5baeecf4-8287-5d31-8cdf-cba771b23982`). Verify
  with `hatch test tests/test_profile_uuid.py`.
- [ ] 1.2 Add the field `before_read: Callable[[str], None] | None = None` to `_ResolutionContext` in
  `src/oscal_bindings/v1/reference_resolution.py`. Call it with the absolute URI before each of the two
  `_call_resolver` calls. Do not wrap its exceptions. Add a test to `tests/test_reference_resolution.py` that checks
  three facts: the hook runs before the resolver for an `href` import, it runs before the resolver for a `#<uuid>`
  rlink import, and an exception that it raises reaches the caller unchanged. Verify with
  `hatch test tests/test_reference_resolution.py`.

## 2. Operation, chain, and import phase

- [ ] 2.1 Create `src/oscal_bindings/v1/_profile_import.py` (design D3): the selection by `include-all`,
  `include-controls`, `exclude-controls`, `with-ids`, `matching` (glob), and `with-child-controls`, the ancestor rule,
  and the loose param pool. Add `tests/test_profile_import.py` with one test for each of PRR-005.01 to PRR-011.04 that
  the corpus does not fully pin, and one test of the glob translation for the characters `[`, `]`, `.`, and `\`.
  Verify with `hatch test tests/test_profile_import.py`.
- [ ] 2.2 Create `src/oscal_bindings/v1/profile_resolution.py` with `resolve_profile(document, base_uri, resolver,
  timestamp)` (PSL-001 to PSL-006): the argument checks, the base URI check that comes first, the chain of design D4,
  the read of each import through `_resolve_import_owner`, the resolution of a nested profile with the base URI of the
  target, and the phase order. Until the other phases exist, merge as `flat`, and build the metadata and the catalog
  with the members that PRR-028 lists. Re-export `resolve_profile` from `oscal_bindings.v1`, add it to `__all__`, and
  add it to the snapshot in `tests/support/version_package.py`. Verify with
  `hatch test tests/test_oscal_bindings.py tests/test_prop_version_package.py`.
- [ ] 2.3 Add `tests/test_profile_resolution.py` with one test for each scenario of the `profile-operation-surface`
  delta (PSL-001 to PSL-006). Do not mark them with `@pytest.mark.spec`: that marker takes only scenarios of the pinned
  artifact, as for the tests of RSL. Name the PSL requirement in the docstring of the test, never a scenario id with a
  `.NN` suffix. Add tests for PRR-001 to PRR-004, PRR-031, PRR-040, and PRR-042: a self import, a two-profile
  cycle, the same profile from another URI, an embedded profile, and an rlink that resolves to the base URI, each with
  a resolver that records its requests. Verify with `hatch test tests/test_profile_resolution.py` and with a
  `--runxfail` run of the `resolve-profile` cases `basic`, `chain`, `cycle-chain`, `cycle-rlink`, `self-cycle`,
  `same-profile`, `embedded-profile`, and `relative-base`.

## 3. Merge phase

- [ ] 3.1 Create `src/oscal_bindings/v1/_profile_merge.py` (design D5): `keep`, `flat`, `as-is`, the default of
  PRR-017, and the placement of loose params (PRR-012 to PRR-014, PRR-017, PRR-043, PRR-044). Replace the temporary
  `flat` merge of task 2.2 with a call to it. Add `tests/test_profile_merge.py` for the scenarios that the corpus does
  not pin. Verify with `hatch test tests/test_profile_merge.py` and a `--runxfail` run of the cases whose
  `requirements` name PRR-012 to PRR-017, PRR-043, or PRR-044.
- [ ] 3.2 Add `custom` to the same module: the declared groups, the merge of a custom group with an included group,
  `insert-controls`, selected controls with nested descendants, and the three orders (PRR-015, PRR-016, PRR-032,
  PRR-033, PRR-047). Add tests, including the code-point cases of PRR-033.02 and PRR-033.04. Verify with
  `hatch test tests/test_profile_merge.py` and a `--runxfail` run of the cases whose `requirements` name PRR-015,
  PRR-016, PRR-032, PRR-033, or PRR-047.

## 4. Modify phase

- [ ] 4.1 Create `src/oscal_bindings/v1/_profile_modify.py` (design D6) with `set-parameter` (PRR-018, PRR-019) and
  the order of PRR-039. Wire it between the merge and the assembly. Add `tests/test_profile_modify.py` with the
  scenarios that the corpus does not pin. Verify with `hatch test tests/test_profile_modify.py` and a `--runxfail` run
  of the cases whose `requirements` name PRR-018 or PRR-019.
- [ ] 4.2 Add `alter` with `add` (PRR-020 to PRR-024, PRR-034, PRR-048) and `remove` (PRR-025, PRR-037, PRR-049, with
  the `by-item-name` values from the manifest). Add tests, including one that pins the order of design D6: a
  `set-parameter` and an `alter` that depend on each other, run in the model order. Verify with
  `hatch test tests/test_profile_modify.py` and a `--runxfail` run of the cases whose `requirements` name
  PRR-020 to PRR-025, PRR-034, PRR-037, PRR-048, or PRR-049.

## 5. Assembly phase

- [ ] 5.1 Create `src/oscal_bindings/v1/_profile_assembly.py` (design D8): the `oscal-version` rule, the cap at the
  active release, the metadata members, the roles and parties with `keep` `always`, the `source-profile` link or prop,
  and the major version check (PRR-027, PRR-028, PRR-035, PRR-036, PRR-041). Replace the temporary metadata of task
  2.2. Add tests, including a version `1.0.0-rc2` and a major version `2`. Verify with
  `hatch test tests/test_profile_assembly.py` and a `--runxfail` run of the cases whose `requirements` name PRR-027,
  PRR-028, PRR-035, PRR-036, or PRR-041.
- [ ] 5.2 Add the back-matter rules and the reference marking of design D7 to the same module: the order and the
  replacement of resources, `keep` `always`, references and insert markers, the longest identifier, reachability,
  pruning of loose params and resources, and the removal of an empty array (PRR-029, PRR-030, PRR-037, PRR-038,
  PRR-046, PRR-050). Add tests, including two unused objects that name each other. Verify with
  `hatch test tests/test_profile_assembly.py` and a `--runxfail` run of the cases whose `requirements` name PRR-029,
  PRR-030, PRR-038, PRR-046, or PRR-050.
- [ ] 5.3 Add the schema check (PRR-002): validate the assembled dict, and each catalog that an imported profile
  resolves to, with `Catalog.model_validate`. Raise `OscalResolutionError` chained from the `ValidationError`. Set the
  `uuid` with the helper of task 1.1 (PRR-026). Add tests for PRR-002.01 to PRR-002.03 and PRR-026.01 to PRR-026.04.
  Verify with `hatch test tests/test_profile_assembly.py tests/test_profile_resolution.py` and with
  `hatch test -- tests/test_conformance.py --runxfail -k "resolve-profile"`, which must pass all 102 cases.

## 6. Conformance and record

- [ ] 6.1 Remove rule 1 and `PROFILES_ISSUE` from `tests/support/expected_failures.py`, and update its docstring and
  the tests in `tests/test_corpus_runner.py` that name them. Run the corpus with
  `OSCAL_CORPUS_RESULTS=tmp/corpus.json hatch test --all > tmp/test.log 2>&1; echo "EXIT: $?"` and confirm that no
  `resolve-profile` case is expected or failed. Verify that `tests/test_spec_coverage.py` passes with no new entry in
  `tests/support/spec_not_applicable.py`: the corpus names all 109 PRR scenarios, and the PSL scenarios need no entry,
  because they are not scenarios of the pinned artifact.
- [ ] 6.2 Update `openspec/traceability.json`: add the `resolve_profile` entry with PRR-001 to PRR-050 and ERR-016,
  set each of these requirements to `implemented`, and write the corpus result (11 expected failures, none failed).
  Run the pinned binding checker with `--write` to refresh `badge`, and then without `--write`. Verify with
  `hatch test tests/test_traceability.py tests/test_binding_record.py`.

## 7. Documentation and performance

- [ ] 7.1 Create `docs/profile-resolution.md`: the call, the arguments, the `Catalog` result and how to serialize it,
  the error classes, the timestamp and `uuid`, and the fact that the result is schema-valid but not checked against the
  constraint manifest. Link it from `README.md` and `docs/README.md`. Fix the sentence about profile resolution in the
  comparison list of `README.md`. In `docs/errors.md`, state that `resolve_profile` raises `OscalResolutionError` and
  remove the text that calls the class reserved. Remove the same sentence in `docs/reference-resolution.md` (line 123,
  "`OscalResolutionError` remains reserved for profile resolution."). State in the new page that a chain of distinct
  profiles deeper than the Python recursion limit ends in `RecursionError`, and that a diamond of imports reads the
  shared profile once for each path (design D4). Verify that each code sample of the page runs with
  `hatch run python`, and that `hatch run docs` succeeds.
- [ ] 7.2 Create `scripts/bench_resolve_profile.py` (design D9) and add a section to `PERFORMANCE.md` with the median
  times of the four baseline profiles, with GC on and GC off, and the way to run the script. Verify by running
  `hatch run python scripts/bench_resolve_profile.py` and by checking that every number of the section comes from that
  run.

## 8. Integration checks

- [ ] 8.1 Run `openspec validate --all --strict`. Capture `hatch run release > tmp/release.log 2>&1; echo "EXIT: $?"`
  once and read the log. Confirm that generate, lint, typing, security, the test matrix, and the docs pass, and that
  `git diff --exit-code -- src/oscal_bindings/v1/models.py src/oscal_bindings/v1/constraints.json` shows no change.
  Record the commands and results in the commit message.

## Workflow follow-up

- Archive the change after review, in the pull request that implements it. In the archive commit, add the prefix `PSL`
  for `profile-operation-surface` to `openspec/spec-ids.yaml` with `next: 7`, and run the binding checker.
- Open an issue in the contract store tracker: the contract does not say whether `set-parameters` run before `alters`
  (design D6), and no corpus case tests the order. The user opens it or approves it. Cite its number in design D6 when
  it exists.
- Close issue #114 when the pull request merges. The `PRR` requirements and `ERR-016` stay `implemented` in the
  record.
