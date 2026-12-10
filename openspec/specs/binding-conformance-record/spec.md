# binding-conformance-record Specification
## Purpose

Defines how this binding keeps its traceability record, its copy of the pinned spec artifact, its pre-commit hook and
its README sticker. A reader can then trust the version and the conformance share that the README shows.

## Requirements

### Requirement: PYB-001 The pin of the record names the archive that the build uses

`pin.archive` of the traceability record SHALL equal the URL from which generation and the tests fetch the spec
artifact. `pin.sha256` SHALL equal the sha256 that generation and the tests use to check the spec artifact.

#### Scenario: PYB-001.01 The record and the build agree

- **WHEN** `pin.archive` equals the URL of the build pin, and `pin.sha256` equals the sha256 of the build pin
- **THEN** the binding meets this rule

#### Scenario: PYB-001.02 The record and the build differ

- **WHEN** `pin.sha256` differs from the sha256 that the build pin holds
- **THEN** a test of the binding fails

#### Scenario: PYB-001.03 The archive file differs from the pin

- **WHEN** the file that the build downloads from the URL of the pin has a sha256 other than `pin.sha256`
- **THEN** generation and the tests reject the file and name both sha256 values

#### Scenario: PYB-001.04 The record URL differs from the build

- **WHEN** `pin.archive` differs from the URL of the build pin
- **THEN** a test of the binding fails

### Requirement: PYB-002 The pre-commit hook rejects an archive that differs from the pin

Before it checks a staged file, the pre-commit hook SHALL compute the sha256 of the archive file that the environment
variable `OSCAL_SPECS_ARCHIVE` names. The hook SHALL reject the commit and SHALL run no other check in each of these
cases. The variable is not set. It names no file. The file has a sha256 other than `pin.sha256`.

#### Scenario: PYB-002.01 The archive differs from the pin

- **WHEN** a contributor commits while the file that `OSCAL_SPECS_ARCHIVE` names has a sha256 other than `pin.sha256`
- **THEN** the hook exits with a non-zero status and names the computed sha256 and the pinned sha256

#### Scenario: PYB-002.02 The archive matches the pin

- **WHEN** a contributor commits while the file that `OSCAL_SPECS_ARCHIVE` names has the sha256 `pin.sha256`
- **THEN** the hook runs the binding checker and `openspec validate --all --strict` on the staged files

#### Scenario: PYB-002.03 The variable is not set

- **WHEN** a contributor commits while `OSCAL_SPECS_ARCHIVE` is not set
- **THEN** the hook exits with a non-zero status, names `OSCAL_SPECS_ARCHIVE`, and runs no other check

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

### Requirement: PYB-005 The repository writes the pinned archive to the path of the hook

The repository SHALL set `OSCAL_SPECS_ARCHIVE` by default to a path that git ignores. It SHALL provide a task that
downloads the pinned archive from the URL of the pin. The task SHALL write the download to that path only when its
sha256 equals `pin.sha256`.

#### Scenario: PYB-005.01 A clone with no archive file

- **WHEN** the task runs, and no file exists at the default path, and the download has the sha256 `pin.sha256`
- **THEN** the file at the default path has the sha256 `pin.sha256`

#### Scenario: PYB-005.02 The download differs from the pin

- **WHEN** the task runs, and the download has a sha256 other than `pin.sha256`
- **THEN** the task exits with a non-zero status, names both sha256 values, and leaves the default path unchanged

#### Scenario: PYB-005.03 Git ignores the default path

- **WHEN** a reader takes the default value of `OSCAL_SPECS_ARCHIVE` from the repository
- **THEN** the path is inside the repository, and `git check-ignore` reports it as ignored
