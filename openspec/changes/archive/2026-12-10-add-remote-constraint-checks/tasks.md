# Tasks

Keep tokens of the form `RCS-NNN.NN` out of `src/`, `tests/`, `docs/`, and `openspec/` text outside the `specs/` delta
files, until `RCS` is in `openspec/spec-ids.yaml`: `tests/test_spec_coverage.py` reports each one as a scenario that the
pinned artifact lacks. Tasks 2.1 to 3.2 are one commit group: the strict expected failures of `check-remote-constraints`
and `tests/test_traceability.py` fail until task 3.2, so the full suite is red inside the group.

Run each Python command through `hatch`. Select a corpus case in `tests/test_conformance.py` with `-k` on its case id.
To run a `check-remote-constraints` case before its expected-failure rule is removed, add `--runxfail` after `--`. The
file `cases.json` of the pinned archive in `tests/.corpus_cache/` lists each case with its `requirements`.

## 1. Manifest and evaluator

- [x] 1.1 In `src/oscal_bindings/v1/_constraints.py`, add `Remote` and the field `Entry.remote` (design D2). Compile
  `remote` with the `array` helper, add its queries to `_segment_holders`, and raise `ManifestError` for an `index` entry with `partial`
  without `remote` or `remote` without `partial` (not for `index-has-key`). Add tests to `tests/test_constraints.py`: the shipped manifest has
  `remote` on `oscal-ssp-by-component-uuid-index` and on no other entry, a remote query with a slice selector raises
  `QueryError` that names the entry, a test manifest with an `index` entry that has `partial` and no `remote` raises `ManifestError`, the link
  queries select the `link` of a leveraged authorization and no other node (CNS-027.01), and the target queries select
  both `by-component` objects (CNS-027.02). Cite CMD-003 in the docstring of the test that loads the shipped
  manifest. Verify with
  `hatch test tests/test_constraints.py`.
- [x] 1.2 In `_constraints.py`, refactor `_result` to take the `(entry, node)` pairs, and add
  `check_document_remote(document, load, unresolved, manifest=None)` (design D2). Add tests to
  `tests/test_constraints.py` with a fake `load` on small manifests: a remote key completes the index (CNS-028.01,
  CNS-015.03), a local key and a remote key do not collide (CNS-029.01), no link calls `load` zero times (CNS-028.03),
  one unresolved link silences the index although another link resolved (CNS-030.05), the exception of the first link
  in location order propagates with `unresolved=()` (CNS-030.06), and an exception outside `unresolved` propagates. Add a test that the non-reportable partial `index-has-key` entry reports its failure once when its index is complete (design D2 step 5).
  Verify with `hatch test tests/test_constraints.py` and `hatch run typing`.

## 2. The operation

- [x] 2.1 Create `src/oscal_bindings/v1/remote_constraints.py` with `check_remote_constraints(document, base_uri,
  resolver, strict)` (design D3, D4). Re-export it from `src/oscal_bindings/v1/__init__.py`, add it to `__all__`, and
  add it to the snapshot in `tests/support/version_package.py`. Write the Google-style docstring with the `Raises` list of
  the error table. Rewrite the `ValidationError` docstring in `validate_element.py` to cover both operations (design D4). Verify with `hatch test tests/test_oscal_bindings.py tests/test_prop_version_package.py`.
- [x] 2.2 Create `tests/test_remote_constraints.py` with one test for each scenario of RCS-001 to RCS-005. Name the
  RCS requirement (no `.NN` suffix) in the docstring of each test, and do not mark it with `@pytest.mark.spec`: that
  marker takes only scenarios of the pinned artifact. Use the marker for CNS and REF scenarios. Use small system security plan documents that the test builds, and a plain function as the
  resolver. Include CNS-029.02 (the `href` of a link in the leveraged plan never reaches the resolver) and the
  non-strict and strict cases for a resolver that raises `RuntimeError`. Verify with
  `hatch test tests/test_remote_constraints.py`.
- [x] 2.3 Add one test that `parse_oscal`, `validate_oscal`, and `validate_element` keep the index partial for a plan
  with a `provided-by` link into a leveraged system, and cite CNS-015.01, CNS-015.02, and CNS-014.02. Remove the
  entries `CNS-027.01` and `CNS-027.02` from `tests/support/spec_not_applicable.py`. Verify with
  `hatch test tests/test_remote_constraints.py tests/test_spec_coverage.py`.

## 3. Corpus and record

- [x] 3.1 Remove rule 1 and `REMOTE_CONSTRAINTS_ISSUE` from `tests/support/expected_failures.py` and update its
  docstring (design D5). Update `tests/test_corpus_runner.py` so that the rule test expects an empty mapping. Verify
  that `hatch test -- tests/test_conformance.py -k check-remote-constraints` passes all 11 cases with no xfail, and that
  `hatch test tests/test_corpus_runner.py` passes.
- [x] 3.2 Update `openspec/traceability.json` (design D6): add the `check_remote_constraints` entry, set `CNS-015` and
  `CNS-027` to `CNS-030` to `implemented`, and write the corpus result (546 cases, none failed, none expected) from
  `OSCAL_CORPUS_RESULTS=tmp/corpus.json hatch test --all > tmp/test.log 2>&1; echo "EXIT: $?"`. Run the pinned binding
  checker with `--write` to refresh `badge`, and then without `--write`. Verify with
  `hatch test tests/test_traceability.py tests/test_binding_record.py`.

## 4. Documentation

- [x] 4.1 Create `docs/remote-constraints.md`: the call, the four arguments, the `ValidationError` result, strict and
  non-strict behavior with the error table, the rule that one unresolved link silences its index, the fact that a
  leveraged plan that fails its own constraints counts as unresolved, and that the parse operations keep the index
  partial. Link it from `README.md` and `docs/README.md`. Update `docs/errors.md` for the new raising operation, and
  fix each sentence that says the binding has no remote check, in `docs/`, `AGENTS.md` (Binding notes only),
  `DEVELOPING.md` and `.agents/summary/`. Verify that each code sample runs with `hatch run python`
  and that `hatch run docs` succeeds.

## 5. Integration checks

- [x] 5.1 Run `openspec validate --all --strict`. Capture `hatch run release > tmp/release.log 2>&1; echo "EXIT: $?"`
  once and read the log. Confirm that generate, lint, typing, security, the test matrix, and the docs pass, and that
  `git diff --exit-code -- src/oscal_bindings/v1/models.py src/oscal_bindings/v1/constraints.json` shows no change.
  Record the commands and results in the commit message.

## Workflow follow-up

- Archive the change after review, in the pull request that implements it. In the archive commit, add the prefix `RCS`
  for `remote-constraint-operation-surface` to `openspec/spec-ids.yaml` with `next: 6`, and run the binding checker.
- Close issue #115 when the pull request merges.
- The checkout is on the branch `114-implement-profile-resolution`. Create the branch for #115 with
  `gh issue develop 115` before the first commit of this change.
