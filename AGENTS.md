<!-- BEGIN oscal-bindings-specs -->
## OSCAL bindings contract store

The contract store owns the text between the two marker lines of this block. The install script rewrites the block on
each run, so do not edit it. Write the notes of this binding outside the markers. The block comes from
`templates/binding/AGENTS.md` of the spec artifact that this binding pins.

A citation such as [PRS-001] names a requirement that this binding implements. It resolves in `openspec/specs/` of the
pinned spec artifact. The spec artifact holds the specs of the capabilities that a binding implements, and no other
spec. Do not cite a requirement that the contract store implements.

### The contract store and this binding

1. The contract store,
   [cairn-proofs/oscal-bindings-specs](https://github.com/cairn-proofs/oscal-bindings-specs), holds the
   language-neutral contract: the capability specs, the vendored NIST OSCAL JSON Schema, the naming manifest, the
   conformance corpus and the binding templates. It holds no binding code.
2. This binding implements the contract in one programming language. It holds its code, its binding-local
   requirements, its traceability record and its expected conformance failures.
3. Dependencies go from this binding to the contract store, never back. Do not put the state of this binding in the
   contract store: no defect, no expected failure, no supported version, and no link to an issue of this binding.

### How this binding reads the contract store

1. Builds, conformance runs and checks use only the release archive that this binding pins by its sha256 [VER-005].
   Do not read the `main` branch of the contract store. The archive file can be at any path, in this repository or
   outside it. `OSCAL_SPECS_ARCHIVE` names the file for the pre-commit hook, and `--archive` names it for the install
   script.
2. Do not copy a contract file of the contract store into this binding and edit it. The schemas, the manifest and the
   corpus come from the pinned archive without change.
3. No step of an install, of a pin move or of a build needs a clone of the contract store, and none needs a checkout
   of a tag.

### The contract rules that this binding follows

1. A contract requirement defines each public operation, or the operation is binding-local [SRF-001]. A
   binding-local operation adds no contract behavior [SRF-002].
2. A binding-local requirement is in `openspec/specs/` of this binding. Its identifier uses a prefix of this binding
   from `openspec/spec-ids.yaml`, never a prefix of the contract store [SRF-010].
3. The traceability record, `openspec/traceability.json` by default, holds one entry for each public operation
   [SRF-003]. Each contract identifier in it is in the requirement index of the pinned archive [SRF-004].
4. The record also holds `pin`, a status for each requirement in the index [SRF-016], the `badge` text [SRF-017], and
   optionally the result of the corpus [SRF-019]. `pin` is the only place that holds the pin of this binding.
   `pin.archive` is the URL of the release asset that holds the pinned archive [SRF-021], and `pin.sha256` fixes the
   content. The workflow `pin-move-check.yml` compares `pin.sha256` with the hashes that each release publishes.
5. This binding keeps its expected conformance failures in its own repository [VER-007].
6. This binding can run the evaluator that the pinned archive ships in `evaluator/<language>/`. It then keeps the files
   of its copy with no change, and gives the `language` and the `path` of the copy in the member `evaluator` of the
   record. On each pin move, copy the directory again. Do not edit a file of the copy [SRF-020].

### Where a change goes

1. A change to the code of this binding, or to a binding-local requirement that meets [SRF-002], is a change in this
   repository.
2. A change to the contract goes to the
   [contract store issue tracker](https://github.com/cairn-proofs/oscal-bindings-specs/issues). Examples: an
   operation that does not meet [SRF-002], a defect in a contract store spec, the corpus or the manifest, and a rule
   that this binding cannot meet. Do not work around the contract in this binding.
3. A binding-local operation that another binding also needs goes to the contract store issue tracker for promotion.
   When a pinned release defines it, follow [SRF-005].
4. A pin move has these steps:
   1. Edit `sha256` in `pin`.
   2. Run `templates/binding/bin/install.sh` of the new spec artifact. Give it `--archive <new file>`, or set
      `OSCAL_SPECS_ARCHIVE` to the new file. Give no `--sha256`. Give the same `--record`, `--hooks-dir` and
      `--openspec` options as the first install. When the first install gave `--store-dir`, give another directory,
      because a store directory holds the store of one release. The script writes the new `pin.archive` URL, this
      block, and the pre-commit hook.
   3. With `--openspec`, set the `id` of the `references` entry in `openspec/config.yaml` to the store id that the
      script prints.
   4. Give a status to each new requirement, and apply the requirements of the new release. Give `not-offered`, as
      [SRF-016] states, to each conditional requirement of a feature that this binding does not offer, also when the
      requirement is not new.
   5. Run the script again to refresh `badge`.

### Checks before each commit

The pre-commit hook reads `pin.sha256` from the staged record, and verifies the archive file that `OSCAL_SPECS_ARCHIVE`
names by that hash. The hook fails when the variable is not set or names no file. Its message holds the `pin.archive`
URL. Then it runs the binding checker of that archive on the staged files. When the staged files hold
`openspec/spec-ids.yaml`, it also runs `openspec validate --all --strict`. The binding checker checks the traceability
record: its contract identifiers, its statuses, its corpus result and its badge. For a binding that has
`openspec/spec-ids.yaml`, it also applies the identifier rules of the contract store to the specs of this binding. Each
failure starts with the name of its rule. Fix the cause. Run the checker with `--write` to refresh `badge`. Do not skip
the hook with `--no-verify`.

### When this binding uses OpenSpec

This section applies when this binding has `openspec/spec-ids.yaml`.

1. Setup: run the install script with `--openspec`. It writes `openspec/spec-ids.yaml` and a scaffold
   `openspec/config.yaml` when they do not exist. It also registers the pinned archive as an OpenSpec store.
2. Work against the pinned version: the `references` entry of `openspec/config.yaml` names the store id of the pinned
   archive. The install script prints the id. Do not use a git clone of the contract store for a released version.
3. Work against another released version, such as the planning of a pin move: register the archive of that release
   under its own store id, and reference that id for the planning. `README.md` of the templates gives the commands.
4. The binding checker enforces these authoring rules:
   1. Each requirement heading and each scenario heading holds its identifier.
   2. `next` in the ledger is above the number of each requirement of its prefix. A new requirement and a new scenario
      take the next numbers.
   3. Each capability has one prefix. A prefix of the contract store is not allowed [SRF-010].
   4. An identifier is never reused.
   5. A citation has the form `[PREFIX-NNN]`, or `[PREFIX-NNN.NN]` for a scenario.
   6. A citation names a requirement that is above it in its spec.
   7. A scenario is not renamed and not removed in place.
   8. A link to a spec heading resolves.
   9. A citation with a prefix of the contract store names a live or retired identifier of a capability that a binding
      implements.
   10. The ledger changes in the commit that syncs or archives a change. Each removed identifier gets a `retired`
       entry.
<!-- END oscal-bindings-specs -->

## Binding notes

# AGENTS.md

Navigation guide for AI agents working in **oscal-bindings** — typed Python data bindings for OSCAL (Open Security Controls Assessment Language) v1.2.3, generated from the NIST JSON Schema with Pydantic v2.

## Table of Contents

- [Orientation](#orientation) — what this repo is, in one screen
- [Directory & Component Map](#directory--component-map) — where code lives
- [Critical Convention: `models.py` is generated](#critical-convention-modelspy-is-generated) — the #1 gotcha
- [Public API Pattern](#public-api-pattern) — re-export-only packaging
- [Code Generation Pipeline](#code-generation-pipeline) — schema → models
- [Repo-Specific Patterns & Gotchas](#repo-specific-patterns--gotchas)
- [Config-Derived Facts](#config-derived-facts) — things only visible in config files
- [Deeper Documentation](#deeper-documentation) — the `.agents/summary/` knowledge base
- [Performance numbers](#performance-numbers) — where they live
- [Custom Instructions](#custom-instructions) — human/agent-maintained

<!-- meta: orientation -->
## Orientation

A **data-binding library** (no server, no persistence). It converts OSCAL JSON ⇄ typed Python objects and adds convenience layers. The implementation lives in `oscal_bindings.v1`; the top-level `oscal_bindings` package re-exports it, so both import paths resolve to the same objects. Only runtime dependency is Pydantic v2. Supports all 8 OSCAL document types: Catalog, Profile, Component Definition, System Security Plan, Assessment Plan, Assessment Results, Plan of Action and Milestones, Mapping Collection.

<!-- meta: directory-map -->
## Directory & Component Map

```
src/oscal_bindings/
  __init__.py          # Re-exports oscal_bindings.v1, defines nothing
  models.py            # Alias module → v1.models
  parser.py            # Alias module → v1.parser
  extensions/
    __init__.py        # Alias module → v1.extensions
  v1/                  # OSCAL 1.x Version Package — the implementation lives here
    __init__.py        # Public API — RE-EXPORTS ONLY + __oscal_schema_version__
    _base.py           # OscalBaseModel — hand-written base of every generated object
                       # model (alias keys, no nulls, by-name constructor kwargs);
                       # root_key_discriminator for OscalDocument.root
    _branches.py       # Selects the nested-union branch in validation failures (PRS-014);
                       # shared by parse_oscal and validate_element
    _locations.py      # Pydantic loc -> RFC 9535 Normalized Path `location`, one entry for each
                       # fault (PRS-021); shared by the parsers and validate_element
    _datetime.py       # OscalDateTime — datetime subclass that keeps every fraction digit
                       # (equality/order/hash count them; arithmetic limits in its docstring)
    _datatypes.py      # Hand-written OscalUri / OscalUriReference / OscalEmailAddress /
                       # OscalDateTimeWithTimezone; the hoist names them with customTypePath
    models.py          # GENERATED Pydantic models — DO NOT hand-edit
    constraints.json   # GENERATED data: byte copy of the constraint manifest of the pinned artifact — DO NOT hand-edit
    parser.py          # parse_oscal / parse_oscal_file / serialize_oscal /
                       # validate_oscal + 8 typed parse_* functions; OscalParseError
    reference_resolution.py # resolve_import / resolve_link / resolve_document_link
    remote_constraints.py   # check_remote_constraints: reads the document links of a partial index (CNS-028)
    _versions.py           # Declared OSCAL version and major-number rule (PRS-025),
                           # shared by the parsers and profile resolution
    profile_resolution.py   # resolve_profile: the chain of profiles and the phase order
    _profile_import.py      # Import phase: selection of controls, loose param pool
    _profile_merge.py       # Merge phase: keep, flat, as-is, custom
    _profile_modify.py      # Modify phase: set-parameter, alter (add, remove)
    _profile_assembly.py    # Metadata, back-matter, pruning, schema check, uuid
    _canonical_json.py      # Canonical JSON writer and the uuid namespace of PRR-026
    extensions/        # Hand-written helpers layered on generated models
      __init__.py      # Re-exports extension symbols
      document.py      # OscalDoc facade (uniform metadata/uuid/oscal_version/body;
                       # assessment_period() for AP/AR); OscalAccessError
      builders.py      # make_hash / make_rlink / make_resource (back-matter)
      validate_element.py # validate_element / get_supported_element_types
      yaml_io.py       # Optional YAML ops (parse, file parse, serialize, 8 typed parse_*_yaml)
                       # + documented limits; imports PyYAML only when called
      _yaml_loader.py  # PyYAML event composer, iterative walk, serializer (private)
scripts/               # Not a package: scripts import siblings by plain name
  spec_artifact.py     # Pin (version + sha256) of the spec artifact; shared by generate + tests.
                       # The artifact supplies the OSCAL schema, names.json, and the corpus
  pinned_archive.py    # Locked, sha256-checked fetch + safe extraction of a pinned .tar.gz
  fetch_archive.py     # `mise run archive`: writes the pinned archive file (sha256-checked) that the pre-commit hook reads
  manifest.py          # Validates names.json of the pinned artifact (jsonschema-rs + rules)
  build_docs.py        # hatch run docs: pdoc with corrections for the generated models, plus an output check
                       # (template in docs/pdoc-templates/)
  hoist_names.py       # Writes build/codegen/oscal_complete_schema.json: each manifest
                       # site becomes definitions/<CanonicalName>
  regex_translation.py # translate(): ECMA-262 schema pattern -> Rust regex (PRS-007)
  postprocess_models.py# Structure fixes, adds unions/root models, guards against manifest
  ship_constraints.py  # Copies constraints.json of the pinned artifact to v1/constraints.json (last step of generate)
  perf_benchmark.py    # Controller of the OSCAL performance benchmark: checks the pinned clone
                       # and inputs, starts row processes, validates and writes the result file
  perf_benchmark_row.py # One benchmark row per process: timing samples or resident memory
tests/                 # One test module per source module + import smoke test
  support/scripts.py   # load_script(): how tests import modules from scripts/
docs/                  # User guide pages; README.md keeps only the pitch, install, quick start, and links.
                       # docs/limits.md is the documented-limit table that tests tie to the constants
                       # docs/PERFORMANCE.md holds every performance number (time, GC, memory, YAML, serialization). Other docs point here; they state none
  perf-benchmark/      # Result file of the OSCAL performance benchmark (oscal-bindings-python.json)
mise.toml             # Sets OSCAL_SPECS_ARCHIVE, the archive file of the pre-commit hook (tests/.corpus_cache/oscal-bindings-specs.tar.gz,
                       # git-ignored), and the task `archive` that writes it (scripts/fetch_archive.py)
.githooks/pre-commit   # Binding checker + openspec validate; on after `git config core.hooksPath .githooks`
requirements.txt       # Lockfile for the default env (hatch-pip-compile output)
requirements/          # Lockfiles for hatch-test (per Python) and hatch-build
```

**Entry points to read first for a task:** `src/oscal_bindings/v1/__init__.py` (full API surface), then `v1/parser.py` or the relevant `v1/extensions/*.py`. The top-level `__init__.py` only re-exports and tells you nothing about behavior.

<!-- meta: generated-code -->
## Critical Convention: `models.py` is generated

`src/oscal_bindings/v1/models.py` is produced by `datamodel-code-generator` and rewritten by `scripts/postprocess_models.py`. **Never hand-edit it.** To change models, edit the hoist or the post-processor and run `hatch run generate`. The file carries a codegen banner at the top. Every type name is a canonical name from the naming manifest (`names.json`) of the pinned spec artifact: `OscalDocument`, `CatalogDocument`, `BackMatterResourceRlink`, `HashAlgorithm`, `CatalogGroup` (a union `TypeAlias`). The only other module-level names are scalar aliases such as `LocationUuid`. Downstream code uses these names; no deprecated aliases exist. `src/oscal_bindings/models.py` is a one-line alias module over it — not a second copy.

<!-- meta: api-pattern -->
## Public API Pattern

Neither `v1/__init__.py` nor the top-level `__init__.py` defines symbols — both **only re-export**. The public surface is auditable in `v1/__all__`, which the top level reuses verbatim. To add a helper (see [DEVELOPING.md](DEVELOPING.md)):
1. Add `v1/extensions/foo.py`.
2. Re-export its public symbols from `v1/extensions/__init__.py`.
3. Re-export from `src/oscal_bindings/v1/__init__.py`. The top-level path picks it up automatically — no top-level edit needed.
4. Add tests under `tests/`.

<!-- meta: codegen -->
## Code Generation Pipeline

Names come from the store's naming manifest. The binding holds no naming rule for a manifest type. `hatch run generate` runs four steps:

1. **Hoist.** `python scripts/hoist_names.py` fetches the spec artifact pinned in `scripts/spec_artifact.py` (`0.13.0+oscal.1.2.3`, sha256-checked, cached in `tests/.corpus_cache/`), validates its `names.json` with `scripts/manifest.py` (format version first, then manifest JSON Schema via `jsonschema-rs`, release, artifact-schema sha256, unique names, resolvable pointers), reads the complete OSCAL schema of the same artifact one time (the manifest check hashes the bytes that the hoist parses), and writes `build/codegen/oscal_complete_schema.json` (git-ignored). In that copy each manifest site is `definitions/<CanonicalName>` with a `$ref` at the site, and the four hand-written datatypes (`URIDatatype`, `URIReferenceDatatype`, `EmailAddressDatatype`, `DateTimeWithTimezoneDatatype`) are `{"type": "string", "customTypePath": ...}`. A merge with different bodies, or a closed-enum value that its base datatype rejects, fails the run.
2. **Codegen.** `datamodel-codegen --input ./build/codegen/oscal_complete_schema.json --output ./build/codegen/models.py --base-class oscal_bindings.v1._base.OscalBaseModel --collapse-root-models ... --formatters black isort` (see DEVELOPING "Names reach codegen through the hoisted schema" for the flag choices). Each `object`, `document`, and `enum` class takes its name from its definition key. `--base-class` makes all 185 object models subclass `OscalBaseModel`; the two `RootModel`s (`OscalDocument`, `MappingCollectionMappings`) don't.
3. **Post-process.** `python scripts/postprocess_models.py --models ./build/codegen/models.py --output src/oscal_bindings/v1/models.py`. Phase 1 collapses scalar `RootModel`s to `Annotated` aliases, then places each `pattern=` by the base type of its `Annotated` (`place_patterns`): a `str` pattern stays, translated from ECMA-262 to the Rust `regex` dialect by `scripts/regex_translation.py` (PRS-007); a number pattern goes; a pattern on any other base fails the step. Then it adds the 13 union `TypeAlias`es (`CatalogGroup`, plain unions, so `isinstance` works) and writes each field that uses one as `Annotated[<alias>, Field(union_mode='left_to_right')]` (the variant properties are exclusive, so this picks the same variant as smart mode, faster, #43), the `MappingCollectionMappings` root model, and the `OscalDocument` root model. It adds `exclude_if=omit_none` to each field of an `OscalBaseModel` subclass (`add_exclude_if`), so pydantic-core drops a `None` on every serialization path, also in a required field. It discriminates `OscalDocument.root` on the root key of the input: each member is `Tag`-ged with its class name, the root key of each member is the manifest `body-field`, and `root_key_discriminator` (`v1/_base.py`) selects the one member to validate (an input with no known root key is one `oscal_document_type` error). It names each scalar alias from its definition key without the `oscal-complete-oscal-<module>:` prefix. Three guards compare the result with the manifest and the artifact schema and report every offender: each manifest name is defined once in the form of its kind, each other name is a scalar alias named for a scalar definition of the schema, no name is defined twice, and no manifest name or scalar alias is bound by a module-level import. The manifest must record the sha256 of the `--schema` bytes. The completed module goes to `--output` through a temp file + `os.replace`; on a failure nothing is written to `--output`, so a failed `generate` leaves the committed `models.py` untouched. `generate` passes no `--schema`: an omitted `--schema` resolves at call time to `artifact_paths(ensure_spec_artifact()).schema`, and an explicit one (a candidate schema, or a small test schema) must still match `schema.sha256` of the manifest. `--models` falls back to its own default, `--output` defaults to `--models`; a missing path is a non-zero exit.
4. **Ship the constraint manifest.** `python scripts/ship_constraints.py` copies `manifest/<release>/constraints.json` of the pinned artifact (`artifact_paths(...).constraints`), byte for byte, to `src/oscal_bindings/v1/constraints.json` through a temp file + `os.replace`; on a failure the committed file is untouched. The package reads it with `importlib.resources`, so a wheel needs no spec artifact and no network. A test compares its bytes with the pinned file.

See `.agents/summary/workflows.md` for the flow diagram.

**The pin is the only selector of the schema.** The repo holds no copy of the OSCAL schema. `SPEC_ARTIFACT_VERSION` and `SPEC_ARTIFACT_SHA256` in `scripts/spec_artifact.py` select the artifact, and the `+oscal.<release>` build metadata of the version selects the release (`OSCAL_RELEASE`). The hoist, the manifest check, the post-processor, and the tests all read `artifact_paths(ensure_spec_artifact()).schema`, resolved at call time and never at import. The hand-written `__oscal_schema_version__` is the one other copy of the release; tests assert that it equals `OSCAL_RELEASE` and that `OSCAL_RELEASE` equals the release in the schema `$id`. The record `openspec/traceability.json` holds the same sha256 in `pin.sha256` and the URL of the pin in `pin.archive`, and `tests/test_binding_record.py` compares both with the pin. To move the pin, follow DEVELOPING.md "Moving the pin to a new spec artifact".

<!-- meta: patterns-gotchas -->
## Repo-Specific Patterns & Gotchas

- **Entries hold `location`, not `loc`; a duplicate JSON key is a parse error.** Each parse error entry and each `validate_element` failure has `location`, the Normalized Path of the failing node (no wrapper class, no union label; a missing or unknown member is located at its object). The Pydantic `loc` and `url` are gone (#101, breaking). `parse_oscal` and `validate_oscal` also run a `json.loads` scan that rejects an object with a repeated key; see DEVELOPING.md and [PERFORMANCE.md](docs/PERFORMANCE.md#duplicate-key-check).
- **Parsers accept `str | bytes`.** Passing `bytes` (from HTTP/S3/file) skips a UTF-8 decode; `parse_oscal_file` reads bytes deliberately. Invalid UTF-8 surfaces as `OscalParseError`, not `UnicodeDecodeError`.
- **A file-path parse finds the error category from the read itself.** `_read_oscal_file` (`v1/parser.py`) makes no `Path.exists()` call: `read_bytes` raises, and `ENOENT`, `ENOTDIR`, or a `ValueError` (a NUL byte) gives `FileNotFoundError`; each other `OSError` gives `OscalReadError(OSError)`, which is not a parse error and not a not-found error (ERR-012). `exists()` hides the `errno` and changes its answer with the Python version. `parse_oscal_file`, `parse_oscal_yaml_file`, and `OscalDoc.from_file` all share this path.
- **Typed parsers return the wrapper, not the body.** `parse_catalog()` returns `CatalogDocument` (access `.catalog.metadata...`). It `hasattr`-checks `doc.root` and raises `OscalDocumentTypeMismatchError("Document is not a Catalog")` (a subclass of `OscalParseError`) on mismatch.
- **`OscalDoc` collapses per-type dispatch.** Use it when you don't want to branch on document type — `doc.metadata`, `doc.uuid`, `doc.oscal_version`, `doc.body` work uniformly via the `_WRAPPER_TO_BODY_ATTR` map. `assessment_period()` is defined **only** for Assessment Plan / Assessment Results (raises `OscalAccessError` otherwise). It returns `OscalDateTime` bounds (or `None`) ordered by instant with every fraction digit; an equal instant keeps the first value in document order (FAC-007, #58).
- **Valid OSCAL by default; construct by name, validate by alias.** `OscalBaseModel` (`v1/_base.py`) gives every object model alias keys (`media-type`, `document-ids`) and no `null` on all serialization paths (`model_dump*`, `to_json`, `TypeAdapter`); `exclude_none=False` is a no-op, `by_alias=False` emits names. Constructor kwargs accept field names or aliases (`BackMatterResourceRlink(media_type=...)`), so a caller constructs directly. The builders validate a JSON-shaped object and raise `OscalBuilderError` (a `ValueError`, not an `OscalParseError`). OSCAL input stays alias-only: dict input rejects name keys with `extra_forbidden` at every depth (`extra='forbid'`). **Don't add `validate_by_name`/`populate_by_name` to the base config**, and don't remove `__pydantic_base_init__` from its `__init__`: either makes `model_validate*` accept name-keyed OSCAL (DEVELOPING "Valid OSCAL by default"; tripwire tests guard both). JSON input rejects name keys too, which needs the pydantic ≥2.14.2 floor (2.13.x–2.14.1 silently dropped them, [#6](https://github.com/cairn-proofs/oscal-bindings-python/issues/6)).
- **`validate_element` type names are derived from model class names** (PascalCase → kebab-case, introspected at import), so they follow the manifest names (`back-matter-resource-rlink`). Each manifest type has one, whatever its kind: object/document classes, enums (`hash-algorithm`, validated from the string value), and unions (`parameter`). Use `get_supported_element_types()` for the live list; an unrecognized type raises `OscalUnknownElementTypeError`, which is not an `OscalParseError`. The corpus case `element-types/all` pins the list. The introspection keeps only `BaseModel` subclasses, `Enum` subclasses, and `types.UnionType` aliases that `models` defines, and skips pydantic parametrizations (`__pydantic_generic_metadata__["origin"]` set): since 2.14, pydantic registers the `RootModel[...]` bases of `OscalDocument` and `MappingCollectionMappings` in `models` under non-identifier names. Module scans in tests skip them the same way.
- **Every scenario of the pinned spec is cited, recorded, or covered by the corpus** (#49). A test cites a scenario with `@pytest.mark.spec("PRS-024.01")` (several ids allowed; a string literal, wherever the marker stands), a corpus case cites it in its `requirements` (a case that the runner skips for its `yaml` field does not count), and `tests/support/spec_not_applicable.py` records the rest with a reason. `tests/test_spec_coverage.py` reads the scenario headings of the pinned artifact (`openspec/specs/*/spec.md`) and fails on an uncited scenario, on a citation of a scenario the artifact lacks (a retired one, in a test, the record, a docstring, or a document), and on a scenario that is both recorded and cited. A pin move therefore fails until each new scenario has a test or a reason. Cite a test only if it would fail when the behaviour broke; a reason is a specific statement of why the rule does not apply (a store process, a comparison of two bindings, an optional rule the binding does not use), and a known defect says so ("KNOWN GAP") and is not recorded as out of scope.
- **Expected conformance failures are local.** `tests/support/expected_failures.py` holds rules that read the corpus fields (each rule gives an issue URL) and drive the strict xfails of `test_case` and `test_case_detail` in `tests/test_conformance.py`; the runner ignores any `known-defects` in the corpus. `expected_failures` feeds `test_case`, and `expected_detail_failures` feeds `test_case_detail`. A rule selects a case by its operation or by its fields. The current rules select the gaps of #147: each `parse` case whose `expected-version-property` is an object, five literal `resolve-profile` ids, and each `parse` case that cites a PRS-026 scenario and has `expected-category` in the detail test. `test_case_detail` has no item for the five operations of reference resolution, profile resolution, and remote constraints (`resolve-import`, `resolve-link`, `resolve-document-link`, `resolve-profile`, `check-remote-constraints`). The runner skips a case whose `yaml` field does not match `BINDING_OFFERS_YAML` (`tests/support/corpus_resolver.py`), and no rule selects it. The spec store holds no binding state, so fixing a defect means deleting its rule here, not a case entry and never a store change. `OSCAL_CORPUS_RESULTS=<file>` makes the run write the `failed` and `expected` case ids (input of the store checker `--results`); only the xdist controller writes it.
- **Four datatypes are hand-written types, and a pattern is read as ECMA-262.** The models hold `OscalUri`, `OscalUriReference`, `OscalEmailAddress` (each a `str` that keeps the input text, so a serialization writes it as given) and `OscalDateTimeWithTimezone` (an `OscalDateTime` from `v1/_datetime.py`: a `datetime` subclass that keeps every fraction digit of the text, #19) from `v1/_datatypes.py`, not a Pydantic URL or email type. Each checks the OSCAL pattern in pydantic-core. `OscalUri` and `OscalUriReference` also check the RFC 3986 grammar (`URI` / `URI-reference`). `OscalEmailAddress` also applies the control-character rule of PRS-018: it rejects a character from U+0000 to U+001F or U+007F and applies no other format rule. Each scheme is a valid `OscalUri`: the caller decides which schemes to use. The hoist replaces the four definitions with `customTypePath`, and the pattern literals of `_datatypes.py` are the output of `scripts/regex_translation.translate` (a test checks them against the pinned schema). A `str` pattern in `models.py` is the translated Rust pattern, not the schema text. Never hand-edit a literal; change the schema pin or the translator.
- **Closed enums are `Enum` classes.** A closed-enum field holds its enum class (`ParameterSelectionHowMany`) and rejects any other value. An open-enum field is the union of its base datatype alias and its enum class.
- **Major-version namespace, single active release.** The implementation lives in `oscal_bindings.v1` — named for the OSCAL **major** version, no minor/patch component — and is generated from exactly one OSCAL release at a time, the release of the spec artifact pin (`__oscal_schema_version__`, currently `1.2.3`). A 1.x refresh regenerates `v1` in place; only OSCAL 2.0 justifies a second version package. Minor-version namespacing (`v1_2`) was considered and rejected — read the "Major-version namespace" and "Strict models" entries under Key Design Decisions in `DEVELOPING.md` before proposing either.
- **Top level re-exports; it is not the implementation.** `oscal_bindings/__init__.py` plus the alias modules `oscal_bindings/models.py`, `parser.py`, `extensions/__init__.py` are pure re-exports of their `v1` counterparts (explicit modules, not `sys.modules` tricks). Edit the `v1` copies; the top level takes its `__all__` from `oscal_bindings.v1.__all__`, so the surfaces can't drift. Names reached through either path are the same objects.
- **Names come only from `names.json`.** To change a type name, change the manifest in the store (`cairn-proofs/oscal-bindings-specs`), release a new spec artifact, and move the pin in `scripts/spec_artifact.py`. Never rename a manifest type in the post-processor or in the hoist; the guards fail on any class name outside the manifest. Scalar alias names are binding names, not contract names.
- **Scripts share one pin and one cache.** `scripts/spec_artifact.py` is the only pin that generation and the tests read; `tests/support/spec_artifact.py` reads it, and the record holds a sha256 that a test compares with it. Tests import script modules through `tests/support/scripts.py` (`load_script`), not via `sys.path` hacks of their own.
- **Extensions are never injected into generated code.** Convenience layers live in `extensions/` so the codegen output stays a pristine generate + post-process pass.

<!-- meta: config-facts -->
## Config-Derived Facts

- **Build/tooling is Hatch-based** (`hatchling` backend). Non-obvious scripts (from `pyproject.toml`): `hatch run generate` (regenerate models), `hatch run release` (generate + lint + typing + security + `hatch test --all --cover` + docs), `hatch run security` (bandit over `src`/`scripts` + pip-audit (OSV) over every committed lockfile, run in the detached `security` env), `hatch run docs` (`scripts/build_docs.py`: pdoc over `oscal_bindings`, `oscal_bindings.v1`, and `oscal_bindings.v1.models`, with Google-style docstrings and a check of the output → `build/api-docs`), `hatch run typing` (mypy over `src/oscal_bindings`, which includes `v1`). Test matrix is Python 3.11–3.14, parallel.
- **Requires Python ≥3.11**; codegen, ruff (`target-version`), and mypy (`[tool.mypy] python_version`) all target 3.11, the floor, not the toolchain. Local toolchain (Python 3.14, uv, Hatch) pinned via `mise.toml`/`mise.lock`; the `default` and `security` hatch envs also run on 3.14. Changing an env's Python doesn't recreate or re-lock it; see DEVELOPING.md "Locked Environments".
- **Every Hatch env is locked.** `type = "pip-compile"` (uv resolver/installer, hashes) on `default` → `requirements.txt`, `hatch-test` → `requirements/requirements-hatch-test.py3.{11,12,13,14}.txt` (constrained by `default`), `hatch-build` → `requirements/requirements-hatch-build.txt`, `security` → `requirements/requirements-security.txt` (detached, unconstrained; kept out of `default` so the scanners' deps don't leak into `hatch-test`). The `[build-system]` backend is exact-pinned. There is no `uv.lock`; don't add one (two lock systems drift). Commit lockfile changes alongside dependency changes. `hatch run lock` re-locks every stale env (no upgrades); `hatch run upgrade` re-resolves all of them to the newest allowed versions, `default` first. Neither moves exact `==` pins. The `lock` script names each env explicitly (including each `hatch-test.py3.X`; plain `hatch-test` isn't a runnable env name), so update it, and the lockfile list in `security:scan-deps`, when the matrix or env set changes. See DEVELOPING.md "Locked Environments".
- **`jsonschema-rs` is in both `default` and `hatch-test`** at the same version (`==0.58.6` in `default`, which constrains `hatch-test`). `generate` uses it to validate the manifest; tests use it to validate serialized output and the hoisted schema.
- **`hatch run generate` needs the network on a cold cache.** It downloads the pinned spec artifact into `tests/.corpus_cache/`, the cache that `hatch test` uses for the schema and the corpus, so one download serves both. An sdist checkout needs the network too: the sdist ships `models.py` but not the schema.
- **`pytest` is not in the default env** on purpose: Hatch's built-in `hatch-test` pins its own pytest range, and listing pytest in `default` makes the constrained resolve fail.
- **Coverage HTML** (`htmlcov/`) comes from the overridden `cov-report` script in `[tool.hatch.envs.hatch-test.scripts]`. That table replaces Hatch's built-in scripts wholesale, so it must restate `run`, `run-cov`, and `cov-combine`. Only `hatch test --cover` writes it. It is git-ignored; don't commit it. No JUnit or Cobertura XML is produced.
- **Hatch comes from mise, locally and in CI.** `mise.toml` pins Python, uv, and `"pypi:hatch"` (with `hatch-pip-compile` injected via `with`). `mise.lock` plus the `.mise/locks/` sidecar record the full hashed dependency graph, and CI's `jdx/mise-action` installs with `--locked`. Don't install Hatch via pip/pipx/brew: a bare `hatch==X` pin let `virtualenv` float to 21.x and broke Hatch 1.15, and a second Hatch on the machine is a trap. The standalone `github:pypa/hatch` binary was also rejected: 1.18.1's PyApp build can't install env plugins (pypa/hatch#2390, fixed after 1.18.1). Bumping Hatch changes the `hatch-test` lockfiles (Hatch supplies that env's pytest/coverage ranges), so re-lock and commit them together.
- **CI triggers:** once per PR update (on the trial merge into `main`), pushes to `main`, and `v*` tags. Branches without a PR run only via `workflow_dispatch`. Keep `tags: ["v*"]` under `push`: with a `branches` filter, tags don't trigger unless listed. `main` is branch-protected and requires the `build` check.
- **CI** (`.github/workflows/build.yml`) runs `hatch run release`, then the drift check `git diff --exit-code -- src/oscal_bindings/v1/models.py src/oscal_bindings/v1/constraints.json` (the committed `models.py` and `constraints.json` must be what the pin generates), then `hatch build`, and uploads `api-docs`, `coverage-html`, and `python-packages` (wheel + sdist) artifacts. The `checks` job builds the docs with `DOCS_SOURCE_REF` set to the tag (tag build) or the commit SHA. The `checks` job builds the docs with `DOCS_SOURCE_REF` set to the tag (tag build) or the commit SHA. On a `v*` tag push it first checks that the tagged commit is on `main` (`git merge-base --is-ancestor`) and that the tag equals `v$(hatch version)`, and the `attest` job signs the wheel, the sdist, and `api-docs.zip` (the zipped `api-docs` artifact). A `draft-release` job attaches those three files to a **draft** GitHub release. Publishing the draft (manual) triggers `release.yml`, which downloads the wheel and the sdist, verifies their filenames and provenance, and uploads them to PyPI via trusted publishing. Then `docs-latest` checks that the tag is the release that GitHub marks as the latest, and `pages-deploy` (the only job with `pages: write`, behind the `github-pages` environment) verifies the provenance of `api-docs.zip` and deploys it to GitHub Pages. **Nothing rebuilds after CI**: PyPI and Pages get the exact files CI built. Clear "Set as the latest release" when you publish a release of an older line. Release flow: bump `version` in `pyproject.toml`, commit, push tag `v<version>`, review the draft, publish.
- **CodeQL** (`.github/workflows/codeql.yml`) is separate from CI: `python` + `actions` languages, `security-extended` queries, `build-mode: none`, on PR/main plus a weekly schedule. It holds `security-events: write`, which is why it isn't a job in `build.yml`. It's not a Hatch task and doesn't gate `release`.
- **Runtime dependency is only `pydantic>=2.14.2,<3` (no `email` extra: no model validates an email through a Pydantic email type; a caller that wants `email-validator` installs it);** `datamodel-code-generator[http,black,isort]` is a dev/codegen-only extra, exact-pinned in two places (`[project.optional-dependencies].codegen` and the default env) that must move together. `generate` passes `--formatters black isort` explicitly: that's the output format `models.py` is committed in, and it keeps upstream's planned switch to a builtin formatter from reformatting the file.

<!-- meta: deeper-docs -->
## Deeper Documentation

A detailed knowledge base lives in `.agents/summary/`. Start with `index.md`, which routes to:

| File | For questions about |
|------|---------------------|
| `codebase_info.md` | Stack, layout, structure map |
| `architecture.md` | Layering, design patterns, codegen architecture |
| `components.md` | Per-file responsibilities and symbols |
| `interfaces.md` | Public API signatures, error contract, sequences |
| `data_models.md` | Document types, wrapper→body map, naming manifest, enums |
| `workflows.md` | Codegen, parse, facade, builder, validation, release flows |
| `dependencies.md` | External deps, toolchain, version support |
| `review_notes.md` | Consistency/completeness audit |

## Performance numbers

All performance numbers live in [PERFORMANCE.md](docs/PERFORMANCE.md) and nowhere else: a README, another `docs/` page, DEVELOPING.md, AGENTS.md, or `.agents/summary/` page links there instead of stating a time, a memory figure, or a speedup. A change that moves a number updates PERFORMANCE.md in the same pull request and reports before and after numbers (GC on and off) in the PR. `scripts/bench_serialization.py` and `scripts/bench_memory.py` produce them.

## Custom Instructions
<!-- This section is for human and agent-maintained operational knowledge.
     Add repo-specific conventions, gotchas, and workflow rules here.
     This section is preserved exactly as-is when re-running codebase-summary. -->
