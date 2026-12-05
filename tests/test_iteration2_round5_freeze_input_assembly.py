"""Round-5 freeze input assembly machinery tests.

Honest-expectation pattern (round-3 lesson, verbatim from the original file):
the frozen round-5 script asserts the round-5 corpus state (41 rows). Round-6
extended the corpus to 75 rows (15 defects x 5 runs, pre-registered in #697) —
the frozen round-5 script now correctly FAILS CLOSED with the corpus-divergence
problem, exactly as designed. These tests assert that honest failure. Round-6
assembly is separate machinery, never a mutation of the frozen round-5 bytes.
"""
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


def test_round5_script_fails_closed_on_round6_corpus_divergence():
    """Corpus is now 75 rows per round-6 pre-registration #697 — the frozen
    round-5 machinery must refuse, never silently assemble a divergent corpus."""
    result = run_assembly()
    assert result.returncode != 0, "round-5 script must fail closed on corpus divergence"
    doc = json.loads(result.stdout)
    assert any("corpus row count 75 != 41" in p for p in doc["problems"]), doc["problems"]
    assert any("no vendored benchmark case" in p for p in doc["problems"])
    assert doc["problems"], "fail-closed assembly must report problems"


def test_round5_script_bytes_unmodified():
    """The frozen round-5 machinery is historical — never mutated to fit a new
    corpus. It still references the original vendored 228-case benchmark."""
    text = SCRIPT.read_text()
    assert "llm_contract_benchmark.json" in text
    assert "round6" not in text
