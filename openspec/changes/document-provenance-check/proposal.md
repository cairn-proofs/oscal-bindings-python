# Proposal

## Why

[#149](https://github.com/cairn-proofs/oscal-bindings-python/issues/149) asks the binding to meet
SRF-022 of the pinned spec artifact `0.13.0+oscal.1.2.3`. SRF-022 is new in that artifact. A
binding publishes an artifact only from its own release pipeline. It publishes only after a
conformance run of the pinned corpus on the tagged commit. That run must run each case that applies,
and it must have only expected failures.
Each artifact has a signature or a provenance statement, and the binding documents how a consumer
checks it. No corpus case covers SRF-022.01 to SRF-022.05.

The release pipeline already does most of this:

1. In `.github/workflows/build.yml`, the job `build` needs `tag-check`, `checks` and `test`, and
   fails when one of them failed or was cancelled. The job `attest` needs `build` and signs the
   wheel, the sdist and `api-docs.zip` with `actions/attest-build-provenance`. The job
   `draft-release` needs `build` and `attest`.
2. In `.github/workflows/release.yml`, the job `pypi-publish` downloads the wheel and the sdist from
   the GitHub release, runs `gh attestation verify` on each file, and then uploads them with trusted
   publishing (`pypa/gh-action-pypi-publish`, `attestations: true`). The job `pages-deploy` runs the
   same check on `api-docs.zip`.
3. `DEVELOPING.md` "Releasing" describes the pipeline for a maintainer. `README.md` and `docs/` hold
   no text that tells a consumer how to check an artifact.

The binding gap is the consumer documentation. `openspec/traceability.json` gives SRF-022 the
status `not-implemented`, and `tests/support/spec_not_applicable.py` holds a `KNOWN GAP` entry for
each of SRF-022.01 to SRF-022.05.

## What Changes

1. A new page `docs/provenance.md` tells a consumer how to check a wheel, an sdist and
   `api-docs.zip`. It gives the `gh attestation verify` command with the repository and the signer
   workflow that `release.yml` uses, and the command that prints the repository, the tag and the
   commit of the attestation. `README.md` and the index `docs/README.md` link to the page.
2. New tests cite SRF-022.01, SRF-022.02, SRF-022.03 and SRF-022.05. They read the two workflow
   files, the pytest options, the corpus parametrization of `tests/test_conformance.py` and the new
   page. SRF-022.04 gets a reason in `tests/support/spec_not_applicable.py`. The five `KNOWN GAP`
   entries go.
3. `openspec/traceability.json` gives SRF-022 the status `implemented`. The binding checker of the
   pinned archive writes the new `badge` with `--write`. `tests/test_binding_record.py` expects the
   new status and the new counts.
4. The release pipeline does not change. A run of `tests/test_conformance.py` skipped 5 items, each
   with the reason "the case applies to a binding with yaml False". The pinned corpus holds 5 cases
   with `"yaml": false`, and this binding offers YAML. Thus the run skips no case that applies.

The public API does not change.

Recorded decisions:

1. The change name is `document-provenance-check`, not `document-release-provenance-check` as the
   issue body states. Source: the workflow that started this change names the change.
2. The pipeline does not change. Source: open point 1 of #149 limits a pipeline change to a skipped
   case that applies, and the check of item 4 of "What Changes" found none.
3. SRF-022.04 gets a reason and no test. Source: work item 3 of #149 gives a reason to each scenario
   that a test cannot show. The condition of SRF-022.04 is a registry without signature support.
   PyPI accepts the attestations that `release.yml` uploads, so the condition does not occur.
4. `docs/README.md` also lists the new page. Source: that index lists each user guide page of
   `docs/`.
5. Task 4.2 runs `hatch run release` from work item 4 of #149. Source: the repository rule that
   the full gate runs before the last commit on a branch.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. SRF-022 is a requirement of the contract store. This change adds documentation, tests and a
status for it. It adds no binding-local requirement and changes no binding-local requirement. The
change sets `skip_specs: true`.

## Impact

1. New: `docs/provenance.md`, `tests/test_release_provenance.py`.
2. Changed: `README.md`, `docs/README.md`, `tests/test_conformance.py`,
   `tests/support/spec_not_applicable.py`, `tests/test_binding_record.py`,
   `openspec/traceability.json`.
3. No change to `src/`, `.github/workflows/` or a dependency. `pyyaml` is already a test dependency
   of the `hatch-test` env.
