# Design

## Context

See [proposal.md - Why](proposal.md#why) for the motivation. These facts come from a read-only inspection of the
archive `0.11.0+oscal.1.2.3` (sha256 `a6daf775...a268`) and of the repository at the base commit.

1. `schemas/1.2.3/*`, `manifest/1.2.3/names.json`, and `manifest/1.2.3/overrides.json` have the same sha256 in 0.10.0
   and 0.11.0. Generation gives the same `models.py`.
2. The corpus has 546 cases. 250 of them have `expected-constraints`: 243 for the metaschema constraints
   ([#102](https://github.com/cairn-proofs/oscal-bindings-python/issues/102)) and 7 `check-remote-constraints` cases.
   The corpus has 8 cases with a `yaml` field: 3 with `true` and 5 with `false`. The 5 `false` cases are
   `resolve-import` cases.
3. The corpus adds 52 `resolve-import`, 5 `resolve-link`, 6 `resolve-document-link`, 102 `resolve-profile`, and 11
   `check-remote-constraints` cases. These operations do not exist in the binding.
4. `categories` of `cases.json` holds three names that no class of the binding maps: `reference-error`,
   `integrity-error`, and `resolution-error`. `test_every_category_is_mapped` compares the two sets.
5. The record `openspec/traceability.json` has `format` 1. `traceability.schema.json` of 0.11.0 requires `format` 2 and
   the members `pin`, `requirements`, and `badge`. `test_record_conforms_to_store_schema` fails against the new schema.
6. The tests, scripts, and documents of the repository cite these identifiers that the pinned archive does not hold as
   requirements of the binding index. A scan of the base commit found them:
   1. `MDL-*` and `NAM-*`, in `tests/test_model_derivation.py`, `tests/test_manifest.py`,
      `tests/test_manifest_scenarios.py`, `tests/test_hoist_names.py`, `scripts/manifest.py`, and the documents.
   2. `SRF-006`, `SRF-007`, `SRF-008`, `SRF-009`, `SRF-011` to `SRF-014`, `VER-003`, `VER-004`, `VER-006`,
      `VER-008`, `CNS-001` to `CNS-005`, and `CNS-019` to `CNS-022`, mostly in
      `tests/support/spec_not_applicable.py`.
   3. The two scenarios of `SRF-009` in `tests/test_spec_pin_sticker.py`. The scenarios of `SRF-006` and `SRF-007`, and
      the one scenario of `VER-004`, in `tests/test_spec_surface_versioning.py` and `tests/test_traceability.py`.
   4. The one scenario of `CNS-007`, which the release notes name, in `tests/support/spec_not_applicable.py` only. No
      file of the repository cites the one scenario of `STO-040`. `openspec/traceability.json` cites no retired
      identifier.
7. `scripts/verify-release.sh` of the store runs `git show`, `git archive`, `shasum`, and `gh` only. It does not check
   out the tag. The registered store clone at `/Users/dfk/workplace/cairn-proofs/oscal-bindings-specs` holds the tag
   `v0.11.0+oscal.1.2.3`.
8. A read-only parse of `corpus/1.2.3/documents/valid/group-without-distinguishing-property.json` with the current
   binding succeeds, and the serialization keeps the group. The case that cites PRS-024.01 is
   `round-trip/group-without-distinguishing-property`.

## Goals / Non-Goals

**Goals:**

1. `hatch test --all` runs each of the 546 corpus cases. Each case passes, the runner skips it because of its `yaml`
   field, or it is a strict expected failure with an issue URL.
2. Every scenario of the pinned archive has a citation or a record entry. No file cites a scenario or a requirement
   that the pinned binding index lacks.
3. The runner is complete for the whole corpus, so that the later groups only delete expected-failure rules.

**Non-Goals:**

1. Any change to the behavior of the binding, except the one that a failing PRS-024.01 case would force.
2. The format 2 record, the template install, and the removal of `spec-pin.json`
   ([#103](https://github.com/cairn-proofs/oscal-bindings-python/issues/103)).
3. The three error classes ([#110](https://github.com/cairn-proofs/oscal-bindings-python/issues/110)).
4. The interfaces of the new operations. The decisions of the changes that implement them own those interfaces.

## Decisions

### D1: Check the archive first, with all four checks of the store README

1. Download `oscal-bindings-specs-0.11.0+oscal.1.2.3.tar.gz` and `SHA256SUMS` from the release into `tmp/`.
2. Run the four release checks of the store README:
   1. `shasum -a 256 -c SHA256SUMS`, and compare the digest with the pin of the proposal.
   2. `gh attestation verify` with the certificate identity of `build.yml` at the tag.
   3. `gh release verify-asset`.
   4. `scripts/verify-release.sh v0.11.0+oscal.1.2.3`, run with the working directory set to the store clone. The
      script reads the clone and changes nothing in it (Context item 7).
3. Checks 1 to 3 must pass before the pin moves. If check 1, 2, or 3 fails, the task stops and reports it.
   If check 4 cannot run, the commit message states that it did not run.
4. The first commit that moves the pin records each result.

Alternative: skip check 4 and run checks 1 to 3 only. Rejected. The clone and the tag exist, so check 4 costs one
command, and it proves that the archive holds the tagged files.

### D2: The pin move touches the pin and its mentions only

1. Edit `SPEC_ARTIFACT_VERSION` and `SPEC_ARTIFACT_SHA256` in `scripts/spec_artifact.py`. The URL, the cache directory
   name, and `OSCAL_RELEASE` derive from them.
2. Edit `spec-pin.json`, the two pin assertions in `tests/test_spec_artifact_script.py`, and each mention of
   `0.10.0+oscal.1.2.3` in `AGENTS.md`, `DEVELOPING.md`, and `.agents/summary/*.md`. A `git grep` for
   `0.10.0+oscal` outside `openspec/changes` and `tests/.corpus_cache` must then find nothing. The files of this change
   and of the archived changes name the old pin on purpose, so the search excludes them.
3. The two reference links of `openspec/specs/failure-locations/spec.md` write the tag as `v0.10.0%2Boscal.1.2.3`, so
   that search does not find them. They stay. They name the tag where PRS-021 and CNS-024 are, and the text of both
   requirements is the same in 0.11.0.
4. `ArtifactPaths` gets no new member. The change that evaluates the constraint manifest adds one.
5. After the edit, `hatch run generate` runs. `models.py` must not change (Context item 1). If a guard of
   `scripts/manifest.py` or `scripts/postprocess_models.py` fails on the 0.11.0 files, the script changes, never
   `models.py`.

### D3: The record stays at format 1, and its schema test is a strict expected failure

1. `test_record_conforms_to_store_schema` fails after the pin move (Context item 5). The record moves to format 2 in
   [#103](https://github.com/cairn-proofs/oscal-bindings-python/issues/103), together with the binding checker.
2. The test gets `pytest.mark.xfail(strict=True, ...)` with the URL of #103. The URL constant lives in
   `tests/support/expected_failures.py`, the one place of expected failures. The change that moves the record deletes
   the mark, and the strict mode forces that deletion.
3. The tests that cite `SRF-006.*`, `SRF-007.*`, and `SRF-009.*` lose the citation (D4). Their checks stay: they test
   the store schema, the `spec-pin.json` badge, and the ledger of the archive.
4. `test_schema_rejects_malformed_entries` in `tests/test_traceability.py` builds an invalid record as
   `{"format": 1, "operations": [entry]}`. The schema of 0.11.0 requires `format` 2 and the members `pin`,
   `requirements`, and `badge`. Each parameter of the test is therefore invalid for those reasons and not for its
   entry. The test then passes when the entry rule does not exist. The test builds the record from a valid format 2
   shell instead (`format` 2, `pin`, `requirements`, and `badge`), and it adds the entry under test. The test first
   asserts that the
   shell alone is valid.
   Only the entry is then at fault. This test is not an expected failure, because it checks the entry rule of the schema
   and not the record of the binding.

Alternative: move the record to format 2 in this change. Rejected. It needs the vendored archive, the checker, and 181
statuses, which [#103](https://github.com/cairn-proofs/oscal-bindings-python/issues/103) owns.
Alternative: skip the test. Rejected. A skipped check is not a pass, and a skip has no forcing rule.

### D4: Follow each retired identifier by one rule

[#109](https://github.com/cairn-proofs/oscal-bindings-python/issues/109) lists the identifiers. The rule is:

1. Read `replaced_by` of `openspec/spec-ids.yaml` in the pinned archive. An entry for a requirement gives the target
   requirement. An entry for a scenario gives the target scenario.
2. If the target is in `openspec/requirements.json`, cite it. For a requirement-level entry, take the scenario of the
   target with the same title as the retired scenario. The expected targets are `GEN-001` to `GEN-006`.
3. If the target is a requirement of the contract store (`STO-*`), or the entry has no target, drop the citation.
   The binding checker fails a citation of a store requirement.
   A target whose scenarios do not match the test also gives a drop. Example: `SRF-009` becomes `SRF-018`. The
   scenarios of `SRF-018` do not state a condition on `spec-pin.json`, so `tests/test_spec_pin_sticker.py` loses its
   citations of the two scenarios of `SRF-009`, and its checks stay (D3 item 3).
4. A test keeps running when the change drops its citation. The change deletes no test. A test that cited a retired
   identifier and that no replacement covers stays as an uncited check of the binding.
5. A docstring, comment, document, or marker description that names a retired identifier changes the same way. Where
   the sentence only gave the source of a rule, the sentence loses the identifier and keeps its meaning. The example
   scenario of `MDL-021` in `pyproject.toml`, `AGENTS.md`, and the docstrings of `tests/support/spec_scenarios.py` and
   `tests/test_spec_coverage.py` becomes `PRS-024.01`.
   A capability name of the earlier archive that the pinned archive lacks changes the same way. These names are
   `model-derivation` and `naming-manifest`. The replacement is `generated-models`. The places are the assertion of
   `test_the_artifact_scenarios_are_read` in `tests/test_spec_coverage.py` (the set of capabilities that it requires),
   and the docstrings of `tests/test_traceability.py`, `tests/test_manifest.py`, `tests/test_manifest_scenarios.py`, and
   `tests/test_model_derivation.py`. The section comments of the deleted entries of
   `tests/support/spec_not_applicable.py` go with them (item 6).
6. `tests/support/spec_not_applicable.py` loses each entry whose identifier is not a scenario of the pinned archive.
7. `tests/test_spec_coverage.py` is the check for a scenario identifier. It reports a citation of a scenario that the
   archive lacks, in a test, in the record, and in the text of the repository. It reads scenario tokens only. A
   scenario token has three capital letters, a hyphen, three digits, a dot, and two digits. The check does not see a
   retired requirement identifier such as `SRF-007`. A text search finds those (tasks 3.1). The only accepted hits are
   the two fixtures that name `MDL-004` as a retired identifier on purpose. `openspec/traceability.json` has no hit,
   because its entries cite live requirements only.
8. The check also scans the files of this change, because the active change directory is not under a skipped path.
   The artifacts of this change therefore name a retired scenario by its requirement and a count, and never by a
   scenario token. A token that the pinned archive lacks fails the check while the change directory exists.

Alternative: delete the tests that cited retired requirements, because the store now implements them. Rejected. The
tests check the generated models and the manifest guards of this binding, and `GEN-001` to `GEN-006` still bind it.

### D5: Classify each uncovered scenario by four rules

The archive has 475 scenarios. After D4, `tests/test_spec_coverage.py` lists each scenario that no test, no corpus
case, and no record entry covers. Each one gets one of these results:

1. The scenario describes a process of the contract store, for example the build of the archive. The record in
   `tests/support/spec_not_applicable.py` gets a specific reason.
2. The scenario describes a behavior that the binding has today. A new test cites it with `@pytest.mark.spec`.
3. The scenario describes a capability that a later change implements. The record gets a reason that starts with
   `KNOWN GAP` and names the issue:
   1. REF scenarios without a corpus case: [#113](https://github.com/cairn-proofs/oscal-bindings-python/issues/113).
   2. PRR scenarios without a corpus case: [#114](https://github.com/cairn-proofs/oscal-bindings-python/issues/114).
   3. CNS-027.01 and CNS-027.02, without a corpus case:
      [#115](https://github.com/cairn-proofs/oscal-bindings-python/issues/115). Corpus cases cite CNS-015.03 and the
      scenarios of CNS-028 to CNS-030. They need no record entry (see the paragraph after rule 4). D7 makes their
      cases expected failures for #115. CNS-014.02 and CNS-015.02 did not change and keep their record entries
      of [#102](https://github.com/cairn-proofs/oscal-bindings-python/issues/102).
   4. SRF-015 to SRF-020: [#103](https://github.com/cairn-proofs/oscal-bindings-python/issues/103).
      ERR-014 to ERR-016 need no record entry, because a corpus case cites each of their scenarios. The change of
      [#110](https://github.com/cairn-proofs/oscal-bindings-python/issues/110) adds the error classes.
4. The scenario does not apply to this binding for another reason. The record states that reason in a specific
   sentence.

The change that implements the behavior deletes the record entry and cites the scenario in the same pull request.
A corpus case that cites a scenario counts as coverage, also while the case is an expected failure.
A corpus case that the runner skips for its `yaml` field does not count, because the binding never runs it.
`corpus_citations()` in `tests/support/spec_scenarios.py` ignores such a case. It reads the constant of D6 item 6, so
the runner and the check use one answer. Some scenarios have only such cases: REF-009.04, REF-006.06, REF-006.08, and
REF-006.09. Each gets a record under rule 4. The reason is: "The corpus cases of this scenario apply to a binding
without YAML, and this binding offers YAML." A unit test gives `corpus_citations()` a synthetic corpus with a
`"yaml": false` case and a `"yaml": true` case. It shows that only the second counts.

### D6: The runner is complete for the whole corpus

The runner is `tests/test_conformance.py`. It gets these parts.

1. **Operations.** The table `OPERATIONS` gets `resolve-import`, `resolve-link`, `resolve-document-link`,
   `resolve-profile`, and `check-remote-constraints`. `_EXPECTED_FIELDS` gets the fields that each operation checks:
   `expected`, `expected-element`, `expected-category`, `expected-base-uri`, `expected-requests`, and
   `expected-constraints`, as the README of the corpus states for each operation. None of the five operations has an
   input form. The guard `unsupported` stays the check that a case with an unknown part is not a pass.
2. **Lookup by name.** The runner calls an operation through its name on `oscal_bindings`: `resolve_import`,
   `resolve_link`, `resolve_document_link`, `resolve_profile`, and `check_remote_constraints`. A missing name raises
   `OperationNotOffered`, a subclass of `AssertionError`. The strict expected failures use `raises=AssertionError`, so
   the failure of a missing name is an expected failure, and any other exception fails the run.
3. **Adapter.** One function for each operation maps a case to a call. The adapters use the argument order of the
   README of the corpus. The order is the parsed input, the reference, the base URI or `None`, the resolver, and then
   `timestamp` or `strict`. The changes that implement the operations own the interface. They edit these adapters
   if the interface differs.
4. **Resolver.** A helper builds a callable from the `resolver` table of a case, as README item 13 states:
   1. An entry `{"input": <path>}` gives the bytes of that corpus file, with the URI of the key as retrieval URI.
   2. An entry with `retrieval-uri` gives the same bytes and that retrieval URI.
   3. An entry `{"category": "not-found"}` raises `FileNotFoundError`. An entry `{"category": "read-error"}` raises
      `OscalReadError`.
   4. A URI that is not in the table raises `FileNotFoundError`.
   5. The callable records each URI that it receives, in order.
   The result type is a small test-side record with `content` and `retrieval_uri`. The adapter converts it to the type
   that the operation takes.
5. **Comparison.** The runner makes these comparisons:
   1. The canonical form of a target equals `expected`. The runner uses `tests/support/canonical_json.py`.
   2. The base URI of a target equals `expected-base-uri`.
   3. The recorded URIs equal `expected-requests`, in order. A case with no `expected-requests` skips this
      comparison. An empty list asserts that the operation made no call.
   4. The result of `check-remote-constraints` equals `expected-constraints`, as multisets of identifier and location
      pairs.
6. **YAML.** The runner skips a case whose `yaml` field is `false`, with a skip mark and a reason. The binding offers
   YAML, so a case with `"yaml": true` runs. One constant states that the binding offers YAML. It lives in
   `tests/support/corpus_resolver.py`, and `tests/support/spec_scenarios.py` reads it (D5).
7. **Helper module.** The resolver helper, the request comparison, the results writer, and the YAML constant live in a
   new module `tests/support/corpus_resolver.py`. `tests/support/corpus.py`
   downloads the NIST and AWS corpora and has no part in the spec corpus.
8. **Detail test.** `test_case_detail` compares the failure entries of the `parse` and `validate-element` cases and
   runs the builder cases through their adapter. It has no input for the five new operations. The call
   `OPERATIONS[operation](case)` gives no parsed input. An adapter that needs one raises `TypeError`, and a strict
   expected failure with `raises=AssertionError` does not accept that error. `_has_detail` therefore excludes the
   five new operations. `test_case` already compares `expected-constraints` of a `check-remote-constraints` case
   (item 5.4), so `test_case_detail` would compare nothing more for it.

Alternative: run the new operations only after they exist. Rejected. The runner would then change in each later
change, and a corpus case with an unknown operation would fail the guard.

### D7: Expected-failure rules select a case by its operation

1. `tests/support/expected_failures.py` gets one rule for each operation that the binding does not offer. Each rule
   gives the issue URL:
   1. `resolve-import`, `resolve-link`, and `resolve-document-link`:
      [#113](https://github.com/cairn-proofs/oscal-bindings-python/issues/113).
   2. `resolve-profile`: [#114](https://github.com/cairn-proofs/oscal-bindings-python/issues/114).
   3. `check-remote-constraints`: [#115](https://github.com/cairn-proofs/oscal-bindings-python/issues/115).
2. The rule for a case with `expected-constraints` stays, with the issue
   [#102](https://github.com/cairn-proofs/oscal-bindings-python/issues/102), for every operation except
   `check-remote-constraints`. A `check-remote-constraints` case needs #102 and #115, and it passes only after both.
   It therefore gets #115, the later one.
3. A case that the runner skips because of its `yaml` field has no rule.
4. The rules read corpus fields only. The existing check that a rule names a case of the pinned corpus stays.
5. The expected result, computed from the corpus, is:
   1. `hatch test -- tests/test_conformance.py::test_case` selects only that test. Its summary line has 546 items: 127
      passes, 5 skips, and 414 expected failures. The expected failures are 243 for #102, 58 for #113, 102 for #114,
      and 11 for #115.
   2. `hatch test -- tests/test_conformance.py::test_case_detail` selects only that test. Its summary line is 273 items:
      30 passes and 243 expected failures for #102. The rule for #102 covers the 243 cases with `expected-constraints`.
      The 30 cases with only `expected-locations` (24 `parse` and 6 `validate-element`) have no rule and pass. The 7
      `check-remote-constraints` cases with `expected-constraints` are not items of this test (D6 item 8).
   3. The summary of the whole run (`hatch test --all`, one summary for each Python version) has these totals.
      `skipped` is the baseline value plus 5. `xfailed` is the baseline value, minus the baseline expected failures of
      `tests/test_conformance.py`, plus 414 + 243 + 1. The `+ 1` is the strict expected failure of
      `test_record_conforms_to_store_schema` (D3 item 2). The baseline is the run of task 1.1 before the pin move.
   The apply tasks check these numbers. A difference points to a rule that is wrong.

### D8: The category test allows the three categories that no class maps yet

1. `test_every_category_is_mapped` compares the categories of the corpus with the categories that `category` maps.
   A constant in the test names `reference-error`, `integrity-error`, and `resolution-error` as not yet mapped, with
   the URL of [#110](https://github.com/cairn-proofs/oscal-bindings-python/issues/110).
2. The test asserts that the corpus categories equal the mapped ones plus the constant. The change that adds the three
   classes maps them and deletes the constant. A category that is neither mapped nor in the constant fails the test.

Alternative: map the three names to a placeholder class. Rejected. It adds code that no later change keeps.

### D9: The valid corpus uses each key pair of `required-keys.json`

1. The file holds `{"pairs": ["a>b", ...]}`. A JSON file under `documents/valid/`, in any subdirectory, uses a pair
   `a>b` when it has the key `b` in an object that is the value of the key `a`. It also uses the pair when it has `b`
   in an item of an array that is the value of `a`.
2. A test in `tests/test_conformance.py` walks each JSON document and asserts that it uses each pair. A failure lists
   each unused pair. A second test gives a synthetic tree and a synthetic pair list to the same function.
   It shows that a missing pair fails.

### D10: The runner writes the corpus result for the record

1. A hook in `tests/conftest.py` reads the outcome of each test that has the fixture `case`, `detail_case`, or
   `yaml_case`. When the environment variable `OSCAL_CORPUS_RESULTS` names a file, the hook writes JSON with `failed`
   and `expected` at the end of the session. Both hold case ids, in sorted order.
2. A case is `expected` when one of its tests ends as a strict expected failure. A case is `failed` when one of its
   tests fails, which includes an unexpected pass of a strict expected failure. A skipped case is in neither array.
   Each array lists a case id once, also when the case has more than one test. A case with a failed test is in
   `failed` and not in `expected`, also when another test of the case is an expected failure. The store checker
   rejects an id that is in both arrays and an id that an array holds twice.
3. `hatch test` runs pytest-xdist (`parallel = true`), and a worker also runs the hook for the end of the session. The
   hook writes the file only in the controller process, that is, when `config` has no `workerinput` attribute. The
   controller receives the reports of all workers. A worker writes nothing, so it cannot leave a partial file. The unit
   tests of item 5 cover both branches: a config with `workerinput` writes no file, and a config without it writes the
   file.
4. The format of the file is the input of the binding checker (`--write --results <file>`) that
   [#103](https://github.com/cairn-proofs/oscal-bindings-python/issues/103) installs. This change does not write the
   record member `corpus`.
5. Unit tests give the writer synthetic outcomes, and they cover the controller guard of item 3.

### D11: PRS-024 gets a test, and a post-processor change only if the corpus case fails

1. The corpus case `round-trip/group-without-distinguishing-property` runs first, with the corpus run of D6. Context
   item 8 predicts that it passes.
2. A new test in `tests/test_parser.py`, marked `@pytest.mark.spec("PRS-024.01")`, parses a catalog with a group that
   has `title` and neither `groups` nor `controls`, and asserts that no failure results.
3. A second assertion of the same test parses a catalog with such a group and one fault outside the group, for example
   a `metadata` object without `title`. It asserts that the parse error has exactly one entry. The `location` of that
   entry is the location of the other fault. A missing `groups` or `controls` gives an entry at the group or below it.
   Such an entry names a branch of the union (PRS-014), and the assertion then fails.
4. The test name contains `prs_024`, so that `hatch test -- tests/test_parser.py -k prs_024` selects it.
5. If the corpus case fails, the fix goes to `scripts/postprocess_models.py` or `scripts/hoist_names.py`, followed by
   `hatch run generate`. The fix never goes to `models.py`.

## Risks / Trade-offs

1. [The adapters of D6 call interfaces that do not exist yet] → Unit tests in `tests/test_corpus_runner.py` run the
   runner code with fake operations and a fake resolver. The changes that implement the operations edit the adapters,
   and the strict expected failures force them to run the cases.
2. [A skipped case hides a defect] → A test asserts that the skipped set equals the set of cases with `"yaml": false`.
3. [A corpus citation counts as coverage for a case that fails] → The format 2 record of
   [#103](https://github.com/cairn-proofs/oscal-bindings-python/issues/103) shows the status `not-implemented`. The
   strict failure stays until the behavior exists.
4. [A replacement cites a scenario that the test does not check] → The rule of D4 item 2 matches the scenario by its
   title. The apply task reads the test before it cites.
5. [A cold cache needs the network after the pin move] → The cache directory name holds the version and the first 12
   digits of the sha256. The old cache stays and is not read.

## Migration Plan

1. Land this change on branch `108-move-pin-0-11-0`. The later changes stack on it.
2. Each later change deletes its own expected-failure rule and its own `KNOWN GAP` records.
3. Rollback: revert the commits. The pin returns to 0.10.0, and the runner returns to its old checks.
