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

"""Tests for import, back-matter link, and document link resolution."""

from __future__ import annotations

import base64
import hashlib
import json
import sys
from typing import TYPE_CHECKING, NamedTuple

import pytest
from support.corpus_resolver import Resolved, build_resolver
from support.spec_artifact import (
    OSCAL_RELEASE,
    corpus_root,
    ensure_spec_artifact,
    schema_path,
)

import oscal_bindings as ob
from oscal_bindings.v1 import models
from oscal_bindings.v1._constraints import index_has_key_locations
from oscal_bindings.v1.reference_resolution import (
    _candidate,
    _decode_base64,
    _document_wrapper,
    _json_value,
    _media_kind,
    _ResolutionContext,
    _resolve_import_owner,
    _resolve_uri,
)

if TYPE_CHECKING:
    from pathlib import Path

ROOT = corpus_root()
VALID = ROOT / "documents" / "valid"
RESOLUTION = ROOT / "documents" / "resolution"

UUID = "f47ac10b-58cc-4372-a567-0e02b2c3d479"
RESOURCE_UUID = "00000000-0000-4000-8000-000000000001"
OTHER_UUID = "00000000-0000-4000-8000-000000000002"


def _metadata(title: str) -> dict[str, str]:
    return {
        "title": title,
        "last-modified": "2026-01-01T00:00:00Z",
        "version": "1.0",
        "oscal-version": "1.2.3",
    }


def _catalog_bytes() -> bytes:
    return json.dumps(
        {"catalog": {"uuid": UUID, "metadata": _metadata("Catalog")}}
    ).encode()


def _profile_text(*hrefs: str, resources: list[dict] | None = None) -> str:
    imports = [{"href": href, "include-all": {}} for href in hrefs]
    if not imports:
        imports = [{"href": "https://example.com/catalog.json", "include-all": {}}]
    profile: dict[str, object] = {
        "uuid": UUID,
        "metadata": _metadata("Profile"),
        "imports": imports,
    }
    if resources is not None:
        profile["back-matter"] = {"resources": resources}
    return json.dumps({"profile": profile})


def _resource(
    uuid: str = RESOURCE_UUID,
    *,
    rlinks: list[dict] | None = None,
    base64_value: str | None = None,
    base64_media_type: str | None = None,
) -> dict:
    resource: dict[str, object] = {"uuid": uuid}
    if rlinks is not None:
        resource["rlinks"] = rlinks
    if base64_value is not None:
        base64_value_obj: dict[str, str] = {"value": base64_value}
        if base64_media_type is not None:
            base64_value_obj["media-type"] = base64_media_type
        resource["base64"] = base64_value_obj
    return resource


def _profile_with_resource(resource: dict, href: str = f"#{RESOURCE_UUID}") -> str:
    return _profile_text(href, resources=[resource])


def _capture(
    content: bytes | None = None,
    retrieval_uri: str | None = None,
    error: Exception | None = None,
):
    calls: list[str] = []

    def resolver(uri: str) -> tuple[bytes, str]:
        calls.append(uri)
        if error is not None:
            raise error
        return content if content is not None else _catalog_bytes(), (
            retrieval_uri if retrieval_uri is not None else uri
        )

    return calls, resolver


def _case(case_id: str) -> dict:
    cases = json.loads((ROOT / "cases.json").read_text("utf-8"))["cases"]
    return next(case for case in cases if case["id"] == case_id)


_CATEGORY_ERRORS = {
    "reference-error": ob.OscalReferenceError,
    "integrity-error": ob.OscalIntegrityError,
    "read-error": ob.OscalReadError,
    "not-found": FileNotFoundError,
    "document-type-mismatch": ob.OscalDocumentTypeMismatchError,
    "parse-error": ob.OscalParseError,
    "access-error": ob.OscalAccessError,
}


def _run_corpus_case(case_id: str) -> object:
    """Run one reference case, or assert its expected error category."""
    case = _case(case_id)
    document = ob.parse_oscal((ROOT / case["input"]).read_text("utf-8"))
    if case["operation"] == "resolve-link":

        def run() -> object:
            return ob.resolve_link(document, case["reference"])

        requests: list[str] = []
    else:
        resolver = build_resolver(case["resolver"], ROOT)
        operation = (
            ob.resolve_import
            if case["operation"] == "resolve-import"
            else ob.resolve_document_link
        )

        def run() -> object:
            return operation(
                document, case["reference"], case.get("base-uri"), resolver
            )

        requests = resolver.requests
    if "expected-category" in case:
        with pytest.raises(_CATEGORY_ERRORS[case["expected-category"]]):
            run()
        assert requests == (case.get("expected-requests") or [])
        return None
    result = run()
    assert requests == (case.get("expected-requests") or [])
    if isinstance(result, tuple):
        target, base_uri = result
        assert isinstance(target, ob.OscalDocument)
        assert base_uri == case.get("expected-base-uri")
    return result


# --- URI and base URI handling -------------------------------------------------


@pytest.mark.parametrize(
    ("href", "base_uri", "expected"),
    [
        (
            "https://example.org/c/catalog.json",
            None,
            "https://example.org/c/catalog.json",
        ),
        (
            "../profiles/moderate.json",
            "https://example.org/a/b/ssp.json",
            "https://example.org/a/profiles/moderate.json",
        ),
        (
            "catalog.json#part-1",
            "https://example.org/p/profile.json",
            "https://example.org/p/catalog.json",
        ),
        (
            "https://example.org/a/../c/catalog.json",
            None,
            "https://example.org/c/catalog.json",
        ),
        (
            "https://EXAMPLE.org/c/catalog.json",
            None,
            "https://EXAMPLE.org/c/catalog.json",
        ),
        (
            "../../../catalog.json",
            "https://example.org/b/c/profile.json",
            "https://example.org/catalog.json",
        ),
        (
            "http:catalog.json",
            "http://example.org/b/c/profile.json",
            "http:catalog.json",
        ),
        ("//EXAMPLE.org/x", "https://example.org/a/b", "https://EXAMPLE.org/x"),
        (
            "?version=1",
            "https://example.org/p/profile.json?old",
            "https://example.org/p/profile.json?version=1",
        ),
        (
            "",
            "https://example.org/p/profile.json?old#frag",
            "https://example.org/p/profile.json?old",
        ),
    ],
)
def test_uri_resolution_keeps_rfc3986_components(
    href: str, base_uri: str | None, expected: str
) -> None:
    assert _resolve_uri(href, base_uri) == expected


def test_base_uri_with_fragment_is_ignored() -> None:
    document = ob.parse_oscal(_profile_text("catalog.json"))
    calls, resolver = _capture()
    _, target_base = ob.resolve_import(
        document,
        "$['profile']['imports'][0]['href']",
        "https://example.org/p/profile.json#top",
        resolver,
    )
    assert calls == ["https://example.org/p/catalog.json"]
    assert target_base == "https://example.org/p/catalog.json"


def test_relative_base_uri_is_a_reference_error_before_a_call() -> None:
    document = ob.parse_oscal(_profile_text("catalog.json"))
    calls, resolver = _capture()
    with pytest.raises(ob.OscalReferenceError):
        ob.resolve_import(
            document,
            "$['profile']['imports'][0]['href']",
            "p/profile.json",
            resolver,
        )
    assert calls == []


def test_relative_base_uri_fails_before_an_absolute_href() -> None:
    document = ob.parse_oscal(_profile_text("https://example.org/catalog.json"))
    calls, resolver = _capture()
    with pytest.raises(ob.OscalReferenceError):
        ob.resolve_import(
            document,
            "$['profile']['imports'][0]['href']",
            "p/profile.json",
            resolver,
        )
    assert calls == []


def test_relative_href_without_a_base_uri_is_a_reference_error() -> None:
    document = ob.parse_oscal(_profile_text("catalog.json"))
    calls, resolver = _capture()
    with pytest.raises(ob.OscalReferenceError):
        ob.resolve_import(
            document, "$['profile']['imports'][0]['href']", None, resolver
        )
    assert calls == []


def test_one_character_scheme_is_a_valid_base_uri() -> None:
    document = ob.parse_oscal(_profile_text("x:catalog"))
    calls, resolver = _capture()
    _, target_base = ob.resolve_import(
        document, "$['profile']['imports'][0]['href']", "a:b", resolver
    )
    assert calls == ["x:catalog"]
    assert target_base == "x:catalog"


# --- Document arguments and locations -----------------------------------------


def test_document_argument_accepts_oscal_document() -> None:
    document = ob.parse_oscal(_profile_text("https://example.org/catalog.json"))
    _, resolver = _capture()
    target, _ = ob.resolve_import(
        document, "$['profile']['imports'][0]['href']", None, resolver
    )
    assert isinstance(target.root, models.CatalogDocument)


def test_document_argument_accepts_typed_wrapper() -> None:
    document = ob.parse_profile(_profile_text("https://example.org/catalog.json"))
    _, resolver = _capture()
    target, _ = ob.resolve_import(
        document, "$['profile']['imports'][0]['href']", None, resolver
    )
    assert isinstance(target.root, models.CatalogDocument)


def test_document_argument_rejects_a_string() -> None:
    _, resolver = _capture()
    with pytest.raises(TypeError):
        ob.resolve_import(
            "profile", "$['profile']['imports'][0]['href']", None, resolver
        )
    with pytest.raises(TypeError):
        ob.resolve_link("profile", "$['profile']['links'][0]")


@pytest.mark.parametrize(
    "filename",
    [
        "catalog.json",
        "profile.json",
        "component-definition.json",
        "system-security-plan.json",
        "assessment-plan.json",
        "assessment-results.json",
        "plan-of-action-and-milestones.json",
        "mapping-collection.json",
    ],
)
def test_document_argument_accepts_each_typed_wrapper(filename: str) -> None:
    path = VALID / filename
    if not path.is_file():
        pytest.skip(f"the pinned corpus has no {filename}")
    wrapper = ob.parse_oscal(path.read_text("utf-8")).root
    assert _document_wrapper(wrapper) is wrapper


def test_import_location_rejects_invalid_and_wrong_shapes() -> None:
    document = ob.parse_oscal(_profile_text("https://example.org/catalog.json"))
    _, resolver = _capture()
    with pytest.raises(ob.OscalReferenceError):
        ob.resolve_import(document, "not a path", None, resolver)
    with pytest.raises(ob.OscalReferenceError):
        ob.resolve_import(
            document, "$['profile']['imports'][0]['include-all']", None, resolver
        )
    with pytest.raises(ob.OscalReferenceError):
        ob.resolve_import(document, "$['profile']['metadata']['title']", None, resolver)


def test_link_location_rejects_invalid_and_wrong_shapes() -> None:
    document = ob.parse_oscal((RESOLUTION / "catalog-with-resource.json").read_text())
    with pytest.raises(ob.OscalAccessError):
        ob.resolve_link(document, "not a path")
    with pytest.raises(ob.OscalAccessError):
        ob.resolve_link(document, "$['catalog']['controls'][0]['links'][0]['href']")


# --- Resolver callable and result ----------------------------------------------


def test_resolver_callable_gets_absolute_uri_without_fragment() -> None:
    document = ob.parse_oscal(_profile_text("https://example.org/c/catalog.json#part"))
    calls, resolver = _capture(retrieval_uri="https://example.org/v2/catalog.json")
    target, base_uri = ob.resolve_import(
        document, "$['profile']['imports'][0]['href']", None, resolver
    )
    assert calls == ["https://example.org/c/catalog.json"]
    assert isinstance(target.root, models.CatalogDocument)
    assert base_uri == "https://example.org/v2/catalog.json"


def test_resolver_result_can_be_a_named_tuple() -> None:
    document = ob.parse_oscal(_profile_text("https://example.org/catalog.json"))

    def resolver(uri: str) -> Resolved:
        return Resolved(_catalog_bytes(), uri)

    target, _ = ob.resolve_import(
        document, "$['profile']['imports'][0]['href']", None, resolver
    )
    assert isinstance(target.root, models.CatalogDocument)


class _Pair(NamedTuple):
    content: bytes
    retrieval_uri: str


def test_resolver_result_can_be_any_named_tuple() -> None:
    document = ob.parse_oscal(_profile_text("https://example.org/catalog.json"))

    def resolver(uri: str) -> _Pair:
        return _Pair(_catalog_bytes(), uri)

    target, _ = ob.resolve_import(
        document, "$['profile']['imports'][0]['href']", None, resolver
    )
    assert isinstance(target.root, models.CatalogDocument)


def test_resolver_not_found_keeps_its_category() -> None:
    document = ob.parse_oscal(_profile_text("https://example.org/catalog.json"))
    error = FileNotFoundError("missing")
    _, resolver = _capture(error=error)
    with pytest.raises(FileNotFoundError) as raised:
        ob.resolve_import(
            document, "$['profile']['imports'][0]['href']", None, resolver
        )
    assert raised.value is error


def test_resolver_read_error_keeps_its_category() -> None:
    document = ob.parse_oscal(_profile_text("https://example.org/catalog.json"))
    error = ob.OscalReadError("read")
    _, resolver = _capture(error=error)
    with pytest.raises(ob.OscalReadError) as raised:
        ob.resolve_import(
            document, "$['profile']['imports'][0]['href']", None, resolver
        )
    assert raised.value is error


def test_unknown_resolver_error_is_chained_from_the_original() -> None:
    document = ob.parse_oscal(_profile_text("https://example.org/catalog.json"))
    error = RuntimeError("boom")
    _, resolver = _capture(error=error)
    with pytest.raises(ob.OscalReadError) as raised:
        ob.resolve_import(
            document, "$['profile']['imports'][0]['href']", None, resolver
        )
    assert raised.value.__cause__ is error


@pytest.mark.parametrize(
    "result",
    [
        None,
        (b"{}",),
        ("not bytes", "https://example.org/catalog.json"),
        (b"{}", "https://example.org/catalog.json", "extra"),
    ],
)
def test_malformed_resolver_result_is_a_read_error(result: object) -> None:
    document = ob.parse_oscal(_profile_text("https://example.org/catalog.json"))
    with pytest.raises(ob.OscalReadError) as raised:
        ob.resolve_import(
            document,
            "$['profile']['imports'][0]['href']",
            None,
            lambda _uri: result,
        )
    assert isinstance(raised.value.__cause__, TypeError)


def test_relative_retrieval_uri_is_a_read_error() -> None:
    document = ob.parse_oscal(_profile_text("https://example.org/catalog.json"))
    _, resolver = _capture(retrieval_uri="catalog.json")
    with pytest.raises(ob.OscalReadError):
        ob.resolve_import(
            document, "$['profile']['imports'][0]['href']", None, resolver
        )


def test_base64_without_a_base_uri_returns_none() -> None:
    encoded = base64.b64encode(_catalog_bytes()).decode()
    document = ob.parse_oscal(
        _profile_with_resource(_resource(base64_value=encoded), f"#{RESOURCE_UUID}")
    )
    target, base_uri = ob.resolve_import(
        document, "$['profile']['imports'][0]['href']", None, lambda _uri: None
    )
    assert isinstance(target.root, models.CatalogDocument)
    assert base_uri is None


def test_base64_with_a_base_uri_keeps_the_source_base() -> None:
    encoded = base64.b64encode(_catalog_bytes()).decode()
    document = ob.parse_oscal(
        _profile_with_resource(_resource(base64_value=encoded), f"#{RESOURCE_UUID}")
    )
    _, base_uri = ob.resolve_import(
        document,
        "$['profile']['imports'][0]['href']",
        "https://example.org/p/profile.json",
        lambda _uri: None,
    )
    assert base_uri == "https://example.org/p/profile.json"


@pytest.mark.parametrize(
    "prefix", [b" \t\r\n", b"\xef\xbb\xbf", b"\xef\xbb\xbf \t\r\n"]
)
def test_json_after_whitespace_and_a_bom(prefix: bytes) -> None:
    document = ob.parse_oscal(_profile_text("https://example.org/catalog.json"))
    _, json_resolver = _capture(content=prefix + _catalog_bytes())
    target, _ = ob.resolve_import(
        document, "$['profile']['imports'][0]['href']", None, json_resolver
    )
    assert isinstance(target.root, models.CatalogDocument)


@pytest.mark.spec("REF-009.05")
@pytest.mark.parametrize("operation", ["import", "document-link"])
def test_json_bytes_with_a_bom_never_take_the_yaml_path(
    monkeypatch: pytest.MonkeyPatch,
    operation: str,
) -> None:
    """JSON bytes after a byte order mark go to the JSON parse (REF-009.05)."""
    if operation == "import":
        document = ob.parse_oscal(_profile_text("https://example.org/catalog.json"))
        reference = "$['profile']['imports'][0]['href']"
        content = b"\xef\xbb\xbf" + _catalog_bytes()
        resolve = ob.resolve_import
        expected_type = models.CatalogDocument
    else:
        document = ob.parse_oscal(
            (RESOLUTION / "ssp-leveraged-links.json").read_bytes()
        )
        reference = (
            "$['system-security-plan']['system-implementation']"
            "['leveraged-authorizations'][0]['links'][0]"
        )
        content = b"\xef\xbb\xbf" + (VALID / "system-security-plan.json").read_bytes()
        resolve = ob.resolve_document_link
        expected_type = models.SystemSecurityPlanDocument
    _, json_resolver = _capture(content=content)

    def fail(*_args: object, **_kwargs: object) -> None:
        msg = "the JSON bytes reached the YAML parser"
        raise AssertionError(msg)

    monkeypatch.setattr("oscal_bindings.v1.extensions.yaml_io._parse_oscal_yaml", fail)
    target, _ = resolve(document, reference, None, json_resolver)
    assert isinstance(target.root, expected_type)


def test_yaml_target_after_a_bom() -> None:
    document = ob.parse_oscal(_profile_text("https://example.org/catalog.json"))
    _, yaml_resolver = _capture(
        content=(
            b"\xef\xbb\xbf"
            b"catalog:\n"
            b"  uuid: f47ac10b-58cc-4372-a567-0e02b2c3d479\n"
            b"  metadata:\n"
            b"    title: Catalog\n"
            b"    last-modified: 2026-01-01T00:00:00Z\n"
            b"    version: '1.0'\n"
            b"    oscal-version: 1.2.3\n"
        )
    )
    yaml_target, _ = ob.resolve_import(
        document, "$['profile']['imports'][0]['href']", None, yaml_resolver
    )
    assert isinstance(yaml_target.root, models.CatalogDocument)


def test_yaml_target_without_the_extra_keeps_import_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "yaml", None)
    document = ob.parse_oscal(_profile_text("https://example.org/catalog.json"))
    _, yaml_resolver = _capture(content=b"catalog: {}\n")
    with pytest.raises(ImportError, match=r"oscal-bindings\[yaml\]"):
        ob.resolve_import(
            document, "$['profile']['imports'][0]['href']", None, yaml_resolver
        )


# --- Media types, candidates, base64, and hashes -------------------------------


@pytest.mark.parametrize(
    ("media_type", "expected"),
    [
        (None, "none"),
        ("application/json", "json"),
        ("Application/JSON; charset=utf-8", "json"),
        ("application/oscal.catalog+json", "json"),
        ("application/yaml", "yaml"),
        ("application/oscal.catalog+yaml", "yaml"),
        ("application/xml", "other"),
    ],
)
def test_media_type_classification(media_type: str | None, expected: str) -> None:
    assert _media_kind(media_type) == expected


def test_candidate_order_prefers_json_then_yaml_then_base64() -> None:
    resource = models.BackMatterResource.model_validate(
        {
            "uuid": RESOURCE_UUID,
            "rlinks": [
                {
                    "href": "https://example.org/first.xml",
                    "media-type": "application/xml",
                },
                {
                    "href": "https://example.org/second.yaml",
                    "media-type": "application/yaml",
                },
                {
                    "href": "https://example.org/third.json",
                    "media-type": "application/json",
                },
            ],
            "base64": {"value": "QQ=="},
        }
    )
    selected = _candidate(resource)
    assert selected is not None
    assert selected.rlink is resource.rlinks[2]


def test_candidate_uses_yaml_before_base64_when_yaml_is_offered(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resource = models.BackMatterResource.model_validate(
        {
            "uuid": RESOURCE_UUID,
            "rlinks": [
                {
                    "href": "https://example.org/catalog.yaml",
                    "media-type": "application/yaml",
                }
            ],
            "base64": {"value": "QQ=="},
        }
    )
    monkeypatch.setattr("oscal_bindings.v1.reference_resolution._OFFERS_YAML", True)
    assert _candidate(resource).rlink is resource.rlinks[0]
    monkeypatch.setattr("oscal_bindings.v1.reference_resolution._OFFERS_YAML", False)
    assert _candidate(resource).base64 is resource.base64


def test_candidate_with_no_supported_media_is_none() -> None:
    resource = models.BackMatterResource.model_validate(
        {
            "uuid": RESOURCE_UUID,
            "rlinks": [
                {
                    "href": "https://example.org/catalog.zip",
                    "media-type": "application/zip",
                }
            ],
        }
    )
    assert _candidate(resource) is None


def test_no_candidate_is_a_reference_error_without_a_resolver_call() -> None:
    resource = _resource(
        rlinks=[
            {
                "href": "https://example.org/catalog.zip",
                "media-type": "application/oscal.catalog+zip",
            }
        ]
    )
    document = ob.parse_oscal(_profile_with_resource(resource))
    calls, resolver = _capture()
    with pytest.raises(ob.OscalReferenceError):
        ob.resolve_import(
            document, "$['profile']['imports'][0]['href']", None, resolver
        )
    assert calls == []


def test_only_the_first_candidate_is_read() -> None:
    resource = _resource(
        rlinks=[
            {"href": "https://example.org/one.json"},
            {"href": "https://example.org/two.json"},
        ]
    )
    document = ob.parse_oscal(_profile_with_resource(resource))
    calls, resolver = _capture(error=FileNotFoundError("missing"))
    with pytest.raises(FileNotFoundError):
        ob.resolve_import(
            document,
            "$['profile']['imports'][0]['href']",
            "https://example.org/p/profile.json",
            resolver,
        )
    assert calls == ["https://example.org/one.json"]


@pytest.mark.parametrize("value", ["QQ", "QR==", "Q===", "not base64"])
def test_base64_requires_rfc4648_padding_and_zero_pad_bits(value: str) -> None:
    with pytest.raises(ob.OscalReferenceError):
        _decode_base64(value)


def test_base64_decodes_canonical_value() -> None:
    assert _decode_base64("QQ==") == b"A"


@pytest.mark.parametrize(
    ("algorithm", "hashlib_name"),
    [
        ("SHA-224", "sha224"),
        ("SHA-256", "sha256"),
        ("SHA-384", "sha384"),
        ("SHA-512", "sha512"),
        ("SHA3-224", "sha3_224"),
        ("SHA3-256", "sha3_256"),
        ("SHA3-384", "sha3_384"),
        ("SHA3-512", "sha3_512"),
    ],
)
def test_each_supported_hash_algorithm_accepts_uppercase(
    algorithm: str, hashlib_name: str
) -> None:
    content = _catalog_bytes()
    digest = hashlib.new(hashlib_name, content).hexdigest().upper()
    rlink = models.BackMatterResourceRlink.model_validate(
        {
            "href": "https://example.org/catalog.json",
            "hashes": [{"algorithm": algorithm, "value": digest}],
        }
    )
    from oscal_bindings.v1.reference_resolution import _check_hashes

    _check_hashes(rlink, content)


def test_hash_mismatch_is_an_integrity_error() -> None:
    from oscal_bindings.v1.reference_resolution import _check_hashes

    rlink = models.BackMatterResourceRlink.model_validate(
        {
            "href": "https://example.org/catalog.json",
            "hashes": [{"algorithm": "SHA-256", "value": "00"}],
        }
    )
    with pytest.raises(ob.OscalIntegrityError):
        _check_hashes(rlink, _catalog_bytes())


def test_unknown_hash_algorithm_is_skipped() -> None:
    from oscal_bindings.v1.reference_resolution import _check_hashes

    rlink = models.BackMatterResourceRlink.model_validate(
        {
            "href": "https://example.org/catalog.json",
            "hashes": [{"algorithm": "MD5", "value": "00"}],
        }
    )
    _check_hashes(rlink, _catalog_bytes())


# --- Resource lookup and earlier imports ---------------------------------------


def test_current_document_resource_uses_exact_uuid() -> None:
    resource = _resource(base64_value=base64.b64encode(_catalog_bytes()).decode())
    document = ob.parse_oscal(_profile_with_resource(resource))
    target, _ = ob.resolve_import(
        document, "$['profile']['imports'][0]['href']", None, lambda _uri: None
    )
    assert isinstance(target.root, models.CatalogDocument)


@pytest.mark.parametrize(
    ("case_id", "expected_requests"),
    [
        (
            "resolve-import/component-definition-fragment-in-earlier-import",
            ["https://example.org/d/first.json", "https://example.org/d/second.json"],
        ),
        (
            "resolve-import/component-definition-search-stops-at-first-match",
            ["https://example.org/d/first.json", "https://example.org/d/second.json"],
        ),
        (
            "resolve-import/component-definition-earlier-import-resolves-once",
            [
                "https://example.org/d/first.json",
                "https://example.org/d/second.json",
                "https://example.org/d/third.json",
            ],
        ),
    ],
)
def test_component_import_search(case_id: str, expected_requests: list[str]) -> None:
    assert _case(case_id)["expected-requests"] == expected_requests
    result = _run_corpus_case(case_id)
    assert isinstance(result, tuple)


def test_component_import_search_propagates_earlier_error() -> None:
    _run_corpus_case("resolve-import/component-definition-earlier-import-fails")


def test_fragment_uuid_comparison_is_case_sensitive() -> None:
    _run_corpus_case("resolve-import/fragment-uuid-case")


def test_fragment_without_resource_is_not_found_without_a_resolver_call() -> None:
    _run_corpus_case("resolve-import/fragment-no-resource")


def test_profile_import_does_not_search_another_import() -> None:
    _run_corpus_case("resolve-import/fragment-in-another-import")


# --- Manifest selection and resolve_link ---------------------------------------


def _wrapper(path: Path):
    return ob.parse_oscal(path.read_text("utf-8")).root


def test_manifest_helper_selects_reference_pia_diagram_and_leveraged_links() -> None:
    catalog = _wrapper(RESOLUTION / "catalog-with-resource.json")
    assert ("catalog", "controls", 0, "links", 0) in index_has_key_locations(
        _json_value(catalog), "index-back-matter-resource"
    )

    ssp = _wrapper(RESOLUTION / "ssp-links.json")
    selected = index_has_key_locations(_json_value(ssp), "index-back-matter-resource")
    diagram = (
        "system-security-plan",
        "system-characteristics",
        "authorization-boundary",
        "diagrams",
        0,
        "links",
        0,
    )
    component = (
        "system-security-plan",
        "system-implementation",
        "components",
        0,
        "links",
        0,
    )
    assert diagram in selected
    assert component not in selected

    leveraged = _wrapper(RESOLUTION / "ssp-leveraged-links.json")
    assert (
        "system-security-plan",
        "system-implementation",
        "leveraged-authorizations",
        0,
        "links",
        1,
    ) in index_has_key_locations(_json_value(leveraged), "index-back-matter-resource")

    pia_path = (
        ROOT / "documents/invalid/constraints/"
        "oscal-system-information-index-back-matter-resource-pia-link-rel.json"
    )
    pia_document = json.loads(pia_path.read_text("utf-8"))
    assert (
        "system-security-plan",
        "system-characteristics",
        "system-information",
        "links",
        0,
    ) in index_has_key_locations(pia_document, "index-back-matter-resource")


def test_resolve_link_returns_reference_and_diagram_resources() -> None:
    catalog = _wrapper(RESOLUTION / "catalog-with-resource.json")
    resource = ob.resolve_link(catalog, "$['catalog']['controls'][0]['links'][0]")
    assert resource.uuid == "00000000-0000-4000-8000-000000000012"

    ssp = _wrapper(RESOLUTION / "ssp-links.json")
    resource = ob.resolve_link(
        ssp,
        "$['system-security-plan']['system-characteristics']["
        "'authorization-boundary']['diagrams'][0]['links'][0]",
    )
    assert resource.uuid == "00000000-0000-4000-8000-000000000041"


def test_resolve_link_rejects_unselected_and_external_links() -> None:
    catalog = _wrapper(RESOLUTION / "catalog-with-resource.json")
    with pytest.raises(ob.OscalAccessError):
        ob.resolve_link(catalog, "$['catalog']['controls'][0]['links'][1]")

    ssp = _wrapper(RESOLUTION / "ssp-links.json")
    with pytest.raises(ob.OscalAccessError):
        ob.resolve_link(
            ssp,
            "$['system-security-plan']['system-implementation']["
            "'components'][0]['links'][0]",
        )


@pytest.mark.spec("REF-011.02")
def test_resolve_link_missing_resource_is_not_found() -> None:
    document = ob.parse_oscal((RESOLUTION / "catalog-with-resource.json").read_text())
    link = document.root.catalog.controls[0].links[0]
    link.href = "#00000000-0000-4000-8000-0000000000ff"
    with pytest.raises(FileNotFoundError):
        ob.resolve_link(document, "$['catalog']['controls'][0]['links'][0]")


def test_resolve_link_returns_the_resource_model() -> None:
    document = ob.parse_oscal((RESOLUTION / "catalog-with-resource.json").read_text())
    resource = ob.resolve_link(document, "$['catalog']['controls'][0]['links'][0]")
    assert isinstance(resource, models.BackMatterResource)


# --- Document links ------------------------------------------------------------


@pytest.mark.parametrize(
    "case_id",
    [
        "resolve-document-link/absolute-href",
        "resolve-document-link/fragment-href",
        "resolve-document-link/leveraged-authorization-other-rel",
        "resolve-document-link/component-link",
        "resolve-document-link/base-uri-relative-other-rel",
    ],
)
def test_document_link_cases(case_id: str) -> None:
    _run_corpus_case(case_id)


# --- Import document types -----------------------------------------------------


def _document_with_href(filename: str, path: tuple[str | int, ...], href: str):
    value = json.loads((VALID / filename).read_text("utf-8"))
    target = value
    for segment in path[:-1]:
        target = target[segment]
    target[path[-1]] = href
    return ob.parse_oscal(json.dumps(value))


@pytest.mark.parametrize(
    ("filename", "path", "target_file", "expected_type"),
    [
        (
            "profile.json",
            ("profile", "imports", 0, "href"),
            "catalog.json",
            models.CatalogDocument,
        ),
        (
            "profile.json",
            ("profile", "imports", 0, "href"),
            "profile.json",
            models.ProfileDocument,
        ),
        (
            "system-security-plan.json",
            ("system-security-plan", "import-profile", "href"),
            "catalog.json",
            models.CatalogDocument,
        ),
        (
            "system-security-plan.json",
            ("system-security-plan", "import-profile", "href"),
            "profile.json",
            models.ProfileDocument,
        ),
        (
            "assessment-plan.json",
            ("assessment-plan", "import-ssp", "href"),
            "system-security-plan.json",
            models.SystemSecurityPlanDocument,
        ),
        (
            "plan-of-action-and-milestones.json",
            ("plan-of-action-and-milestones", "import-ssp", "href"),
            "system-security-plan.json",
            models.SystemSecurityPlanDocument,
        ),
        (
            "assessment-results.json",
            ("assessment-results", "import-ap", "href"),
            "assessment-plan.json",
            models.AssessmentPlanDocument,
        ),
    ],
)
def test_import_type_map_allows_each_type(
    filename: str,
    path: tuple[str | int, ...],
    target_file: str,
    expected_type: type[models.OscalBaseModel],
) -> None:
    document = _document_with_href(filename, path, "https://example.org/target.json")
    content = (VALID / target_file).read_bytes()
    _, resolver = _capture(content=content)
    reference = "$[" + "][".join(repr(segment) for segment in path) + "]"
    target, _ = ob.resolve_import(document, reference, None, resolver)
    assert isinstance(target.root, expected_type)


def test_import_type_mismatch_message_names_allowed_types() -> None:
    document = _document_with_href(
        "profile.json",
        ("profile", "imports", 0, "href"),
        "https://example.org/target.json",
    )
    _, resolver = _capture(content=(VALID / "system-security-plan.json").read_bytes())
    with pytest.raises(ob.OscalDocumentTypeMismatchError) as raised:
        ob.resolve_import(
            document, "$['profile']['imports'][0]['href']", None, resolver
        )
    assert "CatalogDocument" in str(raised.value)
    assert "ProfileDocument" in str(raised.value)
    assert raised.value.version == ob.OscalDeclaredVersion("1.2.2", "1.2.3")


def test_import_type_guard_matches_schema_href_descriptions() -> None:
    schema = json.loads(schema_path().read_text("utf-8"))["definitions"]
    import_definition = schema["oscal-complete-oscal-profile:import"]
    descriptions = [
        item["properties"]["href"]["description"] for item in import_definition["anyOf"]
    ]
    assert all("catalog or profile" in text for text in descriptions)
    assert (
        "profile or catalog"
        in schema["oscal-complete-oscal-ssp:import-profile"]["properties"]["href"][
            "description"
        ]
    )
    assert (
        "system security plan"
        in schema["oscal-complete-oscal-assessment-common:import-ssp"]["properties"][
            "href"
        ]["description"]
    )
    assert (
        "assessment plan"
        in schema["oscal-complete-oscal-ar:import-ap"]["properties"]["href"][
            "description"
        ]
    )
    component_href = schema[
        "oscal-complete-oscal-component-definition:import-component-definition"
    ]["properties"]["href"]["description"]
    assert "catalog" not in component_href.lower()


def test_document_link_type_guard_matches_ssp_metaschema_doc_call() -> None:
    metaschema = (
        ensure_spec_artifact()
        / "metaschema"
        / OSCAL_RELEASE
        / "oscal_ssp_metaschema_RESOLVED.xml"
    ).read_text("utf-8")
    assert (
        "doc(system-implementation/leveraged-authorization/"
        "link[@rel='system-security-plan']/@href)/system-security-plan"
    ) in metaschema


# --- The before_read hook of profile resolution ---------------------------------


class _HookRun(NamedTuple):
    order: list[str]
    context: _ResolutionContext
    wrapper: object


def _hook_run(
    text: str, hook_error: Exception | None = None, *, base: str | None = None
) -> _HookRun:
    """Resolve the first import of a profile, and log the hook and the resolver."""
    order: list[str] = []

    def resolver(uri: str) -> tuple[bytes, str]:
        order.append(f"resolver {uri}")
        return _catalog_bytes(), uri

    def hook(uri: str) -> None:
        order.append(f"hook {uri}")
        if hook_error is not None:
            raise hook_error

    wrapper = ob.parse_oscal(text).root
    context = _ResolutionContext(resolver=resolver, imports={}, before_read=hook)
    owner = wrapper.profile.imports[0]
    _resolve_import_owner(wrapper, base, owner, context)
    return _HookRun(order, context, wrapper)


def test_before_read_runs_before_the_resolver_for_an_href_import() -> None:
    run = _hook_run(_profile_text("https://example.com/catalog.json"))
    assert run.order == [
        "hook https://example.com/catalog.json",
        "resolver https://example.com/catalog.json",
    ]


def test_before_read_runs_before_the_resolver_for_an_rlink_import() -> None:
    resource = _resource(rlinks=[{"href": "https://example.com/catalog.json"}])
    run = _hook_run(_profile_with_resource(resource))
    assert run.order == [
        "hook https://example.com/catalog.json",
        "resolver https://example.com/catalog.json",
    ]


def test_before_read_exception_reaches_the_caller_unchanged() -> None:
    error = RuntimeError("stop")
    with pytest.raises(RuntimeError) as caught:
        _hook_run(_profile_text("https://example.com/catalog.json"), error)
    assert caught.value is error


def test_context_has_no_hook_by_default() -> None:
    assert _ResolutionContext(resolver=_capture()[1], imports={}).before_read is None
