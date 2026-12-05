"""Round-7 freeze input assembly tests — honest assembly invariants."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = Path("/tmp/it2-r7-freeze-input/baseline_report_round7.json")


def _run_assembly():
    import subprocess
    import sys

    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "assemble_iteration2_round7_freeze_input.py")],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stdout[-300:]
    return json.loads(OUT.read_text())


def test_assembly_output_exists_with_87_rows_zero_problems():
    doc = _run_assembly()
    assert len(doc["rows"]) == 87
    assert doc["problems"] == []
    assert doc["measurement_integrity"] == "pass"


def test_extension_rows_present_verbatim_labels():
    doc = _run_assembly()
    ext = [r for r in doc["rows"] if r["run"] in (6, 7)]
    assert len(ext) == 12
    ext_defects = sorted({r["id"] for r in ext})
    assert ext_defects == ["GO03-D06", "PY03-D03", "RS01-D04", "SOL01-D07", "SOL03-D08", "TS03-D04"]
    # verbatim copy: extension row labels equal their base run-1 labels
    rows = {(r["id"], r["run"]): r for r in doc["rows"]}
    for r in ext:
        base = rows[(r["id"], 1)]
        for field in ("baseline_buggy_outcome_verbatim", "baseline_fixed_outcome_verbatim",
                      "baseline_is_false_acceptance", "baseline_is_correct_behavior"):
            assert r[field] == base[field], f"{r['id']} run{r['run']}: label not verbatim-copied"


def test_training_heldout_cohorts_lack_extension_runs():
    doc = _run_assembly()
    training_heldout = {"PY05-D01", "PY06-D01", "PY07-D01", "PY08-D01", "TS03-D09", "TS04-D01",
                        "PY01-D10", "RS03-D02", "TS01-D07"}
    violators = [r for r in doc["rows"] if r["id"] in training_heldout and r["run"] in (6, 7)]
    assert not violators, "training/held_out defects must not gain extension runs — asymmetry is confirmatory/auxiliary-only by design"


def test_round1_overlapping_rows_crosschecked():
    # rows 1-5 of pre-existing defects overlap round-1 — assembly already fail-closed
    # cross-checked them; this test re-verifies a sample verbatim
    doc = _run_assembly()
    round1 = json.loads((ROOT / "proofs/replacement_recheck/measurement_report.json").read_text())
    r1rows = {(r["id"], r["run"]): r for r in round1["rows"]}
    checked = 0
    for r in doc["rows"]:
        key = (r["id"], r["run"])
        if key in r1rows:
            for field in ("baseline_buggy_outcome_verbatim", "baseline_fixed_outcome_verbatim"):
                assert r1rows[key][field] == r[field]
            checked += 1
    assert checked > 0
