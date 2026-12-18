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

"""Test-support package for the property-based test suite.

Modules here are importable helpers (not collected as tests). ``version_package``
holds the pre-move public-surface snapshot and schema ``$id`` helpers shared by the
``v1`` back-compatibility tests. ``corpus`` holds the Corpus_Fetcher: pinning,
fetch, cache, concurrency, and hard-fail logic for the remote OSCAL corpora that
seed the corpus-driven property tests.
"""
