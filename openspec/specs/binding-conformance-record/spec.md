# binding-conformance-record Specification
## Purpose

Defines how this binding keeps its traceability record, its copy of the pinned spec artifact, its pre-commit hook and
its README sticker. A reader can then trust the version and the conformance share that the README shows.

## Requirements

### Requirement: PYB-001 The pin of the record names the archive that the build uses

`pin.archive` of the traceability record SHALL name a file in the repository. The sha256 of that file SHALL equal
`pin.sha256`. `pin.sha256` SHALL equal the sha256 that generation and the tests use to fetch the spec artifact.

#### Scenario: PYB-001.01 The record and the build agree

- **WHEN** the file that `pin.archive` names has the sha256 `pin.sha256`, and the build pin has the same sha256
- **THEN** the binding meets this rule

#### Scenario: PYB-001.02 The record and the build differ

- **WHEN** `pin.sha256` differs from the sha256 that the build pin holds
- **THEN** a test of the binding fails

#### Scenario: PYB-001.03 The archive file differs from the pin

- **WHEN** the file that `pin.archive` names has a sha256 other than `pin.sha256`
- **THEN** a test of the binding fails

### Requirement: PYB-002 The pre-commit hook rejects an archive that differs from the pin

Before it checks a staged file, the pre-commit hook SHALL compute the sha256 of the archive that `pin.archive` names. If
the sha256 differs from `pin.sha256`, the hook SHALL reject the commit and SHALL run no other check.

#### Scenario: PYB-002.01 The archive differs from the pin

- **WHEN** a commit is made while the archive has a sha256 other than `pin.sha256`
- **THEN** the hook exits with a non-zero status and names the computed sha256 and the pinned sha256

#### Scenario: PYB-002.02 The archive matches the pin

- **WHEN** a commit is made while the archive has the sha256 `pin.sha256`
- **THEN** the hook runs the binding checker and `openspec validate --all --strict` on the staged files

### Requirement: PYB-003 The corpus result counts the expected failures of the run

`corpus.expected` SHALL list the cases that the binding fails as strict expected failures in the corpus run that wrote
it. The count of these identifiers SHALL equal the count of strict expected failures of that run. `corpus.failed` SHALL
list each other case that the run fails.

#### Scenario: PYB-003.01 Counts agree

- **WHEN** a corpus run ends with 3 strict expected failures, and `corpus.expected` holds 3 identifiers
- **THEN** the binding meets this rule

#### Scenario: PYB-003.02 Counts differ

- **WHEN** a corpus run ends with 3 strict expected failures, and `corpus.expected` holds 2 identifiers
- **THEN** the record is not valid for this binding

### Requirement: PYB-004 The README shows the one badge of the sticker

The README SHALL show the badge of `docs/sticker.md` of the pinned spec artifact. The badge SHALL read `badge` from
`openspec/traceability.json` on the default branch. The repository SHALL hold no other file that states the pinned
version for the badge.

#### Scenario: PYB-004.01 The sticker is the first badge

- **WHEN** a reader opens the README
- **THEN** its first badge reads `$.badge` of `openspec/traceability.json`, and no badge reads `spec-pin.json`

#### Scenario: PYB-004.02 No second pin file

- **WHEN** the repository is checked
- **THEN** no file `spec-pin.json` exists
