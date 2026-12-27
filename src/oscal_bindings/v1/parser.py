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

"""OSCAL JSON parsing, serialization, and validation utilities.

This module provides convenience functions for parsing OSCAL JSON documents
into Pydantic models and serializing them back to JSON.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, ClassVar, NamedTuple, Self, TypeVar

from pydantic import ValidationError

from oscal_bindings.v1._base import DOCUMENT_TYPE_ERROR
from oscal_bindings.v1._branches import select_branch_errors
from oscal_bindings.v1._constraints import (
    Failure,
    check_document,
    failure_message,
    json_load,
)
from oscal_bindings.v1._locations import locate_entries, normalized_path
from oscal_bindings.v1._versions import (
    active_release,
    declared_in_document,
    declared_in_text,
    differs_in_major,
    major_digits,
)
from oscal_bindings.v1.models import (
    AssessmentPlanDocument,
    AssessmentResultsDocument,
    CatalogDocument,
    ComponentDefinitionDocument,
    MappingCollectionDocument,
    OscalDocument,
    PlanOfActionAndMilestonesDocument,
    ProfileDocument,
    SystemSecurityPlanDocument,
)

_W = TypeVar("_W")


class _OmittedInput:
    """The ``input`` of an entry whose failing value is an object or an array.

    The one instance is ``OscalParseError.OMITTED_INPUT``. A copy, a deep copy,
    and a pickle round trip give the same object.
    """

    __slots__ = ()
    _instance: ClassVar[Self | None] = None

    def __new__(cls) -> Self:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __repr__(self) -> str:
        return "<omitted input>"

    def __reduce__(self) -> tuple[type[_OmittedInput], tuple[()]]:
        return (_OmittedInput, ())


class OscalDeclaredVersion(NamedTuple):
    """The declared version of a document and the active OSCAL release.

    A parse error carries this pair in `OscalParseError.version` when PRS-027
    applies. ``declared`` is the text of ``metadata/oscal-version``; ``release``
    is the release of the active schema. The tuple is immutable and compares by
    value.
    """

    declared: str
    release: str


class OscalParseError(Exception):
    """Raised when an OSCAL document cannot be parsed or validated.

    ``limit`` is the identifier of the documented resource limit that stopped the
    parse, one of ``json_depth``, ``json_digits``, ``yaml_alias_nodes``,
    ``yaml_alias_characters``, ``yaml_depth``, and ``yaml_line_break_placeholders``.
    For each other parse error, ``limit`` is ``None``. Test an ``OscalParseError``
    with ``error.limit is not None``.

    ``version`` is an `OscalDeclaredVersion` when PRS-027 gives the error the
    version property, and ``None`` for each other parse error. Test it with
    ``error.version is not None``. For an error of any class, use
    ``getattr(error, "version", None) is not None``.

    ``errors`` holds the structured entries. Each has the keys ``type``,
    ``location``, ``msg``, and ``input``. An entry for a constraint failure
    (see below) also has the key ``id``. ``location`` is the Normalized Path
    (RFC 9535) of the failing node, such as ``$['catalog']['metadata']``. It
    names no wrapper class and no union member. For a missing member or an
    unknown member it is the path of the object that holds the member. A
    schema-conformance failure gives one entry for each fault. The
    ``input`` of such an entry is the failing value when it is a string, a
    number, a boolean, or a null. When the failing value is an object or an
    array, ``input`` is ``OscalParseError.OMITTED_INPUT``, so the error holds
    no copy of the document. ``json.dumps`` of the entries then needs
    ``default=repr``.

    An input over a documented resource limit gives one entry whose ``type``
    names the limit, such as ``json_depth_limit`` or ``json_digit_limit``, and
    whose ``input`` is ``None``. For a JSON limit, ``line`` and ``column`` give the
    position in the JSON text, and ``column`` counts UTF-8 bytes, not
    characters. An entry for a JSON limit has the ``location`` ``$``. An input
    that names no document type gives one ``oscal_document_type`` entry at the
    ``location`` ``$``. For a JSON object, its
    ``msg`` names the keys of the object.

    A document that conforms to the schema and fails the constraint manifest of
    the pinned spec artifact (the rules that the schema cannot state, such as the
    length of a hash value) gives one entry for each constraint failure. The
    entry has the ``type`` ``constraint_failure``, the ``id`` of the manifest
    entry that fails, the ``location`` of the failing node, a ``msg`` that names
    the ``id``, and the ``input`` rule above, with the value of the failing node
    (for a ``has-cardinality`` entry, the context node). The entries are in the
    order of their locations, and entries at one location are in the order of
    the manifest. Only an entry for a constraint failure has the key ``id``. A
    document that fails the schema, or a limit, gives no constraint entry.
    """

    #: The ``input`` of an entry whose failing value is an object or an array.
    OMITTED_INPUT: ClassVar[Any] = _OmittedInput()

    def __init__(
        self,
        message: str,
        errors: list[Any] | None = None,
        *,
        limit: str | None = None,
        version: OscalDeclaredVersion | None = None,
    ) -> None:
        super().__init__(message)
        self.errors = errors or []
        self.limit = limit
        self.version = version


class OscalDocumentTypeMismatchError(OscalParseError):
    """Raised when a typed parser reads a document of another type.

    A subclass of `OscalParseError`, so ``except OscalParseError`` also
    catches it. A parse error of another kind is not an instance of this class.
    """


class OscalReadError(OSError):
    """Raised when a file-path parse cannot read the file at a path (ERR-012).

    A subclass of `OSError`, so ``except OSError`` catches it and
    `FileNotFoundError`, the not-found error. It is not a parse error
    and not a not-found error: it is not an instance of
    `OscalParseError` or of `FileNotFoundError`. A path that the
    platform reports as missing raises `FileNotFoundError`. Each other
    read failure (a directory, a permission failure, a loop of symbolic links,
    an I/O error) raises this error. Its ``OSError.errno``, ``OSError.strerror``, and
    ``OSError.filename`` come from the failure, and its message names the path.
    """


#: The JSON depth limit (PRS-010). A value that more than this many arrays and
#: objects hold is a parse error. pydantic-core's JSON parser sets the value,
#: and tests pin it at the boundary.
JSON_DEPTH_LIMIT = 200

#: The JSON digit limit (PRS-010). A number whose integer part has more than
#: this many digits is a parse error. A sign, a fraction, and an exponent do not
#: count. pydantic-core's JSON parser sets the value, and tests pin it.
JSON_DIGIT_LIMIT = 4300

JSON_DEPTH_LIMIT_MSG = f"JSON nesting exceeds the depth limit of {JSON_DEPTH_LIMIT}"
JSON_DIGIT_LIMIT_MSG = (
    f"A JSON number exceeds the limit of {JSON_DIGIT_LIMIT:,} digits "
    "in its integer part"
)

# The ctx.error prefixes of pydantic-core's json_invalid entry for each limit.
_LIMIT_PREFIXES = (
    ("recursion limit exceeded", "json_depth_limit", JSON_DEPTH_LIMIT_MSG),
    ("number out of range", "json_digit_limit", JSON_DIGIT_LIMIT_MSG),
)
# The ``limit`` identifier of each JSON limit entry type (design D4).
_LIMIT_IDENTIFIERS = {
    "json_depth_limit": "json_depth",
    "json_digit_limit": "json_digits",
}
_POSITION = re.compile(r" at line (\d+) column (\d+)$")


def _limit_entry(e: ValidationError) -> dict[str, Any] | None:
    """Return the limit entry for a JSON limit rejection, or None (design D2).

    The entry has the keys of a YAML limit entry. It holds no input text.
    """
    if e.error_count() != 1:
        return None
    (error,) = e.errors(include_url=False, include_input=False)
    if error["type"] != "json_invalid":
        return None
    detail = str(error.get("ctx", {}).get("error", ""))
    for prefix, kind, message in _LIMIT_PREFIXES:
        if detail.startswith(prefix):
            match = _POSITION.search(detail)
            line, column = (int(match[1]), int(match[2])) if match else (None, None)
            return {
                "type": kind,
                "location": "$",
                "msg": message,
                "input": None,
                "line": line,
                "column": column,
            }
    return None


def _name_root_keys(errors: list[Any]) -> list[Any]:
    """Name the keys of an object that has no known root key (design D7)."""
    if len(errors) != 1:
        return errors
    (entry,) = errors
    found = entry.get("input")
    if entry["type"] != DOCUMENT_TYPE_ERROR or not isinstance(found, dict) or not found:
        return errors
    keys = ", ".join(repr(key) for key in found)
    return [{**entry, "msg": f"{entry['msg']} (found: {keys})"}]


def _omit_container_inputs(errors: list[Any]) -> list[Any]:
    """Replace each object or array ``input`` with the sentinel (#42)."""
    omitted = OscalParseError.OMITTED_INPUT
    for entry in errors:
        # The entries are the fresh dicts of one ``errors()`` call, so edit them
        # in place: a copy of each would double the memory of a large error.
        if isinstance(entry.get("input"), dict | list):
            entry["input"] = omitted
    return errors


def _no_value(_text: str) -> None:
    """Build no number for the scan of `_duplicate_key_failure`."""


def _no_pairs(pairs: list[tuple[str, Any]]) -> None:
    """Raise `_DuplicateKeyError` when one object has a key twice; build no dict."""
    if len({key for key, _ in pairs}) != len(pairs):
        raise _DuplicateKeyError


class _DuplicateKeyError(Exception):
    """Internal signal of `_no_pairs`; never leaves `_duplicate_key_failure`."""


def _duplicate_key_failure(
    data: str | bytes, *, encoding: str = "latin-1"
) -> str | None:
    """Return the message of the duplicate-key failure of ``data``, or None.

    Call it only on input that validation accepted. The scanner of ``json``
    recurses on the C stack once for each nesting level, and only validation
    bounds the depth: a hostile input can end the process.

    The standard library scanner decodes the escapes of each key before it calls
    the hook. The scan builds no number, so ``sys.set_int_max_str_digits`` has no
    effect on it. A failure of the scan itself is a failure too, so the check
    fails closed (design D1). The function never raises.

    A ``bytes`` input is decoded as ``encoding``. The accepted-document path
    uses Latin-1: the text then has one byte for each character, which halves
    its size and speeds the scan. The version-property path uses UTF-8, because
    it tests the keys of an input that failed the schema, where a non-ASCII key
    can matter. The keys of a document that the schema accepts are field
    aliases, which are ASCII, and Latin-1 keeps ASCII as it is.
    """
    text = data.decode(encoding) if isinstance(data, bytes) else data
    try:
        json.loads(
            text,
            object_pairs_hook=_no_pairs,
            parse_int=_no_value,
            parse_float=_no_value,
            parse_constant=_no_value,
        )
    except _DuplicateKeyError:
        return "Invalid JSON: an object has two members with the same key"
    except (ValueError, RecursionError):
        return "Invalid JSON: the check for duplicate keys did not finish"
    return None


def _reject_duplicate_keys(data: str | bytes) -> None:
    """Raise `OscalParseError` when ``data`` has an object with a repeated key."""
    failure = _duplicate_key_failure(data)
    # Raised outside the handler, so the error has no chained exception.
    if failure is not None:
        raise OscalParseError(failure)


def _constraint_failures(data: str | bytes) -> list[Failure]:
    """Evaluate the constraint manifest on the JSON text of a schema-valid document.

    Call it only on input that validation accepted.
    """
    return check_document(json_load(data))


def _constraint_entries(failures: list[Failure]) -> list[dict[str, Any]]:
    """Give each failure as a structured entry of a parse error (PRS-015)."""
    omitted = OscalParseError.OMITTED_INPUT
    return [
        {
            "type": "constraint_failure",
            "location": normalized_path(failure.location),
            "msg": failure_message(failure),
            "input": omitted
            if isinstance(failure.value, dict | list)
            else failure.value,
            "id": failure.id,
        }
        for failure in failures
    ]


def _version_property(
    declared: tuple[str, str] | None,
) -> OscalDeclaredVersion | None:
    """Return the version property for a declared version, or None.

    PRS-027 gives the property when the input has a declared version and its
    text differs from the active release. The caller removes the property for
    the paths that PRS-027 excludes, such as a limit or a duplicate key.
    """
    if declared is None:
        return None
    release = active_release()
    if declared[1] == release:
        return None
    return OscalDeclaredVersion(declared[1], release)


def _version_entry(root_key: str, declared: str) -> dict[str, Any]:
    """Build the PEE-003 entry for a declared version of another major."""
    release = active_release()
    return {
        "type": "oscal_version_major",
        "location": normalized_path((root_key, "metadata", "oscal-version")),
        "msg": (
            f"oscal-version {declared!r} has the major version "
            f"{major_digits(declared)}, and the active release {release!r} has "
            f"the major version {major_digits(release)}"
        ),
        "input": declared,
    }


def _schema_failure_version(
    data: str | bytes,
    errors: list[Any],
    *,
    check_duplicate_keys: bool,
) -> OscalDeclaredVersion | None:
    """Set the version entry and return the version of a schema failure.

    The probe runs only when the JSON parser accepted the text. A duplicate key
    suppresses the property, but the version entry stays with the other schema
    faults. A version entry is not added when an entry already names the same
    value, as a failure of the ``oscal-version`` pattern does (PRS-021).
    """
    if any(entry.get("type") == "json_invalid" for entry in errors):
        return None
    declared = declared_in_text(data)
    version = _version_property(declared)
    if (
        version is not None
        and check_duplicate_keys
        and _duplicate_key_failure(data, encoding="utf-8") is not None
    ):
        version = None
    if declared is not None and differs_in_major(declared[1]):
        version_entry = _version_entry(*declared)
        if all(entry.get("location") != version_entry["location"] for entry in errors):
            errors.append(version_entry)
    return version


def _parse_json(
    data: str | bytes, *, check_duplicate_keys: bool, check_constraints: bool = True
) -> OscalDocument:
    """Implement `parse_oscal`.

    The YAML parsers pass ``check_duplicate_keys=False``: the YAML reader
    rejects a duplicate key itself, so the JSON text that it builds has none.
    A YAML parse that already has scalar grammar failures passes
    ``check_constraints=False``: its text holds stand-ins for the failed
    scalars, so a constraint result would not describe the input (PRS-015).
    """
    limit: dict[str, Any] | None = None
    errors: list[Any] = []
    version: OscalDeclaredVersion | None = None
    try:
        doc = OscalDocument.model_validate_json(data)
    except ValidationError as e:
        limit = _limit_entry(e)
        if limit is None:
            # Name the root keys before the inputs are replaced (design D3).
            errors = locate_entries(
                _omit_container_inputs(
                    select_branch_errors(
                        _name_root_keys(e.errors(include_url=False)),
                        lambda: json.loads(data),
                    )
                )
            )
            # PRS-025 and PRS-027 read the declared version only when the
            # JSON parser itself accepted the text. json_invalid covers a
            # syntax fault and a lone surrogate.
            version = _schema_failure_version(
                data, errors, check_duplicate_keys=check_duplicate_keys
            )
    except ValueError as e:
        raise OscalParseError(f"Invalid JSON: {e}") from e
    else:
        # Only an accepted document is scanned: its depth is within the limit,
        # and a rejected one keeps its own error (design D1).
        if check_duplicate_keys:
            _reject_duplicate_keys(data)
        declared = declared_in_document(doc)
        version = _version_property(declared)
        # PRS-026 follows the duplicate-key scan and precedes the constraint
        # manifest: a document that fails the schema gets no constraint result
        # (CNS-017).
        if declared is not None and differs_in_major(declared[1]):
            errors = [_version_entry(*declared)]
        else:
            # A document that the schema accepts can still fail a constraint.
            failures = _constraint_failures(data) if check_constraints else []
            if not failures:
                return doc
            errors = _constraint_entries(failures)
    # Raised outside the handler, so that neither __cause__ nor __context__
    # holds the ValidationError and its copy of the input.
    if limit is not None:
        raise OscalParseError(
            limit["msg"], errors=[limit], limit=_LIMIT_IDENTIFIERS[limit["type"]]
        )
    raise OscalParseError(
        f"Failed to parse OSCAL document: {len(errors)} validation error(s)",
        errors=errors,
        version=version,
    )


def parse_oscal(data: str | bytes) -> OscalDocument:
    """Parse an OSCAL JSON document into a typed Pydantic model.

    Args:
        data: A valid OSCAL JSON document, as either a `str` or `bytes`.
            Passing `bytes` skips an intermediate UTF-8 decode and is
            preferable when the document comes from a byte-source
            (HTTP response body, S3 GET, file read, etc.).

    Returns:
        An OscalDocument instance representing the parsed document.

    Raises:
        OscalParseError: If the input is not valid JSON, contains
            invalid UTF-8 bytes, does not conform to the OSCAL schema, declares
            an OSCAL major version other than the active one (PRS-026),
            exceeds the JSON depth limit or the JSON digit limit, has an
            object with two members of the same key, or conforms to the schema
            and fails the constraint manifest (a rule that the schema cannot
            state, such as the length of a hash value). A document with a schema
            fault or a limit fault gets that error, not the duplicate-key error
            and no constraint failure. A constraint failure gives one entry for
            each failure, with the ``id`` of its manifest entry. ``version``
            holds the declared version and the active release under the
            conditions of PRS-027; otherwise it is ``None``.
    """
    return _parse_json(data, check_duplicate_keys=True)


def parse_oscal_file(path: Path | str) -> OscalDocument:
    """Parse an OSCAL JSON file into a typed Pydantic model.

    Args:
        path: Path to an OSCAL JSON file.

    Returns:
        An OscalDocument instance representing the parsed document.

    Raises:
        OscalParseError: If the contents of the file do not conform to the
            OSCAL schema.
        FileNotFoundError: If no file can exist at the path.
        OscalReadError: If the file cannot be read for another reason.
    """
    return parse_oscal(_read_oscal_file(path))


def _read_oscal_file(path: Path | str) -> bytes:
    """Read an OSCAL file for a file parser (PRS-002).

    Shared by `parse_oscal_file` and the YAML file parser, so both report
    a missing file and a read failure the same way. The error of the read
    itself finds the category, with no ``exists()`` call before it.

    Raises:
        FileNotFoundError: No file can exist at the path (``ENOENT``,
            ``ENOTDIR``, or a path that the operating system cannot
            represent).
        OscalReadError: The read failed for another reason.
    """
    file_path = Path(path)
    try:
        return file_path.read_bytes()
    except (FileNotFoundError, NotADirectoryError, ValueError) as e:
        raise FileNotFoundError(f"OSCAL file not found: {file_path}") from e
    except OSError as e:
        raise OscalReadError(e.errno, e.strerror, str(file_path)) from e


def serialize_oscal(model: OscalDocument, *, indent: int | None = 2) -> str:
    """Serialize an OSCAL model to a JSON string.

    Emits OSCAL property names (aliases such as `media-type`) and omits
    unset optional fields. The models already default to this, so plain
    `model.model_dump_json()` gives equivalent output. The explicit
    `by_alias=True, exclude_none=True` are kept on purpose: they document
    the contract here and keep this output stable if the model defaults
    ever change.

    Args:
        model: An OscalDocument instance to serialize.
        indent: Number of spaces for JSON indentation. Use None for compact
            output. Defaults to 2.

    Returns:
        A JSON string representation of the OSCAL document.
    """
    return model.model_dump_json(indent=indent, by_alias=True, exclude_none=True)


def validate_oscal(data: str | bytes) -> bool:
    """Validate an OSCAL JSON document without returning the parsed model.

    Args:
        data: A JSON document (`str` or `bytes`) to validate against
            the OSCAL schema and the constraint manifest.

    Returns:
        True if the document is valid, False otherwise. An object with two
        members of the same key makes the document invalid. A declared OSCAL
        major version other than the active one is invalid (PRS-026), while a
        declared version with no major number is not. A failure of the
        constraint manifest also makes the document invalid (see
        `parse_oscal`).
    """
    try:
        doc = OscalDocument.model_validate_json(data)
        _reject_duplicate_keys(data)
        declared = declared_in_document(doc)
        if declared is not None and differs_in_major(declared[1]):
            return False
        return not _constraint_failures(data)
    except (ValidationError, ValueError, OscalParseError):
        return False


# --- Typed convenience parsers ---
#
# parse_oscal returns an OscalDocument whose `root` is a union of all eight
# document wrappers. `_narrow_document` confirms the concrete wrapper at runtime
# and narrows the type for the checker. The typed YAML parsers in
# `extensions/yaml_io.py` use it too, so both formats report a mismatch alike.


def _narrow_document(doc: OscalDocument, wrapper: type[_W], expected: str) -> _W:
    """Return the root of ``doc`` as ``wrapper``, or raise a type mismatch (PRS-003).

    ``expected`` is the document type with its article, as in ``a Catalog``.
    """
    root = doc.root
    if not isinstance(root, wrapper):
        raise OscalDocumentTypeMismatchError(
            f"Document is not {expected}",
            version=_version_property(declared_in_document(doc)),
        )
    return root


def parse_catalog(data: str | bytes) -> CatalogDocument:
    """Parse an OSCAL Catalog document (accepts `str` or `bytes`)."""
    return _narrow_document(parse_oscal(data), CatalogDocument, "a Catalog")


def parse_profile(data: str | bytes) -> ProfileDocument:
    """Parse an OSCAL Profile document (accepts `str` or `bytes`)."""
    return _narrow_document(parse_oscal(data), ProfileDocument, "a Profile")


def parse_component_definition(data: str | bytes) -> ComponentDefinitionDocument:
    """Parse an OSCAL Component Definition document (accepts `str` or `bytes`)."""
    return _narrow_document(
        parse_oscal(data), ComponentDefinitionDocument, "a Component Definition"
    )


def parse_system_security_plan(data: str | bytes) -> SystemSecurityPlanDocument:
    """Parse an OSCAL System Security Plan document (accepts `str` or `bytes`)."""
    return _narrow_document(
        parse_oscal(data), SystemSecurityPlanDocument, "a System Security Plan"
    )


def parse_assessment_plan(data: str | bytes) -> AssessmentPlanDocument:
    """Parse an OSCAL Assessment Plan document (accepts `str` or `bytes`)."""
    return _narrow_document(
        parse_oscal(data), AssessmentPlanDocument, "an Assessment Plan"
    )


def parse_assessment_results(data: str | bytes) -> AssessmentResultsDocument:
    """Parse an OSCAL Assessment Results document (accepts `str` or `bytes`)."""
    return _narrow_document(
        parse_oscal(data), AssessmentResultsDocument, "Assessment Results"
    )


def parse_plan_of_action_and_milestones(
    data: str | bytes,
) -> PlanOfActionAndMilestonesDocument:
    """Parse an OSCAL Plan of Action and Milestones document.

    Accepts `str` or `bytes`.
    """
    return _narrow_document(
        parse_oscal(data),
        PlanOfActionAndMilestonesDocument,
        "a Plan of Action and Milestones",
    )


def parse_mapping_collection(data: str | bytes) -> MappingCollectionDocument:
    """Parse an OSCAL Mapping Collection document (accepts `str` or `bytes`)."""
    return _narrow_document(
        parse_oscal(data), MappingCollectionDocument, "a Mapping Collection"
    )
