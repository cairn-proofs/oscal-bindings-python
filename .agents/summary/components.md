# Components

The library has six source components inside the version package `src/oscal_bindings/v1/` (plus the top-level re-export package, the code-generation scripts, and the test suite). Each maps to one file. All paths below are relative to `src/oscal_bindings/` unless noted.

```mermaid
graph LR
    SHIM["oscal_bindings/__init__.py<br/>+ alias modules<br/>(re-exports)"] --> INIT
    INIT["v1/__init__.py<br/>Public API"] --> PARSER
    INIT --> EXT
    PARSER["v1/parser.py"] --> MODELS["v1/models.py<br/>(generated)"]
    subgraph EXT["v1/extensions/"]
        DOC["document.py"]
        BLD["builders.py"]
        VAL["validate_element.py"]
    end
    DOC --> MODELS
    DOC --> PARSER
    BLD --> MODELS
    VAL --> MODELS
    VAL --> PARSER
```

## 1. `v1/models.py` — Generated models

**Responsibility:** Provide Pydantic v2 classes, enums, and type aliases for every OSCAL element across all 8 document types.

- **GENERATED — never hand-edit.** Regenerate with `hatch run generate`. (Not to be confused with the top-level `oscal_bindings/models.py`, which is a hand-written alias module.)
- Top of file carries the `datamodel-codegen` banner (filename only; `--disable-timestamp`).
- Contains 8 document wrappers (`CatalogDocument`, `ProfileDocument`, `ComponentDefinitionDocument`, `SystemSecurityPlanDocument`, `AssessmentPlanDocument`, `AssessmentResultsDocument`, `PlanOfActionAndMilestonesDocument`, `MappingCollectionDocument`) plus the union root `OscalDocument`.
- Body models: `Catalog`, `Profile`, `SystemSecurityPlan`, `AssessmentPlan`, `AssessmentResults`, `PlanOfActionAndMilestones`, `ComponentDefinition`, `MappingCollection`, and hundreds of nested element models.
- Every type name is a canonical name from the naming manifest (`names.json` of the pinned spec artifact).
- Shared elements: `Metadata`, `BackMatter`, `BackMatterResource`, `BackMatterResourceRlink`, `Hash`, `DocumentId`, `Link`, `Property`, `MetadataRole`, `MetadataParty` (union alias), `Parameter` (union alias), `Part`, etc.
- 44 enums: `HashAlgorithm` (SHA-224 … SHA3-512), `LinkRel`, `ImplementationStatusState`, `ParameterSelectionHowMany`, and others. Closed enums are the field type; open enums are a union with the base datatype.
- 13 union `TypeAlias`es (`CatalogGroup`, `Merge`, `ProfileGroup`, `TaskTiming`, …), plus scalar `Annotated` aliases named from schema definition keys (`LocationUuid`).
- Models use `ConfigDict(extra='forbid')` and camelCase JSON aliases (e.g. `media-type`, `oscal-version`, `document-ids`).
- Every object model subclasses `OscalBaseModel` (`--base-class`); `OscalDocument` and `MappingCollectionMappings` stay `RootModel[...]`.

### 1a. `v1/_base.py` — `OscalBaseModel` (hand-written)

**Responsibility:** Default behavior inherited by all 185 generated object models. Imports only `pydantic` and stdlib.

| Symbol | Purpose |
|--------|---------|
| `OscalBaseModel.model_config` | `serialize_by_alias=True`; deliberately no `validate_by_name` / `populate_by_name` |
| `omit_none` | The `exclude_if` test of every field (`value is None`), so pydantic-core drops None values and no path emits `null`; `scripts/postprocess_models.py` adds `exclude_if=omit_none` to each field; `OscalBaseModel.__get_pydantic_json_schema__` restores `required` in the serialization schema |
| `OscalBaseModel.__init__` | Maps field-name kwargs to aliases; leaves the name if the alias is also passed so `extra='forbid'` rejects it. Marked `__pydantic_base_init__ = True` so `model_validate*` doesn't route through it |
| `_kwarg_aliases(cls)` | `functools.cache`'d `{name: alias}` for alias-differing fields, excluding names that are also some field's alias |

### 1b. `v1/_datatypes.py` — the four datatypes that a pattern does not define (hand-written)

**Responsibility:** The types that the models use for the OSCAL datatypes `uri`, `uri-reference`, `email-address`, and `date-time-with-timezone`. The hoist names each definition with `customTypePath`, so codegen emits these types at each site. Imports only `pydantic`, `pydantic_core`, and stdlib.

| Symbol | Value type | Checks |
|--------|-----------|--------|
| `OscalUri` | `str` (the input text) | The OSCAL pattern, then the RFC 3986 `URI` grammar. Each scheme is valid |
| `OscalUriReference` | `str` (the input text) | The RFC 3986 `URI-reference` grammar |
| `OscalEmailAddress` | `str` (the input text) | The two OSCAL patterns and the PRS-018 control-character rule (no character from U+0000 to U+001F or U+007F) |
| `OscalDateTimeWithTimezone` | `OscalDateTime` (`v1/_datetime.py`, a `datetime` subclass that keeps every fraction digit) | The OSCAL pattern on the input string; in Python input also a `datetime` whose serialization matches it. One error at the field, of the rule that failed (`string_pattern_mismatch`, `datetime_from_date_parsing`, `timezone_aware`, `string_type`) |

Each check runs in pydantic-core with the Rust `regex` engine. The pattern literals are the output of `translate` for the schema patterns; a test fails when one drifts.

## 2. `v1/parser.py` — Runtime parse/serialize/validate

**Responsibility:** Convert JSON ⇄ models and validate.

| Symbol | Kind | Purpose |
|--------|------|---------|
| `parse_oscal(data)` | function | `str \| bytes` → `OscalDocument` via `model_validate_json`, then a `json.loads` scan of an accepted document that rejects a duplicate key; each error entry holds a Normalized Path `location` (`v1/_locations.py`) |
| `parse_oscal_file(path)` | function | Reads file as **bytes**, delegates to `parse_oscal`; `FileNotFoundError` for a missing path, `OscalReadError` for another read failure |
| `OscalReadError` | exception | Subclass of `OSError`; a file-path parse raises it for a read failure that is not a missing path |
| `serialize_oscal(model, *, indent=2)` | function | `model_dump_json(by_alias=True, exclude_none=True)` |
| `validate_oscal(data)` | function | Returns `bool`, swallows errors |
| `parse_catalog`, `parse_profile`, `parse_component_definition`, `parse_system_security_plan`, `parse_assessment_plan`, `parse_assessment_results`, `parse_plan_of_action_and_milestones`, `parse_mapping_collection` | functions | Typed parsers; each `hasattr`-checks `doc.root` for the expected body attr, else raises `OscalParseError` |
| `OscalParseError` | class | Raised on parse/validation failure; carries `.errors` (list of Pydantic error dicts) |

### 2a. `v1/_versions.py` — the declared OSCAL version

**Responsibility:** Implement PRS-025 once for the parsers and profile resolution.

| Symbol | Purpose |
|--------|---------|
| `active_release()` | Reads `v1.__oscal_schema_version__` at call time |
| `major_digits(value)` | Leading ASCII digits without leading zeros, or `None`; never converts the value with `int` |
| `differs_in_major(value)` | Compares the major number with the active release; a value with no major number does not differ |
| `declared_in_document(doc)` | Reads the root key and `metadata.oscal-version` of one parsed wrapper |
| `declared_in_text(data)` | Probes the root key, body metadata, and string `oscal-version` of a failed JSON parse; ignores every other member |

## 3. `v1/extensions/document.py` — `OscalDoc` facade

**Responsibility:** Uniform, type-agnostic access to any parsed OSCAL document.

- `OscalDoc` uses `__slots__ = ("_wrapper",)`; constructor accepts an `OscalWrapper` or an `OscalDocument` (unwraps `.root`), else raises `TypeError`.
- Classmethods `from_json(str|bytes)` and `from_file(path)`.
- Properties: `wrapper`, `body`, `metadata`, `oscal_version`, `uuid`.
- `assessment_period() -> (OscalDateTime|None, OscalDateTime|None)` — defined only for Assessment Plan (walks `tasks[].timing`, including nested subtasks: `on-date`, `within-date-range`; `at-frequency` contributes nothing) and Assessment Results (aggregates `results[].start`/`.end`). Bounds are datetimes ordered by instant with every fraction digit (FAC-007): the earliest start and the latest end win, and an equal instant keeps the first value in document order (a task before its nested tasks). Each bound keeps its own offset. Raises `OscalAccessError` on other types.
- Type unions `OscalBody` and `OscalWrapper` (each an 8-way union), and the module-private `_WRAPPER_TO_BODY_ATTR` dispatch map.
- `OscalAccessError` — raised when a typed accessor is used on the wrong document type.
- `OscalUnknownElementTypeError` — raised by `validate_element` for an unrecognized element type; a category of its own, outside the parse errors.
- `OscalLimitExceededError` — raised by `validate_element` for an element over the depth limit (`limit` = `element_depth`); a category of its own, outside the parse errors.
- `OscalDocumentTypeMismatchError` (in `parser.py`) — a subclass of `OscalParseError` that the typed parsers raise for a document of another type. `OscalParseError.limit` names the documented limit that stopped a parse, else `None`.

## 4. `v1/extensions/builders.py` — back-matter builders

**Responsibility:** Ergonomic constructors for `back-matter` resource elements.

| Function | Notes |
|----------|-------|
| `OscalBuilderError(message, errors)` | A `ValueError` that is not an `OscalParseError`; `errors` holds the Pydantic-shaped entries |
| `make_hash(value, algorithm=HashAlgorithm.SHA_256)` | Accepts enum or string; a string that is a `HashAlgorithm` value gives the member, any other string goes to the model as is; one `model_validate` call |
| `make_rlink(href, *, media_type=None, hashes=None)` | One `model_validate` of a JSON-shaped object; items of `hashes` are validated, also an item made with `model_construct` |
| `make_resource(*, title, description, rlinks, uuid, key, document_ids)` | `key` gives the UUID version 5 of the key (an empty key, or a key with `uuid`, raises `OscalBuilderError`); with neither, a UUID4; one `model_validate` call, so `rlinks` and `document_ids` items are validated (`[]` or non-`DocumentId` items raise `OscalBuilderError`) |

## 5. `v1/extensions/validate_element.py` — element-level validation

**Responsibility:** Validate an arbitrary OSCAL element fragment (a dict) against its model.

- `_pascal_to_kebab(name)` — converts model class names to kebab element types.
- `_build_element_map()` — introspects `oscal_bindings.v1.models` for each manifest type by its run-time form (a `BaseModel` subclass, an `Enum` subclass, or a `types.UnionType` alias that `models` defines), building `{kebab-name: type}`; result cached in module-level `_ELEMENT_MAP`. The set is pinned by the `element-types/all` corpus case.
- `validate_element` calls `model_validate(element)` for a model, and a `TypeAdapter` (made on first use, cached in `_ADAPTERS`) for an enum or a union; dict input stays alias-only from the models' defaults.
- `get_supported_element_types() -> list[str]` — sorted kebab names.
- `validate_element(element: Any, element_type: str) -> ElementValidationResult` — raises `OscalUnknownElementTypeError` for an unrecognized type and `OscalLimitExceededError` for an element over the depth limit; otherwise returns a result with `valid` and a list of `ValidationError(location, message)`.
- Dataclasses `ElementValidationResult` and `ValidationError` (re-exported as `ElementValidationError`).

## 6. `v1/__init__.py` — version package surface

**Responsibility:** Enumerate the public API for OSCAL major version 1, and record the exact schema release.

- Re-exports only; defines no symbols of its own beyond `__oscal_schema_version__`.
- `from .models import *`, then explicit named imports from `.parser` and `.extensions`.
- `__oscal_schema_version__ = "1.2.3"` — the full OSCAL release of the spec artifact pin (and therefore of the models). A literal by design, because the package cannot import from `scripts/`. Tests assert that it equals `OSCAL_RELEASE` of the pin, and that `OSCAL_RELEASE` equals the release element of the artifact schema `$id`.
- `__all__` is the curated ~35-name surface (wrappers, parsers, facade, builders, validation, exceptions); the generated model names arrive via the star-import and are intentionally *not* in `__all__`.

## 7. Top-level re-exports — `oscal_bindings/`

**Responsibility:** Expose the `v1` surface at the top level (`oscal_bindings`, `.models`, `.parser`, `.extensions`), resolving to the identical objects. Four hand-written files, none of them generated:

| File | Behavior |
|------|----------|
| `__init__.py` | `from oscal_bindings.v1.models import *` (carries the generated names — bounded by `v1.__all__` if routed through `v1`, hence the direct import), `from oscal_bindings.v1 import *`, explicit re-export of `__oscal_schema_version__`, and `__all__ = list(v1.__all__)` so the surfaces cannot drift |
| `models.py` | `from oscal_bindings.v1.models import *` |
| `parser.py` | Re-exports `oscal_bindings.v1.parser` |
| `extensions/__init__.py` | Re-exports `oscal_bindings.v1.extensions`, with `__all__ = list(v1.extensions.__all__)` |

Explicit alias modules, not `sys.modules` aliasing — greppable, and `mypy`/`pdoc` handle them without special cases.

## 8. `scripts/` — code generation and release tooling

Not part of the installed package. `scripts/` is not a package: a script imports its siblings by plain name, and tests load scripts through `tests/support/scripts.py` (`load_script`). See `workflows.md` for the step sequence and `architecture.md` for the guards.

| File | Responsibility | Notable symbols |
|------|----------------|-----------------|
| `spec_artifact.py` | The one pin of the spec artifact (`0.13.0+oscal.1.2.3` + sha256), shared by `generate` and the tests; cache `tests/.corpus_cache/`. The artifact supplies the complete OSCAL schema (`artifact_paths(...).schema`), `names.json`, and the corpus, and the pin is the only selector of the OSCAL release | `SPEC_ARTIFACT_VERSION`, `SPEC_ARTIFACT_SHA256`, `SPEC_ARTIFACT`, `OSCAL_RELEASE`, `ensure_spec_artifact`, `artifact_paths`, `ArtifactPaths` |
| `pinned_archive.py` | Stdlib-only, cross-process-locked download (HTTPS only, HTTPS-only redirects, 64 MiB body cap), sha256 check before extraction, tar-slip-safe extraction with the `data` filter (Python 3.11.4+), atomic publish | `PinnedArchive`, `ensure_pinned_archive`, `http_get`, `build_https_opener`, `CorpusError`, `ResponseTooLargeError`, `FileLock` |
| `fetch_archive.py` | `mise run archive` (`hatch run fetch-archive`): downloads the pinned archive, checks its sha256, and writes it atomically to `tests/.corpus_cache/oscal-bindings-specs.tar.gz`, the file of `OSCAL_SPECS_ARCHIVE` that the pre-commit hook reads | `fetch_archive_file` |
| `manifest.py` | Validates `names.json`: JSON Schema (`jsonschema-rs`), format/release, schema sha256 against the schema bytes, unique names, resolvable pointers, type references | `validate_manifest`, `load_validated_manifest(paths, *, schema_bytes=None, schema_path=None)` (no bytes and no path means `paths.schema`), `read_schema_bytes`, `ManifestError` |
| `hoist_names.py` | Reads the artifact schema from `paths.schema` one time, and writes `build/codegen/oscal_complete_schema.json`, in which each manifest site is `definitions/<Name>` with a `$ref` at the site, and the four hand-written datatypes carry `customTypePath` | `hoist`, `HoistError`, `OUTPUT` |
| `postprocess_models.py` | Phase 1 structure fixes and pattern placement (`place_patterns`), adds union aliases / `MappingCollectionMappings` / `OscalDocument`, names scalar aliases, applies three guards against the manifest | `postprocess`, `guard_failures`, `PostprocessError`, `add_union_aliases`, `add_single_or_many`, `rename_document_union`, `scalar_renames`, `collapse_scalar_root_models`, `place_patterns`, `scalar_names`, `import_bindings`, `artifact_schema_path`, `load_manifest(schema_bytes)`, `write_atomically`, `parse_args`/`main` (`--models`/`--schema`, each with its own default, `--schema` resolved in `main` to the artifact schema; `--output`, defaulting to `--models`) |
| `build_docs.py` | Runs pdoc for `hatch run docs`. Corrects the pdoc output for the generated Pydantic models (plain field types, no `PydanticUndefined` default, no `RootModel` docstring), passes `docs/pdoc-templates/` and a source link built from `DOCS_SOURCE_REF`, then checks the output files and exits non-zero on a defect | `apply_corrections`, `strip_annotated`, `check_output`, `pdoc_arguments`, `main` |
| `regex_translation.py` | `translate`: maps an ECMA-262 pattern of the schema to the Rust `regex` dialect (`.` and `\s`); errors on lookaround, back-references, `\d`, `\w`, `\b`, an inline flag | `translate`, `RegexTranslationError` |
| `bench_serialization.py` | Parse and serialize time benchmark (numbers in `docs/PERFORMANCE.md`) | — |
| `bench_memory.py` | Peak-memory benchmark of a parse (numbers in `docs/PERFORMANCE.md`) | — |
| `perf_benchmark.py` | Controller of the OSCAL performance benchmark: checks the detached clone at `BENCHMARK_COMMIT`, the prepared inputs, and the source tree; starts one row process for timing and one for memory of each row; writes and validates the result file and prints the table | `BENCHMARK_COMMIT`, `BENCHMARK_CONSTRAINTS_RELEASE`, `check_clone`, `check_inputs`, `declared_values`, `apply_rejection_rule`, `validate_result`, `write_result`, `main` |
| `perf_benchmark_row.py` | One process for one benchmark row: reads the input bytes before timing, times the first call, warms up, takes the samples, or reads resident memory; checks the outcome against the input list | `count_model`, `hash_control_ids`, `warmups_needed`, `batch_size_for`, `current_rss_bytes`, `peak_rss_bytes`, `run_time`, `run_memory`, `main` |

## 9. `tests/` — test suite

| Module | Covers |
|--------|--------|
| `test_parser.py`, `test_document.py`, `test_builders.py`, `test_validate_element.py` | One per source component; test classes group scenarios (`TestAssessmentPeriod`, `TestMakeResource`, `TestTypedParsers`) |
| `test_oscal_bindings.py` | Import smoke test **and** top-level parity: every name in the public-surface snapshot imports from `oscal_bindings`, all three top-level module paths resolve, type identity holds across paths, and `__oscal_schema_version__` is semver-shaped, equals the release of the pin, and the release of the pin matches the artifact schema `$id` |
| `test_manifest.py` | Manifest validation: the released manifest passes; changed copies fail each check |
| `test_hoist_names.py` | Hoist: every site becomes a `$ref`, no old site keys remain, deterministic output, merge and closed-enum guards, and corpus-level equivalence of the hoisted and artifact schemas |
| `test_postprocess.py` | Post-processor units: phase 1, the added manifest types, the three guards (each lists every offender), and CLI argument combinations |
| `test_prop_postprocess.py` | Hypothesis property tests for the post-processor |
| `test_closed_enums.py` | Closed enums accept their values, reject others with `OscalParseError`, and serialize back to strings |
| `test_prop_version_package.py` | Properties 3–6: published-surface round trip, type identity across the top-level and `v1` paths, version-constant consistency, namespace stability |
| `support/version_package.py` | Public-surface `__all__` snapshot and schema `$id` helpers shared by the import-path tests |
| `support/corpus.py` | Shared fixtures/corpus helpers; imports `PinnedArchive` from `scripts/pinned_archive.py` |
| `support/spec_artifact.py` | Reads the pin from `scripts/spec_artifact.py`; `corpus_root()` and `schema_path()` return paths inside the fetched artifact |
| `support/oscal_shape.py` | OSCAL-shape checks of serialized output; `schema_property_names()` reads the artifact schema lazily on first use (cached) |
| `support/scripts.py` | `load_script(name)`: loads `scripts/<name>.py` in the test process |
