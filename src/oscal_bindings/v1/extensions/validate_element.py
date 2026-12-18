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

from __future__ import annotations

import re
import types
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING, Annotated, Any, get_args, get_origin

from pydantic import BaseModel, Field, RootModel, TypeAdapter
from pydantic import ValidationError as PydanticValidationError

import oscal_bindings.v1.models as _models
from oscal_bindings.v1._branches import select_branch_errors
from oscal_bindings.v1._constraints import Failure, check_element, failure_message
from oscal_bindings.v1._locations import locate_faults, normalized_path

if TYPE_CHECKING:
    from collections.abc import Callable


class OscalUnknownElementTypeError(Exception):
    """Raised when ``validate_element`` gets an unrecognized element type.

    Not a subclass of `OscalParseError`: it is a category of its own.
    """


#: The location of the element: the array that holds only the element has it at ``[0]``.
_ROOT = "$[0]"

#: The ``limit`` identifier of the element depth limit (ERR-010).
_ELEMENT_DEPTH_LIMIT = "element_depth"


class OscalLimitExceededError(Exception):
    """Raised when ``validate_element`` gets an element over its depth limit.

    The limit is the recursion guard of pydantic-core. A group that holds itself
    in its own ``groups`` list also exceeds it. See `docs/limits.md`.

    Not a subclass of `OscalParseError`: it is a category of its own.

    Attributes:
        limit: The identifier of the limit that stopped the validation,
            ``element_depth``.
    """

    def __init__(self, message: str, *, limit: str) -> None:
        super().__init__(message)
        self.limit = limit


@dataclass
class ValidationError:
    """One failure of `validate_element` or `check_remote_constraints`.

    Attributes:
        location: The Normalized Path (RFC 9535) of the failing node.
            `validate_element` starts it with ``$[0]``, the array that holds
            only the element, such as ``$[0]['how-many']``. An item of a list
            element has its own index, such as ``$[0][1]``. For a missing
            member or an unknown member it is the path of the object that
            holds the member. `check_remote_constraints` starts it at the
            document root, such as
            ``$['system-security-plan']['control-implementation']``.
        message: The message of the failure.
        id: The `id` of the manifest entry that fails, for a failure of a
            constraint of the manifest (the rules that the schema cannot
            state, such as the length of a hash value). It is `None` for a
            failure of the schema. An element that fails the schema has no
            constraint failure. The `index` and `index-has-key` entries of the
            manifest are not applied to an element, because an element holds
            no document.
    """

    location: str
    message: str
    id: str | None = None


@dataclass
class ElementValidationResult:
    valid: bool
    errors: list[ValidationError] | None = None


def _pascal_to_kebab(name: str) -> str:
    """Convert PascalCase to kebab-case."""
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1-\2", name)
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1-\2", s)
    return s.lower()


def _is_manifest_type(obj: object) -> bool:
    """Tell whether a ``models`` attribute has the run-time form of a manifest type.

    The forms are a ``BaseModel`` subclass (object, document, document-union,
    single-or-many), an ``Enum`` subclass, and a ``types.UnionType`` (union).
    The scalar aliases are ``Annotated`` objects and do not match.
    """
    if isinstance(obj, types.UnionType):
        return True
    # ``models.py`` imports ``BaseModel``-derived bases and ``Enum``; only a
    # class that ``models`` defines is an OSCAL element.
    if not (isinstance(obj, type) and obj.__module__ == _models.__name__):
        return False
    if issubclass(obj, Enum):
        return True
    # Skip parametrized generics such as the base
    # ``RootModel[Mapping | list[Mapping]]``. pydantic >= 2.14 registers a
    # module-scope parametrization in the module that writes it, with
    # ``__module__`` equal to ``models.__name__``.
    return (
        issubclass(obj, BaseModel)
        and obj.__pydantic_generic_metadata__["origin"] is None
    )


def _build_element_map() -> dict[str, Any]:
    """Build the map of kebab-case names to the manifest types of ``models``."""
    return {
        _pascal_to_kebab(name): obj
        for name, obj in vars(_models).items()
        if _is_manifest_type(obj)
    }


_ELEMENT_MAP = _build_element_map()

# One ``TypeAdapter`` for each enum or union name, made on first use.
_ADAPTERS: dict[str, TypeAdapter[Any]] = {}


def get_supported_element_types() -> list[str]:
    """Return all supported element type strings."""
    return sorted(_ELEMENT_MAP.keys())


def _validator(element_type: str) -> Callable[[Any], object]:
    """Return the validation callable of a listed element type.

    A ``BaseModel`` validates through ``model_validate``. An enum or a union
    validates through a ``TypeAdapter`` that the first call for the name makes.
    A union uses ``left_to_right`` mode, the mode of the union fields of the
    models.
    """
    target = _ELEMENT_MAP[element_type]
    if isinstance(target, type) and issubclass(target, BaseModel):
        return target.model_validate
    adapter = _ADAPTERS.get(element_type)
    if adapter is None:
        if isinstance(target, types.UnionType):
            target = Annotated[target, Field(union_mode="left_to_right")]
        adapter = _ADAPTERS[element_type] = TypeAdapter(target)
    return adapter.validate_python


def _item_element_type(element_type: str) -> str | None:
    """Return the item type of a `single-or-many` element type, else `None`.

    Such a type is a root model of one item or a list of items. Its element
    queries are those of its item type (CNS-023). The item type is the model
    class of the root union, so no name is written by hand.
    """
    target = _ELEMENT_MAP[element_type]
    if not (isinstance(target, type) and issubclass(target, RootModel)):
        return None
    args = get_args(target.model_fields["root"].annotation)
    if (
        len(args) == 2  # noqa: PLR2004 -- the union of an item and a list of items
        and isinstance(args[0], type)
        and issubclass(args[0], BaseModel)
        and get_origin(args[1]) is list
        and get_args(args[1]) == (args[0],)
    ):
        return _pascal_to_kebab(args[0].__name__)
    return None


def _dump(element_type: str, validated: Any) -> Any:
    """Give the validated value in the JSON shape of OSCAL (alias names, no `None`)."""
    if isinstance(validated, BaseModel):
        return validated.model_dump(mode="json", by_alias=True, exclude_none=True)
    return _ADAPTERS[element_type].dump_python(
        validated, mode="json", by_alias=True, exclude_none=True
    )


def constraint_failures(validated: Any, element_type: str) -> list[Failure]:
    """Evaluate the constraint manifest on a validated element (CNS-018, ELV-005).

    The evaluator reads the dumped value, not the input: a Python input can hold
    values that validation coerced. For a `single-or-many` type, it uses the
    queries of the item type, and it applies them to each item of a list.
    """
    query_type = _item_element_type(element_type) or element_type
    return check_element(_dump(element_type, validated), query_type)


def _constraint_result(validated: Any, element_type: str) -> ElementValidationResult:
    failures = constraint_failures(validated, element_type)
    if not failures:
        return ElementValidationResult(valid=True)
    return ElementValidationResult(
        valid=False,
        errors=[
            ValidationError(
                location=normalized_path(failure.location),
                message=failure_message(failure),
                id=failure.id,
            )
            for failure in failures
        ],
    )


def validate_element(element: Any, element_type: str) -> ElementValidationResult:
    """Validate an OSCAL element against the type of its name.

    Args:
        element: The OSCAL element. A dict for an object, a union, or a
            document; the string value for an enum.
        element_type: Kebab-case element type (e.g., 'observation',
            'back-matter', 'hash-algorithm'). See ``get_supported_element_types``.

    Returns:
        ElementValidationResult with valid=True or valid=False with errors.
        Each error has a ``location``, the Normalized Path of the failing node.
        An element that conforms to the schema is also checked against the
        constraint manifest of the pinned spec artifact (a rule that the schema
        cannot state, such as the length of a hash value). A failure of a
        constraint has the ``id`` of its manifest entry, and a failure of the
        schema has ``id`` ``None``. An element that fails the schema has no
        constraint failure. The ``index`` and ``index-has-key`` entries are not
        applied to an element.

    Raises:
        OscalUnknownElementTypeError: If element_type is not recognized.
        OscalLimitExceededError: If the element nests deeper than the depth
            limit of pydantic-core, or holds itself at a position of its own
            recursive type. Its ``limit`` is ``element_depth``. No result is
            returned.
    """
    if element_type not in _ELEMENT_MAP:
        raise OscalUnknownElementTypeError(
            f'Unknown element type: "{element_type}". '
            "Supported types include: "
            f"{', '.join(sorted(list(_ELEMENT_MAP.keys())[:10]))}..."
        )

    depth_exceeded = False
    try:
        validated = _validator(element_type)(element)
    except PydanticValidationError as e:
        entries = e.errors(include_url=False)
        # Only a flag leaves the block: the entries hold the element as
        # ``input``, so the error must not chain to the ``ValidationError``.
        depth_exceeded = any(err["type"] == "recursion_loop" for err in entries)
        if not depth_exceeded:
            errors = [
                ValidationError(location=location, message=err["msg"])
                for location, err in locate_faults(
                    select_branch_errors(entries, lambda: element), root=_ROOT
                )
            ]
            return ElementValidationResult(valid=False, errors=errors)
    except Exception as e:
        return ElementValidationResult(
            valid=False,
            errors=[ValidationError(location=_ROOT, message=str(e))],
        )
    else:
        return _constraint_result(validated, element_type)
    raise OscalLimitExceededError(
        "Element nesting exceeds the depth limit of element validation",
        limit=_ELEMENT_DEPTH_LIMIT,
    )
