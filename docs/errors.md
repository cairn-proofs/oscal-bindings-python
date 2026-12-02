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

## Error categories

A typed parser (JSON or YAML) raises `OscalDocumentTypeMismatchError` for a document of another type. It is a subclass of `OscalParseError`, so `except OscalParseError` also catches it. `validate_element` raises `OscalUnknownElementTypeError` for an element type that the library does not recognize. That error is a category of its own, outside the parse errors. `validate_element` raises `OscalLimitExceededError` for an element over the [element depth limit](limits.md#element-validation). That error is a category of its own too, and its `limit` is `element_depth`. A file-path parse raises `FileNotFoundError` when no file can exist at the path, and `OscalReadError` for each other read failure (a directory, a permission failure, a loop of symbolic links). `OscalReadError` is a subclass of `OSError`, not of `OscalParseError` or of `FileNotFoundError`, so `except OSError` catches both file categories and `except OscalParseError` catches neither. Test the category of an error with `isinstance`.
