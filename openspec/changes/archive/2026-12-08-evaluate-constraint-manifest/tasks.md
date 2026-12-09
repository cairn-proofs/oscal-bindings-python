# Tasks

Run every Python command through Hatch (`hatch test`, `hatch run ...`). Put pytest flags after `--`. Capture long runs
in `./tmp/<name>.log` with `> ./tmp/<name>.log 2>&1; echo "EXIT: $?"`. Commit each group on the feature branch of
#102, with `#102` and the test result in the message.

## 1. Branch and shipped data

- [x] 1.1 Check `git branch --show-current`. The branch must be the feature branch of #102, not `main`. Verify with the
  command output.
- [x] 1.2 Add the field `constraints` (`manifest/<release>/constraints.json`) to `ArtifactPaths` in
  `scripts/spec_artifact.py`. Verify that `tests/test_spec_artifact.py` covers the field, and passes with
  `hatch test -- tests/test_spec_artifact.py`.
- [x] 1.3 Add `scripts/ship_constraints.py`. It copies the pinned `constraints.json` byte for byte to
  `src/oscal_bindings/v1/constraints.json` through a temporary file and `os.replace`. Add it as the last step of the
  `generate` script in `pyproject.toml`. Verify with `hatch run generate`: the new file exists, `models.py` is
  unchanged, and `git status --short` shows only the new file `src/oscal_bindings/v1/constraints.json`, `scripts/ship_constraints.py`,
  and `pyproject.toml`.
- [x] 1.4 Add `tests/test_constraints_data.py`. It compares the bytes of the shipped file with the pinned file, checks
  that `oscal-release` equals `__oscal_schema_version__`, checks that a failing step leaves the file unchanged, and
  checks that the manifest loads through `importlib.resources` with the artifact cache path made unavailable (the scenario
  "A wheel with no spec artifact"; cites the scenarios of the spec `constraint-manifest-data`). Verify with
  `hatch test -- tests/test_constraints_data.py`.
- [x] 1.5 Extend the drift check of `.github/workflows/build.yml` to `src/oscal_bindings/v1/constraints.json`. Update
  `DEVELOPING.md` ("Code Generation Pipeline", "Moving the pin", "File Structure") and the directory map and pipeline
  paragraphs of `AGENTS.md`. Verify with `git diff` that each mention of `models.py` regeneration also names the data
  file, and that `hatch run lint` passes.

## 2. Query compiler

- [x] 2.1 Add `src/oscal_bindings/v1/_jsonpath.py`. It compiles a query of the forms in the design (Context fact 2),
  reads the first segment of a query against an array that holds one node (D2), and raises an error that names the
  entry `id` and the query for any other form. Verify with `hatch run typing` and `hatch run lint`.
- [x] 2.2 Add `tests/test_jsonpath.py`. Cover each form (name, index, wildcard, `..['x']`, filter with `==`, `&&`,
  `||`, `!`, parentheses, nested existence test, `match()`), the string escapes, the comparison of a missing member and
  of a non-string, a `null` that an existence test selects, and the rejection of a slice, `!=`, and `search()`. Add a
  test that compiles every query of the shipped manifest, and one that loads a manifest with `$[0]['props'][1:3]` and
  expects the error (spec `constraint-manifest-data`). Verify with `hatch test -- tests/test_jsonpath.py`.

## 3. Evaluator

- [x] 3.1 Add `src/oscal_bindings/v1/_constraints.py`, as D3 to D6 state: the iterative walk with the node numbers and
  the name index, locations as tuples, the seven kinds, no failure from an entry that is not `reportable`, with that entry kept in the applicable set of CNS-008, the skip of
  `index` and `index-has-key` entries for an element, the skip of partial `index-has-key` entries, the I-Regexp
  rewrite, and the `SchemaValidator` per pattern. Expose one function for a document and one for an element of a
  type. Verify with `hatch run typing` and `hatch run lint`.
- [x] 3.2 Add `tests/test_constraints.py` with one test for each binding scenario that the corpus does not cite, with
  `@pytest.mark.spec(...)`: CNS-006.01, CNS-007.02, CNS-008.01 (the open entry has `reportable` false), CNS-012.01, CNS-012.02, CNS-014.02,
  CNS-015.02, CNS-023.01, CNS-026.02, CNS-026.03, CNS-026.04. Add tests for the applicable set of CNS-008, the case rule of
  CNS-025, the counts of CNS-011, the key rules of CNS-013, the key field with several values of CNS-015, the one failure for one location of CNS-017, and the
  `.` and `\A...\z` rules of D6 on a value with `\r`. Add a test that runs each `matches` pattern and each `match()`
  pattern of the manifest on values that match and on values that do not, and compares the answer with `re` on short
  inputs. Verify with `hatch test -- tests/test_constraints.py`.

## 4. Document operations

- [x] 4.1 Hook the evaluator into `_parse_json` and `validate_oscal` in `v1/parser.py` as D7 states, with the entry
  shape of D8 (`type`, `location`, `msg`, `input`, `id`). Update the docstrings of `OscalParseError`, `parse_oscal`,
  and `validate_oscal`. Verify with `hatch test -- tests/test_parser.py tests/test_yaml_io.py`.
- [x] 4.2 Add `tests/test_constraint_failures.py` for the scenarios of the spec `constraint-failure-fields` for parse
  errors: the entry keys, a YAML input, no `id` on a schema entry, the count in the message, the `input` rule, and the
  order of the entries, and that `msg` contains the `id`. Add tests for PRS-015.02 and PRS-015.03 (a schema-invalid document gives schema entries only,
  `validate_oscal` returns false for a constraint failure). Add a test that a YAML input with a boolean grammar failure and a rejected property name gives the YAML and schema
  entries and no constraint entry. Verify with
  `hatch test -- tests/test_constraint_failures.py`.
- [x] 4.3 Add `PRS-015` to the record of `validate_oscal` in `openspec/traceability.json`. Verify with
  `hatch test -- tests/test_traceability.py`.
- [x] 4.4 Update `docs/errors.md` and `docs/parsing.md`: the `id` key, the entry `type`, and a **Breaking change** note
  that a document that fails a constraint raises `OscalParseError`. Verify with
  `hatch test -- tests/test_docstring_markup.py` and a read of the two pages.

## 5. Element operations

- [x] 5.1 Update the tests and strategies that the constraints break, as D9a states: `hex_digests` in
  `tests/strategies.py` (used by `hash_strategy` and the leaf strategy `"hash"`), the rlink lists of `resource_strategy`,
  and `DIGEST` in `tests/test_builders.py:38,42`. Verify with
  `hatch test -- tests/test_builders.py tests/test_prop_builders.py tests/test_prop_validate_element.py tests/test_prop_serialization_preservation.py`.
- [x] 5.2 Add the field `id: str | None = None` to `ValidationError` in `extensions/validate_element.py`. Evaluate the
  dumped value after the schema validation succeeds, with the item type for a `single-or-many` element, as D7 states.
  Update the docstring. Verify with `hatch test -- tests/test_validate_element.py tests/test_prop_validate_element.py`.
- [x] 5.3 Evaluate the built model in `make_hash`, `make_rlink`, and `make_resource`, as D7 and D8 state, and raise
  `OscalBuilderError` with the constraint entries. Update the docstrings. Verify with
  `hatch test -- tests/test_builders.py tests/test_prop_builders.py`.
- [x] 5.4 Extend `tests/test_constraint_failures.py` for the element and builder scenarios of the spec
  `constraint-failure-fields` (the hash, the schema failure, the item of a list, the unresolved reference, the two
  rlinks). Add a test that each element context key of the manifest is a supported element type. Verify with
  `hatch test -- tests/test_constraint_failures.py`.
- [x] 5.5 Remove rule 1 and the constant `CONSTRAINTS_ISSUE` from `tests/support/expected_failures.py`, and the
  rule 4 clause that waits for #102 (a case of `check-remote-constraints` keeps its #115 rule). Update the module
  docstring. Verify with `hatch test -- tests/test_conformance.py`: each case with `expected-constraints` passes,
  except the `check-remote-constraints` cases, which stay expected failures.
- [x] 5.6 Remove the records of #102 from `tests/support/spec_not_applicable.py` (CNS-006.01, CNS-007.02, CNS-008.01,
  CNS-012.01, CNS-012.02, CNS-014.02, CNS-015.02, CNS-023.01, CNS-026.02, CNS-026.03, CNS-026.04). Keep CNS-027.01 and
  CNS-027.02 (#115). Verify with `hatch test -- tests/test_spec_coverage.py`.
- [x] 5.7 Update the element sections of `docs/errors.md` and `docs/models.md` for `ValidationError.id` and the builder
  entries. Verify with a read of the pages and `hatch run docs`.

## 6. Oracle and performance

- [x] 6.1 Add `tests/test_constraints_oracle.py` as D10 states. It copies `evaluator/python/` from the pinned archive
  into a temporary package, joins the six functions, and compares `(id, location)` with the binding on each corpus
  document, and on the large documents of the existing corpus fixtures. Resolve the open question of the design with the
  measured run time. Verify with `hatch test -- tests/test_constraints_oracle.py`, and record the run time in the commit
  message.
- [x] 6.2 Measure the evaluation with the real code on the NIST SP 800-53 rev5 catalog, with GC on and GC off, before
  and after the change (use `scripts/bench_serialization.py` and `scripts/bench_memory.py` as the model for a
  measurement script, or extend one of them). Add the numbers to `PERFORMANCE.md`, and state no number elsewhere. If one
  evaluation takes more than 1 s on the catalog, stop and report to the user. Verify that `PERFORMANCE.md` holds the
  new section and that the README and `docs/` link to it.

## 7. Integration

- [x] 7.1 Run `openspec validate evaluate-constraint-manifest --strict`. Verify that it passes.
- [x] 7.2 Run `hatch test --all > ./tmp/test.log 2>&1; echo "EXIT: $?"`, then
  `hatch run release > ./tmp/release.log 2>&1; echo "EXIT: $?"`. Verify that both exit with 0 and that `git status`
  shows no changed `models.py` after `generate`.
- [x] 7.3 Run `hatch build`, and list the wheel with `hatch run python -c "import zipfile,glob; print([n for f in
  glob.glob('build/*.whl') for n in zipfile.ZipFile(f).namelist() if n.endswith('constraints.json')])"`. Verify that
  the list holds `oscal_bindings/v1/constraints.json`.

## Workflow follow-up

- Push the branch and open the pull request only with the approval of the user.
- Archive the change after the review requirements are satisfied.
