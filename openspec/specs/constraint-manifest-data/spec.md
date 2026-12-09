# constraint-manifest-data Specification

## Purpose

Defines the constraint manifest that the installed package holds, and the rule that the package reads no other source of constraints at run time.

## Requirements


### Requirement: CMD-001 The package holds the constraint manifest of the pinned spec artifact

The installed package SHALL hold the file `constraints.json` in `oscal_bindings.v1`. The bytes of the file SHALL equal
the bytes of `manifest/<release>/constraints.json` of the pinned spec artifact. The package SHALL read no other source
of constraints, and it SHALL make no network request to read them. The release is the OSCAL release of the pin.

#### Scenario: CMD-001.01 The data equals the pinned file
- **WHEN** a test compares `oscal_bindings/v1/constraints.json` with `manifest/1.2.3/constraints.json` of the pinned
  artifact
- **THEN** the two files have the same bytes

#### Scenario: CMD-001.02 A wheel with no spec artifact
- **WHEN** the caller installs the wheel in an environment that has no copy of the spec artifact and no network, and
  parses a catalog that conforms to the schema and fails a constraint
- **THEN** the parse operation raises `OscalParseError` with a constraint failure entry

#### Scenario: CMD-001.03 The release of the data is the release of the package
- **WHEN** a test reads the member `oscal-release` of the shipped manifest
- **THEN** the value equals `__oscal_schema_version__`

### Requirement: CMD-002 Generation writes the shipped manifest

`hatch run generate` SHALL write `constraints.json` of [the package data](#requirement-cmd-001-the-package-holds-the-constraint-manifest-of-the-pinned-spec-artifact)
from the pinned spec artifact. The step SHALL check the sha256 of the artifact, as the other steps do. When the step
fails, it SHALL leave the committed file as it is.

#### Scenario: CMD-002.01 A generation after the pin moves
- **WHEN** the pin moves to a new artifact, and the developer runs `hatch run generate`
- **THEN** `constraints.json` equals the manifest of the new artifact

#### Scenario: CMD-002.02 A failed step
- **WHEN** the step cannot read the manifest of the artifact
- **THEN** the step exits with a non-zero status, and `constraints.json` is not changed

### Requirement: CMD-003 A manifest with a query form that the evaluator cannot run is not loaded

The evaluator SHALL compile each query of the manifest to a form that it runs, when it loads the manifest. When a query
uses a form that the evaluator does not support, the load SHALL raise an error that names the entry `id` and the
query. The evaluator SHALL NOT skip the query.

#### Scenario: CMD-003.01 Each query of the shipped manifest compiles
- **WHEN** a test loads the shipped manifest
- **THEN** each query of each entry compiles

#### Scenario: CMD-003.02 An unsupported query
- **WHEN** a test loads a manifest in which a target query holds a slice selector, `$[0]['props'][1:3]`
- **THEN** the load raises an error that names the entry and the query
