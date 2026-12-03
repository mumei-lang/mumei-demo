from __future__ import annotations

import json
import os
import shutil
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "scenarios" / "real_migration_ymd2ord"
SCRIPT = ROOT / "scripts" / "check_ymd2ord_golden_path.py"
MM = FIXTURE / "mumei" / "ymd2ord.mm"


def mumei_bin() -> str | None:
    candidates = []
    if os.environ.get("MUMEI_BIN"):
        candidates.append(Path(os.environ["MUMEI_BIN"]))
    candidates.extend(
        [
            ROOT.parent / "mumei" / "target" / "release" / "mumei",
            ROOT.parent / "mumei" / "target" / "debug" / "mumei",
        ]
    )
    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return shutil.which("mumei")


MUMEI_BIN = mumei_bin()
requires_mumei = pytest.mark.skipif(MUMEI_BIN is None, reason="mumei binary is not available")


def run_checker(tmp_path: Path) -> dict:
    output = tmp_path / "check.json"
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--output", str(output)],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert output.exists()
    return json.loads(output.read_text(encoding="utf-8"))


def load_requirements() -> dict:
    return json.loads((FIXTURE / "requirements.json").read_text(encoding="utf-8"))


def verify_text(text: str, tmp_path: Path) -> subprocess.CompletedProcess[str]:
    target = tmp_path / "probe.mm"
    target.write_text(text, encoding="utf-8")
    return subprocess.run(
        [MUMEI_BIN, "verify", str(target), "--json"],
        cwd=tmp_path,
        text=True,
        capture_output=True,
        check=False,
        timeout=60,
    )


def test_golden_path_checker_schema_and_pass(tmp_path):
    result = run_checker(tmp_path)
    assert result["schema"] == "mumei-demo.ymd2ord-golden-path-check/v0"
    assert result["candidate"] == "dateutil.tz._tzfile._CalendarOffset._ymd2ord"
    assert result["status"] == "pass"
    assert result["errors"] == []
    assert "not host semantic-equivalence proof" in result["evidence_boundary"]


def test_requirement_rows_are_complete_fail_closed_and_rationalized():
    payload = load_requirements()
    rows = payload["requirements"]
    assert [row["id"] for row in rows] == [f"R{i}" for i in range(1, 12)]
    allowed = {"formalized", "unformalized", "rejected", "assumed", "needs_review"}
    assert {row["status"] for row in rows} <= allowed
    assert all(row["rationale"] for row in rows)
    statuses = {row["id"]: row["status"] for row in rows}
    assert statuses["R4"] == "formalized"
    assert statuses["R7"] == "unformalized"
    assert statuses["R9"] == "rejected"
    assert statuses["R11"] == "needs_review"


def test_host_observation_boundaries_are_pinned():
    observations = {tuple(row["input"]): row["output"] for row in load_requirements()["host_observations"]}
    assert observations[(1970, 1, 1)] == 0
    assert observations[(1970, 3, 1)] == 59
    assert observations[(1972, 2, 29)] == 789
    assert observations[(1972, 3, 1)] == 790
    assert observations[(1969, 12, 31)] == -1
    assert all(row["edge"].startswith("finite_observation") for row in load_requirements()["host_observations"])


def test_reviewed_contract_is_non_vacuous_and_epoch_constant_is_correct():
    text = MM.read_text(encoding="utf-8")
    assert "requires: true" not in text
    assert "ensures: true" not in text
    assert "719163" in text
    assert "719162" not in text
    assert "atom ymd2ord_epoch_day" in text
    assert "year >= 1970 && year <= 9999" in text


@requires_mumei
def test_reviewed_contract_verifies(tmp_path):
    proc = verify_text(MM.read_text(encoding="utf-8"), tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr


@requires_mumei
@pytest.mark.parametrize(
    ("old", "new", "name"),
    [
        ("+ 1 - 719163", "+ 1 - 719162", "epoch ordinal off by one"),
        ("days_before_year + before_month + leap_day + day - 1", "days_before_year + before_month + leap_day + day", "missing day offset"),
        ("(if month > 2 && year % 4 == 0", "(if month >= 2 && year % 4 == 0", "leap correction in February"),
        ("else if month == 3 { 59 }", "else if month == 3 { 60 }", "wrong month table"),
    ],
)
def test_mutation_controls_fail_verification(tmp_path, old, new, name):
    text = MM.read_text(encoding="utf-8")
    assert old in text
    mutated = text.replace(old, new, 1)
    proc = verify_text(mutated, tmp_path)
    assert proc.returncode != 0, f"mutation unexpectedly verified: {name}"


def test_fixture_checker_rejects_tampered_host_observation(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("ymd_checker", SCRIPT)
    checker = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(checker)
    payload = load_requirements()
    payload["host_observations"][0]["output"] += 1
    assert checker.validate(payload)
