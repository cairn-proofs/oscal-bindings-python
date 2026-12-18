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

"""Top-level module path for the generated OSCAL models.

The models live in `oscal_bindings.v1.models`; this module re-exports them
so that ``from oscal_bindings.models import Catalog`` resolves.
Re-export binds the same class objects, so type identity holds across both
paths.

An explicit alias module rather than ``sys.modules`` aliasing: it is greppable
and survives static analysis, ``mypy``, and ``pdoc`` without special cases.

This file is **not** generated — it is a hand-written alias module. The generated models
are in `oscal_bindings.v1.models`, which carries the codegen banner.
"""

from oscal_bindings.v1.models import *  # noqa: F403
