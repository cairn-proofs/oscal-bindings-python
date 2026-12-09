# Tasks

## 1. URI and location foundations

- [x] 1.1 Create `src/oscal_bindings/v1/reference_resolution.py` with the private callable and document type aliases, the
  `OscalDocument`/wrapper normalization, and the RFC 3986 validation and strict resolution helpers of design D4 and
  D5. Add `tests/test_reference_resolution.py` cases for absolute and relative URIs, fragments, dot segments, host
  case, a same-scheme relative reference, and a relative base URI. Verify with `hatch test
  tests/test_reference_resolution.py -- -k "uri or base"`.
- [x] 1.2 Add Normalized Path parsing with `compile_root_query`, alias-based model traversal, and the reference shape
  checks of design D3. Test an `OscalDocument` root, each wrapper family, an invalid path, a non-document value, and
  a path that names the wrong object. Verify the RSL-002 scenarios with `hatch test
  tests/test_reference_resolution.py -- -k "location or document_argument"`.
- [x] 1.3 Add `index_has_key_locations(root, index_name)` to `v1/_constraints.py`. It uses the compiled manifest and
  `_Run.entry_nodes` to return selected locations. Test that the four `index-back-matter-resource` rules select the
  corpus link locations and reject a component link with `rel` `diagram`. Verify with the targeted tests in
  `tests/test_reference_resolution.py` and the existing `tests/test_constraints.py`.

## 2. Resource reading

- [x] 2.1 Change `Resolved` in `tests/support/corpus_resolver.py` to a `NamedTuple` with `content` and
  `retrieval_uri`, and return it from `CorpusResolver`. Keep the existing equality tests. Verify with `hatch test
  tests/test_corpus_runner.py -- -k "resolver or entry"`.
- [x] 2.2 Implement media-type classification, candidate order, strict base64 decoding, and hash verification in the
  reference module. Test JSON parameters, `+json`, `+yaml`, YAML availability, an unsupported candidate, missing
  padding, non-zero pad bits, each supported hash algorithm, and uppercase hexadecimal. Verify with `hatch test
  tests/test_reference_resolution.py -- -k "candidate or base64 or hash or media"`.
- [x] 2.3 Implement the back-matter lookup and the resolution context of design D7. Test exact UUID comparison, a
  current-document resource, a missing resource, the component-definition search stop, an earlier-import error, the
  target base URI of a found resource, and one resolution of an earlier import. Verify with `hatch test
  tests/test_reference_resolution.py -- -k "resource or import_search"`.
- [x] 2.4 Implement the import type map and target type checks of design D6. Test every allowed type, each mismatch,
  and the allowed type names in the messages. Add a guard test that compares the map with the pinned schema `href`
  descriptions and the document-link target with the pinned SSP metaschema `doc()` call. Verify with `hatch test
  tests/test_reference_resolution.py -- -k "document_type or type_guard"`.

## 3. Public operations

- [x] 3.1 Implement `resolve_import`, including resolver error adaptation, format detection, retrieval URI validation,
  target parsing, and the result pair. Test the RSL-001 scenarios; the RSL-004 scenarios, including
  `FileNotFoundError`, `OscalReadError`, an unknown resolver exception as a chained read error, and a malformed
  resolver result chained from its `TypeError` cause; the RSL-003 scenarios; a relative retrieval URI; JSON after whitespace; YAML; and base64 with and
  without a base URI. Verify with `hatch test tests/test_reference_resolution.py -- -k "resolve_import or callable or
  result"`.
- [x] 3.2 Implement `resolve_link` on the manifest helper. It checks the selected location before it resolves a
  resource. Test reference links, privacy-impact-assessment links, diagram links, an unselected link, a link to another
  document, and a missing resource. Add a test marked `REF-011.02` for the missing resource. Verify with `hatch test
  tests/test_reference_resolution.py -- -k "resolve_link"`.
- [x] 3.3 Implement `resolve_document_link`. Check the base URI first, then the leveraged-authorization link type, then
  the direct or resource target and its SSP type. Test an absolute link, a fragment link, another `rel`, a link at a
  component, and a relative base URI with another `rel`. Verify with `hatch test
  tests/test_reference_resolution.py -- -k "document_link"`.
- [x] 3.4 Export the three functions from `oscal_bindings.v1`, leave the top-level alias mechanism unchanged, and add
  the three names to `PUBLISHED_ALL`. Verify with `hatch test tests/test_oscal_bindings.py
  tests/test_prop_version_package.py tests/test_traceability.py`.

## 4. Contract record and corpus

- [x] 4.1 Add `operations` entries for the three functions with their contract requirement identifiers. Mark all REF
  requirements implemented. Mark ERR-014 and ERR-015 implemented, and add them to the entries of
  `OscalReferenceError` and `OscalIntegrityError`. Leave ERR-016 and `OscalResolutionError` unchanged. Verify with
  `hatch test tests/test_traceability.py`.
- [x] 4.2 Remove the three reference operations from `tests/support/expected_failures.py`, including the issue constant
  and the rule docstring. Update the rule-selection expectations in `tests/test_corpus_runner.py`. Verify with `hatch
  test tests/test_corpus_runner.py` and confirm that no rule selects a reference operation.
- [x] 4.3 Update `tests/support/spec_not_applicable.py`. Delete the `KNOWN GAP #113` entry for the missing link
  resource, and give the optional resolver scenario a reason that states that this binding offers no resolver. Keep
  the four no-YAML scenarios. Verify with `hatch test tests/test_spec_coverage.py`.
- [x] 4.4 Run all three corpus operation groups, including `expected-requests`, with `hatch test
  tests/test_conformance.py -- -k "resolve-import or resolve-link or resolve-document-link"`. Confirm that every
  selected reference case passes.

## 5. User documentation

- [x] 5.1 Add `docs/reference-resolution.md` and link it from the README documentation list. Document the callable
  result pair, the location argument forms, caller-owned I/O, the no-resolver decision, and the YAML extra behavior.
  Verify each example with `hatch run python` against a small in-memory resolver.
- [x] 5.2 Update `docs/errors.md` so that reference and integrity errors are raised by the resolution operations while
  resolution error remains for profile resolution. Build the API documentation with `hatch run docs` and confirm that
  the three function signatures and resolver docstrings appear.

## 6. Integration and record refresh

- [x] 6.1 Run `openspec validate --all --strict` and the pinned binding checker without `--write`. Fix every
  identifier, status, citation, and badge failure before the full gate.
- [x] 6.2 Run the full gate once with `OSCAL_CORPUS_RESULTS=tmp/corpus-results.json hatch run release >
  tmp/release.log 2>&1; echo "EXIT: $?"`. Confirm exit 0 for generation, lint, typing, security, the full Python test
  matrix with coverage, and docs. Confirm that the result file has an empty `failed` list.
- [x] 6.3 Pass `tmp/corpus-results.json` to the pinned binding checker with `--write --results`, then run `--write` if
  the badge needs a refresh. Verify that no reference-operation case remains in `corpus.expected` and that the failed
  list is empty. Run `hatch test tests/test_binding_record.py tests/test_traceability.py
  tests/test_spec_coverage.py` and the checker without `--write`.

## Workflow follow-up

- Archive the change in the implementation pull request after review. Add the `RSL` prefix to
  `openspec/spec-ids.yaml` with `capability: reference-operation-surface` and `next: 5` in the archive commit.
- Keep the archive ledger update of `add-error-categories` separate: that change adds ERT-006 and ERT-007 and sets
  `ERT.next` to 8. Combine both updates if the changes archive together.
- Verify the archived result with `openspec validate --all --strict` and the pinned binding checker.
