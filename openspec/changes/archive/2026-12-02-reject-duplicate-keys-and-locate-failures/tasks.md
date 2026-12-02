# Tasks

## 1. Branch

- [x] 1.1 Create the feature branch from issue #101 with `gh issue develop 101`, and check it out. Commit the OpenSpec
  artifacts of this change as the first commit.

## 2. Duplicate keys

- [x] 2.1 In `src/oscal_bindings/v1/parser.py`, add the check of design D1 to `parse_oscal` and `validate_oscal`. The
  check runs after `model_validate_json` returns, and passes `parse_int`, `parse_float`, and `parse_constant` callables
  that build no value. A hit raises `OscalParseError("Invalid JSON: an object has two members with the same key")`.
  A `ValueError` or a `RecursionError` from the scan raises
  `OscalParseError("Invalid JSON: the check for duplicate keys did not finish")`. Neither error has entries or a
  chained exception. Update the docstrings and the `Raises` sections.
- [x] 2.2 Add tests in `tests/test_parser.py` with `@pytest.mark.spec`. Cover PRS-020.01, PRS-020.02, and PRS-020.03 with
  an input that is otherwise a conformant document. Cover PRS-023.04 and ERR-004.06 and ERR-004.07 if no corpus case
  cites them. Add tests for these inputs:
  1. A duplicate key in a nested object.
  2. A duplicate key that differs by an escape of a surrogate pair.
  3. A document with a duplicate key and a schema fault. The error has the schema entries only.
  4. A document over the JSON depth limit that also has a duplicate key. The error is the limit error.
  5. A lowered `sys.setrecursionlimit` that reaches the fail-closed branch.
  6. A valid document with an integer of 1,000 digits, under `sys.set_int_max_str_digits(640)`. It parses.

  Verify with `hatch test -- tests/test_parser.py`.
- [x] 2.3 Verify that the typed parsers, `parse_oscal_file`, and `OscalDoc.from_json` and `OscalDoc.from_file` reject a
  duplicate key. Add one test for each path that has none.

## 3. Locations

- [x] 3.1 Add `src/oscal_bindings/v1/_locations.py` with the conversion of design D2. Add unit tests for each step:
  the removal of labels, the protected last segment of a `missing` or `extra_forbidden` entry, the one entry for each
  fault, the parent of a `missing` or `extra_forbidden` entry, the escape of names, integer and string segments, and
  the empty location.
- [x] 3.2 Add the alias test of design D2, verification item 1.
- [x] 3.3 In `parse_oscal`, replace `loc` and `url` of each entry with `location`, after `_omit_container_inputs`. Give
  the `oscal_document_type` entry and each limit entry the location `$`. Update the `OscalParseError` docstring. Search
  `src` for each other place that builds or reads a parse entry, with `grep -rn "\"loc\"\|\['loc'\]" src`. Leave
  `_branches.py`, which reads Pydantic entries before the conversion, and `builders.py`, whose entries are not parse
  entries.
- [x] 3.4 In `_yaml_loader.py`, replace `loc` in `_entry` and `_fail` with `location`, and convert the plain path with
  step 4 of design D2. Keep the node path in each YAML limit entry. Make the YAML entries that come from Pydantic use the same last step as the JSON path. Update
  the docstring of `yaml_io.py` that describes `loc`.
- [x] 3.5 In `validate_element.py`, replace `ValidationError.path` with `location`, and convert as design D3 states.
  Update the docstrings and the dataclass.
- [x] 3.6 Add tests with `@pytest.mark.spec` for PRS-021.01 to PRS-021.04, PRS-022.01, and ELV-006.01 to ELV-006.04
  where the corpus does not cite them. Add the scenarios of `failure-locations` and `document-type-selection` as tests
  in `tests/test_parser.py`, `tests/test_yaml_io.py`, and `tests/test_validate_element.py`. Add the corpus test, the guard inputs of design
  D2, verification items 2 and 3, and a mutation sweep of the valid corpus documents. The sweep asserts these four
  facts. Replacing a node with a number gives one entry at the node. Adding an unknown member gives one entry at the
  object. Each location names a node that exists in the mutated input. Each element type, validated with 5, gives one
  failure at `$[0]`. Add the case of a control selection with no `include-all`, which gives two entries. Add the scenarios of `failure-locations` that are not yet
  tests. Update the existing tests that read `loc` or `path`.
  Verify with `hatch test -- tests/test_parser.py tests/test_yaml_io.py tests/test_validate_element.py`.

## 4. Conformance runner and records

- [x] 4.1 In `tests/support/expected_failures.py`, remove rules 2 and 3, the constants `LOCATIONS_ISSUE` and
  `DUPLICATE_KEY_CASES`, and the matching text of the module docstring. Keep rule 1. Update the unit tests of the
  module. Verify with
  `hatch test -- tests/test_conformance.py > ./tmp/conformance.log 2>&1; echo "EXIT: $?"`. Each case of issue #101
  passes, and only the cases of issue #102 stay as expected failures.
- [x] 4.2 Search `tests/support/spec_not_applicable.py` and `openspec/traceability.json` for entries that name issue
  #101 or depend on it. Remove each entry that a test or a corpus case now covers. Add `validate_element`,
  `validate_oscal`, and `OscalDoc` to the citations of PRS-020, PRS-021, PRS-022, and PRS-023 where the traceability
  format needs them. Verify with `hatch test -- tests/test_spec_coverage.py tests/test_traceability.py`.

## 5. Documentation and performance

- [x] 5.1 Measure the parse of the NIST SP 800-53 rev5 catalog, as JSON and as YAML, before and after the change.
  Measure with GC on and off, and measure the peak memory. Use `scripts/bench_serialization.py` and `scripts/bench_memory.py`. Update
  `PERFORMANCE.md`. Put the
  before and after numbers in the pull request.
- [x] 5.2 Update `README.md` (the `entry["loc"]` example), `docs/errors.md`, `docs/yaml.md`, the section of
  `DEVELOPING.md` that rejects a pre-scan, `AGENTS.md`, and `.agents/summary/`. Search with
  `grep -rn "\bloc\b\|\.path\b" README.md docs DEVELOPING.md AGENTS.md .agents/summary`. Name the breaking change.
  Add the breaking change to the release notes if the repository keeps them for the next release.

## 6. Verification and archive

- [x] 6.1 Run `hatch test --all > ./tmp/test.log 2>&1; echo "EXIT: $?"`, then `hatch run release` with its output
  captured the same way. Both must pass.
- [x] 6.2 Run `openspec validate reject-duplicate-keys-and-locate-failures --strict`. Archive the change with
  `openspec archive` before the pull request, so that the archive is part of the pull request.
