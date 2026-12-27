## ADDED Requirements

### Requirement: ERT-006 A parse error holds the version property in `version`

The attribute `version` of an `OscalParseError` SHALL be the version property of the store's error
model:

1. When [PRS-027] gives the parse error the property, `version` is an `OscalDeclaredVersion`. Its
   member `declared` is the declared version, and its member `release` is the active release.
2. For each other parse error, `version` is `None`.

A caller tests the property with `error.version is not None`. For an error of any class, the test is
`getattr(error, "version", None) is not None`.

#### Scenario: ERT-006.01 A document of another major version

- **WHEN** the caller parses a catalog that is valid, except that its `oscal-version` is `2.0.0`
- **THEN** the `declared` of the `version` of the parse error is `2.0.0`, and its `release` is
  `1.2.3`

#### Scenario: ERT-006.02 A document-type mismatch

- **WHEN** the caller parses a valid profile whose `oscal-version` is `1.2.2` with the catalog
  parser
- **THEN** the error is an instance of `OscalDocumentTypeMismatchError`, and the `declared` of its
  `version` is `1.2.2`

#### Scenario: ERT-006.03 A YAML input

- **WHEN** the caller parses a YAML catalog that is valid, except that its `oscal-version` is
  `2.0.0`
- **THEN** the `declared` of the `version` of the parse error is `2.0.0`

#### Scenario: ERT-006.04 A schema fault and a duplicate key

- **WHEN** the caller parses a JSON catalog whose `oscal-version` is `1.2.2`, that holds a member
  that the schema does not define, and that holds an object with the same key two times
- **THEN** the `version` of the parse error is `None`

#### Scenario: ERT-006.05 A resolution error

- **WHEN** `resolve_profile` raises `OscalResolutionError` for an imported catalog whose
  `oscal-version` is `2.0.0`
- **THEN** `getattr(error, "version", None)` is `None`
