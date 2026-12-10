"""Integrity checks for the committed Lane C round-5 evidence and its report."""

import hashlib
import json
import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
ROUND = REPO_ROOT / "docs" / "analysis" / "evidence" / "lane-c-round5-2026-12-10"
REPORT = REPO_ROOT / "docs" / "analysis" / "2026-12-10-lane-c-round5-remeasurement.md"
PREREG = REPO_ROOT / "docs" / "analysis" / "2026-12-10-lane-c-round5-preregistration.md"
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


def audit_results():
    for p in sorted(ROUND.glob("artifacts/**/audit.json")):
        yield p, json.loads(p.read_text(encoding="utf-8"))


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
    for name in (
        "MANIFEST.sha256",
        "summary.json",
        "run.json",
        "cache-policy.json",
        "preflight/metadata.json",
        "preflight/response-body.bin",
    ):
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
    assert all(not r.get("failure_signature") for r in rows)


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


def test_run_pins_match_report_and_preregistration():
    run = json.loads((ROUND / "run.json").read_text(encoding="utf-8"))
    text = REPORT.read_text(encoding="utf-8")
    prereg = PREREG.read_text(encoding="utf-8")
    pins = run["pins"]
    assert pins["llm_model"] == "openai/gpt-6-luna"
    assert pins["llm_base_url_host"] == "openrouter.ai"
    assert pins["llm_key_set"] is True and pins["openai_api_key_set"] is False
    assert pins["llm_temperature"] == "0"
    assert pins["mumei_version"] == "mumei 0.7.3"
    for key in ("mumei_demo_commit", "mumei_agent_commit", "mumei_commit", "mumei_bin_sha256"):
        assert pins[key] in text, key
    assert pins["mumei_commit"] in prereg
    assert "`mumei 0.7.3`" in prereg
    assert "resumed_at" not in run


def test_preflight_and_cache_policy_are_bound():
    preflight = json.loads((ROUND / "preflight/metadata.json").read_text(encoding="utf-8"))
    cache = json.loads((ROUND / "cache-policy.json").read_text(encoding="utf-8"))
    run = json.loads((ROUND / "run.json").read_text(encoding="utf-8"))
    assert preflight["status"] == 200
    assert preflight["ok"] is True
    assert preflight["compatibility_dropped"] == []
    assert preflight["llm_api_key_set"] is True
    assert preflight["openai_api_key_set"] is False
    assert cache["mumei_demo_commit"] == run["pins"]["mumei_demo_commit"]
    assert cache["mumei_agent_commit"] == run["pins"]["mumei_agent_commit"]
    assert cache["spec_cache_schema_version"] == 4
    assert cache["mumei_spec_cache_dir_present"] is True
    assert cache["mumei_spec_cache_dir_empty"] is True
    assert cache["cache_disabled_by_empty_value"] is True


def test_extraction_endpoints_are_zero_and_reported():
    primary = all_gaps = transformations = partial = partial_unverifiable = 0
    audits = 0
    for p, audit in audit_results():
        audits += 1
        assert (audit.get("llm_usage") or {}).get("calls"), p
        for fr in audit.get("file_results") or []:
            gaps = fr.get("spec_extraction_gaps") or []
            all_gaps += len(gaps)
            primary += sum(
                row.get("kind") == "garbled_comparison_operators" and row.get("action") == "clause_not_extracted"
                for row in gaps
            )
            transformations += sum(
                row.get("kind") == "canonical_implication_surface" and row.get("action") == "clause_normalized"
                for row in (fr.get("spec_extraction_transformations") or [])
            )
            status = fr.get("extraction_status") or ("full" if fr.get("spec_extracted", True) else "failed")
            partial += status == "partial"
            partial_unverifiable += status == "partial" and fr.get("verification_status") == "unverifiable"
    assert audits == 37
    assert (primary, all_gaps, transformations, partial, partial_unverifiable) == (0, 0, 0, 0, 0)
    text = REPORT.read_text(encoding="utf-8")
    assert "Primary endpoint: **0**" in text
    assert "transformation rows: **0**" in text
    assert "Partial files: **0**" in text
    assert "no recurrence of the round-4 bottleneck was observed in this single run" in text
    assert "not a detection-performance improvement claim" in text


def test_report_cohort_figures_match_summary():
    c = summary()["cohorts"]
    text = REPORT.read_text(encoding="utf-8")
    assert c["round5_vs_round4_symmetric"]["round5"]["detected"] == 57
    assert c["round5_vs_round4_symmetric"]["round4"]["detected"] == 43
    assert c["round5_vs_round4_symmetric"]["round5"]["total"] == 176
    assert "57/176 (32.4%)" in text
    assert "43/176 (24.4%)" in text
    assert "25/54 (46.3%)" in text
    assert "Detection cohorts are exploratory only" in text


def test_no_void_rule_signature_in_invocation_logs():
    pattern = re.compile(r"HTTP[/ ]+(?:4\d\d|5\d\d)|status(?: code)?[ :=]+(?:4\d\d|5\d\d)|no LLM calls recorded", re.I)
    for p in ROUND.glob("invocations/**/*.std*"):
        assert not pattern.search(p.read_text(encoding="utf-8")), p
