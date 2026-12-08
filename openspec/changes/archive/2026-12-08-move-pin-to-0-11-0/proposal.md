# Proposal

## Why

The spec store published `0.11.0+oscal.1.2.3`. This binding pins `0.10.0+oscal.1.2.3`.
[Issue #108](https://github.com/cairn-proofs/oscal-bindings-python/issues/108) tracks the pin move.
The release retires and moves requirement identifiers
([#109](https://github.com/cairn-proofs/oscal-bindings-python/issues/109)).
It adds five corpus operations and eight case fields
([#112](https://github.com/cairn-proofs/oscal-bindings-python/issues/112)).
It adds PRS-024, which the binding must meet
([#111](https://github.com/cairn-proofs/oscal-bindings-python/issues/111)).

Each later change of the conformance work runs against the 0.11.0 corpus and the 0.11.0 scenarios.
The pin move therefore comes first.
Strict expected failures keep the test suite green while the capabilities that the release adds are not implemented.
Each such failure names the issue that implements it.

## What Changes

1. Check the archive with the four release checks of the store README.
   Then move `SPEC_ARTIFACT_VERSION` and `SPEC_ARTIFACT_SHA256` in `scripts/spec_artifact.py` to
   `0.11.0+oscal.1.2.3` and `a6daf77513360edb80389f087bc2589fe82486b0e8ef20f901119b404cd7a268`.
   Update `spec-pin.json`, the pin assertions, and each mention of the old pin in the documents.
   ([#108](https://github.com/cairn-proofs/oscal-bindings-python/issues/108))
2. Run `hatch run generate`. The schema and the naming manifest must give the same `models.py`.
   ([#108](https://github.com/cairn-proofs/oscal-bindings-python/issues/108))
3. Follow each retired or moved identifier in tests, scripts, and documents.
   Replace an identifier that has a binding requirement as its target. Drop a citation that has none.
   ([#109](https://github.com/cairn-proofs/oscal-bindings-python/issues/109))
4. Keep `tests/test_spec_coverage.py` meaningful. Record each scenario that a binding gap blocks, with a reason that
   starts with `KNOWN GAP` and names the issue that implements it.
   ([#109](https://github.com/cairn-proofs/oscal-bindings-python/issues/109))
5. Teach the conformance runner the five new operations and the eight new case fields.
   ([#112](https://github.com/cairn-proofs/oscal-bindings-python/issues/112))
   1. A case of an operation that the binding does not offer is a strict expected failure with an issue URL.
   2. The runner skips a case whose `yaml` field is `false`, because the binding offers YAML.
   3. A test checks that the valid corpus uses each key pair of `required-keys.json`.
   4. The runner writes the corpus result (`failed` and `expected`) to the file that `OSCAL_CORPUS_RESULTS` names.
6. Run the corpus case of PRS-024.01 and add a test that cites the scenario.
   ([#111](https://github.com/cairn-proofs/oscal-bindings-python/issues/111))

Out of scope:

1. The template install, the format 2 traceability record, and the deletion of `spec-pin.json`.
   Issue [#103](https://github.com/cairn-proofs/oscal-bindings-python/issues/103) owns them. This change keeps the
   record at format 1.
2. The three new error categories. Issue [#110](https://github.com/cairn-proofs/oscal-bindings-python/issues/110)
   owns them, and the change that resolves references adds them.
3. Reference resolution, profile resolution, remote constraint checks, and constraint evaluation.
   Issues [#113](https://github.com/cairn-proofs/oscal-bindings-python/issues/113),
   [#114](https://github.com/cairn-proofs/oscal-bindings-python/issues/114),
   [#115](https://github.com/cairn-proofs/oscal-bindings-python/issues/115), and
   [#102](https://github.com/cairn-proofs/oscal-bindings-python/issues/102) own them.
4. The record member `corpus` (`cases`, `failed`, and `expected`) and the check that the expected failures equal the
   count of the record. They are scope item 5 and acceptance item 2 of
   [#112](https://github.com/cairn-proofs/oscal-bindings-python/issues/112).
   Issue [#103](https://github.com/cairn-proofs/oscal-bindings-python/issues/103) owns them, because the format 2
   record and its checker come with that issue. This change writes only the results file. The pull request refers to
   #112 and does not close it.
5. The email address rule of [#104](https://github.com/cairn-proofs/oscal-bindings-python/issues/104).
6. A package release.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. The contract lives in the spec store. This change moves the pin, follows identifiers, and updates the test
runner. It adds no binding-local requirement and changes no binding-local requirement, so `.openspec.yaml` sets
`skip_specs: true`.

The change relies on these requirements of the pinned contract:

1. VER-005: the binding pins the spec artifact and checks its hash.
2. VER-007: the binding keeps its own expected conformance failures.
3. PRS-024 and PRS-014: an object without a distinguishing property parses and names no branch.
4. SRF-003 and SRF-004: the record cites requirements that resolve in the requirement index.
5. GEN-001 to GEN-006: the replacements of the retired naming and derivation requirements that the binding cites.

## Impact

1. Pin: `scripts/spec_artifact.py`, `spec-pin.json`, `tests/test_spec_artifact_script.py`.
2. Runner and expected failures: `tests/test_conformance.py`, `tests/conftest.py`, `tests/support/expected_failures.py`,
   a new helper module under `tests/support/`, and the new `tests/test_corpus_runner.py`.
3. Identifiers and scenario coverage: the tests and scripts that cite a retired identifier,
   `tests/support/spec_not_applicable.py`, `tests/test_spec_coverage.py`, and `tests/support/spec_scenarios.py`.
   The last one stops counting a corpus case that the runner skips for its `yaml` field.
4. Parser test: `tests/test_parser.py`.
5. Documents: `AGENTS.md`, `DEVELOPING.md`, `pyproject.toml` (one marker description), and `.agents/summary/`.
6. Dependencies: no change.
7. Generated models: no change. The CI drift check checks this.
8. Public API: no change.
