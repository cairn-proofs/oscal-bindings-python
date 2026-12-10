# Proposal

## Why

The spec store published `0.12.0+oscal.1.2.3`. This binding pins `0.11.0+oscal.1.2.3`.
[Issue #128](https://github.com/cairn-proofs/oscal-bindings-python/issues/128) tracks the pin move.

The release does not change the OSCAL schema, the naming manifest, the corpus or the evaluator. It changes how a binding
records and uses its pinned archive:

1. `pin.archive` in the traceability record is an `https` URL of the release asset. A file path is not valid.
2. The pre-commit hook reads the archive file from the environment variable `OSCAL_SPECS_ARCHIVE`. The hook has no
   default path and fails when the variable is not set.
3. The install script verifies the archive file by `pin.sha256` and writes `pin.archive`.

This binding now commits the archive in `vendor/`, and `pin.archive` names that file. Both facts conflict with the
release. The two binding-local requirements PYB-001 and PYB-002 state them.

## What Changes

1. Move `SPEC_ARTIFACT_VERSION` and `SPEC_ARTIFACT_SHA256` in `scripts/spec_artifact.py` to `0.12.0+oscal.1.2.3` and
   `1121a8555f14edf57bf565aff01e0d8e172b6578ec15c57c9bc20d515fca4f38`. Update the pin assertions and each mention of
   the old pin in the documents.
2. Run the install script of the new archive. It rewrites `.githooks/pre-commit`, the template part of `AGENTS.md`,
   `openspec/config.yaml` and `pin.archive`. Add a status for SRF-021 to the record, and refresh `badge`.
3. Delete `vendor/`. A new script, `scripts/fetch_archive.py`, downloads the pinned archive, checks its sha256, and
   writes it to `tests/.corpus_cache/oscal-bindings-specs.tar.gz`. A mise task, `archive`, runs the script. `mise.toml`
   sets `OSCAL_SPECS_ARCHIVE` to that path.
4. Change PYB-001 and PYB-002, and add PYB-005, in the capability `binding-conformance-record`. Change the tests of
   these requirements to match.
5. Cite or record the two new scenarios SRF-021.01 and SRF-021.02 in the scenario coverage of the tests.
6. Update the pin-move steps in `DEVELOPING.md`, the `vendor/` entries in `AGENTS.md`, and `.agents/summary/`.

7. Move `PERFORMANCE.md` from the repository root to `docs/PERFORMANCE.md`, and update each reference to it. This item
   has no link to the pin move. The file does not belong in the project root.

**BREAKING** for contributors: each clone and each worktree runs `mise run archive` once, and each commit needs
`OSCAL_SPECS_ARCHIVE` in its environment. The public API of the package does not change.

Out of scope:

1. Any change to `models.py` or `constraints.json`. The CI drift check shows that none occurs.
2. A package release.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `binding-conformance-record`: PYB-001 and PYB-002 name the URL and the environment variable instead of a file in the
  repository. PYB-005 adds the fetch of the archive file.

## Impact

1. Pin and record: `scripts/spec_artifact.py`, `openspec/traceability.json`, `openspec/config.yaml`, `AGENTS.md`,
   `.githooks/pre-commit`.
2. Archive file: the change deletes `vendor/`. It adds `scripts/fetch_archive.py`, a script entry in
   `pyproject.toml`, and `mise.toml`.
3. Tests: `tests/test_binding_record.py`, `tests/test_spec_artifact_script.py`, a new test of the fetch script, and
   `tests/support/spec_not_applicable.py` or new citations for SRF-021.
4. Documents: `DEVELOPING.md`, `AGENTS.md` (binding notes), `.agents/summary/`. The move of `PERFORMANCE.md` also
   touches `README.md`, four pages of `docs/`, one docstring in `yaml_io.py`, `pyproject.toml` and
   `tests/support/spec_scenarios.py`.
5. Dependencies and generated models: no change.
6. Public API: no change.
