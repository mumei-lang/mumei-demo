"""Round-6 freeze input assembly machinery tests."""

import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "assemble_iteration2_round6_freeze_input.py"
OUT = Path("/tmp/it2-r6-freeze-input/baseline_report_round6.json")


def run_assembly():
    return subprocess.run(
        [sys.executable, str(SCRIPT)], cwd=REPO, capture_output=True, text=True
    )


def test_assembly_script_is_repo_managed_before_use():
    assert SCRIPT.is_file(), "round-6 assembly script must live in scripts/"
    head_comment = SCRIPT.read_text()[:400]
    assert "never a re-measurement" in head_comment


def test_assembly_produces_75_rows_zero_problems():
    result = run_assembly()
    assert result.returncode == 0, result.stdout[-300:]
    doc = json.loads(OUT.read_text())
    assert len(doc["rows"]) == 75
    assert doc["problems"] == [], doc["problems"]
    assert doc["measurement_integrity"] == "pass"


def test_run4_run5_rows_present_for_all_defects():
    run_assembly()
    doc = json.loads(OUT.read_text())
    keys = {(r["id"], r["run"]) for r in doc["rows"]}
    for cid in ("GO03-D06", "PY01-D10", "PY03-D03", "RS01-D04", "RS03-D02",
                "SOL01-D07", "SOL03-D08", "TS01-D07", "TS03-D04", "TS03-D09",
                "PY05-D01", "PY06-D01", "PY07-D01", "PY08-D01", "TS04-D01"):
        for run in (1, 2, 3, 4, 5):
            assert (cid, run) in keys, f"{cid} run{run} missing"


def test_overlapping_rows_match_round1_immutable_labels():
    """Overlapping rows cross-check byte-identical against immutable round-1
    report — divergence would fail closed in problems."""
    run_assembly()
    doc = json.loads(OUT.read_text())
    assert not any("diverges from immutable round-1" in p for p in doc["problems"])
