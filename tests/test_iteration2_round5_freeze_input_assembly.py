"""Round-5 freeze input assembly machinery tests.

Honest-expectation pattern (round-3 lesson): this test asserts the CURRENT
corpus state (41 rows). When the corpus extends again, the frozen round-5
script MUST fail closed with the corpus-divergence problem — and this test
must then be updated to assert that honest failure, exactly as the round-3
test was in #679."""
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "assemble_iteration2_round5_freeze_input.py"
OUT = Path("/tmp/it2-r5-freeze-input/baseline_report_round5.json")


def run_assembly():
    return subprocess.run(
        [sys.executable, str(SCRIPT)], cwd=REPO, capture_output=True, text=True
    )


def test_assembly_script_is_repo_managed_before_use():
    """The script must be the committed bytes — never a /tmp one-off (round-2 lesson)."""
    assert SCRIPT.is_file(), "round-5 assembly script must live in scripts/"
    head_comment = SCRIPT.read_text()[:400]
    assert "never a re-measurement" in head_comment


def test_assembly_produces_41_rows_zero_problems():
    result = run_assembly()
    doc = json.loads(OUT.read_text())
    assert len(doc["rows"]) == 41
    assert doc["problems"] == [], doc["problems"]
    assert doc["measurement_integrity"] == "pass"


def test_round4_specimens_carry_vendored_fa_labels_verbatim():
    run_assembly()
    doc = json.loads(OUT.read_text())
    for did in ("PY07-D01", "PY08-D01", "TS04-D01"):
        rows = [r for r in doc["rows"] if r["id"] == did]
        assert len(rows) == 3, did
        for row in rows:
            assert row["baseline_is_false_acceptance"] is True
            assert row["baseline_is_correct_behavior"] is False


def test_assembly_records_not_a_measurement_provenance():
    run_assembly()
    doc = json.loads(OUT.read_text())
    prov = doc["assembly_provenance"]
    assert prov["kind"] == "freeze_input_assembly_not_a_measurement"
    assert "never a re-measurement" in prov["honest_recording"]
    assert "a9fc266d47bdf79bd914a637eca0dce6a8c0c6dd" in json.dumps(doc)


def test_round5_rows_byte_identical_to_round4_rows():
    """Corpus is unchanged per #686 — the assembled rows and port pins must be
    content-identical to the round-4 assembly output where both exist."""
    run_assembly()
    r5 = json.loads(OUT.read_text())
    r4_path = Path("/tmp/it2-r4-freeze-input/baseline_report_round4.json")
    if not r4_path.is_file():
        import pytest
        pytest.skip("round-4 freeze input not present in this environment")
    r4 = json.loads(r4_path.read_text())
    assert r5["rows"] == r4["rows"], "corpus unchanged — rows must not drift"
    assert r5["pins"]["ports"] == r4["pins"]["ports"], "port pins must not drift"
