"""Round-3 freeze-input assembly regression tests.

The assembly is honest verbatim assembly, never a re-measurement: baseline
labels copied verbatim from vendored benchmark/derived bytes. These tests pin
that contract against the committed vendored inputs — the round-2 lesson is
that the assembly script must be repo-managed BEFORE first execution so the
executed bytes are the committed bytes.
"""
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "assemble_iteration2_round3_freeze_input.py"
OUT = Path("/tmp/it2-r3-freeze-input/baseline_report_round3.json")


def run_assembly():
    result = subprocess.run(
        [sys.executable, str(SCRIPT)], cwd=REPO, capture_output=True, text=True
    )
    return result


def test_assembly_script_is_repo_managed_before_use():
    """The script must be the committed bytes — never a /tmp one-off."""
    assert SCRIPT.is_file(), "round-3 assembly script must live in scripts/ (round-2 lesson)"
    head_comment = SCRIPT.read_text()[:400]
    assert "never a re-measurement" in head_comment


def test_assembly_produces_32_rows_zero_problems():
    result = run_assembly()
    assert result.returncode == 0, f"assembly must fail closed with zero problems: {result.stdout[-500:]}"
    doc = json.loads(OUT.read_text())
    assert len(doc["rows"]) == 32
    assert doc["problems"] == []
    assert doc["measurement_integrity"] == "pass"


def test_py06_rows_carry_vendored_fa_labels_verbatim():
    run_assembly()
    doc = json.loads(OUT.read_text())
    py06 = [r for r in doc["rows"] if r["id"] == "PY06-D01"]
    assert len(py06) == 3
    for row in py06:
        assert row["baseline_buggy_outcome_verbatim"] == "proven"
        assert row["baseline_fixed_outcome_verbatim"] == "proven"
        assert row["baseline_is_false_acceptance"] is True
        assert row["baseline_is_correct_behavior"] is False


def test_assembly_records_not_a_measurement_provenance():
    run_assembly()
    doc = json.loads(OUT.read_text())
    prov = doc["assembly_provenance"]
    assert prov["kind"] == "freeze_input_assembly_not_a_measurement"
    assert "never a re-measurement" in prov["honest_recording"]
    assert "ede530cab01a5afde1c0ab4afec0ab2b0a5af953" in json.dumps(doc)


def test_overlapping_rows_crosschecked_against_immutable_round1():
    """The assembly fails closed if vendored labels diverge from the immutable
    round-1 report — verified here by the zero-problem outcome itself: any
    divergence would surface as a problem row."""
    run_assembly()
    doc = json.loads(OUT.read_text())
    round1 = json.loads((REPO / "proofs" / "replacement_recheck" / "measurement_report.json").read_text())
    round1_rows = {(r["id"], r["run"]): r for r in round1["rows"]}
    overlap = [r for r in doc["rows"] if (r["id"], r["run"]) in round1_rows]
    assert overlap, "loop rows must overlap the immutable round-1 report"
    for row in overlap:
        r1 = round1_rows[(row["id"], row["run"])]
        for field in ("baseline_buggy_outcome_verbatim", "baseline_fixed_outcome_verbatim",
                      "baseline_is_false_acceptance", "baseline_is_correct_behavior"):
            assert row[field] == r1[field], f"{row['id']}/run{row['run']}.{field} diverges — never overwrite history"
