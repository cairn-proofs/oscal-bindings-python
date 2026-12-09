# constraint-failure-fields Specification

## Purpose

Defines the fields that carry a constraint failure in a parse error entry, in a failure of element validation, and in an error of a builder. The contract defines the constraints and their evaluation. This capability defines how the binding reports a failure.

## Requirements


### Requirement: CFF-001 A constraint failure entry of a parse error holds the id of its manifest entry

Each structured entry of a parse error for a constraint failure SHALL hold these keys:
1. `id`: the `id` of the manifest entry that fails.
2. `type`: the string `constraint_failure`.
3. `location`: the Normalized Path of the failing node.
4. `msg`: a message that names the `id`.

An entry for a schema failure or for a limit SHALL hold no key `id`. These rules apply to the JSON parse operations
and to the YAML parse operations.

#### Scenario: CFF-001.01 A property name that the manifest rejects
- **WHEN** the caller parses a catalog that conforms to the schema, and the first property of the first control has the
  name `bogus` in the OSCAL namespace
- **THEN** the parse error has an entry whose `id` is `oscal-control-prop-name`, whose `type` is `constraint_failure`,
  and whose `location` is `$['catalog']['controls'][0]['props'][0]['name']`

#### Scenario: CFF-001.02 The message names the id
- **WHEN** the caller parses the same catalog
- **THEN** the `msg` of that entry contains `oscal-control-prop-name`

#### Scenario: CFF-001.03 A YAML input
- **WHEN** the caller parses the same catalog as YAML
- **THEN** the parse error has the same entry

#### Scenario: CFF-001.04 A schema failure has no id
- **WHEN** the caller parses a catalog that has no `metadata`
- **THEN** the entry of the parse error has no key `id`

### Requirement: CFF-002 The message of a parse error for constraint failures gives the number of entries

The message of a parse error for constraint failures SHALL be `Failed to parse OSCAL document: <n> validation error(s)`,
where `<n>` is the number of entries.

#### Scenario: CFF-002.01 The count in the message
- **WHEN** the caller parses a catalog that conforms to the schema and gives two constraint failures
- **THEN** the message of the parse error is `Failed to parse OSCAL document: 2 validation error(s)`

### Requirement: CFF-003 A constraint failure entry keeps the value of its node as its input

The `input` of an entry for a constraint failure SHALL follow the rule of
[an entry keeps a scalar input](../parse-error-entries/spec.md#requirement-pee-001-an-entry-keeps-a-scalar-input-and-marks-an-omitted-container-input),
with the value of the failing node as the failing value. For a `has-cardinality` entry, the failing node is the context
node.

#### Scenario: CFF-003.01 A scalar node
- **WHEN** the caller parses a catalog in which a control has a property with the invalid name `bogus`
- **THEN** the `input` of the constraint failure entry for that name is `bogus`

#### Scenario: CFF-003.02 An object node
- **WHEN** the caller parses a catalog in which a context node of a `has-cardinality` entry is an object that fails the
  entry
- **THEN** the `input` of the entry is `OscalParseError.OMITTED_INPUT`

### Requirement: CFF-004 The entries of a parse error for constraint failures are in a fixed order

The entries of a parse error for constraint failures SHALL be in the order of their locations, as the contract orders
them. Entries with the same location SHALL be in the order of their manifest entries in the manifest.

#### Scenario: CFF-004.01 Two controls with failures
- **WHEN** the caller parses a catalog in which the control at index 10 and the control at index 2 each hold a failing
  property
- **THEN** the entry for the control at index 2 comes first

#### Scenario: CFF-004.02 Two entries for one location
- **WHEN** the caller parses a catalog in which one part name fails `oscal-control-part-name` and
  `oscal-control-statement-part-name`
- **THEN** the two entries have the same `location`, and they are in the order of the two manifest entries

### Requirement: CFF-005 A failure of element validation holds the id of its manifest entry

Each failure of element validation for a constraint SHALL hold the attribute `id`, the `id` of the manifest entry that
fails. Its `location` is the Normalized Path in the array that holds only the element, as the capability
`failure-locations` states. A failure for the schema SHALL have `id` `None`. A result for an element that fails the
schema SHALL list no constraint failure.

#### Scenario: CFF-005.01 A hash with the wrong length
- **WHEN** the caller validates a `hash` element with the algorithm `SHA-256` and a value of 63 hexadecimal digits
- **THEN** the result is invalid, and its failure has `id` `oscal-check-hash-length-SHA2-3-256` and `location`
  `$[0]['value']`

#### Scenario: CFF-005.02 A failure of the schema
- **WHEN** the caller validates a `parameter-selection` element whose `how-many` is `seven`
- **THEN** the failure has `id` `None`

#### Scenario: CFF-005.03 A failure in an item of a list
- **WHEN** the caller validates a `mapping-collection-mappings` element that is a list of two mappings, and the second
  mapping holds a property with the name `bogus`
- **THEN** the failure with `id` `oscal-metadata-prop-name-values` has `location` `$[0][1]['props'][0]['name']`

#### Scenario: CFF-005.04 An index entry is not applied
- **WHEN** the caller validates a `responsible-party` element with a party identifier that no party of the element
  defines
- **THEN** the result is valid

### Requirement: CFF-006 An error of a builder holds one entry for each constraint failure

When a builder rejects its input because the element fails the manifest, `OscalBuilderError.errors` SHALL hold one entry
for each failure. Each entry SHALL have the string `type` `constraint_failure`, the string `id` of the manifest entry,
the string `msg`, the value `input` of the failing node, and the tuple `loc`. The tuple `loc` holds the segments of the
location of the failing node after `$[0]`. An index segment is an `int`, and a name segment is a `str`.

#### Scenario: CFF-006.01 A hash with the wrong length
- **WHEN** the caller builds a hash from a value of 63 hexadecimal digits and omits the algorithm
- **THEN** the builder raises `OscalBuilderError`, and one entry has `id` `oscal-check-hash-length-SHA2-3-256` and `loc`
  `("value",)`

#### Scenario: CFF-006.02 A resource with two rlinks that have the same target
- **WHEN** the caller builds a resource with two rlinks that have the same `href` and no media type
- **THEN** the builder raises `OscalBuilderError`, and one entry has a `loc` that starts with `("rlinks", 1)`
