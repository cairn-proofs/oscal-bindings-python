# Design

## Context

See [proposal.md - Why](proposal.md#why) for the motivation. These facts come from read-only probes of the binding, of
the store checkout, and of the issue
[#102](https://github.com/cairn-proofs/oscal-bindings-python/issues/102). The pinned artifact is `0.11.0+oscal.1.2.3`.
The cached copy of the artifact on this machine is `0.10.0`, so the manifest facts below come from the store checkout
at the same OSCAL release. The implementation task checks each of them again against the pinned artifact.

1. The manifest `constraints.json` has 319 entries and is 599,045 bytes. The kinds are 194 `allowed-values`, 47
   `is-unique`, 24 `matches`, 22 `index-has-key`, 20 `index`, 7 `has-cardinality`, and 5 `expect`. 233 entries have
   `reportable` true. The 86 others cannot fail. Nine entries have no `id`. 12 ids belong to more than one entry (for example
   `oscal-metadata-prop-name-values` twice), so an `id` does not identify one entry.
2. Each entry holds `context.document`, `context.elements` (a map from an element type name to queries), and `target`.
   The manifest holds 557 distinct query strings, in 111 shapes. These are the only forms:
   1. The root `$`, then name selectors `['x']`, index selectors `[0]`, wildcards `[*]`, and descendant segments
      `..['x']`.
   2. Filters `[?f]`. The filter `f` uses `@['x']` and string literals, with `==`, `&&`, `||`, `!`, parentheses, an
      existence test of a relative query (which can hold a filter), and `match(@['x'], 'pattern')`.
   3. No slice, no negative index, no `!=`, no number comparison, no `search()`, and no function other than `match()`.
3. A target query starts with `$[0]` or `$[?`. A key field query starts with `$[0]`. A test query starts with `$[?`.
   These queries run on an array that holds one node. A document context query starts with `$..` or `$['`. An element
   context query starts with `$[0]` or `$..`, and runs on an array that holds only the element.
4. Each `index` entry has its own `index-name`. One entry is partial, `oscal-ssp-by-component-uuid-index`, and it has
   the member `remote`. Each key field has `target` (a list of queries) and an optional `prefix`.
5. Pydantic-core is a dependency of `pydantic`, and `_datatypes.py` already builds `SchemaValidator` objects with
   `str_schema(pattern=...)` that run in the Rust `regex` engine, which does not backtrack.
6. `_parse_json` validates with `OscalDocument.model_validate_json`, scans for duplicate keys, and returns the
   document. The YAML parsers build JSON text and call it too, so one hook covers the JSON and YAML parse operations,
   the typed parsers, and `OscalDoc`. `validate_oscal` has its own copy of that sequence.
7. `normalized_path(segments, root)` in `_locations.py` writes an RFC 9535 Normalized Path from a tuple of names and
   indexes.
8. `validate_element` builds one `ValidationError(location, message)` for each schema failure. The builders call
   `model_validate` and raise `OscalBuilderError` with Pydantic-shaped entries (`type`, `loc`, `msg`, `input`).
9. The wheel target is `packages = ["src/oscal_bindings"]`, so a data file inside the package ships in the wheel and in
   the sdist (`src` is in `only-include`). The CI drift check runs `git diff --exit-code` on `models.py` only.
10. The store ships a verified evaluator in `evaluator/python/`. It checks documents only, and it checks the `matches`
    entries with a supported pattern only. The issue measured it at 17.7 s for the NIST SP 800-53 rev5 catalog, and
    about 0.25 s for `parse_oscal`.
11. The manifest holds the same element queries for `mapping-collection-mappings` as for its item type `mapping`.

## Goals / Non-Goals

**Goals:**
1. The corpus cases that have `expected-constraints` pass, except the cases of `check-remote-constraints` (#115).
2. One evaluator serves documents, `validate_element`, and the builders.
3. The binding agrees with the shipped evaluator on the documents of the corpus, for the entries that the shipped
   evaluator checks.
4. The evaluation of the NIST SP 800-53 rev5 catalog costs a fraction of one second. The real figure is measured and
   recorded in `PERFORMANCE.md`.

**Non-Goals:**
1. A general JSONPath library. The compiler supports the forms of fact 2 and rejects every other form.
2. A switch to turn off the constraints.
3. Streaming evaluation. The evaluator reads the decoded document.

## Decisions

### D1. The binding has its own compiler and evaluator, and no new runtime dependency

The package gets two private modules in `oscal_bindings/v1/`: a query compiler (`_jsonpath.py`) and the evaluator
(`_constraints.py`). No third-party package is added. The issue decides against copying the shipped evaluator, and
SRF-020 is optional.

Alternatives:
1. Copy `evaluator/python/`. Rejected by the issue: 17.7 s on the NIST catalog, no element check, and six `matches`
   entries skipped.
2. Use a JSONPath package that implements RFC 9535. Rejected. It adds a runtime dependency to a base install that has
   one (`pydantic`). A generic engine runs each of the 557 queries on its own, with no shared index. This change did not
   measure such a package.

### D2. The compiler accepts the forms of the manifest and fails on any other

The compiler turns each query string into a tuple of segments and a filter tree. It decodes the escapes of a string
literal as RFC 9535 defines. A query with a form outside fact 2 raises an error that names the entry `id` and the query
(spec `constraint-manifest-data`). The manifest compiles once, on the first use, and the result is cached for the
process. A first call that races with another call can compile twice, and the result is the same.

The first segment of a target, key field, or test query is read against the array that holds one node. `$[0]` and `$[*]`
select the node. `$[?f]` selects the node when `f` holds. Any other first segment of such a query is an error. A context query is not subject to this rule: an element context query
can start with `$..` (fact 3).

A filter compares only a value that a relative query selects with a string literal. A missing member, or a value that is
not a string, makes the comparison false. An existence test is true when the relative query selects at least one node,
also when the node is `null`.

### D3. A location is a tuple, and the tuple is the order and the identity

The evaluator keeps the location of a node as a tuple of member names (`str`) and indexes (`int`), as the Normalized
Path does. Python compares two tuples segment by segment, a shorter prefix first, a `str` by code point, and an `int`
as a number. That is the order of CNS-026, so the evaluator sorts by the tuple with no key function. Two selections of
one node have the same tuple (CNS-024), so a set of tuples removes duplicates.

For an array that holds one node, the location of a selected node is the location of that node, followed by the part
after `$[0]`. The evaluator runs the segments after the first one with the node at its own location as the start. So the
result needs no rewrite.

The evaluator converts a tuple to a Normalized Path with `normalized_path` only for a failure.

### D4. One walk of the input indexes the nodes

For a document, the evaluator walks the decoded JSON one time, without recursion. It assigns each node an integer in
document order, and it records the end of the subtree of each node. It keeps a map from each member name to the sorted
numbers of the values with that name. A segment `..['x']` from a node then finds the values with the name `x` in the
number range of the subtree by binary search. The parent and the key of each node let the evaluator rebuild a location
tuple on demand, so the walk does not build a tuple for each of the 184,785 nodes of the NIST catalog.

For an element, the evaluator puts the element in a list of one item and walks that list. Each location then starts
with the index 0, as the Normalized Path of CNS-024 requires. An element is small, and the same code walks it. The walk
is iterative because the depth of an element can pass the recursion limit of Python.

The issue measured a prototype of this scheme at 0.36 s for all kinds on the NIST catalog. That prototype is not kept.
The implementation measures the real code and records each kept number in `PERFORMANCE.md`, with GC on and GC off.

### D5. Evaluation order and the rules for each kind

An entry with `reportable` false never produces a failure, and its `id` can be null. Such an entry still joins the
applicable set of an `allowed-values` node (CNS-008): every open entry (`allow-other` true) is not reportable, and an
open entry that lists the value saves the node from a closed entry (CNS-008.01). For an element of type `T`, it also skips each entry that has no element context queries for `T` (CNS-018).

For each entry, the evaluator finds the context nodes with the context queries of the input (union,
each node once, CNS-006), and the target nodes of each context node with the target queries on that node (CNS-007). The
kinds follow the requirements CNS-008 to CNS-016 and CNS-025. These points are binding choices:
1. `allowed-values`: the evaluator first collects, for each target node, the entries whose targets select it. A node
   with a value that is not a string gives no failure of this kind. The schema types each such node as a string.
2. `matches`: a target node that is not a string gives one failure, as CNS-010 states.
3. A key is a tuple of the key field values. When a key field selects several values, each value gives one key, and each
   key that is not in the index gives one failure (CNS-015), for example `$[0]['party-uuids'][*]` of
   `oscal-implemented-requirement-index-metadata-party-uuid`. Each value is tagged with its JSON type, so `1`, `1.0`, and `true` are
   three different values. The evaluator applies the `prefix` before the comparison. A key whose values are all null is
   no key.
4. `index`: the evaluator groups the entries by `index-name`. Fact 4 shows one entry for each name in release 1.2.3.
   A failure carries the `id` of the entry that selected the node.
5. `index-has-key`: the evaluator skips an entry whose index is partial, and it skips every `index` and `index-has-key` entry in
   an element (CNS-018). A document keeps the `index` entries, so a duplicate in a partial index still fails.
6. The evaluator gives at most one failure for one entry at one location, and for one key (CNS-017). A key field that
   selects several values gives one failure for each key that fails, at the location of the failing node.
7. The evaluator returns the failures in the order of D3, and for one location in the order of the entries in the
   manifest. This order is a binding rule (spec `constraint-failure-fields`).

### D6. Patterns run in pydantic-core, with a full-match wrapper

The evaluator builds one `SchemaValidator(core_schema.str_schema(pattern=p))` for each distinct pattern, the pattern of
a `matches` entry, and the pattern of a `match()` call. The pattern text `p` is an I-Regexp. The evaluator rewrites it
to the Rust dialect before it builds the validator:
1. Each unescaped `.` outside a character class becomes `[^\n\r]`, because I-Regexp excludes `\n` and `\r` from `.`,
   and the Rust `.` excludes only `\n`.
2. The result is wrapped as `\A(?:...)\z`, because pydantic-core searches for the pattern, and RFC 9535 `match()` and
   CNS-010 require a full match.

A mismatch raises `ValidationError` in pydantic-core. The evaluator catches it. Mismatches are rare in valid input, so
the cost of the exception is small.

Alternatives:
1. Python `re`. It backtracks. Patterns such as `.*[^ \t\n\r]` of the URI entries can cost a quadratic time on a long
   value. Rejected.
2. Evaluate all patterns with one regex library from PyPI. Rejected: a new dependency.

The six `matches` entries that the shipped evaluator does not check (date, date-time, IPv4, IPv6) run in the same way,
so the binding checks them. Tests for them cite the corpus cases and add their own values.

### D7. Where the evaluator runs

1. `_parse_json`: after the schema validation succeeds and the duplicate-key check passes, the function decodes the
   input with `json.loads` (a `bytes` input is decoded as UTF-8 first), evaluates the document, and raises
   `OscalParseError` when it has failures. The error holds the entries of D8 and the message
   `Failed to parse OSCAL document: <n> validation error(s)`. A schema failure or a limit failure returns before this
   step, so those errors have no constraint entry (PRS-015). `json.loads` gets a `parse_int` that never raises, because
   `json.loads` obeys `sys.set_int_max_str_digits` of the process, and a digit limit of the application must not turn a
   valid input into an exception. The `parse_int` returns an `int`. When the digit limit stops the conversion, it returns a marked number
   type that keeps the digit text. D5.3 tags both as a JSON number, and D8.1 uses the value as the `input` of a numeric
   failure.
   A YAML input for which the YAML layer reported grammar failures (YML-004) does not reach this step: the text of that
   input holds stand-ins that the schema accepts, so the parser raises the error of the YAML layer and the schema, with no
   constraint entry (PRS-015). The step takes a keyword parameter of `_parse_json` for this, or a schema-only helper.
2. `validate_oscal`: the same steps, and it returns `False` for a constraint failure. It catches `OscalParseError`
   already, so it calls the same helper.
3. `validate_element`: after the schema validation succeeds, the function dumps the validated value to JSON shape (alias
   names, no `None`), and evaluates it as an element of the given type. The input element is not evaluated, because a
   Python input can hold values that validation coerced. For a `single-or-many` type, the evaluator uses the queries of
   the item type (CNS-023), and it applies them to each item of a list. The item type is the `BaseModel` member of the
   union that the root model declares, found by introspection, so no name is written by hand. A failure of a constraint
   gets `id`, and a failure of the schema gets `id` `None`.
4. The builders: after `model_validate` succeeds, each builder evaluates the built model as an element of its type
   (`hash`, `back-matter-resource-rlink`, `back-matter-resource`) with the same function, and raises
   `OscalBuilderError` for each failure.

### D8. The shape of a constraint failure

The spec `constraint-failure-fields` states the shape. The design adds these choices:
1. A parse error entry has `type` `constraint_failure`, `location`, `msg`, `input`, and `id`. The `input` is the value
   of the failing node when it is a scalar, and `OscalParseError.OMITTED_INPUT` for an object or an array, so the error
   holds no copy of the document, as the existing entries do.
2. `ValidationError` gets the field `id: str | None = None`, after the existing two fields, so existing positional
   construction keeps working.
3. A builder entry keeps the Pydantic shape. `loc` is the location without its first `$[0]` segment. A constraint
   entry has the extra key `id`.
4. The `msg` is a fixed text for each kind that names the `id`. The tests check the `id` and the `location`, and that the
   `msg` contains the `id`, not the rest of the text.

### D9. The data file, generation, and drift

1. `hatch run generate` gets a fourth step, `scripts/ship_constraints.py`. It reads `constraints.json` from the pinned
   artifact, which `ensure_spec_artifact` has checked against the pinned sha256, and writes
   `src/oscal_bindings/v1/constraints.json` byte for byte. It writes to a temporary file and calls `os.replace`, as the
   post-processor does, so a failure leaves the committed file as it is. `ArtifactPaths` gets the field `constraints`.
2. CI extends the drift check to `git diff --exit-code -- src/oscal_bindings/v1/models.py
   src/oscal_bindings/v1/constraints.json`.
3. A test compares the bytes of the shipped file with the file of the pinned artifact. It fails on a pin move that did
   not run `generate`, before CI does.
4. The `DEVELOPING.md` step "Moving the pin" gets the new file in its list of regenerated files.

The alternative is a Python module that holds the manifest as literals. Rejected. The file would be a second artifact
that a reviewer cannot compare with the store file by eye, and Python would parse 600 KB of source at import. The
alternative of a package data read at run time from the artifact cache is rejected too: the wheel does not hold the
cache, so an installed package would fail (spec `constraint-manifest-data`).

The load reads the file with `importlib.resources`. The evaluator checks that `format` is 1 when it loads. A test checks
that `oscal-release` equals `__oscal_schema_version__`.

### D9a. The test strategies and fixtures produce valid data

The constraints reject data that the schema accepts, so the existing Hypothesis strategies and fixtures must produce data
that conforms to the manifest where a test asserts success:
1. `hex_digests` follows the algorithm of the drawn pair: the strategy draws the algorithm first and the digit count
   from it (`oscal-check-hash-length-*`), or it draws the pair together.
2. The rlinks of `resource_strategy` are unique on `(href, media-type)` (`oscal-unique-resource-rlink-href`).
3. `DIGEST` of `tests/test_builders.py` has the length that its algorithm requires, in each call.

A test does not loosen an assertion to accept invalid data.

### D10. The shipped evaluator is a test oracle

A test copies `evaluator/python/` from the pinned archive into a temporary package, imports it, and joins the six
functions of `docs/evaluator.md`. It compares the `(id, location)` pairs as multisets (`collections.Counter`), as `check_constraints` does, because an id
can repeat at one location. It compares them with those of the binding on each document of
the corpus, and on the NIST catalog and the other large documents of the existing corpus fixtures. The comparison covers
the entries that the shipped evaluator checks. It leaves out the `matches` entries of the six unsupported patterns and
the element operations. The test raises the recursion limit while it runs, and restores it. The binding keeps no copy of
the evaluator, and the traceability record gets no `evaluator` member.

## Risks / Trade-offs

1. [The evaluator is slower than the prototype] → Measure the real code on the NIST catalog before the tests. If one
   evaluation takes more than 1 s on the catalog, stop and report to the user, because the cost then is near the
   price that the issue rejected.
2. [A pin move adds a query form that the compiler lacks] → The load fails with the entry `id` and the query, and a
   test compiles the whole shipped manifest. The pin move then fails in the test run and not in production.
3. [The local evaluator disagrees with the shipped one] → The oracle test of D10 on the corpus and on large documents.
   Each difference is a defect of one of the two, and the test names the entry and the location.
4. [The I-Regexp rewrite of D6 is wrong for a construct] → The rewrite handles `.`, escapes, and character classes. A
   test runs each of the 24 `matches` patterns and each `match()` pattern of the manifest against values that match
   and values that do not, and compares the answer with the Python `re` module on short inputs.
5. [A stricter parse breaks a caller whose documents fail a constraint] → The change is **BREAKING** and the docs say
   so. The contract requires the behavior (PRS-015).
6. [A large failure list costs memory] → Each entry holds a scalar or the sentinel, as the schema entries do. The
   failure count has no limit, as in ELV-004.
7. [The 600 KB data file grows the wheel] → Accepted. The cost is one file, and the drift check covers it.
8. [The oracle test is slow on large documents] → See the open question.

## Migration Plan

1. Land the change on the feature branch for #102 with `generate` run, so the data file is committed.
2. Run `hatch test --all`, then `hatch run release`, before the pull request.
3. Rollback is a revert of the commit. The change keeps no state.

## Open Questions

None. The run time of the oracle comparison was measured. One run of `tests/test_constraints_oracle.py` on Python 3.14
with 16 workers takes 67 s: the SP 800-53 rev5 catalog alone takes 40 s, and the documents of 1,000,000 bytes or less
take 82 s of CPU time in all. So each document of 1,000,000 bytes or less runs on each Python of the matrix (12 s on
Python 3.12), and each larger document runs on Python 3.14 only.
