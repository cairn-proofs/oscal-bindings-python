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

"""Tests for the operation `resolve_profile`: its call surface and its import chain.

The docstring of a test names the requirement of the `profile-operation-surface`
delta of the change (PSL), or the requirement of the pinned spec (PRR). The
scenarios of the PSL requirements are not scenarios of the pinned artifact, so
no test here uses the `spec` marker for them.
"""

from __future__ import annotations

import base64
import json
from datetime import UTC, datetime
from typing import Any

import pytest
from support.profiles import (
    BASE,
    PROFILE_UUID,
    TIMESTAMP,
    catalog,
    control,
    encode,
    ids,
    include_all,
    profile,
    recorder,
    resolve,
    resolve_model,
)

import oscal_bindings as ob

STATEMENT = [{"name": "statement", "prose": "Text."}]
CATALOG = catalog(controls=[control("ac-1", parts=STATEMENT)])
BARE = catalog(controls=[control("ac-1")])
UUID_B = "00000000-0000-4000-8000-00000000000b"


def _parsed(document: dict[str, Any]) -> ob.OscalDocument:
    return ob.parse_oscal(json.dumps(document))


# --- PSL-001: the arguments ---------------------------------------------------


def test_psl_001_call_by_position_and_by_name_give_the_same_catalog() -> None:
    """PSL-001: the four arguments go by position or by name."""
    document = _parsed(profile(include_all()))
    resolver = recorder(c=CATALOG)
    by_position = ob.resolve_profile(document, BASE, resolver, TIMESTAMP)
    by_name = ob.resolve_profile(
        document=document, base_uri=BASE, resolver=resolver, timestamp=TIMESTAMP
    )
    assert by_position == by_name
    assert ids(json.loads(by_position.model_dump_json())["controls"]) == ["ac-1"]


# --- PSL-002: the document ----------------------------------------------------


def test_psl_002_generic_and_typed_parse_results_resolve() -> None:
    """PSL-002: an OscalDocument root and a ProfileDocument both resolve."""
    text = json.dumps(profile(include_all()))
    resolver = recorder(c=CATALOG)
    generic = ob.resolve_profile(ob.parse_oscal(text), BASE, resolver, TIMESTAMP)
    typed = ob.resolve_profile(ob.parse_profile(text), BASE, resolver, TIMESTAMP)
    assert generic == typed


def test_psl_002_catalog_raises_access_error_and_str_raises_type_error() -> None:
    """PSL-002: a catalog gives OscalAccessError, and a str gives TypeError."""
    resolver = recorder(c=CATALOG)
    with pytest.raises(ob.OscalAccessError):
        ob.resolve_profile(ob.parse_catalog(json.dumps(CATALOG)), BASE, resolver, "t")
    with pytest.raises(ob.OscalAccessError):
        ob.resolve_profile(_parsed(CATALOG), BASE, resolver, TIMESTAMP)
    with pytest.raises(TypeError):
        ob.resolve_profile("not a document", BASE, resolver, TIMESTAMP)  # type: ignore[arg-type]
    assert resolver.requests == []


# --- PSL-003: the timestamp ---------------------------------------------------


def test_psl_003_timestamp_is_the_last_modified_of_the_result() -> None:
    """PSL-003: a valid timestamp becomes `last-modified`."""
    result = resolve(profile(include_all()), recorder(c=CATALOG))
    assert result["metadata"]["last-modified"] == TIMESTAMP


def test_psl_003_a_datetime_object_raises_type_error() -> None:
    """PSL-003: a timestamp that is not a str raises TypeError."""
    stamp = datetime(2026, 1, 2, tzinfo=UTC)
    with pytest.raises(TypeError):
        ob.resolve_profile(
            _parsed(profile(include_all())),
            BASE,
            recorder(c=CATALOG),
            stamp,  # type: ignore[arg-type]
        )


def test_psl_003_a_timestamp_without_a_timezone_is_a_resolution_error() -> None:
    """PSL-003: a timestamp that is not a date-time with a timezone fails PRR-002."""
    with pytest.raises(ob.OscalResolutionError) as caught:
        resolve(
            profile(include_all()), recorder(c=CATALOG), timestamp="2026-01-02T00:00:00"
        )
    assert caught.value.__cause__ is not None


# --- PSL-004: the result ------------------------------------------------------


def test_psl_004_result_is_a_catalog_with_a_uuid_that_serializes() -> None:
    """PSL-004: the result is a Catalog, and a CatalogDocument can hold it."""
    result = resolve_model(profile(include_all()), recorder(c=CATALOG))
    assert isinstance(result, ob.Catalog)
    assert result.uuid
    text = ob.serialize_oscal(ob.CatalogDocument(catalog=result))
    assert ob.parse_catalog(text).catalog.uuid == result.uuid


# --- PSL-005: no input changes ------------------------------------------------


def test_psl_005_the_profile_is_the_same_after_the_call() -> None:
    """PSL-005: a call changes neither the profile nor the documents of the resolver."""
    document = _parsed(
        profile(
            include_all(),
            modify={"alters": [{"control-id": "ac-1", "removes": [{"by-id": "x"}]}]},
        )
    )
    before = ob.serialize_oscal(document)
    ob.resolve_profile(document, BASE, recorder(c=CATALOG), TIMESTAMP)
    assert ob.serialize_oscal(document) == before


def test_psl_005_a_change_of_the_result_does_not_reach_the_next_result() -> None:
    """PSL-005: two results share no mutable object."""
    document = _parsed(profile(include_all()))
    resolver = recorder(c=CATALOG)
    first = ob.resolve_profile(document, BASE, resolver, TIMESTAMP)
    first.controls[0].title = "changed"
    second = ob.resolve_profile(document, BASE, resolver, TIMESTAMP)
    assert second.controls[0].title == "AC-1"


# --- PSL-006: the error classes -----------------------------------------------


def test_psl_006_circular_import_is_a_resolution_error() -> None:
    """PSL-006: profile A imports B and B imports A."""
    resolver = recorder(
        b=profile(include_all("https://example.org/a.json"), profile_uuid=UUID_B),
        a=profile(include_all("https://example.org/b.json")),
    )
    with pytest.raises(ob.OscalResolutionError):
        resolve(
            profile(include_all("https://example.org/b.json")), resolver, base_uri=None
        )


def test_psl_006_relative_base_uri_is_a_reference_error_without_a_call() -> None:
    """PSL-006: a relative base URI is rejected before the resolver runs."""
    resolver = recorder(c=CATALOG)
    with pytest.raises(ob.OscalReferenceError):
        resolve(profile(include_all()), resolver, base_uri="p/profile.json")
    assert resolver.requests == []


def test_psl_006_missing_target_and_failing_resolver() -> None:
    """PSL-006: FileNotFoundError and OscalReadError come from the import reader."""
    with pytest.raises(FileNotFoundError):
        resolve(profile(include_all()), recorder())

    def failing(uri: str) -> tuple[bytes, str]:
        raise RuntimeError(uri)

    with pytest.raises(ob.OscalReadError) as caught:
        ob.resolve_profile(_parsed(profile(include_all())), BASE, failing, TIMESTAMP)
    assert isinstance(caught.value.__cause__, RuntimeError)


def test_psl_006_a_target_that_is_not_a_catalog_or_a_profile() -> None:
    """PSL-006: the import reader reports the target type (REF-004)."""
    other = {
        "component-definition": {
            "uuid": PROFILE_UUID,
            "metadata": catalog()["catalog"]["metadata"],
        }
    }
    with pytest.raises(ob.OscalDocumentTypeMismatchError):
        resolve(profile(include_all()), recorder(c=other))


def test_an_imported_catalog_with_a_5000_digit_major_is_a_resolution_error() -> None:
    """An imported major number over Python's int limit gives no ValueError."""
    declared = "1" * 5000 + ".0.0"
    resolver = recorder(c=catalog(oscal_version=declared))
    with pytest.raises(ob.OscalResolutionError):
        resolve(profile(include_all()), resolver)


def test_psl_006_05_and_ert_006_05_a_schema_fault_of_another_major() -> None:
    """PSL-006.05 and ERT-006.05: the import gets a resolution error alone."""
    imported = catalog(oscal_version="2.0.0", unknown_member=True)
    with pytest.raises(ob.OscalResolutionError) as info:
        resolve(profile(include_all()), recorder(c=imported))

    error = info.value
    assert not isinstance(error, ob.OscalParseError)
    assert error.__cause__ is None
    assert error.__context__ is None
    assert getattr(error, "version", None) is None


@pytest.mark.spec("PRR-041.05")
def test_prr_041_05_a_limit_of_an_import_stays_a_parse_error() -> None:
    """PRR-041.05: a limit identifies the parse error, not the version rule."""
    nested: Any = 1
    for _ in range(250):
        nested = [nested]
    imported = catalog(oscal_version="2.0.0", unknown_member=nested)
    with pytest.raises(ob.OscalParseError) as info:
        resolve(profile(include_all()), recorder(c=imported))

    assert info.value.limit == "json_depth"
    assert info.value.version is None


def test_prr_041_same_major_schema_fault_stays_a_parse_error() -> None:
    """D7: only a version of another major becomes a resolution error."""
    imported = catalog(oscal_version="1.2.2", unknown_member=True)
    with pytest.raises(ob.OscalParseError) as info:
        resolve(profile(include_all()), recorder(c=imported))

    assert not isinstance(info.value, ob.OscalResolutionError)
    assert info.value.version == ob.OscalDeclaredVersion("1.2.2", "1.2.3")


def test_prr_041_a_duplicate_key_stays_a_parse_error() -> None:
    """PRR-041: a PRS-020 duplicate key is not converted."""
    imported = catalog(oscal_version="2.0.0")
    text = json.dumps(imported)
    uuid = imported["catalog"]["uuid"]
    needle = f'"uuid": "{uuid}",'
    text = text.replace(needle, f"{needle} {needle}", 1)
    resolver = recorder()
    resolver.table["https://example.org/c.json"] = text.encode()
    with pytest.raises(ob.OscalParseError) as info:
        resolve(profile(include_all()), resolver)

    assert not isinstance(info.value, ob.OscalResolutionError)
    assert info.value.version is None
    assert "same key" in str(info.value)


def test_prr_041_a_lone_surrogate_stays_a_parse_error() -> None:
    """PRR-041: a PRS-023 lone surrogate is not converted."""
    imported = catalog(oscal_version="2.0.0")
    imported["catalog"]["metadata"]["title"] = "\ud800"
    resolver = recorder()
    resolver.table["https://example.org/c.json"] = json.dumps(imported).encode()
    with pytest.raises(ob.OscalParseError) as info:
        resolve(profile(include_all()), resolver)

    assert not isinstance(info.value, ob.OscalResolutionError)
    assert info.value.version is None


# --- PRR-003, PRR-031, PRR-040, PRR-042: the chain ------------------------------


def test_prr_003_a_profile_import_resolves_the_target_profile_first() -> None:
    """PRR-003: profile A imports profile B, and B imports a catalog."""
    resolver = recorder(
        b=profile(
            include_all("https://example.org/q/c.json"),
            merge={"as-is": False},
            profile_uuid=UUID_B,
        ),
        c=CATALOG,
    )
    resolver.add("https://example.org/q/c.json", CATALOG)
    result = resolve(profile(include_all("https://example.org/b.json")), resolver)
    assert ids(result["controls"]) == ["ac-1"]
    assert resolver.requests == [
        "https://example.org/b.json",
        "https://example.org/q/c.json",
    ]


def test_prr_003_a_nested_profile_resolves_relative_hrefs_from_its_target_uri() -> None:
    """PRR-003: an imported profile resolves from the retrieval URI of its target."""
    resolver = recorder()
    resolver.add(
        "https://example.org/dir/b.json",
        profile(include_all("c.json"), profile_uuid=UUID_B),
    )
    resolver.add("https://example.org/dir/c.json", CATALOG)
    result = resolve(profile(include_all("https://example.org/dir/b.json")), resolver)
    assert ids(result["controls"]) == ["ac-1"]


def test_prr_031_one_catalog_in_two_imports_is_not_a_cycle() -> None:
    """PRR-031: a catalog target is not circular."""
    result = resolve(profile(include_all(), include_all()), recorder(c=CATALOG))
    assert ids(result["controls"]) == ["ac-1", "ac-1"]


def test_prr_031_a_finished_profile_leaves_the_chain() -> None:
    """PRR-031: the same profile twice in sequence is not a cycle."""
    b = profile(include_all("https://example.org/c.json"), profile_uuid=UUID_B)
    resolver = recorder(b=b, c=CATALOG)
    document = profile(
        include_all("https://example.org/b.json"),
        include_all("https://example.org/b.json"),
    )
    assert ids(resolve(document, resolver)["controls"]) == ["ac-1", "ac-1"]


def test_prr_042_a_profile_that_imports_itself_does_not_call_the_resolver() -> None:
    """PRR-042: the import URI is the base URI of the profile."""
    resolver = recorder()
    with pytest.raises(ob.OscalResolutionError):
        resolve(profile(include_all(BASE)), resolver)
    with pytest.raises(ob.OscalResolutionError):
        resolve(profile(include_all("profile.json#frag")), resolver)
    assert resolver.requests == []


def test_prr_042_two_profile_cycle_stops_at_the_tracked_uri() -> None:
    """PRR-004, PRR-042: B imports the URI of A, which A gave to read B."""
    resolver = recorder()
    resolver.add(
        "https://example.org/p/b.json",
        profile(include_all("https://example.org/p/a.json")),
    )
    document = profile(include_all("https://example.org/p/b.json"))
    with pytest.raises(ob.OscalResolutionError):
        resolve(document, resolver, base_uri="https://example.org/p/a.json")
    assert resolver.requests == ["https://example.org/p/b.json"]


def test_prr_042_an_rlink_to_the_base_uri_does_not_call_the_resolver() -> None:
    """PRR-042: a `#<uuid>` import through a resource whose rlink is the base URI."""
    resource_uuid = "00000000-0000-4000-8000-0000000000aa"
    document = profile(
        include_all(f"#{resource_uuid}"),
        **{
            "back-matter": {
                "resources": [{"uuid": resource_uuid, "rlinks": [{"href": BASE}]}]
            }
        },
    )
    resolver = recorder()
    with pytest.raises(ob.OscalResolutionError):
        resolve(document, resolver)
    assert resolver.requests == []


def test_prr_040_the_same_profile_from_another_uri_is_a_cycle() -> None:
    """PRR-040: the target has the uuid of a profile on the chain."""
    resolver = recorder(
        b=profile(include_all("https://example.org/other.json"), profile_uuid=UUID_B),
    )
    resolver.add(
        "https://example.org/other.json",
        profile(include_all(), profile_uuid=PROFILE_UUID),
    )
    with pytest.raises(ob.OscalResolutionError):
        resolve(profile(include_all("https://example.org/b.json")), resolver)
    assert resolver.requests == [
        "https://example.org/b.json",
        "https://example.org/other.json",
    ]


def test_prr_040_a_retrieval_uri_that_the_chain_holds_is_a_cycle() -> None:
    """PRR-040: the resolver reports a retrieval URI that is already tracked."""
    resolver = recorder()
    resolver.add(
        "https://example.org/b.json", profile(include_all("https://example.org/c.json"))
    )
    resolver.add(
        "https://example.org/c.json",
        profile(include_all(), profile_uuid="2" * 8 + "-2222-4222-8222-222222222222"),
    )
    resolver.retrieval["https://example.org/c.json"] = "https://example.org/b.json"
    with pytest.raises(ob.OscalResolutionError):
        resolve(profile(include_all("https://example.org/b.json")), resolver)


def _embedded(resource_uuid: str, inner: dict[str, Any]) -> dict[str, Any]:
    value = base64.b64encode(encode(inner)).decode()
    return {
        "uuid": resource_uuid,
        "base64": {"value": value, "media-type": "application/json"},
    }


def test_prr_040_an_embedded_profile_with_a_new_uuid_is_not_a_cycle() -> None:
    """PRR-040: a `base64` target has no retrieval URI to compare."""
    resource_uuid = "00000000-0000-4000-8000-0000000000bb"
    inner = profile(
        include_all("https://example.org/c.json"),
        profile_uuid="3" * 8 + "-3333-4333-8333-333333333333",
    )
    document = profile(
        include_all(f"#{resource_uuid}"),
        **{"back-matter": {"resources": [_embedded(resource_uuid, inner)]}},
    )
    resolver = recorder(c=CATALOG)
    result = resolve(document, resolver)
    assert ids(result["controls"]) == ["ac-1"]
    assert resolver.requests == ["https://example.org/c.json"]


def test_prr_040_an_embedded_profile_with_the_uuid_of_the_chain_is_a_cycle() -> None:
    """PRR-040: the uuid check also covers an embedded profile."""
    resource_uuid = "00000000-0000-4000-8000-0000000000cc"
    inner = profile(
        include_all("https://example.org/c.json"), profile_uuid=PROFILE_UUID
    )
    document = profile(
        include_all(f"#{resource_uuid}"),
        **{"back-matter": {"resources": [_embedded(resource_uuid, inner)]}},
    )
    with pytest.raises(ob.OscalResolutionError):
        resolve(document, recorder(c=CATALOG))


# --- Constraints and depth ------------------------------------------------------


def test_a_target_that_fails_the_constraint_manifest_still_resolves() -> None:
    """PRR-002: a target is read against the schema only, and not the manifest."""
    with pytest.raises(ob.OscalParseError):
        ob.parse_oscal(json.dumps(BARE))
    assert ids(resolve(profile(include_all()), recorder(c=BARE))["controls"]) == [
        "ac-1"
    ]


def test_a_yaml_target_that_fails_the_constraint_manifest_still_resolves() -> None:
    """PRR-002: the schema-only read also applies to a YAML target."""
    pytest.importorskip("yaml")
    resolver = recorder()
    uuid = BARE["catalog"]["uuid"]
    lines = [
        "catalog:",
        f"  uuid: {uuid}",
        "  metadata:",
        "    title: t",
        "    last-modified: '2024-01-02T03:04:05Z'",
        "    version: '1'",
        "    oscal-version: 1.2.3",
        "  controls:",
        "  - id: ac-1",
        "    title: AC-1",
    ]
    resolver.table["https://example.org/c.json"] = "\n".join(lines).encode()
    assert ids(resolve(profile(include_all()), resolver)["controls"]) == ["ac-1"]


def test_a_catalog_nested_as_deep_as_the_parser_accepts_resolves() -> None:
    """The recursion of each phase covers the depth that the parser accepts."""
    depth = 90
    nested: dict[str, Any] = control("c-0")
    for level in range(1, depth):
        nested = control(f"c-{level}", nested)
    source = catalog(controls=[nested])
    result = resolve_model(profile(include_all()), recorder(c=source))
    assert result.controls is not None
    assert len(result.controls) == 1
