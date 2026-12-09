# Design

## Context

See `proposal.md` for the motivation and scope. The pinned artifact supplies the `reference-resolution` contract, the
`error-model` contract, the constraint manifest, and the corpus. The current checkout already has the three category
classes from `add-error-categories`, the parsers for JSON and YAML, and the corpus adapters for the three missing
operations.

The implementation must work at runtime without the spec archive. The wheel ships the models, the parsers, and
`constraints.json`. The resolver owns every external read.

## Goals / Non-Goals

**Goals:**

1. Meet REF-001 to REF-016, except the optional resolver offer of REF-012.
2. Pass every runnable `resolve-import`, `resolve-link`, and `resolve-document-link` corpus case, including
   `expected-requests`.
3. Keep the public addition to the three contract operation names.
4. Use the pinned constraint manifest as the source of back-matter link selection.

**Non-Goals:**

1. Offer a file, HTTP, or other resolver. A resolver comes only from the caller.
2. Implement profile resolution for issue #114 or remote constraint evaluation for issue #115.
3. Raise `OscalResolutionError`. Profile resolution owns that behavior.
4. Add a new runtime dependency or a second OSCAL schema copy.

## Decisions

### D1: Put the contract operations in one core module

Create `src/oscal_bindings/v1/reference_resolution.py`. Export `resolve_import`, `resolve_link`, and
`resolve_document_link` from `oscal_bindings.v1`. The top-level package then re-exports the same objects through its
existing mechanism. Keep the resolver type and result type private.

Use these public call shapes:

```python
def resolve_import(
    document: OscalDocument | OscalWrapper,
    reference: str,
    base_uri: str | None,
    resolver: Callable[[str], tuple[bytes, str]],
) -> tuple[OscalDocument, str | None]: ...

def resolve_link(
    document: OscalDocument | OscalWrapper,
    reference: str,
) -> BackMatterResource: ...

def resolve_document_link(
    document: OscalDocument | OscalWrapper,
    reference: str,
    base_uri: str | None,
    resolver: Callable[[str], tuple[bytes, str]],
) -> tuple[OscalDocument, str | None]: ...
```

`reference` follows the corpus convention: the import `href` path for `resolve_import`, and the `link` object path for
the other operations. The result pair holds the parsed target and its base URI. A base64 target uses the source
document base URI. A resolver target uses the retrieval URI.

Alternatives considered:

1. Put the operations in `extensions/`: reject because they implement contract behavior, like the parser, not an
   optional convenience layer.
2. Export a resolver protocol or result class: reject because each new public name needs its own traceability entry.
   A structural callable keeps the public surface to the three operations.
3. Use `urllib.parse.urljoin`: reject because its same-scheme handling does not give the strict RFC 3986 result that
   REF-003 requires.

### D2: Adapt the corpus resolver to the callable shape

Change `tests/support/corpus_resolver.py` to make `Resolved` a `NamedTuple` with `content` and `retrieval_uri`. Its
existing equality checks keep their meaning, and its value is also a `(bytes, str)` tuple. The operations can then use
the same structural callable shape as a caller.

Keep `CorpusResolver` as the source of request records. The corpus runner can compare `expected-requests` without a
change to its adapter signatures.

Adapt resolver failures at one operation boundary. Re-raise `FileNotFoundError` and `OscalReadError` unchanged. Wrap
any other `Exception` in `OscalReadError` with that exception as `__cause__`; do not catch `BaseException`. Validate
that the resolver returned a `(bytes, str)` pair, including a named tuple. For any other result, raise
`OscalReadError` from a `TypeError` that describes the result. This is the RSL-004 error contract.

### D3: Normalize one document representation and read Normalized Paths

Accept `OscalDocument` or one of the eight wrapper types from RSL-002. Convert an `OscalDocument` root to its wrapper.
Reject any other document value with `TypeError`.

Parse `reference` with `compile_root_query` from `_jsonpath`. Accept only name and index segments. Keep the segments
as a location tuple for manifest selection and model traversal. This excludes wildcards, filters, and descendant
segments, which do not name one reference.

Traverse the Pydantic model graph with JSON member names. For a model object, find the field whose alias equals the
member name. For a field with no alias, use its field name. Use integer segments only for lists. This avoids a
serialization round trip for normal reference lookup.

The traversal rules are:

1. `resolve_import`: the last segment is `href`, and its owner is an import model.
2. `resolve_link`: the path names a `Link` model.
3. `resolve_document_link`: the path names a `Link` model.

For `resolve_import`, an invalid path or an owner outside the supported import types gives `OscalReferenceError`. For
the link operations, an invalid path or a non-`Link` value gives `OscalAccessError`.

### D4: Check the base URI before any other resolution step

Implement one base URI validator. It requires a string that matches RFC 3986 `URI` and has a scheme. Validate with
the grammar of `OscalUriReference`, plus a scheme check. Do not use `OscalUri`, because its OSCAL schema pattern also
requires a scheme of at least two characters, which RFC 3986 does not require.

Ignore a valid base URI fragment after validation. A missing base URI is valid. A relative or malformed base URI
raises `OscalReferenceError` before the resolver or the link lookup runs.

Validate the retrieval URI that a resolver returns with the same RFC 3986 rule. An invalid retrieval URI raises
`OscalReadError`.

### D5: Implement strict RFC 3986 resolution

Use a component parser for scheme, authority, path, query, and fragment. Implement the RFC 3986 section 5.2
reference-resolution algorithm and section 5.3 component recomposition. Implement `remove_dot_segments` directly.

The resolver receives an absolute URI with no fragment. Preserve host case, percent escapes, and every other
character. Remove only dot segments and the fragment. In particular, resolve `http:catalog.json` against
`http://example.org/b/c/profile.json` to `http:catalog.json`, not to a URI under the base authority.

A relative `href` with no base URI raises `OscalReferenceError`.

### D6: Derive target type checks from the pinned definitions

Identify the target type from `OscalDocument.root` with `isinstance`. Use this import mapping:

1. A profile `import` allows `CatalogDocument` and `ProfileDocument`.
2. An SSP `import-profile` allows `CatalogDocument` and `ProfileDocument`.
3. An assessment plan `import-ssp` and a POA&M `import-ssp` allow `SystemSecurityPlanDocument`.
4. An assessment results `import-ap` allows `AssessmentPlanDocument`.
5. An `import-component-definition` allows `ComponentDefinitionDocument`.

Use the import model type, not the spelling of the reference path, to select the allowed set. Raise
`OscalDocumentTypeMismatchError` for any other target. Its message names each allowed type.

For `resolve_document_link`, accept only a link of a `SystemImplementationLeveragedAuthorization` whose `rel` is
`system-security-plan`. Its only allowed target type is `SystemSecurityPlanDocument`. Any other link gives
`OscalAccessError`.

A pin-move guard test compares this mapping with the `href` descriptions in the pinned complete schema. It also checks
the `doc()` call in the pinned SSP metaschema that makes a leveraged-authorization link a document link.

### D7: Search back-matter through one resource resolver

Use one helper for a fragment `href` of an import or a document link. The fragment text must equal a resource `uuid`
character for character. Search the current document back-matter first. A miss gives `FileNotFoundError` before any
resolver call.

For an `import-component-definition`, search earlier imports in document order after the current document back-matter.
Resolve an earlier import only when the search reaches it. Use the same base URI and resolver. Stop at the first
resource. Propagate the first error.

Create a resolution context for each top-level operation. Cache an earlier import result by the identity of its import
model. This resolves an earlier import at most once when a chained fragment search reaches it again. Keep the base URI
of each earlier target with its result. A resource found in an earlier target resolves against that target base URI.

### D8: Select one resource candidate

Classify a media type after the first semicolon, with case-insensitive comparison:

1. JSON: `application/json` or a value ending in `+json`.
2. YAML: `application/yaml` or a value ending in `+yaml`.
3. No type: `None`.

Select candidates in this order:

1. `rlink` objects with no media type or a JSON type, in document order.
2. `rlink` objects with a YAML type, in document order, only when the binding offers YAML.
3. A `base64` object with no media type or an allowed JSON or YAML type.

Read only the first candidate. No candidate gives `OscalReferenceError`. A candidate after a resolver failure stays
unread.

Decode base64 with validation and require canonical re-encoding. This rejects missing padding and non-zero pad bits.

### D9: Check hashes before parsing

Support every algorithm in `HashAlgorithm` through `hashlib`: SHA-224, SHA-256, SHA-384, SHA-512, SHA3-224,
SHA3-256, SHA3-384, and SHA3-512. Skip an open-enum algorithm that the binding does not support. Compare every
supported hash of the selected `rlink` with its digest. Accept uppercase or lowercase hexadecimal. A mismatch gives
`OscalIntegrityError` before parsing.

Use `hmac.compare_digest` for the comparison. Base64 has no hashes.

### D10: Parse a target by its first significant byte

Skip one UTF-8 byte order mark, then spaces, tabs, line feeds, and carriage returns. Parse as JSON when the next byte is
`{`. Otherwise parse as YAML. Without the optional `yaml` extra, a target routed to YAML raises `ImportError` with the
installation command, as the existing YAML operations do.

Reuse `parse_oscal` and `parse_oscal_yaml` on the content after the skipped prefix. Preserve their `OscalParseError` and
`OscalDocumentTypeMismatchError` behavior when the YAML extra is available.

### D11: Use the manifest to select back-matter links

Add a narrow helper to `_constraints.py`. It returns the locations selected by `index-has-key` entries of one index
name. It uses the compiled manifest and `_Run.entry_nodes`, so the pinned `index-back-matter-resource` rules stay the
source of truth.

For `resolve_link`:

1. Serialize the wrapper to a JSON-compatible dictionary with aliases and no `None` values.
2. Get the locations selected for `index-back-matter-resource`.
3. Require the reference location to be in that set. Otherwise raise `OscalAccessError`.
4. Resolve the fragment through D7. A missing resource gives `FileNotFoundError`.

This covers metadata reference links, privacy-impact-assessment links, diagram links, and leveraged-authorization SSP
links exactly where the manifest selects them. No handwritten location list can drift from the manifest.

### D12: Update traceability and conformance state

Add `operations` entries for the three public functions. Their entries cite the contract requirements that define
them. Mark all REF requirements implemented. Record REF-012's optional scenario as not applicable because this
binding offers no resolver.

Mark ERR-014 and ERR-015 implemented. Add them to the entries of `OscalReferenceError` and `OscalIntegrityError`.
Leave ERR-016 not implemented for #114.

Remove the `resolve-import`, `resolve-link`, and `resolve-document-link` rules from
`tests/support/expected_failures.py`. Keep the rules for profile resolution and remote constraints. Update the runner
tests that asserted the old rule selection. Run the corpus with `OSCAL_CORPUS_RESULTS`, then pass its file to the
pinned binding checker with `--write --results`. Use `--write` again for the badge if needed.

Add a test marked for the reference-link-without-resource scenario. Remove that scenario's `KNOWN GAP #113` entry.
Change the resolver-scenario entry from `KNOWN GAP #113` to the optional-rule reason. Keep the no-YAML scenarios in
the not-applicable record.

### D13: Test the public contract and the Python adaptations

Add `tests/test_reference_resolution.py`. Cover:

1. The RSL callable, document argument, and result shapes.
2. RFC 3986 resolution, including the strict-parser, host-case, dot-segment, fragment, and no-base cases.
3. Media-type classification, candidate order, strict base64, and hash verification.
4. Manifest-selected link locations.
5. Resolver error categories, malformed resolver results, and invalid retrieval URIs.

Let the corpus cite the scenarios it runs. Mark only scenarios that the corpus does not cite. Assert the type names in
document-type mismatch messages in the unit tests.

## Risks / Trade-offs

1. [Serializing a document for manifest link selection costs time and memory] → Keep the serialization inside the
   reference operation. Measure only if a real caller reports a problem.
2. [The strict URI resolver can differ from a library helper] → Test every REF-003 scenario and keep the implementation
   limited to RFC 3986 components.
3. [The import and document-link type maps can drift on a pin move] → Guard them with tests against the pinned schema
   and metaschema.
4. [A YAML target without the optional extra raises `ImportError`] → Keep the behavior of the existing YAML operations
   and document it in the user guide.
5. [A caller expects the operations to fetch a URI] → State in the API docstrings and guide that only the resolver
   reads a target.

## Migration Plan

This change needs no data migration. Revert the module, exports, tests, documentation, and record changes to remove it.
Archive the change in the implementation pull request. In the archive commit, add the `RSL` prefix for
`reference-operation-surface` to `openspec/spec-ids.yaml` with `next: 5`.

## Open Questions

None.
