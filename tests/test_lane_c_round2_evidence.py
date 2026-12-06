"""Integrity checks for the committed Lane C round-2 evidence and its report."""

import hashlib
import json
import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
ROUND = REPO_ROOT / "docs" / "analysis" / "evidence" / "lane-c-round2-2026-12-06"
REPORT = REPO_ROOT / "docs" / "analysis" / "2026-12-06-lane-c-round2-remeasurement.md"
PRIOR_NOT_MEASURED = {
    "specimens/rust/rs-01-bank-core",
    "specimens/solidity/sol-03-staking-rewards",
    "specimens/go/go-01-inventory-api",
    "specimens/go/go-03-auth-gateway",
    "specimens/typescript/ts-03-invoice-cli",
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest() -> dict[str, tuple[str, int]]:
    out = {}
    for line in (ROUND / "MANIFEST.sha256").read_text(encoding="utf-8").splitlines():
        digest, size, rel = line.split(None, 2)
        out[rel] = (digest, int(size))
    return out


def summary() -> dict:
    return json.loads((ROUND / "summary.json").read_text(encoding="utf-8"))


def attempts() -> list[dict]:
    return [json.loads(line) for p in sorted(ROUND.glob("invocations/**/attempts.jsonl"))
            for line in p.read_text(encoding="utf-8").splitlines()]


def test_manifest_matches_every_file():
    files = {p.relative_to(ROUND).as_posix() for p in ROUND.rglob("*") if p.is_file()}
    entries = manifest()
    assert set(entries) == files - {"MANIFEST.sha256"}
    for rel, (digest, size) in entries.items():
        p = ROUND / rel
        assert p.stat().st_size == size, rel
        assert sha(p) == digest, rel


def test_report_pins_top_level_files():
    text = REPORT.read_text(encoding="utf-8")
    for name in ("MANIFEST.sha256", "summary.json", "run.json"):
        p = ROUND / name
        assert re.search(rf"\| `{re.escape(name)}` \| {p.stat().st_size} \| `{sha(p)}` \|", text), name


def test_report_pins_every_manifest_entry():
    text = REPORT.read_text(encoding="utf-8")
    for rel, (digest, size) in manifest().items():
        assert f"| `{rel}` | {size} | `{digest}` |" in text, rel


@pytest.mark.parametrize("kind", ["coverage.json", "audit.json", "attempts.jsonl", ".stdout", ".stderr"])
def test_every_source_artifact_kind_is_pinned(kind):
    entries = manifest()
    assert sum(1 for rel in entries if rel.endswith(kind)) >= 21


def test_round_is_complete_first_attempt_only():
    s = summary()
    assert s["status_counts"] == {"incomplete": 0, "measured": 21, "not_measured": 0}
    rows = attempts()
    assert len(rows) == s["attempts_total"] == 21
    assert {r["specimen"] for r in rows} == {r["specimen"] for r in s["rows"]}
    assert all(r["attempt"] == 1 and r["outcome"] == "success" and r["exit_code"] == 0 for r in rows)


def test_attempt_log_digests_match_vendored_logs():
    for r in attempts():
        d = ROUND / "invocations" / r["specimen"]
        assert sha(d / "attempt-01.stdout") == r["stdout_sha256"]
        assert sha(d / "attempt-01.stderr") == r["stderr_sha256"]


def test_prior_not_measured_are_all_measured():
    rows = {r["specimen"]: r for r in summary()["rows"]}
    flagged = {sp for sp, r in rows.items() if r["prior_not_measured"]}
    assert flagged == PRIOR_NOT_MEASURED
    for sp in PRIOR_NOT_MEASURED:
        assert rows[sp]["status"] == "measured"
        assert rows[sp].get("round1") is None


def test_run_pins_match_report():
    run = json.loads((ROUND / "run.json").read_text(encoding="utf-8"))
    text = REPORT.read_text(encoding="utf-8")
    pins = run["pins"]
    assert pins["llm_model"] == "openai/gpt-6-luna"
    assert pins["llm_base_url_host"] == "openrouter.ai"
    assert pins["llm_key_set"] is True and pins["openai_api_key_set"] is False
    for key in ("mumei_demo_commit", "mumei_agent_commit", "mumei_commit"):
        assert pins[key] in text, key
    assert "resumed_at" not in run


def test_report_cohort_figures_match_summary():
    c = summary()["cohorts"]
    text = REPORT.read_text(encoding="utf-8")

    def frac(side):
        return f"{side['detected']}/{side['total']}"

    assert frac(c["round2_vs_baseline_symmetric"]["round2"]) == "45/171"
    assert frac(c["round2_vs_baseline_symmetric"]["baseline"]) == "12/171"
    assert frac(c["prior_not_measured_vs_baseline"]["round2"]) == "20/54"
    assert frac(c["prior_not_measured_vs_baseline"]["baseline"]) == "6/54"
    assert frac(c["round2_vs_round1_symmetric"]["round1"]) == "25/122"
    assert frac(c["round2_vs_round1_symmetric"]["round2"]) == "25/122"
    for figure in ("45/171 (26.3%)", "20/54 (37.0%)", "12/171 (7.0%)", "6/54 (11.1%)", "45/176 (25.6%)"):
        assert figure in text, figure


def test_partial_files_are_never_verified():
    for p in ROUND.glob("artifacts/**/audit.json"):
        for fr in json.loads(p.read_text(encoding="utf-8")).get("file_results") or []:
            if fr.get("extraction_status") == "partial":
                assert fr.get("verification_status") != "verified", p
                assert fr.get("spec_extraction_gaps")


def test_extraction_gaps_are_clause_omissions():
    gaps = [g for p in ROUND.glob("artifacts/**/audit.json")
            for fr in json.loads(p.read_text(encoding="utf-8")).get("file_results") or []
            for g in fr.get("spec_extraction_gaps") or []]
    assert len(gaps) == 41
    assert {g["action"] for g in gaps} == {"clause_not_extracted"}
    assert {g["kind"] for g in gaps} == {"garbled_comparison_operators"}


def test_evidence_has_no_checkout_paths_or_key_material():
    for p in ROUND.rglob("*"):
        if p.is_file():
            data = p.read_bytes()
            assert b"/home/" not in data, p
            assert b"sk-or-" not in data, p


@pytest.mark.parametrize("merge", ["a57014edec7791ea7cb393cdeb7daeb23e4acaa8",
                                   "d6667a2081919719922fe70da21c9ff02fae5f88"])
def test_report_patch_digest_matches_merge(merge):
    import subprocess
    try:
        diff = subprocess.run(["git", "-C", str(REPO_ROOT), "diff", "--binary", "--full-index",
                               f"{merge}^1", merge], capture_output=True, check=True).stdout
    except subprocess.CalledProcessError:
        pytest.skip(f"{merge} not in this clone (shallow checkout)")
    text = REPORT.read_text(encoding="utf-8")
    assert hashlib.sha256(diff).hexdigest() in text
    assert f"{len(diff)} bytes" in text
