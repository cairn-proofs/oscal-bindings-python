## Profile resolution

`resolve_profile` resolves an OSCAL profile and its imports into one catalog, as the NIST OSCAL Profile Resolution
specification states. The binding adds no file or network resolver. The caller supplies a resolver, as for
[reference resolution](reference-resolution.md), and a timestamp. The operation reads no clock and no file.

### The call

```python
import json
from oscal_bindings import CatalogDocument, parse_oscal, resolve_profile, serialize_oscal

catalog = {
    "catalog": {
        "uuid": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
        "metadata": {
            "title": "Catalog",
            "last-modified": "2026-01-01T00:00:00Z",
            "version": "1.0",
            "oscal-version": "1.2.3",
        },
        "controls": [{"id": "ac-1", "title": "Policy"}, {"id": "ac-2", "title": "Accounts"}],
    }
}
profile = {
    "profile": {
        "uuid": "6ba7b810-9dad-41d1-80b4-00c04fd430c8",
        "metadata": {
            "title": "Profile",
            "last-modified": "2026-01-01T00:00:00Z",
            "version": "1.0",
            "oscal-version": "1.2.3",
        },
        "imports": [
            {
                "href": "https://example.org/catalog.json",
                "include-controls": [{"with-ids": ["ac-1"]}],
            }
        ],
    }
}


def resolver(uri: str) -> tuple[bytes, str]:
    return json.dumps(catalog).encode(), uri


resolved = resolve_profile(
    parse_oscal(json.dumps(profile)),
    "https://example.org/profile.json",
    resolver,
    "2026-01-02T00:00:00Z",
)
print([control.id for control in resolved.controls])
print(serialize_oscal(CatalogDocument(catalog=resolved))[:20])
```

The four arguments go by position or by name:

1. `document`: an `OscalDocument` from `parse_oscal`, or a `ProfileDocument` from `parse_profile`. A document of another
   type raises `OscalAccessError`. A value that is not a document raises `TypeError`.
2. `base_uri`: the absolute base URI of the profile, or `None`. A relative base URI raises `OscalReferenceError`, and
   the resolver does not run. The URI without its fragment becomes the `source-profile` link of the result. With `None`,
   the metadata holds the `source-profile-uuid` prop with the `uuid` of the profile.
3. `resolver`: the callable of [reference resolution](reference-resolution.md#the-resolver-callable). The operation
   gives it an absolute URI without a fragment. An imported profile resolves first, with the retrieval URI of its target
   as its base URI.
4. `timestamp`: a `str` of the `date-time-with-timezone` form, such as `2026-01-02T00:00:00Z`. It becomes
   `metadata.last-modified`. A value that is not a `str` raises `TypeError`. A string with no timezone gives an
   `OscalResolutionError`, because the result is not schema-valid.

### The result

The result is a `Catalog`, the body of a catalog document. It is not a `CatalogDocument`. To serialize it, put it in a
`CatalogDocument`, as the example shows, and call `serialize_oscal`. The operation changes neither the profile nor a
document that the resolver gave, and the result shares no object with them.

The `uuid` of the result is a UUID version 5. Its name is the canonical JSON form of the catalog without its `uuid`.
The same profile, imports, base URI, and timestamp give the same `uuid`. Another timestamp or other content gives
another one.

The result is valid against the OSCAL schema. It can still fail the constraint manifest, for example when a resolved
control has no statement part. The operation does not evaluate the manifest. For the same reason, it reads each import
target against the schema only: a target that fails the manifest still resolves.

### The result version

The result takes the highest `oscal-version` of the profile and its imports that has the form of three ASCII-digit
numbers with no leading zero, capped at the active release. A value of another form, such as `1.0.0-rc2`, `1.2`, or
`1.02.0`, takes no part. When no value is comparable, or the highest is newer than the active release, the result uses
the active release. The major-number check is separate: a value whose leading ASCII digits name another major number,
also `2.0.0-rc1`, raises `OscalResolutionError`.

**Breaking change:** a value that is not `MAJOR.MINOR.PATCH` no longer raises a resolution error by itself. It is
skipped for the result version.

### Merge and modify details

A custom group copies each included group with its `id`, in import order and then document order. Each copied `title`
and `class` replaces the earlier value when present, and the copied `params`, `props`, `links`, and `parts` append in
that order (PRR-032).

An `add` with `by-id` and `position` `starting` or `ending` replaces the `title` of a part or a control, or gives it a
title. A target model with no `title`, such as a param, ignores it. The operation ignores the `title` for `before` and
`after` (PRR-052).

A markup value is a string whose nearest member name, through arrays, is one of `choice`, `description`, `label`,
`prose`, `remarks`, `text`, `title`, or `usage`. A `prop` `value` is not a markup value. An insert marker such as
`{{insert:param,p1}}` names a param only in a markup value. A `#` reference counts in every string (PRR-053, PRR-038).

### Errors

1. `OscalAccessError`: the document is not a profile.
2. `OscalReferenceError`: the base URI is not an absolute URI, or an `href` cannot resolve.
3. `OscalResolutionError`: the result, or the catalog that an imported profile resolves to, is not schema-valid. This
   error also reports an import cycle, an `oscal-version` whose major number differs from the active release (also for
   a value that PRR-027 does not compare, such as `2.0.0-rc1`), and an imported document whose parse error carries the
   version property of another major version (PRR-041). The last error has no cause and no context. When a schema check
   fails, the `ValidationError` is the cause of the error.
4. The classes of [reference resolution](reference-resolution.md) for each other import failure: `FileNotFoundError`,
   `OscalReadError`, `OscalIntegrityError`, `OscalParseError`, and `OscalDocumentTypeMismatchError`. An imported
   document whose parse error has a `version` with another major version gives `OscalResolutionError` instead of
   `OscalParseError`.

A cycle is a profile that imports itself, directly or through other profiles. The operation reports it before it calls
the resolver for a URI that a profile on the import chain already holds, and after it reads a target with the `uuid`
of a profile on the chain.

### Limits

The operation sets no limit on the length of the import chain. A chain of distinct profiles that is deeper than the
Python recursion limit ends in `RecursionError`. A diamond of imports reads the shared profile once for each path,
because the operation caches no read by URI.

For the cost on the NIST SP 800-53 profiles, see [PERFORMANCE.md](PERFORMANCE.md).
