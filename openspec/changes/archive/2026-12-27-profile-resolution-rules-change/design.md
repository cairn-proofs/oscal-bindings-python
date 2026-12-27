# Design

## Context

See [proposal.md](proposal.md#why) for the motivation. The facts below shape the approach. Each one
was checked in the repository.

1. `_parse_json` in `v1/parser.py` implements every JSON parse, the YAML parse of the derived JSON
   text, and the target parse of reference resolution (`_parse_target` in
   `v1/reference_resolution.py`). On success it runs the duplicate-key scan and then the constraint
   check. On a schema failure it gives the located Pydantic entries. On a limit it gives one limit
   entry and `limit`.
2. `validate_oscal` has its own path: `model_validate_json`, the duplicate-key scan, the constraint
   check.
3. `OscalParseError` has the attribute `limit` (`str | None`). ERT-004 defines the test
   `error.limit is not None`.
4. `build_metadata` in `v1/_profile_assembly.py` raises `OscalResolutionError` for each
   `oscal-version` that is not `[0-9]+.[0-9]+.[0-9]+`, and for each major version other than `1`.
   It reads `oscal_bindings.v1.__oscal_schema_version__` at call time. A test patches that
   attribute (`test_prr_027_the_active_release_is_read_at_call_time`).
5. `_State` of `v1/profile_resolution.py` reads each import target with `check_constraints=False`,
   so PRR-003 holds already.
6. `_strings` and `_named_by` in `v1/_profile_assembly.py` read an insert marker in each string of
   an object, also in a `prop` `value`.
7. `_custom_group` in `v1/_profile_merge.py` copies only the first included group of the same `id`.
8. `_add` in `v1/_profile_modify.py` ignores the `title` of an `add` with a `by-id`.
9. The corpus run of the pin move fails 10 cases, which the rules of
   `tests/support/expected_failures.py` select: 5 `parse` cases with an object in
   `expected-version-property`, and `resolve-profile/custom-two-sources`, `title-inside`,
   `version-bad`, `major-schema-fault` and `marker-prop`. The cases of PRR-003, PRR-029, PRR-033,
   PRR-046 and PRR-051 pass (`corpus.failed` is empty, and no rule selects them).
10. In the pinned catalog schema (`schemas/1.2.3/oscal_catalog_schema.json` of the artifact), the
    members of type `MarkupLine` or `MarkupMultiline` have 8 names: `choice`, `description`,
    `label`, `prose`, `remarks`, `text`, `title` and `usage`. Each of these names has a markup type
    at each place where it occurs, and no other name has a markup type.
11. Of the objects that `_find` returns for a `by-id`, the models `Part` and `Control` have `title`.
    `Property`, `Link`, `ParameterWithSelect` and `ParameterWithValues` do not.

## Goals / Non-Goals

**Goals:**

1. Meet PRS-025 to PRS-027, ERR-002, ERR-010 and the changed profile rules, so that no rule of
   `tests/support/expected_failures.py` and no `KNOWN GAP` record of #147 remains.
2. Keep the cost of a successful parse the same.

**Non-Goals:**

1. `validate_element` gets no version check. An element is not a document, and PRS-025 defines the
   declared version of a document only.
2. A document model that a caller builds with `model_validate` gets no version check. PRS-026
   applies to the parse operations, and `resolve_profile` does not parse a profile value again
   (open point 8 of #147).

## Decisions

### D1. One private module defines the declared version

The new module `src/oscal_bindings/v1/_versions.py` holds PRS-025 for the parsers and for
`resolve_profile`. Source: work item 1 of #147. A module of its own keeps the profile modules free
of parser internals. It holds these functions:

1. `active_release() -> str` gives `oscal_bindings.v1.__oscal_schema_version__`, read at call time.
   Source: fact 4, so the parser and `resolve_profile` use one value.
2. `major_digits(value: str) -> str | None` gives the leading match of `[0-9]+` with its leading
   zeros removed (`"0"` when all digits are zeros), or `None`. It returns a digit string and never
   calls `int`, because `int` raises `ValueError` for more than 4300 digits, and an `oscal-version`
   is an untrusted string of any length. It does not use `\d`, because `\d` matches non-ASCII
   digits. Source: PRS-025 and ERR-001.
3. `differs_in_major(value: str) -> bool` is true when `major_digits(value)` is not `None` and is
   not equal to `major_digits(active_release())`. Equal numbers have equal digit strings.
4. `declared_in_document(doc: OscalDocument) -> tuple[str, str] | None` gives the root key and
   `metadata.oscal_version` of the one body of `doc.root`. The root key is the alias of the one
   field of the wrapper.
5. `declared_in_text(data: str | bytes) -> tuple[str, str] | None` gives the root key and the
   declared version of a JSON text whose validation failed. It runs `model_validate_json` of a probe
   model with `extra="ignore"`. The probe has one optional field for each of the 8 root keys, of
   type `_BodyProbe | None`. `_BodyProbe` has `metadata: _MetadataProbe | None`, and
   `_MetadataProbe` has `oscal_version: str | None` (alias `oscal-version`). The function gives
   `None` when the probe raises `ValidationError` or `ValueError`, when `model_fields_set` does not
   hold exactly one root key, or when a value on the path is `null`. Each probe failure means that
   the input has no declared version. Source: PRS-025 ("exactly one document type", "a string").
   The probe builds no Python object for an ignored member. It costs about 5 ms on the 10.4 MB rev5
   catalog, against about 15 ms for `json.loads`.

The 8 root keys come from the `model_fields` of the 8 wrapper classes of `models.py`, so no name is
hand-written. A unit test checks that they are the `body-field` values of the `document` entries
of `names.json` in the pinned artifact, which PRS-013 names as the root keys.

### D2. The parse check runs after the duplicate-key scan and before the constraint check

In `_parse_json` and in `validate_oscal`, a document that the schema accepts gets the check after
the duplicate-key scan. Source: PRS-027 item 1 needs the duplicate-key verdict, and CNS-017 gives no
constraint result to a document that fails the schema. When `differs_in_major` is true for
`declared_in_document`, `_parse_json` raises with one entry of PEE-003, and `validate_oscal` returns
`False`.

The entry is `{"type": "oscal_version_major", "location": normalized_path((root_key, "metadata",
"oscal-version")), "msg": ..., "input": declared}`. The `msg` is `oscal-version '<declared>' has the
major version <m>, and the active release <release> has the major version <n>`.

On the schema-failure path, `_parse_json` calls `declared_in_text` after `locate_entries`, only when
no entry has the `type` `json_invalid`. When `differs_in_major` is true, it appends the version entry
after the other entries. It does not append the entry when another entry has the same `location`.
Source: PRS-021 item 1, one entry for one value, for example for `2.0.0 `, which also fails the
pattern of `oscal-version`.

### D3. The version property is the attribute `version`, an `OscalDeclaredVersion` or `None`

`OscalDeclaredVersion` is a `typing.NamedTuple` with the members `declared: str` and
`release: str`, in `v1/parser.py`. `OscalParseError.__init__` takes the keyword `version`, with the
default `None`. The attribute follows `limit`: a caller tests `error.version is not None`. Source:
ERT-004 defines the limit property in this form, and ERR-010 makes the two properties alike. A
`NamedTuple` is immutable, compares by value, pickles with no extra code, and needs no dependency.
A `dict` is mutable and has no type. Two attributes give no single `None` test.

`v1/__init__.py`, its `__all__` and the alias module `src/oscal_bindings/parser.py` re-export
`OscalDeclaredVersion`. The record gets an operation entry for it with ERR-010 and PRS-027. Source:
the public API pattern of `AGENTS.md`, and SRF-003 (one entry for each public operation).

### D4. Each raise path of a parse sets `version` by one rule

`version` is `OscalDeclaredVersion(declared, active_release())` when the parse has a declared
version that is not the text `active_release()`, and the path is one of these:

1. The schema accepts the document, and the version check or the constraint check fails. The
   duplicate-key scan passed already.
2. The schema rejects the document, and no entry has the `type` `json_invalid`. When
   `check_duplicate_keys` is true, `_duplicate_key_failure` must give `None` for the text. For this
   call, a `bytes` input is decoded as UTF-8, not as Latin-1. Source: PRS-027 item 1. A Latin-1
   decode does not find two keys that are equal only after an escape, such as `é` and `\u00e9`.
   The scan is safe on the C stack, because the Pydantic parse of the text finished, so its depth is
   within the JSON depth limit.

Each other path gives `None`: a limit (PRS-027 item 3), invalid JSON or invalid UTF-8, a lone
surrogate (pydantic-core gives `json_invalid`, PRS-027 item 1), and the duplicate-key error. The
scan of item 2 runs only when the declared version differs from the active release, so a failed
parse of a `1.2.3` document does not pay for it.

Every error is raised outside an `except` block, as now, so no error holds the `ValidationError`
(PEE-002).

### D5. A document-type mismatch carries the property

`_narrow_document` in `v1/parser.py` and `_check_target` in `v1/reference_resolution.py` set
`version` from `declared_in_document` of the parsed document, by the rule of D4 item 1. Source:
PRS-027 applies to each parse error, and ERT-001 makes a document-type mismatch a parse error.

### D6. A YAML parse uses the property of its derived JSON text

A YAML parse with no scalar failure calls `_parse_json`, so D2 and D4 apply with no new code. When
the YAML loader has scalar failures, `_failure` in `v1/extensions/_yaml_loader.py` takes the
`version` of the inner `OscalParseError`. When the inner parse succeeds, it takes the property of
`declared_in_document` of the result. Source: open point 5 of #147. The derived JSON text has no
duplicate key and no lone surrogate.

### D7. `resolve_profile` turns a parse error of another major version into a resolution error

`_read_import` in `v1/profile_resolution.py` catches `OscalParseError` around the call of
`_resolve_import_owner`. When `exc.version` is not `None` and `differs_in_major(exc.version.declared)`
is true, it raises `OscalResolutionError` after the `except` block, so the error has no cause and no
context (PSL-006). Each other parse error propagates as now. Source: PRR-041.

The exceptions of PRR-041 (a limit, a duplicate key, a lone surrogate) are exactly the paths of D4
that give no property. A YAML failure that gives no parsed value gives no property too, so its parse
error stays. Source: open point 6 of #147. The message names the declared version and the active
release.

`build_metadata` keeps the major check for each value of `versions`, with `major_digits`. That check
covers a profile that the caller gives as a parsed value, because no parse ran for it. Source:
PRR-041.01, PRR-041.03 and open point 8 of #147.

### D8. PRR-027 compares only comparable values

`_parse_version` in `v1/_profile_assembly.py` becomes `_comparable`, with the pattern
`^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\Z`. `build_metadata` first raises
`OscalResolutionError` for each value that `differs_in_major`. It then takes the highest comparable
value (the parts compare by `(len(part), part)`, which is numeric order because the pattern allows no
leading zero, and no part is converted with `int`), the active release when no value is comparable, and the active release when the highest is
more recent. A value that is not comparable is no longer an error. Source: PRR-027.

### D9. A markup value is a string under one of 8 member names

`_profile_assembly.py` holds `_MARKUP_KEYS = frozenset({"choice", "description", "label", "prose",
"remarks", "text", "title", "usage"})`. `_strings` gives `(text, markup)` pairs. A string is a markup
value when the nearest member name above it, through arrays, is in `_MARKUP_KEYS`. `_named_by` reads
an insert marker only in a markup value, and a `#` reference in each string. Source: PRR-053 and
PRR-038.

A unit test derives the set from the pinned catalog schema of fact 10. It also checks that no member
name has a markup type at one place and another type at another place. A pin move that breaks the
key rule then fails the test. Two alternatives were rejected. A data file from `generate` adds a
pipeline step for one set. A type marker in the models changes the generated `models.py`.

### D10. The `title` of an `add` with `by-id` applies to a part or a control

In `_add`, for `starting` and `ending`, a `title` that is not `None` replaces the `title` of the
target when the array of the target is `parts` or `controls`. For `before` and `after`, and for a
target in `params`, `props` or `links`, the operation ignores it. Source: PRR-052 and fact 11. A
unit test checks fact 11 with the `model_fields` of the models.

### D11. A custom group copies each included group of its `id`

`_custom_group` loops over each `(source, candidate)` pair in import order and then document order,
in place of `next`. For each pair, it replaces `title` and `class` when the included group has them,
appends the arrays, and adds the loose params of the group to `held`. Source: PRR-032.

### D12. No code for PRR-003, PRR-029, PRR-033, PRR-046, PRR-051 and CNS-017

Their corpus cases pass (fact 9), and their statuses are `implemented` already. Source: open point
1 of #147. A new test in `tests/test_constraint_failures.py` checks that a catalog of another major
version that also fails a manifest entry has only the version entry (CNS-017).

### D13. Tests that change and tests that are new

1. `test_prr_027_a_version_that_is_not_numeric_is_a_resolution_error` becomes a test that the five
   values resolve, with the `oscal-version` `1.2.3` (PRR-027.04). Source: work item 5 of #147.
2. `test_prr_041_a_major_version_that_differs_is_a_resolution_error` (PRR-041.01) and the last
   assertion of `test_prr_027_the_active_release_is_read_at_call_time` give a profile with another
   major version. `parse_oscal` now rejects it, so these tests give the profile as
   `OscalDocument.model_validate` of the dict. `tests/support/profiles.py` gets a keyword
   `parsed: bool = True` on `resolve_model` and `resolve` for this.
3. `tests/test_conformance.py`: `_version_property` gives `None`, or `{"declared": ...,
   "release": ...}` from `error.version`.
4. `tests/support/expected_failures.py`: both functions return `{}`, and the module docstring
   states that no rule is active. The two rule tests of `tests/test_corpus_runner.py` check that
   both functions give `{}` for their synthetic cases.
5. `tests/test_binding_record.py`: the status test expects 189 statuses (186 `implemented`, 1
   `not-implemented`, 2 `not-offered`), with `implemented` for PRS-025, PRS-026, PRS-027, PRR-052
   and PRR-053.
6. New tests cite PRS-025.01 to PRS-025.03, PRS-026.06, PRS-027.06, PRR-027.05, PRR-027.06,
   PRR-041.03, PRR-041.05 and PRR-053.01 with `@pytest.mark.spec`. PRR-027.07 and PRR-041.01 have a
   citing test already. The marker takes only scenarios of the pinned artifact, so the tests of
   ERT-006.01 to ERT-006.05, PEE-003.01 to PEE-003.03 and PSL-006.05 name their scenario in the
   docstring, as the tests of PSL-006 do now. The limit scenarios use the JSON depth limit: an array
   of 250 nested arrays in an unknown member.

### D14. The record, the documents and the measured cost

1. Record: `implemented` for PRS-025, PRS-026, PRS-027, PRR-052 and PRR-053. Citations: PRS-025,
   PRS-026 and PRS-027 for `parse_oscal`, `parse_oscal_file`, `parse_oscal_yaml`,
   `parse_oscal_yaml_file` and `OscalDoc`. PRS-026 for `validate_oscal`. PRS-027 for
   `OscalParseError`. PRR-052 and PRR-053 for `resolve_profile`, after PRR-051. The new entry
   `OscalDeclaredVersion` with ERR-010 and PRS-027. The binding checker with `--write --results`
   then writes the corpus result and the badge.
2. Documents: `docs/errors.md`, `docs/parsing.md`, `docs/yaml.md`, `docs/profile-resolution.md`,
   `DEVELOPING.md`, `AGENTS.md` (outside the markers of the contract store block) and
   `.agents/summary/` state the new behavior.
3. Cost: `AGENTS.md` requires that `docs/PERFORMANCE.md` states each moved number with before and
   after values, GC on and off. A new section "Declared version check" gives the median of 15 runs
   of `parse_oscal(bytes)` for the rev5 catalog, for the catalog without `metadata`, and for the
   catalog with an unknown member of the body (it declares `1.2.2`, so the scan of D4 item 2 runs).
   The section states its method, a small script around `parse_oscal`, as the sections "Error path"
   and "Duplicate-key check" do. The OSCAL performance benchmark runs again, because its
   `load-invalid` rows take the failure path. Its script needs a committed `src` tree.

## Risks / Trade-offs

1. A failed parse costs more. The probe adds about 5 ms on the 10.4 MB catalog, and the scan of D4
   item 2 about 15 ms when the declared version is not `1.2.3`. → `docs/PERFORMANCE.md` states the
   measured values. A successful parse adds one attribute read.
2. A document of another major version no longer parses, and a non-comparable `oscal-version` no
   longer stops `resolve_profile`. Both changes are breaking. → `docs/parsing.md` and
   `docs/profile-resolution.md` mark them as breaking changes, as `docs/parsing.md` does for the
   constraint check.
3. The key rule of D9 depends on the OSCAL release. → The test of D9 fails on a pin move that breaks
   it.
