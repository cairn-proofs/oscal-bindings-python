# remote-constraint-operation-surface Specification
## Purpose

Defines the Python call shape that adapts the contract operation that checks the constraints that read another
document. The contract defines the checks. This capability defines only the arguments, the result value, and the
exceptions that a Python caller uses.

## Requirements

### Requirement: RCS-001 The operation takes a document, a base URI, a resolver, and a strict flag

`check_remote_constraints` SHALL take four arguments, in this order: `document`, `base_uri`, `resolver`, and `strict`.
A caller SHALL be able to pass each of them by position or by name. No argument has a default. `resolver` SHALL be a
callable as [RSL-001] states.

#### Scenario: RCS-001.01 A call by position

- **WHEN** the caller passes a parsed system security plan, `None`, a plain function as the resolver, and `False` by
  position
- **THEN** the operation returns a list

#### Scenario: RCS-001.02 A call by name

- **WHEN** the caller passes the four arguments by their names
- **THEN** the operation returns the same list as the call by position

#### Scenario: RCS-001.03 A missing argument

- **WHEN** the caller omits `strict`
- **THEN** the operation raises `TypeError`, and it does not call the resolver

### Requirement: RCS-002 The document is a document root or a document wrapper of any type

`document` SHALL be an `OscalDocument` root or one of the eight per-type document wrappers, as [RSL-002] states. A value
of another type SHALL raise `TypeError`. A document that has no entry that reads another document gives an empty list.

#### Scenario: RCS-002.01 A generic parse result

- **WHEN** the caller passes the `OscalDocument` that `parse_oscal` returns for a system security plan
- **THEN** the operation checks that plan

#### Scenario: RCS-002.02 A typed parse result

- **WHEN** the caller passes the `SystemSecurityPlanDocument` that `parse_system_security_plan` returns
- **THEN** the operation returns the same list as for the `OscalDocument` of the same plan

#### Scenario: RCS-002.03 A catalog

- **WHEN** the caller passes the `CatalogDocument` that `parse_catalog` returns
- **THEN** the operation returns an empty list, and it does not call the resolver

#### Scenario: RCS-002.04 A value that is not a document

- **WHEN** the caller passes a string as the document
- **THEN** the operation raises `TypeError`

### Requirement: RCS-003 The strict flag is a bool

`strict` SHALL be a `bool`. A value of another type, including `0`, `1`, and `None`, SHALL raise `TypeError` before the
operation checks the base URI or calls the resolver.

#### Scenario: RCS-003.01 An integer as the flag

- **WHEN** the caller passes `1` as `strict`
- **THEN** the operation raises `TypeError`, and it does not call the resolver

### Requirement: RCS-004 The result is a list of failures ordered by location

The result SHALL be a new `list` of `ValidationError` values. Each value holds `id`, the `id` of the manifest entry that
fails, `location`, the Normalized Path of the failing node in the document, and `message`, which names the `id`. The
list SHALL be in the order of the locations, then in the order of the manifest entries. It is empty when no node fails.

#### Scenario: RCS-004.01 A failure of the leveraged system entry

- **WHEN** a system security plan has a `provided-by` link with the `href` `#` and a `uuid` that no resolved document
  holds
- **THEN** the result holds one `ValidationError` whose `id` is `oscal-by-component-uuid-index` and whose `location`
  is the Normalized Path of that `link`
- **AND** the `message` of that value contains `oscal-by-component-uuid-index`

#### Scenario: RCS-004.02 No failure

- **WHEN** the resolved leveraged plan holds the `by-component` that the `provided-by` link names
- **THEN** the result is an empty list

#### Scenario: RCS-004.03 Two failures

- **WHEN** two `provided-by` links of one plan name a `uuid` that no resolved document holds
- **THEN** the result holds two values, in the order of their locations

### Requirement: RCS-005 A document link that does not resolve raises only in strict mode

The operation SHALL raise `OscalReferenceError` for a base URI that [REF-002] rejects, whatever `strict` is. It SHALL do
so before it calls the resolver. With `strict` set, it SHALL raise the exception that `resolve_document_link` raises for
the first document link that does not resolve. With `strict` not set, it SHALL raise no exception for such a link.

#### Scenario: RCS-005.01 A relative base URI

- **WHEN** the base URI is `p/ssp.json` and `strict` is `False`
- **THEN** the operation raises `OscalReferenceError`, and it does not call the resolver

#### Scenario: RCS-005.02 A missing target in strict mode

- **WHEN** the resolver raises `FileNotFoundError` for the leveraged plan and `strict` is `True`
- **THEN** the operation raises `FileNotFoundError`

#### Scenario: RCS-005.03 A target of another type in strict mode

- **WHEN** the resolver gives a catalog for the leveraged plan and `strict` is `True`
- **THEN** the operation raises `OscalDocumentTypeMismatchError`

#### Scenario: RCS-005.04 A resolver that fails unexpectedly in strict mode

- **WHEN** the resolver raises `RuntimeError` and `strict` is `True`
- **THEN** the operation raises `OscalReadError` chained from that `RuntimeError`

#### Scenario: RCS-005.05 A resolver that fails unexpectedly, strict mode not set

- **WHEN** the resolver raises `RuntimeError` and `strict` is `False`
- **THEN** the operation raises no exception, and the result is an empty list
