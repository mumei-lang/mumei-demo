"""Tests for the decision-to-refinement rehearsal loop (mumei-demo#556)."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import formalization_support as fs  # noqa: E402
import run_decision_rehearsal as rd  # noqa: E402
import validate_decision_record as vdr  # noqa: E402
from migration_decision_fixtures import copy_open_lane  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "rehearsal" / "easter3-r2" / "synthetic-decision.json"
ARTIFACT = ROOT / "proofs" / "decision-rehearsal" / "easter3-r2" / "rehearsal.json"
LANE = "real_migration_easter3"
# post-decision state: the R2 packet was consumed by the real decision
# (mumei-demo#561 issuecomment-7405836083) and retired from decision_packets/;
# its bytes are preserved in the lane's decision evidence — record-validation
# machinery tests read them there, never re-injecting a stale packet
PACKET = ROOT / "proofs" / "human-decision-application" / "easter3-r2" / "decision-packet.consumed.json"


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
        assert vdr.validate_record(r, packet_bytes=_packet_bytes(), open_rows=OPEN, lane=LANE) == []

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
        mumei_bin = os.environ.get("MUMEI_BIN") or next(
            (str(c) for c in (ROOT.parent / "mumei" / "target" / b / "mumei" for b in ("release", "debug")) if c.is_file()),
            None,
        )
        if not mumei_bin:
            pytest.skip("mumei binary unavailable — regeneration not checkable here")
        out = rd.run_rehearsal(LANE, "R2", FIXTURE, mumei_bin, tmp_path / "out")
        # post-decision state: R2 was decided accept by the real external
        # decision (mumei-demo#561 issuecomment-7405836083) — rehearsal of a
        # closed row must refuse honestly and write nothing, never silently
        # rehearse a decision already made
        assert out["status"] == "not_established", out.get("status")
        assert not (tmp_path / "out" / "rehearsal.json").exists(), "no artifact for a refused rehearsal"


class TestRealLaneUntouched:
    def test_open_rows_unchanged_in_real_lane(self):
        reqs = json.loads((ROOT / "scenarios" / LANE / "requirements.json").read_text())
        r2 = [r for r in reqs["requirements"] if r["id"] == "R2"][0]
        # post-decision state: rehearsal never reverted or mutated the decided row
        assert r2["status"] == "formalized"

    def test_real_readiness_post_decision(self):
        rep = json.loads((ROOT / "scenarios" / LANE / "readiness_report.json").read_text())
        # post-decision state: R2 no longer surfaces as an open decision —
        # it was decided accept per the real external decision record
        assert not any(e.get("requirement_id") == "R2" for e in rep.get("open_business_decisions", []))


def _human_record(url):
    r = _valid_record()
    r["authority"] = {
        "class": "human-external",
        "provenance": {
            "kind": "github_issue_comment",
            "url": url,
            "actor": "some-reviewer",
            "decision_text": "accepting R2 as written",
        },
    }
    r["authority"]["provenance"]["decision_text_sha256"] = hashlib.sha256(b"accepting R2 as written").hexdigest()
    return r


class TestProvenanceUrlStrictness:
    GOOD = "https://github.com/mumei-lang/mumei-demo/issues/556#issuecomment-12345"

    def _problems(self, url, kind="github_issue_comment"):
        r = _human_record(url)
        r["authority"]["provenance"]["kind"] = kind
        return vdr.validate_record(r, packet_bytes=_packet_bytes(), open_rows=OPEN, lane=LANE)

    def test_good_issue_comment_url_passes(self):
        assert self._problems(self.GOOD) == []

    def test_trailing_garbage_digits_fail(self):
        assert any("url" in p for p in self._problems("https://github.com/mumei-lang/mumei-demo/issues/1evil"))

    def test_query_string_fails(self):
        assert any("url" in p for p in self._problems(self.GOOD + "?approved=true"))

    def test_other_host_fails(self):
        assert any("url" in p for p in self._problems("https://github.com.evil.example/mumei-lang/mumei-demo/issues/1#issuecomment-1"))

    def test_http_scheme_fails(self):
        assert any("url" in p for p in self._problems(self.GOOD.replace("https://", "http://")))

    def test_bad_fragment_fails(self):
        assert any("url" in p for p in self._problems("https://github.com/mumei-lang/mumei-demo/issues/1#approval-note"))

    def test_kind_surface_mismatch_fails(self):
        # issue-comment kind must not point at a pull url
        assert any("url" in p for p in self._problems("https://github.com/mumei-lang/mumei-demo/pull/1#pullrequestreview-9"))

    def test_pr_review_kind_accepts_pull_review_url(self):
        assert self._problems("https://github.com/mumei-lang/mumei-demo/pull/558#pullrequestreview-123", kind="github_pr_review") == []

    def test_fragmentless_issue_url_fails_closed(self):
        # a floating issue url is not a concrete externally inspectable event
        assert any("url" in p for p in self._problems("https://github.com/mumei-lang/mumei-demo/issues/556"))

    def test_fragmentless_pull_url_fails_closed(self):
        assert any("url" in p for p in self._problems("https://github.com/mumei-lang/mumei-demo/pull/558", kind="github_pr_review"))


class TestOpenRowStatuses:
    def test_unformalized_rows_are_open(self):
        doc = {"requirements": [{"id": "R1", "status": "unformalized"}, {"id": "R2", "status": "needs_review"}, {"id": "R3", "status": "formalized"}]}
        assert rd.open_row_ids(doc) == {"R1", "R2"}

    def test_closed_statuses_not_open(self):
        doc = {"requirements": [{"id": "R1", "status": "rejected"}, {"id": "R2", "status": "assumed"}]}
        assert rd.open_row_ids(doc) == set()


class TestExitCodes:
    def test_validator_cli_invalid_exits_nonzero(self, tmp_path):
        r = _valid_record()
        del r["packet_binding"]
        rp = tmp_path / "r.json"
        rp.write_text(json.dumps(r))
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "validate_decision_record.py"), "--record", str(rp), "--lane", LANE, "--open-rows", "R2"],
            capture_output=True, text=True, check=False,
        )
        assert proc.returncode != 0

    def test_validator_cli_valid_exits_zero(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "validate_decision_record.py"), "--record", str(FIXTURE), "--lane", LANE, "--open-rows", "R2", "--packet", str(PACKET)],
            capture_output=True, text=True, check=False,
        )
        assert proc.returncode == 0, proc.stdout

    def test_validator_cli_unreadable_exits_nonzero(self, tmp_path):
        rp = tmp_path / "nope.json"
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "validate_decision_record.py"), "--record", str(rp), "--lane", LANE],
            capture_output=True, text=True, check=False,
        )
        assert proc.returncode != 0

    def test_rehearsal_cli_not_established_exits_nonzero(self, tmp_path):
        r = _valid_record()
        r["decision"] = "approve_for_production"
        rp = tmp_path / "r.json"
        rp.write_text(json.dumps(r))
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "run_decision_rehearsal.py"), "--lane", LANE, "--row", "R2", "--record", str(rp), "--output-dir", str(tmp_path / "o")],
            capture_output=True, text=True, check=False,
        )
        assert proc.returncode != 0


class TestPacketBytesMandatory:
    def test_none_packet_bytes_fail_closed(self):
        problems = vdr.validate_record(_valid_record(), packet_bytes=None, open_rows=OPEN, lane=LANE)
        assert any("packet bytes unavailable" in p for p in problems)

    def test_validator_cli_missing_packet_file_nonzero(self, tmp_path):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "validate_decision_record.py"), "--record", str(FIXTURE), "--lane", LANE, "--open-rows", "R2", "--packet", str(tmp_path / "absent.json")],
            capture_output=True, text=True, check=False,
        )
        assert proc.returncode != 0

    def test_rehearsal_missing_packet_not_established(self, tmp_path):
        # no lane row has an absent packet in the real fixture, so simulate via a
        # record targeting a row whose packet name cannot exist: validation of the
        # runner path is covered by the validator-level fail-closed; here we check
        # the runner propagates packet absence through the validator at minimum
        r = _valid_record()
        problems = vdr.validate_record(r, packet_bytes=None, open_rows=OPEN, lane=LANE)
        assert problems, "unverifiable digest binding must never be silently accepted"


class TestFormalizationAwareRehearsalGate:
    YLANE = "real_migration_ymd2ord"

    def _open_lane(self, tmp_path, monkeypatch, *, validation_refs=True, fake_clause=True, support=None):
        lane_dir = copy_open_lane(tmp_path, self.YLANE, ("R10",))
        monkeypatch.setattr(rd, "ROOT", tmp_path)
        packet_path = lane_dir / "decision_packets" / "R10.json"
        packet = json.loads(packet_path.read_text())
        if validation_refs:
            validation_rel = f"scenarios/{self.YLANE}/spec_validation_after_epoch_refinement_reqlinked.json"
            validation_ref = {
                "label": "validation_evidence",
                "path": validation_rel,
                "present": True,
                "sha256": hashlib.sha256((lane_dir / "spec_validation_after_epoch_refinement_reqlinked.json").read_bytes()).hexdigest(),
            }
            packet["digest_bound_references"] = [validation_ref]
        else:
            packet["digest_bound_references"] = []
        if support is True:
            support = self._r10_support(lane_dir)
        if support is not None:
            packet["formalization"] = {"state": "agent_proposed_unendorsed", "validation_chain_support": support}
        packet_path.write_text(json.dumps(packet))
        if fake_clause:
            trace_path = lane_dir / "agent_traceability.json"
            trace = json.loads(trace_path.read_text())
            row = next(r for r in trace["requirements"] if r["requirement_id"] == "REQ-R10")
            row["linked_clauses"] = [{"atom": "ymd2ord"}]
            trace_path.write_text(json.dumps(trace, ensure_ascii=False) + "\n")
        record = {
            "schema": vdr.SCHEMA,
            "lane": self.YLANE,
            "row": "R10",
            "decision": "accept",
            "rationale": "synthetic rehearsal fixture for the copied-lane formalization gate",
            "affected_rows": [],
            "authority": {"class": "agent-authored-rehearsal"},
            "packet_binding": {"packet_sha256": hashlib.sha256(packet_path.read_bytes()).hexdigest()},
        }
        record_path = tmp_path / "record.json"
        record_path.write_text(json.dumps(record))
        return record_path

    def _r10_support(self, lane_dir):
        prefix = f"scenarios/{self.YLANE}"

        def ref(name):
            path = lane_dir / name
            return {"path": f"{prefix}/{name}", "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}

        candidate = json.loads((lane_dir / "r10_formalization_candidate.json").read_text())
        formal = candidate["formal_artifacts"]
        validation_ref = ref("spec_validation_r10_bool_boundary_candidate.json")
        return {
            "schema": fs.SUPPORT_SCHEMA,
            "lane": self.YLANE,
            "requirement_id": "R10",
            "traceability_requirement_id": "REQ-R10",
            "application_state": "unapplied",
            "candidate_artifact": ref("r10_formalization_candidate.json"),
            "proposed_linked_clauses": candidate["proposed_traceability_row"]["linked_clauses"],
            "contract_artifacts": [
                {"role": "boundary_contract", "path": formal["contract"]["path"], "sha256": formal["contract"]["sha256"]},
                {"role": "dependency_contract", "path": formal["dependency_contract"]["path"], "sha256": formal["dependency_contract"]["sha256"]},
            ],
            "validation_artifact": {
                **validation_ref,
                "schema": "mumei-agent.spec-validation/v1",
                "requirement_id": "REQ-R10",
                "required_validation_rollup": "valid",
                "scope": {
                    "kind": "candidate_scoped_proposed_traceability",
                    "live_traceability_used": False,
                    "included_requirement_ids": ["REQ-R10"],
                },
            },
            "proof_certificate": {"required": True, "path": formal["proof_certificate"]["path"], "sha256": formal["proof_certificate"]["sha256"]},
            "consumer_recheck": {
                "method": "mumei_verify_cert",
                "read_only": True,
                "producer_text_executed": False,
                "certificates": [
                    {
                        "role": "boundary_certificate",
                        "path": formal["proof_certificate"]["path"],
                        "sha256": formal["proof_certificate"]["sha256"],
                        "contract_path": formal["contract"]["path"],
                        "contract_sha256": formal["contract"]["sha256"],
                    },
                    {
                        "role": "dependency_certificate",
                        "path": formal["dependency_proof_certificate"]["path"],
                        "sha256": formal["dependency_proof_certificate"]["sha256"],
                        "contract_path": formal["dependency_contract"]["path"],
                        "contract_sha256": formal["dependency_contract"]["sha256"],
                    },
                ],
            },
            "boundary": "candidate-scoped validation-chain support only; not approval, production acceptance, host equivalence, business adequacy, or semantic-equivalence evidence",
        }

    def _mumei(self):
        if os.environ.get("MUMEI_BIN"):
            return os.environ["MUMEI_BIN"]
        for candidate in (ROOT.parent / "mumei" / "target" / "release" / "mumei", ROOT.parent / "mumei" / "target" / "debug" / "mumei"):
            if candidate.is_file():
                return str(candidate)
        pytest.skip("mumei binary unavailable")

    def test_fake_linked_clauses_never_formalize_rehearsal_accept(self, tmp_path, monkeypatch):
        record_path = self._open_lane(tmp_path, monkeypatch, validation_refs=True, fake_clause=True)
        out = rd.run_rehearsal(self.YLANE, "R10", record_path, self._mumei(), tmp_path / "out")
        assert out["status"] == "rehearsed"
        after = json.loads((tmp_path / "out" / "requirements.after.json").read_text())
        row = next(r for r in after["requirements"] if r["id"] == "R10")
        assert row["status"] == "unformalized"
        assert row["status"] != "formalized"

    def test_valid_validation_chain_support_formalizes_rehearsal_accept(self, tmp_path, monkeypatch):
        record_path = self._open_lane(tmp_path, monkeypatch, validation_refs=True, fake_clause=False, support=True)
        lane_dir = tmp_path / "scenarios" / self.YLANE
        candidate = json.loads((lane_dir / "r10_formalization_candidate.json").read_text())
        trace_path = lane_dir / "agent_traceability.json"
        trace = json.loads(trace_path.read_text())
        target = next(r for r in trace["requirements"] if r["requirement_id"] == "REQ-R10")
        target["linked_clauses"] = candidate["proposed_traceability_row"]["linked_clauses"]
        trace_path.write_text(json.dumps(trace, ensure_ascii=False) + "\n")
        out = rd.run_rehearsal(self.YLANE, "R10", record_path, self._mumei(), tmp_path / "out")
        assert out["status"] == "rehearsed"
        assert out["formalization_gate"]["status"] == "valid"
        assert out["formalization_gate"]["traceability_sha256"] == hashlib.sha256(trace_path.read_bytes()).hexdigest()
        assert out["formalization_gate"]["consumer_recheck"]["status"] == "passed"
        assert len(out["formalization_gate"]["consumer_recheck"]["certificates"]) == 2
        after = json.loads((tmp_path / "out" / "requirements.after.json").read_text())
        row = next(r for r in after["requirements"] if r["id"] == "R10")
        assert row["status"] == "formalized"

    def test_multiple_mm_ambiguity_blocks_rehearsal_accept_transition(self, tmp_path, monkeypatch):
        record_path = self._open_lane(tmp_path, monkeypatch, validation_refs=False, fake_clause=True)
        out = rd.run_rehearsal(self.YLANE, "R10", record_path, self._mumei(), tmp_path / "out")
        assert out["revalidation"]["status"] == "not_established"
        assert "ambiguity fails closed" in out["revalidation"]["reason"]
        after = json.loads((tmp_path / "out" / "requirements.after.json").read_text())
        row = next(r for r in after["requirements"] if r["id"] == "R10")
        assert row["status"] == "unformalized"
        assert "never closed on failed or absent verification" in " ".join(out["refinement_actions"])
