# Interfaces

The library is consumed as a Python import. Its "interface" is the set of public symbols re-exported from `oscal_bindings.v1` (the full list lives in `src/oscal_bindings/v1/__init__.py` `__all__`) plus the code-generation contract.

## Import Paths

```python
from oscal_bindings.v1 import parse_oscal_file, serialize_oscal   # preferred for new code
from oscal_bindings import parse_oscal_file, serialize_oscal      # equivalent
```

Both resolve to the **same objects** — the top level is a pure re-export, not a wrapper layer, so `isinstance` agrees regardless of which path a class came from. The top-level submodule paths `oscal_bindings.models`, `oscal_bindings.parser`, and `oscal_bindings.extensions` also resolve, via explicit alias modules.

```python
from oscal_bindings.v1 import __oscal_schema_version__   # "1.2.3" — also on the top level
```

## Public API Surface

All symbols are importable directly: `from oscal_bindings.v1 import <symbol>`. Callers never import from submodules.

### Parsing functions (`str | bytes` in)

```python
parse_oscal(data: str | bytes) -> OscalDocument
parse_oscal_file(path: Path | str) -> OscalDocument
```

Typed parsers (each returns the corresponding `*Document` wrapper, raising `OscalParseError` if the body type doesn't match):

```python
parse_catalog                        -> CatalogDocument
parse_profile                        -> ProfileDocument
parse_component_definition           -> ComponentDefinitionDocument
parse_system_security_plan           -> SystemSecurityPlanDocument
parse_assessment_plan                -> AssessmentPlanDocument
parse_assessment_results             -> AssessmentResultsDocument
parse_plan_of_action_and_milestones  -> PlanOfActionAndMilestonesDocument
parse_mapping_collection             -> MappingCollectionDocument
```

### Serialization & validation

```python
serialize_oscal(model, *, indent: int | None = 2) -> str   # pretty by default; indent=None → compact
validate_oscal(data: str | bytes) -> bool                  # never raises
```

### Facade

```python
OscalDoc(wrapper)                    # wraps OscalWrapper or OscalDocument
OscalDoc.from_json(data: str | bytes) -> OscalDoc
OscalDoc.from_file(path) -> OscalDoc
# properties: .wrapper .body .metadata .oscal_version .uuid
OscalDoc.assessment_period() -> tuple[OscalDateTime | None, OscalDateTime | None]   # AP/AR only
```

### Builders

```python
make_hash(value: str, algorithm: str | HashAlgorithm = HashAlgorithm.SHA_256) -> Hash
make_rlink(href: str, *, media_type: str | None = None, hashes: list[Hash] | None = None) -> BackMatterResourceRlink
make_resource(*, title=None, description=None, rlinks=None, uuid=None, key=None, document_ids=None) -> BackMatterResource
```

### Element validation

```python
validate_element(element: dict | None, element_type: str) -> ElementValidationResult
get_supported_element_types() -> list[str]     # sorted kebab-case names
```

### Exported types & exceptions

- Document wrappers: `OscalDocument`, `CatalogDocument`, `ProfileDocument`, `ComponentDefinitionDocument`, `SystemSecurityPlanDocument`, `AssessmentPlanDocument`, `AssessmentResultsDocument`, `PlanOfActionAndMilestonesDocument`, `MappingCollectionDocument`
- Unions: `OscalBody`, `OscalWrapper`
- Result/support types: `ElementValidationResult`, `ElementValidationError`, `DocumentId`, `OscalDeclaredVersion` (`declared`, `release`)
- Exceptions: `OscalParseError` (has `.errors`, `.limit`, and `.version`), `OscalAccessError`
- Metadata: `__oscal_schema_version__` (a string, deliberately not in `__all__`)
- Plus everything from the generated models via `from oscal_bindings.v1.models import *`

## Interaction Sequences

Typed parse:

```mermaid
sequenceDiagram
    participant C as Caller
    participant P as parse_catalog
    participant O as parse_oscal
    participant M as OscalDocument
    C->>P: parse_catalog(json)
    P->>O: parse_oscal(json)
    O->>M: model_validate_json(data)
    M-->>O: OscalDocument
    O-->>P: doc
    P->>P: hasattr(doc.root, "catalog")?
    alt matches
        P-->>C: CatalogDocument (doc.root)
    else mismatch
        P-->>C: raise OscalParseError
    end
```

Facade access:

```mermaid
sequenceDiagram
    participant C as Caller
    participant D as OscalDoc
    C->>D: OscalDoc.from_file("ssp.json")
    D->>D: parse_oscal_file → wrap
    C->>D: doc.metadata.title
    D->>D: body = getattr(wrapper, _WRAPPER_TO_BODY_ATTR[type])
    D-->>C: metadata.title
```

## Error-Handling Contract

| Situation | Behavior |
|-----------|----------|
| Invalid JSON / invalid UTF-8 bytes | `OscalParseError` (from `parse_oscal`) |
| Schema validation failure | `OscalParseError` with `.errors` = Pydantic error dicts |
| File missing (`ENOENT`, `ENOTDIR`, or an unrepresentable path) | `FileNotFoundError` (from a file-path parse, includes path) |
| File that cannot be read for another reason (directory, permission, symlink loop, I/O error) | `OscalReadError` (a subclass of `OSError`, outside the parse errors; `filename` and message name the path) |
| Typed parser, wrong document type | `OscalDocumentTypeMismatchError("Document is not a …")` (subclass of `OscalParseError`) |
| `assessment_period()` on non-AP/AR | `OscalAccessError` |
| `OscalDoc(...)` with unrelated object | `TypeError` |
| `validate_element` unrecognized element type | `OscalUnknownElementTypeError` (outside the parse errors) |
| `validate_element` element over the depth limit (nested too deep, or holds itself) | `OscalLimitExceededError` (outside the parse errors; `.limit` = `element_depth`) |
| Builders with invalid input (also an empty `key`, or a `key` with a `uuid`) | `OscalBuilderError` (a `ValueError`, outside the parse errors; `.errors` = entries) |
| `validate_oscal` on invalid input | returns `False` (never raises) |

## Code-Generation Interface (build-time)

Not a runtime interface, but a contract between the schema and the models:

- **Inputs:** `oscal_complete_schema.json` and `names.json` of the spec artifact pinned in `scripts/spec_artifact.py`. The pin is the only selector of the schema and its release.
- **Command:** `hatch run generate` → `python scripts/hoist_names.py && datamodel-codegen --input ./build/codegen/oscal_complete_schema.json --output ./build/codegen/models.py ... && python scripts/postprocess_models.py --models ./build/codegen/models.py --output src/oscal_bindings/v1/models.py`
- **Output:** `src/oscal_bindings/v1/models.py` (replaced atomically, only when every guard passes); `build/codegen/oscal_complete_schema.json` and `build/codegen/models.py` as intermediate build files

The scripts' CLI contracts:

```
hoist_names.py [--output PATH]
postprocess_models.py [--models PATH] [--schema PATH] [--output PATH]   # --output defaults to --models
```

Each post-processor argument has its own independent default, so a bare invocation and a one-argument invocation both work. An omitted `--schema` resolves at call time to the schema of the pinned spec artifact. A missing path exits non-zero naming the path. An invalid manifest (including a `schema.sha256` that does not match `--schema`), a hoist guard, or a post-processor guard also exits non-zero, and each lists every failure at once. On a failure nothing is written to the output path; the post-processor writes `--output` through a temp file and `os.replace`.

Every type name in `models.py` is a canonical name from the naming manifest, and the only other module-level names are scalar aliases. Downstream code uses those names. See `data_models.md` and `workflows.md`.
