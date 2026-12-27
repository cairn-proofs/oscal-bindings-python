## ADDED Requirements

### Requirement: PEE-003 The entry of a declared version of another major version

The entry for a declared version of another major version ([PRS-026]) SHALL have these values:

1. `type` is `oscal_version_major`.
2. `input` is the declared version.
3. `msg` names the declared version and the active release.

The entry SHALL be in each parse error that the version causes, also with other schema faults. When an entry of another type has the `location` of the declared version, that
entry is the one entry of the fault ([PRS-021] item 1).

#### Scenario: PEE-003.01 A valid catalog of another major version

- **WHEN** the caller parses a catalog that is valid, except that its `oscal-version` is `2.0.0`
- **THEN** the parse error has one entry, its `type` is `oscal_version_major`, its `location` is
  `$['catalog']['metadata']['oscal-version']`, and its `input` is `2.0.0`

#### Scenario: PEE-003.02 A catalog with one more schema fault

- **WHEN** the caller parses a catalog whose `oscal-version` is `2.0.0` and whose `metadata` has no
  `title`
- **THEN** the parse error has a `missing` entry at `$['catalog']['metadata']` and an
  `oscal_version_major` entry at `$['catalog']['metadata']['oscal-version']`

#### Scenario: PEE-003.03 A declared version that also fails the schema pattern

- **WHEN** the caller parses a catalog whose `oscal-version` is `2.0.0 ` (with a trailing space)
- **THEN** the parse error has one entry at `$['catalog']['metadata']['oscal-version']`, and its
  `type` is not `oscal_version_major`
