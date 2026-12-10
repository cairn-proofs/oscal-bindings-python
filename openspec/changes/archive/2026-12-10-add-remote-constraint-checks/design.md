# Design

## Context

See `proposal.md` for the motivation. The pinned artifact (`0.11.0+oscal.1.2.3`) supplies CNS-014, CNS-015, and CNS-027
to CNS-030, the entry `oscal-ssp-by-component-uuid-index` with its `remote` member, and 11 `check-remote-constraints`
corpus cases. Read these from the pinned archive in `vendor/` (extracted in `tests/.corpus_cache/`), not from the
working tree of the contract store clone. That clone is at a later tag (`v0.12.0+oscal.1.2.3`).

The binding already has these parts:

1. `v1/_constraints.py` (#102). `compile_manifest` builds an `Entry` for each manifest entry and reads `partial`, but
   it ignores `remote`. `_Run` evaluates one document. `_Run.run` skips the `index-has-key` entries of a partial index
   (CNS-015). `_Index.keys` holds the keys of an index, and `_Index.groups` holds the nodes for each key.
2. `v1/reference_resolution.py` (#113). `resolve_document_link(document, reference, base_uri, resolver)` implements
   REF-016. The private helpers `_document_wrapper`, `_json_value`, and `_check_base_uri` read a document and check a
   base URI.
3. `tests/test_conformance.py` has `_check_remote_constraints`. It calls
   `ob.check_remote_constraints(document, base_uri, resolver, strict)` and compares the `id` and `location` of each
   result item. A rule in `tests/support/expected_failures.py` makes each of the 11 cases a strict expected failure.
4. `ValidationError` in `v1/extensions/validate_element.py`. It holds `location`, `message`, and `id`.

The only entry with a `remote` member is `oscal-ssp-by-component-uuid-index`. Its link queries select the `link` objects
with the `rel` `system-security-plan` in the leveraged authorizations. Its target queries select the `by-component`
objects of the leveraged plan.

## Goals / Non-Goals

**Goals:**

1. Meet CNS-014, CNS-015, CNS-027 to CNS-030, and RCS-001 to RCS-005.
2. Pass the 11 `check-remote-constraints` corpus cases, including `expected-requests`, with no expected failure.
3. Keep `_constraints.py` free of any resolver. The resolver code stays in the new module.

**Non-Goals:**

1. Offer a file or HTTP resolver, or follow a document link of a resolved target (CNS-029).
2. Return the failures of any other entry than the `index-has-key` entries of an index that reads another document.
   The parse operations already report the others.
3. Cache a target across links. Each link gives one resolver call.
4. Add a runtime dependency.

## Decisions

### D1: One public function in a new module

Add `v1/remote_constraints.py` with `check_remote_constraints(document, base_uri, resolver, strict)`. Re-export it from
`oscal_bindings.v1`, add it to `__all__`, and add it to the published-surface snapshot in
`tests/support/version_package.py`. The top-level package takes `__all__` from `v1`, so it needs no edit. Import the
helpers of `reference_resolution` and `ValidationError` in the way that `profile_resolution.py` imports its helpers.

Alternative: put the function in `reference_resolution.py`. Rejected: that module is about references, and it is 787
lines. Alternative: put it in `_constraints.py`. Rejected: that module would then import the resolver code, and a test
could no longer run it with a manifest alone.

### D2: `_constraints.py` stays free of resolvers: it takes a loader callback

`_constraints.py` gets two additions and no import of the reference code.

1. Compile `remote`. Add `Remote(links: tuple[ArrayQuery, ...], targets: tuple[ArrayQuery, ...])` and the field
   `remote: Remote | None` to `Entry`. The compiler builds both tuples with the `array` helper of `compile_manifest`,
   so an unsupported form raises `QueryError` with the entry `id` and the query (CMD-003). Add the remote queries to
   `_segment_holders`, so that `descendant_names` holds the names of the `..['by-components']` segment of the target
   query, and the tree of a target records those nodes. A manifest entry of kind `index` with `partial` and no `remote`, or
   with `remote` and no `partial`, raises `ManifestError`. The manifest schema forbids both for `index` entries only. An
   `index-has-key` entry has `partial` and never `remote`, so the guard does not apply to it. It protects a test manifest.
2. Add `check_document_remote(document, load, unresolved, manifest=None)`. `load` is a callable that takes the location
   tuple of one document link and returns the value of the root key of the resolved target, or raises. `unresolved` is
   a tuple of exception types: a `load` that raises one of them leaves its link unresolved. Any other exception
   propagates. The function returns `list[Failure]`. It does not know what a resolver is.

The steps of `check_document_remote`, for the document value `document`:

1. Make `run = _Run(document, None, manifest)`.
2. For each `index` entry with `remote`, find the links: for each node of `run.contexts(entry)`, select
   `run.tree.select_array(q, node)` for each link query, and join the results. Take the locations of the links with
   `run.location`.
3. Sort the pairs `(location, entry)` by location. This is the order of CNS-026, and it makes "the first such link" of
   CNS-030 exact. If two entries select the same location, call `load` once for that location.
4. For each link in that order, call `load(location)`.
   1. On success, make `sub = _Run([body], None, manifest)`. For each entry that selected the link, select its target
      nodes with `sub.tree.select_array(q, 1)` for each target query. Node 1 of the tree of `[body]` is the body, so the
      query `$[0][...]` runs on an array that holds only the body (CNS-027). For each node, add each key of
      `sub.keys(entry, node)` to `run.index(name).keys`. Do not add to `_Index.groups` or `_Index.owners`, so the remote
      node gives no failure of its own (CNS-029).
   2. On an exception of a type in `unresolved`, add the `index-name` of each entry that selected the link to the set
      `incomplete`, and continue with the next link. Any other exception propagates, and so does each exception when
      `unresolved` is empty (strict mode). The next links still get read, so the resolver sees each link
      (CNS-030.05).
5. For each `index-has-key` entry with a name in `manifest.partial_names` and not in `incomplete`, run `run.has_key`.
   The partial `index-has-key` entry of the shipped manifest (`oscal-by-component-uuid-index`) has `reportable: false`,
   because the parse operations cannot see the remote keys. `_Run.fail` drops the failures of such an entry. The remote
   path must report them (CNS-028.02, CNS-028.03). Give `_Run` a flag `include_unreportable`, default false, that `fail`
   reads in place of `entry.reportable`. Only `check_document_remote` sets it. The `_Run.seen` deduplication stays.
   One unresolved link of an index silences the failures of all entries of that index, also when another link of it
   resolved (CNS-030.05).
6. Order `run.found` as `_result` does. Refactor `_result` to take the list of `(entry, node)` pairs, so that
   `run.run()` and the remote path share the ordering code.

A document of a type that has no leveraged authorization has no links. Step 4 then makes no call, and step 5 gives the
failures from the local keys alone (CNS-028.03).

Alternative: make `_Run` call the resolver. Rejected: it couples the evaluator to resolution and makes the unit tests
need a resolver. Alternative: resolve all links first and pass a list of bodies. Rejected: strict mode needs to stop at
the first error, and a list would read each link before the first error shows.

### D3: The public function reads links through `resolve_document_link`

`check_remote_constraints` does these steps, in this order:

1. `isinstance(strict, bool)` or `TypeError` (RCS-003). `strict` is checked first, so no read happens for a bad call.
2. `wrapper = _document_wrapper(document)`. This raises `TypeError` for a value that is not a document (RCS-002).
3. `_check_base_uri(base_uri, OscalReferenceError)`. This runs for every document type and for `strict` set or not
   (RCS-005, CNS-030).
4. `value = _json_value(wrapper)`: the JSON-shaped dict with alias keys, as `resolve_document_link` uses.
5. Define `load(location)`:
   `target, _ = resolve_document_link(wrapper, normalized_path(location), base_uri, resolver)`, then return the value of
   the one root key of `_json_value(target)`.
6. Call `check_document_remote(value, load, unresolved)`. `unresolved` is `()` when `strict` is set. Otherwise it is
   `(OscalParseError, OscalReferenceError, OscalIntegrityError, OSError)`. `OSError` covers `FileNotFoundError` and
   `OscalReadError`. `OscalAccessError` and `TypeError` are not in the tuple: the link queries select only valid
   document links, so such an error is a defect of the binding and must show.
7. Build the result: `ValidationError(id=failure.id, location=normalized_path(failure.location),
   message=failure_message(failure))` for each failure (RCS-004).

The reuse of `resolve_document_link` gives REF-016 and the error classes of RSL-004 without new code. It also reads the
target with the full parse, so a leveraged plan that fails its own constraints is an unresolved link
(`OscalParseError`). Both the corpus and the contract say "parsed target" for REF-016, and this binding's
`resolve_document_link` already parses so. The design keeps that behavior and adds no flag.

Alternative: a private variant of `resolve_document_link` that reads the schema only, as `resolve_profile` does.
Rejected: the contract does not ask for it, and it would make the two operations give different results for one
target.

### D4: The result type is the existing `ValidationError`

The result is `list[ValidationError]` from `v1/extensions/validate_element.py`. It has the three fields that the corpus
runner reads (`id`, `location`, `message`), and callers of `validate_element` already know it. Rewrite its docstring (`validate_element.py:55-68`) to cover both operations: for `validate_element`, `location` starts with `$[0]`; for `check_remote_constraints`, it is the path from the document root. A new public type would
add API for no new field. `location` is the Normalized Path from the document root, as in the entries of a parse
error. Import `ValidationError` at module level in `remote_constraints.py`. `v1/__init__.py` imports
`remote_constraints` after `extensions`, so no import cycle appears.

### D5: Removal of the expected failure and the known gap

1. In `tests/support/expected_failures.py`, remove rule 1 and the constant `REMOTE_CONSTRAINTS_ISSUE`. Keep the
   function `expected_failures` and its use in `tests/test_conformance.py`, with no rules. Update the module docstring.
   Update `tests/test_corpus_runner.py`: the rule test then expects an empty mapping, and the adapter tests that name
   `check_remote_constraints` stay.
2. In `tests/support/spec_not_applicable.py`, remove `CNS-027.01` and `CNS-027.02`. Both get tests (task 2.3).
3. `test_case_detail` keeps no item for `check-remote-constraints`: `test_case` already compares each `id` and
   `location` pair.

### D6: The record

Add the entry `check_remote_constraints` to `openspec/traceability.json` with `CNS-015`, `CNS-027`, `CNS-028`,
`CNS-029`, `CNS-030`, and `REF-016`. Set `CNS-015` and `CNS-027` to `CNS-030` to `implemented`. `CNS-014` is already
`implemented`. Write the corpus result: 546 cases, none failed, none expected. Refresh `badge` with the pinned binding
checker and `--write`. The new capability needs the prefix `RCS` in `openspec/spec-ids.yaml` with `next: 6`, set in
the archive commit.

## Inputs and errors

| Input | Rule | On failure |
|---|---|---|
| `document` | Required. `OscalDocument` or one of the 8 wrappers. | `TypeError`, no log. |
| `base_uri` | Required. `str` or `None`. An absolute URI that [REF-002] accepts. | `OscalReferenceError`, before any read. |
| `resolver` | Required. Callable as RSL-001 states. | Not checked at the call. A bad result is `OscalReadError` at the first read (RSL-004). |
| `strict` | Required. `bool`. | `TypeError`, before any other check. |

The operation logs nothing. Each error reaches the caller, as in the other reference operations.

| Failure | Recoverable | Strict not set | Strict set |
|---|---|---|---|
| Base URI rejected | No | `OscalReferenceError` | `OscalReferenceError` |
| Resolver raises `FileNotFoundError` | Yes | Link skipped, index silent | `FileNotFoundError` |
| Resolver raises another exception | Yes | Link skipped, index silent | `OscalReadError` chained |
| Target is not a system security plan | Yes | Link skipped, index silent | `OscalDocumentTypeMismatchError` |
| Target bytes are not valid OSCAL | Yes | Link skipped, index silent | `OscalParseError` |
| Hash of a resource does not match | Yes | Link skipped, index silent | `OscalIntegrityError` |
| Relative `href` and no base URI | Yes | Link skipped, index silent | `OscalReferenceError` |
| `OscalAccessError` from the link | No | Raised | Raised |

The invariant "an index with an unresolved link gives no failure" is owned by `check_document_remote` (step 5 of D2),
because that function knows the index names. The invariant "no remote node gives a failure" is owned by the same
function, by adding to `keys` only. The invariant "no link of a target is read" holds because the function never runs
the link queries on a target.

## Edge cases

1. Two links with one unresolved: the resolver sees both, and no failure shows (CNS-030.05).
2. Two links, strict set: the first error in location order raises, and the resolver does not see the second link
   (CNS-030.06). The corpus case has no `expected-requests`, so the runner does not compare the requests.
3. A local node and a remote node with one key: no failure, because the remote key joins the index (CNS-029.01).
4. A remote node with a key that two remote nodes share: both add the same key to a set. No failure.
5. A catalog or a plan with no leveraged authorization: no link, no resolver call, an empty list or the local failures
   (CNS-028.03, RCS-002).
6. A `link` with `href` `#` and a `uuid`: `resolve_document_link` reads the back-matter resource (REF-016.02).

## Testing

Unit tests, with no resolver:

1. `tests/test_constraints.py`: `compile_manifest` reads `remote` (CMD-003 on a remote query with a slice selector, and
   `ManifestError` for `partial` without `remote`). The link queries and the target queries of the shipped entry select
   the nodes of CNS-027.01 and CNS-027.02. `check_document_remote` with a fake `load` covers CNS-029 and CNS-030 on
   small manifests, including the order and the one-unresolved-link rule.

Integration tests, with the shipped manifest:

1. `tests/test_remote_constraints.py`: RCS-001 to RCS-005, with a plain function as the resolver.
2. The 11 corpus cases through `tests/test_conformance.py`. Their `requirements` cite CNS-015.01, CNS-015.03,
   CNS-028.01 to CNS-028.03, CNS-029.01, CNS-029.02, and CNS-030.01 to CNS-030.06.
3. One test that `parse_oscal`, `validate_oscal`, and `validate_element` keep the index partial for a plan with a
   `provided-by` link into a leveraged system (CNS-015.02 and the third acceptance item of the issue).

## Risks / Trade-offs

1. [A non-strict run hides each error of a link] → The caller sets `strict` to see them. The docs state it.
2. [A leveraged plan that fails its own constraints counts as unresolved] → The docs state it. This follows the
   existing behavior of `resolve_document_link`.
3. [`check_document_remote` builds a second tree for each resolved target] → One tree for each link, and the number of
   links is small. No performance number is stated in this change (see `PERFORMANCE.md`).
4. [The manifest of a later release adds more partial entries] → The code loops over each entry with `remote`, so it
   needs no change for them.
