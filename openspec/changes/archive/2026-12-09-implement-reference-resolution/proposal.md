# Proposal

## Why

The pinned contract adds the optional `reference-resolution` capability, but this binding has no operation that follows an
import, a back-matter link, or a document link. A caller therefore cannot read a referenced OSCAL document without
reimplementing URI resolution, resource selection, integrity checks, and format detection. Issue
[#113](https://github.com/cairn-proofs/oscal-bindings-python/issues/113) implements REF-001 to REF-016 and makes the
corpus cases of these operations runnable.

## What Changes

1. Add `resolve_import`, `resolve_link`, and `resolve_document_link`. Each operation uses only the caller's resolver to
   read a target. The binding reads no file or URL itself.
2. Resolve base URIs and `href` values with RFC 3986, select back-matter resources and candidates, check supported
   `rlink` hashes, and detect JSON or YAML from the target bytes. Check the document type of each target.
3. Support the component-definition import search, including lazy resolution of earlier imports and the cache that
   prevents a second resolution in one operation.
4. Use the existing `OscalReferenceError` and `OscalIntegrityError` categories. `OscalResolutionError` remains for
   profile resolution in issue #114. Update requirement statuses, public-surface entries, expected conformance
   failures, the corpus result, and the badge.
5. Add tests for the reference scenarios and remove the expected-failure rules of the three operations. Keep the
   optional resolver rule and the YAML-only scenarios out of scope with explicit reasons.

## Capabilities

### New Capabilities

1. `reference-operation-surface`: defines the Python callable, document argument, and result shapes that adapt the three
   contract operations for callers.

### Modified Capabilities

1. None. The pinned `reference-resolution` capability defines the operation behavior. This change records that behavior
   in traceability and the corpus rather than copying it into a binding-local specification.

## Impact

1. The public API gains three functions. Their names enter `oscal_bindings.v1.__all__`, the published-surface snapshot,
   the traceability record, and the generated API documentation.
2. A hand-written module under `src/oscal_bindings/v1/` holds URI resolution, resource selection, and the three
   operations. It adds no runtime dependency.
3. `tests/support/corpus_resolver.py` makes its result a tuple with named fields so a resolver stays structurally
   compatible with the public callable shape.
4. `tests/support/expected_failures.py`, `tests/support/spec_not_applicable.py`, `openspec/traceability.json`, and the
   conformance tests change with the new coverage.
5. A user guide page describes the resolver callable, the location arguments, and the caller-owned I/O boundary.

## Assumptions

1. The `add-error-categories` change supplies the three public category classes. This change starts from that API.
2. This binding offers no resolver. REF-012 stays unexercised, and its scenario is recorded as an optional rule that
   does not apply.
3. The `reference` argument uses the corpus convention: a Normalized Path to an import `href` for `resolve_import`, and
   a Normalized Path to a `link` object for the other two operations.
