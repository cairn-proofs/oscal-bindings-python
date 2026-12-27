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

"""Tests for ``oscal_bindings.v1._datatypes``: the four hand-written datatypes.

Each test uses a ``TypeAdapter`` of one type, with JSON input and with Python
input. The values come from the scenarios of the spec delta of the
enforce-oscal-datatype-constraints change. The drift test (design D6) compares
each pattern literal of the module with ``translate`` of the pinned schema.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError
from pydantic_core import SchemaValidator, core_schema
from support.scripts import load_script
from support.spec_artifact import ensure_spec_artifact

from oscal_bindings.v1 import _datatypes
from oscal_bindings.v1._datatypes import (
    OscalDateTimeWithTimezone,
    OscalEmailAddress,
    OscalUri,
    OscalUriReference,
)

pin = load_script("spec_artifact")
translate = load_script("regex_translation").translate

CR, LF, LS = "\r", "\n", "\u2028"

URI_CASES = [
    ("http://a", True),
    ("https://example.com/a/../b", True),
    ("https://example.com/ns#x", True),
    ("http://[::1]:8080/x?q=1#f", True),
    ("urn:ietf:rfc:3986", True),
    ("javascript:alert(1)", True),
    ("file:///etc/passwd", True),
    (f"http://a{CR}{LF}b", False),
    ("https://x.org/a b", False),
    ("x://", False),
    ("a:b", False),
    ("ab:", False),
    ("http://a/%zz", False),
    ("http://a/é", False),
    (f"ab:c{LS}", False),
]

URI_REFERENCE_CASES = [
    ("#ac-1", True),
    ("../a.json", True),
    ("https://example.com/x", True),
    ("a:b", True),
    ("//host/path?q#f", True),
    ("a b", False),
    (f"a{LF}b", False),
    (f"a{CR}b", False),
    ("%zz", False),
    ("a#b#c", False),
]

EMAIL_CASES = [
    ("a@b", True),
    ("x@localhost", True),
    ("ü@例え.jp", True),
    ("A@Example.COM", True),
    ('"a b"@example.com', True),
    ("a@[192.0.2.1]", True),
    ("a@[IPv6:2001:db8::1]", True),
    ("Name <a@example.com>", True),
    ("a@@b", True),
    ("\u00a0a@example.com", False),
    ("a..b@example.com", True),
    ("a@example-", True),
    ("a@-example", True),
    ("a@", False),
    ("@a", False),
    (f"a{CR}@b", False),
    ("a@b\x00", False),
    ("a@b\x1f", False),
    ("a@b\x7f", False),
]


def _accepts_json(adapter: TypeAdapter[Any], value: Any) -> bool:
    try:
        adapter.validate_json(json.dumps(value))
    except ValidationError:
        return False
    return True


def _accepts_python(adapter: TypeAdapter[Any], value: Any) -> bool:
    try:
        adapter.validate_python(value)
    except ValidationError:
        return False
    return True


@pytest.mark.parametrize(
    ("datatype", "cases"),
    [
        pytest.param(OscalUri, URI_CASES, id="uri"),
        pytest.param(OscalUriReference, URI_REFERENCE_CASES, id="uri-reference"),
        pytest.param(OscalEmailAddress, EMAIL_CASES, id="email-address"),
    ],
)
class TestStringDatatypes:
    def test_json_input(self, datatype: Any, cases: list[tuple[str, bool]]) -> None:
        adapter = TypeAdapter(datatype)
        assert {v: _accepts_json(adapter, v) for v, _ in cases} == dict(cases)

    def test_python_input(self, datatype: Any, cases: list[tuple[str, bool]]) -> None:
        adapter = TypeAdapter(datatype)
        assert {v: _accepts_python(adapter, v) for v, _ in cases} == dict(cases)

    def test_an_accepted_value_serializes_to_the_input_text(
        self, datatype: Any, cases: list[tuple[str, bool]]
    ) -> None:
        adapter = TypeAdapter(datatype)
        for value in (v for v, accepted in cases if accepted):
            assert adapter.validate_json(json.dumps(value)) == value
            assert adapter.dump_python(adapter.validate_python(value)) == value
            assert (
                adapter.dump_json(value)
                == json.dumps(value, ensure_ascii=False).encode()
            )

    def test_a_number_and_a_null_are_rejected(
        self, datatype: Any, cases: list[tuple[str, bool]]
    ) -> None:
        del cases
        adapter = TypeAdapter(datatype)
        for value in (1700000000, None, True, ["a:b"]):
            assert not _accepts_python(adapter, value)
            assert not _accepts_json(adapter, value)


# --- date-time-with-timezone ------------------------------------------------

DATE_TIME_TEXT_CASES = [
    ("2024-01-02T03:04:05Z", True),
    ("2024-01-02T03:04:05.123-05:00", True),
    ("2024-01-02T03:04:05.1234567Z", True),
    ("2024-02-29T00:00:00+05:45", True),
    ("1850-01-01T00:00:00Z", False),
    ("2024-01-02T03:04:05+05:17", False),
    ("2024-01-02T03:04:05z", False),
    ("2024-01-02 03:04:05Z", False),
    ("2024-01-02T03:04Z", False),
    ("2024-01-02T03:04:05", False),
    ("2023-02-29T00:00:00Z", False),
    ("1700000000", False),
    ("", False),
]

DATE_TIME_ADAPTER = TypeAdapter(OscalDateTimeWithTimezone)


class TestDateTimeWithTimezone:
    @pytest.mark.parametrize(("text", "accepted"), DATE_TIME_TEXT_CASES)
    def test_text_in_json_input(self, text: str, *, accepted: bool) -> None:
        assert _accepts_json(DATE_TIME_ADAPTER, text) is accepted

    @pytest.mark.parametrize(("text", "accepted"), DATE_TIME_TEXT_CASES)
    def test_text_in_python_input(self, text: str, *, accepted: bool) -> None:
        assert _accepts_python(DATE_TIME_ADAPTER, text) is accepted

    def test_a_json_number_is_rejected(self) -> None:
        assert not _accepts_json(DATE_TIME_ADAPTER, 1700000000)
        with pytest.raises(ValidationError) as info:
            DATE_TIME_ADAPTER.validate_json("1700000000")
        assert [e["loc"] for e in info.value.errors()] == [()]

    def test_the_value_is_a_datetime_that_keeps_its_offset(self) -> None:
        value = DATE_TIME_ADAPTER.validate_json('"2024-01-02T03:04:05.5-05:00"')
        assert value == datetime(
            2024, 1, 2, 3, 4, 5, 500000, tzinfo=timezone(timedelta(hours=-5))
        )
        assert DATE_TIME_ADAPTER.dump_python(value, mode="json") == (
            "2024-01-02T03:04:05.5-05:00"
        )

    def test_an_aware_datetime_in_python_input_is_accepted(self) -> None:
        value = datetime(2024, 1, 2, 3, 4, 5, tzinfo=UTC)
        assert DATE_TIME_ADAPTER.validate_python(value) == value

    def test_an_int_in_python_input_fails(self) -> None:
        assert not _accepts_python(DATE_TIME_ADAPTER, 1700000000)

    def test_a_naive_datetime_in_python_input_fails(self) -> None:
        assert not _accepts_python(DATE_TIME_ADAPTER, datetime(2024, 1, 2, 3, 4, 5))  # noqa: DTZ001

    @pytest.mark.parametrize(
        ("value", "error_type"),
        [
            (datetime(1850, 1, 1, tzinfo=UTC), "string_pattern_mismatch"),
            (
                datetime(
                    2024, 1, 2, 3, 4, 5, tzinfo=timezone(timedelta(hours=5, minutes=17))
                ),
                "string_pattern_mismatch",
            ),
            (datetime(2024, 1, 2, 3, 4, 5, tzinfo=None), "timezone_aware"),  # noqa: DTZ001
            (1700000000, "string_type"),
        ],
        ids=["year-1850", "offset-+05:17", "naive", "number"],
    )
    def test_a_rejected_python_value_gives_one_error_of_the_failed_rule(
        self, value: Any, error_type: str
    ) -> None:
        with pytest.raises(ValidationError) as info:
            DATE_TIME_ADAPTER.validate_python(value)
        errors = info.value.errors()
        assert [(e["loc"], e["type"]) for e in errors] == [((), error_type)]
        assert errors[0]["type"] not in {"json_invalid", "oscal_document_type"}

    @pytest.mark.parametrize("mode", ["python", "json"])
    @pytest.mark.parametrize(
        ("text", "error_type", "message"),
        [
            # The pattern of the schema accepts the two-digit year 19 as a whole
            # year, so the date-time grammar of PRS-019 rejects the value.
            ("19-02-29T00:00:00Z", "datetime_from_date_parsing", "valid datetime"),
            # The leap-year branch of the pattern reads 19 as a whole year, so
            # 1996 fails the pattern.
            ("1996-02-29T00:00:00Z", "string_pattern_mismatch", "match pattern"),
        ],
        ids=["grammar", "pattern"],
    )
    def test_a_text_error_names_the_rule_that_failed_in_both_modes(
        self, mode: str, text: str, error_type: str, message: str
    ) -> None:
        validate = (
            DATE_TIME_ADAPTER.validate_python
            if mode == "python"
            else lambda value: DATE_TIME_ADAPTER.validate_json(json.dumps(value))
        )
        with pytest.raises(ValidationError) as info:
            validate(text)
        errors = info.value.errors()
        assert [(e["loc"], e["type"]) for e in errors] == [((), error_type)]
        assert message in errors[0]["msg"]
        assert "OSCAL pattern" not in errors[0]["msg"]


@pytest.mark.spec("PRS-019.01")
def test_the_date_time_parser_rejects_only_a_two_digit_year_of_the_pattern() -> None:
    """The parser step is the PRS-019 check, and it differs from the pattern once.

    For each calendar date of two-digit years and of the years 1900 to 2199, a
    text that the pattern accepts is accepted by the date-time parser exactly
    when its year has four digits. The two-digit year comes from the
    alternation defect of the leap-year branch of the pattern.
    """
    pattern = re.compile(_datatypes._DATE_TIME_PATTERN)  # noqa: SLF001
    parser = SchemaValidator(core_schema.datetime_schema(tz_constraint="aware"))
    texts = [
        f"{year:0{width}d}-{month:02d}-{day:02d}T12:34:56.789Z"
        for width, years in ((2, range(100)), (4, range(1900, 2200)))
        for year in years
        for month in range(1, 13)
        for day in range(1, 32)
    ]
    accepted_by_pattern = [text for text in texts if pattern.match(text)]
    assert "19-02-29T12:34:56.789Z" in accepted_by_pattern
    assert "2024-02-29T12:34:56.789Z" in accepted_by_pattern
    rejected_by_parser = []
    for text in accepted_by_pattern:
        try:
            parser.validate_python(text)
        except ValidationError:
            rejected_by_parser.append(text)
    assert rejected_by_parser == ["19-02-29T12:34:56.789Z"]


# --- Drift of the pattern literals (design D6) ---------------------------------


@pytest.fixture(scope="module")
def schema_definitions() -> dict[str, Any]:
    paths = pin.artifact_paths(ensure_spec_artifact())
    definitions: dict[str, Any] = json.loads(paths.schema.read_bytes())["definitions"]
    return definitions


def test_each_pattern_literal_is_the_translation_of_its_schema_pattern(
    schema_definitions: dict[str, Any],
) -> None:
    uri = schema_definitions["URIDatatype"]
    email = schema_definitions["EmailAddressDatatype"]["allOf"]
    string = schema_definitions["StringDatatype"]
    date_time = schema_definitions["DateTimeWithTimezoneDatatype"]
    assert email[0] == {"$ref": "#/definitions/StringDatatype"}
    literals = {
        "_URI_PATTERN": _datatypes._URI_PATTERN,  # noqa: SLF001
        "_STRING_PATTERN": _datatypes._STRING_PATTERN,  # noqa: SLF001
        "_EMAIL_PATTERN": _datatypes._EMAIL_PATTERN,  # noqa: SLF001
        "_DATE_TIME_PATTERN": _datatypes._DATE_TIME_PATTERN,  # noqa: SLF001
    }
    assert literals == {
        "_URI_PATTERN": translate(uri["pattern"]),
        "_STRING_PATTERN": translate(string["pattern"]),
        "_EMAIL_PATTERN": translate(email[1]["pattern"]),
        "_DATE_TIME_PATTERN": translate(date_time["pattern"]),
    }
