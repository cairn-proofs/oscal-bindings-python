# error-tests Specification

## Purpose
Defines how a caller tests whether an error is in a category of the store's error model. Also defines how a caller
tests whether an error carries the limit property of the store's error model.

## Requirements

### Requirement: ERT-001 The class of an error is its category

For each category in this list, an error SHALL be in the category exactly when it is an instance of the class:

1. Parse error: `OscalParseError`.
2. Document-type mismatch: `OscalDocumentTypeMismatchError`, a subclass of `OscalParseError`.
3. Unknown element type: `OscalUnknownElementTypeError`, which is not a subclass of `OscalParseError`.
4. Access error: `OscalAccessError`.

A caller tests a category with `isinstance`.

#### Scenario: ERT-001.01 A document-type mismatch is also a parse error

- **WHEN** the caller parses a profile with the catalog parser
- **THEN** the error is an instance of `OscalDocumentTypeMismatchError` and an instance of `OscalParseError`

#### Scenario: ERT-001.02 A parse error of another kind is not a document-type mismatch

- **WHEN** the caller parses input that is not valid JSON
- **THEN** the error is an instance of `OscalParseError` and not an instance of `OscalDocumentTypeMismatchError`

#### Scenario: ERT-001.03 An unknown element type is not a parse error

- **WHEN** the caller validates an element with an element type that the binding does not recognize
- **THEN** the error is an instance of `OscalUnknownElementTypeError` and not an instance of `OscalParseError`

### Requirement: ERT-002 A file-path parse finds the category of a read failure from the read

A file-path parse SHALL find the category of a read failure from the error of the read itself:

1. When no file can exist at the path (`ENOENT`, `ENOTDIR`, or a `ValueError` for a path that the operating system
   cannot represent), the error is not-found.
2. For each other read failure, the error is a read error. Its `filename` is the path, and its message names the path.

A file-path parse does not test whether the path exists before the read.

#### Scenario: ERT-002.01 A missing path is not-found

- **WHEN** the caller parses a file at a path that does not exist
- **THEN** the error is an instance of `FileNotFoundError`

#### Scenario: ERT-002.02 A path below a regular file is not-found

- **WHEN** the caller parses a file at a path whose parent is a regular file
- **THEN** the error is an instance of `FileNotFoundError` and not an instance of `OscalReadError`

#### Scenario: ERT-002.03 A path that the operating system cannot represent is not-found

- **WHEN** the caller parses a file at a path that contains a NUL byte
- **THEN** the error is an instance of `FileNotFoundError` and not an instance of `OscalReadError`

#### Scenario: ERT-002.04 A file without read permission is a read error

- **WHEN** the caller parses a file that the caller has no permission to read
- **THEN** the error is an instance of `OscalReadError`, and its message names the path

#### Scenario: ERT-002.05 A loop of symbolic links is a read error

- **WHEN** the caller parses a file at a path that is a loop of symbolic links
- **THEN** the error is an instance of `OscalReadError`, and its message names the path

#### Scenario: ERT-002.06 A directory that the caller cannot search is a read error

- **WHEN** the caller parses a file at a path through a directory that the caller has no permission to search
- **THEN** the error is an instance of `OscalReadError`, and its message names the path

### Requirement: ERT-003 Each documented limit has its own identifier

Each documented limit SHALL have the identifier in this list:

1. JSON depth limit: `json_depth`.
2. JSON digit limit: `json_digits`.
3. YAML alias node limit: `yaml_alias_nodes`.
4. YAML alias character limit: `yaml_alias_characters`.
5. YAML depth limit: `yaml_depth`.
6. YAML line-break placeholder limit: `yaml_line_break_placeholders`.
7. Element depth limit: `element_depth`.

No two limits have the same identifier.

#### Scenario: ERT-003.01 The two alias limits are told apart

- **WHEN** the caller compares the identifier of the YAML alias node limit with the identifier of the YAML alias
  character limit
- **THEN** the identifiers are `yaml_alias_nodes` and `yaml_alias_characters`, which are different

### Requirement: ERT-004 A parse error over a documented limit identifies the limit

The attribute `limit` of an `OscalParseError` SHALL be the limit property of the store's error model:

1. When a documented limit stopped the parse, `limit` is the identifier of that limit.
2. For each other parse error, `limit` is `None`.

A caller tests the property of an `OscalParseError` with `error.limit is not None`. Only `OscalParseError`, its
subclasses, and `OscalLimitExceededError` have the attribute. For an error of any class, the test is
`getattr(error, "limit", None) is not None`.

#### Scenario: ERT-004.01 A JSON input over the depth limit

- **WHEN** the caller parses a JSON input that nests deeper than the JSON depth limit
- **THEN** the `limit` of the parse error is `json_depth`

#### Scenario: ERT-004.02 A schema failure carries no limit

- **WHEN** the caller parses a catalog that has no `metadata`
- **THEN** the `limit` of the parse error is `None`

#### Scenario: ERT-004.03 A document-type mismatch carries no limit

- **WHEN** the caller parses a profile with the catalog parser
- **THEN** the `limit` of the error is `None`

#### Scenario: ERT-004.04 The two alias limits have different identifiers

- **WHEN** the caller parses a YAML input whose aliases add more nodes than the node limit
- **AND** the caller parses a second YAML input whose aliases add more characters than the character limit, but fewer
  nodes than the node limit
- **THEN** the `limit` of the first parse error is `yaml_alias_nodes`
- **AND** the `limit` of the second parse error is `yaml_alias_characters`

#### Scenario: ERT-004.05 A YAML number over the digit limit

- **WHEN** the caller parses a YAML input with a number of more digits than the digit limit
- **AND** the schema names a number type at the location of the number
- **THEN** the `limit` of the parse error is `json_digits`

### Requirement: ERT-005 The class of a not-found, read, builder or limit error is its category
An error SHALL be in each category of this list exactly when `isinstance` finds it an instance of the class:
1. Not-found: `FileNotFoundError`.
2. Read error: `OscalReadError`, a subclass of `OSError`, which is not a subclass of `OscalParseError` or of
   `FileNotFoundError`.
3. Builder error: `OscalBuilderError`, a subclass of `ValueError`, which is not a subclass of `OscalParseError`.
4. Limit exceeded: `OscalLimitExceededError`, which is not a subclass of `OscalParseError`.
#### Scenario: ERT-005.01 A read error is not a parse error or a not-found error

- **WHEN** the caller parses a file at a path that is a directory
- **THEN** the error is an instance of `OscalReadError` and an instance of `OSError`
- **AND** the error is not an instance of `OscalParseError` and not an instance of `FileNotFoundError`

#### Scenario: ERT-005.02 A builder error is a value error and not a parse error

- **WHEN** the caller builds a hash with the algorithm ` SHA-256`, which has a leading space
- **THEN** the error is an instance of `OscalBuilderError` and an instance of `ValueError`
- **AND** the error is not an instance of `OscalParseError`

#### Scenario: ERT-005.03 A limit-exceeded error is not a parse error

- **WHEN** the caller validates an element that nests deeper than the documented element depth limit
- **THEN** the error is an instance of `OscalLimitExceededError` and not an instance of `OscalParseError`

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
