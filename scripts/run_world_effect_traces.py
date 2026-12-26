#!/usr/bin/env python3
"""Capture actual line-read executions and check them against Mumei world profiles."""

from __future__ import annotations

import argparse
import errno
import itertools
import json
import os
import selectors
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from evidence_containment import (
    OverwriteConflict,
    SymlinkTargetRefused,
    atomic_replace_bytes,
    output_root_problem,
    path_has_symlink_component,
    read_source_problem,
    write_target_problems,
)

SCRIPT = Path(__file__).resolve()
ROOT = SCRIPT.parents[1]
SCENARIO_DIR = ROOT / "scenarios" / "world_effect_traces"
DEFAULT_BIN = ROOT.parent / "mumei" / "target" / "debug" / "mumei"
PREMISE = "io.trace-capture-fidelity"
REQUEST = "file_line_read_request"
RESPONSE = "file_line_read_response"
INTERNAL = "internal_state_transition"
BOUNDARY = (
    "finite runtime observation only: checked means this trace satisfies the declared narrow profile, "
    "not that all executions satisfy it deductively; profile-external behavior, OS/filesystem semantics, "
    "runtime capture completeness, loader behavior and producer authenticity remain outside the check "
    "unless separately evidenced"
)
TIMEOUT = 15
MAX_JSON_BYTES = 65_536
TRACE_NAMES = ("ideal", "error", "kill", "incomplete_capture")
LOG_NAME = "kill-events.jsonl"
REPORT_NAME = "world_effect_trace_checks.json"


def trace_name(world: str) -> str:
    return f"world_{world}_trace.json"


def json_bytes(value: dict) -> bytes:
    return (json.dumps(value, indent=2, allow_nan=False) + "\n").encode("utf-8")


def read_bounded_bytes(path: Path) -> bytes:
    if problem := read_source_problem(path):
        raise ValueError(problem)
    with path.open("rb") as source:
        data = source.read(MAX_JSON_BYTES + 1)
    if len(data) > MAX_JSON_BYTES:
        raise ValueError(f"{path.name} exceeds the JSON byte limit")
    return data


def read_lines(
    path: Path,
    emit: Callable[[dict], None],
    *,
    induce_read_error: bool = False,
    before_second_read: Callable[[], None] | None = None,
) -> str:
    sequence = itertools.count(1)

    def event(kind: str, request_id: str | None, *, arguments=None, result=None) -> None:
        internal = kind == INTERNAL
        emit({
            "sequence": next(sequence),
            "kind": kind,
            "visibility": "internal" if internal else "observable",
            "effect": "internal" if internal else "file_line_read",
            "request_id": request_id,
            "arguments": arguments,
            "result": result,
        })

    with path.open("rb", buffering=0) as source:
        for index in itertools.count(1):
            request_id = f"r{index}"
            event(REQUEST, request_id, arguments={"path": path.name})
            if index == 2 and before_second_read is not None:
                before_second_read()
            if index == 2 and induce_read_error:
                # Use a write-only descriptor on the same file so readline
                # reaches the kernel and returns EBADF rather than a stubbed error.
                with os.fdopen(os.open(path, os.O_WRONLY), "rb", buffering=0) as unreadable:
                    try:
                        unreadable.readline()
                    except OSError as exc:
                        if exc.errno != errno.EBADF:
                            raise
                        event(RESPONSE, request_id, result={"status": "error", "error": "EBADF"})
                        return "abnormal"
                raise RuntimeError("the write-only descriptor unexpectedly allowed a read")
            line = source.readline(MAX_JSON_BYTES + 1)
            if len(line) > MAX_JSON_BYTES:
                raise ValueError("input line exceeds the trace byte limit")
            if not line:
                event(RESPONSE, request_id, result={"status": "eof"})
                return "normal"
            event(INTERNAL, None, arguments={"note": "stored line returned by the read"})
            event(RESPONSE, request_id, result={"status": "ok", "line": line.removesuffix(b"\n").decode("utf-8")})


def kill_worker(path: Path, log_path: Path) -> None:
    if ".." in path.parts:
        raise ValueError("parent traversal is not supported in worker input paths")
    if problem := read_source_problem(path):
        raise ValueError(problem)
    if ".." in log_path.parts or path_has_symlink_component(log_path.absolute()):
        raise ValueError("kill worker log path has traversal or symlink components")
    fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_APPEND, 0o600)
    with os.fdopen(fd, "ab") as log:
        def emit(event: dict) -> None:
            log.write(json.dumps(event, allow_nan=False).encode("utf-8") + b"\n")
            log.flush()

        def await_kill() -> None:
            # A flushed request precedes the readiness byte. The worker cannot
            # read or respond to r2 while the parent holds the pipe open.
            sys.stdout.buffer.write(b"R")
            sys.stdout.buffer.flush()
            sys.stdin.buffer.read(1)
            raise RuntimeError("kill barrier was released without SIGKILL")

        read_lines(path, emit, before_second_read=await_kill)
    raise RuntimeError("kill worker did not reach the boundary")


def capture_kill(path: Path, log_path: Path) -> tuple[bytes, int]:
    # The process context closes both pipes and reaps the worker after cleanup.
    with subprocess.Popen(
        [sys.executable, str(SCRIPT), "--kill-worker", str(path), str(log_path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    ) as worker:
        try:
            with selectors.PollSelector() as readiness:
                readiness.register(worker.stdout, selectors.EVENT_READ)
                ready = readiness.select(TIMEOUT)
            if not ready or worker.stdout.read(1) != b"R":
                raise RuntimeError("kill worker did not signal the flushed r2 boundary")
            os.kill(worker.pid, signal.SIGKILL)
            returncode = worker.wait(timeout=TIMEOUT)
        finally:
            if worker.poll() is None:
                worker.kill()
        if returncode != -signal.SIGKILL:
            raise RuntimeError(f"kill worker exited with {returncode}, not SIGKILL")
    return read_bounded_bytes(log_path), returncode


def trace(world: str, events: list[dict], termination: str, detail: str | None = None) -> dict:
    return {
        "schema_version": "mumei.effect-trace/v1",
        "trace_id": f"world-{world}-live-line-read",
        "subject": {"kind": "instrumented_python", "identity": "world_effect_traces/read_lines"},
        "capture": {
            "observation_kind": "finite_runtime_observation",
            "runtime_observed": True,
            "capture_complete": termination != "incomplete_capture",
            "producer": SCRIPT.name,
        },
        "events": events,
        "termination": {"kind": termination, "detail": detail},
        "boundary": BOUNDARY,
    }


def capture_traces(work: Path) -> tuple[dict[str, dict], bytes, int]:
    path = work / "input.txt"
    path.write_bytes("first\n終\n".encode("utf-8"))
    traces = {}
    for world in ("ideal", "error"):
        events: list[dict] = []
        termination = read_lines(path, events.append, induce_read_error=world == "error")
        traces[world] = trace(world, events, termination)
    log, returncode = capture_kill(path, work / LOG_NAME)
    events = [json.loads(line) for line in log.splitlines()]
    if [(e["kind"], e["request_id"]) for e in events] != [
        (REQUEST, "r1"), (INTERNAL, None), (RESPONSE, "r1"), (REQUEST, "r2"),
    ]:
        raise RuntimeError("kill event log does not match the flushed r2 boundary")
    traces["kill"] = trace("kill", events, "external_intervention", "worker exited on SIGKILL after request r2")
    traces["incomplete_capture"] = trace(
        "incomplete_capture", traces["ideal"]["events"], "incomplete_capture",
        "synthetic capture-metadata control derived from the ideal run",
    )
    return traces, log, returncode


@dataclass(frozen=True)
class Check:
    trace: str
    profile: str
    status: str
    projected: bool = True
    terminal: bool = False
    failures: tuple[str, ...] = ()
    uncovered: tuple[str, str] | None = None


ABORTED = ("aborted", "incomplete_execution")
KILL_FAILURES = ("world_uncovered_responses", "external_intervention")
TERMINAL_KILL = "kill_prefix_terminal_postconditions"
CHECKS = (
    Check("ideal", "ideal", "checked", terminal=True),
    Check("error", "error", "checked"),
    Check("kill", "kill", "unchecked", failures=KILL_FAILURES, uncovered=ABORTED),
    Check("error", "ideal", "inconsistent", failures=("world_uncovered_responses", "abnormal_termination"),
          uncovered=("error_response", "model_unsupported")),
    Check("kill", "kill_with_postconditions", "inconsistent", failures=(TERMINAL_KILL, *KILL_FAILURES),
          uncovered=ABORTED),
    Check("kill", "ideal", "inconsistent",
          failures=(TERMINAL_KILL, "world_scheduler_mismatch", *KILL_FAILURES), uncovered=ABORTED),
    Check("ideal", "unspecified_resources", "unchecked", failures=("world_resources_unspecified",)),
    Check("incomplete_capture", "ideal", "unchecked", projected=False, failures=("capture_incomplete",)),
)
OBSERVED = {
    "ideal": ((1, "request"), (3, "commit"), (4, "request"), (6, "commit"), (7, "request"), (8, "commit")),
    "error": ((1, "request"), (3, "commit"), (4, "request"), (5, "error_response")),
    "kill": ((1, "request"), (3, "commit"), (4, "request")),
}


def run_checker(command: list[str]) -> tuple[int, bytes]:
    deadline = time.monotonic() + TIMEOUT
    chunks = bytearray()
    with subprocess.Popen(
        command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    ) as checker:
        try:
            with selectors.PollSelector() as output:
                output.register(checker.stdout, selectors.EVENT_READ)
                while True:
                    remaining_time = deadline - time.monotonic()
                    if remaining_time <= 0 or not output.select(remaining_time):
                        raise TimeoutError("Mumei checker timed out")
                    chunk = os.read(checker.stdout.fileno(), MAX_JSON_BYTES + 1 - len(chunks))
                    if not chunk:
                        break
                    chunks.extend(chunk)
                    if len(chunks) > MAX_JSON_BYTES:
                        raise ValueError("Mumei checker stdout exceeds the JSON byte limit")
            return checker.wait(timeout=max(0, deadline - time.monotonic())), bytes(chunks)
        finally:
            if checker.poll() is None:
                checker.kill()


def check_trace(binary: Path, work: Path, check: Check, captured: dict) -> dict:
    profile_path = SCENARIO_DIR / "profiles" / f"world_{check.profile}_profile.json"
    profile = json.loads(read_bounded_bytes(profile_path))
    exit_code, stdout = run_checker(
        [str(binary), "evidence", "check-effect-trace", str(work / trace_name(check.trace)),
         "--profile", str(profile_path), "--json"],
    )
    try:
        report = json.loads(stdout)
    except ValueError:
        raise ValueError(f"Mumei did not emit a JSON check report (exit {exit_code})") from None
    expected_exit = {"checked": 0, "inconsistent": 1, "unchecked": 3}[check.status]
    expected_world = {
        "parameters": profile["world"],
        "environment_premise_ids": [PREMISE],
        "projection_available": check.projected,
        "observed_effects": [
            {"sequence": seq, "kind": kind} for seq, kind in OBSERVED.get(check.trace, ())
        ],
        "uncovered_responses": (
            [{"request_sequence": 4, "kind": check.uncovered[0], "classification": check.uncovered[1]}]
            if check.uncovered else []
        ),
        "terminal_postconditions_evaluated": check.terminal,
    }
    events = captured["events"]
    observable_count = sum(event["visibility"] == "observable" for event in events)
    expected = {
        "schema_version": "mumei.effect-trace-check/v1",
        "trace_id": captured["trace_id"],
        "profile_id": profile["profile_id"],
        "status": check.status,
        "runtime_observation_present": True,
        "proof_relationship": "finite_runtime_observation_not_deductive_proof",
        "total_event_count": len(events),
        "observable_event_count": observable_count,
        "internal_event_count": len(events) - observable_count,
        "boundary": BOUNDARY,
        "world": expected_world,
    }
    failures = report.pop("failures", None) if isinstance(report, dict) else None
    if (
        exit_code != expected_exit
        or json.dumps(report, sort_keys=True) != json.dumps(expected, sort_keys=True)
        or not isinstance(failures, list)
        or not all(
            isinstance(item, dict) and item.keys() == {"kind", "detail"}
            and isinstance(item["kind"], str) and isinstance(item["detail"], str)
            for item in failures
        )
        or sorted(item["kind"] for item in failures) != sorted(check.failures)
    ):
        raise ValueError(f"unexpected Mumei diagnostic for trace {check.trace} with profile {check.profile}")
    report["failures"] = failures
    return {"trace": check.trace, "profile": check.profile, "exit_code": exit_code, "report": report}


def run(binary: Path, output: Path) -> dict:
    if ".." in output.parts:
        raise ValueError("parent traversal is not supported in output paths")
    output = output.absolute()
    if problem := output_root_problem(output):
        raise ValueError(problem)
    for name in (*(trace_name(world) for world in TRACE_NAMES), LOG_NAME, REPORT_NAME):
        if problems := write_target_problems(output, name):
            raise ValueError(problems[0])
        target = output / name
        if target.exists() and not target.is_file():
            raise ValueError(f"output artifact exists and is not a regular file: {name}")
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise ValueError("Mumei binary is missing or not executable; set --mumei-bin or MUMEI_BIN")
    with tempfile.TemporaryDirectory(prefix="mumei-world-effect-traces-") as directory:
        # Canonicalize only our private workspace, not caller-supplied paths.
        work = Path(directory).resolve(strict=True)
        traces, log, returncode = capture_traces(work)
        trace_files = {trace_name(world): json_bytes(captured) for world, captured in traces.items()}
        for name, data in trace_files.items():
            atomic_replace_bytes(work / name, data)
        checks = [check_trace(binary.absolute(), work, check, traces[check.trace]) for check in CHECKS]
    report = {
        "checks_matched": len(checks),
        "kill_worker_returncode": returncode,
        "environment_premise_ids": [PREMISE],
        "boundary": BOUNDARY,
        "checks": checks,
    }
    for name, data in {**trace_files, LOG_NAME: log, REPORT_NAME: json_bytes(report)}.items():
        atomic_replace_bytes(output / name, data)
    return report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mumei-bin", type=Path, help="Mumei executable (defaults to MUMEI_BIN or the sibling debug binary)")
    parser.add_argument("--output-dir", type=Path, help="Directory for traces, kill log, and check report (required for scenario runs)")
    parser.add_argument("--kill-worker", nargs=2, type=Path, help=argparse.SUPPRESS)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if not args.kill_worker and args.output_dir is None:
        parser.error("--output-dir is required")
    try:
        if args.kill_worker:
            kill_worker(*args.kill_worker)
        binary = args.mumei_bin or Path(os.environ.get("MUMEI_BIN", DEFAULT_BIN))
        report = run(binary, args.output_dir)
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired, OverwriteConflict,
            SymlinkTargetRefused) as exc:
        print(f"World effect trace scenario could not run: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"checks_matched": report["checks_matched"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
