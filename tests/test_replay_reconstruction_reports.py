"""Pin-verification tests for committed replay reconstruction reports (consumer-pilot#319 closure)."""

import hashlib
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
RECON_DIR = REPO_ROOT / "evidence/iteration2/replay_reconstruction"


def load_manifest():
    return json.loads((RECON_DIR / "MANIFEST.json").read_text(encoding="utf-8"))


def test_manifest_covers_rounds_4_to_6():
    manifest = load_manifest()
    assert set(manifest["reports"]) == {"round4", "round5", "round6"}


def test_report_bytes_match_manifest_pins():
    manifest = load_manifest()
    for round_id, entry in manifest["reports"].items():
        raw = (REPO_ROOT / entry["path"]).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == entry["sha256"], round_id
        assert len(raw) == entry["bytes"], round_id


def test_closure_status_is_fail_closed_and_summary_matches():
    manifest = load_manifest()
    for round_id, entry in manifest["reports"].items():
        report = json.loads((REPO_ROOT / entry["path"]).read_text(encoding="utf-8"))
        assert report["closure_status"] == "fail_closed", round_id
        rows = report["replay_rows"]
        reproduced = sum(1 for r in rows.values() if r["status"] == "reproduced")
        diverged = sum(1 for r in rows.values() if r["status"] == "diverged")
        assert report["replay_summary"]["reproduced"] == reproduced
        assert report["replay_summary"]["diverged"] == diverged
        assert entry["replay_summary"] == report["replay_summary"]


def test_ts01_d07_run2_is_not_established_not_false_acceptance():
    """Regression pin for the consumer-pilot#319 narrative correction: vendored bytes say inconclusive/fa=false."""
    report = json.loads((RECON_DIR / "round6.replay-report.json").read_text(encoding="utf-8"))
    row = report["replay_rows"]["TS01-D07/run2"]
    assert row["expected"] == {"buggy": "inconclusive", "fixed": "inconclusive"}
    assert row["status"] == "diverged"
    vendored = json.loads((REPO_ROOT / "evidence/iteration2/round6/report.held_out.json").read_text(encoding="utf-8"))
    match = [r for r in vendored["rows"] if "TS01-D07,run=2" in json.dumps(r)]
    assert match, "vendored row missing"
    assert '"is_false_acceptance": false' in json.dumps(match[0])


def test_ts03_d09_recorded_false_acceptance_pin():
    """TS03-D09 characterization unchanged: recorded buggy=proven false acceptance in training cohort."""
    for rnd in ("round4", "round5", "round6"):
        vendored = json.loads((REPO_ROOT / f"evidence/iteration2/{rnd}/report.training.json").read_text(encoding="utf-8"))
        matches = [
            r for r in vendored["rows"]
            if "TS03-D09" in r.get("baseline_label_reference", {}).get("artifact_row_reference", "")
        ]
        assert matches, f"{rnd} TS03-D09 rows missing"
        for m in matches:
            bl = m["baseline_label_reference"]
            assert bl["buggy_outcome"] == "proven"
            assert bl["is_false_acceptance"] is True
