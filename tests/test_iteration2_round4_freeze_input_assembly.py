"""Round-4 freeze input assembly machinery tests.

Honest-expectation pattern (round-3 lesson): this test asserts the CURRENT
corpus state (41 rows). When the corpus extends again, the frozen round-4
script MUST fail closed with the corpus-divergence problem — and this test
must then be updated to assert that honest failure, exactly as the round-3
test was in #679."""
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "assemble_iteration2_round4_freeze_input.py"
OUT = Path("/tmp/it2-r4-freeze-input/baseline_report_round4.json")


def run_assembly():
    return subprocess.run(
        [sys.executable, str(SCRIPT)], cwd=REPO, capture_output=True, text=True
    )


def test_assembly_script_is_repo_managed_before_use():
    """The script must be the committed bytes — never a /tmp one-off (round-2 lesson)."""
    assert SCRIPT.is_file(), "round-4 assembly script must live in scripts/"
    head_comment = SCRIPT.read_text()[:400]
    assert "never a re-measurement" in head_comment


def test_assembly_fails_closed_on_round6_corpus_divergence():
    """Corpus is now 75 rows per round-6 pre-registration #697 — the frozen
    round-4 machinery must refuse, never silently assemble a divergent corpus."""
    result = run_assembly()
    assert result.returncode != 0, "round-4 script must fail closed on corpus divergence"
    doc = json.loads(OUT.read_text())
    assert len(doc["rows"]) == 45
    assert any("corpus row count 75 != 41" in p for p in doc["problems"]), doc["problems"]
    assert any("no vendored benchmark case" in p for p in doc["problems"])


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
