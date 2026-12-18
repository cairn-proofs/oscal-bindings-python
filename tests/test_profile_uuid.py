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

"""Tests for the canonical writer and the `uuid` of a resolved catalog (PRR-026)."""

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st
from support.canonical_json import canonicalize

from oscal_bindings.v1._canonical_json import NAMESPACE, canonical_text, catalog_uuid

_KEYS = st.one_of(
    st.sampled_from(["last-modified", "date", "start", "title", "id"]),
    st.text(max_size=6),
)
_DATETIMES = st.sampled_from(
    [
        "2024-01-02T03:04:05+00:00",
        "2024-01-02T03:04:05.120000Z",
        "2024-01-02T03:04:05.000-05:00",
        "2024-01-02T03:04:05.1234567Z",
        "2024-01-02T03:04:05",
    ]
)
_SCALARS = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(min_value=-(2**53), max_value=2**53),
    st.text(max_size=8),
    _DATETIMES,
)
_VALUES = st.recursive(
    _SCALARS,
    lambda children: st.one_of(
        st.lists(children, max_size=4),
        st.dictionaries(_KEYS, children, max_size=4),
    ),
    max_leaves=12,
)


@given(_VALUES)
def test_writer_matches_the_test_writer(value: Any) -> None:
    """The writer of the binding gives the bytes of the writer of the test suite."""
    assert canonical_text(value).encode("utf-8") == canonicalize(json.dumps(value))


def test_member_order_is_by_utf16_code_unit() -> None:
    value = {"\U0001f600": 1, "\ufb33": 2, "a": 3, "B": 4}
    assert canonical_text(value) == ('{"B":4,"a":3,"\U0001f600":1,"\ufb33":2}')


@pytest.mark.parametrize("value", [1.5, {"a": [0.1]}, 2**53 + 1, object()])
def test_value_without_a_canonical_form_raises_type_error(value: Any) -> None:
    with pytest.raises(TypeError):
        canonical_text(value)


def test_namespace_is_the_literal_of_prr_026() -> None:
    assert uuid.UUID("97163b2a-fc30-5474-beff-01068438979c") == NAMESPACE


@pytest.mark.spec("PRR-026.04")
def test_uuid_of_a_small_catalog() -> None:
    """The vector of PRR-026.04."""
    catalog = {
        "controls": [{"id": "ac-1", "title": "AC-1"}],
        "metadata": {
            "last-modified": "2026-01-02T00:00:00Z",
            "links": [
                {
                    "href": "https://example.org/p/profile.json",
                    "rel": "source-profile",
                }
            ],
            "oscal-version": "1.2.3",
            "title": "P",
            "version": "1",
        },
    }
    assert catalog_uuid(catalog) == "5baeecf4-8287-5d31-8cdf-cba771b23982"
