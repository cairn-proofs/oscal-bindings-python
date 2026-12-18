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

"""Top-level module path for the hand-written extension helpers.

The extensions live in `oscal_bindings.v1.extensions`; this module
re-exports their public surface so that
``from oscal_bindings.extensions import OscalDoc`` resolves. Re-export
binds the same objects, so type identity holds across both paths.

An explicit alias module rather than ``sys.modules`` aliasing: it is greppable
and survives static analysis, ``mypy``, and ``pdoc`` without special cases.

``oscal_bindings.v1.extensions`` declares its own ``__all__``, so the
star-import below is bounded by that curated surface and the two cannot drift.
"""

from oscal_bindings.v1 import extensions as _extensions
from oscal_bindings.v1.extensions import *  # noqa: F403

__all__ = list(_extensions.__all__)
