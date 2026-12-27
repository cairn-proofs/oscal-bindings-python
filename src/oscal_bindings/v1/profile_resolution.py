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

"""Resolve an OSCAL profile and its imports into one catalog.

`resolve_profile` follows PRR-001 to PRR-050 and the NIST OSCAL Profile
Resolution specification. The caller supplies a resolver for every external
read, as `resolve_import` does, and a timestamp. The binding reads no file,
makes no network call, and reads no clock.

The operation runs the phases in the NIST order: import, merge, modify, then
the back-matter, the metadata, the pruning, and the `uuid` of the result. The
result is schema-valid. It can still fail the constraint manifest, which this
operation does not evaluate.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from oscal_bindings.v1._errors import OscalReferenceError, OscalResolutionError
from oscal_bindings.v1._profile_assembly import (
    assemble,
    build_metadata,
    merge_resources,
    prune,
)
from oscal_bindings.v1._profile_import import Imported, Obj, import_target
from oscal_bindings.v1._profile_merge import merge
from oscal_bindings.v1._profile_modify import apply_modify
from oscal_bindings.v1._versions import differs_in_major
from oscal_bindings.v1.extensions.document import OscalAccessError
from oscal_bindings.v1.models import Catalog, OscalDocument, ProfileDocument
from oscal_bindings.v1.parser import OscalParseError
from oscal_bindings.v1.reference_resolution import (
    _check_base_uri,
    _document_wrapper,
    _ImportOwner,
    _json_value,
    _ResolutionContext,
    _resolve_import_owner,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from oscal_bindings.v1.reference_resolution import _Document


@dataclass(eq=False)
class _ChainEntry:
    """A profile on the current import chain (PRR-031)."""

    uuid: str | None
    uris: set[str]


@dataclass(eq=False)
class _State:
    """The state of one call: the chain, the timestamp, and the last read."""

    timestamp: str
    resolver: Callable[[str], tuple[bytes, str]]
    chain: list[_ChainEntry] = field(default_factory=list)
    #: The last absolute URI that the import reader gave to the resolver.
    last_read: str | None = None
    #: The context of the import reader. It checks the schema and not the constraints.
    context: _ResolutionContext = field(init=False)

    def __post_init__(self) -> None:
        """Build the context of the import reader, with the hook of this state."""
        self.context = _ResolutionContext(
            resolver=self.resolver,
            imports={},
            before_read=self.before_read,
            check_constraints=False,
        )

    def before_read(self, uri: str) -> None:
        """Reject a tracked URI before the resolver runs (PRR-042)."""
        self.last_read = uri
        if any(uri in entry.uris for entry in self.chain):
            msg = f"the import URI {uri!r} is on the import chain"
            raise OscalResolutionError(msg)


@dataclass(eq=False)
class _Resolved:
    """The body of a resolved catalog, and the `oscal-version` values behind it."""

    body: Obj
    versions: list[str]


def _without_fragment(uri: str | None) -> str | None:
    """Give a URI without its fragment."""
    return None if uri is None else uri.split("#", 1)[0]


def _body_dict(wrapper: Any) -> Obj:
    """Give the body of a document wrapper as an alias-keyed `dict`."""
    (body,) = _json_value(wrapper).values()
    return body  # type: ignore[no-any-return]


def _read_import_target(
    wrapper: ProfileDocument,
    base: str | None,
    owner: _ImportOwner,
    context: _ResolutionContext,
) -> tuple[OscalDocument, str | None]:
    """Read one import target, applying the major-version rule of PRR-041.

    A parse error that carries the version property of another major version
    becomes a resolution error. Each other parse error propagates. The new
    error is raised after the ``except`` block, so it holds no cause or context.
    """
    try:
        return _resolve_import_owner(wrapper, base, owner, context)
    except OscalParseError as exc:
        version = exc.version
        if version is None or not differs_in_major(version.declared):
            raise
    msg = (
        f"the imported document declares OSCAL version {version.declared!r}, "
        f"whose major version differs from the active release {version.release!r}"
    )
    raise OscalResolutionError(msg)


def _read_import(
    wrapper: ProfileDocument,
    base: str | None,
    index: int,
    node: Obj,
    state: _State,
) -> Imported:
    """Read one import, and resolve its target if it is a profile (PRR-003)."""
    state.last_read = None
    owner = wrapper.profile.imports[index]
    target, target_base = _read_import_target(wrapper, base, owner, state.context)
    root = target.root
    body = _body_dict(root)
    version = body.get("metadata", {}).get("oscal-version")
    versions = [version] if isinstance(version, str) else []
    if not isinstance(root, ProfileDocument):
        return import_target(body, node, versions)

    # The target is a profile. `last_read` is the URI that the resolver received,
    # or `None` for a `base64` target, which has no retrieval URI.
    request = state.last_read
    retrieval = _without_fragment(target_base) if request is not None else None
    uuid = root.profile.uuid
    tracked: set[str] = set()
    if request is not None:
        tracked.add(request)
    if retrieval is not None:
        tracked.add(retrieval)
    if any(
        entry.uuid == uuid or (retrieval is not None and retrieval in entry.uris)
        for entry in state.chain
    ):
        msg = f"the profile {uuid!r} is already on the import chain"
        raise OscalResolutionError(msg)
    state.chain.append(_ChainEntry(uuid, tracked))
    try:
        child = _resolve_body(root, body, _without_fragment(target_base), state)
    finally:
        state.chain.pop()
    # PRR-002: the catalog that an imported profile resolves to is schema-valid too.
    assemble(child.body)
    return import_target(child.body, node, [*versions, *child.versions])


def _resolve_body(
    wrapper: ProfileDocument,
    profile: Obj,
    base: str | None,
    state: _State,
) -> _Resolved:
    """Resolve one profile to the body of a catalog, without its `uuid` (PRR-003).

    `profile` is the alias-keyed `dict` of the body of `wrapper`.
    """
    own = profile.get("metadata", {}).get("oscal-version")
    versions = [own] if isinstance(own, str) else []
    imported: list[Imported] = []
    for index, node in enumerate(profile.get("imports", [])):
        item = _read_import(wrapper, base, index, node, state)
        imported.append(item)
        versions.extend(item.versions)

    merged = merge(profile, imported)
    modify_params: dict[int, Obj] = {}
    apply_modify(merged.body, profile.get("modify"), modify_params)
    body: Obj = {
        "metadata": build_metadata(profile, imported, versions, state.timestamp, base)
    }
    body.update(merged.body)
    resources = merge_resources(profile, imported)
    if resources:
        body["back-matter"] = {"resources": resources}
    prune(body, merged.custom_params, modify_params)
    return _Resolved(body, versions)


def resolve_profile(
    document: _Document,
    base_uri: str | None,
    resolver: Callable[[str], tuple[bytes, str]],
    timestamp: str,
) -> Catalog:
    """Resolve a profile and its imports to one catalog.

    The operation resolves each import of the profile, as `resolve_import`
    does, with the resolver of the caller. An imported profile resolves first,
    with the base URI of its target. The merge, modify, back-matter, metadata,
    and pruning phases then follow the NIST specification. The `uuid` of the
    result is a UUID version 5 of the canonical form of the catalog, so the
    same profile, base URI, resolver content, and timestamp give the same
    `uuid`.

    The result is a `Catalog`, not a `CatalogDocument`. Put it in a
    `CatalogDocument` to serialize it with `serialize_oscal`. It conforms to the
    schema. It can fail the constraint manifest, and this operation does not
    check that.

    A chain of distinct profiles that is deeper than the Python recursion limit
    ends in `RecursionError`. A diamond of imports reads the shared profile once
    for each path.

    Args:
        document: An `OscalDocument` that holds a profile, or a
            `ProfileDocument`.
        base_uri: The absolute base URI of the profile, or `None`.
        resolver: A callable that reads one absolute URI without a fragment and
            returns a `(content, retrieval_uri)` pair. `content` is `bytes`, and
            `retrieval_uri` is an absolute URI string.
        timestamp: The `last-modified` value of the result, a string of the
            `DateTimeWithTimezoneDatatype` form.

    Returns:
        The resolved catalog.

    Raises:
        TypeError: `document` is not an `OscalDocument` or a typed wrapper, or
            `timestamp` is not a `str`.
        OscalReferenceError: The base URI, or an `href`, is not valid. The
            operation then does not call the resolver for that URI.
        OscalAccessError: `document` does not hold a profile.
        OscalResolutionError: The resolved catalog is not schema-valid, an
            import is circular, an `oscal-version` has a major number other
            than the active release, or an imported document has a parse error
            whose declared major version differs from the active release
            (PRR-041). A value that is not three ASCII-digit numbers with no
            leading zero is skipped for the result version (PRR-027).
        OscalDocumentTypeMismatchError: A target is not a catalog or a profile.
        OscalParseError: The bytes of a target are not a valid OSCAL document.
            A target that has a version property with another major version
            gives `OscalResolutionError` instead.
        OscalIntegrityError: A supported hash does not match the content.
        OscalReadError: The resolver fails or returns a malformed result.
        FileNotFoundError: The resolver reports no target, or a fragment names
            no back-matter resource.
    """
    _check_base_uri(base_uri, OscalReferenceError)
    wrapper = _document_wrapper(document)
    if not isinstance(timestamp, str):
        msg = f"timestamp must be a str, not {type(timestamp).__name__}"
        raise TypeError(msg)
    if not isinstance(wrapper, ProfileDocument):
        msg = f"Document is not a Profile; got {type(wrapper).__name__}"
        raise OscalAccessError(msg)

    base = _without_fragment(base_uri)
    state = _State(timestamp, resolver)
    uris: set[str] = set() if base is None else {base}
    state.chain.append(_ChainEntry(wrapper.profile.uuid, uris))
    resolved = _resolve_body(wrapper, _body_dict(wrapper), base, state)
    return assemble(resolved.body)[1]


__all__ = ["resolve_profile"]
