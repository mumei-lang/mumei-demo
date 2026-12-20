"""Tests for the deterministic runtime scheduler & mutation scenario (#2071)."""
from __future__ import annotations

import json
import os
import stat
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_scenario_contracts as contracts  # noqa: E402
import run_runtime_scheduler_mutation as runner  # noqa: E402

SCENARIO_DIR = ROOT / "scenarios" / "runtime_scheduler_mutation"
SCENARIO_PATH = SCENARIO_DIR / "scenario.json"


def _write_mock_harness(path: Path) -> Path:
    script = """#!/usr/bin/env python3
import sys, time
schedule, seed, fault = sys.argv[1], sys.argv[2], sys.argv[3]
print(f"META schedule={schedule} seed={seed} fault={fault}", flush=True)
print("EVENT wait_chan_recv_enter(target=0,detail=0)", flush=True)
if fault == "none":
    print("EVENT wait_chan_recv_exit(target=0,detail=0)", flush=True)
    print("RESULT completed=1 assertions_passed=1", flush=True)
    sys.exit(0)
if fault == "assert_fault":
    print("ASSERT_FAIL queued value lost", flush=True)
    sys.exit(2)
if fault == "stall_fault":
    print("EVENT group_cancel_start(target=1,detail=0)", flush=True)
    time.sleep(5)
    sys.exit(0)
sys.exit(1)
"""
    path.write_text(script, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def test_scenario_contract_is_valid() -> None:
    errors = contracts._check_file(SCENARIO_PATH)
    assert errors == []


def test_runner_records_seed_call_path_and_incomplete_execution(tmp_path: Path) -> None:
    mock_bin = _write_mock_harness(tmp_path / "mock_harness.py")
    report, code = runner.run_suite(
        mock_bin,
        baseline_cases=(("sched_a", 7),),
        fault_cases=(
            ("sched_a", 7, "assert_fault", "assertion_failed"),
            ("sched_a", 7, "stall_fault", "incomplete_execution"),
        ),
    )
    assert code == 0
    assert report["schema_version"] == runner.SCHEMA_VERSION
    assert "not a liveness proof" in report["boundary"]
    assert report["summary"] == {
        "baseline_total": 1,
        "baseline_completed": 1,
        "fault_total": 2,
        "fault_distinguished": 2,
        "fault_incomplete_executions": 1,
        "fault_assertion_failures": 1,
    }

    baseline, asserted, stalled = report["runs"]
    assert baseline["seed"] == 7
    assert baseline["outcome"] == "completed"
    assert baseline["incomplete_execution"] is False
    assert baseline["distinguished_from_baseline"] is None

    assert asserted["outcome"] == "assertion_failed"
    assert asserted["incomplete_execution"] is False
    assert asserted["distinguished_from_baseline"] is True
    assert asserted["failure_detail"] == "queued value lost"

    assert stalled["outcome"] == "incomplete_execution"
    assert stalled["incomplete_execution"] is True
    assert stalled["termination_reason"] == "budget_exceeded"
    assert stalled["distinguished_from_baseline"] is True
    assert "wait_chan_recv_enter(target=0,detail=0)" in stalled["call_path"]
    assert "group_cancel_start(target=1,detail=0)" in stalled["call_path"]


def test_runner_exits_nonzero_when_fault_is_not_distinguished(tmp_path: Path) -> None:
    mock_bin = _write_mock_harness(tmp_path / "mock_harness.py")
    report, code = runner.run_suite(
        mock_bin,
        baseline_cases=(("sched_a", 1),),
        fault_cases=(("sched_a", 1, "none", "assertion_failed"),),
    )
    assert code == 1
    assert report["summary"]["fault_distinguished"] == 0


def test_runner_classifies_unexpected_exit_as_incomplete_execution(tmp_path: Path) -> None:
    mock_bin = _write_mock_harness(tmp_path / "mock_harness.py")
    rec = runner.run_isolated_case(mock_bin, "sched_a", 3, "unknown_fault", 500)
    assert rec["outcome"] == "incomplete_execution"
    assert rec["incomplete_execution"] is True
    assert rec["termination_reason"] == "signal_terminated"
    assert "unexpected exit code 1" in (rec["failure_detail"] or "")

    _, code = runner.run_suite(
        mock_bin,
        baseline_cases=(("sched_a", 3),),
        fault_cases=(("sched_a", 3, "unknown_fault", "incomplete_execution"),),
    )
    assert code == 1


def test_compile_harness_fails_closed_when_sources_missing(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        runner.compile_harness(tmp_path / "nonexistent_mumei", tmp_path)


def test_live_runtime_scheduler_matches_upstream_schema(tmp_path: Path) -> None:
    mumei_repo = Path(os.environ.get("MUMEI_REPO", str(ROOT.parent / "mumei")))
    schema_path = mumei_repo / "schema" / "runtime-scheduler-report.schema.json"
    if not schema_path.is_file():
        pytest.skip(f"upstream mumei repo not present at {mumei_repo}")

    out_path = tmp_path / "report.json"
    code = runner.main(["--mumei-repo", str(mumei_repo), "--output", str(out_path)])
    assert code == 0
    report = json.loads(out_path.read_text(encoding="utf-8"))
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator(schema).validate(report)
    assert report["summary"]["baseline_completed"] == report["summary"]["baseline_total"] == 9
    assert report["summary"]["fault_distinguished"] == report["summary"]["fault_total"] == 9
    assert report["summary"]["fault_incomplete_executions"] == 6
    assert report["summary"]["fault_assertion_failures"] == 3
    for run in report["runs"]:
        assert run["call_path"], f"empty call_path for {run['schedule']}/{run['fault']}"
