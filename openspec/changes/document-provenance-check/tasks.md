# Tasks

## 1. Consumer page

- [x] 1.1 Write `docs/provenance.md` with the title "Checking a release" and the four sections of
  design.md "Decisions" item 1, in that order. Use `<version>` in the commands, and one option on
  each line of the `gh attestation verify` command. Verify:
  `grep -c 'gh attestation verify' docs/provenance.md` prints a number above 0, and
  `grep -n 'sourceRepositoryDigest' docs/provenance.md` prints a line.
- [x] 1.2 Add the "Release provenance" line to "Documentation" in `README.md` after the
  "Performance" line, and the "Release provenance" row to the table of `docs/README.md` after the
  "Resource limits" row, with the text of design.md "Decisions" item 1. Verify:
  `grep -n 'blob/main/docs/provenance.md' README.md` and `grep -n '(provenance.md)' docs/README.md`
  each print one line.
- [x] 1.3 Verify the commands of the page as written, with `<version>` set to `0.7.0`, in
  `tmp/provenance-check/` (git-ignored through `tmp`): the download command writes
  `oscal_bindings-0.7.0-py3-none-any.whl`, the sdist and `api-docs.zip`, the verify command exits 0
  for each of the three files, the `--format json --jq`
  command prints `refs/tags/v0.7.0` and a commit, and the `gh api` command prints the same commit.
  Then append one byte to a copy of the wheel (`printf 'x' >> copy.whl`) and verify that the
  verify command exits 1 for the copy.

## 2. Tests of SRF-022

- [x] 2.1 Create `tests/test_release_provenance.py` with the license header of the other test
  modules, a module docstring that names #149, and the four tests of design.md "Decisions" item 2.
  Read the files from the repository root (`Path(__file__).resolve().parents[1]`) and the workflows
  with `yaml.safe_load`. Verify: `hatch test tests/test_release_provenance.py` passes with 4 tests.
- [x] 2.2 Add `test_the_run_skips_only_the_cases_for_a_binding_without_yaml` to
  `tests/test_conformance.py` as design.md "Decisions" item 3 states. Verify:
  `hatch test tests/test_conformance.py -- -k test_the_run_skips_only_the_cases_for_a_binding_without_yaml`
  passes with 1 test.
- [x] 2.3 In `tests/support/spec_not_applicable.py`, remove the entries of SRF-022.01, SRF-022.02,
  SRF-022.03 and SRF-022.05, and replace the reason of SRF-022.04 with the text of design.md
  "Decisions" item 4. Verify: `grep -c 'KNOWN GAP:' tests/support/spec_not_applicable.py` prints 0,
  and `hatch test tests/test_spec_coverage.py` passes.
- [x] 2.4 Verify that each new test fails when its rule breaks. Do each change in the working tree,
  run the named test, see it fail, and restore the file:
  1. In `.github/workflows/release.yml`, move the step `Publish package distributions to PyPI`
     above `Verify build provenance`. `test_pypi_gets_only_the_files_that_ci_built_and_signed`
     fails. Restore with `git checkout -- .github/workflows/release.yml`.
  2. In `.github/workflows/build.yml`, change `needs: [tag-check, checks, test]` to
     `needs: [tag-check, checks]`. `test_a_failed_or_cancelled_check_stops_the_release` fails.
     Restore with `git checkout -- .github/workflows/build.yml`.
  3. In `.github/workflows/build.yml`, append ` tests/test_parser.py` to the `run` of the step
     `Test`. `test_ci_runs_every_test_of_the_suite` fails. Restore with
     `git checkout -- .github/workflows/build.yml`.
  4. In `tests/support/corpus_resolver.py`, set `BINDING_OFFERS_YAML = False`.
     `test_the_run_skips_only_the_cases_for_a_binding_without_yaml` fails. Restore with
     `git checkout -- tests/support/corpus_resolver.py`.
  5. In `docs/provenance.md`, change `build.yml` in the `--signer-workflow` value to `other.yml`.
     `test_the_page_gives_the_check_that_release_yml_runs` fails. Change the value back.
  6. In `pyproject.toml`, add ` --ignore tests/test_conformance.py` to the `run` script of
     `[tool.hatch.envs.hatch-test.scripts]`. `test_ci_runs_every_test_of_the_suite` fails.
     Restore with `git checkout -- pyproject.toml`.

  Verify after the six changes:
  `git diff --quiet -- .github/workflows/ tests/support/corpus_resolver.py pyproject.toml` exits 0, and
  `hatch test tests/test_release_provenance.py` passes with 4 tests.

## 3. Traceability record

- [x] 3.1 In `openspec/traceability.json`, change `"SRF-022": "not-implemented"` to
  `"SRF-022": "implemented"`. Verify the archive:
  `shasum -a 256 tests/.corpus_cache/oscal-bindings-specs.tar.gz` prints the value of `pin.sha256`
  of the record. Extract it with
  `rm -rf tmp/specs-archive && mkdir -p tmp/specs-archive && tar -xzf tests/.corpus_cache/oscal-bindings-specs.tar.gz -C tmp/specs-archive`.
  Run
  `node tmp/specs-archive/oscal-bindings-specs-0.13.0+oscal.1.2.3/templates/binding/bin/check-binding.mjs --contract-store tmp/specs-archive/oscal-bindings-specs-0.13.0+oscal.1.2.3 --record openspec/traceability.json --write`.
  Verify that it prints `binding check: ok` and that `grep -n '"badge"' openspec/traceability.json`
  prints `0.13.0+oscal.1.2.3 | 100% implemented | 100% pass`.
- [x] 3.2 In `tests/test_binding_record.py`, change
  `test_record_statuses_and_resolve_profile_citation_match_the_pin_move` as design.md "Decisions"
  item 5 states. Verify: `hatch test tests/test_binding_record.py` passes.

## 4. Lint

- [x] 4.1 Run `hatch run lint`. Verify: it exits 0.
- [ ] 4.2 Run `hatch run release > ./tmp/release.log 2>&1; echo "EXIT: $?"`. Verify: it prints
  `EXIT: 0`, and `tail ./tmp/release.log` shows no failure.
