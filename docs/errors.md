# Errors

## Parse errors

```python
from oscal_bindings import parse_oscal, OscalParseError

try:
    parse_oscal(invalid_json)
except OscalParseError as e:
    print(e)          # Human-readable message
    print(e.errors)   # One entry for each fault, with its location
```

The root key of the input (`catalog`, `profile`, and so on) selects the one document type that the parser validates the input against. So `e.errors` holds only the errors of that document type.

Each entry has a `location`: the [Normalized Path](https://www.rfc-editor.org/rfc/rfc9535.html#name-normalized-paths) (RFC 9535) of the failing node, for example `$['catalog']['controls'][0]['id']`. The path holds no class name and no union label. For a missing member or an unknown member, it is the path of the object that holds the member. An entry for a JSON limit has the location `$`. An entry has no `loc` and no `url`. A YAML parse that finds scalars matching no grammar returns those entries first, followed by the schema entries (see [YAML](yaml.md)).

A JSON object that has the same key twice is an `OscalParseError` with no entries. The binding reports it only for a document that is otherwise valid, so a document with a schema fault gets the schema entries. A `validate_element` failure has a `location` too. It starts with `$[0]`, for example `$[0]['how-many']`.

**Breaking change:** earlier releases gave each entry a `loc` tuple and a `url`, and each `validate_element` failure a dotted `path`. Read `entry["location"]` and `failure.location` instead.

An input with no known root key gives one entry with the `type` `oscal_document_type` and the `location` `$`. For a JSON object, its message names the keys of the object:

```text
Not an OSCAL document: no known root key (found: 'assessment_plan')
```

The `input` of an entry is the failing value when that value is a string, a number, a boolean, or a null. When the failing value is an object or an array, `input` is the sentinel `OscalParseError.OMITTED_INPUT` (shown as `<omitted input>`), so the error holds no copy of the document. Use `location` to find the value in your own input. The sentinel stays the same object through `copy` and `pickle`. To write the entries as JSON, pass `default=repr`:

```python
if entry["input"] is OscalParseError.OMITTED_INPUT:
    ...
json.dumps(e.errors, default=repr)
```

An entry for a [resource limit](limits.md) has `input` `None`.

## The declared OSCAL version

The declared version is `metadata.oscal-version` of the one document that the root keys name, when that value is a string. A `revisions` entry does not supply it. The major number is the integer of the leading ASCII digits, so `1.0.0-rc2` has major 1 and `abc` has none.

A declared major number other than the major of the active release is a parse error. Its entry has the `type` `oscal_version_major`, the `location` `$['<document>']['metadata']['oscal-version']`, and the `input` of the declared text. It also appears with other schema faults. When another entry already names that location, such as a failure of the version pattern, that entry is the one entry of the value. A value with no major number is accepted, and `validate_oscal` returns `False` only when the major number differs.

`OscalParseError.version` holds the version property. It is an `OscalDeclaredVersion` with the members `declared` and `release` when the input is JSON text with no duplicate key and no lone surrogate, the declared version is not the text of the active release, and the error identifies no limit. Each other parse error has `version` `None`. Test it with `error.version is not None`. For an error of any class, use `getattr(error, "version", None) is not None`.

**Breaking change:** earlier releases accepted a document whose declared major version differed from the active release. All parse operations now raise `OscalParseError` for it, and `validate_oscal` returns `False`.

## Constraint failures

A document can conform to the OSCAL JSON Schema and still break a rule that the schema cannot state, for example a SHA-256 hash value of 63 digits, or a control property with a name that OSCAL does not define. The binding checks these rules with the constraint manifest of the pinned spec artifact, after the schema check succeeds. The manifest ships in the package, so the check needs no network and no other file.

A document that fails the manifest raises `OscalParseError`. Its `errors` hold one entry for each failure, and the entry has these keys:

| Key | Value |
|---|---|
| `type` | `constraint_failure` |
| `id` | The `id` of the manifest entry that fails, for example `oscal-control-prop-name` |
| `location` | The Normalized Path of the failing node, for example `$['catalog']['controls'][0]['props'][0]['name']` |
| `msg` | A message that names the `id` |
| `input` | The value of the failing node, or `OscalParseError.OMITTED_INPUT` for an object or an array |

An entry for a schema failure or for a limit has no key `id`. A document that fails the schema gives schema entries only, and no constraint entry. The entries are in the order of their locations. Entries at one location are in the order of the manifest, and one location can have several entries. The message of the error is `Failed to parse OSCAL document: <n> validation error(s)`, where `<n>` is the number of entries. The rules hold for the JSON and the YAML parse operations alike, and for the typed parsers and `OscalDoc`. A YAML input with a scalar that matches no grammar (see [YAML](yaml.md)) gets its YAML entries and its schema entries, and no constraint entry.

```python
try:
    parse_oscal(text)
except OscalParseError as e:
    for entry in e.errors:
        if entry["type"] == "constraint_failure":
            print(entry["id"], entry["location"])
```

`validate_oscal` returns `False` for such a document and raises no error.

### Elements

`validate_element` applies the same manifest to an element that conforms to the schema. A failure of a constraint has the attribute `id`, the `id` of the manifest entry, and its `location` starts with `$[0]`, the position of the element in an array that holds only the element. A failure of the schema has `id` `None`, and an element that fails the schema has no constraint failure. For an element that is a list of items (the type `mapping-collection-mappings`), the location of a failure in item `k` is `$[0][k]` followed by the path in that item.

```python
from oscal_bindings import validate_element

result = validate_element({"algorithm": "SHA-256", "value": "a" * 63}, "hash")
result.valid                      # False
result.errors[0].id               # 'oscal-check-hash-length-SHA2-3-256'
result.errors[0].location         # "$[0]['value']"
```

An element holds no document, so the entries that look up a key in a document (`index` and `index-has-key` in the manifest) are not applied to it. A reference that no element defines is valid in an element.

`make_hash`, `make_rlink`, and `make_resource` check the element that they build in the same way and raise `OscalBuilderError` for each failure (see [Building and serializing models](models.md)).

**Breaking change:** earlier releases accepted a document that conforms to the schema and fails the constraint manifest. Now `parse_oscal`, `parse_oscal_file`, the typed parsers, the YAML parsers, `OscalDoc.from_json`, and `OscalDoc.from_file` raise `OscalParseError` for it, and `validate_oscal` returns `False`. There is no switch to turn the check off. The rules that read another document (a `provided-by` link into a leveraged system) stay partial during a parse. [`check_remote_constraints`](remote-constraints.md) resolves those links and returns their failures.

## Error categories

A typed parser (JSON or YAML) raises `OscalDocumentTypeMismatchError` for a document of another type. It is a subclass of `OscalParseError`, so `except OscalParseError` also catches it. `validate_element` raises `OscalUnknownElementTypeError` for an element type that the library does not recognize. That error is a category of its own, outside the parse errors. `validate_element` raises `OscalLimitExceededError` for an element over the [element depth limit](limits.md#element-validation). That error is a category of its own too, and its `limit` is `element_depth`. A file-path parse raises `FileNotFoundError` when no file can exist at the path, and `OscalReadError` for each other read failure (a directory, a permission failure, a loop of symbolic links). `OscalReadError` is a subclass of `OSError`, not of `OscalParseError` or of `FileNotFoundError`, so `except OSError` catches both file categories and `except OscalParseError` catches neither. Test the category of an error with `isinstance`.

The resolution operations use three more categories. Each one has no parent category:

1. `OscalReferenceError`: a reference error. `resolve_import` and `resolve_document_link` raise it for an invalid base URI, a relative reference with no base URI, a resource with no readable candidate, or a `base64` value that is not canonical RFC 4648. `resolve_import` also raises it when the reference does not name a supported import `href`. `check_remote_constraints` raises it for an invalid base URI in both modes, and for a relative link with no base URI in strict mode.
2. `OscalIntegrityError`: an integrity error. `resolve_import`, `resolve_document_link`, and `check_remote_constraints` in strict mode raise it when a supported hash does not match the content of an `rlink`.
3. `OscalResolutionError`: a resolution error. `resolve_profile` raises it for an import cycle, a result that is not schema-valid, an `oscal-version` whose major number differs from the active release (also when the value is not comparable, such as `2.0.0-rc1`), or an imported document whose parse error carries the version property of another major version (see [Profile resolution](profile-resolution.md#errors)). A value that is not three ASCII-digit numbers with no leading zero is skipped for the result version, not an error by itself.

The link operations raise `OscalAccessError` for a location that is not a link of the required kind. `resolve_link` reads no target and raises neither `OscalReferenceError` nor `OscalIntegrityError`. `check_remote_constraints` raises `OscalDocumentTypeMismatchError` in strict mode when a target is not a system security plan.

Each class is a direct subclass of `Exception`. No class is a subclass of `OscalParseError` or `FileNotFoundError`, or of another class in this list. The parse operations do not raise these resolution categories.
