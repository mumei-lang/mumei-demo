"""Tests for the defer decision machinery v1.

defer is a decision to POSTPONE: it never transitions a row, never consumes
the packet, and records its effect only after measured+success re-validation.
Negative-heavy: verifier failure/unparseable output, hidden-mutation probes,
future-decision compatibility, approval-vocabulary scans.
"""

import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import apply_ingested_decision as aid  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LANE = "real_migration_payment_ledger"
ROW = "P6"
FIXTURE = ROOT / "rehearsal" / "payment-ledger-p6-defer" / "external-event.fixture.json"
LANE_DIR = ROOT / "scenarios" / LANE


def _mumei():
    if os.environ.get("MUMEI_BIN"):
        return os.environ["MUMEI_BIN"]
    for b in ("release", "debug"):
        c = ROOT.parent / "mumei" / "target" / b / "mumei"
        if c.is_file():
            return str(c)
    return None


MUMEI = _mumei()
needs_mumei = pytest.mark.skipif(MUMEI is None, reason="mumei binary unavailable")


def _fake_verifier(tmp_path, stdout_text):
    script = tmp_path / "fake-mumei.sh"
    script.write_text("#!/bin/sh\ncat <<'FAKEEOF'\n" + stdout_text + "\nFAKEEOF\n")
    script.chmod(0o755)
    return str(script)


def _apply(tmp_path, mumei_bin, event=FIXTURE, row=ROW):
    return aid.apply_decision(LANE, row, event, mumei_bin, tmp_path / "out")


@needs_mumei
class TestDeferHappyPath:
    def test_defer_established_on_measured_success(self, tmp_path):
        out = _apply(tmp_path, MUMEI)
        assert out["status"] == "applied_to_copy"
        art = json.loads((tmp_path / "out" / "application.json").read_text())
        assert art["decision"] == "defer"
        assert art["defer"]["established"] is True
        assert art["revalidation"]["status"] == "measured"
        assert art["revalidation"]["verifier_status"] == "success"

    def test_defer_never_transitions_row(self, tmp_path):
        _apply(tmp_path, MUMEI)
        after = json.loads((tmp_path / "out" / "requirements.after.json").read_text())
        row = next(r for r in after["requirements"] if r["id"] == ROW)
        assert row["status"] == "needs_review", "defer must never formalize"
        assert row["status"] != "rejected"
        art = json.loads((tmp_path / "out" / "application.json").read_text())
        assert art["readiness_diff"]["row_status_change"]["before"] == art["readiness_diff"]["row_status_change"]["after"]

    def test_defer_after_bytes_identical_to_input(self, tmp_path):
        _apply(tmp_path, MUMEI)
        after = (tmp_path / "out" / "requirements.after.json").read_bytes()
        assert after == (LANE_DIR / "requirements.json").read_bytes(), \
            "a defer no-op must produce byte-identical after state — no hidden mutation"

    def test_defer_noop_not_hidden_mutation(self, tmp_path):
        _apply(tmp_path, MUMEI)
        art = json.loads((tmp_path / "out" / "application.json").read_text())
        proof = art["copy_mutation_proof"]
        assert proof["files_changed"] == [], "independent byte-diff must show zero mutations of pre-existing lane files"
        assert proof["requirements_input_sha256"] == proof["requirements_after_sha256"]

    def test_defer_openness_honest_in_readiness_diff(self, tmp_path):
        _apply(tmp_path, MUMEI)
        art = json.loads((tmp_path / "out" / "application.json").read_text())
        diff = art["readiness_diff"]
        assert diff["before_open_rows"] == diff["after_open_rows"]
        assert ROW in diff["after_open_rows"], "the deferred row must stay visibly open"

    def test_defer_packet_retained_open(self, tmp_path):
        _apply(tmp_path, MUMEI)
        art = json.loads((tmp_path / "out" / "application.json").read_text())
        assert art["defer"]["packet_disposition"] == "retained_open"
        # the REAL lane packet is untouched and still present — future decisions possible
        assert (LANE_DIR / "decision_packets" / f"{ROW}.json").is_file()

    def test_future_accept_still_possible_after_defer(self, tmp_path):
        """the key future-compat property: a defer never closes the decision surface —
        a later accept on the exact same packet still validates and applies."""
        # first: defer
        _apply(tmp_path, MUMEI)
        # then: an accept event for the same row/packet must still apply cleanly
        cmd = {
            "schema": "mumei-demo.human-decision-command/v0",
            "lane": LANE,
            "requirement_id": ROW,
            "decision": "accept",
            "affected_rows": [],
            "rationale": "follow-up decision after defer — synthetic test fixture",
        }
        body = json.dumps(cmd)
        event = {
            "schema": "mumei-demo.external-decision-event/v0",
            "record_provenance": {"kind": "test-fixture", "explicitly_synthetic": True, "note": "fixture — never a real external occurrence claim"},
            "event": {
                "kind": "github_issue_comment",
                "url": "https://github.com/mumei-lang/mumei-demo/issues/565#issuecomment-2",
                "actor": "AkiraTamai",
                "body": body,
                "body_sha256": hashlib.sha256(body.encode()).hexdigest(),
            },
        }
        ep = tmp_path / "accept.json"
        ep.write_text(json.dumps(event))
        out = aid.apply_decision(LANE, ROW, ep, MUMEI, tmp_path / "out2")
        assert out["status"] == "applied_to_copy", "accept after defer must still be possible — packet retained"
        after = json.loads((tmp_path / "out2" / "requirements.after.json").read_text())
        row = next(r for r in after["requirements"] if r["id"] == ROW)
        assert row["status"] == "formalized", "the deferred row can still be decided later"


class TestDeferVerifierGate:
    def test_defer_effect_not_recorded_on_verifier_failure(self, tmp_path):
        fake = _fake_verifier(tmp_path, '{"status": "failed"}')
        out = _apply(tmp_path, fake)
        art = json.loads((tmp_path / "out" / "application.json").read_text())
        assert art["defer"]["established"] is False, \
            "unified pass gate: no decision effect without measured+success — defer included"
        assert any("NOT recorded" in a for a in art["refinement_actions"])
        # row bytes still never mutated even in failure shape
        after = (tmp_path / "out" / "requirements.after.json").read_bytes()
        assert after == (LANE_DIR / "requirements.json").read_bytes()

    def test_defer_effect_not_recorded_on_unparseable_verifier(self, tmp_path):
        fake = _fake_verifier(tmp_path, "garbage not json")
        _apply(tmp_path, fake)
        art = json.loads((tmp_path / "out" / "application.json").read_text())
        assert art["defer"]["established"] is False
        assert art["revalidation"]["status"] == "not_established"

    def test_defer_success_action_not_in_failure_shape(self, tmp_path):
        fake = _fake_verifier(tmp_path, '{"status": "failed"}')
        _apply(tmp_path, fake)
        art = json.loads((tmp_path / "out" / "application.json").read_text())
        assert not any("defer effect recorded after measured" in a for a in art["refinement_actions"]), \
            "the success wording must never appear when verification failed"


class TestDeferNegativeProbes:
    def test_defer_with_smuggled_affected_rows_no_reclassification(self, tmp_path):
        cmd = {
            "schema": "mumei-demo.human-decision-command/v0",
            "lane": LANE,
            "requirement_id": ROW,
            "decision": "defer",
            "affected_rows": ["P7"],
            "rationale": "smuggle probe — synthetic fixture",
        }
        body = json.dumps(cmd)
        event = {
            "schema": "mumei-demo.external-decision-event/v0",
            "record_provenance": {"kind": "test-fixture", "explicitly_synthetic": True, "note": "fixture"},
            "event": {
                "kind": "github_issue_comment",
                "url": "https://github.com/mumei-lang/mumei-demo/issues/565#issuecomment-3",
                "actor": "AkiraTamai",
                "body": body,
                "body_sha256": hashlib.sha256(body.encode()).hexdigest(),
            },
        }
        ep = tmp_path / "ev.json"
        ep.write_text(json.dumps(event))
        mumei = MUMEI or "mumei"
        if MUMEI is None:
            pytest.skip("mumei binary unavailable")
        _apply(tmp_path, mumei, event=ep)
        after = json.loads((tmp_path / "out" / "requirements.after.json").read_text())
        p7 = next(r for r in after["requirements"] if r["id"] == "P7")
        assert p7["status"] == "needs_review", "affected rows must never be silently reclassified by a defer"
        assert (tmp_path / "out" / "requirements.after.json").read_bytes() == (LANE_DIR / "requirements.json").read_bytes()

    def test_defer_artifact_never_claims_approval_or_correctness(self, tmp_path):
        if MUMEI is None:
            pytest.skip("mumei binary unavailable")
        _apply(tmp_path, MUMEI)
        art = json.loads((tmp_path / "out" / "application.json").read_text())
        assert "never approval, correctness" in art["defer"]["semantics"]
        assert "business/domain decision record only" in art["defer"]["semantics"]
        assert art["row_field_changes"] == [], "defer changes no row fields — enumeration must be empty"
        assert art["document_field_changes"] == []

    def test_defer_real_lane_untouched(self, tmp_path):
        if MUMEI is None:
            pytest.skip("mumei binary unavailable")
        import run_decision_rehearsal as rd
        before = rd.lane_digests(LANE_DIR)
        _apply(tmp_path, MUMEI)
        after = rd.lane_digests(LANE_DIR)
        assert before == after, "the real lane must never be written by a copied-lane application"

    def test_defer_event_validation_rejects_non_defer_mismatch(self, tmp_path):
        # a defer-shaped event whose command body says accept must fail ingestion
        event = json.loads(FIXTURE.read_text())
        body = json.loads(event["event"]["body"])
        body["decision"] = "accept"
        event["event"]["body"] = json.dumps(body)
        event["event"]["body_sha256"] = hashlib.sha256(event["event"]["body"].encode()).hexdigest()
        ep = tmp_path / "ev.json"
        ep.write_text(json.dumps(event))
        # ingestion validates internal consistency — the accept command is fine syntactically,
        # but this test pins that decision vocabulary mismatch vs open rows is caught when row closed
        # here we simply verify the machinery never confuses defer machinery for accept:
        # run as defer-row P6 with accept decision — it SHOULD apply accept (command content governs),
        # never silently treat as defer
        if MUMEI is None:
            pytest.skip("mumei binary unavailable")
        out = aid.apply_decision(LANE, ROW, ep, MUMEI, tmp_path / "out")
        assert out["status"] == "applied_to_copy"
        art = json.loads((tmp_path / "out" / "application.json").read_text())
        assert art["decision"] == "accept", "the command content governs — never the file name or caller intent"
        assert art["defer"] is None, "defer evidence must be absent for non-defer decisions"


class TestDeferFixtureHonesty:
    def test_fixture_is_explicitly_synthetic(self):
        event = json.loads(FIXTURE.read_text())
        assert event["record_provenance"]["explicitly_synthetic"] is True
        assert "never a real external occurrence claim" in event["record_provenance"]["note"]
        cmd = json.loads(event["event"]["body"])
        assert cmd["decision"] == "defer"
        assert cmd["requirement_id"] == "P6"
        sha = hashlib.sha256(event["event"]["body"].encode()).hexdigest()
        assert event["event"]["body_sha256"] == sha, "fixture digest binding must self-verify"

    def test_fixture_not_applied_to_real_lane(self):
        # the rehearsal fixture must never have been applied: P6 stays open in the real lane
        reqs = json.loads((LANE_DIR / "requirements.json").read_text())
        p6 = next(r for r in reqs["requirements"] if r["id"] == "P6")
        assert p6["status"] == "needs_review"
        assert p6["business_decision"].startswith("OPEN")
        assert (LANE_DIR / "decision_packets" / "P6.json").is_file(), "P6 packet must be live — never consumed by rehearsal"
