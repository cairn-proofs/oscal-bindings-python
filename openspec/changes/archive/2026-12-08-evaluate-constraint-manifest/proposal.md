# Proposal

## Why

The binding checks the OSCAL JSON Schema only. It does not evaluate the constraint manifest
`manifest/1.2.3/constraints.json` of the pinned spec artifact (`0.11.0+oscal.1.2.3`). A document that conforms to the
schema but fails a metaschema constraint, such as a SHA-256 hash with 63 digits, is accepted today. The contract
requires the binding to reject it ([#102](https://github.com/cairn-proofs/oscal-bindings-python/issues/102)). The pin
move (#108) is done, so the 250 corpus cases with `expected-constraints` now fail as known defects.

## What Changes

1. Add a constraint evaluator to the binding. It reads the manifest, runs the manifest queries with RFC 9535 semantics,
   and gives each failure the manifest `id` and the Normalized Path `location`. It supports the seven entry kinds
   (`allowed-values`, `matches`, `has-cardinality`, `is-unique`, `index`, `index-has-key`, `expect`) and the query forms
   that the manifest uses. It does not copy the shipped evaluator of the spec artifact (SRF-020 is optional). The
   reasons are in the issue: the shipped evaluator is about 70 times slower than `parse_oscal` on the NIST SP 800-53
   rev5 catalog, and it does not check elements.
2. Apply the document constraints in `parse_oscal`, `parse_oscal_file`, the eight typed parsers, the YAML parse
   operations, and `validate_oscal`. The evaluator runs only after the schema check succeeds. **BREAKING**: a document
   that conforms to the schema and fails a constraint now raises `OscalParseError`, and `validate_oscal` returns false
   for it. `OscalDoc.from_file` follows, because it parses through the same path.
3. Apply the element constraints in `validate_element`, and in `make_hash`, `make_rlink`, and `make_resource`.
   `index` and `index-has-key` entries are not applied to an element. A builder with a hash of the wrong length, or a
   resource with duplicate rlink targets, raises `OscalBuilderError`.
4. Add the manifest `id` to each constraint failure. A parse error entry gets the key `id`. A `validate_element` failure
   gets the attribute `id`. #101 set the `location` field and left the identifier to this change.
5. Keep each partial `index` entry partial. The binding takes no resolver. An `index-has-key` entry whose index is
   partial gives no failure.
6. Ship the manifest in the package. `hatch run generate` copies it from the pinned artifact to a data file in
   `oscal_bindings.v1`. A test and the CI drift check keep the copy equal to the pinned file.
7. Remove the rule and the records that mark #102 as a known gap in `tests/support/`. Add tests for the binding
   scenarios that the corpus does not cite. Record the measured cost in `PERFORMANCE.md`. Update `docs/`.

Out of scope, as the issue states: remote constraints (CNS-027 to CNS-030, #115), reference resolution (#113), and
profile resolution (#114). The corpus cases for those operations stay known failures.

## Capabilities

### New Capabilities

- `constraint-failure-fields`: The fields that carry a constraint failure in a parse error entry, in a failure of
  `validate_element`, and in a builder error. The fields are the manifest `id`, the entry `type`, the `input`, and the
  order of the entries.
- `constraint-manifest-data`: The constraint manifest that the installed package holds, and the rule that the package
  reads no other source at run time.

### Modified Capabilities

None. The contract in the spec store defines the evaluation (CNS-006 to CNS-026, PRS-015, ELV-005, BMB-005). This
change adds no local requirement that changes it.

## Impact

1. Code: new modules in `src/oscal_bindings/v1/` for the query compiler and the evaluator. Changes in `parser.py`
   (`_parse_json`, `validate_oscal`), `extensions/validate_element.py`, and `extensions/builders.py`.
2. Data: one new file in the package, `src/oscal_bindings/v1/constraints.json` (about 600 KB), written by `generate`.
3. Dependencies: none added. The runtime dependency stays `pydantic`. Regular expressions run in `pydantic-core`.
4. Tooling: `scripts/` gets a step of `generate`. The CI drift check covers the new file.
5. Tests: `tests/support/expected_failures.py` loses rule 1. `tests/support/spec_not_applicable.py` loses the records of
   the scenarios that the change covers. New test modules cover the evaluator. `tests/strategies.py`, `tests/test_builders.py`, and the property tests that use
   the hash and resource strategies change, so that generated data conforms to the manifest.
6. Docs: `docs/errors.md`, `docs/parsing.md`, `PERFORMANCE.md`, `DEVELOPING.md`, and the docstrings of the changed
   operations.
7. Users: stricter parsing, and the new `id` field. A caller that must accept a constraint-failing document has no
   switch in this change.
