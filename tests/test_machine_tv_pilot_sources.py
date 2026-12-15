"""Machine-TV pilot `.mm` sources must verify with every contract clause checked.

The pilot sources once spelled their precondition `x >= 0 and y >= 0`. The
verifier does not parse `and`, so it skipped the whole `requires` clause; older
Cores still reported `success`, and Cores with the skipped-clause gate report
`unverifiable` (exit 3). The sources now use `&&`, and these tests pin that every
clause is encoded and actually constrains verification.
"""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
PILOT_DIR = REPO_ROOT / "evidence" / "machine-tv"
PILOT_SOURCES = sorted(PILOT_DIR.glob("pilot_*.mm"))
CLAUSE = re.compile(r"^\s*(requires|ensures)\s*:(.*)$")
WORD_OPERATOR = re.compile(r"\b(and|or|not)\b")
SKIP_EXIT = 3


def _clauses(path: Path) -> list[tuple[str, str]]:
    found = []
    for line in path.read_text(encoding="utf-8").splitlines():
        match = CLAUSE.match(line)
        if match:
            found.append((match.group(1), match.group(2)))
    return found


def test_pilot_sources_are_present() -> None:
    assert {p.stem for p in PILOT_SOURCES} >= {"pilot_add", "pilot_max", "pilot_mul", "pilot_load"}


@pytest.mark.parametrize("source", PILOT_SOURCES, ids=lambda p: p.stem)
def test_pilot_clauses_avoid_unparsed_spellings(source: Path) -> None:
    clauses = _clauses(source)
    assert {kind for kind, _ in clauses} == {"requires", "ensures"}, source.name
    for kind, text in clauses:
        assert not WORD_OPERATOR.search(text), f"{source.name} {kind} uses a word operator: {text}"
        assert "//" not in text, f"{source.name} {kind} has a comment inside the clause: {text}"
        assert text.rstrip().endswith(";"), f"{source.name} {kind} is not terminated by `;`: {text}"


@pytest.fixture
def verify(tmp_path):
    binary = os.environ.get("MUMEI_BIN") or shutil.which("mumei")
    if not binary:
        pytest.skip("set MUMEI_BIN to run the pilot solver checks")

    def run(name: str, text: str):
        target = tmp_path / name
        target.write_text(text, encoding="utf-8")
        process = subprocess.run(
            [str(Path(binary).resolve()), "verify", str(target), "--json"],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=120,
        )
        try:
            report = json.loads(process.stdout)
        except json.JSONDecodeError:
            pytest.fail(f"verify --json did not emit JSON (exit {process.returncode}): {process.stderr[-2000:]}")
        return process.returncode, report

    return run


def _source(stem: str) -> str:
    return (PILOT_DIR / f"{stem}.mm").read_text(encoding="utf-8")


@pytest.mark.parametrize("source", PILOT_SOURCES, ids=lambda p: p.stem)
def test_pilot_source_verifies_without_skipped_clauses(verify, source: Path) -> None:
    code, report = verify(source.name, source.read_text(encoding="utf-8"))
    assert code == 0, report
    assert report["status"] == "success"
    assert report["skipped_clauses"] == 0
    assert not report.get("skipped_clause_details")
    assert [o["outcome"] for o in report["ensures_outcomes"]] == ["proved"]


@pytest.mark.parametrize("stem", ["pilot_add", "pilot_max", "pilot_mul"])
def test_word_operator_spelling_is_unverifiable(verify, stem: str) -> None:
    text = _source(stem).replace("x >= 0 && y >= 0", "x >= 0 and y >= 0")
    assert "and" in text
    code, report = verify(f"{stem}.mm", text)
    assert code == SKIP_EXIT, report
    assert report["status"] == "unverifiable"
    assert report["skipped_clauses"] == 1
    details = report["skipped_clause_details"]
    assert len(details) == 1 and details[0]["atom"] == stem
    assert "requires clause" in details[0]["message"]


CALLER = """

atom caller(x: i64) -> i64
    requires: {requires};
    ensures: true;
    body: {stem}(x, 1)
"""


@pytest.mark.parametrize("stem", ["pilot_add", "pilot_max", "pilot_mul"])
def test_precondition_is_enforced_at_call_sites(verify, stem: str) -> None:
    unguarded = _source(stem) + CALLER.format(requires="true", stem=stem)
    code, report = verify(f"{stem}.mm", unguarded)
    assert code != 0, report
    assert report["failure_type"] == "precondition_violated"
    messages = " ".join(d.get("message", "") for d in report.get("diagnostics", []))
    assert "not a closed expression" not in messages

    guarded = _source(stem) + CALLER.format(requires="x >= 0", stem=stem)
    code, report = verify(f"{stem}.mm", guarded)
    assert code == 0, report
    assert report["skipped_clauses"] == 0


@pytest.mark.parametrize(
    ("stem", "ensures", "wrong"),
    [
        ("pilot_add", "result == x + y", "result == x + y + 1"),
        ("pilot_max", "result >= x", "result > x"),
        ("pilot_mul", "result == x * y", "result == x * y + 1"),
    ],
)
def test_wrong_postcondition_is_rejected(verify, stem: str, ensures: str, wrong: str) -> None:
    text = _source(stem)
    assert text.count(f"ensures: {ensures};") == 1
    code, report = verify(f"{stem}.mm", text.replace(f"ensures: {ensures};", f"ensures: {wrong};"))
    assert code == 1, report
    assert report["status"] == "failed"
    assert report["skipped_clauses"] == 0


@pytest.mark.parametrize("stem", ["pilot_add", "pilot_max", "pilot_mul"])
def test_postcondition_holds_without_the_precondition(verify, stem: str) -> None:
    """The body proves its postcondition on any input, so the precondition is a
    caller-facing domain restriction; the call-site test is what shows it is
    encoded."""
    text = _source(stem).replace("requires: x >= 0 && y >= 0;", "requires: true;")
    code, report = verify(f"{stem}.mm", text)
    assert code == 0, report
    assert report["skipped_clauses"] == 0
