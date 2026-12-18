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

"""Tests for `check_remote_constraints` and the CNS-028 operation.

The tests build small system security plans. Each resolver is a plain
function over a mapping of URIs to documents or exceptions.
"""

from __future__ import annotations

import json
import sys
from typing import Any

import pytest

import oscal_bindings as ob

_URI = "https://example.org/l/ssp.json"
_NESTED_URI = "https://example.org/nested/ssp.json"


def _uuid(number: int) -> str:
    return f"00000000-0000-4000-8000-{number:012x}"


def _metadata() -> dict[str, Any]:
    return {
        "title": "t",
        "last-modified": "2024-01-02T03:04:05Z",
        "version": "1.0.0",
        "oscal-version": "1.2.3",
        "parties": [
            {
                "uuid": _uuid(0x52),
                "type": "organization",
                "name": "Provider",
            }
        ],
    }


def _by_component(uuid: str, *, provided_by: list[str] | None = None) -> dict[str, Any]:
    component = {
        "component-uuid": _uuid(0x55),
        "uuid": uuid,
        "description": "Implemented.",
    }
    if provided_by:
        component["links"] = [
            {"href": f"#{target}", "rel": "provided-by"} for target in provided_by
        ]
    return component


def _leveraged(*hrefs: str) -> list[dict[str, Any]]:
    return [
        {
            "uuid": _uuid(0x56 + index),
            "title": "Leveraged System",
            "party-uuid": _uuid(0x52),
            "date-authorized": "2024-01-02",
            "links": [{"href": href, "rel": "system-security-plan"}],
        }
        for index, href in enumerate(hrefs)
    ]


def _ssp(
    *,
    by_components: list[dict[str, Any]] | None = None,
    leveraged_hrefs: list[str] | None = None,
) -> dict[str, Any]:
    """Build a small, schema-valid system security plan."""
    requirement: dict[str, Any] = {
        "uuid": _uuid(0x58),
        "control-id": "c1",
    }
    # An implemented requirement has at least one by-component.
    if not by_components:
        by_components = [_by_component(_uuid(0xA1))]
    requirement["by-components"] = by_components
    implementation: dict[str, Any] = {
        "components": [
            {
                "uuid": _uuid(0x55),
                "type": "this-system",
                "title": "This System",
                "description": "The system.",
                "status": {"state": "operational"},
            }
        ]
    }
    if leveraged_hrefs:
        implementation["leveraged-authorizations"] = _leveraged(*leveraged_hrefs)
    return {
        "system-security-plan": {
            "uuid": _uuid(0xB1),
            "metadata": _metadata(),
            "import-profile": {"href": "https://example.org/profile.json"},
            "system-characteristics": {
                "system-ids": [{"id": "s1"}],
                "system-name": "System",
                "description": "A system.",
                "system-information": {
                    "information-types": [
                        {
                            "uuid": _uuid(0x43),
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
                "implemented-requirements": [requirement],
            },
        }
    }


def _catalog() -> dict[str, Any]:
    return {
        "catalog": {
            "uuid": _uuid(0xC1),
            "metadata": _metadata(),
        }
    }


def _text(document: dict[str, Any]) -> str:
    return json.dumps(document)


def _parse(document: dict[str, Any]) -> ob.OscalDocument:
    return ob.parse_oscal(_text(document))


def _resolver(targets: dict[str, Any], calls: list[str]) -> Any:
    """Build a plain resolver over documents, bytes, or exceptions."""

    def resolve(uri: str) -> tuple[bytes, str]:
        calls.append(uri)
        if uri not in targets:
            raise FileNotFoundError(uri)
        target = targets[uri]
        if isinstance(target, Exception):
            raise target
        if isinstance(target, dict):
            return _text(target).encode(), uri
        return target, uri

    return resolve


def _check(
    document: Any,
    targets: dict[str, Any] | None = None,
    *,
    base_uri: str | None = None,
    strict: bool = False,
    calls: list[str] | None = None,
) -> list[Any]:
    resolver = _resolver(targets or {}, calls if calls is not None else [])
    return ob.check_remote_constraints(document, base_uri, resolver, strict)


# --- RCS-001: the argument shape ---


def test_a_call_by_position_returns_a_list() -> None:
    """RCS-001: a caller passes the four arguments by position."""
    document = _parse(_ssp(by_components=[]))
    calls: list[str] = []
    result = _check(document, calls=calls)
    assert result == []
    assert calls == []


def test_a_call_by_name_returns_the_same_list() -> None:
    """RCS-001: a caller passes the four arguments by name."""
    document = _parse(_ssp(by_components=[]))
    calls: list[str] = []
    result = ob.check_remote_constraints(
        document=document,
        base_uri=None,
        resolver=_resolver({}, calls),
        strict=False,
    )
    assert result == _check(document, calls=[])


def test_a_missing_argument_raises_type_error_before_the_resolver() -> None:
    """RCS-001: every argument is required."""
    document = _parse(_ssp(by_components=[]))
    calls: list[str] = []
    with pytest.raises(TypeError):
        ob.check_remote_constraints(document, None, _resolver({}, calls))  # type: ignore[call-arg]
    assert calls == []


# --- RCS-002: the document argument ---


def test_a_generic_parse_result_is_a_document() -> None:
    """RCS-002: an `OscalDocument` from `parse_oscal` is accepted."""
    document = _parse(_ssp(by_components=[]))
    assert _check(document) == []


def test_a_typed_parse_result_gives_the_same_list() -> None:
    """RCS-002: a per-type wrapper is accepted."""
    text = _text(_ssp(by_components=[]))
    generic = _parse(json.loads(text))
    typed = ob.parse_system_security_plan(text)
    assert _check(typed) == _check(generic)


def test_a_catalog_gives_an_empty_list_and_no_resolver_call() -> None:
    """RCS-002: a document with no remote index gives an empty list."""
    document = ob.parse_catalog(_text(_catalog()))
    calls: list[str] = []
    assert _check(document, calls=calls) == []
    assert calls == []


def test_a_value_that_is_not_a_document_raises_type_error() -> None:
    """RCS-002: a value outside the document types is rejected."""
    with pytest.raises(TypeError):
        _check("system-security-plan")


# --- RCS-003: the strict flag ---


@pytest.mark.parametrize("strict", [0, 1, None])
def test_a_non_bool_strict_flag_raises_before_any_read(strict: Any) -> None:
    """RCS-003: `strict` is a `bool`; `0`, `1`, and `None` are not."""
    document = _parse(_ssp(by_components=[], leveraged_hrefs=[_URI]))
    calls: list[str] = []
    with pytest.raises(TypeError):
        _check(document, base_uri="p/ssp.json", strict=strict, calls=calls)
    assert calls == []


# --- RCS-004: the result ---


def test_a_failure_of_the_leveraged_system_entry() -> None:
    """RCS-004: an unsatisfied remote key gives one located failure."""
    missing = _uuid(0xAF)
    document = _parse(
        _ssp(
            by_components=[_by_component(_uuid(0xA1), provided_by=[missing])],
            leveraged_hrefs=[_URI],
        )
    )
    target = _ssp(by_components=[_by_component(_uuid(0xA2))])
    (failure,) = _check(document, {_URI: target})
    assert failure.id == "oscal-by-component-uuid-index"
    assert failure.location == (
        "$['system-security-plan']['control-implementation']"
        "['implemented-requirements'][0]['by-components'][0]['links'][0]"
    )
    assert failure.id in failure.message


def test_a_satisfied_remote_key_gives_no_failure() -> None:
    """RCS-004: a remote key that the leveraged plan holds gives no failure."""
    remote = _uuid(0xA2)
    document = _parse(
        _ssp(
            by_components=[_by_component(_uuid(0xA1), provided_by=[remote])],
            leveraged_hrefs=[_URI],
        )
    )
    target = _ssp(by_components=[_by_component(remote)])
    assert _check(document, {_URI: target}) == []


def test_two_failures_are_in_location_order() -> None:
    """RCS-004: two unsatisfied links give two failures in location order."""
    document = _parse(
        _ssp(
            by_components=[
                _by_component(_uuid(0xA1), provided_by=[_uuid(0xAF), _uuid(0xB0)])
            ]
        )
    )
    failures = _check(document)
    assert [failure.id for failure in failures] == [
        "oscal-by-component-uuid-index",
        "oscal-by-component-uuid-index",
    ]
    assert [failure.location for failure in failures] == [
        (
            "$['system-security-plan']['control-implementation']"
            "['implemented-requirements'][0]['by-components'][0]['links'][0]"
        ),
        (
            "$['system-security-plan']['control-implementation']"
            "['implemented-requirements'][0]['by-components'][0]['links'][1]"
        ),
    ]


# --- RCS-005: base URI and unresolved links ---


def test_a_relative_base_uri_raises_before_the_resolver() -> None:
    """RCS-005: a base URI that is not absolute raises in both modes."""
    document = _parse(_ssp(by_components=[], leveraged_hrefs=[_URI]))
    calls: list[str] = []
    with pytest.raises(ob.OscalReferenceError):
        _check(document, base_uri="p/ssp.json", strict=False, calls=calls)
    assert calls == []


def test_a_missing_target_raises_file_not_found_in_strict_mode() -> None:
    """RCS-005: strict mode raises the resolver's not-found error."""
    document = _parse(_ssp(by_components=[], leveraged_hrefs=[_URI]))
    with pytest.raises(FileNotFoundError):
        _check(document, {_URI: FileNotFoundError(_URI)}, strict=True)


def test_a_target_of_another_type_raises_a_mismatch_in_strict_mode() -> None:
    """RCS-005: strict mode raises a document type mismatch."""
    document = _parse(_ssp(by_components=[], leveraged_hrefs=[_URI]))
    with pytest.raises(ob.OscalDocumentTypeMismatchError):
        _check(document, {_URI: _catalog()}, strict=True)


def test_an_unexpected_resolver_error_is_a_read_error_in_strict_mode() -> None:
    """RCS-005: strict mode chains the resolver's unexpected error."""
    document = _parse(_ssp(by_components=[], leveraged_hrefs=[_URI]))
    cause = RuntimeError("resolver failed")
    with pytest.raises(ob.OscalReadError) as raised:
        _check(document, {_URI: cause}, strict=True)
    assert raised.value.__cause__ is cause


def test_an_unexpected_resolver_error_is_silent_in_non_strict_mode() -> None:
    """RCS-005: a non-strict run leaves the index incomplete."""
    document = _parse(
        _ssp(
            by_components=[_by_component(_uuid(0xA1), provided_by=[_uuid(0xAF)])],
            leveraged_hrefs=[_URI],
        )
    )
    assert _check(document, {_URI: RuntimeError("boom")}) == []


@pytest.mark.parametrize("strict", [False, True])
def test_a_yaml_target_without_pyyaml_raises_import_error_in_both_modes(
    monkeypatch: pytest.MonkeyPatch, strict: bool
) -> None:
    """RCS-005: a missing dependency is not an unresolved link."""
    document = _parse(
        _ssp(
            by_components=[_by_component(_uuid(0xA1), provided_by=[_uuid(0xAF)])],
            leveraged_hrefs=[_URI],
        )
    )
    monkeypatch.setitem(sys.modules, "yaml", None)

    def resolver(uri: str) -> tuple[bytes, str]:
        return b"system-security-plan:\n  uuid: x\n", uri

    with pytest.raises(ImportError):
        ob.check_remote_constraints(document, None, resolver, strict)


# --- CNS-029: a remote node gives no other result ---


@pytest.mark.spec("CNS-029.02")
def test_a_link_of_the_leveraged_plan_never_reaches_the_resolver() -> None:
    remote = _uuid(0xA2)
    target = _ssp(
        by_components=[_by_component(remote)],
        leveraged_hrefs=[_NESTED_URI],
    )
    document = _parse(
        _ssp(
            by_components=[_by_component(_uuid(0xA1), provided_by=[remote])],
            leveraged_hrefs=[_URI],
        )
    )
    calls: list[str] = []
    assert _check(document, {_URI: target}, strict=True, calls=calls) == []
    assert calls == [_URI]


# --- The parse operations keep the index partial ---


@pytest.mark.spec("CNS-015.01", "CNS-015.02", "CNS-014.02")
def test_parse_and_validate_keep_the_remote_index_partial() -> None:
    plan = _ssp(
        by_components=[_by_component(_uuid(0xA1), provided_by=[_uuid(0xA2)])],
        leveraged_hrefs=[_URI],
    )
    text = _text(plan)
    assert ob.parse_oscal(text).root is not None
    assert ob.validate_oscal(text) is True
    result = ob.validate_element(plan["system-security-plan"], "system-security-plan")
    assert result.valid is True
