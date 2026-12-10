# Remote constraint checks

A system security plan can have a `provided-by` link that names a `by-component` of a leveraged system. Only the
leveraged plan holds that `by-component`, so a parse cannot decide whether the reference has a target. The parse
operations keep the index partial and report no failure. `check_remote_constraints` resolves each document link of a
leveraged authorization, adds the remote keys to the index, and returns the failures of that index.

## The call

```text
check_remote_constraints(document, base_uri, resolver, strict)
```

All four arguments are required. Pass them by position or by name.

| Argument | Meaning |
|---|---|
| `document` | An `OscalDocument` from `parse_oscal`, or one typed wrapper such as `SystemSecurityPlanDocument`. Any other value raises `TypeError`. A document with no remote index returns an empty list. |
| `base_uri` | The absolute base URI of the document, or `None`. A relative link needs a base URI. A value that is not an absolute URI raises `OscalReferenceError` before the resolver runs. |
| `resolver` | A callable with the shape `resolver(uri) -> (content, retrieval_uri)`, as for `resolve_import` and `resolve_document_link`. The binding gives it an absolute URI without a fragment. `content` is `bytes`, and `retrieval_uri` is an absolute URI string. |
| `strict` | A `bool`. `False` leaves an index with an unresolved document link incomplete and gives no failure for it. `True` raises the error of the first document link that does not resolve. A value of another type, including `0`, `1`, and `None`, raises `TypeError` before any other check. |

The result is a new `list` of `ValidationError` values (exported as `ElementValidationError`), ordered by location and
then by the position of the manifest entry. The list is empty when no reference fails.

| Attribute | Value |
|---|---|
| `id` | The `id` of the manifest entry that fails, for example `oscal-by-component-uuid-index`. |
| `location` | The Normalized Path of the failing node from the document root, for example `$['system-security-plan']['control-implementation']['implemented-requirements'][0]['by-components'][0]['links'][0]`. |
| `message` | A message that names the `id`. |

The example builds two small plans. The `provided-by` link of the local plan names the `by-component` of the
leveraged plan.

```python
import json

from oscal_bindings import check_remote_constraints, parse_oscal


def make_ssp(by_component_uuid, provided_by=None, leveraged_href=None):
    by_component = {
        "component-uuid": "00000000-0000-4000-8000-000000000055",
        "uuid": by_component_uuid,
        "description": "Implemented.",
    }
    if provided_by is not None:
        by_component["links"] = [
            {"href": f"#{provided_by}", "rel": "provided-by"}
        ]
    implementation = {
        "components": [
            {
                "uuid": "00000000-0000-4000-8000-000000000055",
                "type": "this-system",
                "title": "This System",
                "description": "The system.",
                "status": {"state": "operational"},
            }
        ]
    }
    if leveraged_href is not None:
        implementation["leveraged-authorizations"] = [
            {
                "uuid": "00000000-0000-4000-8000-000000000056",
                "title": "Leveraged System",
                "party-uuid": "00000000-0000-4000-8000-000000000052",
                "date-authorized": "2024-01-02",
                "links": [
                    {"href": leveraged_href, "rel": "system-security-plan"}
                ],
            }
        ]
    return {
        "system-security-plan": {
            "uuid": "00000000-0000-4000-8000-0000000000b1",
            "metadata": {
                "title": "Example",
                "last-modified": "2024-01-02T03:04:05Z",
                "version": "1.0.0",
                "oscal-version": "1.2.3",
                "parties": [
                    {
                        "uuid": "00000000-0000-4000-8000-000000000052",
                        "type": "organization",
                        "name": "Provider",
                    }
                ],
            },
            "import-profile": {"href": "https://example.org/profile.json"},
            "system-characteristics": {
                "system-ids": [{"id": "s1"}],
                "system-name": "System",
                "description": "A system.",
                "system-information": {
                    "information-types": [
                        {
                            "uuid": "00000000-0000-4000-8000-000000000043",
                            "title": "Type",
                            "description": "A type.",
                            "confidentiality-impact": {"base": "fips-199-low"},
                            "integrity-impact": {"base": "fips-199-low"},
                            "availability-impact": {"base": "fips-199-low"},
                        }
                    ]
                },
                "status": {"state": "operational"},
                "authorization-boundary": {"description": "The boundary."},
            },
            "system-implementation": implementation,
            "control-implementation": {
                "description": "Controls.",
                "implemented-requirements": [
                    {
                        "uuid": "00000000-0000-4000-8000-000000000058",
                        "control-id": "c1",
                        "by-components": [by_component],
                    }
                ],
            },
        }
    }


remote_uuid = "00000000-0000-4000-8000-0000000000a2"
leveraged_uri = "https://example.org/leveraged/ssp.json"
local = make_ssp(
    "00000000-0000-4000-8000-0000000000a1",
    provided_by=remote_uuid,
    leveraged_href=leveraged_uri,
)
leveraged = make_ssp(remote_uuid)
targets = {
    leveraged_uri: (json.dumps(leveraged).encode(), leveraged_uri),
}


def resolver(uri):
    return targets[uri]


document = parse_oscal(json.dumps(local))
assert check_remote_constraints(document, None, resolver, False) == []
assert check_remote_constraints(document, None, resolver, True) == []
```

## Strict and non-strict behavior

The resolver uses the same categories as the reference operations. It reports a missing target with
`FileNotFoundError`, and another read failure with `OscalReadError`. The binding wraps any other resolver exception in
`OscalReadError` and keeps the original exception as the cause.

| Failure | `strict=False` | `strict=True` |
|---|---|---|
| Base URI rejected | Raises `OscalReferenceError` | Raises `OscalReferenceError` |
| Resolver raises `FileNotFoundError` | Link unresolved, index silent | Raises `FileNotFoundError` |
| Resolver raises another exception | Link unresolved, index silent | Raises `OscalReadError`, chained from that exception |
| Target is not a system security plan | Link unresolved, index silent | Raises `OscalDocumentTypeMismatchError` |
| Target bytes are not a valid OSCAL document | Link unresolved, index silent | Raises `OscalParseError` |
| Hash of a resource does not match | Link unresolved, index silent | Raises `OscalIntegrityError` |
| Relative `href` and no base URI | Link unresolved, index silent | Raises `OscalReferenceError` |
| A selected location is not a document link | Raises `OscalAccessError` | Raises `OscalAccessError` |
| Target is YAML and PyYAML is not installed | Raises `ImportError` | Raises `ImportError` |

With `strict=True`, the operation raises the error of the first document link in location order and does not read the
later links. With `strict=False`, it reads each link. One unresolved link makes its index incomplete, so the operation
returns no failure for that index even when another link of the same index resolved. A plan with no document link has a
complete index, so a local key that no local node holds still gives a failure.

A missing PyYAML is a problem of the environment, not of the link, so `ImportError` is raised in both modes. A silent
skip would report a clean result for an index that the operation never completed.

A leveraged plan that fails its own constraint checks counts as an unresolved link: the operation parses the target
with the same checks as `parse_oscal`. In non-strict mode the failure is silent, and in strict mode it is the
`OscalParseError` of the target.

The parse operations, `validate_oscal`, and `validate_element` take no resolver and keep a remote index partial. They
report no failure for a remote key, and they never call a resolver. Call `check_remote_constraints` after a parse when
you need the remote check.

See [Reference resolution](reference-resolution.md) for the resolver contract and [Errors](errors.md) for the error
categories.
