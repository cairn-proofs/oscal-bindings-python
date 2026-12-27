# Proposal

## Why

Release `0.13.0+oscal.1.2.3` of the spec store adds rules for the declared OSCAL version of a
document (PRS-025, PRS-026, PRS-027), and it changes the rules of profile resolution. The binding
pins this release since [#135](https://github.com/cairn-proofs/oscal-bindings-python/issues/135),
but it does not meet these rules. In the current record, 10 corpus cases are strict expected
failures, 10 scenarios are `KNOWN GAP` records, and 5 requirements of #147 are `not-implemented`
(PRS-025, PRS-026, PRS-027, PRR-052, PRR-053). [Issue
#147](https://github.com/cairn-proofs/oscal-bindings-python/issues/147) tracks the work.

The parse rules and the profile rules are in one change. PRR-041 overrides PRS-026 inside
`resolve_profile`, so the parse rule alone breaks the current `resolve-profile/major` behavior.

## What Changes

1. **BREAKING** Each operation that parses a document reads its declared version (PRS-025). A
   declared major version other than `1` is a parse error with one entry at
   `$['<document>']['metadata']['oscal-version']` (PRS-026). This applies to `parse_oscal`,
   `parse_oscal_file`, the 8 typed parsers, the YAML parsers, `OscalDoc`, and the target parse of
   `resolve_import`, `resolve_document_link` and `check_remote_constraints`. A value with no major
   version, such as `abc`, and a `revisions` entry of another major version are accepted.
2. `validate_oscal` returns `False` for a document of another major version, and `True` for a
   conformant document whose declared version has no major version (ERR-002).
3. `OscalParseError` gets the attribute `version`. It holds the version property of PRS-027 and
   ERR-010, or `None`. The property is a new public value type `OscalDeclaredVersion`, with the
   members `declared` and `release`.
4. `resolve_profile` applies the changed rules:
   1. **BREAKING** PRR-027: an `oscal-version` that is not three ASCII-digit numbers with no leading
      zero takes no part in the result version, and it is no longer a resolution error.
   2. PRR-041: another major version of the profile or of an imported document is a resolution
      error, also when the parse of the import fails for a reason other than a limit, a duplicate
      key or a lone surrogate.
   3. PRR-052: the `title` of an `add` with `by-id` replaces the title of a part or a control for
      `starting` and `ending`.
   4. PRR-053 and PRR-038: an insert marker counts only in a markup value.
   5. PRR-032: a custom group copies each included group of the same `id`.
5. PRR-003, PRR-029, PRR-033, PRR-046, PRR-051 and CNS-017 need no code change. Their corpus cases
   pass now. A new test confirms CNS-017 for a document of another major version.
6. Tests cite each `KNOWN GAP` scenario of #147, the `KNOWN GAP` records and the expected-failure
   rules of #147 go, and the tests that assert the old results change.
7. The traceability record gives `implemented` to PRS-025, PRS-026, PRS-027, PRR-052 and PRR-053,
   adds their citations and an entry for `OscalDeclaredVersion`, and gets a new corpus result and
   badge.
8. The user guide, `DEVELOPING.md`, `AGENTS.md`, `.agents/summary/` and `docs/PERFORMANCE.md` state
   the new behavior and its cost on a failed parse.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `error-tests`: a new requirement defines how a caller reads and tests the version property of a
  parse error.
- `parse-error-entries`: a new requirement defines the entry for a declared version of another major
  version.
- `profile-operation-surface`: the failure classes of `resolve_profile` follow the changed PRR-027
  and PRR-041.

## Impact

1. Code: `src/oscal_bindings/v1/parser.py`, a new private module
   `src/oscal_bindings/v1/_versions.py`, `v1/reference_resolution.py`, `v1/profile_resolution.py`,
   `v1/_profile_assembly.py`, `v1/_profile_modify.py`, `v1/_profile_merge.py`,
   `v1/extensions/_yaml_loader.py`, `v1/__init__.py` and the alias module
   `src/oscal_bindings/parser.py`.
2. Public API: the new attribute `OscalParseError.version` and the new type `OscalDeclaredVersion`.
   Two behavior changes are breaking (items 1 and 4.1 of What Changes).
3. Tests and records: `tests/support/expected_failures.py`, `tests/support/spec_not_applicable.py`,
   `tests/test_conformance.py`, `tests/test_corpus_runner.py`, `tests/test_binding_record.py`,
   `openspec/traceability.json`, and the test modules of the changed source modules.
4. Performance: a parse that fails the schema reads the declared version once more. The benchmark
   result file `docs/perf-benchmark/oscal-bindings-python.json` is run again.
5. No new dependency, and no change to the generated `v1/models.py` or `v1/constraints.json`.
