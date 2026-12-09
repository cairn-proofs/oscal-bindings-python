# Design

## Context

See [proposal.md](proposal.md#why) for the motivation. These facts shape the approach:

1. The pinned archive is `0.11.0+oscal.1.2.3`, sha256 `a6daf77513360edb80389f087bc2589fe82486b0e8ef20f901119b404cd7a268`.
   The cache `tests/.corpus_cache/` holds the extracted tree, not the `.tar.gz`. The install script and the hook need
   the `.tar.gz` inside the repository, because the committed record holds a relative `pin.archive`.
2. `templates/binding/bin/install.sh` replaces `openspec/config.yaml` and `AGENTS.md`. It keeps the old `AGENTS.md` text
   under "Binding notes". It keeps an existing `openspec/spec-ids.yaml`. It moves a record of format 1 to format 2 and
   keeps `operations`. It sets `core.hooksPath` when the key is unset.
3. The store ledger uses the prefixes BMB, FAC, PRS, ELV, ERR, MDL, NAM, VER, SER, SRF, GEN, STO, YML, CNS, REF and PRR
   ([SRF-010] of the pinned archive). The ledger of a binding maps one prefix to one capability, so each of the ten
   local capabilities needs its own prefix.
4. `tests/support/spec_scenarios.py` scans `openspec/`, `docs/`, `tests/` and other roots for tokens of the form
   three capital letters, a hyphen, three digits, a dot and two digits. It fails on a token that the pinned archive
   lacks. A local identifier with a three-letter prefix is such a token. It reads each file under `openspec/changes/`
   that is not under `archive/`, so the scenario headings of a delta in an active change are tokens too.
5. `tests/support/spec_not_applicable.py` holds 20 records of the form `KNOWN GAP #103` for SRF-010 and SRF-015 to
   SRF-020. `tests/test_traceability.py` holds one strict expected failure of #103 for the record schema.
6. #108 moved the pin and left the record at format 1. #103 owns the template install and the format 2 record. One pull
   request does each of them once.
7. The conformance runner writes the corpus result file when `OSCAL_CORPUS_RESULTS` names a file. Only the xdist
   controller writes it.

## Goals / Non-Goals

**Goals:**

1. The binding checker, the hook and `openspec validate --all --strict` pass on the result.
2. One source of truth for each fact, with a test that links the two places that must stay equal.

**Non-Goals:**

1. A separate CI step that runs the checker, and a Node.js pin in `mise.toml`. The hook and the tests run the checker.
2. A change of the `pin-move-check.yml` workflow.
3. Any change of the code in `src/`.

## Decisions

1. **The vendored archive is committed at `vendor/oscal-bindings-specs-0.11.0+oscal.1.2.3.tar.gz`.** The implementer
   downloads it from the release URL that `scripts/spec_artifact.py` holds, and checks its sha256 against the pin
   before any other step. Alternative: a path outside the repository. `install.sh` rejects it. The file is about 708 KB.
2. **The implementer runs `install.sh` from the extracted vendored archive, in the repository root, with `--archive` and
   `--sha256`.** The record exists at format 1, so the script moves it to format 2 and keeps `operations`. The record
   path and the hooks directory keep their defaults (`openspec/traceability.json`, `.githooks`).
3. **Hook activation does not change the shared Git config.** The implementer reads `git config --get core.hooksPath`
   before the install and unsets the key again if the script set it. The implementer commits with
   `git -c core.hooksPath=.githooks commit` so that the hook runs. Alternative: let the script set the key. A linked
   worktree shares `.git/config`, so the call changes the main checkout without a decision of the user.
4. **The review of the installed files keeps the binding text.** The implementer diffs the old and the new
   `openspec/config.yaml` and restores the 120-column rule, the STE rule, the list-style rule, the rules on proposals and
   designs, and the binding rules that the template lacks. The `references` entry stays in the form of the template.
   `AGENTS.md` keeps its old text in "Binding notes", and the implementer edits that text only where it names
   `spec-pin.json` or the old pin steps.
5. **One prefix for each capability, none of them a store prefix.** The prefixes are in the table. `next` is the number
   of requirements plus one, counted when the ledger is written.

   | Capability | Prefix |
   |---|---|
   | `binding-conformance-record` (this change) | `PYB` |
   | `constraint-failure-fields` | `CFF` |
   | `constraint-manifest-data` | `CMD` |
   | `datatype-constraints` | `DTC` |
   | `document-type-selection` | `DTS` |
   | `element-resource-limit` | `ERL` |
   | `error-tests` | `ERT` |
   | `failure-locations` | `FLC` |
   | `json-resource-limit` | `JRL` |
   | `parse-error-entries` | `PEE` |
   | `yaml-resource-limit` | `YRL` |

   The ledger entry of `PYB` is written in the archive commit of this change, as the rules of `openspec/config.yaml`
   require. The ten other entries are written with the identifiers, in the commit that edits the main specs.
6. **The identifiers of the ten main specs are a direct edit of the headings.** An OpenSpec delta cannot rename a
   scenario. Each requirement heading gets `<PREFIX>-NNN` in reading order. Each scenario heading gets
   `<PREFIX>-NNN.MM`. No requirement text changes, with the one exception of decision 15. The checker can then report a
   citation of a requirement that the contract store implements, or an order that breaks the citation rule. The
   implementer fixes each report with the smallest edit of text or order that keeps the meaning, and lists each such
   edit in the commit message.
7. **The record statuses follow one rule.** A requirement is `not-implemented` when a corpus case that an
   expected-failure rule selects cites it, or when `tests/support/spec_not_applicable.py` records one of its scenarios
   with a reason that starts with `KNOWN GAP`. Every other requirement of the index is `implemented`. The record cites
   no requirement that is `not-implemented` ([SRF-016] of the archive), so the implementer removes such a citation from
   an `operations` entry. Alternative: mark each requirement `implemented`. The badge would then show a share that the
   corpus run contradicts.
8. **The record gets the corpus result from the runner.** The implementer runs `hatch test --all` with
   `OSCAL_CORPUS_RESULTS=tmp/corpus-results.json`, captured to a log in `tmp/`. The file is then passed to the
   checker with `--write --results`. The count that [PYB-003](specs/binding-conformance-record/spec.md) states is
   compared with the count of strict expected failures in the log. `tmp/` is ignored by Git, so the results file is not
   committed.
9. **Tests replace `tests/test_spec_pin_sticker.py`.** One new module, `tests/test_binding_record.py`, holds:
   1. The sha256 of the vendored file, `pin.sha256` and `SPEC_ARTIFACT_SHA256` are equal. The file `spec-pin.json`
      does not exist (PYB-001, PYB-004).
   2. The first badge of the README has the URL of the sticker for the repository (PYB-004).
   3. The hook, run in a temporary Git repository with a changed copy of the archive and a stub `openspec` on the
      `PATH`, exits non-zero and names both hashes (PYB-002).
   4. The pinned checker, run on the record with `node`, exits with 0.
   5. `corpus.expected` of the record equals the set of case ids that `expected_failures` of
      `tests/support/expected_failures.py` selects over the pinned corpus, without the cases that the runner skips for
      their `yaml` field (PYB-003). The test needs no corpus run. Task 4.2 adds it, because `corpus` exists only after
      the run of task 4.1.
   Tests 9.3 and 9.4 skip, with a reason, when `node` is not on the `PATH` or is older than 22, and fail instead of
   skip when the environment variable `CI` is set. The test names, not the `spec` marker, name the PYB scenarios.
10. **The scenario scan skips the identifiers of the binding and the deltas of an active change.**
    `tests/support/spec_scenarios.py` reads the prefixes of `openspec/spec-ids.yaml` and ignores a token with one of
    them. It also ignores each file under `openspec/changes/*/specs/`, because a new prefix enters the ledger only in
    the archive commit, and the checker fails on an earlier ledger entry (`[missing-id]` for an id with no heading in a
    main spec). The scan still reads the other files of an active change, so the text of this design holds no example
    token of the scanned form. Without this rule the scan reports each new heading as a citation that the archive
    lacks. Alternatives: skip `openspec/changes/` whole, which leaves a stale citation in an active change unchecked;
    choose prefixes of two or four letters, which depends on a pattern detail.
11. **The `KNOWN GAP #103` records get a citing test or a final reason.** The implementer removes the text
    `KNOWN GAP #103` from each of the 20 records. Task 1.2 removes `RECORD_ISSUE` and the strict expected failure of
    `test_record_conforms_to_store_schema`, because the installed record passes that test as soon as the script has
    run, and a strict expected failure that passes fails the run. For each scenario of SRF-010 and SRF-015 to SRF-020, the rule is:
    1. A scenario that the record of this repository shows by passing the checker, and that the test of decision 9.4
       would fail on if the rule broke, gets a `spec` citation in that test. Candidates are SRF-010.02, SRF-016.01,
       SRF-016.03, SRF-017.01, SRF-018.01 and SRF-019.01 to SRF-019.03.
    2. A scenario whose subject is a record that the checker rejects, such as SRF-015.01, keeps a record in
       `spec_not_applicable.py`. The reason is: the store checker implements the rule, and this binding runs that
       checker without a change.
    3. A scenario about the evaluator (SRF-020) keeps a record, because this change adds no `evaluator` member. The
       reason names the rule that the binding does not use.
    This is a judgment per scenario. The implementer lists the result for each of the 20 in the commit message.
12. **The README sticker is the URL of `docs/sticker.md`, with `cairn-proofs/oscal-bindings-python` as owner and
    repository, and `main` as branch.** It replaces the first badge in the existing centered badge row, and the
    other badges stay.
13. **`pyproject.toml` drops `spec-pin.json` from `only-include`.** The sdist does not need `vendor/`, because the
    tests fetch the artifact from the cache. Alternative: include `vendor/` and `openspec/traceability.json`. The sdist
    test of the pin would then run offline, but the sdist gets larger and no rule asks for it.
14. **`DEVELOPING.md` "Moving the pin" step 6 becomes:** replace `pin.archive` and `pin.sha256` in the record, run the
    install script from the new archive, and run the checker with `--write`. `AGENTS.md` and `DEVELOPING.md` say that
    `scripts/spec_artifact.py` and the record each hold the sha256, and that a test compares them.

15. **The first requirement of `error-tests` is split in two.** It holds eight categories in 802 characters. The limit
    of `openspec validate --all --strict` is 500, and the pre-commit hook runs that command, so the hook fails on the
    existing text. The requirement keeps the categories parse error, document-type mismatch, unknown element type and
    access error. A new requirement, the fifth of `error-tests`, takes not-found, read error, builder error and limit
    exceeded. The wording of each category stays. The three scenarios about the second group cannot be renamed or
    removed in place, so the new requirement holds them with new identifiers, and the ledger retires the old three
    with `replaced_by`. `next` of the prefix becomes 6. No test, corpus case, record entry or document cites these
    scenarios, so no citation changes. The library behavior does not change. Alternatives: a data file that holds the
    list, which adds a file and a test for a limit of the validator; a hook that skips the validation, which AGENTS.md
    forbids.
## Risks / Trade-offs

1. [The checker reports failures on the ten existing specs that this design cannot predict] → Decision 6 lets the
   implementer fix each report with the smallest edit. A report that needs a change of meaning goes to the user.
2. [Two copies of the sha256: `scripts/spec_artifact.py` and the record] → The test of decision 9.1 fails when they
   differ. Making the record the only pin needs changes to generation and to the tests, which is out of scope.
3. [The Node.js of CI is unpinned] → `mise.toml` pins no `node`. CI installs the `openspec` npm tool through
   `jdx/mise-action` on `ubuntu-latest`, so `node` is on the `PATH` there, and the checker tests run in CI. They fail
   when that Node.js is older than 22. If that happens, the user decides on a `node` pin in `mise.toml`, which reverses
   Non-Goal 1. The hook also runs the checker on each commit of a contributor with the hook on.
4. [A hook that is off] → `core.hooksPath` is not set for a contributor. `AGENTS.md` and `DEVELOPING.md` state the one
   command that turns it on.
5. [A prefix of the binding can become a store prefix in a later release] → The checker fails on a pin move, and the
   implementer renames the prefix in the ledger and the specs in that change.
6. [The statuses of decision 7 drift from the code when a later change implements a requirement] → Each such change
   flips its statuses and refreshes `badge`, as the install script prints at its end.

## Migration Plan

1. Do the work on the branch that the caller names. Commit in the groups of the task list.
2. To roll back, revert the commits. `core.hooksPath` is unchanged, so no Git config needs a reset.
