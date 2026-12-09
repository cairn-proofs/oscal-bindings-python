# reference-operation-surface Specification

## Purpose

Defines the Python call shapes that adapt the contract reference-resolution operations. The contract defines the
resolution behavior. This capability defines only the callable, document values, and result values that a Python
caller uses.

## ADDED Requirements

### Requirement: RSL-001 A resolver is a callable that returns a pair

A resolver SHALL be a callable that takes one absolute URI string with no fragment. It SHALL return a
`(content, retrieval_uri)` pair. `content` SHALL be `bytes`. `retrieval_uri` SHALL be a string. A caller does not
import or subclass a resolver type.

#### Scenario: RSL-001.01 A caller uses a plain function

- **WHEN** the caller passes a function that returns `(content, retrieval_uri)` as the resolver
- **THEN** the operation gives the absolute URI without a fragment to that function
- **AND** the operation reads the bytes from `content`

#### Scenario: RSL-001.02 A named tuple result

- **WHEN** the resolver returns a named tuple with `content` and `retrieval_uri` fields
- **THEN** the operation treats it as the same `(content, retrieval_uri)` pair

### Requirement: RSL-002 Each reference operation accepts a document root or a typed wrapper

`resolve_import`, `resolve_link`, and `resolve_document_link` SHALL accept an `OscalDocument` root or one of the eight
per-type document wrappers. The operation SHALL read the document body through the same public model values that a
parse operation returns. A value of any other type SHALL raise `TypeError`.

#### Scenario: RSL-002.01 A generic parse result

- **WHEN** the caller passes the `OscalDocument` that `parse_oscal` returns
- **THEN** the operation resolves the reference in that document

#### Scenario: RSL-002.02 A typed parse result

- **WHEN** the caller passes the `ProfileDocument` that `parse_profile` returns
- **THEN** the operation resolves the reference in that document without a wrapping step

#### Scenario: RSL-002.03 A value that is not a document

- **WHEN** the caller passes a string as the document
- **THEN** the operation raises `TypeError`

### Requirement: RSL-003 A target result is a document and base URI pair

`resolve_import` and `resolve_document_link` SHALL return a pair whose first item is the parsed `OscalDocument` and
whose second item is the target base URI. The base URI SHALL be a string or `None`. `resolve_link` SHALL return the
selected `BackMatterResource` model value.

#### Scenario: RSL-003.01 A resolver target

- **WHEN** a resolver gives the bytes of a target with the retrieval URI `https://example.org/catalog.json`
- **THEN** the result is `(target_document, "https://example.org/catalog.json")`

#### Scenario: RSL-003.02 A target from base64 without a base URI

- **WHEN** an import reads a base64 resource of a document that has no base URI
- **THEN** the result is `(target_document, None)`

#### Scenario: RSL-003.03 A back-matter link target

- **WHEN** `resolve_link` finds the resource named by a link
- **THEN** the result is the `BackMatterResource` model value

### Requirement: RSL-004 Resolver failures keep their error category

A resolver reports a failure by raising an exception. `FileNotFoundError` SHALL keep the not-found category.
`OscalReadError` SHALL keep the read-error category. Any other `Exception` SHALL raise `OscalReadError` chained from
that exception. A result that is not a `(bytes, str)` pair SHALL raise `OscalReadError` chained from a `TypeError`
that describes the result.

#### Scenario: RSL-004.01 The resolver reports a missing target

- **WHEN** the resolver raises `FileNotFoundError`
- **THEN** the operation reports the not-found category

#### Scenario: RSL-004.02 The resolver reports a read failure

- **WHEN** the resolver raises `OscalReadError`
- **THEN** the operation reports the read-error category

#### Scenario: RSL-004.03 The resolver fails unexpectedly

- **WHEN** the resolver raises an exception other than `FileNotFoundError` or `OscalReadError`
- **THEN** the operation raises `OscalReadError` chained from that exception

#### Scenario: RSL-004.04 The resolver returns a malformed result

- **WHEN** the resolver returns a value that is not a `(bytes, str)` pair
- **THEN** the operation raises `OskalReadError` chained from a `TypeError` that describes the result