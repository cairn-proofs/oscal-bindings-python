# failure-locations Specification

## Purpose
Defines the field that holds the location of a failure in a parse error entry and in a failure of element validation.
The contract defines the value of the location. This capability defines where the binding puts it.

[prs-021]: https://github.com/cairn-proofs/oscal-bindings-specs/blob/v0.10.0%2Boscal.1.2.3/openspec/specs/document-parsing/spec.md#requirement-prs-021-a-fault-of-the-schema-has-the-location-of-its-failing-node
[cns-024]: https://github.com/cairn-proofs/oscal-bindings-specs/blob/v0.10.0%2Boscal.1.2.3/openspec/specs/constraint-validation/spec.md#requirement-cns-024-the-location-of-a-node-says-when-two-selections-are-the-same-node

## Requirements

### Requirement: FLC-001 A parse error entry holds its location in `location`

Each structured entry of a parse error SHALL hold the string `location`. The value is the Normalized Path of the fault
of the entry, as [PRS-021][prs-021] states. An entry for a JSON limit has the location `$`. An entry for a YAML limit has the
Normalized Path of its node. An entry SHALL hold no `loc` and no `url`. This applies to the JSON parse operations and to the YAML parse operations.

#### Scenario: FLC-001.01 A value that the schema rejects

- **WHEN** the caller parses a catalog whose `last-modified` is `2026-01-01T00:00:00z`
- **THEN** the parse error has one entry, and its `location` is `$['catalog']['metadata']['last-modified']`

#### Scenario: FLC-001.02 An entry has no Pydantic location

- **WHEN** the caller parses a catalog that has no `metadata`
- **THEN** the entry has no key `loc` and no key `url`

#### Scenario: FLC-001.03 A YAML input

- **WHEN** the caller parses a YAML catalog whose `uuid` is not a UUID
- **THEN** the parse error has one entry, and its `location` is `$['catalog']['uuid']`

#### Scenario: FLC-001.04 An entry for a limit

- **WHEN** the caller parses a JSON input that is deeper than the JSON depth limit
- **THEN** the parse error has one entry, and its `location` is `$`

#### Scenario: FLC-001.05 A value that fails several members of a union

- **WHEN** the caller parses a catalog whose first hash has the `algorithm` 123
- **THEN** the parse error has one entry, and its `location` ends with `['hashes'][0]['algorithm']`

#### Scenario: FLC-001.06 A key that needs an escape

- **WHEN** the caller parses a YAML catalog whose body holds two members with the key `a'b`
- **THEN** the `location` of the entry for the duplicate is `$['catalog']['a\'b']`

### Requirement: FLC-002 A failure of element validation holds its location in `location`

Each failure in the result of element validation SHALL hold the string `location`. The value is the location of the
failing node in the array that holds only the element, as [CNS-024][cns-024] states. A failure SHALL hold no `path`.

#### Scenario: FLC-002.01 A value that the schema rejects

- **WHEN** the caller validates a `parameter-selection` element whose `how-many` is `seven`
- **THEN** the result has one failure, and its `location` is `$[0]['how-many']`

#### Scenario: FLC-002.02 A value that is not an object

- **WHEN** the caller validates an `observation` element whose value is the number 5
- **THEN** the result has one failure, and its `location` is `$[0]`

#### Scenario: FLC-002.03 An item of a list element

- **WHEN** the caller validates a `mapping-collection-mappings` element that is a list of two mappings, and the second
  mapping lacks `source-resource`
- **THEN** the result has a failure whose `location` is `$[0][1]`

#### Scenario: FLC-002.04 A failure has no path

- **WHEN** the caller validates an `observation` element that has no `collected`
- **THEN** the failure has no attribute `path`
