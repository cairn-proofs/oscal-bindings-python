# Design

## Context

See [proposal.md - Why](proposal.md#why) for the motivation. These facts come from read-only probes of the current
binding and from the pinned artifact `0.10.0+oscal.1.2.3`.

1. `parse_oscal` calls `OscalDocument.model_validate_json`. The JSON parser of pydantic-core keeps the last member of a
   duplicate key and gives no signal. Pydantic has no option to change this. A probe of
   `{"catalog":{"uuid":"a","uuid":"b"}}` gave one error about the value `"b"`, and none about the duplicate.
2. A lone surrogate escape already fails validation, and a surrogate pair already parses. The corpus cases
   `parse/lone-high-surrogate`, `parse/lone-low-surrogate`, and `round-trip/surrogate-pair` pass today and are not in
   `tests/support/expected_failures.py`.
3. `json.loads` with `object_pairs_hook` decodes the escapes of a key before it calls the hook. A probe detected
   `{"name":1,"\u006eame":2}`. It also accepted each input that Pydantic accepted in the probe: `NaN`, `Infinity`, and
   the number `1e999`. It accepted a document nested 200 levels deep and an integer of 4,300 digits. These are the two
   JSON limits.
4. A Pydantic location holds labels that are not OSCAL names: the document wrapper class name, the class name of a
   union member, and other labels such as `constrained-str`, `enum[HashAlgorithm]`, and `list[Mapping]`. The open-enum
   fields and the single-or-many element `mapping-collection-mappings` write the last three.
   Where no distinguishing property selects a union member, Pydantic gives one entry for each member, at the same node.
5. The entries of the JSON path come from `e.errors()` of Pydantic. `select_branch_errors` and `_name_root_keys` read
   `loc` of these entries. The entries of the YAML layer come from `_entry` in `_yaml_loader.py`. They hold a plain JSON
   path in `loc`.
6. `validate_element` builds `ValidationError(path, message)`. `path` joins the segments of `loc` with a dot, and is `/`
   for the empty location.
7. The design of the pin move records that a prototype of the conversion matched the `expected-locations` of all 30
   cases.
8. A prototype of D2 gave these results. The prototype is not part of the
   change.
   1. All 30 corpus cases with `expected-locations` match.
   2. A sweep replaced each node of each valid corpus JSON document under 60 KB with 5, `true`, and `"xxx"` (4,789
      mutations). Each mutation that made the document invalid gave exactly one entry, at the mutated node.
   3. The sweep also replaced each node with `{}`, `[]`, and `null`, deleted each member, and added the members `zzz`,
      `Metadata`, and `Control` to each object. Each location named a node that exists in the mutated input. Each added
      member gave one entry, at the object that holds it.
   4. All 244 element types, validated with 5 and with `true`, gave exactly one failure at `$[0]`.
   5. Without step 2 of D2, an unknown member in a party gave two entries, and a list-form
      `mapping-collection-mappings` element gave an extra entry at `$[0]`.
   6. Step 2 only merged entries of different union members. No entry of one member was merged.
   7. Deleting `include-all` from a control selection gave two entries at the same location, one for each branch. This
      follows PRS-014: an object with no distinguishing property keeps the entries of every branch.
9. `DEVELOPING.md` rejects a pre-scan of the JSON text that runs in Python, because of its cost on each valid input.
   The check of this change uses the JSON scanner in C of the standard library.

## Goals / Non-Goals

**Goals:**

1. Each corpus case with `expected-locations`, and the five JSON cases of acceptance item 1 of issue #101, pass with no
   expected failure.
2. One conversion from a Pydantic location to a Normalized Path serves the JSON parsers, the YAML parsers, and
   `validate_element`.
3. The duplicate-key check does not change the error that a document with a schema fault or a limit fault gets today.

**Non-Goals:**

1. The manifest identifier of a constraint failure. Issue #102 owns it.

## Decisions

### D1: Check duplicate keys with `json.loads` before Pydantic validates, and use the result for an accepted document

`parse_oscal` and `validate_oscal` call `json.loads(text, object_pairs_hook=...)`. The hook receives the decoded
`(key, value)` pairs of one object. It raises when two keys are equal, and it returns `None` in other cases, so the scan
does not build the dicts of the document. In `parse_oscal` the scan runs before `model_validate_json`, and the parser
keeps its result. The parser uses the result only when Pydantic accepts the document. A hit then raises
`OscalParseError("Invalid JSON: an object has two members with the same key")` with no entries. The message does not
quote the key, so a large key cannot make the error hold a large part of the input. `validate_oscal` validates first,
and returns `False` for a hit. The typed parsers, the file parsers, and `OscalDoc` call `parse_oscal`, so they inherit
the check. The YAML parsers do not run the scan, because the YAML reader rejects a duplicate key itself, so the JSON
text that it builds has none.

1. A document with a duplicate key and a schema fault gets the schema entries and no duplicate-key error. The input is a
   parse error in both cases, and the contract requires nothing more. Pydantic validated the last member of the
   duplicate, so the entries describe the document that the last member leaves.
2. A document over a JSON limit gets the limit error as before, because the scan result is not used for a rejected
   document. A scan of a document that is nested far deeper than the limit can raise `RecursionError`. The scan catches
   it and records a failure, and the failure is not used for a rejected document.
3. The scan builds no number. It passes `parse_int`, `parse_float`, and `parse_constant` callables that return `None`.
   Without them, `json.loads` converts each integer with `int()`, which obeys `sys.set_int_max_str_digits`. Pydantic
   does not obey it, so a valid document would fail under a lower setting.
4. The scan fails closed. A `ValueError` or a `RecursionError` from the scan is a failure with the message
   `Invalid JSON: the check for duplicate keys did not finish`, so the check never raises an exception outside the error
   contract. A test makes the scan raise to reach this branch. A test that lowers the recursion limit does not reach it
   on Python 3.12 and later, because the C scanner counts its own recursion.
5. The scan decodes `bytes` as Latin-1, not UTF-8. The text then has one byte for each character. The catalog has
   non-ASCII characters, and a UTF-8 decode needs two bytes for each character of the whole text. The Latin-1 text is
   half the size, and the scan is faster. The result is the same for an accepted document, because each key of such a
   document is a field alias, and each alias is ASCII. A key with another character belongs to a document that fails
   the schema, and the parser does not use the result for it.
6. The scan runs before the validation, so it frees its memory before the model exists. The peak is then the larger of
   the two, which is the peak of the model. A scan after the validation adds the text of the scan to the model, and
   measured +31 MB for the catalog.
7. The cost is a second parse of each input, in C. Task 5.1 measures time and peak memory, for JSON and for YAML input,
   with `scripts/bench_serialization.py` and `scripts/bench_memory.py` and records the numbers in `PERFORMANCE.md`.
   Because the scan runs before the validation, a document that fails the schema pays for it too.

Alternatives:

1. Scan after validation, on UTF-8 text. This was the first design. Rejected after measurement. It added 31 MB to the
   peak of the catalog, because the text of the scan and the model were in memory together.
2. A tokenizer in Python that finds duplicates without building values. Rejected. It is slower than the scanner in C and
   needs its own escape decoding.

### D2: Convert locations in one private module

A new module `v1/_locations.py` holds the conversion. It takes the Pydantic `type` and `loc` of each entry of one
validation, and returns one Normalized Path for each fault. The steps run in this order:

1. Remove the labels. A label is a string segment that is not a field alias of the generated models. Pydantic writes
   labels for the document wrapper, for each union member (a class name, `constrained-str`, `enum[<Enum>]`, or
   `list[<Model>]`), and for other nodes. The last segment of an entry of the type `missing` or `extra_forbidden` is a
   member name, so step 1 keeps it, also when it is not an alias.
2. Give each fault one entry. Entries of one validation that have the same path after step 1 are one fault. Keep the
   first, with its `type` and `msg`. Entries with different member names stay separate, so two missing members of one
   object are two faults. Then, at a node where one union member gives an entry at the node itself (a `model_type` or `list_type`
   entry) and another member gives entries below it, drop the entry at the node itself. The second member accepted the
   shape of the value, so the first entry is not a fault of the value.
3. For the types `missing` and `extra_forbidden`, remove the last segment. The failing node is the object that holds the
   member.
4. Join the segments: `$`, then `['name']` for a string and `[n]` for an integer. Escape a name as RFC 9535 states: `'`
   as `\'`, `\` as `\\`, and the control characters U+0008, U+000C, U+000A, U+000D, and U+0009 as `\b`, `\f`, `\n`,
   `\r`, and `\t`. Each other control character is `\u00xx` in lower case.
5. The location of an element failure is the same path with `[0]` after `$`. An item of a list element has its own
   index: the item 1 of a list element gives `$[0][1]`.

The segments that come from Pydantic are field aliases, and no alias holds a `'`, a `\`, or a control character.
The YAML layer puts keys of the input in a path, so step 4 escapes names.

Alternatives:

1. Remove only the class names of `models`. Rejected. The labels `constrained-str`, `enum[...]`, and `list[...]` stay in
   the path of an open-enum field and of a list element. The path then names a node that the input does not have.
2. Walk the input beside `loc`, as `select_branch_errors` does, and drop each segment that is not a key. Rejected. It
   needs the parsed input, which costs a second parse on each failing document. The aliases are known without it.
3. Keep both `loc` and `location`. Rejected. The two fields would carry the same fact in two forms, and they could
   drift apart.

Verification:

1. A test asserts that no field alias holds `'`, `\`, or a control character, and that no alias equals a label that
   Pydantic writes (`str`, `constrained-str`, a class name of `models`, `enum[...]`, or `list[...]`).
2. One test converts each entry of each invalid corpus document and of each element of the corpus. It fails when a
   segment that is not an alias of a field remains in the path.
3. Guard inputs that the corpus does not hold: an open-enum fault (`algorithm: 123`), a list-form
   `mapping-collection-mappings` element, a value that fails three union members (a task `timing` of 5), and an unknown
   member whose name is a class name (`Metadata`). Each guard gives one entry at the location of the value, or of the
   object that holds the unknown member.

### D3: Build the entry in the parsers, after the branch selection

`parse_oscal` keeps its order: `_name_root_keys`, then `select_branch_errors`, then `_omit_container_inputs`. Both
read `loc` of the Pydantic entry, so `_branches.py` keeps reading `loc`. A last step runs D2 and replaces `loc` and
`url` with `location`. The entry for a JSON limit and the `oscal_document_type` entry get `location` `$`.

The YAML layer builds its own entries with `_entry` in `_yaml_loader.py`. They hold a plain path of the input, which
includes the entries for a YAML limit. `_entry` converts the plain path with step 4 of D2, and a YAML limit entry keeps
the path of its node. The entries that the YAML path gets from Pydantic go through the same last step as the JSON path.

`validate_element` runs `select_branch_errors` on the entries, converts the locations with D2, and builds
`ValidationError(location, message)`. The branch for an exception that is not a Pydantic error uses `$[0]`.

The entries of `OscalBuilderError` stay as they are. They are not parse entries and not element failures.

### D4: Entry fields

The entry keeps `type`, `msg`, `input`, and `ctx`, and adds `location`. A limit entry keeps `line` and `column`. The
removal of `url` follows from the removal of `loc`: both fields are Pydantic details, and `location` replaces the
purpose of `loc`.

### D5: The runner and the records

1. `tests/test_conformance.py` already reads `location` of each entry. The rules 2 and 3 of
   `tests/support/expected_failures.py` and their constants are removed. Rule 1, for `expected-constraints`, stays.
2. Tests that cite scenarios use `@pytest.mark.spec`. Scenarios that the corpus cites need no test. New tests cover
   PRS-020.03, PRS-023.04, PRS-021.04, PRS-022.01, ELV-006.01 to ELV-006.04, and ERR-004.06 and ERR-004.07 where the
   corpus does not cite them.
3. `openspec/traceability.json` already lists PRS-020, PRS-021, PRS-022, and PRS-023 for the parse operations. The task
   list checks the entries for `validate_element`, `validate_oscal`, and `OscalDoc`.

## Risks / Trade-offs

1. [A second parse of each input] → The scanner is in C and returns no objects. The scan runs before the validation and
   decodes `bytes` as Latin-1, so it adds no memory to the peak. Task 5.1 measures time and memory and records them.
2. [A caller reads `loc`, `url`, or `path`] → The change is marked **BREAKING**. The README, `docs/errors.md`, and the
   release notes name the new field.
3. [A new schema adds a field alias that equals a label, or breaks the escape rule] → The tests of D2 fail at the pin
   move.
4. [A Pydantic release writes a label that D2 does not remove, or changes the entries of a union] → The corpus test and
   the guard inputs of D2 fail. The lock pins the version in CI.
5. [Step 2 of D2 drops an entry that is a fault] → The rule drops only entries with the same path, and the shape entry
   of a member that another member contradicts. The guard inputs of D2 check both.

## Migration Plan

One pull request. The change needs no data migration. A caller replaces `entry["loc"]` with `entry["location"]` and
`failure.path` with `failure.location`. Rollback is a revert of the pull request.
