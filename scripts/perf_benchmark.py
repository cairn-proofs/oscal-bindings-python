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

"""Run the OSCAL performance benchmark and write its result file.

The controller checks one detached clone of the benchmark at
``BENCHMARK_COMMIT`` and the input files that the clone names. It starts one
fresh ``perf_benchmark_row.py`` process for timing and another for memory of
each row, one at a time. It does not import the binding's parsers and holds no
OSCAL document.

The result is validated against ``schema/result.schema.json`` of the clone and
written atomically. A run takes several minutes and needs an idle host. It is
not a test and is not part of CI.

Usage::

    hatch run python scripts/perf_benchmark.py \
        --benchmark-dir /path/to/oscal-perf-benchmark-f39adf8
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess  # nosec B404 - runs git, sysctl, and the row process
import sys
import tempfile
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path
from typing import TYPE_CHECKING, Any

import jsonschema_rs
import yaml
from manifest import format_pointer
from spec_artifact import SPEC_ARTIFACT_VERSION

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

#: The benchmark commit whose rules this runner implements.
BENCHMARK_COMMIT = "f39adf8d0407f9a4105b5a822c42c2034d9cd4f1"
#: The release that defines the benchmark constraints (RSLT-013).
BENCHMARK_CONSTRAINTS_RELEASE = "0.14.0+oscal.1.2.3"
#: The timestamp that PROF-003 requires for the resolved profile.
TIMESTAMP = "2026-01-01T00:00:00Z"
#: The URI that resolves the relative imports of the benchmark profiles.
BASE_URI = "https://example.org/oscal/nist.gov/SP800-53/rev5/json/profile.json"
#: The default number of samples, and the minimum that the benchmark accepts.
DEFAULT_SAMPLES = 10
#: The operations and inputs that make the seven rows of each format.
ROW_OPERATIONS = (
    ("load", "catalog"),
    ("load-invalid", "catalog-invalid-early"),
    ("load-invalid", "catalog-invalid-late"),
    ("load-invalid", "catalog-invalid-many"),
    ("resolve-profile", "profile-low"),
    ("resolve-profile", "profile-moderate"),
    ("resolve-profile", "profile-high"),
)
#: The order in which rows run: valid loads, then invalid loads, then resolution.
_EXECUTION_PHASES = {"load": 0, "load-invalid": 1, "resolve-profile": 2}
#: The formats that the binding reads.
FORMATS = ("json", "yaml")
#: The repository root, from this file's location.
REPO_ROOT = Path(__file__).resolve().parent.parent
#: The row process, which runs from the same interpreter and locked environment.
ROW_SCRIPT = Path(__file__).resolve().parent / "perf_benchmark_row.py"
#: The default result file.
DEFAULT_OUTPUT = REPO_ROOT / "docs" / "perf-benchmark" / "oscal-bindings-python.json"
#: The width of the XY prefix that git status --porcelain writes.
_STATUS_PREFIX_WIDTH = 3


class RunnerError(RuntimeError):
    """A fatal controller error with the process exit code for the caller."""

    def __init__(self, message: str, *, exit_code: int = 1) -> None:
        """Set the message and the exit code (1 for a run failure, 2 for preflight)."""
        super().__init__(message)
        self.exit_code = exit_code


class PreflightError(RunnerError):
    """A check before the first row failed; no result file is written."""

    def __init__(self, message: str) -> None:
        """Preflight failures use the command-line error exit code 2."""
        super().__init__(message, exit_code=2)


def _git(repo: Path, *args: str) -> str:
    """Run git with constant arguments in ``repo`` and return standard output.

    Raises:
        PreflightError: git is not on the path, or the command failed.
    """
    git = shutil.which("git")
    if git is None:
        msg = "git is not on the PATH"
        raise PreflightError(msg)
    try:
        result = subprocess.run(  # noqa: S603  # nosec B603 - git path from shutil.which, constant arguments
            [git, "-C", str(repo), *args],
            capture_output=True,
            check=False,
        )
    except OSError as error:
        msg = f"cannot run git: {error}"
        raise PreflightError(msg) from error
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        msg = detail or f"git exited with status {result.returncode}"
        raise PreflightError(msg)
    return result.stdout.decode("utf-8", errors="replace")


def _changed_paths(status_lines: Sequence[str]) -> str:
    """Return the comma-separated paths of ``git status --porcelain`` lines."""
    return ", ".join(
        line[_STATUS_PREFIX_WIDTH:] if len(line) > _STATUS_PREFIX_WIDTH else line
        for line in status_lines
    )


def check_clone(
    benchmark_dir: Path,
    *,
    expected_commit: str = BENCHMARK_COMMIT,
) -> None:
    """Check the benchmark clone before any row starts.

    The clone must be at ``expected_commit`` and have no change to a tracked
    file. Ignored files, such as the prepared ``cache/``, do not count.

    Raises:
        PreflightError: the commit or a tracked file does not match. The
            message names both commits, or the changed files.
    """
    head = _git(benchmark_dir, "rev-parse", "HEAD").strip()
    if head != expected_commit:
        msg = f"benchmark clone is at {head}, expected {expected_commit}"
        raise PreflightError(msg)
    changed = _git(
        benchmark_dir,
        "status",
        "--porcelain",
        "--untracked-files=no",
    ).splitlines()
    if changed:
        msg = f"benchmark clone has changed tracked files: {_changed_paths(changed)}"
        raise PreflightError(msg)


def check_source(repo_root: Path = REPO_ROOT) -> str:
    """Return the commit of this repository after checking ``src/``.

    The result file names this commit, so an uncommitted change under ``src/``
    makes the run stop before the first row.

    Raises:
        PreflightError: a tracked file under ``src/`` has a change.
    """
    changed = _git(
        repo_root,
        "status",
        "--porcelain",
        "--untracked-files=no",
        "--",
        "src",
    ).splitlines()
    if changed:
        msg = f"source tree has uncommitted changes: {_changed_paths(changed)}"
        raise PreflightError(msg)
    return _git(repo_root, "rev-parse", "HEAD").strip()


def check_platform() -> None:
    """Stop on a platform for which the row process has no memory readers.

    Raises:
        PreflightError: the platform is not macOS or Linux.
    """
    if sys.platform == "darwin" or sys.platform.startswith("linux"):
        return
    msg = f"unsupported platform: {sys.platform}"
    raise PreflightError(msg)


def read_input_list(path: Path) -> dict[str, Any]:
    """Read ``inputs/inputs.json`` and return its object.

    Raises:
        PreflightError: the file cannot be read or is not a JSON object.
    """
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        msg = f"cannot read input list {path}: {error}"
        raise PreflightError(msg) from error
    if not isinstance(value, dict):
        msg = f"input list {path} is not a JSON object"
        raise PreflightError(msg)
    return value


def required_input_files(
    specs: Iterable[tuple[str, str]] = ROW_OPERATIONS,
) -> tuple[tuple[str, str], ...]:
    """Return each ``(input id, format)`` pair that the rows read.

    A resolution row reads its profile and the catalog in the same format. The
    result preserves the row order and has no duplicate pair.
    """
    required: list[tuple[str, str]] = []
    for operation, input_id in specs:
        needed = (
            (input_id, "catalog") if operation == "resolve-profile" else (input_id,)
        )
        for fmt in FORMATS:
            for name in needed:
                pair = (name, fmt)
                if pair not in required:
                    required.append(pair)
    return tuple(required)


def check_inputs(
    inputs_file: Path,
    inputs_dir: Path,
    needed: Iterable[tuple[str, str]],
) -> dict[tuple[str, str], Path]:
    """Check each named input file and return its path by input and format.

    The comparison uses the size and SHA-256 in the benchmark input list. Every
    failure is collected, so one message can name each missing or different
    file.

    Raises:
        PreflightError: the list has no entry for an input, a file is missing,
            or its size or hash differs.
    """
    input_list = read_input_list(inputs_file)
    entries = {
        entry.get("id"): entry
        for entry in input_list.get("inputs", [])
        if isinstance(entry, dict)
    }
    paths: dict[tuple[str, str], Path] = {}
    failures: list[str] = []
    for input_id, fmt in dict.fromkeys(needed):
        path = inputs_dir / f"{input_id}.{fmt}"
        entry = entries.get(input_id)
        listed = entry.get("files", {}).get(fmt) if isinstance(entry, dict) else None
        if not isinstance(listed, dict):
            failures.append(f"{path}: no entry in the input list")
            continue
        if not path.is_file():
            failures.append(f"{path}: missing")
            continue
        try:
            data = path.read_bytes()
        except OSError as error:
            failures.append(f"{path}: {error}")
            continue
        digest = hashlib.sha256(data).hexdigest()
        if len(data) != listed.get("bytes") or digest != listed.get("sha256"):
            failures.append(
                f"{path}: size {len(data)} and SHA-256 {digest} do not match "
                f"size {listed.get('bytes')} and SHA-256 {listed.get('sha256')}"
            )
            continue
        paths[(input_id, fmt)] = path
    if failures:
        msg = "input check failed:\n" + "\n".join(failures)
        raise PreflightError(msg)
    return paths


def row_payload(  # noqa: PLR0913 - the payload holds every input of one row
    operation: str,
    input_id: str,
    fmt: str,
    *,
    mode: str,
    paths: dict[tuple[str, str], Path],
    entries: dict[str, dict[str, Any]],
    samples: int,
) -> dict[str, Any]:
    """Build the JSON argument of one row process.

    The expected values come from the benchmark input list. A resolution row
    also names the catalog file in the row's format.
    """
    row_paths = {input_id: str(paths[(input_id, fmt)])}
    if operation == "resolve-profile":
        row_paths["catalog"] = str(paths[("catalog", fmt)])
    return {
        "mode": mode,
        "operation": operation,
        "format": fmt,
        "input": input_id,
        "paths": row_paths,
        "expected": entries[input_id]["expected"],
        "samples": samples,
        "timestamp": TIMESTAMP,
    }


def run_row(
    payload: dict[str, Any], *, row_script: Path = ROW_SCRIPT
) -> dict[str, Any]:
    """Start one row process and return its one JSON object.

    Raises:
        RunnerError: the process exits non-zero or writes no JSON object. The
            caller writes no result file.
    """
    try:
        result = subprocess.run(  # noqa: S603  # nosec B603 - sys.executable and the row script are fixed paths
            [sys.executable, str(row_script), json.dumps(payload)],
            capture_output=True,
            check=False,
        )
    except OSError as error:
        msg = f"cannot start row process: {error}"
        raise RunnerError(msg) from error
    stderr = result.stderr.decode("utf-8", errors="replace").strip()
    if result.returncode != 0:
        detail = f": {stderr}" if stderr else ""
        msg = f"row process exited with status {result.returncode}{detail}"
        raise RunnerError(msg)
    try:
        value = json.loads(result.stdout)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        msg = f"row process wrote no JSON object: {error}"
        raise RunnerError(msg) from error
    if not isinstance(value, dict):
        msg = "row process wrote a JSON value that is not an object"
        raise RunnerError(msg)
    return value


def declared_values(  # noqa: PLR0913 - the declaration names the pin and parser facts
    operation: str,
    fmt: str,
    *,
    pinned_version: str = SPEC_ARTIFACT_VERSION,
    constraints_release: str = BENCHMARK_CONSTRAINTS_RELEASE,
    errors_reported: int | None = None,
    yaml_version: str = yaml.__version__,
    with_libyaml: bool = bool(getattr(yaml, "__with_libyaml__", False)),
) -> dict[str, Any]:
    """Return the result fields that describe one successful row.

    These are the values of PBR-007, PBR-010 and PBR-008. A load declares the
    constraint manifest that the binding actually evaluates. A YAML row names
    the PyYAML build, because MEAS-012 does not select libyaml or the pure
    Python parser.
    """
    checks: dict[str, str] = {
        "structure": "full",
        "datatypes": "full",
    }
    if operation == "load":
        checks["duplicateKeys"] = "full"
        checks["constraints"] = (
            "full" if pinned_version == constraints_release else "partial"
        )
    elif operation == "load-invalid":
        checks["duplicateKeys"] = "none" if fmt == "json" else "full"
        checks["constraints"] = "none"
    else:
        checks["duplicateKeys"] = "full"
        checks["constraints"] = "none"

    declared: dict[str, Any] = {
        "checks": checks,
        "lazy": False,
        "threads": 1,
    }
    if operation == "load" and checks["constraints"] == "partial":
        declared["checksNote"] = (
            "The binding evaluates constraints.json of oscal-bindings-specs "
            f"{pinned_version}, not of v{constraints_release}. The entries that "
            "differ between the two releases are not evaluated as the benchmark "
            "release defines them."
        )
    if operation == "load-invalid":
        declared["errorMode"] = "all"
        if errors_reported is not None:
            declared["errorsReported"] = errors_reported
    if fmt == "yaml":
        parser = "with libyaml" if with_libyaml else "without libyaml"
        declared["outcomeNote"] = f"PyYAML {yaml_version}, {parser}"
    return declared


def apply_rejection_rule(rows: list[dict[str, Any]]) -> None:
    """Apply PBR-006 to the rows in place.

    A ``load-invalid`` row counts only when the valid ``load`` row of the same
    format passed. A rejected row otherwise becomes ``check-failed`` and keeps
    no timing, memory, or declared check values.
    """
    load_ok = {
        fmt: any(
            row.get("operation") == "load"
            and row.get("format") == fmt
            and row.get("outcome") == "ok"
            for row in rows
        )
        for fmt in FORMATS
    }
    for row in rows:
        if row.get("operation") != "load-invalid":
            continue
        fmt = row.get("format")
        if load_ok.get(fmt, False):
            continue
        identity = {
            key: row[key]
            for key in ("operation", "input", "format", "inputSha256")
            if key in row
        }
        row.clear()
        row.update(
            identity,
            outcome="check-failed",
            outcomeNote=f"The load row in {fmt} did not pass its check.",
        )


def cpu_name() -> str:
    """Return the host CPU name from the platform's native interface."""
    if sys.platform == "darwin":
        sysctl = shutil.which("sysctl")
        if sysctl is not None:
            try:
                result = subprocess.run(  # noqa: S603  # nosec B603 - sysctl path from shutil.which, constant arguments
                    [sysctl, "-n", "machdep.cpu.brand_string"],
                    capture_output=True,
                    check=False,
                )
            except OSError:
                result = None
            if result is not None and result.returncode == 0:
                name = result.stdout.decode("utf-8", errors="replace").strip()
                if name:
                    return name
    elif sys.platform.startswith("linux"):
        try:
            with Path("/proc/cpuinfo").open(encoding="utf-8") as cpuinfo:
                for line in cpuinfo:
                    if line.startswith("model name") and ":" in line:
                        return line.split(":", 1)[1].strip()
        except OSError:
            pass
    return platform.processor() or platform.machine() or "unknown"


def host_info() -> dict[str, Any]:
    """Return the OS, architecture, CPU, core count and memory of the host."""
    try:
        memory_bytes = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (OSError, ValueError):
        memory_bytes = 1
    return {
        "os": platform.platform(),
        "arch": platform.machine(),
        "cpu": cpu_name(),
        "cores": os.cpu_count() or 1,
        "memoryBytes": memory_bytes,
    }


def build_result(
    rows: list[dict[str, Any]],
    *,
    input_list: dict[str, Any],
    tool_commit: str,
    generated_at: datetime | None = None,
) -> dict[str, Any]:
    """Build the result object that the benchmark schema defines."""
    when = generated_at or datetime.now(UTC)
    return {
        "benchmarkVersion": input_list["benchmarkVersion"],
        "benchmarkCommit": BENCHMARK_COMMIT,
        "generatedAt": when.astimezone(UTC)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z"),
        "tool": {
            "name": "oscal-bindings",
            "version": metadata.version("oscal-bindings"),
            "url": "https://github.com/cairn-proofs/oscal-bindings-python",
            "commit": tool_commit,
        },
        "runtime": {
            "language": "Python",
            "version": (
                f"{platform.python_implementation()} {platform.python_version()}"
            ),
        },
        "host": host_info(),
        "results": rows,
    }


def validate_result(result: dict[str, Any], schema_path: Path) -> list[str]:
    """Return one message for each schema failure of ``result``.

    An empty list means that the result conforms. Each message gives the
    instance path and the error text from ``jsonschema_rs``.
    """
    try:
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        return [f"cannot read result schema {schema_path}: {error}"]
    validator = jsonschema_rs.validator_for(schema)
    failures = []
    for error in validator.iter_errors(result):
        pointer = format_pointer(list(error.instance_path)).removeprefix("#")
        failures.append(f"result{pointer}: {error.message}")
    return failures


def write_result(path: Path, result: dict[str, Any]) -> None:
    """Write ``result`` to ``path`` atomically with a final line feed.

    The temporary file is in the destination directory, so ``os.replace`` is
    atomic on the same file system. A failed write removes the temporary file
    and leaves any earlier result at ``path`` in place.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(result, handle, indent=2)
            handle.write("\n")
        temporary.replace(path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def _milliseconds(value: object) -> str:
    """Format one millisecond value for the Markdown table."""
    return f"{value:.3f}" if isinstance(value, int | float) else "-"


def _megabytes(value: object) -> str:
    """Format a byte count as MiB for the Markdown table."""
    return f"{value / (1024 * 1024):.1f}" if isinstance(value, int) else "-"


def print_table(rows: Sequence[dict[str, Any]]) -> None:
    """Print the Markdown table that the performance document reproduces."""
    print(
        "| Operation | Input | Format | Outcome | Constraints | "
        "First call (ms) | Median (ms) | Before (MiB) | Peak (MiB) |"
    )
    print("|---|---|---|---|---|---:|---:|---:|---:|")
    for row in rows:
        checks = row.get("checks")
        constraints = (
            checks.get("constraints", "-") if isinstance(checks, dict) else "-"
        )
        memory = row.get("memory")
        before = memory.get("beforeBytes") if isinstance(memory, dict) else None
        peak = memory.get("peakBytes") if isinstance(memory, dict) else None
        print(
            f"| {row['operation']} | {row['input']} | {row['format']} | "
            f"{row['outcome']} | {constraints} | "
            f"{_milliseconds(row.get('firstCallMs'))} | "
            f"{_milliseconds(row.get('medianMs'))} | "
            f"{_megabytes(before)} | {_megabytes(peak)} |"
        )


def _entries_by_id(input_list: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Return the entries of the benchmark input list by id."""
    return {
        entry["id"]: entry
        for entry in input_list.get("inputs", [])
        if isinstance(entry, dict) and isinstance(entry.get("id"), str)
    }


def _samples_argument(value: str) -> int:
    """Parse ``--samples`` and reject a count below the benchmark minimum."""
    try:
        samples = int(value)
    except ValueError as error:
        msg = "samples must be an integer"
        raise argparse.ArgumentTypeError(msg) from error
    if samples < DEFAULT_SAMPLES:
        msg = "samples must be at least 10"
        raise argparse.ArgumentTypeError(msg)
    return samples


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    """Parse the controller command line."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--benchmark-dir",
        type=Path,
        required=True,
        help="the detached clone of the benchmark at BENCHMARK_COMMIT",
    )
    parser.add_argument(
        "--inputs-dir",
        type=Path,
        default=None,
        help="the prepared input directory (default: BENCHMARK_DIR/cache)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=(
            "the result file (default: docs/perf-benchmark/oscal-bindings-python.json)"
        ),
    )
    parser.add_argument(
        "--samples",
        type=_samples_argument,
        default=DEFAULT_SAMPLES,
        help="the number of samples per row, at least 10 (default: 10)",
    )
    return parser.parse_args(argv)


def _complete_row(
    measured: dict[str, Any],
    operation: str,
    input_id: str,
    fmt: str,
    *,
    entries: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Add the input hash and the declared values to a measured row."""
    result: dict[str, Any] = {
        "operation": operation,
        "input": input_id,
        "format": fmt,
        "inputSha256": entries[input_id]["files"][fmt]["sha256"],
        **measured,
    }
    if result.get("outcome") == "ok":
        result.update(
            declared_values(
                operation,
                fmt,
                errors_reported=(
                    result.get("errorsReported")
                    if operation == "load-invalid"
                    else None
                ),
            )
        )
    return result


def main(argv: Sequence[str] | None = None) -> int:
    """Run the benchmark and write the result file, returning an exit code."""
    args = _parse_args(argv)
    benchmark_dir = args.benchmark_dir.resolve()
    inputs_dir = (
        args.inputs_dir.resolve()
        if args.inputs_dir is not None
        else benchmark_dir / "cache"
    )
    inputs_file = benchmark_dir / "inputs" / "inputs.json"
    schema_path = benchmark_dir / "schema" / "result.schema.json"

    try:
        check_platform()
        check_clone(benchmark_dir)
        tool_commit = check_source()
        input_list = read_input_list(inputs_file)
        entries = _entries_by_id(input_list)
        paths = check_inputs(
            inputs_file,
            inputs_dir,
            required_input_files(),
        )
    except PreflightError as error:
        print(f"perf_benchmark: {error}", file=sys.stderr)
        return error.exit_code

    measured: dict[tuple[str, str, str], dict[str, Any]] = {}
    specs = [
        (operation, input_id, fmt)
        for operation, input_id in ROW_OPERATIONS
        for fmt in FORMATS
    ]
    execution_order = sorted(
        specs,
        key=lambda spec: _EXECUTION_PHASES[spec[0]],
    )
    try:
        for operation, input_id, fmt in execution_order:
            payload = row_payload(
                operation,
                input_id,
                fmt,
                mode="time",
                paths=paths,
                entries=entries,
                samples=args.samples,
            )
            timed = run_row(payload)
            if timed.get("outcome") == "ok":
                memory_payload = dict(payload, mode="memory")
                memory = run_row(memory_payload)
                if memory.get("outcome") == "ok":
                    timed["memory"] = memory["memory"]
                else:
                    timed = {
                        "outcome": "check-failed",
                        "outcomeNote": memory.get(
                            "outcomeNote",
                            "the memory process failed",
                        ),
                    }
            measured[(operation, input_id, fmt)] = timed
            print(
                f"{operation} {input_id} {fmt}: {timed.get('outcome')}",
                file=sys.stderr,
            )
    except RunnerError as error:
        print(f"perf_benchmark: {error}", file=sys.stderr)
        return error.exit_code

    rows = [
        _complete_row(
            measured[(operation, input_id, fmt)],
            operation,
            input_id,
            fmt,
            entries=entries,
        )
        for operation, input_id, fmt in specs
    ]
    apply_rejection_rule(rows)
    result = build_result(rows, input_list=input_list, tool_commit=tool_commit)
    failures = validate_result(result, schema_path)
    if failures:
        for failure in failures:
            print(f"perf_benchmark: {failure}", file=sys.stderr)
        return 1
    try:
        write_result(args.output, result)
    except OSError as error:
        print(f"perf_benchmark: cannot write {args.output}: {error}", file=sys.stderr)
        return 1
    print_table(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
