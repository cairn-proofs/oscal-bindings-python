# Tasks

## 1. Test of REF-009.05 for both operations

- [x] 1.1 In `tests/test_reference_resolution.py`, parametrize
  `test_json_bytes_with_a_bom_never_take_the_yaml_path` over the operation, as design.md
  "Decisions" item 1 states: `import` keeps the current profile and catalog, and `document-link`
  resolves the leveraged-authorization link of `RESOLUTION / "ssp-leveraged-links.json"` to
  `EF BB BF` and `VALID / "system-security-plan.json"`, and asserts a
  `models.SystemSecurityPlanDocument`. Keep the name, the `@pytest.mark.spec("REF-009.05")` marker
  and the patch of `_parse_oscal_yaml`. Verify:
  `hatch test tests/test_reference_resolution.py -- -k test_json_bytes_with_a_bom_never_take_the_yaml_path`
  passes with two items.
- [x] 1.2 Verify that the test fails when the selection is wrong: in the working tree, change
  `_UTF8_BOM` in `src/oscal_bindings/v1/reference_resolution.py` to `b"\x00\x00\x00"`, run the
  command of task 1.1, and see two failures with the message "the JSON bytes reached the YAML
  parser". Then restore the file with `git checkout -- src/oscal_bindings/v1/reference_resolution.py`
  and verify that `git diff --quiet -- src/` exits 0.
- [x] 1.3 Verify the scenario coverage: `grep -n 'REF-009.05' tests/support/spec_not_applicable.py`
  prints no line, and `hatch test tests/test_spec_coverage.py` passes.
- [x] 1.4 Verify the lint: `hatch run lint` exits 0.

## 2. Traceability record

- [x] 2.1 Verify that `openspec/traceability.json` gives REF-009 the status `implemented`
  (`grep -n '"REF-009": "implemented"' openspec/traceability.json` prints one line). Verify the
  archive: `shasum -a 256 tests/.corpus_cache/oscal-bindings-specs.tar.gz` prints the value of
  `pin.sha256` of the record. Extract it with
  `rm -rf tmp/specs-archive && mkdir -p tmp/specs-archive && tar -xzf tests/.corpus_cache/oscal-bindings-specs.tar.gz -C tmp/specs-archive`.
  Run
  `node tmp/specs-archive/oscal-bindings-specs-0.13.0+oscal.1.2.3/templates/binding/bin/check-binding.mjs --contract-store tmp/specs-archive/oscal-bindings-specs-0.13.0+oscal.1.2.3 --record openspec/traceability.json --write`.
  Verify that it prints `binding check: ok` and that
  `git diff --quiet -- openspec/traceability.json` exits 0.
