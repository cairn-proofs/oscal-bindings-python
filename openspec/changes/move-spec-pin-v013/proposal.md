# Proposal

## Why

The spec store published `0.13.0+oscal.1.2.3`. This binding pins `0.12.0+oscal.1.2.3`. [Issue
#135](https://github.com/cairn-proofs/oscal-bindings-python/issues/135) tracks the pin move. The
release is breaking. It adds 7 requirements to the requirement index (189 in place of 182). It
changes the rules of document parsing, the error model, constraint validation, reference resolution
and profile resolution. It adds 26 corpus cases (572 in place of 546), and the new case field
`expected-version-property`. It changes the install script, the pre-commit hook, the binding checker
and the status rule of the traceability record (`not-offered`).

Each follow-up change of the 0.13.0 behavior runs against the 0.13.0 corpus and scenarios. The pin
move therefore comes first. Strict expected failures and `KNOWN GAP` records keep the test suite
green while the binding does not meet a new or changed rule. Each one names the follow-up issue that
fixes it.

## What Changes

1. Check the archive with the release checks of the store README. Then set `SPEC_ARTIFACT_VERSION`
   and `SPEC_ARTIFACT_SHA256` in `scripts/spec_artifact.py` to `0.13.0+oscal.1.2.3` and
   `753f001dc6403294e017cae1d73bf0544cb7346fcd64e32a94968e688b89dfde`. `__oscal_schema_version__`
   stays `1.2.3`, because the OSCAL release does not change.
   ([#135](https://github.com/cairn-proofs/oscal-bindings-python/issues/135))
2. Run `hatch run generate`. The new constraint manifest has 320 entries in place of 319. It gives
   the prefix `#` to the key field of two `index-has-key` entries, and it adds the entry
   `oscal-system-implementation-validation-index`. Commit the regenerated `v1/models.py` and
   `v1/constraints.json`.
3. Run `mise run archive`, edit `pin.sha256` in `openspec/traceability.json`, and run the install
   script of the new archive. The script rewrites `.githooks/pre-commit`, the contract store block
   of `AGENTS.md` and `pin.archive`. It no longer writes `openspec/config.yaml` or
   `openspec/spec-ids.yaml`.
4. Update the text that names `0.12.0`, and the steps of the pin-move procedure in `DEVELOPING.md`
   that the new install script and the new hook make wrong.
5. Read the case field `expected-version-property` in the conformance runner. Eight `parse` cases
   give `null` and five give an object.
6. Run the corpus. Add a strict expected failure for each case that fails, with the URL of the
   follow-up issue that fixes it.
7. Give a status to each new requirement: PRS-025, PRS-026, PRS-027, PRR-051, PRR-052, PRR-053 and
   SRF-022. A new requirement that the binding does not meet gets `not-implemented`. Give
   `not-offered` to REF-012 and SRF-020, and keep `implemented` for YML-002 to YML-010. The 11
   changed requirements that operation entries cite keep `implemented` and keep their citations,
   because an operation entry cites every requirement that defines the operation and the checker
   allows no citation of a requirement that is not `implemented`. This follows option A of Decision
   1 of the issue analysis, which the user chose
   ([comment](https://github.com/cairn-proofs/oscal-bindings-python/issues/135#issuecomment-7923794295)). It does not follow the text of task 7
   of the issue for these requirements. ERR-010, PRR-027, PRR-032, PRR-038 and PRR-041 are known
   overstatements: each has a failing corpus case or a `KNOWN GAP` scenario. The other six (ERR-002,
   PRR-003, PRR-029, PRR-033, PRR-046, REF-009) have no known gap. Expected failures and `KNOWN GAP`
   records show each gap.
8. Cite or record each new scenario, and each scenario that lost its corpus case, for the scenario
   coverage test.
9. Set the `corpus` result of the record from the run, refresh `badge`, and run the binding checker.
10. Update the six pages of `.agents/summary/` that state the 0.12.0 pin, so that no page states a
    wrong pin.

The change does not run `install.sh --openspec` and does not change the `references` entry of
`openspec/config.yaml`, because the option writes a store directory outside this repository.

The public API of the package does not change. The pin move adds no new behavior of the 0.13.0
release. The follow-up issues add it:

1. [#147](https://github.com/cairn-proofs/oscal-bindings-python/issues/147): the declared OSCAL
   version in a parse, the version property of a parse error, and the changed rules of profile
   resolution.
2. [#148](https://github.com/cairn-proofs/oscal-bindings-python/issues/148): the byte order mark
   rule of reference resolution (REF-009.05). The binding already sends JSON bytes with a byte order
   mark to the JSON parse, and this change cites REF-009.05 on a test of that. #148 stays open for
   any remaining difference from the rule.
3. [#149](https://github.com/cairn-proofs/oscal-bindings-python/issues/149): the release provenance
   rule (SRF-022).
4. [#145](https://github.com/cairn-proofs/oscal-bindings-python/issues/145) and
   [#146](https://github.com/cairn-proofs/oscal-bindings-python/issues/146): a built-in resolver
   (REF-012) and the shipped evaluator (SRF-020).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. The contract lives in the spec store. The binding-local requirements PYB-001 to PYB-005 stay
true after the move. The new hook runs `openspec validate` only when the staged files hold
`openspec/spec-ids.yaml`. This binding commits that file, so PYB-002.02 stays true. The change sets
`skip_specs: true`.

## Impact

1. Pin and record: `scripts/spec_artifact.py`, `openspec/traceability.json`, `.githooks/pre-commit`,
   the contract store block of `AGENTS.md`.
2. Generated files: `src/oscal_bindings/v1/models.py`, `src/oscal_bindings/v1/constraints.json`.
3. Tests: `tests/test_conformance.py`, `tests/support/corpus_resolver.py`,
   `tests/support/expected_failures.py`, `tests/support/spec_not_applicable.py`,
   `tests/test_binding_record.py`, `tests/test_spec_artifact_script.py`, `tests/test_jsonpath.py`,
   `tests/test_profile_assembly.py`, `tests/support/spec_scenarios.py`.
4. Documents: `DEVELOPING.md`, the binding notes of `AGENTS.md`, `docs/PERFORMANCE.md` (the count of
   manifest entries), six pages of `.agents/summary/`.
5. Dependencies and public API: no change.
