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
from migration_decision_fixtures import copy_open_lane  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LANE = "real_migration_payment_ledger"
ROW = "P6"
FIXTURE = ROOT / "rehearsal" / "payment-ledger-p6-defer" / "external-event.fixture.json"
LANE_DIR = ROOT / "scenarios" / LANE


@pytest.fixture(autouse=True)
def open_lane(tmp_path, monkeypatch):
    lane = copy_open_lane(tmp_path, LANE, (ROW,))
    monkeypatch.setattr(sys.modules[__name__], "LANE_DIR", lane)
    monkeypatch.setattr(aid, "ROOT", tmp_path)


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
        assert proof["files_changed"] == [], "the byte-diff must show zero mutations of pre-existing lane files"
        assert proof["requirements_input_sha256"] == proof["requirements_after_sha256"]

    def test_measurement_isolation_zero_additions(self, tmp_path):
        """verification runs in a throwaway copy, so not even verifier build artifacts
        may appear in the state copy — any addition is a real pipeline anomaly."""
        _apply(tmp_path, MUMEI)
        art = json.loads((tmp_path / "out" / "application.json").read_text())
        proof = art["copy_mutation_proof"]
        assert proof["copy_additions"] == [], "measurement isolation: the state copy must gain zero files, verifier artifacts included"
        assert "measurement_isolation" in proof

    def test_proof_is_honest_producer_local_with_full_manifests(self, tmp_path):
        _apply(tmp_path, MUMEI)
        art = json.loads((tmp_path / "out" / "application.json").read_text())
        proof = art["copy_mutation_proof"]
        assert "producer-local pipeline self-check" in proof["nature"]
        assert "never independent consumer verification" in proof["nature"],             "the artifact must never overclaim independence — consumers re-verify via pinned manifests"
        assert proof["input_manifest"], "full input digest manifest must be pinned"
        assert proof["after_manifest"], "full after digest manifest must be pinned"
        # the pinned manifests must be internally consistent with the classification
        recomputed = aid._classify_copy_mutations(proof["input_manifest"], proof["after_manifest"])
        assert recomputed["files_changed"] == proof["files_changed"]
        assert recomputed["copy_additions"] == proof["copy_additions"],             "a consumer recomputing the diff from the pinned manifests must get the same classification"

    def test_no_provenance_assertion_on_additions(self, tmp_path):
        _apply(tmp_path, MUMEI)
        art = json.loads((tmp_path / "out" / "application.json").read_text())
        proof_keys = " ".join(art["copy_mutation_proof"].keys())
        assert "verifier_generated" not in proof_keys,             "provenance-neutral naming: bytes alone cannot establish what generated an addition"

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
        assert row["status"] == "unformalized", "a later accept does not invent missing clause links"
        assert ROW not in out["readiness_diff"]["after_open_rows"], "the deferred row can still be decided later"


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
        # the expected status is whatever the live lane carries — deriving it
        # from the lane state keeps this probe valid after real decision
        # applications transition P7 (a hardcoded value went stale when the
        # real P7 accept was applied).
        lane_reqs = json.loads((LANE_DIR / "requirements.json").read_text())
        p7_lane = next(r for r in lane_reqs["requirements"] if r["id"] == "P7")
        assert p7["status"] == p7_lane["status"], "affected rows must never be silently reclassified by a defer"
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

    def test_command_content_governs_never_fixture_naming(self, tmp_path):
        # a defer-shaped event whose command body says accept must fail ingestion
        event = json.loads(FIXTURE.read_text())
        body = json.loads(event["event"]["body"])
        body["decision"] = "accept"
        event["event"]["body"] = json.dumps(body)
        event["event"]["body_sha256"] = hashlib.sha256(event["event"]["body"].encode()).hexdigest()
        ep = tmp_path / "ev.json"
        ep.write_text(json.dumps(event))
        # the fixture file lives under the defer rehearsal directory, but its command
        # body says accept — the machinery must follow the command content, never the
        # file name, directory, or caller intent
        if MUMEI is None:
            pytest.skip("mumei binary unavailable")
        out = aid.apply_decision(LANE, ROW, ep, MUMEI, tmp_path / "out")
        assert out["status"] == "applied_to_copy"
        art = json.loads((tmp_path / "out" / "application.json").read_text())
        assert art["decision"] == "accept", "the command content governs — never the file name or caller intent"
        assert art["defer"] is None, "defer evidence must be absent for non-defer decisions"


class TestMutationClassificationPure:
    def test_byproduct_named_input_mutation_is_listed(self):
        """negative: a pre-existing input file named like a verifier artifact
        (mumei/report.json) whose digest changed MUST be classified as a mutation —
        no name-based exemption exists, or tampering could hide behind the name."""
        before = {"mumei/report.json": "aaa", "requirements.json": "bbb"}
        after = {"mumei/report.json": "ccc", "requirements.json": "bbb"}
        out = aid._classify_copy_mutations(before, after)
        assert "mumei/report.json" in out["files_changed"]

    def test_byproduct_named_input_deletion_is_listed(self):
        before = {"mumei/cross_spec.json": "aaa", "requirements.json": "bbb"}
        after = {"requirements.json": "bbb"}
        out = aid._classify_copy_mutations(before, after)
        assert "mumei/cross_spec.json" in out["files_changed"], "deletion of a pre-existing input is a mutation regardless of name"

    def test_additions_are_provenance_neutral(self):
        before = {"requirements.json": "bbb"}
        after = {"requirements.json": "bbb", "mumei/report.json": "ccc"}
        out = aid._classify_copy_mutations(before, after)
        assert out["copy_additions"] == ["mumei/report.json"]
        assert out["files_changed"] == [], "a pure addition is not a mutation of pre-existing bytes"
        assert "verifier_generated" not in out, "the classifier never asserts provenance it cannot prove"

    def test_identical_manifests_zero_diff(self):
        same = {"requirements.json": "bbb", "mumei/a.mm": "ccc"}
        out = aid._classify_copy_mutations(same, dict(same))
        assert out == {"files_changed": [], "copy_additions": []}


class TestNoGenericExclusionStructural:
    def test_machinery_has_no_name_based_exclusion(self):
        """structural pin: the mutation classification path must not special-case
        any filename — a generic exclusion would let tampering hide behind it."""
        src = (ROOT / "scripts" / "apply_ingested_decision.py").read_text()
        assert "verifier_byproducts" not in src, "no byproduct exclusion set may exist"
        # the classifier itself must be name-blind: scan the code body, not the docstring
        import inspect
        cls_src = inspect.getsource(aid._classify_copy_mutations)
        body = cls_src.split('"""', 2)[-1]  # drop the docstring — scan executable code only
        assert "report.json" not in body and "cross_spec" not in body, "no filename literal may appear in the classifier"
        assert "except" not in body and "exempt" not in body, "no exemption logic in the classifier"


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
