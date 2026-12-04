"""Tests for the decision-to-refinement rehearsal loop (mumei-demo#556)."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import run_decision_rehearsal as rd  # noqa: E402
import validate_decision_record as vdr  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "rehearsal" / "easter3-r2" / "synthetic-decision.json"
ARTIFACT = ROOT / "proofs" / "decision-rehearsal" / "easter3-r2" / "rehearsal.json"
LANE = "real_migration_easter3"
PACKET = ROOT / "scenarios" / LANE / "decision_packets" / "R2.json"


def _valid_record():
    return json.loads(FIXTURE.read_text())


def _packet_bytes():
    return PACKET.read_bytes()


OPEN = {"R2"}


class TestRecordValidation:
    def test_positive_control_valid(self):
        assert vdr.validate_record(_valid_record(), packet_bytes=_packet_bytes(), open_rows=OPEN, lane=LANE) == []

    def test_missing_packet_binding(self):
        r = _valid_record()
        del r["packet_binding"]
        assert any("packet_binding" in p for p in vdr.validate_record(r, packet_bytes=None, open_rows=OPEN, lane=LANE))

    def test_stale_packet_digest(self):
        r = _valid_record()
        r["packet_binding"]["packet_sha256"] = "0" * 64
        assert any("digest mismatch" in p for p in vdr.validate_record(r, packet_bytes=_packet_bytes(), open_rows=OPEN, lane=LANE))

    def test_unknown_decision_vocabulary(self):
        r = _valid_record()
        r["decision"] = "approve_for_production"
        assert any("vocabulary" in p for p in vdr.validate_record(r, packet_bytes=None, open_rows=OPEN, lane=LANE))

    def test_closed_row_target(self):
        assert any("not an open row" in p for p in vdr.validate_record(_valid_record(), packet_bytes=None, open_rows={"R99"}, lane=LANE))

    def test_wrong_lane(self):
        assert any("lane" in p for p in vdr.validate_record(_valid_record(), packet_bytes=None, open_rows=OPEN, lane="real_migration_ymd2ord"))

    def test_missing_affected_rows(self):
        r = _valid_record()
        del r["affected_rows"]
        assert any("affected_rows" in p for p in vdr.validate_record(r, packet_bytes=None, open_rows=OPEN, lane=LANE))

    def test_self_including_affected_rows(self):
        r = _valid_record()
        r["affected_rows"] = ["R2"]
        assert any("self-inclusion" in p for p in vdr.validate_record(r, packet_bytes=None, open_rows=OPEN, lane=LANE))

    def test_actorless_human_claim_fails(self):
        r = _valid_record()
        r["authority"] = {"class": "human-external", "provenance": {"kind": "github_pr_review", "url": "https://github.com/mumei-lang/mumei-demo/pull/1#pullrequestreview-1"}}
        assert any("actorless" in p for p in vdr.validate_record(r, packet_bytes=None, open_rows=OPEN, lane=LANE))

    def test_fabricated_human_authority_no_provenance(self):
        r = _valid_record()
        r["authority"] = {"class": "human-external"}
        assert any("actorless" in p or "provenance" in p for p in vdr.validate_record(r, packet_bytes=None, open_rows=OPEN, lane=LANE))

    def test_human_claim_bad_url(self):
        r = _valid_record()
        r["authority"] = {"class": "human-external", "provenance": {
            "kind": "github_pr_review", "url": "https://evil.example.com/trust-me", "actor": "someone",
            "decision_text": "accept R2", "decision_text_sha256": hashlib.sha256(b"accept R2").hexdigest()}}
        assert any("url" in p for p in vdr.validate_record(r, packet_bytes=None, open_rows=OPEN, lane=LANE))

    def test_human_claim_content_binding_mismatch(self):
        r = _valid_record()
        r["authority"] = {"class": "human-external", "provenance": {
            "kind": "github_pr_review", "url": "https://github.com/mumei-lang/mumei-demo/pull/1#pullrequestreview-1", "actor": "someone",
            "decision_text": "accept R2", "decision_text_sha256": "0" * 64}}
        assert any("content binding mismatch" in p for p in vdr.validate_record(r, packet_bytes=None, open_rows=OPEN, lane=LANE))

    def test_human_claim_wellformed_shape_passes_shape_validation(self):
        r = _valid_record()
        r["authority"] = {"class": "human-external", "provenance": {
            "kind": "github_pr_review", "url": "https://github.com/mumei-lang/mumei-demo/pull/1#pullrequestreview-1", "actor": "someone",
            "decision_text": "accept R2", "decision_text_sha256": hashlib.sha256(b"accept R2").hexdigest()}}
        assert vdr.validate_record(r, packet_bytes=None, open_rows=OPEN, lane=LANE) == []

    def test_unknown_authority_class(self):
        r = _valid_record()
        r["authority"] = {"class": "human"}
        assert any("authority class" in p for p in vdr.validate_record(r, packet_bytes=None, open_rows=OPEN, lane=LANE))

    def test_approval_laundering_in_rationale(self):
        r = _valid_record()
        r["rationale"] = "this is approved and production-ready, correctness verified by the team, lgtm"
        assert any("laundering" in p for p in vdr.validate_record(r, packet_bytes=None, open_rows=OPEN, lane=LANE))

    def test_malformed_shapes(self):
        assert vdr.validate_record([], packet_bytes=None, open_rows=OPEN, lane=LANE)
        assert vdr.validate_record({"schema": 1}, packet_bytes=None, open_rows=OPEN, lane=LANE)

    def test_short_rationale_fails(self):
        r = _valid_record()
        r["rationale"] = "ok"
        assert any("rationale" in p for p in vdr.validate_record(r, packet_bytes=None, open_rows=OPEN, lane=LANE))


class TestRehearsalExecution:
    def test_real_lane_digests_unchanged_by_rehearsal(self, tmp_path):
        before = rd.lane_digests(ROOT / "scenarios" / LANE)
        rd.run_rehearsal(LANE, "R2", FIXTURE, "mumei", tmp_path / "out")
        after = rd.lane_digests(ROOT / "scenarios" / LANE)
        assert before == after

    def test_rejects_human_external_record(self, tmp_path):
        r = _valid_record()
        r["authority"] = {"class": "human-external", "provenance": {
            "kind": "github_pr_review", "url": "https://github.com/mumei-lang/mumei-demo/pull/1#pullrequestreview-1", "actor": "someone",
            "decision_text": "accept R2", "decision_text_sha256": hashlib.sha256(b"accept R2").hexdigest()}}
        rp = tmp_path / "r.json"
        rp.write_text(json.dumps(r))
        out = rd.run_rehearsal(LANE, "R2", rp, "mumei", tmp_path / "out")
        # the rehearsal loop must NOT ingest human-external records — that
        # machinery does not exist yet by design
        assert out["status"] == "not_established"
        assert any("agent-authored-rehearsal" in p for p in out["problems"])

    def test_invalid_record_not_rehearsed(self, tmp_path):
        r = _valid_record()
        r["decision"] = "approve_for_production"
        rp = tmp_path / "r.json"
        rp.write_text(json.dumps(r))
        out = rd.run_rehearsal(LANE, "R2", rp, "mumei", tmp_path / "out")
        assert out["status"] == "not_established"

    def test_artifact_positive_control(self):
        if not ARTIFACT.is_file():
            pytest.skip("rehearsal artifact not yet generated")
        doc = json.loads(ARTIFACT.read_text())
        assert doc["schema"] == "mumei-demo.decision-refinement-rehearsal/v0"
        assert doc["status"] == "rehearsed"
        assert doc["rehearsal_only"] is True
        assert doc["real_lane_untouched"] is True
        assert doc["authority_class"] == "agent-authored-rehearsal"
        assert doc["readiness_diff"]["after_open_rows"] == []
        assert doc["readiness_diff"]["before_open_rows"] == ["R2"]
        assert doc["revalidation"]["status"] == "measured"

    def test_artifact_never_claims_approval(self):
        if not ARTIFACT.is_file():
            pytest.skip("rehearsal artifact not yet generated")
        text = ARTIFACT.read_text()
        assert "rehearsal" in text.lower()
        # no correctness/approval overclaim outside negated boundary text
        assert "never human approval" in text or "never approval" in text

    def test_cross_row_effects_enumerated(self):
        if not ARTIFACT.is_file():
            pytest.skip("rehearsal artifact not yet generated")
        doc = json.loads(ARTIFACT.read_text())
        assert doc["cross_row_effects"]
        assert all("no silent reclassification" in e["effect"] for e in doc["cross_row_effects"])

    def test_byte_stable_regeneration(self, tmp_path):
        if not ARTIFACT.is_file():
            pytest.skip("rehearsal artifact not yet generated")
        out = rd.run_rehearsal(LANE, "R2", FIXTURE, str(ROOT.parent / "mumei" / "target" / "debug" / "mumei"), tmp_path / "out")
        regen = (tmp_path / "out" / "rehearsal.json").read_text()
        assert regen == ARTIFACT.read_text()


class TestRealLaneUntouched:
    def test_open_rows_unchanged_in_real_lane(self):
        reqs = json.loads((ROOT / "scenarios" / LANE / "requirements.json").read_text())
        r2 = [r for r in reqs["requirements"] if r["id"] == "R2"][0]
        assert r2["status"] == "needs_review"

    def test_real_readiness_unchanged(self):
        rep = json.loads((ROOT / "scenarios" / LANE / "readiness_report.json").read_text())
        assert any(e.get("requirement_id") == "R2" for e in rep.get("open_business_decisions", []))
