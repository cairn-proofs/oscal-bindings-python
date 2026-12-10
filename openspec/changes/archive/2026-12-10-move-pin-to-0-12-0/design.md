# Design

## Context

See [proposal.md - Why](proposal.md#why) for the motivation. These facts come from a read-only comparison of the
archives `0.11.0+oscal.1.2.3` and `0.12.0+oscal.1.2.3` and of the repository at the base commit.

1. The archive `0.12.0+oscal.1.2.3` has the sha256 `1121a855...4f38`, the value in the release notes and in
   [issue #128](https://github.com/cairn-proofs/oscal-bindings-python/issues/128).
2. Eleven files differ between the two archives: `VERSION`, `docs/sticker.md`, `openspec/requirements.json`,
   `openspec/spec-ids.yaml`, `openspec/specs/binding-surface/spec.md`, `openspec/traceability.schema.json`, and the five
   files of `templates/binding/`. The schema, the manifest, the corpus and the evaluator are the same files. The
   requirement index gains SRF-021 and loses nothing.
3. `scripts/spec_artifact.py` already builds the release asset URL from `SPEC_ARTIFACT_VERSION`. The cache of
   `tests/.corpus_cache/` holds the extracted tree only. `ensure_pinned_archive` drops the `.tar.gz` bytes after the
   extraction.
4. The record holds `pin.archive` as `vendor/oscal-bindings-specs-0.11.0+oscal.1.2.3.tar.gz`.
   `tests/test_binding_record.py` reads that file for PYB-001 and PYB-002.
5. The new hook reads the file from `OSCAL_SPECS_ARCHIVE` and has no default. No CI job of the repository runs the
   hook.
6. `mise.toml` has no `[env]` and no `[tasks]` section. Hatch and `openspec` come from mise, locally and in CI.
7. `tests/.corpus_cache/` is git-ignored.

## Goals / Non-Goals

**Goals:**

1. The record conforms to the schema of 0.12.0, and the hook and the checker accept the repository.
2. A clone receives the archive file that the hook needs with one command, and with no committed copy.
3. The repository keeps one source of the version and the hash of the pin for the build, the fetch and the tests.

**Non-Goals:**

1. A hook that downloads the archive. The release says the hook does not download.
2. A change to `ensure_pinned_archive` or to the extracted cache.
3. Any CI job that runs the hook.

## Decisions

### D1: Delete `vendor/`, and keep the archive file in the git-ignored cache

The hook needs a file at any path. The repository can keep that file outside git, because `pin.sha256` fixes the
content and the hook verifies it. `vendor/` is therefore a second copy of what the cache and the release already hold.
Each pin move adds 700 KB of binary to git history.

Alternative: keep `vendor/` and set the variable to it. It needs no fetch task. It rejects the release statement that a
binding need not commit the archive, and it keeps the binary in history.

### D2: A stable file name, `tests/.corpus_cache/oscal-bindings-specs.tar.gz`

`mise.toml` sets `OSCAL_SPECS_ARCHIVE` once to this path. A name with the version would need an edit of `mise.toml` in
each pin move. After a pin move, the old file stays at the path until the task runs again. The hook then fails with the
computed and the pinned sha256 values, which is the PYB-002.01 behavior. No other check can pass on a stale file.

### D3: `scripts/fetch_archive.py` reads the URL and the sha256 from `SPEC_ARTIFACT`

The script imports `SPEC_ARTIFACT` from `scripts/spec_artifact.py` and downloads with `http_get`. It compares the sha256
of the bytes with `SPEC_ARTIFACT.sha256`. It writes through a temporary file and `os.replace`. On a mismatch or a
download error, it exits with a non-zero status and does not touch the destination. It takes the download function as a
parameter, as `ensure_spec_artifact` does, so a test needs no network.

The script does not read the record. In a pin move, the record holds the old URL until the install script runs. The
install script needs the new archive file first. The contributor edits `SPEC_ARTIFACT` at the start of the pin move, so
it is the one place that is already right. PYB-001 makes a test compare the record with it.

Alternative: read `pin.archive` and `pin.sha256` from the record. It adds a second reader of the pin.
It also breaks the order of the pin move.

### D4: One hatch script and one mise task

`pyproject.toml` adds the script `fetch-archive = "python scripts/fetch_archive.py"` to
`[tool.hatch.envs.default.scripts]`, which keeps Python execution inside Hatch.
`mise.toml` adds `[tasks.archive]`, which runs `hatch run fetch-archive`. It also adds `[env]` with
`OSCAL_SPECS_ARCHIVE = "{{config_root}}/tests/.corpus_cache/oscal-bindings-specs.tar.gz"`.

Alternative: a mise hook that runs the task on `mise install` or on entry. These hooks are experimental and need shell
activation, so the task stays explicit and the documents tell each contributor to run it.

### D5: Install script and hook come from the 0.12.0 template, with no edit

After the edit of `pin.sha256`, the pin move runs `templates/binding/bin/install.sh` of the new archive. It passes
`--record openspec/traceability.json` and `--hooks-dir .githooks`. Mise sets `OSCAL_SPECS_ARCHIVE`, so the script needs
no `--archive`. The script rewrites `.githooks/pre-commit`, `AGENTS.md` above the section "Binding notes",
`openspec/config.yaml` and `pin.archive`. The contributor adds the entries of this binding to `openspec/config.yaml`
again, as the file header states.

### D6: Tests

1. PYB-001.01, PYB-001.02 and PYB-001.04: one test compares `pin.archive` with `SPEC_ARTIFACT.url`, and `pin.sha256`
   with `SPEC_ARTIFACT_SHA256`.
2. PYB-001.03: a test of `ensure_pinned_archive` with a fake fetch that returns other bytes. The function already
   raises `CorpusError` that names both values. The test cites the scenario.
3. PYB-002.01 and PYB-002.03: the hook test builds a temporary repository and sets `OSCAL_SPECS_ARCHIVE` in the
   environment of the subprocess, or deletes it. It writes its own file of changed bytes, so it needs no copy of the
   archive. PYB-002.02 stays covered by the test that runs the pinned checker on the repository.
4. PYB-005.01 and PYB-005.02: tests of `fetch_archive` with a fake fetch and a temporary destination.
5. PYB-005.03: a test reads `[env]` from `mise.toml`, and runs `git check-ignore` on the path.
6. SRF-021.01 and SRF-021.02: the existing test that checks the record against `traceability.schema.json` cites
   SRF-021.01. A new test checks a copy of the record with `pin.archive = "vendor/specs.tar.gz"` and expects a
   failure, and cites SRF-021.02.

## Risks / Trade-offs

1. [A commit from a shell or an IDE that does not load the mise environment fails the hook] → The hook message names
   `OSCAL_SPECS_ARCHIVE`. `DEVELOPING.md` states the variable and the task.
2. [A new git worktree has its own `tests/.corpus_cache/`] → `DEVELOPING.md` tells the contributor to run
   `mise run archive` in each worktree.
3. [A pin move that skips the task leaves a stale file] → The hook rejects the stale file with both sha256 values.
4. [The fetch needs the network] → The task is one explicit step. The build already needs the network on a cold cache.

## Migration Plan

1. Create the branch, move the pin, run `hatch run generate`, and check that `models.py` and `constraints.json` do not
   change.
2. Run `mise run archive`, edit `pin.sha256` in the record, and run the install script. Add the status of SRF-021 and
   run the install script again, so that `badge` counts it.
3. Delete `vendor/`, then run `hatch test --all` and the pre-commit hook.
4. Check out the tag `v0.12.0+oscal.1.2.3` in the registered clone of the contract store, as the upgrade notes state.
5. Rollback is a revert of the pull request. No data migrates.
