# Design

## Context

See proposal.md, "Why", for the motivation.

1. `.github/workflows/build.yml` holds these jobs and edges:
   1. `checks` and `test` have no `if`, so they run on each trigger. `test` runs one job for each
      Python of its matrix. Its step `Test` runs `hatch test $COVER --python "$PYTHON"`, with no
      path and no selection option. The job has no `continue-on-error`.
   2. `build` has `needs: [tag-check, checks, test]` and `if: ${{ !cancelled() }}`. Its first step
      `Require upstream jobs` exits 1 when `needs.*.result` holds `failure` or `cancelled`.
   3. `attest` has `needs: build` and `if: startsWith(github.ref, 'refs/tags/v')`. This `if` holds
      no status function, so GitHub also applies `success()`. Its step `Attest build provenance`
      signs the `subject-path` lines `dist/*.whl`, `dist/*.tar.gz` and `dist/api-docs.zip`.
   4. `draft-release` has `needs: [build, attest]` and the same `if` as `attest`. It attaches the
      files of `dist/` to a draft GitHub release.
2. `.github/workflows/release.yml`, job `pypi-publish`, has the steps `Download release assets`,
   `Verify assets match the tag`, `Verify build provenance` and
   `Publish package distributions to PyPI`, in this order. No step builds a package. The step
   `Verify build provenance` runs `gh attestation verify` with
   `--repo cairn-proofs/oscal-bindings-python`,
   `--signer-workflow cairn-proofs/oscal-bindings-python/.github/workflows/build.yml`,
   `--source-ref "refs/tags/$TAG"` and `--source-digest "$digest"`. The job `pages-deploy` has a
   step of the same name with the same four options for `api-docs.zip`.
3. A local run of these commands on the release `v0.7.0` gave these results:
   1. `gh attestation verify oscal_bindings-0.7.0-py3-none-any.whl` with the `--repo`,
      `--signer-workflow` and `--source-ref refs/tags/v0.7.0` options exited 0.
   2. The same command with
      `--format json --jq '.[0].verificationResult.signature.certificate | {sourceRepositoryURI, sourceRepositoryRef, sourceRepositoryDigest}'`
      printed `https://github.com/cairn-proofs/oscal-bindings-python`, `refs/tags/v0.7.0` and
      `c5398b559059bc3d779f3b1c04c9b62f66a2945f`.
      `gh api repos/cairn-proofs/oscal-bindings-python/commits/v0.7.0 --jq .sha` printed the same
      commit.
   3. The same verify command on a copy of the wheel with one byte added exited 1. The API found no
      attestation for the digest of the copy.
4. `tests/test_conformance.py` parametrizes `case`, `yaml_case` and `detail_case` in
   `pytest_generate_tests` with `_load_cases`. `_load_cases` adds `pytest.mark.skip` to a case only
   when `yaml_mismatch(case)` (`tests/support/corpus_resolver.py`) is true. `BINDING_OFFERS_YAML`
   is `True`. A run of `hatch test -py 3.14 tests/test_conformance.py -- -rs` gave
   `891 passed, 5 skipped`. Each skip had the reason
   "the case applies to a binding with yaml False". The pinned `cases.json` holds 5 cases with
   `"yaml": false`. The corpus README states that a runner skips a case whose `yaml` field does not
   match the binding.
5. `[tool.pytest.ini_options] addopts` in `pyproject.toml` is `["--durations=5", "--color=yes"]`.
   No option selects or deselects a test.
6. `tests/test_spec_coverage.py` fails when a scenario of the pin has no `@pytest.mark.spec`
   citation, no corpus citation and no entry in `NOT_APPLICABLE`, or when a scenario has both a
   citation and an entry. The test environment `hatch-test` has `pyyaml`.
7. `tests/test_binding_record.py::test_record_statuses_and_resolve_profile_citation_match_the_pin_move`
   asserts 189 statuses, the counter `implemented: 186`, `not-implemented: 1`, `not-offered: 2`,
   and `"SRF-022": "not-implemented"`. The record badge is
   `0.13.0+oscal.1.2.3 | 99% implemented | 100% pass`. The checker computes the implemented share
   as `Math.floor(implemented * 100 / statuses)` over the statuses that are not `not-offered`.

## Goals / Non-Goals

**Goals:**

1. A consumer page that a consumer can follow with the GitHub CLI only.
2. One test for each of SRF-022.01, SRF-022.02, SRF-022.03 and SRF-022.05 that fails when the
   pipeline or the page stops meeting the scenario.

**Non-Goals:**

1. A check of PyPI project settings, such as a maintainer API token. A test of this repository
   cannot read them.
2. A second verification mechanism, such as the PEP 740 attestations on PyPI. The issue names the
   `gh attestation verify` command.

## Decisions

1. **One page `docs/provenance.md`, titled "Checking a release".** It holds these sections, in
   this order:
   1. What CI signs: the wheel and the sdist on PyPI and on the GitHub release, and `api-docs.zip`
      on the GitHub release. The `attest` job of `build.yml` signs them on the tag run, after the
      `checks` job and each `test` job passed. The test jobs run the conformance corpus of the
      pinned spec artifact. A file from PyPI has the same bytes as the release asset, so the same
      command checks it.
   2. What you need: the GitHub CLI `gh`, signed in with `gh auth login`.
   3. Check a file: a `bash` block with
      `gh release download v<version> --repo cairn-proofs/oscal-bindings-python --pattern '*.whl' --pattern '*.tar.gz' --pattern 'api-docs.zip'`
      and then
      `gh attestation verify <file> --repo cairn-proofs/oscal-bindings-python --signer-workflow cairn-proofs/oscal-bindings-python/.github/workflows/build.yml --source-ref refs/tags/v<version>`,
      with one option on each line. The text states that the verify command applies to each
      downloaded file, one file for each run. The text states that exit code 0 means that `build.yml` of
      this repository signed this exact file on the tag `v<version>`, and that a file with one
      changed byte fails, because no attestation exists for its digest.
   4. Read the repository, the tag and the commit: the same command with the `--format json --jq`
      expression of item 3.2 of "Context", and
      `gh api repos/cairn-proofs/oscal-bindings-python/commits/v<version> --jq .sha` to compare
      the commit with the tag.

   `README.md` "Documentation" gets the line
   `- [Release provenance](https://github.com/cairn-proofs/oscal-bindings-python/blob/main/docs/provenance.md): check that a wheel, an sdist, or `api-docs.zip` came from CI`
   after the "Performance" line. `docs/README.md` gets the table row
   `| [Release provenance](provenance.md) | Check the signature of a wheel, an sdist, or `api-docs.zip` |`
   after the "Resource limits" row. Each link has the form of the other links of its file.

   Alternative: a section in `docs/installation.md`. The issue asks for a page in `docs/` that
   `README.md` links. A page of its own gives the link one target.

2. **A new test module `tests/test_release_provenance.py` reads the workflows with
   `yaml.safe_load`.** A test of a workflow reads its job graph and its step lists, not the text,
   so a comment change does not fail it. The module holds:
   1. `test_pypi_gets_only_the_files_that_ci_built_and_signed`, cited with
      `@pytest.mark.spec("SRF-022.01")`. It asserts that the step names of `pypi-publish` are the
      four names of item 2 of "Context", in that order, and that its job holds `id-token: write`
      and `environment.name` `pypi`. It asserts that each `Verify build provenance` step of
      `release.yml` runs `gh attestation verify` with the four options of item 2 of "Context". It
      asserts that the `subject-path` lines of `Attest build provenance` are the three lines of
      item 1.3 of "Context".
   2. `test_a_failed_or_cancelled_check_stops_the_release`, cited with
      `@pytest.mark.spec("SRF-022.02")`. It asserts the `needs` of `build`, `attest` and
      `draft-release` of item 1 of "Context". It asserts that `checks` and `test` have no `if` and
      no `continue-on-error`. It asserts that the `run` of `Require upstream jobs` holds
      `*" failure "*|*" cancelled "*)` and `exit 1`. It asserts that the `if` of `attest` and of
      `draft-release` holds none of `always()`, `failure()` and `cancelled()`.
   3. `test_ci_runs_every_test_of_the_suite`, cited with `@pytest.mark.spec("SRF-022.05")`. It
      asserts that the `run` of the step `Test` of the job `test` is exactly
      `hatch test $COVER --python "$PYTHON"`, that `build.yml` does not hold `HATCH_TEST_ARGS`, that
      no `env` of the workflow, of the job `test` or of the step `Test` defines `HATCH_TEST_ARGS`,
      and that no entry of `addopts` in `pyproject.toml` starts with `-k`, `-m`, `--deselect` or
      `--ignore`. It also reads `pyproject.toml` and asserts that
      `tool.hatch.envs.hatch-test.scripts.run` is `pytest{env:HATCH_TEST_ARGS:} {args}` and that
      `tool.hatch.envs.hatch-test.scripts.run-cov` is
      `coverage run -m pytest{env:HATCH_TEST_ARGS:} {args}`. These two scripts are the command
      line that `hatch test` runs, so a selection option in them would hide the corpus run.
   4. `test_the_page_gives_the_check_that_release_yml_runs`, cited with
      `@pytest.mark.spec("SRF-022.03")`. It reads the `--repo` and the `--signer-workflow` values
      of the `Verify build provenance` steps of `release.yml`. It asserts that a fenced code block
      of `docs/provenance.md` holds `gh attestation verify` with the same two values and with
      `--source-ref refs/tags/v`. It asserts that a fenced code block holds `gh release download`
      with the three patterns `'*.whl'`, `'*.tar.gz'` and `'api-docs.zip'`. It asserts that the page holds `sourceRepositoryDigest`, and that
      `README.md` and `docs/README.md` link to the page with the targets of Decision 1.

   The exact `run` text of item 3 is deliberate. A new argument can select a subset of the tests.
   Thus each change of the command fails the test, and the author updates the test in the same
   change.

   Alternative: tests in `tests/test_lint_config.py`. That module tests the lint configuration. A
   module for the release rules keeps one rule in one module.

3. **A test of the corpus parametrization in `tests/test_conformance.py`.**
   `test_the_run_skips_only_the_cases_for_a_binding_without_yaml`, cited with
   `@pytest.mark.spec("SRF-022.05")`, reads `cases.json` of `corpus_root()`. It asserts that the ids
   of `_load_cases()` equal the case ids, in order. It asserts that the ids with a `skip` mark equal
   the ids of the cases with `"yaml": false`. It asserts that the skipped ids of `_load_cases("yaml-")`
   and of `_load_cases(detail=True)` are a subset of that set. The test computes the set from the
   corpus and holds no count, so a pin move does not change it. It names `"yaml": false`, not
   `yaml_mismatch`, so it also fails when `BINDING_OFFERS_YAML` becomes `False` while the binding
   offers YAML.

4. **SRF-022.04 keeps an entry with a reason.** The new text: "Does not apply: PyPI, the registry
   of this binding, supports signatures. release.yml uploads the PEP 740 attestations with
   attestations: true, and build.yml signs each artifact with actions/attest-build-provenance." The
   entries of SRF-022.01, SRF-022.02, SRF-022.03 and SRF-022.05 go. Source: work item 3 of #149.

5. **The record and its test.** `openspec/traceability.json` gets `"SRF-022": "implemented"`. The
   binding checker of the pinned archive runs with `--write` and writes the badge
   `0.13.0+oscal.1.2.3 | 100% implemented | 100% pass`, because 187 of 187 offered statuses are
   `implemented`. In `tests/test_binding_record.py`, the test of item 7 of "Context" asserts the
   counter `implemented: 187`, `not-offered: 2`, and `"SRF-022": "implemented"`. It keeps its name
   and the 189 statuses.

## Error handling

The change adds no runtime path. The new tests have these failure conditions:

1. A workflow file or `docs/provenance.md` is missing: `read_text` raises `FileNotFoundError`, and
   pytest reports an error.
2. A workflow file is not valid YAML: `yaml.safe_load` raises `yaml.YAMLError`, and pytest reports
   an error.
3. A job, a step or an option of "Context" is missing or changed: an assertion fails with the name
   of the job or the step in its message.
4. The corpus cache is missing: `corpus_root()` fetches the pinned artifact, as the other tests of
   `tests/test_conformance.py` do. A fetch failure fails the run.

## Testability

All new tests are unit tests that run offline. They read files of the repository and the pinned
corpus. No test calls `gh` or the network, because the CI test jobs have no release to check. The
local run of item 3 of "Context" is the proof that the documented commands work.
`tests/test_spec_coverage.py` checks the citations and the entries of `NOT_APPLICABLE`.

## Risks / Trade-offs

1. [GitHub changes the JSON output of `gh attestation verify`] → The `--jq` expression of the page
   stops printing the commit. The verify step itself still works. A consumer report or a check at
   the next release finds it.
2. [A maintainer uploads a package to PyPI with an API token] → The tests cannot see it. The
   pipeline gives no such token, and "Releasing" in `DEVELOPING.md` names trusted publishing as the
   upload path.
3. [A workflow change renames a step] → The tests of Decision 2 fail. The author updates the
   tests in the same change, so the test names the new step.
