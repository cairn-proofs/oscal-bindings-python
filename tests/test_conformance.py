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

"""Conformance runner: the pinned OSCAL bindings corpus, run against this binding.

One test per case in ``corpus/<release>/cases.json`` of the pinned spec
artifact (``tests/support/spec_artifact.py``). A case with
``expected-locations`` or ``expected-constraints`` also has a detail test, except
a case of the five operations of reference resolution, profile resolution, and
remote constraints. The operations and case fields are defined in the artifact's
``corpus/<release>/README.md``. A case that a rule of
``tests/support/expected_failures.py`` selects is a strict expected failure: when
the defect is fixed, the case passes unexpectedly and the run fails until the
rule is removed. ``expected_failures`` feeds ``test_case``;
``expected_detail_failures`` feeds ``test_case_detail``. The runner skips a case
whose ``yaml`` field does not match
the binding (``tests/support/corpus_resolver.py``). The runner ignores any
``known-defects`` field in the corpus; this binding keeps its own rules.
"""

from __future__ import annotations

import json
import re
import tempfile
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, cast

import pytest
from support.canonical_json import canonicalize, normalize_datetime
from support.corpus_resolver import (
    RESOLUTION_OPERATIONS,
    build_resolver,
    check_requests,
    yaml_mismatch,
)
from support.expected_failures import expected_detail_failures, expected_failures
from support.spec_artifact import corpus_root, schema_path

import oscal_bindings as ob
from oscal_bindings import (
    OscalAccessError,
    OscalBuilderError,
    OscalDoc,
    OscalDocumentTypeMismatchError,
    OscalIntegrityError,
    OscalParseError,
    OscalReadError,
    OscalReferenceError,
    OscalResolutionError,
    OscalUnknownElementTypeError,
)
from oscal_bindings.models import BackMatterResourceRlink, DocumentId, Hash

if TYPE_CHECKING:
    from collections.abc import Callable

TYPED_PARSERS: dict[str, Callable[[str | bytes], Any]] = {
    "catalog": ob.parse_catalog,
    "profile": ob.parse_profile,
    "component-definition": ob.parse_component_definition,
    "system-security-plan": ob.parse_system_security_plan,
    "assessment-plan": ob.parse_assessment_plan,
    "assessment-results": ob.parse_assessment_results,
    "plan-of-action-and-milestones": ob.parse_plan_of_action_and_milestones,
    "mapping-collection": ob.parse_mapping_collection,
}

YAML_TYPED_PARSERS: dict[str, Callable[[str | bytes], Any]] = {
    "catalog": ob.parse_catalog_yaml,
    "profile": ob.parse_profile_yaml,
    "component-definition": ob.parse_component_definition_yaml,
    "system-security-plan": ob.parse_system_security_plan_yaml,
    "assessment-plan": ob.parse_assessment_plan_yaml,
    "assessment-results": ob.parse_assessment_results_yaml,
    "plan-of-action-and-milestones": ob.parse_plan_of_action_and_milestones_yaml,
    "mapping-collection": ob.parse_mapping_collection_yaml,
}

#: Each class with its category. A subclass comes before its parent.
_CATEGORIES: tuple[tuple[type[BaseException], str], ...] = (
    (FileNotFoundError, "not-found"),
    (OscalReadError, "read-error"),
    (OscalAccessError, "access-error"),
    (OscalBuilderError, "builder-error"),
    (OscalUnknownElementTypeError, "unknown-element-type"),
    (OscalDocumentTypeMismatchError, "document-type-mismatch"),
    (OscalParseError, "parse-error"),
    (OscalReferenceError, "reference-error"),
    (OscalIntegrityError, "integrity-error"),
    (OscalResolutionError, "resolution-error"),
)


def category(error: BaseException) -> str | None:
    """Map an exception to a corpus error category, or None for any other error.

    The class of the error is its category. A subclass comes before its parent.
    """
    for error_class, name in _CATEGORIES:
        if isinstance(error, error_class):
            return name
    return None


#: The only parent in the category tree (ERR-009).
_PARENT_CATEGORY = {"document-type-mismatch": "parse-error"}


def assert_category_tree(error: BaseException, expected: str) -> None:
    """Assert the error is in ``expected`` and its ancestor, and in no other category.

    A test for a category is true when the category is ``expected`` or an ancestor
    of it, and false for each other category (corpus README, ERR-009).
    """
    in_tree = {expected}
    if expected in _PARENT_CATEGORY:
        in_tree.add(_PARENT_CATEGORY[expected])
    for error_class, name in _CATEGORIES:
        assert isinstance(error, error_class) is (name in in_tree), (
            f"{type(error).__name__} is {'not ' if name in in_tree else ''}in the "
            f"category {name}, expected category {expected}"
        )


def _raised(run: Callable[[], object]) -> BaseException:
    """Run ``run`` and return the exception that it raises.

    A run that does not raise fails with ``AssertionError``, as each other failed
    check does. ``pytest.raises`` fails with a different exception class.
    """
    try:
        run()
    except Exception as error:
        return error
    msg = "DID NOT RAISE"
    raise AssertionError(msg)


def _returned(run: Callable[[], object]) -> object:
    """Run ``run`` and return its value; a raised error fails the check.

    An unexpected error of a resolution operation is a failed check (design D5),
    so the error becomes ``AssertionError``, which a strict expected failure
    accepts. The message names the category and the message of the error.
    """
    try:
        return run()
    except Exception as error:
        msg = f"{category(error)}: {error}"
        raise AssertionError(msg) from error


#: The input forms of each operation. An operation not in the table has no input form.
_INPUT_FORMS: dict[str, frozenset[str | None]] = {
    "round-trip": frozenset({None, "bytes", "path"}),
    "parse": frozenset({None, "bytes"}),
    "yaml-round-trip": frozenset({None, "bytes", "path"}),
    "yaml-parse": frozenset({None, "bytes"}),
    "facade": frozenset({None, "bytes", "path"}),
}

_CATEGORY_ONLY = frozenset({"expected-category"})
_BUILDER = frozenset(
    {
        "expected-category",
        "expected-constraints",
        "expected-element",
        "expected-uuid",
    }
)
#: The ``expected*`` fields that the runner checks for each operation.
_EXPECTED_FIELDS: dict[str, frozenset[str]] = {
    "round-trip": frozenset({"expected"}),
    "parse": frozenset(
        {
            "expected-category",
            "expected-constraints",
            "expected-locations",
            "expected-max-failures",
            "expected-min-failures",
            "expected-version-property",
        }
    ),
    "parse-typed": _CATEGORY_ONLY,
    "parse-file": _CATEGORY_ONLY,
    "assessment-period": frozenset({"expected-category", "expected-period"}),
    "validate-element": frozenset(
        {
            "expected-category",
            "expected-constraints",
            "expected-locations",
            "expected-valid",
        }
    ),
    "yaml-round-trip": frozenset({"expected", "expected-absent-keys"}),
    "yaml-parse": frozenset({"expected-category", "expected-min-failures"}),
    "yaml-parse-file": _CATEGORY_ONLY,
    "yaml-parse-typed": _CATEGORY_ONLY,
    "element-types": frozenset({"expected"}),
    "build-hash": _BUILDER,
    "build-rlink": _BUILDER,
    "build-resource": _BUILDER,
    "facade": frozenset({"expected", "expected-category"}),
    "resolve-import": frozenset(
        {"expected", "expected-base-uri", "expected-category", "expected-requests"}
    ),
    "resolve-link": frozenset({"expected-category", "expected-element"}),
    "resolve-document-link": frozenset(
        {"expected", "expected-base-uri", "expected-category", "expected-requests"}
    ),
    "resolve-profile": frozenset(
        {"expected", "expected-category", "expected-requests"}
    ),
    "check-remote-constraints": frozenset(
        {"expected-category", "expected-constraints", "expected-requests"}
    ),
}


def unsupported(case: dict[str, Any]) -> list[str]:
    """List the parts of a case that the runner does not support.

    The parts are the operation, the input form, and the ``expected*`` fields. The
    corpus README states that a runner reports such a case as not run, not as passed.
    """
    operation = case["operation"]
    if operation not in OPERATIONS:
        return [f"operation {operation}"]
    found = []
    form = case.get("input-form")
    if form not in _INPUT_FORMS.get(operation, frozenset({None})):
        found.append(f"input form {form} of {operation}")
    fields = _EXPECTED_FIELDS.get(operation, frozenset())
    found.extend(
        f"field {name} of {operation}"
        for name in sorted(case)
        if name.startswith("expected") and name not in fields
    )
    return found


def _load_cases(
    operation_prefix: str = "",
    *,
    detail: bool = False,
) -> list[Any]:
    cases = json.loads((corpus_root() / "cases.json").read_text("utf-8"))["cases"]
    issues = expected_detail_failures(cases) if detail else expected_failures(cases)
    params = []
    for case in cases:
        if not case["operation"].startswith(operation_prefix):
            continue
        if detail and not _has_detail(case):
            continue
        issue = issues.get(case["id"])
        marks: list[pytest.MarkDecorator] = []
        if yaml_mismatch(case):
            marks.append(
                pytest.mark.skip(
                    reason=f"the case applies to a binding with yaml {case['yaml']}"
                )
            )
        elif issue:
            marks.append(
                pytest.mark.xfail(
                    strict=True,
                    raises=AssertionError,
                    reason=f"known defect: {issue}",
                )
            )
        params.append(pytest.param(case, id=case["id"], marks=marks))
    return params


def _has_detail(case: dict[str, Any]) -> bool:
    """Say whether ``test_case_detail`` takes the case.

    The five operations of ``RESOLUTION_OPERATIONS`` have no item: the detail test
    has no parsed input for them, and ``test_case`` compares their
    ``expected-constraints`` already.
    """
    return case["operation"] not in RESOLUTION_OPERATIONS and (
        "expected-locations" in case or "expected-constraints" in case
    )


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    """Parametrize ``case`` with every corpus case. A fetch failure fails the run.

    ``yaml_case`` takes the YAML cases only. ``detail_case`` takes the cases with
    ``expected-locations`` or ``expected-constraints``.
    """
    if "case" in metafunc.fixturenames:
        metafunc.parametrize("case", _load_cases())
    if "yaml_case" in metafunc.fixturenames:
        metafunc.parametrize("yaml_case", _load_cases("yaml-"))
    if "detail_case" in metafunc.fixturenames:
        metafunc.parametrize("detail_case", _load_cases(detail=True))


def _expect_error(case: dict[str, Any], run: Callable[[], object]) -> BaseException:
    """Run ``run`` and assert it raises the case's expected category."""
    error = _raised(run)
    got = category(error)
    assert got is not None, f"unmapped error {type(error).__name__}: {error}"
    assert got == case["expected-category"], f"category {got}: {error}"
    assert_category_tree(error, case["expected-category"])
    return error


def _input(case: dict[str, Any], src: Path) -> str | bytes:
    """Give the input as ``input-form`` states: bytes for ``bytes``, else UTF-8 text.

    The form ``path`` gives the path to the binding, so its callers do not use this
    function for the operation under test.
    """
    data = src.read_bytes()
    return data if case.get("input-form") == "bytes" else data.decode("utf-8")


def _round_trip(case: dict[str, Any], src: Path) -> None:
    text = src.read_text("utf-8")
    form = case.get("input-form")
    if form == "path":
        doc = ob.parse_oscal_file(src)
    else:
        doc = ob.parse_oscal(_input(case, src))
    # The typed parser gets the text of the input for each form.
    TYPED_PARSERS[case["document-type"]](text)
    assert ob.validate_oscal(text) is True
    expected = (corpus_root() / case["expected"]).read_bytes()
    assert canonicalize(ob.serialize_oscal(doc)) == expected


def _parse_error(case: dict[str, Any], src: Path) -> OscalParseError:
    """Parse the input with the generic parser and return the error of the category."""
    data = _input(case, src)
    error = _expect_error(case, lambda: ob.parse_oscal(data))
    assert isinstance(error, OscalParseError)
    return error


def _version_property(error: OscalParseError) -> dict[str, Any] | None:
    """Return the version property of a parse error in the corpus shape."""
    if error.version is None:
        return None
    return {
        "declared": error.version.declared,
        "release": error.version.release,
    }


def _parse(case: dict[str, Any], src: Path) -> None:
    error = _parse_error(case, src)
    minimum = case.get("expected-min-failures")
    if minimum is not None:
        assert len(error.errors) >= minimum, error.errors
    maximum = case.get("expected-max-failures")
    if maximum is not None:
        assert len(error.errors) <= maximum, error.errors
    if "expected-version-property" in case:
        assert _version_property(error) == case["expected-version-property"]
    assert ob.validate_oscal(_input(case, src)) is False


def _yaml_parse_again(case: dict[str, Any], text: str) -> Any:
    """Parse the serialized YAML with the form of the first parse."""
    form = case.get("input-form")
    if form == "bytes":
        return ob.parse_oscal_yaml(text.encode("utf-8"))
    if form == "path":
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "serialized.yaml"
            path.write_text(text, encoding="utf-8")
            return ob.parse_oscal_yaml_file(path)
    return ob.parse_oscal_yaml(text)


def _keys(node: object) -> set[str]:
    """Collect the keys of each mapping at any depth."""
    if isinstance(node, dict):
        return {str(k) for k in node} | {k for v in node.values() for k in _keys(v)}
    if isinstance(node, list):
        return {k for v in node for k in _keys(v)}
    return set()


def _yaml_round_trip(case: dict[str, Any], src: Path) -> None:
    # Parse the YAML input, serialize to JSON, and compare its canonical form
    # with `expected`. Then serialize to YAML, parse that with the form of the
    # first parse, serialize to JSON, and compare again. The non-raising
    # validity check does not apply to a yaml-round-trip input (corpus README).
    expected = (corpus_root() / case["expected"]).read_bytes()
    if case.get("input-form") == "path":
        doc = ob.parse_oscal_yaml_file(src)
    else:
        doc = ob.parse_oscal_yaml(_input(case, src))
    assert canonicalize(ob.serialize_oscal(doc)) == expected
    serialized = ob.serialize_oscal_yaml(doc)
    reparsed = _yaml_parse_again(case, serialized)
    assert canonicalize(ob.serialize_oscal(reparsed)) == expected
    absent = case.get("expected-absent-keys")
    if absent is not None:
        import yaml

        present = sorted(set(absent) & _keys(yaml.safe_load(serialized)))
        assert present == [], f"the serialized YAML holds absent keys: {present}"


def _yaml_parse(case: dict[str, Any], src: Path) -> None:
    data = _input(case, src)
    error = _expect_error(case, lambda: ob.parse_oscal_yaml(data))
    minimum = case.get("expected-min-failures")
    if minimum is not None:
        assert isinstance(error, OscalParseError)
        assert len(error.errors) >= minimum, error.errors


def _parse_typed(case: dict[str, Any], src: Path) -> None:
    parser = TYPED_PARSERS[case["document-type"]]
    _expect_error(case, lambda: parser(src.read_text("utf-8")))


def _yaml_parse_typed(case: dict[str, Any], src: Path) -> None:
    parser = YAML_TYPED_PARSERS[case["document-type"]]
    _expect_error(case, lambda: parser(src.read_text("utf-8")))


def _parse_file(case: dict[str, Any], src: Path) -> None:
    error = _expect_error(case, lambda: ob.parse_oscal_file(src))
    assert str(src) in str(error)


def _yaml_parse_file(case: dict[str, Any], src: Path) -> None:
    error = _expect_error(case, lambda: ob.parse_oscal_yaml_file(src))
    assert str(src) in str(error)


def _assessment_period(case: dict[str, Any], src: Path) -> None:
    doc = OscalDoc(ob.parse_oscal(_input(case, src)))
    if "expected-category" in case:
        _expect_error(case, doc.assessment_period)
        return
    # Normalize each bound as docs/canonical-json.md states, then compare it with
    # the value of `expected-period` (FAC-007).
    expected = case["expected-period"]
    got = doc.assessment_period()
    for name, bound in zip(("start", "end"), got, strict=True):
        want = expected[name]
        if want is None:
            assert bound is None, f"{name}: expected no bound, got {bound}"
            continue
        assert bound is not None, f"{name}: expected {want}, got no bound"
        assert normalize_datetime(bound.to_string()) == normalize_datetime(want), (
            f"{name}: {bound.to_string()} != {want}"
        )


def _facade(case: dict[str, Any], src: Path) -> None:
    """Build the document facade from the input, as `input-form` states (FAC-001..3)."""
    form = case.get("input-form")
    if "expected-category" in case:
        error = _expect_error(case, lambda: OscalDoc.from_file(src))
        assert str(src) in str(error)
        return
    if form == "bytes":
        doc = OscalDoc.from_json(src.read_bytes())
    elif form == "path":
        doc = OscalDoc.from_file(src)
    else:
        doc = OscalDoc(ob.parse_oscal(src.read_text("utf-8")))
    expected_bytes = (corpus_root() / case["expected"]).read_bytes()
    body_json = json.loads(expected_bytes)[case["document-type"]]
    assert canonicalize(ob.serialize_oscal(doc.wrapper)) == expected_bytes
    assert canonicalize(doc.body.model_dump_json()) == canonicalize(
        json.dumps(body_json)
    )
    assert canonicalize(doc.metadata.model_dump_json()) == canonicalize(
        json.dumps(body_json["metadata"])
    )
    assert doc.oscal_version == str(body_json["metadata"]["oscal-version"])
    assert doc.uuid == str(body_json["uuid"])


def _validate_element(case: dict[str, Any], src: Path) -> None:
    element = json.loads(src.read_text("utf-8"))
    if "expected-category" in case:
        _expect_error(case, lambda: ob.validate_element(element, case["element-type"]))
        return
    result = ob.validate_element(element, case["element-type"])
    assert result.valid is case["expected-valid"], result.errors


def _element_types(case: dict[str, Any]) -> None:
    """Compare the list of element types with the expected list, item by item."""
    expected = json.loads((corpus_root() / case["expected"]).read_text("utf-8"))
    assert ob.get_supported_element_types() == expected


def _build(
    case: dict[str, Any], builder: Callable[..., Any], arguments: dict[str, Any]
) -> None:
    """Run a builder with the keyword arguments of the case, then check the result.

    The result is compared with ``expected-uuid`` or ``expected-element``, or the
    builder must report ``expected-category``.
    """
    if "expected-category" in case:
        _expect_error(case, lambda: builder(**arguments))
        return
    result = builder(**arguments)
    element = json.loads(result.model_dump_json())
    if "expected-uuid" in case:
        assert element["uuid"] == case["expected-uuid"]
    if "expected-element" in case:
        generated = (
            case["operation"] == "build-resource"
            and "uuid" not in case["expected-element"]
        )
        if generated:
            pattern = json.loads(schema_path().read_text("utf-8"))["definitions"][
                "UUIDDatatype"
            ]["pattern"]
            assert re.fullmatch(pattern, element.pop("uuid"))
        assert element == case["expected-element"]


def _build_hash(case: dict[str, Any]) -> None:
    _build(case, ob.make_hash, dict(case["arguments"]))


def _hashes(items: list[dict[str, Any]]) -> list[Hash]:
    """Give each item as the hash of the binding, with no validation."""
    return [Hash.model_construct(**item) for item in items]


def _rlink(item: dict[str, Any]) -> BackMatterResourceRlink:
    """Give the item as the rlink of the binding, with no validation."""
    fields = dict(item)
    if "hashes" in fields:
        fields["hashes"] = _hashes(fields["hashes"])
    return BackMatterResourceRlink.model_construct(**fields)


def _build_rlink(case: dict[str, Any]) -> None:
    arguments = dict(case["arguments"])
    if "media-type" in arguments:
        arguments["media_type"] = arguments.pop("media-type")
    if "hashes" in arguments:
        arguments["hashes"] = _hashes(arguments["hashes"])
    _build(case, ob.make_rlink, arguments)


def _build_resource(case: dict[str, Any]) -> None:
    arguments = dict(case["arguments"])
    if "identifier" in arguments:
        arguments["uuid"] = arguments.pop("identifier")
    if "rlinks" in arguments:
        arguments["rlinks"] = [_rlink(item) for item in arguments["rlinks"]]
    if "document-ids" in arguments:
        arguments["document_ids"] = [
            DocumentId.model_construct(**d) for d in arguments.pop("document-ids")
        ]
    _build(case, ob.make_resource, arguments)


class OperationNotOffered(AssertionError):  # noqa: N818
    """The binding offers no operation of this name yet.

    The class is an ``AssertionError``, so the strict expected failure of a case of
    that operation (``raises=AssertionError``) accepts it. Any other exception fails
    the run.
    """


def _offered(name: str) -> Callable[..., Any]:
    """Look up the operation ``name`` on ``oscal_bindings`` when a case runs.

    Raises ``OperationNotOffered`` when the binding has no such name.
    """
    operation = getattr(ob, name, None)
    if operation is None:
        msg = f"oscal_bindings offers no {name}"
        raise OperationNotOffered(msg)
    return cast("Callable[..., Any]", operation)


def _resolution(
    case: dict[str, Any],
    run: Callable[[], Any],
    requests: list[str],
    compare: Callable[[dict[str, Any], Any], None],
) -> None:
    """Run the operation of a case, then compare its result and its requests.

    The operation reports ``expected-category``, or its result passes ``compare``.
    In each case, the URIs that it gave to the resolver equal ``expected-requests``.
    """
    if "expected-category" in case:
        _expect_error(case, run)
    else:
        compare(case, _returned(run))
    check_requests(case, requests)


def _compare_target(case: dict[str, Any], result: Any) -> None:
    """Compare a target, a pair of the parsed document and its base URI."""
    document, base_uri = result
    expected = (corpus_root() / case["expected"]).read_bytes()
    assert canonicalize(ob.serialize_oscal(document)) == expected
    assert base_uri == case.get("expected-base-uri")


def _compare_catalog(case: dict[str, Any], result: Any) -> None:
    """Compare a resolved catalog, which is the body of a catalog document."""
    expected = (corpus_root() / case["expected"]).read_bytes()
    assert canonicalize(result.model_dump_json()) == expected


def _compare_element(case: dict[str, Any], result: Any) -> None:
    expected = canonicalize(json.dumps(case["expected-element"]))
    assert canonicalize(result.model_dump_json()) == expected


def _compare_constraints(case: dict[str, Any], result: Any) -> None:
    check_constraints(list(result), case["expected-constraints"])


def _resolve_reference(case: dict[str, Any], src: Path, name: str) -> None:
    """Run ``resolve-import`` or ``resolve-document-link``."""
    operation = _offered(name)
    document = ob.parse_oscal(src.read_text("utf-8"))
    resolver = build_resolver(case["resolver"], corpus_root())
    _resolution(
        case,
        lambda: operation(document, case["reference"], case.get("base-uri"), resolver),
        resolver.requests,
        _compare_target,
    )


def _resolve_import(case: dict[str, Any], src: Path) -> None:
    _resolve_reference(case, src, "resolve_import")


def _resolve_document_link(case: dict[str, Any], src: Path) -> None:
    _resolve_reference(case, src, "resolve_document_link")


def _resolve_link(case: dict[str, Any], src: Path) -> None:
    """The operation reads no target, so the case has no resolver and no base URI."""
    operation = _offered("resolve_link")
    document = ob.parse_oscal(src.read_text("utf-8"))
    _resolution(
        case,
        lambda: operation(document, case["reference"]),
        [],
        _compare_element,
    )


def _resolve_profile(case: dict[str, Any], src: Path) -> None:
    operation = _offered("resolve_profile")
    document = ob.parse_oscal(src.read_text("utf-8"))
    resolver = build_resolver(case["resolver"], corpus_root())
    _resolution(
        case,
        lambda: operation(document, case.get("base-uri"), resolver, case["timestamp"]),
        resolver.requests,
        _compare_catalog,
    )


def _check_remote_constraints(case: dict[str, Any], src: Path) -> None:
    operation = _offered("check_remote_constraints")
    document = ob.parse_oscal(src.read_text("utf-8"))
    resolver = build_resolver(case["resolver"], corpus_root())
    _resolution(
        case,
        lambda: operation(document, case.get("base-uri"), resolver, case["strict"]),
        resolver.requests,
        _compare_constraints,
    )


# Each operation takes the case, and the input path when the case has ``input``.
OPERATIONS: dict[str, Callable[..., None]] = {
    "round-trip": _round_trip,
    "parse": _parse,
    "parse-typed": _parse_typed,
    "parse-file": _parse_file,
    "assessment-period": _assessment_period,
    "facade": _facade,
    "validate-element": _validate_element,
    "element-types": _element_types,
    "yaml-round-trip": _yaml_round_trip,
    "yaml-parse": _yaml_parse,
    "yaml-parse-file": _yaml_parse_file,
    "yaml-parse-typed": _yaml_parse_typed,
    "build-hash": _build_hash,
    "build-rlink": _build_rlink,
    "build-resource": _build_resource,
    "resolve-import": _resolve_import,
    "resolve-link": _resolve_link,
    "resolve-document-link": _resolve_document_link,
    "resolve-profile": _resolve_profile,
    "check-remote-constraints": _check_remote_constraints,
}


def test_case(case: dict[str, Any]) -> None:
    """Run one corpus case and compare its result with the expected result."""
    assert unsupported(case) == [], "the runner does not support this case"
    inputs = [corpus_root() / case["input"]] if "input" in case else []
    OPERATIONS[case["operation"]](case, *inputs)


def _entry_text(entry: object, name: str) -> str:
    """Read the string field ``name`` of a failure entry, a mapping or an object.

    Raises ``AssertionError`` when the entry has no such field, so a binding that
    reports no such field fails the case as the other failed checks do.
    """
    value = entry.get(name) if isinstance(entry, dict) else getattr(entry, name, None)
    assert isinstance(value, str), f"the failure entry has no {name}: {entry!r}"
    return value


def check_locations(entries: list[Any], expected: list[str]) -> None:
    """Compare the ``location`` of each entry with ``expected`` as multisets."""
    got = [_entry_text(entry, "location") for entry in entries]
    assert Counter(got) == Counter(expected), f"locations {sorted(got)}"


def check_constraints(entries: list[Any], expected: list[dict[str, str]]) -> None:
    """Compare the ``id`` and ``location`` pairs with ``expected`` as multisets."""
    got = [(_entry_text(e, "id"), _entry_text(e, "location")) for e in entries]
    want = [(item["id"], item["location"]) for item in expected]
    assert Counter(got) == Counter(want), f"constraint failures {sorted(got)}"


def test_case_detail(detail_case: dict[str, Any]) -> None:
    """Compare the failure entries of a case with its locations or constraints.

    The case has ``expected-locations`` or ``expected-constraints``.

    The comparison is by multiset, as the corpus README states. A case that
    reaches no entries of the binding fails with ``AssertionError``.
    """
    case = detail_case
    assert unsupported(case) == [], "the runner does not support this case"
    operation = case["operation"]
    entries: list[Any]
    if operation == "parse":
        error = _parse_error(case, corpus_root() / case["input"])
        if error.limit is not None:
            return
        entries = list(error.errors)
    elif operation == "validate-element":
        element = json.loads((corpus_root() / case["input"]).read_text("utf-8"))
        result = ob.validate_element(element, case["element-type"])
        assert result.valid is case["expected-valid"], result.errors
        entries = list(result.errors or [])
    else:
        # A builder case: the runner checks only the validation error (corpus README).
        OPERATIONS[operation](case)
        return
    if "expected-locations" in case:
        check_locations(entries, case["expected-locations"])
    if "expected-constraints" in case:
        check_constraints(entries, case["expected-constraints"])


def test_yaml_case_with_the_pure_python_parser(
    yaml_case: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Run one YAML corpus case with PyYAML's pure-Python event parser.

    ``test_case`` runs each case with libyaml's parser when PyYAML has it. The
    YAML path falls back to the pure-Python parser without libyaml, so both
    parsers must conform (design Decision 2).
    """
    import yaml

    from oscal_bindings.v1.extensions import _yaml_loader

    monkeypatch.setattr(_yaml_loader, "_LOADER", yaml.SafeLoader)
    test_case(yaml_case)


def test_every_expected_failure_names_a_corpus_case() -> None:
    """Each case id that a local expected-failure rule gives is in the pinned corpus."""
    cases = json.loads((corpus_root() / "cases.json").read_text("utf-8"))["cases"]
    listed = set(expected_failures(cases)) | set(expected_detail_failures(cases))
    stale = sorted(listed - {case["id"] for case in cases})
    assert stale == [], f"expected failures not in the pinned corpus: {stale}"


def test_every_category_is_mapped() -> None:
    """Each category in the corpus has a branch in ``category``.

    The corpus categories equal the mapped categories. A category that is not
    mapped fails the test.
    """
    index = json.loads((corpus_root() / "cases.json").read_text("utf-8"))
    mapped = {
        category(FileNotFoundError()),
        category(OscalReadError()),
        category(OscalAccessError()),
        category(OscalBuilderError("Invalid Hash")),
        category(OscalDocumentTypeMismatchError("Document is not a Catalog")),
        category(OscalUnknownElementTypeError("Unknown element type: x")),
        category(OscalParseError("Failed to parse")),
        category(OscalReferenceError()),
        category(OscalIntegrityError()),
        category(OscalResolutionError()),
    }
    assert set(index["categories"]) == mapped


def _key_pairs(node: object) -> set[str]:
    """Collect each pair ``a>b`` of a document, at any depth.

    A pair is the key ``b`` in an object that is the value of the key ``a``, or in
    an item of an array that is the value of ``a``.
    """
    pairs: set[str] = set()
    if isinstance(node, dict):
        for key, value in node.items():
            members = value if isinstance(value, list) else [value]
            pairs |= {
                f"{key}>{inner}"
                for member in members
                if isinstance(member, dict)
                for inner in member
            }
            pairs |= _key_pairs(value)
    elif isinstance(node, list):
        for item in node:
            pairs |= _key_pairs(item)
    return pairs


def unused_key_pairs(valid_directory: Path, pairs: list[str]) -> list[str]:
    """List each pair that no JSON document under ``valid_directory`` uses."""
    used: set[str] = set()
    for path in sorted(valid_directory.rglob("*.json")):
        used |= _key_pairs(json.loads(path.read_text("utf-8")))
    return [pair for pair in pairs if pair not in used]


def test_the_valid_corpus_uses_each_pair_of_required_keys() -> None:
    """Each pair of ``required-keys.json`` occurs in a valid JSON document."""
    pairs = json.loads((corpus_root() / "required-keys.json").read_text("utf-8"))[
        "pairs"
    ]
    assert pairs, "required-keys.json lists no pair"
    unused = unused_key_pairs(corpus_root() / "documents" / "valid", pairs)
    assert unused == [], f"pairs that no valid document uses: {unused}"


def test_required_keys_check_reports_a_missing_pair(tmp_path: Path) -> None:
    """A pair that no document uses fails. A pair in an object or an array passes."""
    valid = tmp_path / "valid"
    (valid / "nested").mkdir(parents=True)
    (valid / "one.json").write_text(
        json.dumps({"catalog": {"controls": [{"class": "c", "links": []}]}}), "utf-8"
    )
    (valid / "nested" / "two.json").write_text(
        json.dumps({"metadata": {"props": [{"ns": "n"}], "title": "t"}}), "utf-8"
    )
    (valid / "ignored.yaml").write_text("props:\n  ns: n\n  extra: 1\n", "utf-8")
    # An object value and an array item both use a pair.
    assert unused_key_pairs(valid, ["catalog>controls", "controls>class"]) == []
    assert unused_key_pairs(valid, ["metadata>props", "props>ns"]) == []
    # An absent pair fails, and so does one that only a YAML file or a wrong parent has.
    assert unused_key_pairs(
        valid, ["props>extra", "controls>ns", "class>controls", "links>class"]
    ) == ["props>extra", "controls>ns", "class>controls", "links>class"]


def test_a_case_with_an_unsupported_part_is_not_a_pass() -> None:
    """The runner reports an unknown operation, input form, or ``expected*`` field."""
    base = {
        "id": "x",
        "operation": "parse",
        "input": "i",
        "expected-category": "parse-error",
    }
    assert unsupported(base) == []
    assert unsupported({**base, "expected-foo": 1}) == ["field expected-foo of parse"]
    assert unsupported({**base, "input-form": "path"}) == ["input form path of parse"]
    assert unsupported({**base, "operation": "bogus"}) == ["operation bogus"]
    # A field that another operation checks does not count for this one.
    assert unsupported({**base, "expected-absent-keys": []}) == [
        "field expected-absent-keys of parse"
    ]
    # An operation with no input form table has no input form.
    assert unsupported({"operation": "element-types", "input-form": "bytes"}) == [
        "input form bytes of element-types"
    ]


def test_every_corpus_case_is_supported() -> None:
    """The runner supports the operation, input form, and fields of each pinned case."""
    cases = json.loads((corpus_root() / "cases.json").read_text("utf-8"))["cases"]
    assert {c["id"]: unsupported(c) for c in cases if unsupported(c)} == {}


@pytest.mark.spec("SRF-022.05")
def test_the_run_skips_only_the_cases_for_a_binding_without_yaml() -> None:
    """The corpus run skips only the cases with ``"yaml": false``."""
    cases = json.loads((corpus_root() / "cases.json").read_text("utf-8"))["cases"]
    case_ids = [case["id"] for case in cases]
    without_yaml = [case["id"] for case in cases if case.get("yaml") is False]

    def skipped(params: list[Any]) -> list[str]:
        """Give the ids of the parameters that carry a skip mark."""
        return [
            param.id
            for param in params
            if any(mark.name == "skip" for mark in param.marks)
        ]

    loaded = _load_cases()
    assert [param.id for param in loaded] == case_ids
    assert skipped(loaded) == without_yaml
    assert set(skipped(_load_cases("yaml-"))) <= set(without_yaml)
    assert set(skipped(_load_cases(detail=True))) <= set(without_yaml)


@pytest.mark.spec("SRF-022.02")
def test_the_run_xfails_only_the_recorded_expected_failures() -> None:
    """An unexpected failure cannot hide as an expected failure of the run."""
    cases = json.loads((corpus_root() / "cases.json").read_text("utf-8"))["cases"]

    def xfails(params: list[Any]) -> list[tuple[str, pytest.MarkDecorator]]:
        """Give the case id and mark of each expected-failure parameter."""
        return [
            (param.id, mark)
            for param in params
            for mark in param.marks
            if mark.name == "xfail"
        ]

    expected = expected_failures(cases)
    marked = xfails(_load_cases())
    assert [case_id for case_id, _ in marked] == [
        case["id"]
        for case in cases
        if case["id"] in expected and not yaml_mismatch(case)
    ]

    detail_expected = expected_detail_failures(cases)
    detail_marked = xfails(_load_cases(detail=True))
    assert [case_id for case_id, _ in detail_marked] == [
        case["id"]
        for case in cases
        if case["id"] in detail_expected
        and _has_detail(case)
        and not yaml_mismatch(case)
    ]

    for _, mark in [*marked, *detail_marked]:
        assert mark.kwargs["strict"] is True
        assert mark.kwargs["raises"] is AssertionError


@pytest.mark.spec("SRF-022.05")
def test_each_parameter_set_holds_every_case_that_applies() -> None:
    """The YAML-prefixed and detail parameter sets hold every case they admit."""
    cases = json.loads((corpus_root() / "cases.json").read_text("utf-8"))["cases"]

    yaml_cases = [case for case in cases if case["operation"].startswith("yaml-")]
    assert yaml_cases
    assert [param.id for param in _load_cases("yaml-")] == [
        case["id"] for case in yaml_cases
    ]

    detail_cases = [case for case in cases if _has_detail(case)]
    assert detail_cases
    assert [param.id for param in _load_cases(detail=True)] == [
        case["id"] for case in detail_cases
    ]


class _NotAParseError(Exception):
    """Stands for a document-type error that is not a subclass of the parse error."""


def test_category_tree_accepts_the_ancestor_of_the_category() -> None:
    assert_category_tree(OscalDocumentTypeMismatchError("x"), "document-type-mismatch")
    assert_category_tree(OscalParseError("x"), "parse-error")
    assert_category_tree(FileNotFoundError(), "not-found")
    assert_category_tree(OscalReadError(), "read-error")


def test_category_tree_rejects_an_error_outside_the_tree() -> None:
    # A parse error is not in the document-type-mismatch category.
    with pytest.raises(AssertionError):
        assert_category_tree(OscalParseError("x"), "document-type-mismatch")
    # The mismatch error is in its own category and in the parse-error category, so
    # an error with no parent fails the check for the parent.
    with pytest.raises(AssertionError):
        assert_category_tree(_NotAParseError("x"), "document-type-mismatch")
    # A read error and a not-found error are not parse errors.
    with pytest.raises(AssertionError):
        assert_category_tree(OscalReadError(), "parse-error")


def test_location_helper_compares_as_multisets() -> None:
    entries = [{"location": "$['a']"}, {"location": "$['a']"}, {"location": "$['b']"}]
    check_locations(entries, ["$['b']", "$['a']", "$['a']"])
    with pytest.raises(AssertionError):
        check_locations(entries, ["$['a']", "$['b']"])
    with pytest.raises(AssertionError):
        check_locations(entries, ["$['a']", "$['b']", "$['b']"])


def test_location_helper_raises_only_assertion_error() -> None:
    for bad in ([{"loc": ("a",)}], [{"location": None}], [ValueError("x")], [42]):
        with pytest.raises(AssertionError):
            check_locations(bad, ["$"])
    # An object with no ``location`` attribute is not an entry.
    with pytest.raises(AssertionError):
        check_locations([SimpleNamespace(path="p", message="m")], ["$"])


def test_constraint_helper_compares_pairs_as_multisets() -> None:
    entries = [
        {"id": "one", "location": "$['a']"},
        {"id": "one", "location": "$['a']"},
        {"id": "two", "location": "$['a']"},
    ]
    check_constraints(
        entries,
        [
            {"id": "two", "location": "$['a']"},
            {"id": "one", "location": "$['a']"},
            {"id": "one", "location": "$['a']"},
        ],
    )
    # One id at one location twice is not the same as once.
    with pytest.raises(AssertionError):
        check_constraints(
            entries,
            [{"id": "one", "location": "$['a']"}, {"id": "two", "location": "$['a']"}],
        )
    # The same id at another location is a different failure.
    with pytest.raises(AssertionError):
        check_constraints(
            [{"id": "one", "location": "$['b']"}], [{"id": "one", "location": "$['a']"}]
        )


def test_constraint_helper_raises_only_assertion_error() -> None:
    for bad in ([{"id": "one"}], [{"location": "$"}], [{"id": 1, "location": "$"}]):
        with pytest.raises(AssertionError):
            check_constraints(bad, [{"id": "one", "location": "$"}])


def test_reference_error_has_no_parent_category() -> None:
    cls = OscalReferenceError
    assert cls.__bases__ == (Exception,)
    assert_category_tree(cls(), "reference-error")


def test_integrity_error_has_no_parent_category() -> None:
    cls = OscalIntegrityError
    assert cls.__bases__ == (Exception,)
    assert_category_tree(cls(), "integrity-error")


def test_resolution_error_has_no_parent_category() -> None:
    cls = OscalResolutionError
    assert cls.__bases__ == (Exception,)
    assert_category_tree(cls(), "resolution-error")


def test_returned_turns_an_error_into_an_assertion_error() -> None:
    """``_returned`` returns a value and turns a resolution error into a failure."""

    def raises() -> object:
        msg = "no catalog"
        raise OscalResolutionError(msg)

    with pytest.raises(AssertionError) as caught:
        _returned(raises)
    assert caught.value.__cause__ is not None
    assert "resolution-error" in str(caught.value)
    assert "no catalog" in str(caught.value)
    assert _returned(lambda: 42) == 42
