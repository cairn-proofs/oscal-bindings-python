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

"""Measure one row of the OSCAL performance benchmark in a fresh process.

The controller ``scripts/perf_benchmark.py`` starts this file with one JSON
argument. The argument names the mode (``time`` or ``memory``), the operation,
the format, the files to read and the expected values of the benchmark input.
The process reads its input bytes before its first call, runs the operation of
the row, and writes one JSON object to stdout. Diagnostics go to stderr.

A ``time`` row reports the first call separately, the warm-up and batch rules of
MEAS-006 to MEAS-009, and every sample. A ``memory`` row makes one call and
reports resident memory in bytes before and after it (MEAS-013 and MEAS-014).
The garbage collector keeps its default settings during each sample.

Run this module through the controller, not by hand. Its JSON argument is an
internal interface between the two scripts.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import gc
import hashlib
import json
import math
import resource
import statistics
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel

from oscal_bindings import (
    OscalParseError,
    parse_oscal,
    parse_oscal_yaml,
    resolve_profile,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence

#: The base URI that resolves the relative imports of the benchmark profiles.
BASE_URI = "https://example.org/oscal/nist.gov/SP800-53/rev5/json/profile.json"
#: The fixed result timestamp that PROF-003 requires.
TIMESTAMP = "2026-01-01T00:00:00Z"

#: The operation names that the controller can request.
OPERATIONS = frozenset({"load", "load-invalid", "resolve-profile"})
#: The input formats that this row process supports.
FORMATS = frozenset({"json", "yaml"})
#: The process modes.
MODES = frozenset({"time", "memory"})
#: The members that the load count walk includes, with the names of the input list.
COUNT_NAMES = (
    "groups",
    "controls",
    "params",
    "parts",
    "props",
    "links",
    "resources",
)
#: The members inside each resolved control that PROF-006 compares.
CONTENT_NAMES = ("params", "parts", "props", "links")
#: A warm-up batch stops only after both limits are met (MEAS-007).
MIN_WARMUP_CALLS = 3
#: The minimum total warm-up time in nanoseconds.
MIN_WARMUP_NS = 1_000_000_000
#: The smallest call time, in nanoseconds, that needs no batch (MEAS-008).
MIN_SAMPLE_NS = 50_000_000
#: The minimum number of samples that the result schema accepts.
MIN_SAMPLES = 10


def _field_alias(model: BaseModel, field_name: str) -> str:
    """Return the OSCAL alias of one field of a generated model.

    OSCAL JSON and the benchmark count the alias, not the Python field name.
    A field without an alias uses its Python name.
    """
    field = type(model).model_fields.get(field_name)
    if field is None:
        return field_name
    return field.alias or field_name


def _walk_model(
    value: object,
    skip: frozenset[str],
    totals: dict[str, int],
) -> None:
    """Add the sizes of named arrays below ``value`` to ``totals``.

    ``skip`` names OSCAL members that this walk does not enter. The walk follows
    model fields, dictionaries and lists. It counts a named list and then walks
    that list, so items at every depth count. It adds the size of the list only
    once, because a child is not also a named member of its parent.
    """
    if isinstance(value, BaseModel):
        for field_name in type(value).model_fields:
            alias = _field_alias(value, field_name)
            if alias in skip:
                continue
            member = getattr(value, field_name)
            if alias in totals and isinstance(member, list):
                totals[alias] += len(member)
            _walk_model(member, skip, totals)
    elif isinstance(value, dict):
        for alias, member in value.items():
            if alias in skip:
                continue
            if alias in totals and isinstance(member, list):
                totals[alias] += len(member)
            _walk_model(member, skip, totals)
    elif isinstance(value, list):
        for member in value:
            _walk_model(member, skip, totals)


def count_model(
    model: object,
    names: Sequence[str] = COUNT_NAMES,
    skip: Sequence[str] = (),
) -> dict[str, int]:
    """Return the number of items in each named OSCAL array of ``model``.

    The result has one key for each name in ``names``. The walk includes nested
    groups, controls, and every other model field, and excludes the members in
    ``skip``. This applies the benchmark's input count to the object model, as
    LOAD-002 requires.
    """
    totals = dict.fromkeys(names, 0)
    _walk_model(model, frozenset(skip), totals)
    return totals


def _iter_controls(value: object) -> Iterable[object]:
    """Yield each control below a catalog, group, or control at every depth.

    Groups hold other groups and controls. Controls hold nested controls. The
    function follows only those two OSCAL members, so a property named
    ``controls`` elsewhere cannot add an item.
    """
    if not isinstance(value, BaseModel):
        return
    groups = getattr(value, "groups", None) or ()
    controls = getattr(value, "controls", None) or ()
    for group in groups:
        yield from _iter_controls(group)
    for control in controls:
        yield control
        yield from _iter_controls(control)


def hash_control_ids(identifiers: Iterable[str]) -> str:
    """Return the SHA-256 of sorted unique identifiers in benchmark form.

    The hashed text is each identifier followed by one line feed, in UTF-8.
    Sorting is by code point, which is Python's string order for these ASCII
    identifiers.
    """
    text = "".join(f"{identifier}\n" for identifier in sorted(set(identifiers)))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def warmups_needed(call_times_ns: Sequence[int]) -> int:
    """Return how many calls of ``call_times_ns`` the warm-up rule needs.

    The sequence gives the duration of each call in nanoseconds. The result is
    the first prefix that has at least three calls and a total of at least one
    second. A sequence that ends first raises ``ValueError``.
    """
    total = 0
    for count, duration in enumerate(call_times_ns, start=1):
        total += duration
        if count >= MIN_WARMUP_CALLS and total >= MIN_WARMUP_NS:
            return count
    msg = "warm-up calls did not reach three calls and one second"
    raise ValueError(msg)


def batch_size_for(fastest_call_ns: int) -> int:
    """Return the number of calls in one sample for the fastest warm-up call.

    A call of at least 50 ms is one sample. A shorter call gets a batch whose
    expected duration is at least 50 ms (MEAS-008).
    """
    if fastest_call_ns >= MIN_SAMPLE_NS:
        return 1
    if fastest_call_ns <= 0:
        msg = "call time must be positive"
        raise ValueError(msg)
    return math.ceil(MIN_SAMPLE_NS / fastest_call_ns)


def _parse_function(fmt: str) -> Callable[[bytes], object]:
    """Return the public parse function of the binding for ``fmt``."""
    return parse_oscal if fmt == "json" else parse_oscal_yaml


def _read_inputs(paths: dict[str, str]) -> dict[str, bytes]:
    """Read every input byte string before the first timed call (MEAS-003)."""
    return {input_id: Path(path).read_bytes() for input_id, path in paths.items()}


def _operation_call(
    payload: dict[str, Any],
    contents: dict[str, bytes],
) -> Callable[[], object]:
    """Build the zero-argument timed call for one validated row.

    For ``resolve-profile``, the profile is loaded before this function returns,
    so its parse is outside the timed region. The resolver gives the catalog
    bytes from memory for every URI. For ``load-invalid``, the call returns the
    ``OscalParseError`` instead of raising it, because the error is the outcome
    of the operation.
    """
    operation = payload["operation"]
    fmt = payload["format"]
    input_id = payload["input"]
    if operation == "resolve-profile":
        profile = _parse_function(fmt)(contents[input_id])
        catalog_bytes = contents["catalog"]
        timestamp = payload["timestamp"]

        def resolve() -> object:
            return resolve_profile(
                profile,  # type: ignore[arg-type]
                BASE_URI,
                lambda uri: (catalog_bytes, uri),
                timestamp,
            )

        return resolve

    parse = _parse_function(fmt)
    data = contents[input_id]

    if operation == "load-invalid":

        def reject() -> object:
            try:
                return parse(data)
            except OscalParseError as error:
                return error

        return reject

    def load() -> object:
        return parse(data)

    return load


def _validate_outcome(  # noqa: PLR0911 - each operation has its own check
    payload: dict[str, Any], outcome: object
) -> str | None:
    """Return ``None`` when the operation outcome is correct, else a note.

    The checks run outside the timed region on the first call's outcome. They
    compare the object model with the expected values that the controller copied
    from the benchmark input list.
    """
    operation = payload["operation"]
    expected = payload["expected"]
    if operation == "load":
        counts = count_model(outcome)
        wanted = {name: expected["counts"][name] for name in COUNT_NAMES}
        if counts != wanted:
            return f"load counts differ: expected {wanted}, got {counts}"
        return None

    if operation == "load-invalid":
        if not isinstance(outcome, OscalParseError):
            return "load-invalid returned a document instead of a parse error"
        if not outcome.errors:
            return "load-invalid returned a parse error with no entries"
        return None

    identifiers: list[str] = []
    totals = dict.fromkeys(CONTENT_NAMES, 0)
    for control in _iter_controls(outcome):
        identifier = getattr(control, "id", None)
        if isinstance(identifier, str):
            identifiers.append(identifier)
        counts = count_model(control, CONTENT_NAMES, skip=("controls",))
        for name in CONTENT_NAMES:
            totals[name] += counts[name]
    unique = set(identifiers)
    wanted_ids = expected["controlIdsSha256"]
    wanted_contents = expected["controlContents"]
    if len(unique) != expected["controls"]:
        return (
            "resolve-profile control count differs: "
            f"expected {expected['controls']}, got {len(unique)}"
        )
    if hash_control_ids(unique) != wanted_ids:
        return "resolve-profile control identifiers differ"
    if totals != {name: wanted_contents[name] for name in CONTENT_NAMES}:
        return (
            "resolve-profile control contents differ: "
            f"expected {wanted_contents}, got {totals}"
        )
    return None


def _timed_call(call: Callable[[], object]) -> tuple[int, object]:
    """Call ``call`` once and return its elapsed nanoseconds and outcome.

    The outcome stays alive until the caller has read the clock. The caller
    drops it after that read, before the next call.
    """
    start = time.perf_counter_ns()
    outcome = call()
    elapsed = time.perf_counter_ns() - start
    return elapsed, outcome


def run_time(payload: dict[str, Any]) -> dict[str, object]:
    """Run one timing row and return its JSON-compatible result.

    The first call is timed and checked before any warm-up. Warm-up calls then
    continue until three calls and one second have passed. Each sample is one
    call, or a batch when the fastest warm-up call was below 50 ms. A full
    collection runs before each sample only.
    """
    contents = _read_inputs(payload["paths"])
    call = _operation_call(payload, contents)

    try:
        first_ns, first_outcome = _timed_call(call)
    except Exception as error:
        return _failed(error)
    failure = _validate_outcome(payload, first_outcome)
    if failure is not None:
        return {"outcome": "check-failed", "outcomeNote": failure}
    error_count: int | None = None
    if payload["operation"] == "load-invalid" and isinstance(
        first_outcome, OscalParseError
    ):
        error_count = len(first_outcome.errors)
    del first_outcome

    warmup_times: list[int] = []
    warmup_total = 0
    try:
        while len(warmup_times) < MIN_WARMUP_CALLS or warmup_total < MIN_WARMUP_NS:
            elapsed, outcome = _timed_call(call)
            warmup_times.append(elapsed)
            warmup_total += elapsed
            del outcome
    except Exception as error:
        return _failed(error)

    batch_size = batch_size_for(min(warmup_times))
    samples_ns: list[int] = []
    try:
        for _ in range(payload["samples"]):
            gc.collect()
            start = time.perf_counter_ns()
            for _ in range(batch_size):
                outcome = call()
            elapsed = time.perf_counter_ns() - start
            samples_ns.append(elapsed // batch_size)
            del outcome
    except Exception as error:
        return _failed(error)

    samples_ms = [elapsed / 1_000_000 for elapsed in samples_ns]
    result: dict[str, object] = {
        "outcome": "ok",
        "firstCallMs": first_ns / 1_000_000,
        "batchSize": batch_size,
        "samplesMs": samples_ms,
        "medianMs": statistics.median(samples_ms),
    }
    if payload["operation"] == "load-invalid":
        result["errorsReported"] = error_count
    return result


def _failed(error: BaseException) -> dict[str, object]:
    """Return a recoverable row failure that names its exception."""
    return {
        "outcome": "check-failed",
        "outcomeNote": f"{type(error).__name__}: {error}",
    }


def _current_rss_darwin() -> int:
    """Return current resident bytes on macOS through ``task_info``.

    ``ru_maxrss`` is only a peak. The Mach task-info call supplies the current
    resident size that MEAS-013 needs before the operation. The structure layout
    is the macOS ``mach_task_basic_info`` layout, with two 32-bit time values.
    """

    class TimeValue(ctypes.Structure):
        """The two 32-bit fields of a Mach ``time_value_t``."""

        _fields_ = [
            ("seconds", ctypes.c_int32),
            ("microseconds", ctypes.c_int32),
        ]

    class TaskBasicInfo(ctypes.Structure):
        """The macOS Mach task basic-info structure used by flavor 20."""

        _fields_ = [
            ("virtual_size", ctypes.c_uint64),
            ("resident_size", ctypes.c_uint64),
            ("resident_size_max", ctypes.c_uint64),
            ("user_time", TimeValue),
            ("system_time", TimeValue),
            ("policy", ctypes.c_int32),
            ("suspend_count", ctypes.c_int32),
        ]

    libc_path = ctypes.util.find_library("c")
    if libc_path is None:  # pragma: no cover - macOS always has libSystem
        msg = "cannot find the C library for task_info"
        raise OSError(msg)
    libc = ctypes.CDLL(libc_path)
    task = libc.mach_task_self()
    info = TaskBasicInfo()
    count = ctypes.c_uint32(ctypes.sizeof(info) // ctypes.sizeof(ctypes.c_uint32))
    mach_task_basic_info = 20
    result = libc.task_info(
        task,
        mach_task_basic_info,
        ctypes.byref(info),
        ctypes.byref(count),
    )
    if result != 0:  # pragma: no cover - depends on the host kernel
        msg = f"task_info failed with status {result}"
        raise OSError(msg)
    return int(info.resident_size)


def _status_kib_linux(field: str) -> int:
    """Return the value of one ``kB`` field of ``/proc/self/status`` in bytes."""
    prefix = f"{field}:"
    with Path("/proc/self/status").open(encoding="utf-8") as status_file:
        for line in status_file:
            if line.startswith(prefix):
                return int(line.split()[1]) * 1024
    msg = f"{field} is missing from /proc/self/status"
    raise OSError(msg)


def _current_rss_linux() -> int:
    """Return current resident bytes on Linux from ``/proc/self/status``."""
    return _status_kib_linux("VmRSS")


def current_rss_bytes() -> int:
    """Return the current resident memory of this process in bytes.

    Raises:
        OSError: the platform is not macOS or Linux, or its memory interface
            does not answer.
    """
    if sys.platform == "darwin":
        return _current_rss_darwin()
    if sys.platform.startswith("linux"):
        return _current_rss_linux()
    msg = f"unsupported platform: {sys.platform}"  # pragma: no cover - host-specific
    raise OSError(msg)


def peak_rss_bytes() -> int:
    """Return the peak resident memory of this process in bytes.

    The operating system keeps this high-water mark for the whole process,
    including the input read and the preparation of the starting object. macOS
    reports it in bytes through ``resource``. Linux reads ``VmHWM``, which is
    never below ``VmRSS``; ``ru_maxrss`` can lag behind the current reading by
    a few hundred KiB.
    """
    if sys.platform.startswith("linux"):
        return _status_kib_linux("VmHWM")
    return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


def run_memory(payload: dict[str, Any]) -> dict[str, object]:
    """Run one memory row and return the two byte values MEAS-013 requires.

    The input read, the starting object and a full collection precede the
    ``before`` reading. The outcome stays referenced until after the peak read,
    because an error or an object model is part of the measured memory.
    """
    contents = _read_inputs(payload["paths"])
    call = _operation_call(payload, contents)
    gc.collect()
    try:
        before = current_rss_bytes()
    except OSError as error:  # pragma: no cover - host-specific
        return _failed(error)
    try:
        outcome = call()
    except Exception as error:
        return _failed(error)
    peak = peak_rss_bytes()
    return {
        "outcome": "ok",
        "memory": {"beforeBytes": before, "peakBytes": peak},
        "_outcome": outcome,
    }


def validate_payload(payload: object) -> dict[str, Any]:
    """Validate the internal row argument and return it as a dictionary.

    The controller constructs this object. An unknown mode, operation, format,
    missing path, sample count or timestamp is a defect in the controller, so
    the caller exits non-zero rather than measuring an undefined row.
    """
    if not isinstance(payload, dict):
        msg = "row argument must be a JSON object"
        raise TypeError(msg)
    mode = payload.get("mode")
    operation = payload.get("operation")
    fmt = payload.get("format")
    if mode not in MODES:
        msg = f"unknown mode: {mode!r}"
        raise ValueError(msg)
    if operation not in OPERATIONS:
        msg = f"unknown operation: {operation!r}"
        raise ValueError(msg)
    if fmt not in FORMATS:
        msg = f"unknown format: {fmt!r}"
        raise ValueError(msg)
    if not isinstance(payload.get("input"), str):
        msg = "input must be a string"
        raise TypeError(msg)
    paths = payload.get("paths")
    if not isinstance(paths, dict) or not all(
        isinstance(key, str) and isinstance(value, str) for key, value in paths.items()
    ):
        msg = "paths must be an object of string paths"
        raise TypeError(msg)
    if payload["input"] not in paths:
        msg = f"paths has no entry for {payload['input']!r}"
        raise ValueError(msg)
    if operation == "resolve-profile" and "catalog" not in paths:
        msg = "paths has no catalog for resolve-profile"
        raise ValueError(msg)
    expected = payload.get("expected")
    if not isinstance(expected, dict):
        msg = "expected must be an object"
        raise TypeError(msg)
    samples = payload.get("samples")
    if mode == "time" and (
        not isinstance(samples, int)
        or isinstance(samples, bool)
        or samples < MIN_SAMPLES
    ):
        msg = "samples must be an integer of at least 10"
        raise TypeError(msg)
    if operation == "resolve-profile" and not isinstance(payload.get("timestamp"), str):
        msg = "timestamp must be a string"
        raise TypeError(msg)
    return payload


def run(payload: dict[str, Any]) -> dict[str, object]:
    """Run one validated row in its requested mode."""
    if payload["mode"] == "time":
        return run_time(payload)
    result = run_memory(payload)
    # Keep the outcome out of stdout. The controller reads the caller's object
    # model here so it cannot serialize an OSCAL document by accident.
    result.pop("_outcome", None)
    return result


def main(argv: Sequence[str] | None = None) -> int:
    """Read one row JSON argument, run the row, and print one JSON object."""
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        print("usage: perf_benchmark_row.py ROW_JSON", file=sys.stderr)
        return 1
    try:
        payload = validate_payload(json.loads(args[0]))
    except (ValueError, TypeError, json.JSONDecodeError) as error:
        print(f"perf_benchmark_row: {error}", file=sys.stderr)
        return 1
    result = run(payload)
    print(json.dumps(result, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
