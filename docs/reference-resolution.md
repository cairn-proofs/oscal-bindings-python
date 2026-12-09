## Reference resolution

The binding can follow an import, a back-matter `link`, or a leveraged-authorization document link. It adds no file or
network resolver. The caller supplies a resolver and owns every external read.

### The resolver callable

`resolve_import` and `resolve_document_link` take a `resolver` argument. The resolver is a plain callable with this
shape:

```python
def resolver(uri: str) -> tuple[bytes, str]:
    ...
```

The binding gives the resolver an absolute URI without a fragment. The resolver returns a `(content, retrieval_uri)`
pair. `content` holds the target bytes, and `retrieval_uri` names the URI that supplied them. A named tuple with
`content` and `retrieval_uri` fields works too.

The resolver reports a missing target with `FileNotFoundError`. It reports each other read failure with
`OscalReadError`. The operation preserves both categories. It wraps any other exception in `OscalReadError` and keeps
the original exception as the cause.

This example resolves a profile import from an in-memory table:

```python
import json
from oscal_bindings import parse_oscal, resolve_import

catalog = {
    "catalog": {
        "uuid": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
        "metadata": {
            "title": "Catalog",
            "last-modified": "2026-01-01T00:00:00Z",
            "version": "1.0",
            "oscal-version": "1.2.3",
        },
    }
}
profile = {
    "profile": {
        "uuid": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
        "metadata": {
            "title": "Profile",
            "last-modified": "2026-01-01T00:00:00Z",
            "version": "1.0",
            "oscal-version": "1.2.3",
        },
        "imports": [
            {"href": "https://example.org/catalog.json", "include-all": {}}
        ],
    }
}
targets = {
    "https://example.org/catalog.json": (
        json.dumps(catalog).encode(),
        "https://example.org/catalog.json",
    )
}

def resolver(uri: str) -> tuple[bytes, str]:
    return targets[uri]

document = parse_oscal(json.dumps(profile))
target, base_uri = resolve_import(
    document,
    "$['profile']['imports'][0]['href']",
    None,
    resolver,
)
assert base_uri == "https://example.org/catalog.json"
```

### Locations and results

Each operation takes one Normalized Path. `resolve_import` takes the path of an import `href` member:

```text
$['profile']['imports'][0]['href']
```

`resolve_link` and `resolve_document_link` take the path of a `link` object:

```text
$['system-security-plan']['system-implementation']['leveraged-authorizations'][0]['links'][0]
```

The operations accept an `OscalDocument` from `parse_oscal`, or a typed wrapper such as the `ProfileDocument` from
`parse_profile`. Any other value raises `TypeError`.

`resolve_import` and `resolve_document_link` return `(target, base_uri)`. `target` is the parsed `OscalDocument`.
`base_uri` is the retrieval URI for resolver content. For base64 content it is the source document base URI, or `None`
when the caller gave no base URI.

`resolve_link` reads no target. It returns the `BackMatterResource` selected by the `index-back-matter-resource` rules
of the constraint manifest.

### Base URIs, resources, and integrity

Pass the document base URI as `base_uri`, or pass `None`. A base URI must be an absolute RFC 3986 URI. A relative href
needs a base URI. The binding resolves URI references with RFC 3986 and removes dot segments. It preserves host case,
percent escapes, and other components.

A fragment `href` names a back-matter resource by exact UUID text. For an `import-component-definition`, the search
also checks earlier imports in document order. The search resolves an earlier import only when it reaches that
import. It stops at the first matching resource.

The binding selects an `rlink` with no media type or a JSON type first. It selects a YAML `rlink` next when YAML support
is available. It reads only the first candidate. If no `rlink` is usable, it reads a base64 value with no media type or
a supported type. Before parsing an `rlink`, the binding checks every supported hash. A mismatch raises
`OscalIntegrityError`.

### YAML targets

The binding detects JSON when the first significant byte is `{`. Otherwise it parses the target as YAML. YAML parsing
needs the `yaml` extra. Without that extra, the YAML operation raises `ImportError` with the installation command. The
binding offers no setting that changes this behavior.

### Offered resolvers

The binding offers no resolver operation. Each caller decides which URI schemes to read and implements that policy in
its resolver. `OscalResolutionError` remains reserved for profile resolution.