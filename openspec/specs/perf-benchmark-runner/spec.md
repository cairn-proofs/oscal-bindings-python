# perf-benchmark-runner Specification

## Purpose

Defines the runner that measures this binding with the OSCAL performance benchmark of
`cairn-proofs/oscal-perf-benchmark` and writes a result file that the benchmark accepts.

## Requirements

### Requirement: PBR-001 The runner implements one benchmark commit

The runner SHALL name one commit of the benchmark repository. It SHALL read a clone of the benchmark
that the caller names. It SHALL stop before the first row when one of these is true:

1. The clone is at another commit.
2. A tracked file of the clone has a change.

When it stops, it writes no result file and exits with a non-zero status. The message names the
cause.

#### Scenario: PBR-001.01 Clone at another commit

- **WHEN** the clone is at a commit that is not the commit that the runner names
- **THEN** the runner writes no result file, and its message names both commits

#### Scenario: PBR-001.02 Changed tracked file

- **WHEN** a tracked file of the clone has a change
- **THEN** the runner writes no result file, and its message names the file

#### Scenario: PBR-001.03 Clone at the named commit

- **WHEN** the clone is at the named commit with no change to a tracked file
- **THEN** the result file gives that commit in `benchmarkCommit`

### Requirement: PBR-002 The runner uses only the listed bytes

Before the first row, the runner SHALL compare the size and the SHA-256 of each input file that a
row reads with `inputs/inputs.json` of the clone. When a file is missing or differs, the runner
writes no result file and exits with a non-zero status. The message names the file.

#### Scenario: PBR-002.01 File with another hash

- **WHEN** the file of the input `catalog` in YAML has another SHA-256 than the list gives
- **THEN** the runner writes no result file, and its message names that file

#### Scenario: PBR-002.02 Missing file

- **WHEN** the file of the input `profile-high` in JSON is not in the input directory
- **THEN** the runner writes no result file, and its message names that file

### Requirement: PBR-003 The runner measures fourteen rows

The result file SHALL hold one row for each of these operations and inputs, in JSON and in YAML:

1. `load` of `catalog`.
2. `load-invalid` of `catalog-invalid-early`, `catalog-invalid-late` and `catalog-invalid-many`.
3. `resolve-profile` of `profile-low`, `profile-moderate` and `profile-high`.

The result file SHALL hold no XML row.

#### Scenario: PBR-003.01 Rows of a run

- **WHEN** a run ends
- **THEN** the result file holds 14 rows, 7 in JSON and 7 in YAML

### Requirement: PBR-004 Each row calls the public operations of the binding

The timed call of a row SHALL be:

1. For `load` and `load-invalid`: `parse_oscal` for JSON and `parse_oscal_yaml` for YAML, on the
   bytes of the input.
2. For `resolve-profile`: `resolve_profile` on a profile that the same parse function loaded before
   the timed region, with a resolver that gives the bytes of `catalog` in the format of the row, and
   the timestamp `2026-01-01T00:00:00Z`.

#### Scenario: PBR-004.01 Resolution in YAML

- **WHEN** the runner measures `resolve-profile` of `profile-low` in YAML
- **THEN** the resolver gives the YAML bytes of `catalog` for each URI that the binding reads

### Requirement: PBR-005 Each row follows the measurement rules of the benchmark commit

The runner SHALL measure each row as the `measurement` spec of the named benchmark commit states.
The garbage collector SHALL keep its default settings during a sample. The runner SHALL give a row
a time or a memory value only when the check of its operation passed in the process that took the
samples.

#### Scenario: PBR-005.01 Row in its own processes

- **WHEN** the runner measures a row
- **THEN** one new process takes its samples, and another new process measures its memory

#### Scenario: PBR-005.02 Failed check

- **WHEN** the object model of a `load` row holds another number of controls than the input list
- **THEN** the row has the outcome `check-failed`, and it holds no time and no memory value

### Requirement: PBR-006 A rejection counts only with a load of the same format

A `load-invalid` row SHALL have the outcome `ok` only when the `load` row of the same format has the
outcome `ok`. Otherwise the row SHALL have the outcome `check-failed`, with no time and no memory
value.

#### Scenario: PBR-006.01 Failed load in YAML

- **WHEN** the `load` row in YAML has the outcome `check-failed`
- **THEN** each `load-invalid` row in YAML has the outcome `check-failed`

### Requirement: PBR-007 The constraint value of a load follows the pinned manifest

A `load` row with the outcome `ok` SHALL declare `constraints` as `full` when the spec artifact that
the binding pins is the release that the benchmark names for its constraints. Otherwise it SHALL
declare `constraints` as `partial`, and `checksNote` SHALL name both releases.

#### Scenario: PBR-007.01 Pin of another release

- **WHEN** the binding pins `0.13.0+oscal.1.2.3`, and the benchmark names `v0.14.0+oscal.1.2.3`
- **THEN** a `load` row declares `constraints` as `partial`, and `checksNote` names both releases

#### Scenario: PBR-007.02 Pin of the named release

- **WHEN** the binding pins the release that the benchmark names
- **THEN** a `load` row declares `constraints` as `full`, and it has no `checksNote`

### Requirement: PBR-010 Each row declares the checks of the binding

A row with the outcome `ok` SHALL declare `structure` and `datatypes` as `full`. It SHALL declare
these other values:

1. `load`: `duplicateKeys` is `full`, and `constraints` is as [PBR-007] states.
2. `load-invalid`: `duplicateKeys` is `none` in JSON and `full` in YAML, and `constraints` is `none`.
3. `resolve-profile`: `duplicateKeys` is `full`, and `constraints` is `none`.

#### Scenario: PBR-010.01 Rejected JSON document

- **WHEN** the runner measures `load-invalid` of `catalog-invalid-early` in JSON
- **THEN** `duplicateKeys` and `constraints` are `none`, because neither check starts after the
  schema fault

#### Scenario: PBR-010.02 Profile resolution

- **WHEN** the runner measures `resolve-profile` of `profile-moderate` in JSON
- **THEN** `constraints` is `none`, because the binding checks the schema and not the constraints
  of the catalog and of the result

### Requirement: PBR-008 Each row declares how the binding works

A row with the outcome `ok` SHALL declare `lazy` as `false` and `threads` as 1. A `load-invalid` row
with the outcome `ok` SHALL declare `errorMode` as `all`, and `errorsReported` as the number of
entries of the parse error.

#### Scenario: PBR-008.01 Many faults

- **WHEN** the runner measures `load-invalid` of `catalog-invalid-many` in JSON
- **THEN** `errorMode` is `all`, and `errorsReported` is the number of entries of the error

### Requirement: PBR-009 The runner writes only a result file that conforms to the schema

Before it writes the result file, the runner SHALL validate the file against
`schema/result.schema.json` of the clone. When the validation fails, the runner writes no file,
exits with a non-zero status and names each failure.

#### Scenario: PBR-009.01 Row with too few samples

- **WHEN** a row with the outcome `ok` holds 9 samples
- **THEN** the runner writes no file, and its message names the failure
