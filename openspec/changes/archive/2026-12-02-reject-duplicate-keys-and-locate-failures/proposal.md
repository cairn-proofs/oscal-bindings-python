# Proposal

## Why

Spec artifact `0.10.0+oscal.1.2.3` adds two rules for JSON input and one rule for the location of a failure.
[Issue #101](https://github.com/cairn-proofs/oscal-bindings-python/issues/101) tracks the work.

1. A JSON object with two members of the same key is a parse error. The binding keeps the last member and drops the
   other member without a signal.
2. Each failure has the Normalized Path of its failing node as its location. The binding reports Pydantic locations.
   They name the document wrapper class and the union branch classes. For a missing member or an unknown member, they
   name that member, not the object that holds it.

The move of the pin ([issue #100](https://github.com/cairn-proofs/oscal-bindings-python/issues/100)) recorded both gaps
as strict expected failures. This change removes those failures.

## What Changes

1. Reject a JSON input in which one object has two members with the same key after the JSON escapes in the keys are
   decoded. The rule applies to `parse_oscal`, `validate_oscal`, the eight typed parsers, the file parsers, and
   `OscalDoc.from_json` and `OscalDoc.from_file`. The check runs on a document that Pydantic accepted.
2. Keep the rejection of a lone surrogate escape and the acceptance of a surrogate pair. The binding already meets both
   rules. This change adds tests that cite the scenarios.
3. Give each structured entry of a parse error a `location` string. The string is the Normalized Path of the failing
   node. It has no wrapper class, no union member label, and one entry for each fault. For a missing member or an
   unknown member, it is the path of the object that holds the member. This applies to the JSON parsers and to the YAML
   parsers.
4. Give each failure of `validate_element` a `location` string with the same rules. The path starts with `$[0]`,
   also for each item of a single-or-many element.
5. **BREAKING**: Remove `loc` and `url` from each parse error entry. Replace the `path` of each
   `validate_element` failure with `location`.
6. Remove the strict expected failures for the two duplicate-key cases and the 30 cases with `expected-locations`.
   Update the traceability record and the scenario coverage records.
7. Update the README, `docs/`, `DEVELOPING.md`, `AGENTS.md`, and `PERFORMANCE.md`.

Out of scope:

1. The manifest identifier of a constraint failure, and the evaluation of the constraint manifest.
   [Issue #102](https://github.com/cairn-proofs/oscal-bindings-python/issues/102) owns both.
2. A limit on the size of a document, or a new documented limit.

## Capabilities

### New Capabilities

- `failure-locations`: The field that holds the location of a failure, in a parse error entry and in a
  `validate_element` failure.

### Modified Capabilities

- `document-type-selection`: The location of an entry no longer starts with the class name of the document type. The
  entry for an input with no root key has the location `$`, not an empty location.

## Impact

1. Source: `src/oscal_bindings/v1/parser.py`, `v1/_branches.py`, a new private module for locations,
   `v1/extensions/validate_element.py`, `v1/extensions/yaml_io.py`, and `v1/extensions/_yaml_loader.py`.
2. Public API: the entry shape of `OscalParseError.errors` and the `ValidationError` of `validate_element`. This is a
   breaking change for a caller that reads `loc`, `url`, or `path`.
3. Tests: `tests/test_parser.py`, `tests/test_validate_element.py`, `tests/test_yaml_io.py`,
   `tests/test_conformance.py`, `tests/support/expected_failures.py`, `tests/support/spec_not_applicable.py`, and new
   tests for the scenarios that the corpus does not cite.
4. Records and docs: `openspec/traceability.json`, `README.md`, `docs/errors.md`, `DEVELOPING.md`, `AGENTS.md`,
   `PERFORMANCE.md`, and `.agents/summary/`.
5. Dependencies: no change. The duplicate-key check uses the `json` module of the standard library.
6. Generated models: no change.
7. Issue relationships: #102 is blocked by #101. It reads the `location` field that this change adds.
