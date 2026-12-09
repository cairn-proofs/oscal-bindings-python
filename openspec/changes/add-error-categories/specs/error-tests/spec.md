# Spec Delta

## ADDED Requirements

### Requirement: ERT-006 The three category classes are public

Each name in this list SHALL be in `oscal_bindings.v1.__all__`. Each name SHALL resolve to the same class through
`oscal_bindings` and `oscal_bindings.v1`:

1. `OscalReferenceError`: reference error.
2. `OscalIntegrityError`: integrity error.
3. `OscalResolutionError`: resolution error.

#### Scenario: ERT-006.01 A caller imports the reference-error class

- **WHEN** the caller imports `OscalReferenceError` from `oscal_bindings` and from `oscal_bindings.v1`
- **THEN** the two names resolve to one class
- **AND** the name is in `oscal_bindings.v1.__all__`

#### Scenario: ERT-006.02 A caller imports the integrity-error class

- **WHEN** the caller imports `OscalIntegrityError` from `oscal_bindings` and from `oscal_bindings.v1`
- **THEN** the two names resolve to one class
- **AND** the name is in `oscal_bindings.v1.__all__`

#### Scenario: ERT-006.03 A caller imports the resolution-error class

- **WHEN** the caller imports `OscalResolutionError` from `oscal_bindings` and from `oscal_bindings.v1`
- **THEN** the two names resolve to one class
- **AND** the name is in `oscal_bindings.v1.__all__`

### Requirement: ERT-007 The class of an error is its category, with no parent category

An error SHALL be in each category of this list exactly when `isinstance` finds it an instance of the class:

1. Reference error: `OscalReferenceError`.
2. Integrity error: `OscalIntegrityError`.
3. Resolution error: `OscalResolutionError`.

Each class is a direct subclass of `Exception`. No class is a subclass of `OscalParseError`, `FileNotFoundError`, or
another class in this list.

#### Scenario: ERT-007.01 A reference error has no parent category

- **WHEN** the caller tests the category of an `OscalReferenceError`
- **THEN** the error is an instance of `OscalReferenceError`
- **AND** the error is not an instance of `OscalParseError` or `FileNotFoundError`
- **AND** the error is not an instance of `OscalIntegrityError` or `OscalResolutionError`

#### Scenario: ERT-007.02 An integrity error has no parent category

- **WHEN** the caller tests the category of an `OscalIntegrityError`
- **THEN** the error is an instance of `OscalIntegrityError`
- **AND** the error is not an instance of `OscalParseError` or `OscalReferenceError`
- **AND** the error is not an instance of `OscalResolutionError`

#### Scenario: ERT-007.03 A resolution error has no parent category

- **WHEN** the caller tests the category of an `OscalResolutionError`
- **THEN** the error is an instance of `OscalResolutionError`
- **AND** the error is not an instance of `OscalParseError` or `OscalReferenceError`
- **AND** the error is not an instance of `OscalIntegrityError`
