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

"""Parse an OSCAL document against the schema only, for the corpus-driven tests.

`parse_oscal` also evaluates the constraint manifest, so it rejects a document
that conforms to the schema and fails a constraint (#102). The NIST corpus holds
such documents: the resolved profile catalogs of SP 800-53 rev4 have the
property name `priority` and `depends-on` parameters, and the rev4 baselines
have a responsible party that no party defines. Tests of the models, the
serialization, and the schema read these documents for their schema-level shape,
so they parse them with this function. `tests/test_constraint_failures.py` pins
that each such document fails with constraint entries only.
"""

from __future__ import annotations

from oscal_bindings.v1.models import OscalDocument


def parse_schema_only(data: str | bytes) -> OscalDocument:
    """Validate ``data`` against the OSCAL schema, and evaluate no constraint."""
    return OscalDocument.model_validate_json(data)
