## MODIFIED Requirements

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
