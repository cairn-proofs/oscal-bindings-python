# Copyright 2026 Always August, LLC
# SPDX-License-Identifier: Apache-2.0
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Resolve OSCAL import, back-matter link, and document link references.

The caller supplies a resolver for every external read. A resolver takes an
absolute URI without a fragment and returns a ``(content, retrieval_uri)``
pair. The binding performs no file or network read.

`resolve_import` and `resolve_document_link` return the parsed target and its
base URI. `resolve_link` returns the selected `BackMatterResource`. The three
operations follow REF-001 to REF-011 and REF-013 to REF-016.
"""

from __future__ import annotations

import base64
import binascii
import functools
import hashlib
import hmac
import json
import re
from collections.abc import Callable
from enum import Enum
from typing import Any, NamedTuple, TypeAlias

from pydantic import BaseModel, TypeAdapter, ValidationError

from oscal_bindings.v1._constraints import index_has_key_locations
from oscal_bindings.v1._datatypes import OscalUriReference
from oscal_bindings.v1._errors import OscalIntegrityError, OscalReferenceError
from oscal_bindings.v1._jsonpath import INDEX, NAME, QueryError, compile_root_query
from oscal_bindings.v1._versions import declared_in_document
from oscal_bindings.v1.extensions.document import OscalAccessError
from oscal_bindings.v1.models import (
    AssessmentPlanDocument,
    AssessmentResultsDocument,
    BackMatterResource,
    BackMatterResourceBase64,
    BackMatterResourceRlink,
    CatalogDocument,
    ComponentDefinitionDocument,
    HashAlgorithm,
    ImportAp,
    ImportComponentDefinition,
    ImportProfile,
    ImportSsp,
    ImportWithIncludeAll,
    ImportWithIncludeControls,
    Link,
    MappingCollectionDocument,
    OscalDocument,
    PlanOfActionAndMilestonesDocument,
    ProfileDocument,
    SystemImplementationLeveragedAuthorization,
    SystemSecurityPlanDocument,
)
from oscal_bindings.v1.parser import (
    OscalDocumentTypeMismatchError,
    OscalReadError,
    _parse_json,
    _version_property,
    parse_oscal,
)

_Resolver: TypeAlias = Callable[[str], tuple[bytes, str]]
_Document: TypeAlias = (
    OscalDocument
    | CatalogDocument
    | ProfileDocument
    | ComponentDefinitionDocument
    | SystemSecurityPlanDocument
    | AssessmentPlanDocument
    | AssessmentResultsDocument
    | PlanOfActionAndMilestonesDocument
    | MappingCollectionDocument
)
_ImportOwner: TypeAlias = (
    ImportWithIncludeAll
    | ImportWithIncludeControls
    | ImportProfile
    | ImportSsp
    | ImportAp
    | ImportComponentDefinition
)
_TargetTypes: TypeAlias = tuple[type[BaseModel], ...]

_URI_REFERENCE_ADAPTER = TypeAdapter(OscalUriReference)
_SCHEME_PREFIX = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
_URI_COMPONENTS = re.compile(
    r"^(?:(?P<scheme>[A-Za-z][A-Za-z0-9+.-]*):)?"
    r"(?://(?P<authority>[^/?#]*))?"
    r"(?P<path>[^?#]*)"
    r"(?:\?(?P<query>[^#]*))?"
    r"(?:#(?P<fragment>.*))?$"
)
_UTF8_BOM = b"\xef\xbb\xbf"
_JSON_SPACE = b" \t\n\r"
_INDEX_NAME = "index-back-matter-resource"
_OFFERS_YAML = True
_PAIR = 2

_WRAPPER_TYPES = (
    CatalogDocument,
    ProfileDocument,
    ComponentDefinitionDocument,
    SystemSecurityPlanDocument,
    AssessmentPlanDocument,
    AssessmentResultsDocument,
    PlanOfActionAndMilestonesDocument,
    MappingCollectionDocument,
)
_WRAPPER_BODY_ATTR = {
    CatalogDocument: "catalog",
    ProfileDocument: "profile",
    ComponentDefinitionDocument: "component_definition",
    SystemSecurityPlanDocument: "system_security_plan",
    AssessmentPlanDocument: "assessment_plan",
    AssessmentResultsDocument: "assessment_results",
    PlanOfActionAndMilestonesDocument: "plan_of_action_and_milestones",
    MappingCollectionDocument: "mapping_collection",
}
_IMPORT_OWNER_TYPES = (
    ImportWithIncludeAll,
    ImportWithIncludeControls,
    ImportProfile,
    ImportSsp,
    ImportAp,
    ImportComponentDefinition,
)
_IMPORT_TARGETS: tuple[tuple[type[BaseModel], _TargetTypes], ...] = (
    (ImportWithIncludeAll, (CatalogDocument, ProfileDocument)),
    (ImportWithIncludeControls, (CatalogDocument, ProfileDocument)),
    (ImportProfile, (CatalogDocument, ProfileDocument)),
    (ImportSsp, (SystemSecurityPlanDocument,)),
    (ImportAp, (AssessmentPlanDocument,)),
    (ImportComponentDefinition, (ComponentDefinitionDocument,)),
)
_HASH_ALGORITHMS = {
    "SHA-224": "sha224",
    "SHA-256": "sha256",
    "SHA-384": "sha384",
    "SHA-512": "sha512",
    "SHA3-224": "sha3_224",
    "SHA3-256": "sha3_256",
    "SHA3-384": "sha3_384",
    "SHA3-512": "sha3_512",
}


class _UriParts(NamedTuple):
    """The components of one RFC 3986 URI reference."""

    scheme: str | None
    authority: str | None
    path: str
    query: str | None
    fragment: str | None


class _ResolutionContext(NamedTuple):
    """The resolver and cache of one top-level operation.

    `before_read` is a hook of profile resolution (PRR-042). It takes the
    absolute URI that the operation gives to the resolver, and the operation
    calls it before each resolver call. An exception that it raises reaches the
    caller unchanged. `check_constraints` is `False` for profile resolution, which
    checks each target against the schema only (PRR-002).
    """

    resolver: _Resolver
    imports: dict[int, tuple[OscalDocument, str | None]]
    before_read: Callable[[str], None] | None = None
    check_constraints: bool = True


class _Candidate(NamedTuple):
    """One selected resource candidate."""

    rlink: BackMatterResourceRlink | None
    base64: BackMatterResourceBase64 | None


def _document_wrapper(document: _Document) -> _Document:
    """Return a typed wrapper, or the root wrapper of an `OscalDocument`."""
    if isinstance(document, OscalDocument):
        return document.root
    if isinstance(document, _WRAPPER_TYPES):
        return document
    msg = (
        "document must be an OscalDocument or a typed OSCAL document wrapper, "
        f"not {type(document).__name__}"
    )
    raise TypeError(msg)


def _body(document: _Document) -> Any:
    """Return the body model of a typed wrapper."""
    return getattr(document, _WRAPPER_BODY_ATTR[type(document)])


def _json_value(document: _Document) -> Any:
    """Serialize a typed wrapper to alias-keyed JSON values without nulls."""
    return json.loads(document.model_dump_json(by_alias=True, exclude_none=True))


@functools.cache
def _member_fields(cls: type[BaseModel]) -> dict[str, str]:
    """Map each JSON member name of a model to its Python field name."""
    return {
        field.alias if field.alias is not None else name: name
        for name, field in cls.model_fields.items()
    }


def _location_segments(
    reference: str, error_type: type[Exception]
) -> tuple[str | int, ...]:
    """Compile a Normalized Path that contains only name and index segments."""
    if not isinstance(reference, str):
        msg = f"reference location must be a string, not {type(reference).__name__}"
        raise error_type(msg)
    try:
        query = compile_root_query(reference, "reference")
    except (QueryError, ValueError) as exc:
        msg = f"invalid reference location {reference!r}: {exc}"
        raise error_type(msg) from exc
    if any(kind not in (NAME, INDEX) for kind, _ in query.segments):
        msg = f"reference location must contain only names and indexes: {reference!r}"
        raise error_type(msg)
    return tuple(
        segment.arg for segment in query.segments if isinstance(segment.arg, str | int)
    )


def _at_location(
    document: _Document,
    location: tuple[str | int, ...],
    error_type: type[Exception] = OscalAccessError,
) -> Any:
    """Traverse a typed wrapper by the JSON member names of ``location``."""
    value: Any = document
    for segment in location:
        if isinstance(segment, str):
            if not isinstance(value, BaseModel):
                msg = f"location does not name one model member: {location!r}"
                raise error_type(msg)
            field = _member_fields(type(value)).get(segment)
            if field is None:
                msg = f"{type(value).__name__} has no member {segment!r}"
                raise error_type(msg)
            value = getattr(value, field)
        else:
            if not isinstance(value, list) or not 0 <= segment < len(value):
                msg = f"location does not name one array item: {location!r}"
                raise error_type(msg)
            value = value[segment]
    return value


def _link_at(document: _Document, reference: str) -> tuple[tuple[str | int, ...], Link]:
    """Read one link location, with the error category of a link operation."""
    location = _location_segments(reference, OscalAccessError)
    value = _at_location(document, location)
    if not isinstance(value, Link):
        msg = f"reference location does not name a link: {reference!r}"
        raise OscalAccessError(msg)
    return location, value


def _relation(link: Link) -> str | None:
    """Return the text of a link relation, for an enum or a string value."""
    rel = link.rel
    if isinstance(rel, Enum):
        return str(rel.value)
    return rel


def _is_uri_reference(value: object) -> bool:
    """Tell whether a value matches the RFC 3986 URI-reference grammar."""
    if not isinstance(value, str):
        return False
    try:
        _URI_REFERENCE_ADAPTER.validate_python(value)
    except (ValidationError, TypeError, ValueError):
        return False
    return True


def _is_uri(value: object) -> bool:
    """Tell whether a value is an RFC 3986 URI with a scheme."""
    return _is_uri_reference(value) and _SCHEME_PREFIX.match(str(value)) is not None


def _check_base_uri(base_uri: str | None, error_type: type[Exception]) -> None:
    """Check a base or retrieval URI before a resolver or target read."""
    if base_uri is not None and not _is_uri(base_uri):
        msg = f"URI must be an absolute RFC 3986 URI: {base_uri!r}"
        raise error_type(msg)


def _parse_uri_reference(value: str) -> _UriParts:
    """Split a URI reference into its RFC 3986 components."""
    match = _URI_COMPONENTS.match(value)
    if match is None:
        msg = f"invalid URI reference: {value!r}"
        raise OscalReferenceError(msg)
    return _UriParts(**match.groupdict())


def _pop_segment(path: str) -> str:
    """Remove the last segment and its preceding slash, if any."""
    slash = path.rfind("/")
    return path[:slash] if slash >= 0 else ""


def _remove_dot_segments(path: str) -> str:
    """Apply the remove_dot_segments algorithm of RFC 3986, Section 5.2.4."""
    source = path
    output = ""
    while source:
        if source.startswith("../"):
            source = source[3:]
        elif source.startswith("./"):
            source = source[2:]
        elif source.startswith("/./"):
            source = "/" + source[3:]
        elif source == "/.":
            source = "/"
        elif source.startswith("/../"):
            source = "/" + source[4:]
            output = _pop_segment(output)
        elif source == "/..":
            source = "/"
            output = _pop_segment(output)
        elif source in (".", ".."):
            source = ""
        else:
            start = 1 if source.startswith("/") else 0
            slash = source.find("/", start)
            if slash < 0:
                output += source
                source = ""
            else:
                output += source[:slash]
                source = source[slash:]
    return output


def _merge_paths(base: _UriParts, reference_path: str) -> str:
    """Merge a reference path with a base URI, as RFC 3986, Section 5.2.3."""
    if base.authority is not None and not base.path:
        return "/" + reference_path
    slash = base.path.rfind("/")
    return base.path[: slash + 1] + reference_path


def _recompose(parts: _UriParts, *, include_fragment: bool = False) -> str:
    """Recompose URI components. The fragment is normally omitted."""
    text = f"{parts.scheme}:" if parts.scheme is not None else ""
    if parts.authority is not None:
        text += "//" + parts.authority
    text += parts.path
    if parts.query is not None:
        text += "?" + parts.query
    if include_fragment and parts.fragment is not None:
        text += "#" + parts.fragment
    return text


def _resolve_uri(href: str, base_uri: str | None) -> str:
    """Resolve one URI reference with the strict RFC 3986 algorithm."""
    reference = _parse_uri_reference(href)
    if reference.scheme is not None:
        target = reference._replace(path=_remove_dot_segments(reference.path))
        return _recompose(target)
    if base_uri is None:
        msg = f"relative reference {href!r} has no base URI"
        raise OscalReferenceError(msg)
    base = _parse_uri_reference(base_uri)
    if reference.authority is not None:
        target = reference._replace(
            scheme=base.scheme, path=_remove_dot_segments(reference.path)
        )
    elif not reference.path:
        target = base._replace(
            query=reference.query if reference.query is not None else base.query
        )
    else:
        path = (
            _remove_dot_segments(reference.path)
            if reference.path.startswith("/")
            else _remove_dot_segments(_merge_paths(base, reference.path))
        )
        target = base._replace(path=path, query=reference.query)
    return _recompose(target)


def _call_resolver(resolver: _Resolver, uri: str) -> tuple[bytes, str]:
    """Call a resolver and preserve its category, as RSL-004 specifies."""
    try:
        result = resolver(uri)
    except FileNotFoundError:
        raise
    except OscalReadError:
        raise
    except Exception as exc:
        msg = f"resolver failed for {uri!r}: {exc}"
        raise OscalReadError(msg) from exc
    try:
        content, retrieval_uri = result
    except Exception:
        cause = TypeError(
            f"resolver result must be a (bytes, str) pair, not {type(result).__name__}"
        )
        msg = f"resolver returned a malformed result for {uri!r}"
        raise OscalReadError(msg) from cause
    if not isinstance(content, bytes) or not isinstance(retrieval_uri, str):
        cause = TypeError(
            "resolver result must be a (bytes, str) pair, "
            f"not ({type(content).__name__}, {type(retrieval_uri).__name__})"
        )
        msg = f"resolver returned a malformed result for {uri!r}"
        raise OscalReadError(msg) from cause
    _check_base_uri(retrieval_uri, OscalReadError)
    return content, retrieval_uri


def _parse_target(content: bytes, *, check_constraints: bool = True) -> OscalDocument:
    """Parse JSON when the first significant byte is `{`, otherwise YAML.

    With `check_constraints` false, the parse checks the schema and not the
    constraint manifest.
    """
    start = len(_UTF8_BOM) if content.startswith(_UTF8_BOM) else 0
    while start < len(content) and content[start] in _JSON_SPACE:
        start += 1
    if start < len(content) and content[start] == ord("{"):
        if check_constraints:
            return parse_oscal(content[start:])
        return _parse_json(
            content[start:], check_duplicate_keys=True, check_constraints=False
        )
    from oscal_bindings.v1.extensions.yaml_io import (  # noqa: PLC0415
        _parse_oscal_yaml,
    )

    return _parse_oscal_yaml(content[start:], check_constraints=check_constraints)


def _media_kind(media_type: str | None) -> str:
    """Classify a media type as none, JSON, YAML, or another type."""
    if media_type is None:
        return "none"
    value = media_type.split(";", 1)[0].strip().lower()
    if value == "application/json" or value.endswith("+json"):
        return "json"
    if value == "application/yaml" or value.endswith("+yaml"):
        return "yaml"
    return "other"


def _candidate(resource: BackMatterResource) -> _Candidate | None:
    """Select the first candidate of a resource, in the order of REF-006."""
    rlinks = resource.rlinks or []
    for rlink in rlinks:
        if _media_kind(rlink.media_type) in ("none", "json"):
            return _Candidate(rlink=rlink, base64=None)
    if _OFFERS_YAML:
        for rlink in rlinks:
            if _media_kind(rlink.media_type) == "yaml":
                return _Candidate(rlink=rlink, base64=None)
    base64_value = resource.base64
    if base64_value is not None:
        kind = _media_kind(base64_value.media_type)
        if kind in ("none", "json") or (kind == "yaml" and _OFFERS_YAML):
            return _Candidate(rlink=None, base64=base64_value)
    return None


def _decode_base64(value: str) -> bytes:
    """Decode canonical RFC 4648 base64, including its padding."""
    try:
        encoded = value.encode("ascii")
        decoded = base64.b64decode(encoded, validate=True)
    except (UnicodeEncodeError, binascii.Error, ValueError) as exc:
        msg = "resource base64 value is not valid RFC 4648 base64"
        raise OscalReferenceError(msg) from exc
    if base64.b64encode(decoded) != encoded:
        msg = "resource base64 value has non-zero pad bits or non-canonical padding"
        raise OscalReferenceError(msg)
    return decoded


def _algorithm(value: str | HashAlgorithm) -> str | None:
    """Return the hashlib name of a supported hash algorithm."""
    name = value.value if isinstance(value, HashAlgorithm) else value
    return _HASH_ALGORITHMS.get(name)


def _check_hashes(rlink: BackMatterResourceRlink, content: bytes) -> None:
    """Check each supported hash of an rlink before the target is parsed."""
    for hash_value in rlink.hashes or []:
        algorithm = _algorithm(hash_value.algorithm)
        if algorithm is None:
            continue
        digest = hashlib.new(algorithm, content).hexdigest()
        expected = hash_value.value.lower()
        # Compare bytes: `compare_digest` rejects a str with a non-ASCII
        # character, which a directly constructed model can hold.
        if not hmac.compare_digest(digest.encode(), expected.encode()):
            msg = (
                f"hash {hash_value.algorithm!s} does not match the content of "
                f"{rlink.href!r}"
            )
            raise OscalIntegrityError(msg)


def _current_resource(document: _Document, uuid: str) -> BackMatterResource | None:
    """Find the first back-matter resource with the exact UUID text."""
    back_matter = getattr(_body(document), "back_matter", None)
    for resource in getattr(back_matter, "resources", None) or []:
        if resource.uuid == uuid:
            return resource
    return None


def _check_target(document: OscalDocument, allowed: _TargetTypes) -> None:
    """Check the type of a parsed target against the allowed wrappers."""
    if isinstance(document.root, allowed):
        return
    names = [cls.__name__ for cls in allowed]
    if len(names) == 1:
        expected = names[0]
    else:
        expected = ", ".join(names[:-1]) + " or " + names[-1]
    msg = f"Document is not {expected}; got {type(document.root).__name__}"
    raise OscalDocumentTypeMismatchError(
        msg, version=_version_property(declared_in_document(document))
    )


def _find_fragment_resource(
    document: _Document,
    base_uri: str | None,
    owner: _ImportOwner,
    uuid: str,
    context: _ResolutionContext,
) -> tuple[BackMatterResource, str | None]:
    """Find a fragment resource in this document or earlier imports."""
    found = _current_resource(document, uuid)
    if found is not None:
        return found, base_uri
    if not isinstance(owner, ImportComponentDefinition):
        msg = f"no back-matter resource has uuid {uuid!r}"
        raise FileNotFoundError(msg)

    imports = getattr(_body(document), "import_component_definitions", None) or []
    for earlier in imports:
        if earlier is owner:
            break
        cached = context.imports.get(id(earlier))
        if cached is None:
            cached = _resolve_import_owner(document, base_uri, earlier, context)
        target, target_base = cached
        found = _current_resource(target.root, uuid)
        if found is not None:
            return found, target_base
    msg = f"no back-matter resource has uuid {uuid!r}"
    raise FileNotFoundError(msg)


def _read_resource(
    resource: BackMatterResource,
    base_uri: str | None,
    context: _ResolutionContext,
) -> tuple[OscalDocument, str | None]:
    """Read the first candidate of a resource and parse its target."""
    selected = _candidate(resource)
    if selected is None:
        msg = f"resource {resource.uuid!r} has no readable candidate"
        raise OscalReferenceError(msg)
    if selected.base64 is not None:
        content = _decode_base64(selected.base64.value)
        return _parse_target(
            content, check_constraints=context.check_constraints
        ), base_uri

    rlink = selected.rlink
    if rlink is None:  # pragma: no cover - the candidate invariant prevents it
        msg = "selected resource candidate has no value"
        raise OscalReferenceError(msg)
    uri = _resolve_uri(rlink.href, base_uri)
    if context.before_read is not None:
        context.before_read(uri)
    content, retrieval_uri = _call_resolver(context.resolver, uri)
    _check_hashes(rlink, content)
    return (
        _parse_target(content, check_constraints=context.check_constraints),
        retrieval_uri,
    )


def _resolve_import_owner(
    document: _Document,
    base_uri: str | None,
    owner: _ImportOwner,
    context: _ResolutionContext,
) -> tuple[OscalDocument, str | None]:
    """Resolve one import owner and check its target type."""
    cached = context.imports.get(id(owner))
    if cached is not None:
        return cached
    href = owner.href
    if not isinstance(href, str):
        msg = f"import at {type(owner).__name__} has no href"
        raise OscalReferenceError(msg)

    if href.startswith("#"):
        resource, resource_base = _find_fragment_resource(
            document, base_uri, owner, href[1:], context
        )
        target, target_base = _read_resource(resource, resource_base, context)
    else:
        target_uri = _resolve_uri(href, base_uri)
        if context.before_read is not None:
            context.before_read(target_uri)
        content, target_base = _call_resolver(context.resolver, target_uri)
        target = _parse_target(content, check_constraints=context.check_constraints)

    allowed = next(
        allowed
        for owner_type, allowed in _IMPORT_TARGETS
        if isinstance(owner, owner_type)
    )
    _check_target(target, allowed)
    result = (target, target_base)
    context.imports[id(owner)] = result
    return result


def resolve_import(
    document: _Document,
    reference: str,
    base_uri: str | None,
    resolver: _Resolver,
) -> tuple[OscalDocument, str | None]:
    """Resolve one import reference of an OSCAL document.

    `reference` is a Normalized Path to an import `href`. The resolver owns
    every external read. It receives an absolute URI without a fragment and
    returns a `(content, retrieval_uri)` pair. `content` is `bytes`, and
    `retrieval_uri` is an absolute URI string.

    Args:
        document: An `OscalDocument` or one typed document wrapper.
        reference: A Normalized Path to an import `href` member.
        base_uri: The absolute base URI of the document, or `None`.
        resolver: A callable that reads one absolute URI and returns a pair.

    Returns:
        The parsed target and its base URI. The base URI is the retrieval URI
        for resolver content, or the source base URI for base64 content.

    Raises:
        TypeError: `document` is not an `OscalDocument` or a typed wrapper.
        OscalReferenceError: The base URI or reference is invalid, or a
            resource has no readable candidate.
        OscalDocumentTypeMismatchError: The target document type is not allowed.
        OscalParseError: The target bytes are not a valid OSCAL document.
        OscalIntegrityError: A supported hash does not match the content.
        OscalReadError: The resolver fails, returns a malformed pair, or
            returns a relative retrieval URI.
        FileNotFoundError: The resolver reports no target, or a fragment names
            no back-matter resource.
    """
    _check_base_uri(base_uri, OscalReferenceError)
    wrapper = _document_wrapper(document)
    location = _location_segments(reference, OscalReferenceError)
    if len(location) < _PAIR or location[-1] != "href":
        msg = f"import reference does not name an href member: {reference!r}"
        raise OscalReferenceError(msg)
    owner = _at_location(wrapper, location[:-1], OscalReferenceError)
    if not isinstance(owner, _IMPORT_OWNER_TYPES):
        msg = f"import reference does not name an import: {reference!r}"
        raise OscalReferenceError(msg)
    if not isinstance(owner.href, str):
        msg = f"import reference does not name an href: {reference!r}"
        raise OscalReferenceError(msg)
    context = _ResolutionContext(resolver=resolver, imports={})
    return _resolve_import_owner(wrapper, base_uri, owner, context)


def resolve_link(document: _Document, reference: str) -> BackMatterResource:
    """Return the back-matter resource that one selected link names.

    `reference` is a Normalized Path to a `link` object. The link must be one
    that the `index-back-matter-resource` rules select. This operation reads no
    external target.

    Args:
        document: An `OscalDocument` or one typed document wrapper.
        reference: A Normalized Path to a `link` object.

    Returns:
        The first `BackMatterResource` whose `uuid` equals the fragment text.

    Raises:
        TypeError: `document` is not an `OscalDocument` or a typed wrapper.
        OscalAccessError: The location is not a selected back-matter link.
        FileNotFoundError: No resource has the UUID named by the link.
    """
    wrapper = _document_wrapper(document)
    location, link = _link_at(wrapper, reference)
    selected = index_has_key_locations(_json_value(wrapper), _INDEX_NAME)
    if location not in selected:
        msg = f"link is not a back-matter resource link: {reference!r}"
        raise OscalAccessError(msg)
    if not isinstance(link.href, str) or not link.href.startswith("#"):
        msg = f"back-matter link does not name a resource: {reference!r}"
        raise OscalAccessError(msg)
    resource = _current_resource(wrapper, link.href[1:])
    if resource is None:
        msg = f"no back-matter resource has uuid {link.href[1:]!r}"
        raise FileNotFoundError(msg)
    return resource


def resolve_document_link(
    document: _Document,
    reference: str,
    base_uri: str | None,
    resolver: _Resolver,
) -> tuple[OscalDocument, str | None]:
    """Resolve one leveraged-authorization system security plan link.

    `reference` is a Normalized Path to a `link` object. The resolver has the
    same contract as for `resolve_import`.

    Args:
        document: An `OscalDocument` or one typed document wrapper.
        reference: A Normalized Path to a `link` object.
        base_uri: The absolute base URI of the document, or `None`.
        resolver: A callable that reads one absolute URI and returns a pair.

    Returns:
        The parsed system security plan and its base URI.

    Raises:
        TypeError: `document` is not an `OscalDocument` or a typed wrapper.
        OscalReferenceError: The base URI is invalid, or a relative reference
            has no base URI.
        OscalAccessError: The location is not a leveraged-authorization link
            with the `system-security-plan` relation.
        OscalDocumentTypeMismatchError: The target is not a system security plan.
        OscalParseError: The target bytes are not a valid OSCAL document.
        OscalIntegrityError: A supported hash does not match the content.
        OscalReadError: The resolver fails or returns a malformed result.
        FileNotFoundError: The resolver reports no target, or a fragment names
            no back-matter resource.
    """
    _check_base_uri(base_uri, OscalReferenceError)
    wrapper = _document_wrapper(document)
    location, link = _link_at(wrapper, reference)
    owner_location = (
        location[:-2]
        if len(location) >= _PAIR and isinstance(location[-1], int)
        else location[:-1]
    )
    owner = _at_location(wrapper, owner_location)
    if (
        not isinstance(owner, SystemImplementationLeveragedAuthorization)
        or _relation(link) != "system-security-plan"
    ):
        msg = f"link is not a system security plan document link: {reference!r}"
        raise OscalAccessError(msg)

    context = _ResolutionContext(resolver=resolver, imports={})
    if link.href.startswith("#"):
        resource = _current_resource(wrapper, link.href[1:])
        if resource is None:
            msg = f"no back-matter resource has uuid {link.href[1:]!r}"
            raise FileNotFoundError(msg)
        target, target_base = _read_resource(resource, base_uri, context)
    else:
        target_uri = _resolve_uri(link.href, base_uri)
        content, target_base = _call_resolver(resolver, target_uri)
        target = _parse_target(content)
    _check_target(target, (SystemSecurityPlanDocument,))
    return target, target_base


__all__ = ["resolve_document_link", "resolve_import", "resolve_link"]
