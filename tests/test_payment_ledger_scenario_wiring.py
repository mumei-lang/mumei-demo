"""Scenario-harness wiring tests for the payment/ledger golden path (mumei-demo#501)."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "scenarios" / "real_migration_payment_ledger"
CHECKER = ROOT / "scripts" / "check_payment_ledger_golden_path.py"
sys.path.insert(0, str(ROOT / "scripts"))
import check_payment_ledger_golden_path as checker  # noqa: E402


def _load_scenario() -> dict:
    return json.loads((FIXTURE / "scenario.json").read_text(encoding="utf-8"))


def test_scenario_result_wording_never_overclaims() -> None:
    """Result wording must not claim production correctness, host semantic
    equivalence, or business adequacy — and must say so explicitly."""
    scenario = _load_scenario()
    wording = json.dumps(scenario)
    forbidden_positive_claims = [
        "production payment logic is verified",
        "host semantic equivalence established",
        "business adequacy established",
        "payment correctness proven",
    ]
    for claim in forbidden_positive_claims:
        assert claim not in wording
    result = scenario["result_message"]
    assert "unestablished" in result
    assert "business adequacy" in result.lower() or "business" in result.lower()
    # the boundaries must be named as remaining unestablished
    assert "host semantic equivalence" in result
    assert "production payment correctness" in result


def test_scenario_harness_notes_keep_business_rows_visible() -> None:
    scenario = _load_scenario()
    notes = " ".join(scenario["harness_contract"]["notes"])
    assert "needs_review" in notes
    assert "post_payment" in notes  # composite deliberately not formalized


def test_scenario_steps_are_deterministic() -> None:
    scenario = _load_scenario()
    steps = scenario["l1_z3"]["steps"]
    assert [s["id"] for s in steps] == ["verify_contract", "fixture_check"]
    commands = " ".join(s["command"] for s in steps)
    # no live LLM or network dependency in any step
    for forbidden in ("curl", "wget", "openai", "OPENAI", "llm", "LLM_API"):
        assert forbidden not in commands


def test_checker_passes_on_current_fixture() -> None:
    report, errors = checker.validate()
    assert errors == []
    assert report["status"] == "pass"
    assert report["schema"] == "mumei-demo.payment-ledger-golden-path-check/v0"


def test_checker_negative_control_laundered_business_row(tmp_path, monkeypatch) -> None:
    # migrated 2026-12-05: P7 is decided formalized (mumei-demo#583), so the laundering
    # control moves to P6 — still open, must stay needs_review
    payload = json.loads((FIXTURE / "requirements.json").read_text(encoding="utf-8"))
    for row in payload["requirements"]:
        if row["id"] == "P6":
            row["status"] = "formalized"  # laundering attempt
    monkeypatch.setattr(checker, "REQUIREMENTS", tmp_path / "requirements.json")
    (tmp_path / "requirements.json").write_text(json.dumps(payload), encoding="utf-8")
    report, errors = checker.validate()
    assert report["status"] == "fail"
    assert any("P6" in error and "laundered" in error for error in errors)


def test_checker_negative_control_reverted_decided_row(tmp_path, monkeypatch) -> None:
    # reverting P7's decision-recorded formalized status back to needs_review is
    # tampering with a recorded decision — the checker must catch it fail-closed
    payload = json.loads((FIXTURE / "requirements.json").read_text(encoding="utf-8"))
    for row in payload["requirements"]:
        if row["id"] == "P7":
            row["status"] = "needs_review"  # decision-reversal tampering
    monkeypatch.setattr(checker, "REQUIREMENTS", tmp_path / "requirements.json")
    (tmp_path / "requirements.json").write_text(json.dumps(payload), encoding="utf-8")
    report, errors = checker.validate()
    assert report["status"] == "fail"
    assert any("P7" in error and "decision-recorded" in error for error in errors)


def test_checker_negative_control_tampered_observation(tmp_path, monkeypatch) -> None:
    payload = json.loads((FIXTURE / "requirements.json").read_text(encoding="utf-8"))
    payload["host_observations"][0]["output"] += 1
    monkeypatch.setattr(checker, "REQUIREMENTS", tmp_path / "requirements.json")
    (tmp_path / "requirements.json").write_text(json.dumps(payload), encoding="utf-8")
    report, errors = checker.validate()
    assert report["status"] == "fail"
    assert any("host observation" in error for error in errors)


def test_checker_cli_output_shape(tmp_path) -> None:
    out = tmp_path / "report.json"
    proc = subprocess.run(
        [sys.executable, str(CHECKER), "--output", str(out)],
        capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["status"] == "pass"
    assert "business_rows_needs_review" in report["checks"]
    assert "Not host semantic-equivalence" in report["evidence_boundary"]


@pytest.mark.skipif(
    not (ROOT.parent / "mumei" / "target" / "debug" / "mumei").is_file(),
    reason="mumei binary unavailable",
)
def test_scenario_harness_end_to_end(tmp_path) -> None:
    """Run the real scenario harness end-to-end; result must carry honest wording."""
    binary = ROOT.parent / "mumei" / "target" / "debug" / "mumei"
    proc = subprocess.run(
        ["./scripts/run_scenario.sh", "real_migration_payment_ledger", "--mumei-bin", str(binary)],
        capture_output=True, text=True, cwd=ROOT, timeout=600,
    )
    assert proc.returncode == 0, proc.stderr[-500:] + proc.stdout[-500:]
    result_path = ROOT / "reports" / "real_migration_payment_ledger" / "latest" / "result.json"
    assert result_path.is_file()
    result = json.loads(result_path.read_text(encoding="utf-8"))
    text = json.dumps(result)
    assert "production payment correctness proven" not in text
    assert "host semantic equivalence established" not in text
