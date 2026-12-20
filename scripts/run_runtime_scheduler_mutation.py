#!/usr/bin/env python3
"""Run and display deterministic runtime scheduler & mutation test results (#2071).

Compiles `runtime/mumei_runtime.c` with `-DMUMEI_RUNTIME_TEST_HOOKS` against
`tests/fixtures/runtime_scheduler_harness.c` from the sibling `mumei` repo,
executes representative baseline schedules and predefined fault fixtures in
isolated subprocesses under a finite wall-clock protection budget, and writes
a `mumei.runtime-scheduler-report/v1` JSON report.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "mumei.runtime-scheduler-report/v1"
BOUNDARY_STATEMENT = (
    "Finite deterministic schedule replay and isolated subprocess fault-injection "
    "sensitivity only; wall-clock budgets guard against stalled test processes and "
    "are not a liveness proof. Production builds omit MUMEI_RUNTIME_TEST_HOOKS."
)
DEFAULT_BUDGET_MS = 1500
STALL_FAULT_BUDGET_MS = 400

BASELINE_CASES: tuple[tuple[str, int], ...] = (
    ("blocked_recv_woken_by_cancel", 1),
    ("cancelled_recv_preserves_queued_value", 1),
    ("blocked_send_woken_by_cancel", 1),
    ("blocked_recv_woken_by_send", 1),
    ("blocked_group_wait_woken_by_cancel", 1),
    ("blocked_group_wait_woken_by_complete", 1),
    ("any_group_winner_race_and_join", 0),
    ("any_group_winner_race_and_join", 1),
    ("nested_group_cancel_wakes_blocked_child", 1),
)

FAULT_CASES: tuple[tuple[str, int, str, str], ...] = (
    ("blocked_recv_woken_by_cancel", 1, "drop_cancel_chan_broadcast", "incomplete_execution"),
    ("blocked_send_woken_by_cancel", 1, "drop_cancel_chan_broadcast", "incomplete_execution"),
    ("nested_group_cancel_wakes_blocked_child", 1, "drop_cancel_chan_broadcast", "incomplete_execution"),
    ("blocked_group_wait_woken_by_cancel", 1, "drop_cancel_group_broadcast", "incomplete_execution"),
    ("cancelled_recv_preserves_queued_value", 1, "cancel_consumes_queued_value", "assertion_failed"),
    ("any_group_winner_race_and_join", 0, "complete_allows_double_winner", "assertion_failed"),
    ("any_group_winner_race_and_join", 1, "complete_allows_double_winner", "assertion_failed"),
    ("blocked_recv_woken_by_send", 1, "drop_send_wakeup", "incomplete_execution"),
    ("blocked_group_wait_woken_by_complete", 1, "drop_complete_signal", "incomplete_execution"),
)


def parse_harness_stdout(stdout: str) -> tuple[list[str], str | None, bool]:
    call_path: list[str] = []
    assert_fail: str | None = None
    saw_completed = False
    for line in stdout.splitlines():
        if line.startswith("EVENT "):
            call_path.append(line[len("EVENT "):])
        elif line.startswith("ASSERT_FAIL "):
            assert_fail = line[len("ASSERT_FAIL "):]
        elif line == "RESULT completed=1 assertions_passed=1":
            saw_completed = True
    return call_path, assert_fail, saw_completed


def run_isolated_case(
    binary: Path,
    schedule: str,
    seed: int,
    fault: str,
    budget_ms: int,
) -> dict[str, Any]:
    try:
        proc = subprocess.run(
            [str(binary), schedule, str(seed), fault],
            capture_output=True,
            text=True,
            timeout=budget_ms / 1000.0,
            check=False,
        )
        stdout = proc.stdout or ""
        stderr = (proc.stderr or "").strip()
        call_path, assert_fail, saw_completed = parse_harness_stdout(stdout)
        if proc.returncode == 0 and saw_completed:
            outcome = "completed"
            incomplete = False
            reason = "completed"
            detail = None
        elif proc.returncode == 2:
            outcome = "assertion_failed"
            incomplete = False
            reason = "assertion_failed"
            detail = assert_fail or stderr or "assertion failed"
        else:
            outcome = "incomplete_execution"
            incomplete = True
            reason = "signal_terminated"
            detail = f"unexpected exit code {proc.returncode}: {stderr}".strip()
    except subprocess.TimeoutExpired as exc:
        raw_out = exc.stdout or ""
        stdout = raw_out.decode("utf-8", errors="replace") if isinstance(raw_out, bytes) else raw_out
        call_path, _, _ = parse_harness_stdout(stdout)
        outcome = "incomplete_execution"
        incomplete = True
        reason = "budget_exceeded"
        detail = (
            f"wall-clock test protection budget ({budget_ms}ms) exceeded "
            f"with {len(call_path)} recorded events"
        )

    return {
        "schedule": schedule,
        "seed": seed,
        "fault": fault,
        "outcome": outcome,
        "incomplete_execution": incomplete,
        "termination_reason": reason,
        "budget_ms": budget_ms,
        "call_path": call_path,
        "failure_detail": detail,
        "distinguished_from_baseline": None,
    }


def compile_harness(mumei_repo: Path, workdir: Path) -> Path:
    runtime_c = mumei_repo / "runtime" / "mumei_runtime.c"
    harness_c = mumei_repo / "tests" / "fixtures" / "runtime_scheduler_harness.c"
    if not runtime_c.is_file() or not harness_c.is_file():
        raise FileNotFoundError(
            f"Missing runtime harness sources under {mumei_repo}: {runtime_c}, {harness_c}"
        )
    binary = workdir / "runtime_scheduler_harness"
    cmd = [
        "cc",
        "-std=c11",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-pthread",
        "-DMUMEI_RUNTIME_TEST_HOOKS",
        str(runtime_c),
        str(harness_c),
        "-o",
        str(binary),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"Failed to compile runtime harness:\n{proc.stderr}")
    return binary


def run_suite(
    binary: Path,
    baseline_cases: tuple[tuple[str, int], ...] = BASELINE_CASES,
    fault_cases: tuple[tuple[str, int, str, str], ...] = FAULT_CASES,
) -> tuple[dict[str, Any], int]:
    runs: list[dict[str, Any]] = []
    baseline_ok = 0
    all_passed = True

    for schedule, seed in baseline_cases:
        rec = run_isolated_case(binary, schedule, seed, "none", DEFAULT_BUDGET_MS)
        if rec["outcome"] == "completed" and rec["call_path"]:
            baseline_ok += 1
        else:
            all_passed = False
        runs.append(rec)

    fault_distinguished = 0
    fault_incomplete = 0
    fault_assertion_failures = 0

    for schedule, seed, fault, expected_outcome in fault_cases:
        budget = STALL_FAULT_BUDGET_MS if expected_outcome == "incomplete_execution" else DEFAULT_BUDGET_MS
        rec = run_isolated_case(binary, schedule, seed, fault, budget)
        distinguished = rec["outcome"] != "completed"
        rec["distinguished_from_baseline"] = distinguished
        if distinguished:
            fault_distinguished += 1
        if rec["incomplete_execution"]:
            fault_incomplete += 1
        if rec["outcome"] == "assertion_failed":
            fault_assertion_failures += 1
        expected_reason = (
            "budget_exceeded"
            if expected_outcome == "incomplete_execution"
            else expected_outcome
        )
        if (
            rec["outcome"] != expected_outcome
            or rec["termination_reason"] != expected_reason
            or not rec["call_path"]
        ):
            all_passed = False
        runs.append(rec)

    report = {
        "schema_version": SCHEMA_VERSION,
        "boundary": BOUNDARY_STATEMENT,
        "runs": runs,
        "summary": {
            "baseline_total": len(baseline_cases),
            "baseline_completed": baseline_ok,
            "fault_total": len(fault_cases),
            "fault_distinguished": fault_distinguished,
            "fault_incomplete_executions": fault_incomplete,
            "fault_assertion_failures": fault_assertion_failures,
        },
    }
    return report, (0 if all_passed else 1)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mumei-repo",
        type=Path,
        default=None,
        help="Path to the sibling mumei repository (defaults to MUMEI_REPO or ../mumei).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional path to write the JSON report.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    mumei_repo = args.mumei_repo or Path(
        os.environ.get("MUMEI_REPO", str(Path(__file__).resolve().parents[2] / "mumei"))
    )

    with tempfile.TemporaryDirectory(prefix="mumei_sched_demo_") as tmp:
        binary = compile_harness(mumei_repo, Path(tmp))
        report, code = run_suite(binary)

    rendered = json.dumps(report, indent=2) + "\n"
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    sys.stdout.write(rendered)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
