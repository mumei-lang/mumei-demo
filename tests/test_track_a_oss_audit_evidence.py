"""Independent digest-pin and count verification for Track A real-OSS static audit."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PROOF_DIR = REPO_ROOT / "proofs" / "oss_audit_track_a_v075"
REPORT_PATH = REPO_ROOT / "docs" / "analysis" / "2026-12-09-track-a-real-oss-static-audit.md"
POST1728_PROOF_DIR = REPO_ROOT / "proofs" / "oss_audit_track_a_v075_post1728"
POST1728_REPORT_PATH = (
    REPO_ROOT / "docs" / "analysis" / "2026-12-09-track-a-real-oss-static-audit-post1728.md"
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_track_a_manifest_and_triage_match_raw_artifacts_and_report_pins() -> None:
    manifest_path = PROOF_DIR / "corpus_manifest.json"
    triage_path = PROOF_DIR / "triage_verdicts.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    triage = json.loads(triage_path.read_text(encoding="utf-8"))
    report_text = REPORT_PATH.read_text(encoding="utf-8")

    assert manifest["llm_calls_permitted"] is False
    assert manifest["target_code_executed"] is False
    assert manifest["total_repositories"] == 4
    assert manifest["total_files"] == 29
    assert triage["corpus_manifest_sha256"] == _sha256(manifest_path)

    # Every raw artifact SHA-256 in the manifest must match disk bytes and appear pinned in the report.
    assert _sha256(manifest_path) in report_text
    assert _sha256(triage_path) in report_text

    total_violations = 0
    for run in manifest["runs"]:
        assert len(run["commit_sha"]) == 40
        audit_path = PROOF_DIR / run["audit_json"]
        sarif_path = PROOF_DIR / run["sarif_json"]
        audit_sha = _sha256(audit_path)
        sarif_sha = _sha256(sarif_path)
        assert run["audit_json_sha256"] == audit_sha
        assert run["sarif_json_sha256"] == sarif_sha
        assert audit_sha in report_text
        assert sarif_sha in report_text

        audit_data = json.loads(audit_path.read_text(encoding="utf-8"))
        # Zero LLM usage in deterministic static lane.
        llm_usage = audit_data.get("llm_usage") or {}
        assert llm_usage.get("calls", 0) == 0
        total_violations += len(audit_data.get("verification_violations", []))

    assert total_violations == len(triage["verdicts"])
    assert triage["c13_totals"]["false_positive"] == total_violations
    assert sum(triage["root_cause_buckets"].values()) == total_violations


def test_track_a_post1728_remeasurement_pins_and_delta() -> None:
    base_manifest_path = PROOF_DIR / "corpus_manifest.json"
    base_triage_path = PROOF_DIR / "triage_verdicts.json"
    post_manifest_path = POST1728_PROOF_DIR / "corpus_manifest.json"
    post_triage_path = POST1728_PROOF_DIR / "triage_verdicts.json"

    base_manifest = json.loads(base_manifest_path.read_text(encoding="utf-8"))
    post_manifest = json.loads(post_manifest_path.read_text(encoding="utf-8"))
    post_triage = json.loads(post_triage_path.read_text(encoding="utf-8"))
    report_text = POST1728_REPORT_PATH.read_text(encoding="utf-8")

    assert post_manifest["llm_calls_permitted"] is False
    assert post_manifest["target_code_executed"] is False
    assert post_manifest["baseline_manifest_sha256"] == _sha256(base_manifest_path)
    assert post_triage["baseline_triage_sha256"] == _sha256(base_triage_path)
    assert post_triage["corpus_manifest_sha256"] == _sha256(post_manifest_path)
    assert _sha256(post_manifest_path) in report_text
    assert _sha256(post_triage_path) in report_text

    # Identical pinned corpus commits and file counts across baseline and re-measurement.
    assert [(r["run_id"], r["commit_sha"], r["file_count"]) for r in base_manifest["runs"]] == [
        (r["run_id"], r["commit_sha"], r["file_count"]) for r in post_manifest["runs"]
    ]

    total_violations = 0
    for run in post_manifest["runs"]:
        audit_path = POST1728_PROOF_DIR / run["audit_json"]
        sarif_path = POST1728_PROOF_DIR / run["sarif_json"]
        assert run["audit_json_sha256"] == _sha256(audit_path)
        assert run["sarif_json_sha256"] == _sha256(sarif_path)
        assert run["audit_json_sha256"] in report_text
        assert run["sarif_json_sha256"] in report_text
        audit_data = json.loads(audit_path.read_text(encoding="utf-8"))
        assert (audit_data.get("llm_usage") or {}).get("calls", 0) == 0
        total_violations += len(audit_data.get("verification_violations", []))

    assert total_violations == 19
    assert len(post_triage["verdicts"]) == 19
    assert post_triage["c13_totals"]["false_positive"] == 19
    assert sum(post_triage["root_cause_buckets"].values()) == 19
