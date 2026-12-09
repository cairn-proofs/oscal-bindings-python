# Proposal

## Why

The pinned contract (`0.11.0+oscal.1.2.3`) defines the `profile-resolution` capability, PRR-001 to PRR-050. It turns
a profile and its imports into one catalog. This binding has no operation for it. Issue
[#114](https://github.com/cairn-proofs/oscal-bindings-python/issues/114) asks for it. The resolver that the operation
needs, from [#113](https://github.com/cairn-proofs/oscal-bindings-python/issues/113), is now in the binding. Until the
operation exists, the record marks PRR-001 to PRR-050 and ERR-016 as `not-implemented`, and the 102 `resolve-profile`
corpus cases are expected failures.

## What Changes

1. Add the public operation `resolve_profile(document, base_uri, resolver, timestamp)`. It returns the resolved
   `Catalog` model value. It reads every external target through the caller's resolver, as `resolve_import` does.
2. Implement the four phases of the contract:
   1. Import: `include-all`, `include-controls`, `exclude-controls`, `with-ids`, `matching`, `with-child-controls`,
      loose params, and cycle detection (PRR-003 to PRR-011, PRR-031, PRR-040, PRR-042, PRR-004).
   2. Merge: `keep`, `flat`, `as-is`, `custom`, `insert-controls` and its order (PRR-012 to PRR-017, PRR-032,
      PRR-033, PRR-043 to PRR-045, PRR-047).
   3. Modify: `set-parameter` and `alter` with `add` and `remove` (PRR-018 to PRR-025, PRR-034, PRR-039, PRR-048,
      PRR-049).
   4. Assembly: metadata, back-matter, reference counting, pruning, the content-derived `uuid`, and the schema check
      (PRR-001, PRR-002, PRR-026 to PRR-030, PRR-035 to PRR-038, PRR-041, PRR-046, PRR-050, PRR-037).
3. Raise `OscalResolutionError` for a circular import, a result that is not schema-valid, an `oscal-version` that is
   not `MAJOR.MINOR.PATCH`, and a major version that differs. The class exists. No operation raises it today.
4. Derive the `uuid` as the contract states: UUIDv5 of the canonical `catalog` without its `uuid`, in the namespace
   `97163b2a-fc30-5474-beff-01068438979c`. Add a private canonical JSON writer for the name. The test suite keeps its
   own writer as an independent check.
5. Add a binding-local capability, `profile-operation-surface`, for the Python call shape: arguments, result type,
   input checks, and the classes of the error categories.
6. Remove the expected-failure rule for `resolve-profile` cases. Set PRR-001 to PRR-050 and ERR-016 to `implemented`,
   add the `resolve_profile` entry to the record, and refresh the corpus result and the badge.
7. Document the operation in `docs/profile-resolution.md`, update `docs/errors.md`, and record the cost of the
   operation on the NIST SP 800-53 rev5 profiles in `PERFORMANCE.md`.

This change has no breaking change. It adds one public name and changes no existing behavior.

## Capabilities

### New Capabilities

1. `profile-operation-surface`: the Python call shape that adapts the contract operation of `profile-resolution`. The
   contract defines the resolution behavior. This capability defines the callable, the input checks, the result
   value, and the error classes.

### Modified Capabilities

1. None.

## Impact

1. Public API: `resolve_profile` joins `oscal_bindings.v1.__all__` and the top-level package. The published-surface
   snapshot and the record change with it.
2. Code: new `v1/profile_resolution.py`, four private phase modules, and `v1/_canonical_json.py`. A small addition to
   `v1/reference_resolution.py` lets the profile operation refuse a tracked URI before the resolver runs (PRR-042).
3. Tests and corpus: all 102 `resolve-profile` cases run as normal cases. `corpus.expected` of the record falls from
   113 to 11 identifiers. All 109 scenarios of PRR are already named in the `requirements` of corpus cases, so the
   change adds binding tests only for the rules of the call shape and for gaps that the corpus leaves.
4. No new runtime dependency. The operation uses `pydantic`, `uuid`, and `json` from the standard library.
5. Docs: `docs/profile-resolution.md` (new), `docs/errors.md`, `README.md` link, and `PERFORMANCE.md`.
