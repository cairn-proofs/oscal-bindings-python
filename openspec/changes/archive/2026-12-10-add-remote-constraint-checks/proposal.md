# Proposal

## Why

The pinned contract (`0.11.0+oscal.1.2.3`) adds an operation that checks the constraints that read another document
(CNS-027 to CNS-030). Issue [#115](https://github.com/cairn-proofs/oscal-bindings-python/issues/115) asks for it. A
system security plan can name a component of a leveraged system. Only the leveraged plan holds that component. The parse
operation reads no other document, so it cannot check such a reference. It keeps the index partial and reports no
failure. Today this binding has no operation that completes the index. The record marks CNS-015 and CNS-027 to CNS-030
as `not-implemented`, and the 11 `check-remote-constraints` corpus cases are expected failures. The dependencies,
[#102](https://github.com/cairn-proofs/oscal-bindings-python/issues/102) (constraint evaluation) and
[#113](https://github.com/cairn-proofs/oscal-bindings-python/issues/113) (`resolve_document_link`), are in the binding.

## What Changes

1. Read the member `remote` of an `index` entry when the manifest loads. It holds the link queries and the target
   queries. The shipped `constraints.json` already holds it, because it is a byte copy of the pinned file.
2. Add the public operation `check_remote_constraints(document, base_uri, resolver, strict)`. For each document link
   that the link queries select, it resolves the link with the rules of `resolve_document_link`. It adds the keys of the
   remote target nodes to the index, and returns the failures of the `index-has-key` entries of that index.
3. Give no failure for an index when one of its document links does not resolve (CNS-030). With `strict` set, raise
   the error of the first such link instead.
4. Keep the parse operations, `validate_oscal`, and `validate_element` as they are: they take no resolver, and they keep
   the index partial (CNS-015).
5. Add a binding-local capability, `remote-constraint-operation-surface`, for the Python call shape: the arguments, the
   result type, and the error classes.
6. Remove the expected-failure rule for `check-remote-constraints` cases and the two `KNOWN GAP #115` entries for
   CNS-027. Set CNS-015 and CNS-027 to CNS-030 to `implemented`. Add the `check_remote_constraints` entry to the record,
   and refresh the corpus result and the badge.
7. Document the operation in `docs/remote-constraints.md`, and update `docs/errors.md` and the README links.

This change has no breaking change. It adds one public name and changes no existing behavior.

## Capabilities

### New Capabilities

1. `remote-constraint-operation-surface`: the Python call shape that adapts the contract operation of CNS-028. The
   contract defines the checks. This capability defines the arguments, the result value, and the error classes.

### Modified Capabilities

1. None. `constraint-manifest-data` already requires that each query of the manifest compiles (CMD-003), and the
   `remote` queries are queries of the manifest.

## Impact

1. Public API: `check_remote_constraints` joins `oscal_bindings.v1.__all__` and the top-level package. The
   published-surface snapshot and the record change with it.
2. Code: new `v1/remote_constraints.py`. Changes to `v1/_constraints.py`: compile `remote`, add the remote keys to an
   index, and run the `index-has-key` entries of a partial index.
3. Tests and corpus: all 11 `check-remote-constraints` cases run as normal cases. `corpus.expected` of the record
   becomes empty. Each of CNS-014.02, CNS-015.01 to CNS-015.03, CNS-027.01, CNS-027.02, and CNS-028.01 to CNS-030.06 is
   cited by a test or a corpus case.
4. No new runtime dependency.
5. Docs: `docs/remote-constraints.md` (new), `docs/errors.md`, `docs/README.md`, and `README.md`.
