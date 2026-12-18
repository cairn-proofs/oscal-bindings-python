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

"""The public error categories of the binding.

Each class is the category of one error situation (ERR-001). The classes of
reference error, integrity error, and resolution error are independent: each
has ``Exception`` as its only base, so none is a subclass of another category.
"""

from __future__ import annotations


class OscalReferenceError(Exception):
    """A reference-resolution failure, such as a relative `href` with no base URI.

    Not a subclass of `OscalParseError`: it is a category of its own (ERR-014).
    """


class OscalIntegrityError(Exception):
    """A resolved resource whose content does not match its expected digest.

    Not a subclass of `OscalParseError` or `OscalReferenceError`: it is a
    category of its own (ERR-015).
    """


class OscalResolutionError(Exception):
    """A profile-resolution failure, such as an import cycle.

    Not a subclass of `OscalParseError` or `OscalReferenceError`: it is a
    category of its own (ERR-016).
    """
