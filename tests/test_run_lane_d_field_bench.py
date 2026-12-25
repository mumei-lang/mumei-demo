from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from scripts import run_lane_d_field_bench as bench


def test_only_pinned_verified_finding_counts():
    case = {"target_function": "Div32", "defect_message_pattern": "quotient overflow"}
    matching = {
        "category": "code",
        "evidence_tier": "verified_defect_evidence",
        "source_file": "buggy.go",
        "message": "Div32 quotient overflow",
    }
    report = {"spec_extracted": True, "findings": [
        matching,
        {**matching, "source_file": "other.go"},
        {**matching, "message": "Div32 postcondition failed"},
        {**matching, "evidence_tier": "llm_hypothesis"},
    ]}
    process = {"process_status": "exited", "exit_code": 1, "stdout": json.dumps(report)}
    assert bench.score_audit(case, process, "buggy.go")["matching_defect_findings"] == 1
    assert bench.score_audit(case, process, "fixed.go")["matching_defect_findings"] == 0


@pytest.mark.parametrize(("stdout", "exit_code"), [
    ("not json", 1),
    ('{"findings": [], "spec_extracted": false}', 2),
    ('{"findings": [], "spec_extracted": true}', 2),
])
def test_failed_audit_is_not_a_clean_result(stdout, exit_code):
    process = {"process_status": "exited", "exit_code": exit_code, "stdout": stdout}
    result = bench.score_audit({"target_function": "f", "defect_message_pattern": "^f$"}, process, "file.py")
    assert result["status"] == "unscorable"


def test_extraction_counts_all_atoms_and_missing_clauses():
    process = {"process_status": "exited", "exit_code": 0, "stderr": ""}
    result = bench.score_extraction(process, '{"atoms":[{"requires":["x > 0"], "ensures":["result > 0"]}, {}]}')
    assert result["status"] == "extracted"
    assert result["counts"] == {"atoms": 2, "requires": 1, "ensures": 1}
    assert bench.score_extraction(process, '{"atoms":[]}')["reason"] == "no forge atoms"
    assert bench.score_extraction(process, "broken")["reason"] == "missing or invalid forge atoms"
    assert bench.score_extraction({**process, "exit_code": 1, "stderr": "missing credentials\n"}, "") == {
        "status": "extraction_failed", "reason": "missing credentials", "counts": None,
    }


def test_empty_summary_has_no_verification_timings():
    summary = bench.summarize([])
    assert summary["real_bug_detection"]["total"] == 0
    assert summary["automatic_spec_generation"]["total_variants"] == 0
    assert summary["human_editing_required"] == {}
    assert all(row["seconds"] is None for row in summary["verification_time_seconds"]["by_stage"].values())


@pytest.mark.parametrize(("report", "outcome"), [
    ({"status": "success", "atom": "f", "outcome_class": "passed"}, "proven"),
    ({"status": "success", "verified": 0}, "inconclusive"),
])
def test_direct_verification_requires_a_proven_atom(tmp_path, monkeypatch, report, outcome):
    module = tmp_path / "example.mm"
    module.write_text("atom f() -> i64 body: 0;")
    monkeypatch.setattr(bench, "run_command", lambda *args: {
        "exit_code": 0, "stdout": json.dumps(report), "seconds": 0.01,
    })
    result = bench.verify_modules([module], tmp_path, {}, tmp_path, Path("/mumei"), "not_produced")
    assert result["status"] == "attempted"
    assert result["modules"][0]["result"]["outcome"] == outcome


def test_command_gets_only_deterministic_child_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("LD_LIBRARY_PATH", "/test/linux/lib")
    monkeypatch.setenv("DYLD_LIBRARY_PATH", "/test/macos/lib")
    monkeypatch.setenv("LLM_API_KEY", "test-placeholder")
    monkeypatch.setenv("OPENAI_API_KEY", "test-placeholder")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-placeholder")
    env = bench.child_environment(tmp_path, Path("/mumei"))
    assert env["LD_LIBRARY_PATH"] == "/test/linux/lib"
    assert env["DYLD_LIBRARY_PATH"] == "/test/macos/lib"
    assert env["OPENAI_API_KEY"] == env["LLM_API_KEY"] == ""
    assert "OPENROUTER_API_KEY" not in env
    assert env["PYTHON_DOTENV_DISABLED"] == "1"
    process = bench.run_command(["/nonexistent/lane-d-test"], tmp_path, env, tmp_path)
    assert process["process_status"] == "startup_failed"
    assert process["exit_code"] is None


@pytest.mark.parametrize("launcher", [".venv/bin/mumei-agent", "target/debug/mumei"])
def test_tool_revision_does_not_use_demo_git_commit(monkeypatch, launcher):
    head = "a" * 40
    path = (bench.ROOT / launcher).parent

    def git_revision(command, **kwargs):
        assert command == ["git", "-C", str(path), "rev-parse", "--show-toplevel", "HEAD"]
        return subprocess.CompletedProcess(command, 0, f"{bench.ROOT}\n{head}\n")

    monkeypatch.setattr(bench.subprocess, "run", git_revision)
    assert bench.revision(path) == head
    assert bench.revision(path, excluded_root=bench.ROOT) is None
