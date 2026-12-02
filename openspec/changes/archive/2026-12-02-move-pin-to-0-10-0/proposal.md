# Proposal

## Why

The spec store published `0.9.0+oscal.1.2.3` and `0.10.0+oscal.1.2.3`. This binding still pins `0.8.0+oscal.1.2.3`.
[Issue #100](https://github.com/cairn-proofs/oscal-bindings-python/issues/100) tracks the move to `0.10.0+oscal.1.2.3`.
The two releases add requirements and corpus cases that the binding does not implement yet.
The pin move must land first so that the implementation issues can use the new corpus and scenario identifiers.
Strict expected failures keep the test suite green and identify each unimplemented behavior.

## What Changes

1. Move `SPEC_ARTIFACT_VERSION` to `0.10.0+oscal.1.2.3` and `SPEC_ARTIFACT_SHA256` to
   `7c1df8149fd2e2051056537b62e2c4434632cf72628d51f57fde9d411af4021b`.
   Update `spec-pin.json` and the pin assertions.
2. Run the four checks of "Verify a release" in the store README before the pin move: the sha256, the build
   provenance, the release asset, and the match with the tagged files.
3. Update the conformance runner for the 0.10 corpus:
   1. Compare `expected-constraints` as multisets of identifier and location pairs.
   2. Compare `expected-locations` as multisets of normalized paths.
   3. Support the `bytes` and `path` input forms for JSON and YAML round trips.
   4. Support the `yaml-parse-file` and `yaml-parse-typed` operations.
   5. Check `expected-absent-keys` in serialized YAML.
   6. Check the error category tree for each expected category.
   7. Give text to the binding when a case has no `input-form`, as the corpus README states.
   8. Fail a case whose operation, input form, or `expected*` field the runner does not support.
4. Add strict expected failures for the cases that the binding does not pass.
   Link each entry to the issue that implements the behavior.
5. Update `openspec/traceability.json` for the new requirement identifiers, and the test of the citations of the YAML
   operations.
6. Update scenario coverage:
   1. Record store-side scenarios as not applicable with a specific reason.
   2. Add tests for binding-side scenarios that the corpus does not cite.
   3. Record each scenario that a binding gap blocks with a reason that starts with `KNOWN GAP` and names the issue.
7. Skip the two corpus documents with a lone surrogate escape in `tests/test_hoist_names.py`. The JSON Schema validator
   of that test cannot read them.
8. Update the pin references in `AGENTS.md`, `DEVELOPING.md`, and `.agents/summary/`.
9. Run `hatch run generate` and verify that `src/oscal_bindings/v1/models.py` does not change.
   The OSCAL schema and naming manifest are byte-identical in 0.8.0 and 0.10.0.

Out of scope:

1. JSON duplicate-key rejection and normalized failure locations. Issue #101 implements them.
2. Metaschema constraint evaluation. Issue #102 implements it.
3. Binding templates, the binding checker, local requirement identifiers, and the rule that the traceability record
   has no entry for a generated model type. Issue #103 implements them.
4. The email address rule. The binding applies an RFC 5321 Mailbox rule that PRS-018 forbids. No corpus case covers it.
   Issue #104 changes it.
5. A package release.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. The contract lives in the spec store. This change moves the pin, updates the test runner, and updates binding
records. It adds no binding-local requirement.

## Impact

1. Pin: `scripts/spec_artifact.py`, `spec-pin.json`, and `tests/test_spec_artifact_script.py`.
2. Tests: `tests/test_conformance.py`, `tests/support/expected_failures.py`,
   `tests/support/spec_not_applicable.py`, `tests/test_traceability.py`, `tests/test_spec_pin_sticker.py`,
   `tests/test_hoist_names.py`, and the new scenario tests.
3. Records and docs: `openspec/traceability.json`, `AGENTS.md`, `DEVELOPING.md`, and `.agents/summary/`.
4. Dependencies: no change.
5. Generated models: no change. The CI drift check verifies this.
6. Issue relationships:
   1. #101 is blocked by #100.
   2. #102 is blocked by #100 and #101.
   3. #103 is blocked by #100.
   4. #104 is blocked by #100.
