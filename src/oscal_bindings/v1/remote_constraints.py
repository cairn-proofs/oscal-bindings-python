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

"""Check the constraints of an OSCAL document that read another document.

`check_remote_constraints` is the operation of CNS-028. It reads each document
link that the `remote` queries of a partial index select, adds the keys of the
remote target nodes to that index, and returns the failures of the
`index-has-key` entries of the index. The parse operations read no other
document, so they keep such an index partial.

The caller supplies a resolver for every external read, as for
`resolve_document_link`. The binding performs no file or network read.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from oscal_bindings.v1._constraints import (
    check_document_remote,
    failure_message,
)
from oscal_bindings.v1._errors import OscalIntegrityError, OscalReferenceError
from oscal_bindings.v1._locations import normalized_path
from oscal_bindings.v1.extensions.validate_element import ValidationError
from oscal_bindings.v1.parser import OscalParseError
from oscal_bindings.v1.reference_resolution import (
    _check_base_uri,
    _document_wrapper,
    _json_value,
    resolve_document_link,
)

if TYPE_CHECKING:
    from oscal_bindings.v1.reference_resolution import _Document, _Resolver

#: The exception types of a document link that a non-strict run leaves
#: unresolved (CNS-030). `OSError` covers `FileNotFoundError` and
#: `OscalReadError`; `OscalDocumentTypeMismatchError` is an `OscalParseError`.
_UNRESOLVED = (
    OscalParseError,
    OscalReferenceError,
    OscalIntegrityError,
    OSError,
)


def check_remote_constraints(
    document: _Document,
    base_uri: str | None,
    resolver: _Resolver,
    strict: bool,
) -> list[ValidationError]:
    """Return the failures of the constraints that read another document.

    The operation resolves each document link that the `remote` link queries
    select, as `resolve_document_link` does. It adds the keys of the remote
    target nodes to the index, and returns the failures of the `index-has-key`
    entries of that index. A document with no such link gives an empty list.

    Args:
        document: An `OscalDocument` or one typed document wrapper.
        base_uri: The absolute base URI of the document, or `None`.
        resolver: A callable that reads one absolute URI and returns a
            `(content, retrieval_uri)` pair, as for `resolve_document_link`.
        strict: `True` to raise the exception of the first document link that
            does not resolve, `False` to leave that index incomplete and give
            no failure for it.

    Returns:
        A new list of `ValidationError`, ordered by location and then by the
        position of the manifest entry. Each value holds the `id` of the entry,
        the `location` of the failing node from the document root, and a
        `message` that names the `id`.

    Raises:
        TypeError: `strict` is not a `bool`, or `document` is not an
            `OscalDocument` or a typed wrapper.
        OscalReferenceError: The base URI is invalid, or, with `strict` set, a
            relative link has no base URI.
        OscalAccessError: A selected location is not a document link. This is
            a binding defect, so it is raised in both modes.
        OscalDocumentTypeMismatchError: With `strict` set, a target is not a
            system security plan.
        OscalParseError: With `strict` set, target bytes are not a valid OSCAL
            document.
        OscalIntegrityError: With `strict` set, a supported hash does not match
            the content.
        OscalReadError: With `strict` set, the resolver fails or returns a
            malformed result.
        FileNotFoundError: With `strict` set, the resolver reports no target, or
            a fragment names no back-matter resource.
        ImportError: A target is YAML and the optional PyYAML dependency is not
            installed. This is a missing dependency, not an unresolved link, so
            it is raised in both modes and never gives a silent empty index.
    """
    if not isinstance(strict, bool):
        msg = f"strict must be a bool, not {type(strict).__name__}"
        raise TypeError(msg)
    wrapper = _document_wrapper(document)
    _check_base_uri(base_uri, OscalReferenceError)
    value = _json_value(wrapper)

    def load(location: tuple[str | int, ...]) -> object:
        reference = normalized_path(location)
        target, _ = resolve_document_link(wrapper, reference, base_uri, resolver)
        return next(iter(_json_value(target).values()))

    unresolved = () if strict else _UNRESOLVED
    failures = check_document_remote(value, load, unresolved)
    return [
        ValidationError(
            id=failure.id,
            location=normalized_path(failure.location),
            message=failure_message(failure),
        )
        for failure in failures
    ]
