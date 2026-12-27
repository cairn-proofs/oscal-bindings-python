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

"""The four OSCAL datatypes that a pattern does not define alone.

The OSCAL schema gives the datatypes ``date-time-with-timezone``, ``uri``,
``uri-reference``, and ``email-address`` a ``format`` or an ``allOf``, not only
a ``pattern``. Codegen cannot place such a constraint in a field, and the
Pydantic types that it picks for them change the value (``AnyUrl``,
``EmailStr``) or accept too much (``AwareDatetime``, ``str``). The hoist of the
generation names each of the four definitions with ``customTypePath``, so the
models use the types of this module (design D3 of the
enforce-oscal-datatype-constraints change).

Each type checks in pydantic-core with the Rust ``regex`` engine, so a JSON
parse calls no Python function for the check. The one exception is a
``datetime`` that the caller gives in Python input (``OscalDateTimeWithTimezone``).

- ``OscalUri``: a ``str``. The input must match the pattern of the schema and be
  a URI of RFC 3986. Each scheme is valid. The value is the input text.
- ``OscalUriReference``: a ``str``. The input must be a URI reference of
  RFC 3986. The value is the input text.
- ``OscalEmailAddress``: a ``str``. The input must match the two patterns of
  the schema and hold no character from U+0000 to U+001F or U+007F (PRS-018).
  The type applies no other format rule. The value is the input text.
- ``OscalDateTimeWithTimezone``: an ``OscalDateTime``, a ``datetime`` subclass
  that keeps every fraction digit of the text (issue #19). The input must be a
  string that matches the pattern of the schema, or in Python input a
  ``datetime`` with a timezone whose serialization matches it. A JSON
  serialization writes the digits of the text. Two checks make the value
  match the production ``date-time`` of RFC 3339 (PRS-019). The pattern of the
  schema runs first. Then the date-time parser of pydantic-core
  (``datetime_schema`` with an aware timezone) checks the calendar date and
  the time, so it is the check that implements PRS-019. For each text that the
  pattern accepts, the parser accepts the same text as RFC 3339 does, with one
  exception: the leap-year branch of the pattern has an alternation defect
  (``19|2[0-9](...)`` is not grouped) and accepts ``19-02-29`` as a year, so
  the parser rejects the two-digit year. The same defect makes the pattern
  reject a leap day of the years 1904 to 1996 ("1996-02-29T00:00:00Z"). This
  type does not change the pattern of the schema.

The pattern literals are the output of ``translate`` of
``scripts/regex_translation.py`` for the patterns of the schema. A test reads
the pinned schema and fails when a literal drifts (design D6). The runtime
package holds no schema and no translator.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import TYPE_CHECKING, Annotated, Any, Final

import pydantic_core
from pydantic import GetPydanticSchema, WithJsonSchema
from pydantic_core import PydanticKnownError, SchemaValidator, core_schema

from oscal_bindings.v1._datetime import OscalDateTime

if TYPE_CHECKING:
    from pydantic import GetCoreSchemaHandler, ValidatorFunctionWrapHandler

__all__ = [
    "OscalDateTimeWithTimezone",
    "OscalEmailAddress",
    "OscalUri",
    "OscalUriReference",
]

# --- Patterns of the schema, translated to Rust (design D6) -----------------

_DOT: Final = r"[^\n\r\u{2028}\u{2029}]"
_NOT_SPACE: Final = (
    r"[^\t\n\x0b\x0c\r \u{a0}\u{1680}\u{2000}-\u{200a}"
    r"\u{2028}\u{2029}\u{202f}\u{205f}\u{3000}\u{feff}]"
)

# `uri`: `^[a-zA-Z][a-zA-Z0-9+\-.]+:.+$`
_URI_PATTERN: Final = rf"^[a-zA-Z][a-zA-Z0-9+\-.]+:{_DOT}+$"
# `string`: `^\S(.*\S)?$`
_STRING_PATTERN: Final = rf"^{_NOT_SPACE}({_DOT}*{_NOT_SPACE})?$"
# `email-address`, second member of its `allOf`: `^.+@.+$`
_EMAIL_PATTERN: Final = rf"^{_DOT}+@{_DOT}+$"
# PRS-018: no character from U+0000 to U+001F or U+007F. This is not a schema literal.
_NO_CONTROL_CHARACTER: Final = r"^[^\x00-\x1F\x7F]*$"
# `date-time-with-timezone`
_DATE_TIME_PATTERN: Final = (
    r"^("
    r"((2000|2400|2800|(19|2[0-9](0[48]|[2468][048]|[13579][26])))-02-29)"
    r"|(((19|2[0-9])[0-9]{2})-02-(0[1-9]|1[0-9]|2[0-8]))"
    r"|(((19|2[0-9])[0-9]{2})-(0[13578]|10|12)-(0[1-9]|[12][0-9]|3[01]))"
    r"|(((19|2[0-9])[0-9]{2})-(0[469]|11)-(0[1-9]|[12][0-9]|30))"
    r")T(2[0-3]|[01][0-9]):([0-5][0-9]):([0-5][0-9])(\.[0-9]+)?"
    r"(Z|(-((0[0-9]|1[0-2]):00|0[39]:30)"
    r"|\+((0[0-9]|1[0-4]):00|(0[34569]|10):30|(0[58]|12):45)))$"
)

# --- RFC 3986 -----------------------------------------------------------------
# The ABNF of each rule, written as a Rust pattern. The comment of a name is the
# rule that it writes.

_HEX2 = r"%[0-9A-Fa-f]{2}"
_UNRESERVED_SUB_DELIMS = r"A-Za-z0-9\-._~!$&'()*+,;="
_PCHAR = rf"(?:[{_UNRESERVED_SUB_DELIMS}:@]|{_HEX2})"  # pchar
_SEGMENT = rf"{_PCHAR}*"  # segment
_SEGMENT_NZ = rf"{_PCHAR}+"  # segment-nz
_SEGMENT_NZ_NC = rf"(?:[{_UNRESERVED_SUB_DELIMS}@]|{_HEX2})+"  # segment-nz-nc
_PATH_ABEMPTY = rf"(?:/{_SEGMENT})*"  # path-abempty
_PATH_ABSOLUTE = rf"/(?:{_SEGMENT_NZ}(?:/{_SEGMENT})*)?"  # path-absolute
_PATH_ROOTLESS = rf"{_SEGMENT_NZ}(?:/{_SEGMENT})*"  # path-rootless
_PATH_NOSCHEME = rf"{_SEGMENT_NZ_NC}(?:/{_SEGMENT})*"  # path-noscheme
_H16 = r"[0-9A-Fa-f]{1,4}"  # h16
_DEC_OCTET = r"(?:25[0-5]|2[0-4][0-9]|1[0-9]{2}|[1-9]?[0-9])"  # dec-octet
_IPV4 = rf"(?:{_DEC_OCTET}\.){{3}}{_DEC_OCTET}"  # IPv4address
_LS32 = rf"(?:{_H16}:{_H16}|{_IPV4})"  # ls32
_IPV6 = (  # IPv6address
    r"(?:"
    rf"(?:{_H16}:){{6}}{_LS32}"
    rf"|::(?:{_H16}:){{5}}{_LS32}"
    rf"|(?:{_H16})?::(?:{_H16}:){{4}}{_LS32}"
    rf"|(?:(?:{_H16}:){{0,1}}{_H16})?::(?:{_H16}:){{3}}{_LS32}"
    rf"|(?:(?:{_H16}:){{0,2}}{_H16})?::(?:{_H16}:){{2}}{_LS32}"
    rf"|(?:(?:{_H16}:){{0,3}}{_H16})?::{_H16}:{_LS32}"
    rf"|(?:(?:{_H16}:){{0,4}}{_H16})?::{_LS32}"
    rf"|(?:(?:{_H16}:){{0,5}}{_H16})?::{_H16}"
    r"|(?:(?:" + _H16 + r":){0,6}" + _H16 + r")?::"
    r")"
)
_IPVFUTURE = rf"v[0-9A-Fa-f]+\.[{_UNRESERVED_SUB_DELIMS}:]+"  # IPvFuture
_HOST = (  # host: IP-literal / IPv4address / reg-name
    rf"(?:\[(?:{_IPV6}|{_IPVFUTURE})\]|(?:[{_UNRESERVED_SUB_DELIMS}]|{_HEX2})*)"
)
_AUTHORITY = (  # authority
    rf"(?:(?:[{_UNRESERVED_SUB_DELIMS}:]|{_HEX2})*@)?{_HOST}(?::[0-9]*)?"
)
_QUERY_OR_FRAGMENT = rf"(?:{_PCHAR}|[/?])*"  # query, fragment
_TAIL = rf"(?:\?{_QUERY_OR_FRAGMENT})?(?:#{_QUERY_OR_FRAGMENT})?"
_SCHEME = r"[A-Za-z][A-Za-z0-9+\-.]*"  # scheme
# hier-part, with its empty alternative
_HIER_PART = rf"(?://{_AUTHORITY}{_PATH_ABEMPTY}|{_PATH_ABSOLUTE}|{_PATH_ROOTLESS}|)"
# relative-part, with its empty alternative
_RELATIVE_PART = (
    rf"(?://{_AUTHORITY}{_PATH_ABEMPTY}|{_PATH_ABSOLUTE}|{_PATH_NOSCHEME}|)"
)
_URI_GRAMMAR: Final = rf"^{_SCHEME}:{_HIER_PART}{_TAIL}$"  # URI
# URI-reference: URI / relative-ref
_URI_REFERENCE_GRAMMAR: Final = rf"^(?:{_SCHEME}:{_HIER_PART}|{_RELATIVE_PART}){_TAIL}$"

# --- The types ----------------------------------------------------------------


def _chain(*patterns: str) -> core_schema.CoreSchema:
    """A schema that matches the whole input against each pattern, in order."""
    return core_schema.chain_schema(
        [core_schema.str_schema(pattern=pattern) for pattern in patterns]
    )


def _string_type(*patterns: str) -> GetPydanticSchema:
    def get_schema(_source: Any, _handler: GetCoreSchemaHandler) -> Any:
        return _chain(*patterns)

    return GetPydanticSchema(get_schema)


OscalUri = Annotated[str, _string_type(_URI_PATTERN, _URI_GRAMMAR)]
"""The datatype ``uri``: the pattern of the schema, then RFC 3986 ``URI``."""

OscalUriReference = Annotated[str, _string_type(_URI_REFERENCE_GRAMMAR)]
"""The datatype ``uri-reference``: RFC 3986 ``URI-reference``."""

OscalEmailAddress = Annotated[
    str, _string_type(_STRING_PATTERN, _EMAIL_PATTERN, _NO_CONTROL_CHARACTER)
]
"""The datatype ``email-address``: the two patterns of the schema, then the
control-character rule."""

_DATE_TIME_TEXT: Final = SchemaValidator(
    core_schema.str_schema(pattern=_DATE_TIME_PATTERN)
)


def _check_serialization(value: datetime) -> OscalDateTime:
    """Match the text that a serialization writes with the pattern of the schema.

    A value that fails gives the error of the pattern of the schema, as a string
    that fails it does.
    """
    text = pydantic_core.to_json(value).decode()[1:-1]
    try:
        _DATE_TIME_TEXT.validate_python(text)
    except pydantic_core.ValidationError as error:
        raise PydanticKnownError(
            "string_pattern_mismatch", {"pattern": _DATE_TIME_PATTERN}
        ) from error
    return OscalDateTime.from_datetime(value)


def _python_input(value: Any, from_text: ValidatorFunctionWrapHandler) -> OscalDateTime:
    """Check a Python input: a ``datetime`` by its serialization, else as text.

    Each rejected value gives one error at the field, and the error names the rule
    that failed: ``timezone_aware`` for a ``datetime`` with no timezone,
    ``string_pattern_mismatch`` for the pattern of the schema,
    ``datetime_from_date_parsing`` (and the like) for the date-time grammar of
    PRS-019, and ``string_type`` for a value that is neither text nor a
    ``datetime``. A JSON input gives the same errors for text.
    """
    if isinstance(value, datetime):
        if value.utcoffset() is None:
            raise PydanticKnownError("timezone_aware")
        return _check_serialization(value)
    result: OscalDateTime = from_text(value)
    return result


_FRACTION: Final = re.compile(r"T\d\d:\d\d:\d\d\.(\d+)")


def _keep_fraction(text: str, parse: ValidatorFunctionWrapHandler) -> OscalDateTime:
    """Parse the text as a ``datetime`` and keep every fraction digit it wrote."""
    parsed = parse(text)
    match = _FRACTION.search(text)
    return OscalDateTime.from_datetime(parsed, match.group(1) if match else "")


def _write_date_time(value: datetime) -> str:
    """Write the OSCAL text of a value, with every fraction digit it holds."""
    if isinstance(value, OscalDateTime):
        return value.to_string()
    return pydantic_core.to_json(value).decode()[1:-1]


def _date_time_schema(_source: Any, _handler: GetCoreSchemaHandler) -> Any:
    # JSON input: the string must match the pattern, then it is a datetime that
    # keeps the digits of the text.
    from_text = core_schema.no_info_wrap_validator_function(
        _keep_fraction,
        core_schema.chain_schema(
            [
                core_schema.str_schema(pattern=_DATE_TIME_PATTERN),
                core_schema.datetime_schema(tz_constraint="aware"),
            ]
        ),
    )
    # Python input: the same chain, or a datetime instance (never a number)
    # whose serialization matches the pattern. Each rejected value gives one
    # error, from the rule that failed.
    return core_schema.json_or_python_schema(
        json_schema=from_text,
        python_schema=core_schema.no_info_wrap_validator_function(
            _python_input, from_text
        ),
        # A plain ``datetime`` writes microseconds only; the text keeps the rest.
        serialization=core_schema.plain_serializer_function_ser_schema(
            _write_date_time, when_used="json", return_schema=core_schema.str_schema()
        ),
    )


OscalDateTimeWithTimezone = Annotated[
    OscalDateTime,
    GetPydanticSchema(_date_time_schema),
    # The schemas that the type had before: the pattern for an input, and the
    # ``date-time`` format for an output (the serializer returns a string).
    WithJsonSchema(
        {"type": "string", "pattern": _DATE_TIME_PATTERN}, mode="validation"
    ),
    WithJsonSchema({"type": "string", "format": "date-time"}, mode="serialization"),
]
"""The datatype ``date-time-with-timezone``: an `OscalDateTime`, a ``datetime`` with
a timezone that keeps every fraction digit of its text."""
