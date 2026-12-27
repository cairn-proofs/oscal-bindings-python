# parse-error-entries Specification

## Purpose

Defines what the structured entries of a parse error hold of the failing values, and what the parse error keeps of
the input document.

## Requirements

### Requirement: PEE-001 An entry keeps a scalar input and marks an omitted container input

Each structured entry of a schema-conformance parse error SHALL meet these conditions:

1. When the failing value is a string, a number, a boolean, or a null, `input` is that value.
2. When the failing value is an object or an array, `input` is the sentinel `OscalParseError.OMITTED_INPUT`.

The sentinel SHALL have the repr `<omitted input>`, and a copy, a deep copy, or a pickle round trip of the sentinel
SHALL give the same object.

#### Scenario: PEE-001.01 A missing field

- **WHEN** the caller parses a catalog that has no `metadata`
- **THEN** the parse error has one `missing` entry for `metadata`, and its `input` is the sentinel

#### Scenario: PEE-001.02 A scalar of the wrong type

- **WHEN** the caller parses a catalog in which the `id` of one control is the number 5
- **THEN** the `input` of the entry for that `id` is 5

#### Scenario: PEE-001.03 An unknown key with an array value

- **WHEN** the caller parses a catalog whose body has the unknown key `bogus` with an array value
- **THEN** the `input` of the `extra_forbidden` entry for `bogus` is the sentinel

#### Scenario: PEE-001.04 An object with no known root key

- **WHEN** the caller parses the JSON object `{"metadata": {}}`
- **THEN** the `input` of the `oscal_document_type` entry is the sentinel, and its message names the key `metadata`

#### Scenario: PEE-001.05 The sentinel survives a copy

- **WHEN** the caller deep-copies or pickles the entries of a parse error with a sentinel `input`
- **THEN** the `input` of the copy is the same sentinel object

### Requirement: PEE-002 A parse error holds no copy of the input document

A parse error SHALL hold no reference to the validation exception of the parse. Neither the cause nor the context of
the parse error is that exception.

#### Scenario: PEE-002.01 No exception in the chain

- **WHEN** the caller parses a catalog that has no `metadata`
- **THEN** the cause and the context of the parse error are `None`

#### Scenario: PEE-002.02 The memory that a parse error holds

- **WHEN** the caller parses the NIST SP 800-53 rev5 catalog with its `metadata` removed, and keeps the parse error
- **THEN** the parse error holds less memory than one tenth of the size of the input text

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
