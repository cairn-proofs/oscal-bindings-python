# profile-operation-surface Specification

## Purpose

Defines the Python call shape that adapts the contract profile-resolution operation. The contract defines the
resolution behavior. This capability defines only the arguments, the document values, the result value, and the
failure classes that a Python caller uses.

## Requirements

### Requirement: PSL-001 The operation takes a document, a base URI, a resolver, and a timestamp

`resolve_profile` SHALL take four arguments, in this order: `document`, `base_uri`, `resolver`, and `timestamp`. A
caller SHALL be able to pass each of them by position or by name. `resolver` SHALL be a callable as [RSL-001] states.

#### Scenario: PSL-001.01 A call by position

- **WHEN** the caller passes a parsed profile, a base URI, a plain function as the resolver, and a timestamp by
  position
- **THEN** the operation returns the resolved catalog

#### Scenario: PSL-001.02 A call by name

- **WHEN** the caller passes the four arguments by their names
- **THEN** the operation returns the same resolved catalog as the call by position

### Requirement: PSL-002 The document is a profile root or a profile wrapper

`document` SHALL be an `OscalDocument` root or a `ProfileDocument`. A document of another type SHALL raise
`OscalAccessError`, as [PRR-001] states. A value that is not an `OscalDocument` or one of the eight document wrappers
SHALL raise `TypeError`.

#### Scenario: PSL-002.01 A generic parse result

- **WHEN** the caller passes the `OscalDocument` that `parse_oscal` returns for a profile
- **THEN** the operation resolves that profile

#### Scenario: PSL-002.02 A typed parse result

- **WHEN** the caller passes the `ProfileDocument` that `parse_profile` returns
- **THEN** the operation resolves that profile

#### Scenario: PSL-002.03 A catalog

- **WHEN** the caller passes the `CatalogDocument` that `parse_catalog` returns
- **THEN** the operation raises `OscalAccessError`

#### Scenario: PSL-002.04 A value that is not a document

- **WHEN** the caller passes a string as the document
- **THEN** the operation raises `TypeError`

### Requirement: PSL-003 The timestamp is a string

`timestamp` SHALL be a `str`. The operation SHALL use it as `last-modified` and as part of the name of the `uuid`. A
value of another type SHALL raise `TypeError`. A string that is not a `DateTimeWithTimezoneDatatype` value makes the
result not schema-valid, so the operation SHALL raise `OscalResolutionError`, as [PRR-002] states.

#### Scenario: PSL-003.01 A valid timestamp

- **WHEN** the timestamp is `2026-01-02T00:00:00Z`
- **THEN** the `last-modified` of the result metadata is `2026-01-02T00:00:00Z`

#### Scenario: PSL-003.02 A timestamp that is not a string

- **WHEN** the caller passes a `datetime` object as the timestamp
- **THEN** the operation raises `TypeError`

#### Scenario: PSL-003.03 A timestamp with no timezone

- **WHEN** the timestamp is `2026-01-02T00:00:00`
- **THEN** the operation raises `OscalResolutionError`

### Requirement: PSL-004 The result is a Catalog model value

The operation SHALL return a `Catalog` model value, the body of a catalog document, and not a `CatalogDocument`. The
`uuid` of [PRR-026] SHALL be the `uuid` member of that value. A caller SHALL serialize it by putting it in a
`CatalogDocument`.

#### Scenario: PSL-004.01 The type of the result

- **WHEN** the operation resolves a profile
- **THEN** the result is a `Catalog`, and its `uuid` member is set

#### Scenario: PSL-004.02 The result serializes

- **WHEN** the caller puts the result in a `CatalogDocument` and calls `serialize_oscal`
- **THEN** `parse_catalog` parses the output without an error

### Requirement: PSL-005 The operation changes no input

The operation SHALL NOT change the `document`, and it SHALL NOT change a document that the resolver gave. The result
SHALL share no mutable object with either.

#### Scenario: PSL-005.01 The profile is the same after the call

- **WHEN** the caller serializes the profile, resolves it, and serializes it again
- **THEN** the two serializations are equal

#### Scenario: PSL-005.02 A change of the result

- **WHEN** the caller changes a control of the result, and resolves the same profile again
- **THEN** the second result does not hold the change

### Requirement: PSL-006 Each failure raises one class

The operation SHALL raise these classes:

1. `OscalAccessError` for a document of another type ([PRR-001]).
2. `OscalReferenceError` for a base URI or an `href` that [REF-010] rejects.
3. `OscalResolutionError` for a failure that [PRR-002], [PRR-004], [PRR-040], [PRR-041], or
   [PRR-042] states. When [PRR-041] applies to an import whose parse failed, the error has no cause
   and no context.
4. For each other failure of an import, the class that `resolve_import` gives it, as [RSL-004] states.

#### Scenario: PSL-006.01 A circular import

- **WHEN** profile A imports profile B, and profile B imports profile A
- **THEN** the operation raises `OscalResolutionError`

#### Scenario: PSL-006.02 A relative base URI

- **WHEN** the base URI is `p/profile.json`
- **THEN** the operation raises `OscalReferenceError`, and it does not call the resolver

#### Scenario: PSL-006.03 A missing target

- **WHEN** the resolver raises `FileNotFoundError` for an import
- **THEN** the operation raises `FileNotFoundError`

#### Scenario: PSL-006.04 A resolver that fails

- **WHEN** the resolver raises `RuntimeError` for an import
- **THEN** the operation raises `OscalReadError` chained from that exception

#### Scenario: PSL-006.05 An imported catalog of another major version that fails the schema

- **WHEN** an imported catalog has the `oscal-version` `2.0.0` and a member that the schema does not
  define
- **THEN** the operation raises `OscalResolutionError`, the error is not an `OscalParseError`, and
  its cause and its context are `None`
