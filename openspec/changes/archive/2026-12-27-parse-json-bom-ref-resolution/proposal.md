# Proposal

## Why

[#148](https://github.com/cairn-proofs/oscal-bindings-python/issues/148) asks for a test of
scenario REF-009.05 of the pinned spec artifact `0.13.0+oscal.1.2.3`. When the bytes of a target
start with the UTF-8 byte order mark `EF BB BF` and then `{`, the binding selects the JSON parse.
It must not select the YAML parse. The issue names two operations: `resolve_import` and
`resolve_document_link`. No corpus case covers REF-009.05, so a local test must decide.

The pin move of [#135](https://github.com/cairn-proofs/oscal-bindings-python/issues/135) already
did part of the work of the issue:

1. `tests/test_reference_resolution.py` has the test
   `test_json_bytes_with_a_bom_never_take_the_yaml_path`, which cites REF-009.05. The test calls
   only `resolve_import`.
2. `tests/support/spec_not_applicable.py` has no entry for REF-009.05. Thus there is no
   `KNOWN GAP` entry to remove.
3. `openspec/traceability.json` gives REF-009 the status `implemented`, and the binding checker of
   the pinned archive accepts the `badge` of the record.

No test calls `resolve_document_link` with bytes that start with a byte order mark. This change
adds that test.

## What Changes

1. The REF-009.05 test in `tests/test_reference_resolution.py` runs for each of the two operations,
   `resolve_import` and `resolve_document_link`. Each run fails when the bytes reach the YAML
   parser.
2. The source code does not change. `resolve_import` and `resolve_document_link` both select the
   parse in `_parse_target` of `src/oscal_bindings/v1/reference_resolution.py`. That function
   skips one leading byte order mark before it reads the first significant byte. A run of
   `resolve_document_link` with `EF BB BF` before the JSON system security plan of the corpus, with
   the YAML parser patched to fail, returned a `SystemSecurityPlanDocument`.
3. The record `openspec/traceability.json` does not change. REF-009 keeps the status
   `implemented`. The binding checker runs with `--write`, and the badge text stays the same.

The public API does not change.

Recorded decisions:

1. The change name is `parse-json-bom-ref-resolution`, not `parse-json-after-byte-order-mark` as
   the issue body states. Source: the workflow that started this change names the change.
2. The test covers both operations, although the design of #135 stated that one test is enough
   because the two operations share `_parse_target`. Source: work item 1 of #148 names both
   operations, and a test of each operation fails when one operation stops using `_parse_target`.
3. The tasks do not run `hatch run release` from work item 4 of #148. Source: the workflow has a
   dedicated step that runs the full gate.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. REF-009 is a requirement of the contract store. This change adds a test of it, adds no
binding-local requirement and changes no binding-local requirement. The change sets
`skip_specs: true`.

## Impact

1. `tests/test_reference_resolution.py`: the REF-009.05 test gets a parameter for the operation.
2. No change to `src/`, `docs/`, `openspec/traceability.json` or
   `tests/support/spec_not_applicable.py`.
