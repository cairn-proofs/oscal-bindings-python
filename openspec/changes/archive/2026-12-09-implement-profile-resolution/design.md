# Design

## Context

See `proposal.md` for the motivation and scope. The pinned artifact (`0.11.0+oscal.1.2.3`) supplies the
`profile-resolution` contract (PRR-001 to PRR-050), `docs/resolved-catalog-uuid.md`, `docs/canonical-json.md`, and 102
`resolve-profile` corpus cases. Read these from the pinned archive in `vendor/`, not from the working tree of the
contract store clone. That clone can be at a later tag.

The binding already has these parts:

1. `v1/reference_resolution.py` ([#113](https://github.com/cairn-proofs/oscal-bindings-python/issues/113)). Its
   private `_resolve_import_owner` reads one import through the resolver, with the base URI check, the `#<uuid>` rlink
   and base64 rules, hash checks, and the target type check. Its private `_ResolutionContext` holds the resolver.
2. `OscalResolutionError` in `v1/_errors.py`. No operation raises it.
3. `tests/test_conformance.py` already has `_resolve_profile`. It calls
   `ob.resolve_profile(document, base_uri, resolver, timestamp)` and compares
   `canonicalize(result.model_dump_json())` with the expected file. A rule in `tests/support/expected_failures.py`
   makes each `resolve-profile` case a strict expected failure.
4. The generated `Catalog` model, and the field order of the generated models, which is the model order of the
   metaschema.

The wheel ships the models, the parsers, and `constraints.json`. The operation must run without the spec archive.

## Goals / Non-Goals

**Goals:**

1. Meet PRR-001 to PRR-050 and PSL-001 to PSL-006.
2. Pass all 102 `resolve-profile` corpus cases, including `expected-requests`, with no expected failure.
3. Keep each phase in its own private module, so that a reader can check a phase against its requirements.
4. Record the cost on the NIST SP 800-53 rev5 profiles.

**Non-Goals:**

1. Evaluate the constraint manifest on the result. The contract states that a resolved catalog can fail it.
2. Offer a file or HTTP resolver, or implement `check-remote-constraints`
   ([#115](https://github.com/cairn-proofs/oscal-bindings-python/issues/115)).
3. Compare the output with the resolved catalogs that NIST publishes. They differ in `uuid` and metadata by design.
4. Add a runtime dependency.

## Decisions

### D1: One public function, five private modules

Add `v1/profile_resolution.py` with the public `resolve_profile`. Re-export it from `oscal_bindings.v1`, add it to
`__all__`, and add it to the published-surface snapshot in `tests/support/version_package.py`. Put each phase in a
private module:

1. `_profile_import.py`: the selection of controls and the loose param pool (PRR-005 to PRR-011).
2. `_profile_merge.py`: `keep`, `flat`, `as-is`, `custom`, and `insert-controls` (PRR-012 to PRR-017, PRR-032,
   PRR-033, PRR-043 to PRR-045, PRR-047).
3. `_profile_modify.py`: `set-parameter` and `alter` (PRR-018 to PRR-025, PRR-034, PRR-037, PRR-039, PRR-048,
   PRR-049).
4. `_profile_assembly.py`: metadata, back-matter, references, pruning, and the schema check (PRR-002, PRR-027 to
   PRR-030, PRR-035, PRR-036, PRR-038, PRR-041, PRR-046, PRR-050).
5. `_canonical_json.py`: the canonical form for the `uuid` (PRR-026).

`profile_resolution.py` holds the chain of profiles and the phase order (PRR-001, PRR-003, PRR-004, PRR-031, PRR-040,
PRR-042). It returns a `Catalog`.

Alternative: one module. Rejected, because the four phases total well over 1,000 lines and each phase has its own
data shape.

### D2: Work on JSON-shaped dicts, validate once at the end

Each phase reads and writes plain `dict` and `list` values with alias keys. The input comes from the same round trip
as `_json_value` in `reference_resolution.py`: `json.loads(model_dump_json(by_alias=True, exclude_none=True))`. The
member order of that output is the model order, which PRR-045 uses as the document order.

The final step is `Catalog.model_validate` on the assembled dict. A `ValidationError` becomes
`OscalResolutionError`, chained from the error (PRR-002). The same check runs on the catalog that each imported
profile resolves to, also when the import excludes the invalid object (PRR-002.03). A target that is a catalog
document was validated when it was parsed.

Alternatives:

1. Edit the model objects in place. Rejected: `remove` by `by-item-name` and `add` by `by-id` need generic walks over
   all object kinds. A dict walk is one function. A model walk needs each of the 185 classes. In-place edits also
   break PSL-005.
2. Validate each phase. Rejected: the intermediate values need not be schema-valid, for example two controls with one
   `id` (PRR-002.01 only constrains the final value).

Trade-off: the round trip costs time that grows with the size of the documents. D9 records it.

### D3: Import phase selects by object identity

Each import gives a selection over the dict tree of its target. A selection is a set of `id()` values of the control
and group dicts, plus the loose params of the target. Inclusion and exclusion update one set, so a control that is
selected twice counts once and exclusion wins (PRR-009, PRR-010). An included control adds its ancestors, unless an
`exclude-controls` excludes the ancestor. Selections of different imports stay separate lists, in import order.

A `matching` pattern is a glob over the whole `id`. Translate it to a regular expression and use `fullmatch` with
`re.DOTALL`: `*` becomes `.*`, `?` becomes `.`, and each other character goes through `re.escape` (PRR-007). A
pattern that is absent selects nothing.

Alternative: `fnmatch`. Rejected: it also reads `[seq]` and `[!seq]`, which the contract does not define.

### D4: The chain of profiles uses a hook in the import reader

The chain is a list of entries. An entry holds the `uuid` of a profile and a set of tracked URIs: the URIs that the
operation gave to the resolver to read the profile, its retrieval URI, and, for the first profile, the base URI of the
caller without its fragment (PRR-031). The operation pushes an entry before it resolves the imports of a profile, and
pops it in a `finally` block.

PRR-042 needs a check before the resolver runs. `_ResolutionContext` gains one field, `before_read`, a callable that
takes the absolute URI, or `None`. The two places in `reference_resolution.py` that call `_call_resolver` first call
`before_read` when it is set. An exception from the hook propagates unchanged: it is not a resolver failure, so it
must not become `OscalReadError`. `resolve_profile` sets the hook to raise `OscalResolutionError` when the URI is a
tracked URI of any profile on the chain. The `#<uuid>` rlink case (PRR-042.02) goes through the same hook.

The hook also records the last URI that it saw. The operation clears this record before it reads an import. After it
reads a target profile, the record is the retrieval URI of that target, or `None` when the resolver did not run: a
`base64` target has no retrieval URI, and the base URI that the import reader returns for it is the base URI of the
source, which is not compared. The operation compares the `uuid` of the target, and its retrieval URI when it has one,
with the chain, and raises `OscalResolutionError` on a match (PRR-040). An embedded profile with a new `uuid` is
therefore not a cycle (PRR-040.02). A catalog target is never circular (PRR-031). Each URI compare is an
exact string compare with no normalization, because the contract states none.

A nested profile resolves with the base URI that the import reader returned for it, and with the same resolver and
timestamp (PRR-003).

The operation sets no limit on the length of the chain. A chain of distinct profiles that is deeper than the Python
recursion limit ends in `RecursionError`, which is not an error category of the binding. A diamond of imports reads the
shared profile once for each path, because nothing caches a read by URI. A limit needs its own requirement, so this
change adds none. Task 7.1 documents both facts.

Alternatives:

1. Wrap the resolver in a guard. Rejected: `_call_resolver` turns any exception from a resolver into
   `OscalReadError` (RSL-004), so a guard cannot raise the right class.
2. Copy the import reader into the profile module. Rejected: it duplicates the REF-003 to REF-010 rules.

### D5: Merge builds three shapes from the same selections

`keep` is the rule for combination, so the merge never joins two controls (PRR-012). The structure directive then
picks one builder:

1. `flat` (also `as-is: false` and no `merge`): the included controls, depth-first in import order, directly under
   `catalog`, each with its nested controls. Groups are dropped (PRR-013, PRR-014, PRR-017).
2. `as-is: true`: groups and nested controls stay. A group stays when it holds an included control or a kept group,
   or has `keep` `always`. A control whose parent is not included moves up (PRR-014).
3. `custom`: the output holds only the groups that `custom` declares. Each `insert-controls` selects from the
   included controls by its own selectors, with ancestors not added (PRR-016). It copies each selected control, so a
   control that two selections choose appears twice (PRR-047). `order` of `ascending` or `descending` sorts the
   controls of all imports together by the code points of `id` (PRR-033). Python `str` comparison orders by code
   point, which gives U+FF21 before U+1D400 as PRR-033.04 requires. A custom group and an included group with one
   `id` combine as PRR-032 states.

Controls that the output holds are deep copies, so no input dict is shared (PSL-005). The loose param pool of
PRR-011 is built in the import phase and placed here: a loose param goes in the group that holds it when the group
stays, and directly under `catalog` otherwise.

### D6: Modify applies set-parameters, then alters, to the merged tree

The order of the `modify` members is the order of the OSCAL model: all `set-parameters` in document order, then all
`alters` in document order (PRR-039). In one `alter`, each `remove` runs before each `add`. The contract does not say
whether `set-parameters` come before `alters`. This design takes the model order. No case of the pinned corpus holds
both members in a `resolve-profile` input, so the corpus does not test the order. An `alter` can add or remove a param
that a `set-parameter` targets, so two bindings can differ. Task 4.2 pins the chosen order with a local test, and the
workflow follow-up lists a contract store issue for the gap.

A target is the first object in document order of the merged tree (PRR-018.03, PRR-020.03, PRR-023.03, PRR-045).
`add` with no `by-id` edits the control. With `by-id`, it edits the first object inside the control with that `id`
(PRR-021, PRR-023). `starting`, `ending`, `before`, and `after` follow PRR-021, PRR-022, PRR-034, and PRR-048. `remove`
walks the control and its parts and params, skips nested controls, and checks each criterion of PRR-049. The allowed
values of `by-item-name` are the `values` of the entry `oscal-profile-alter-by-item-name-values` in `constraints.json`
(`param`, `prop`, `link`, `part`, `mapping`, `map`). The module reads that entry from the manifest that
`_constraints.load_manifest` loads, and keeps no copy of the list. A `remove` with no criterion removes
nothing (PRR-025.02). An array that a removal empties is deleted (PRR-037).

### D7: References are reachability, not counts

Pruning (PRR-030, PRR-046, PRR-050) is a mark phase over the result:

1. Build an index of each `id` and `uuid` to its objects. Only loose params and back-matter resources can be pruned.
2. Take the roots: each included control and group, each object with `keep` `always`, each param of a custom group
   (PRR-046), and each object that a `set-parameter` or an `alter` names or adds.
3. Scan the strings of each root for `#<id>` references and `{{ insert: param, <id> }}` markers. For a `#`, take the
   longest identifier in the index that the text after the `#` starts with (PRR-038). Mark the objects and scan them
   in turn.
4. Delete each loose param and each resource that is not marked. Delete `back-matter` when it is empty (PRR-037).

Two unused objects that name each other stay unmarked, so both go (PRR-046.01). A count of references would keep
them.

### D8: The `oscal-version`, the `uuid`, and the metadata

The `oscal-version` rule reads each version as three digit runs. A value that does not match
`^[0-9]+\.[0-9]+\.[0-9]+$` raises `OscalResolutionError` (PRR-027.04). A major version that differs from another one,
or from the active release, raises it too (PRR-041). Otherwise the result is the highest triple, capped at the active
release (PRR-027). The active release is `oscal_bindings.v1.__oscal_schema_version__`, read at call time with
`import oscal_bindings.v1 as v1` at the top of the module. The attribute is set before any caller runs the operation.
Alternative: a new leaf module for the constant. Rejected: tests pin `__oscal_schema_version__` as the one
hand-written copy of the release.

The metadata holds exactly the members of PRR-028. The `source-profile` link or prop follows PRR-035. The roles and
parties with `keep` `always` follow PRR-036.

The `uuid` is `uuid.uuid5(NAMESPACE, name)`. `NAMESPACE` is the literal `97163b2a-fc30-5474-beff-01068438979c` from
PRR-026, a module constant like `KEY_NAMESPACE` in `extensions/builders.py`. The binding does not derive it. `name` is
the canonical form of the catalog without its `uuid`, decoded from UTF-8. `_canonical_json.py` writes it: JCS key
order by UTF-16 code units, JCS string escapes, and the datetime normalization of `docs/canonical-json.md`. A value that
is a float raises `TypeError`. A `Catalog` has no float member, so this cannot happen. The test suite keeps its own
writer, `tests/support/canonical_json.py`. A test compares the two on generated values, so the `uuid` does not depend on
one copy of the algorithm.

### D9: Measure on the SP 800-53 rev5 baselines

Add `scripts/bench_resolve_profile.py`, in the style of `bench_resolve_link.py`. It resolves the LOW, MODERATE, HIGH,
and PRIVACY baseline profiles of the cached NIST content against the rev5 catalog, with a resolver that reads the
cached files. It times each call with GC on and GC off, as the rule in `AGENTS.md` requires. Add a section to
`PERFORMANCE.md` with the medians.

### D10: The import reader checks a target against the schema only

The corpus README states that a target of a `resolve-profile` case "is schema-valid and can fail the constraint
manifest, so the runner checks the target against the schema only". PRR-002 states the same for the result. The parsers
of `resolve_import` run the constraint manifest, and 89 of the 102 cases fail on that check, because their catalogs hold
controls with no statement part.

`_ResolutionContext` gains one field, `check_constraints`, with the default `True`. `resolve_profile` sets it to
`False`. `_parse_target` then reads JSON through `_parse_json` with `check_constraints=False`, and reads YAML through a
private function of `yaml_io` with the same flag. The public parsers and the other operations do not change.

## Risks / Trade-offs

1. [The prose of PRR leaves a case open, for example the placement of an ancestor control under `as-is`] → The
   corpus holds the reference output. Build the phases in order and run the cases of each phase by their
   `requirements` field before the next phase.
2. [The `Catalog` model accepts or rejects a value that the JSON Schema decides otherwise] → The corpus runner checks
   each target against the schema, and the 102 cases include `invalid-param` and `invalid-imported`. A difference shows
   as a failing case.
3. [Deeply nested groups exceed the Python recursion limit] → The parse limit of 200 levels bounds the input, and each
   walk uses one frame for each level. A test resolves a profile over a catalog nested to the depth that the parser
   accepts.
4. [The dict round trip is slow on the SP 800-53 catalog] → D9 measures it and `PERFORMANCE.md` states the number. No
   cache is added, as for `resolve_link`: the models are mutable.
5. [`before_read` couples the profile module to a private context] → Both modules are in one package, and one test
   asserts that the hook runs before each resolver call of `resolve_import`.
6. [The order of `set-parameters` and `alters` is not in the contract] → D6 states the choice. The corpus
   does not test the order, so a local test pins it, and a contract store issue asks the store to state it.
7. [An invalid `timestamp` string is reported as `OscalResolutionError`] → This follows from PRR-002. PSL-003 states
   it.
