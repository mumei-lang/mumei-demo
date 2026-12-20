"""Tests for human-decision ingestion and application (mumei-demo#560)."""

import hashlib
import os
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import apply_ingested_decision as ad  # noqa: E402
import formalization_support as fs  # noqa: E402
import ingest_human_decision as ihd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "rehearsal" / "easter3-r2-human" / "external-event.fixture.json"
ARTIFACT = ROOT / "proofs" / "human-decision-application" / "easter3-r2" / "application.json"
LANE = "real_migration_easter3"
# post-decision: consumed packet bytes preserved in decision evidence
PACKET = ROOT / "proofs" / "human-decision-application" / "easter3-r2" / "decision-packet.consumed.json"
OPEN = {"R2"}


def _event():
    return json.loads(FIXTURE.read_text())


def _policy():
    return ihd.load_policy()


ALL_ROWS = {r["id"] for r in json.loads((ROOT / "scenarios" / LANE / "requirements.json").read_text())["requirements"]}


def _ingest(ev):
    return ihd.ingest_event(ev, packet_bytes=PACKET.read_bytes(), open_rows=OPEN, lane=LANE, row="R2", policy=_policy(), all_rows=ALL_ROWS)


def _mutate(fn):
    ev = _event()
    fn(ev)
    # keep body digest consistent unless the test targets the digest itself
    return ev


def _sync_digest(ev):
    ev["event"]["body_sha256"] = hashlib.sha256(ev["event"]["body"].encode()).hexdigest()
    return ev


class TestPositiveControls:
    def test_fixture_event_validates(self):
        out = _ingest(_event())
        assert out["status"] == "validated", out.get("problems")
        assert out["decision_record"]["decision"] == "accept"
        assert out["decision_record"]["authority"]["class"] == "human-external"

    def test_fixture_provenance_is_explicitly_synthetic(self):
        ev = _event()
        assert ev["record_provenance"]["kind"] == "test-fixture"
        assert ev["record_provenance"]["explicitly_synthetic"] is True

    def test_pr_review_event_shape_validates(self):
        ev = _event()
        ev["event"]["kind"] = "github_pr_review"
        ev["event"]["url"] = "https://github.com/mumei-lang/mumei-demo/pull/558#pullrequestreview-12345"
        out = _ingest(ev)
        assert out["status"] == "validated", out.get("problems")


class TestActorPolicy:
    def test_forged_actor_rejected(self):
        ev = _event()
        ev["event"]["actor"] = "SomeRandomUser"
        assert any("not in the authorized" in p for p in ihd.validate_event(ev, policy=_policy()))

    def test_devin_bot_rejected_even_if_allowlisted(self):
        policy = _policy()
        policy["authorized_actors"] = ["AkiraTamai", "devin-ai-integration[bot]"]
        ev = _event()
        ev["event"]["actor"] = "devin-ai-integration[bot]"
        assert any("never decision authority" in p for p in ihd.validate_event(ev, policy=policy))

    def test_github_actions_bot_rejected(self):
        policy = _policy()
        policy["authorized_actors"] = ["AkiraTamai", "github-actions[bot]"]
        ev = _event()
        ev["event"]["actor"] = "github-actions[bot]"
        assert any("never decision authority" in p for p in ihd.validate_event(ev, policy=policy))

    def test_agent_suffixed_account_rejected(self):
        policy = _policy()
        policy["authorized_actors"] = ["AkiraTamai", "someone-agent"]
        ev = _event()
        ev["event"]["actor"] = "someone-agent"
        assert any("never decision authority" in p for p in ihd.validate_event(ev, policy=policy))

    def test_actorless_event_rejected(self):
        ev = _event()
        del ev["event"]["actor"]
        assert any("actorless" in p for p in ihd.validate_event(ev, policy=_policy()))

    def test_policy_is_akira_only(self):
        assert _policy()["authorized_actors"] == ["AkiraTamai"]
        assert "NOT approval authority" in _policy()["scope"]


class TestEventIntegrity:
    def test_edited_body_digest_mismatch(self):
        ev = _event()
        ev["event"]["body"] = ev["event"]["body"].replace("accept", "reject")
        # digest NOT updated — edited body must fail closed
        assert any("digest mismatch" in p for p in ihd.validate_event(ev, policy=_policy()))

    def test_wrong_url_shape(self):
        ev = _event()
        ev["event"]["url"] = "https://github.com/mumei-lang/mumei-demo/issues/560"
        _sync_digest(ev)
        assert any("url" in p for p in ihd.validate_event(ev, policy=_policy()))

    def test_unparseable_event_object(self):
        assert ihd.validate_event("not a dict", policy=_policy())

    def test_missing_schema(self):
        ev = _event()
        ev["schema"] = "something-else"
        assert any("schema" in p for p in ihd.validate_event(ev, policy=_policy()))

    def test_fixture_without_synthetic_marking_rejected(self):
        ev = _event()
        ev["record_provenance"]["explicitly_synthetic"] = False
        assert any("never pose as real" in p for p in ihd.validate_event(ev, policy=_policy()))

    def test_undeclared_provenance_rejected(self):
        ev = _event()
        del ev["record_provenance"]
        assert any("provenance" in p for p in ihd.validate_event(ev, policy=_policy()))

    def test_laundering_in_body_fails(self):
        ev = _event()
        ev["event"]["body"] += "\nthis is approved for production use"
        _sync_digest(ev)
        assert any("laundering" in p for p in ihd.validate_event(ev, policy=_policy()))


class TestStructuredCommand:
    def _cmd_body(self, ev, **overrides):
        cmd = json.loads(ev["event"]["body"])
        for k, v in overrides.items():
            if v is None:
                cmd.pop(k, None)
            else:
                cmd[k] = v
        ev["event"]["body"] = json.dumps(cmd)
        _sync_digest(ev)
        return ev

    def test_natural_language_only_carries_no_decision(self):
        ev = _event()
        ev["event"]["body"] = "I think we should definitely accept R2, the range is fine as written."
        _sync_digest(ev)
        out = _ingest(ev)
        assert out["status"] == "not_established"
        assert any("never interpreted" in p for p in out["problems"])

    def test_json_with_surrounding_natural_language_fails(self):
        ev = _event()
        ev["event"]["body"] = "here is my decision:\n" + ev["event"]["body"]
        _sync_digest(ev)
        out = _ingest(ev)
        assert out["status"] == "not_established"

    def test_markdown_fenced_json_fails(self):
        ev = _event()
        ev["event"]["body"] = "```json\n" + ev["event"]["body"] + "\n```"
        _sync_digest(ev)
        out = _ingest(ev)
        assert out["status"] == "not_established"

    def test_extra_key_fails_closed(self):
        ev = self._cmd_body(_event(), comment="accepting because the range looks right")
        out = _ingest(ev)
        assert out["status"] == "not_established"
        assert any("extra" in p for p in out["problems"])

    def test_missing_key_fails_closed(self):
        ev = self._cmd_body(_event(), rationale=None)
        out = _ingest(ev)
        assert out["status"] == "not_established"

    def test_wrong_command_schema_fails(self):
        ev = self._cmd_body(_event(), schema="mumei-demo.human-decision-command/v1")
        out = _ingest(ev)
        assert out["status"] == "not_established"

    def test_non_object_json_fails(self):
        ev = _event()
        ev["event"]["body"] = json.dumps(["accept", "R2"])
        _sync_digest(ev)
        out = _ingest(ev)
        assert out["status"] == "not_established"

    def test_second_json_object_fails(self):
        ev = _event()
        ev["event"]["body"] = ev["event"]["body"] + "\n" + ev["event"]["body"]
        _sync_digest(ev)
        out = _ingest(ev)
        assert out["status"] == "not_established"

    def test_unknown_decision_vocabulary_fails(self):
        ev = self._cmd_body(_event(), decision="ship_it")
        out = _ingest(ev)
        assert out["status"] == "not_established"
        assert any("vocabulary" in p for p in out["problems"])

    def test_cross_target_command_fails(self):
        ev = self._cmd_body(_event(), requirement_id="R1")
        out = _ingest(ev)
        assert out["status"] == "not_established"

    def test_wrong_lane_command_fails(self):
        ev = self._cmd_body(_event(), lane="real_migration_ymd2ord")
        out = _ingest(ev)
        assert out["status"] == "not_established"

    def test_stale_packet_digest_fails(self):
        ev = _event()
        ev["packet_binding"]["packet_sha256"] = "0" * 64
        out = _ingest(ev)
        assert out["status"] == "not_established"
        assert any("digest mismatch" in p for p in out["problems"])

    def test_hidden_cross_row_effects_fail(self):
        # affected_rows is part of the human-decided body content — omitting it
        # is a missing-key failure, never a machinery-invented default
        ev = self._cmd_body(_event(), affected_rows=None)
        out = _ingest(ev)
        assert out["status"] == "not_established"

    def test_non_list_affected_rows_fail(self):
        ev = self._cmd_body(_event(), affected_rows="R1")
        out = _ingest(ev)
        assert out["status"] == "not_established"

    def test_nonexistent_affected_row_fails_closed(self):
        ev = self._cmd_body(_event(), affected_rows=["R999"])
        out = _ingest(ev)
        assert out["status"] == "not_established"
        assert any("nonexistent" in p for p in out["problems"])

    def test_no_row_set_nonempty_affected_fails_closed(self):
        # standalone ingestion without a lane row set cannot verify cross-row
        # existence — non-empty affected_rows fails closed rather than passing blind
        ev = self._cmd_body(_event(), affected_rows=["R1"])
        out = ihd.ingest_event(ev, packet_bytes=PACKET.read_bytes(), open_rows=OPEN, lane=LANE, row="R2", policy=_policy())
        assert out["status"] == "not_established"
        assert any("cannot be verified" in p for p in out["problems"])

    def test_no_row_set_empty_affected_passes(self):
        out = ihd.ingest_event(_event(), packet_bytes=PACKET.read_bytes(), open_rows=OPEN, lane=LANE, row="R2", policy=_policy())
        assert out["status"] == "validated", out.get("problems")

    def test_cli_r999_fails_closed(self, tmp_path):
        ev = self._cmd_body(_event(), affected_rows=["R999"])
        ep = tmp_path / "e.json"
        ep.write_text(json.dumps(ev))
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "ingest_human_decision.py"), "--event", str(ep), "--packet", str(PACKET), "--lane", LANE, "--row", "R2", "--open-rows", "R2"],
            capture_output=True, text=True, check=False,
        )
        assert proc.returncode != 0

    def test_duplicate_decision_key_fails_closed(self):
        ev = _event()
        cmd = json.loads(ev["event"]["body"])
        # hand-craft a body with the decision key twice — last-wins must never apply
        raw = ev["event"]["body"].replace(
            f'"decision": "{cmd["decision"]}"',
            '"decision": "reject",\n  "decision": "accept"',
        )
        ev["event"]["body"] = raw
        _sync_digest(ev)
        out = _ingest(ev)
        assert out["status"] == "not_established"
        assert any("duplicate key" in p for p in out["problems"])

    def test_duplicate_affected_rows_key_fails_closed(self):
        ev = _event()
        raw = ev["event"]["body"].replace(
            '"affected_rows": []',
            '"affected_rows": ["R1"],\n  "affected_rows": []',
        )
        ev["event"]["body"] = raw
        _sync_digest(ev)
        out = _ingest(ev)
        assert out["status"] == "not_established"

    def test_event_record_duplicate_actor_key_fails_closed(self, tmp_path):
        raw = FIXTURE.read_text().replace(
            '"actor": "AkiraTamai"',
            '"actor": "SomeForger",\n    "actor": "AkiraTamai"',
        )
        ep = tmp_path / "dup.json"
        ep.write_text(raw)
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "ingest_human_decision.py"), "--event", str(ep), "--packet", str(PACKET), "--lane", LANE, "--row", "R2", "--open-rows", "R2"],
            capture_output=True, text=True, check=False,
        )
        assert proc.returncode != 0

    def test_event_record_duplicate_body_key_fails_closed(self, tmp_path):
        body = json.loads(FIXTURE.read_text())["event"]["body"].replace("\n", "\\n").replace('"', '\\"')
        raw = FIXTURE.read_text().replace(
            '"body_sha256"',
            f'"body": "forged",\n    "body_sha256"', 1,
        ) if False else FIXTURE.read_text()
        # simpler: duplicate the body key textually
        first_body_pos = raw.index('"body":')
        raw = raw[:first_body_pos] + '"body": "x",\n    ' + raw[first_body_pos:]
        ep = tmp_path / "dup.json"
        ep.write_text(raw)
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "ingest_human_decision.py"), "--event", str(ep), "--packet", str(PACKET), "--lane", LANE, "--row", "R2", "--open-rows", "R2"],
            capture_output=True, text=True, check=False,
        )
        assert proc.returncode != 0

    def test_existing_closed_affected_row_is_faithful(self):
        # R1 exists (assumed/closed) — enumerating it as an affected row is faithful
        ev = self._cmd_body(_event(), affected_rows=["R1"])
        out = _ingest(ev)
        assert out["status"] == "validated", out.get("problems")

    def test_closed_row_fails(self):
        out = ihd.ingest_event(_event(), packet_bytes=PACKET.read_bytes(), open_rows=set(), lane=LANE, row="R2", policy=_policy())
        assert out["status"] == "not_established"

    def test_short_rationale_fails(self):
        ev = self._cmd_body(_event(), rationale="ok fine")
        out = _ingest(ev)
        assert out["status"] == "not_established"

    def test_non_string_decision_fails(self):
        ev = self._cmd_body(_event(), decision=42)
        out = _ingest(ev)
        assert out["status"] == "not_established"


class TestCopiedGitHubShapeLaundering:
    def test_agent_authored_record_copied_into_github_shape_still_fixture(self):
        # a synthetic record dressed as a github event remains test-fixture evidence —
        # the classification never upgrades it to independent verification
        out = _ingest(_event())
        assert "never the event's existence" in out["external_event_chain_classification"]
        assert "producer-declared/fixture" in out["external_event_chain_classification"]


class TestApplication:
    def test_end_to_end_application_artifact(self):
        if not ARTIFACT.is_file():
            pytest.skip("application artifact not yet generated")
        doc = json.loads(ARTIFACT.read_text())
        assert doc["schema"] == "mumei-demo.human-decision-application/v0"
        assert doc["status"] == "applied_to_copy"
        assert doc["real_lane_untouched"] is True
        # post-decision state: the artifact is the REAL retrieval-recorded
        # application (mumei-demo#561 issuecomment-7405836083), never the
        # synthetic fixture — provenance honestly records acquisition process
        assert doc["event_record_provenance"]["kind"] == "retrieval-recorded"
        assert doc["event_record_provenance"].get("explicitly_synthetic") is not True
        assert doc["readiness_diff"]["after_open_rows"] == []
        assert doc["revalidation"]["verifier_status"] == "success"

    def test_real_lane_r2_decided_formalized(self):
        """Post-decision regression pin: R2 was decided accept by the real
        externally inspectable human decision (mumei-demo#561
        issuecomment-7405836083) — status formalized with honest provenance.
        A business/domain decision record only, never correctness approval."""
        reqs = json.loads((ROOT / "scenarios" / LANE / "requirements.json").read_text())
        r2 = [r for r in reqs["requirements"] if r["id"] == "R2"][0]
        assert r2["status"] == "formalized"
        # the readiness input scanner correctly bans decision-shaped keys from
        # packaging inputs — provenance lives in the evidence chain instead:
        # the retrieval-recorded event artifact binds the exact external URL
        ev = json.loads((ROOT / "proofs" / "human-decision-application" / "easter3-r2" / "external-event.retrieval-recorded.json").read_text())
        assert "issuecomment-7405836083" in ev["event"]["url"]
        assert "decision_provenance" not in r2, "decision-shaped keys never enter readiness packaging inputs"

    def test_application_rejects_invalid_event(self, tmp_path):
        ev = _event()
        ev["event"]["actor"] = "NotAllowed"
        ep = tmp_path / "e.json"
        ep.write_text(json.dumps(ev))
        out = ad.apply_decision(LANE, "R2", ep, "mumei", tmp_path / "out")
        assert out["status"] == "not_established"

    def test_reapplication_after_decision_fails_closed(self, tmp_path):
        """Post-decision idempotency guard: R2 is already decided, so the
        machinery must refuse re-application honestly — never silently
        re-decide a closed row, and the real lane stays untouched."""
        import run_decision_rehearsal as rd
        before = rd.lane_digests(ROOT / "scenarios" / LANE)
        out = ad.apply_decision(LANE, "R2", FIXTURE, str(ROOT.parent / "mumei" / "target" / "debug" / "mumei"), tmp_path / "out")
        after = rd.lane_digests(ROOT / "scenarios" / LANE)
        assert before == after
        assert out["status"] == "not_established", out.get("status")

    def test_cli_invalid_event_exits_nonzero(self, tmp_path):
        ev = _event()
        ev["event"]["actor"] = "github-actions[bot]"
        ep = tmp_path / "e.json"
        ep.write_text(json.dumps(ev))
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "ingest_human_decision.py"), "--event", str(ep), "--packet", str(PACKET), "--lane", LANE, "--row", "R2", "--open-rows", "R2"],
            capture_output=True, text=True, check=False,
        )
        assert proc.returncode != 0

    def test_cli_valid_event_exits_zero(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "ingest_human_decision.py"), "--event", str(FIXTURE), "--packet", str(PACKET), "--lane", LANE, "--row", "R2", "--open-rows", "R2"],
            capture_output=True, text=True, check=False,
        )
        assert proc.returncode == 0, proc.stdout[-400:]

    def test_cli_missing_packet_nonzero(self, tmp_path):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "ingest_human_decision.py"), "--event", str(FIXTURE), "--packet", str(tmp_path / "no.json"), "--lane", LANE, "--row", "R2"],
            capture_output=True, text=True, check=False,
        )
        assert proc.returncode != 0

    def test_malformed_json_event_no_traceback(self, tmp_path):
        ep = tmp_path / "bad.json"
        ep.write_text("{not json")
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "ingest_human_decision.py"), "--event", str(ep), "--packet", str(PACKET), "--lane", LANE, "--row", "R2"],
            capture_output=True, text=True, check=False,
        )
        assert proc.returncode != 0
        assert "Traceback" not in proc.stderr


class TestApplicationBoundaryRegression:
    def test_output_dir_inside_lane_fails_closed(self, tmp_path):
        inside = ROOT / "scenarios" / LANE / "evil-output"
        out = ad.apply_decision(LANE, "R2", FIXTURE, "mumei", inside)
        assert out["status"] == "not_established"
        assert any("inside the migration lane" in p for p in out["problems"])
        assert not inside.exists()

    def test_artifact_binds_input_identities(self):
        if not ARTIFACT.is_file():
            pytest.skip("application artifact not yet generated")
        doc = json.loads(ARTIFACT.read_text())
        ids = doc["input_identities"]
        assert len(ids["event_record_sha256"]) == 64
        assert len(ids["actor_policy_sha256"]) == 64
        assert ids["actor_policy_schema"] == "mumei-demo.decision-actor-policy/v0"
        assert ids["authorized_actors"] == ["AkiraTamai"]
        # post-decision state: the artifact binds the REAL retrieval-recorded
        # event bytes (issuecomment-7405836083), not the synthetic fixture —
        # cross-checked against the committed evidence file byte-for-byte
        real_event = ROOT / "proofs" / "human-decision-application" / "easter3-r2" / "external-event.retrieval-recorded.json"
        assert real_event.is_file(), "real retrieval-recorded event record missing from lane evidence"
        assert ids["event_record_sha256"] == hashlib.sha256(real_event.read_bytes()).hexdigest()
        assert ids["event_record_sha256"] != hashlib.sha256(FIXTURE.read_bytes()).hexdigest()
        assert ids["actor_policy_sha256"] == hashlib.sha256((ROOT / "policy" / "authorized_decision_actors.json").read_bytes()).hexdigest()

    def test_artifact_records_verifier_binary_digest(self):
        if not ARTIFACT.is_file():
            pytest.skip("application artifact not yet generated")
        doc = json.loads(ARTIFACT.read_text())
        vb = doc["verifier_binary"]
        assert vb["path"].startswith("/")
        assert vb["sha256"] and len(vb["sha256"]) == 64

    def test_cross_row_effects_honestly_empty(self):
        if not ARTIFACT.is_file():
            pytest.skip("application artifact not yet generated")
        doc = json.loads(ARTIFACT.read_text())
        # the fixture decision carries affected_rows: [] — no dependency basis is
        # established, so cross-row verification is honestly absent rather than invented
        assert doc["cross_row_effects"] == []

    def test_policy_substitution_changes_validation(self, tmp_path):
        # a different policy revision rejecting the actor must fail ingestion —
        # the evidence chain never floats free of the policy bytes
        ev = _event()
        ep = tmp_path / "e.json"
        ep.write_text(json.dumps(ev))
        pol = _policy()
        pol["authorized_actors"] = ["SomeoneElse"]
        pp = tmp_path / "policy.json"
        pp.write_text(json.dumps(pol))
        out = ad.apply_decision(LANE, "R2", ep, "mumei", tmp_path / "out", policy_path=pp)
        assert out["status"] == "not_established"


class TestAcceptRejectVerifierGate:
    """accept/reject decided-status transitions gate on measured+success
    re-validation: a row never closes on failed, unparseable, or absent
    verification, and the copied-lane evidence never hides a transition."""

    GATE_LANE = "real_migration_ymd2ord"
    GATE_ROW = "R10"

    @pytest.fixture(autouse=True)
    def open_gate_lane(self, tmp_path, monkeypatch):
        source = ROOT / "scenarios" / self.GATE_LANE
        lane = tmp_path / "scenarios" / self.GATE_LANE
        shutil.copytree(source, lane)
        prior = ROOT / "proofs" / "human-decision-application" / "ymd2ord-r10"
        shutil.copyfile(prior / "requirements.after.json", lane / "requirements.json")
        packet_dir = lane / "decision_packets"
        packet_dir.mkdir(exist_ok=True)
        validation_rel = f"scenarios/{self.GATE_LANE}/spec_validation_after_epoch_refinement_reqlinked.json"
        validation_ref = {
            "label": "validation_evidence",
            "path": validation_rel,
            "present": True,
            "sha256": hashlib.sha256((lane / "spec_validation_after_epoch_refinement_reqlinked.json").read_bytes()).hexdigest(),
        }
        packet = {"formalization": {"state": "absent"}, "digest_bound_references": [validation_ref]}
        (packet_dir / "R10.json").write_text(json.dumps(packet))
        monkeypatch.setattr(ad, "ROOT", tmp_path)

    def _r10_support(self, tmp_path):
        lane_root = tmp_path / "scenarios" / self.GATE_LANE
        prefix = f"scenarios/{self.GATE_LANE}"

        def ref(name):
            path = lane_root / name
            return {"path": f"{prefix}/{name}", "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}

        candidate_ref = ref("r10_formalization_candidate.json")
        candidate = json.loads((lane_root / "r10_formalization_candidate.json").read_text())
        formal = candidate["formal_artifacts"]
        validation_ref = ref("spec_validation_r10_bool_boundary_candidate.json")
        return {
            "schema": fs.SUPPORT_SCHEMA,
            "lane": self.GATE_LANE,
            "requirement_id": self.GATE_ROW,
            "traceability_requirement_id": "REQ-R10",
            "application_state": "unapplied",
            "candidate_artifact": candidate_ref,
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
            "proof_certificate": {
                "required": True,
                "path": formal["proof_certificate"]["path"],
                "sha256": formal["proof_certificate"]["sha256"],
            },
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

    def _write_support_packet(self, tmp_path, support):
        lane = ad.ROOT / "scenarios" / self.GATE_LANE
        packet = lane / "decision_packets" / "R10.json"
        packet_doc = json.loads(packet.read_text())
        packet_doc["formalization"] = {
            "state": "agent_proposed_unendorsed",
            "validation_chain_support": support,
        }
        packet.write_text(json.dumps(packet_doc))

    def _real_mumei(self):
        mumei = os.environ.get("MUMEI_BIN") or str(ROOT.parent / "mumei" / "target" / "debug" / "mumei")
        if not Path(mumei).is_file():
            pytest.skip("mumei binary unavailable")
        return mumei

    def _event(self, tmp_path, decision="accept"):
        cmd = {
            "schema": "mumei-demo.human-decision-command/v0",
            "lane": self.GATE_LANE,
            "requirement_id": self.GATE_ROW,
            "decision": decision,
            "affected_rows": [],
            "rationale": "verifier-gate test fixture — never a real external decision",
        }
        body = json.dumps(cmd)
        event = {
            "schema": "mumei-demo.external-decision-event/v0",
            "record_provenance": {"kind": "test-fixture", "explicitly_synthetic": True, "note": "fixture event for machinery tests — never a real external occurrence claim"},
            "event": {
                "kind": "github_issue_comment",
                "url": "https://github.com/mumei-lang/mumei-demo/issues/565#issuecomment-1",
                "actor": "AkiraTamai",
                "body": body,
                "body_sha256": hashlib.sha256(body.encode()).hexdigest(),
            },
        }
        ep = tmp_path / "event.json"
        ep.write_text(json.dumps(event))
        return ep

    def _fake_verifier(self, tmp_path, stdout_text, *, exit_code=0):
        script = tmp_path / "fake-mumei.sh"
        script.write_text("#!/bin/sh\ncat <<'FAKEEOF'\n" + stdout_text + "\nFAKEEOF\nexit " + str(exit_code) + "\n")
        script.chmod(0o755)
        return str(script)

    def _real_requirements_bytes(self):
        return (ad.ROOT / "scenarios" / self.GATE_LANE / "requirements.json").read_bytes()

    def test_accept_verifier_failure_row_stays_open(self, tmp_path):
        fake = self._fake_verifier(tmp_path, '{"status": "failed"}')
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), fake, tmp_path / "out")
        after = json.loads((tmp_path / "out" / "requirements.after.json").read_text())
        row = next(r for r in after["requirements"] if r["id"] == self.GATE_ROW)
        assert row["status"] != "formalized", "a row never closes on failed verification"
        # no hidden transition: the after bytes are the untouched original lane bytes
        assert (tmp_path / "out" / "requirements.after.json").read_bytes() == self._real_requirements_bytes()
        # the failure is denominator-visible in the evidence, never silent
        art = json.loads((tmp_path / "out" / "application.json").read_text())
        assert art["revalidation"]["status"] == "measured"
        assert art["revalidation"]["verifier_status"] == "failed"
        actions = " ".join(art["refinement_actions"])
        assert "never closed on failed or absent verification" in actions
        assert art["readiness_diff"]["row_status_change"]["before"] == art["readiness_diff"]["row_status_change"]["after"]

    def test_accept_unparseable_verifier_output_row_stays_open(self, tmp_path):
        fake = self._fake_verifier(tmp_path, "not json at all")
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), fake, tmp_path / "out")
        after = json.loads((tmp_path / "out" / "requirements.after.json").read_text())
        row = next(r for r in after["requirements"] if r["id"] == self.GATE_ROW)
        assert row["status"] != "formalized"
        assert (tmp_path / "out" / "requirements.after.json").read_bytes() == self._real_requirements_bytes()
        art = json.loads((tmp_path / "out" / "application.json").read_text())
        assert art["revalidation"]["status"] == "not_established"
        assert "never closed on failed or absent verification" in " ".join(art["refinement_actions"])

    def test_reject_verifier_failure_row_not_rejected(self, tmp_path):
        fake = self._fake_verifier(tmp_path, '{"status": "failed"}')
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path, decision="reject"), fake, tmp_path / "out")
        after = json.loads((tmp_path / "out" / "requirements.after.json").read_text())
        row = next(r for r in after["requirements"] if r["id"] == self.GATE_ROW)
        assert row["status"] != "rejected", "a row never closes rejected on failed verification either"
        assert out["formalization_gate"]["status"] == "not_applicable"
        assert out["formalization_gate"]["support"] is None
        assert (tmp_path / "out" / "requirements.after.json").read_bytes() == self._real_requirements_bytes()

    def test_reject_measured_success_applies_rejected_transition(self, tmp_path):
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path, decision="reject"), self._real_mumei(), tmp_path / "out")
        assert out["status"] == "applied_to_copy"
        assert out["revalidation"]["verifier_status"] == "success"
        assert out["formalization_gate"]["status"] == "not_applicable"
        after = json.loads((tmp_path / "out" / "requirements.after.json").read_text())
        row = next(r for r in after["requirements"] if r["id"] == self.GATE_ROW)
        assert row["status"] == "rejected"

    @pytest.mark.parametrize(
        ("packet_state", "links", "expected"),
        [
            ("absent", [{"atom": "ymd2ord"}], "unformalized"),
            ("agent_proposed_unendorsed", [], "unformalized"),
            ("agent_proposed_unendorsed", [{"atom": "ymd2ord"}], "unformalized"),
        ],
    )
    def test_accept_measured_success_applies_transition(self, tmp_path, packet_state, links, expected):
        mumei = os.environ.get("MUMEI_BIN") or str(ROOT.parent / "mumei" / "target" / "debug" / "mumei")
        if not Path(mumei).is_file():
            pytest.skip("mumei binary unavailable")
        lane = ad.ROOT / "scenarios" / self.GATE_LANE
        packet = lane / "decision_packets" / "R10.json"
        existing_packet = json.loads(packet.read_text())
        existing_packet["formalization"] = {"state": packet_state}
        packet.write_text(json.dumps(existing_packet))
        trace_file = lane / "agent_traceability.json"
        trace = json.loads(trace_file.read_text())
        next(r for r in trace["requirements"] if r["requirement_id"] == "REQ-R10")["linked_clauses"] = links
        trace_file.write_text(json.dumps(trace))
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), mumei, tmp_path / "out")
        after = json.loads((tmp_path / "out" / "requirements.after.json").read_text())
        row = next(r for r in after["requirements"] if r["id"] == self.GATE_ROW)
        assert row["status"] == expected
        assert self.GATE_ROW not in out["readiness_diff"]["after_open_rows"]
        if expected == "unformalized":
            assert "human decision accept per " in row["decision"]
            shutil.copyfile(tmp_path / "out" / "requirements.after.json", lane / "requirements.json")
            refused = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), mumei, tmp_path / "replay")
            assert refused["status"] == "not_established"
            assert any("not an open row" in p for p in refused["problems"])
        art = json.loads((tmp_path / "out" / "application.json").read_text())
        assert art["formalization_gate"]["status"] == "absent"
        assert art["formalization_gate"]["support"] is None
        assert art["formalization_gate"]["consumer_recheck"] is None
        # accept never edits spec bytes — the honest wording is copied-spec revalidation
        assert "copied spec re-validated" in " ".join(art["refinement_actions"])
        assert "edited spec" not in " ".join(art["refinement_actions"])

    def test_accept_valid_validation_chain_support_applies_formalized(self, tmp_path):
        mumei = self._real_mumei()
        support = self._r10_support(tmp_path)
        lane = ad.ROOT / "scenarios" / self.GATE_LANE
        trace_path = lane / "agent_traceability.json"
        trace = json.loads(trace_path.read_text())
        target = next(r for r in trace["requirements"] if r["requirement_id"] == "REQ-R10")
        target["linked_clauses"] = support["proposed_linked_clauses"]
        trace_path.write_text(json.dumps(trace, ensure_ascii=False) + "\n")
        self._write_support_packet(tmp_path, support)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), mumei, tmp_path / "out")
        assert out["status"] == "applied_to_copy"
        after = json.loads((tmp_path / "out" / "requirements.after.json").read_text())
        row = next(r for r in after["requirements"] if r["id"] == self.GATE_ROW)
        assert row["status"] == "formalized"
        assert self.GATE_ROW not in out["readiness_diff"]["after_open_rows"]
        assert set(out["formalization_gate"]) == {"status", "support", "traceability_sha256", "consumer_recheck", "boundary"}
        assert out["formalization_gate"]["status"] == "valid"
        assert out["formalization_gate"]["support"]["schema"] == fs.SUPPORT_SCHEMA
        assert len(out["formalization_gate"]["support"]["sha256"]) == 64
        lane = ad.ROOT / "scenarios" / self.GATE_LANE
        packet = json.loads((lane / "decision_packets" / "R10.json").read_text())
        expected_ref = fs.support_evidence_reference(packet["formalization"]["validation_chain_support"])
        assert out["formalization_gate"]["support"] == expected_ref
        assert out["formalization_gate"]["consumer_recheck"]["method"] == "mumei_verify_cert"
        assert out["formalization_gate"]["consumer_recheck"]["status"] == "passed"
        assert set(out["formalization_gate"]["consumer_recheck"]) == {"method", "status", "read_only", "producer_text_executed", "certificates"}
        assert all(set(cert) == {"path", "sha256", "contract_path", "contract_sha256"} for cert in out["formalization_gate"]["consumer_recheck"]["certificates"])
        assert len(out["formalization_gate"]["consumer_recheck"]["certificates"]) == 2
        assert "role" not in str(out["formalization_gate"]["consumer_recheck"]["certificates"])
        assert set(out["formalization_gate"]["support"]) == {"schema", "lane", "requirement_id", "traceability_requirement_id", "sha256", "canonicalization"}
        assert "clause_text" not in str(out["formalization_gate"]["support"])
        assert "never approval" in out["formalization_gate"]["boundary"]
        assert out["formalization_gate"]["traceability_sha256"] == hashlib.sha256((lane / "agent_traceability.json").read_bytes()).hexdigest()

    def test_reported_success_with_nonzero_exit_never_applies_transition(self, tmp_path):
        fake = self._fake_verifier(tmp_path, '{"status": "success"}', exit_code=2)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), fake, tmp_path / "out")
        assert out["revalidation"]["verifier_status"] == "failed"
        assert out["revalidation"]["per_file"][0]["verifier_reported_status"] == "success"
        assert out["revalidation"]["per_file"][0]["exit_code"] == 2
        after = json.loads((tmp_path / "out" / "requirements.after.json").read_text())
        row = next(r for r in after["requirements"] if r["id"] == self.GATE_ROW)
        assert row["status"] == "unformalized"
        assert self.GATE_ROW in out["readiness_diff"]["after_open_rows"]

    def test_valid_support_verifier_failure_never_formalizes(self, tmp_path, monkeypatch):
        support = self._r10_support(tmp_path)
        lane = ad.ROOT / "scenarios" / self.GATE_LANE
        trace_path = lane / "agent_traceability.json"
        trace = json.loads(trace_path.read_text())
        target = next(r for r in trace["requirements"] if r["requirement_id"] == "REQ-R10")
        target["linked_clauses"] = support["proposed_linked_clauses"]
        trace_path.write_text(json.dumps(trace, ensure_ascii=False) + "\n")
        self._write_support_packet(tmp_path, support)
        monkeypatch.setattr(fs, "recheck_support_certificates", lambda *_args, **_kwargs: [])
        fake = self._fake_verifier(tmp_path, '{"status": "failed"}')
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), fake, tmp_path / "out")
        assert out["formalization_gate"]["status"] == "valid"
        assert out["revalidation"]["verifier_status"] == "failed"
        after = json.loads((tmp_path / "out" / "requirements.after.json").read_text())
        row = next(r for r in after["requirements"] if r["id"] == self.GATE_ROW)
        assert row["status"] != "formalized"
        assert self.GATE_ROW in out["readiness_diff"]["after_open_rows"]

    @pytest.mark.parametrize(
        ("field", "value", "message"),
        [
            ("lane", "wrong_lane", "lane mismatch"),
            ("requirement_id", "R99", "row mismatch"),
            ("traceability_requirement_id", "REQ-R99", "traceability row mismatch"),
        ],
    )
    def test_support_lane_row_identity_mismatch_fail_closed(self, tmp_path, field, value, message):
        support = self._r10_support(tmp_path)
        support[field] = value
        self._write_support_packet(tmp_path, support)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["status"] == "not_established"
        assert any(message in problem for problem in out["problems"])

    def test_candidate_not_unapplied_fail_closed(self, tmp_path):
        support = self._r10_support(tmp_path)
        lane = ad.ROOT / "scenarios" / self.GATE_LANE
        candidate_path = lane / "r10_formalization_candidate.json"
        candidate = json.loads(candidate_path.read_text())
        candidate["state"] = "applied"
        candidate_path.write_text(json.dumps(candidate, indent=2) + "\n")
        support["candidate_artifact"]["sha256"] = hashlib.sha256(candidate_path.read_bytes()).hexdigest()
        self._write_support_packet(tmp_path, support)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("candidate_unapplied" in problem for problem in out["problems"])

    def test_validation_reference_row_identity_mismatch_fail_closed(self, tmp_path):
        support = self._r10_support(tmp_path)
        support["validation_artifact"]["requirement_id"] = "REQ-R99"
        self._write_support_packet(tmp_path, support)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("validation artifact reference row identity mismatch" in problem for problem in out["problems"])

    def test_clause_mismatch_fail_closed(self, tmp_path):
        support = self._r10_support(tmp_path)
        support["proposed_linked_clauses"][0]["clause_text"] = "fabricated clause text"
        self._write_support_packet(tmp_path, support)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("do not exactly match" in problem or "differ from candidate" in problem for problem in out["problems"])

    def test_clause_text_absent_from_digest_bound_contract_fail_closed(self, tmp_path):
        support = self._r10_support(tmp_path)
        lane = ad.ROOT / "scenarios" / self.GATE_LANE
        candidate_path = lane / "r10_formalization_candidate.json"
        candidate = json.loads(candidate_path.read_text())
        fabricated = "result == 0"
        candidate["proposed_traceability_row"]["linked_clauses"][0]["clause_text"] = fabricated
        candidate_path.write_text(json.dumps(candidate, indent=2) + "\n")
        support["candidate_artifact"]["sha256"] = hashlib.sha256(candidate_path.read_bytes()).hexdigest()
        support["proposed_linked_clauses"][0]["clause_text"] = fabricated
        trace_path = lane / "agent_traceability.json"
        trace = json.loads(trace_path.read_text())
        target = next(r for r in trace["requirements"] if r["requirement_id"] == "REQ-R10")
        target["linked_clauses"] = support["proposed_linked_clauses"]
        trace_path.write_text(json.dumps(trace, ensure_ascii=False) + "\n")
        self._write_support_packet(tmp_path, support)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("does not match the digest-bound contract artifact clause" in problem for problem in out["problems"])

    def test_validation_artifact_invalid_rollup_fail_closed(self, tmp_path):
        support = self._r10_support(tmp_path)
        lane = ad.ROOT / "scenarios" / self.GATE_LANE
        artifact_path = lane / "spec_validation_r10_bool_boundary_candidate.json"
        artifact = json.loads(artifact_path.read_text())
        target = next(r for r in artifact["requirements"] if r["requirement_id"] == "REQ-R10")
        target["validation_rollup"] = "invalid"
        artifact_path.write_text(json.dumps(artifact, indent=2) + "\n")
        support["validation_artifact"]["sha256"] = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
        self._write_support_packet(tmp_path, support)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("roll-up" in problem for problem in out["problems"])

    def test_validation_artifact_atom_not_valid_fail_closed(self, tmp_path):
        support = self._r10_support(tmp_path)
        lane = ad.ROOT / "scenarios" / self.GATE_LANE
        artifact_path = lane / "spec_validation_r10_bool_boundary_candidate.json"
        artifact = json.loads(artifact_path.read_text())
        atom = next(a for a in artifact["atoms"] if a["atom"] == "bool_to_i64")
        atom["status"] = "invalid"
        artifact_path.write_text(json.dumps(artifact, indent=2) + "\n")
        support["validation_artifact"]["sha256"] = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
        self._write_support_packet(tmp_path, support)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("atom 'bool_to_i64' is not valid" in problem for problem in out["problems"])

    def test_validation_artifact_spec_source_mismatch_fail_closed(self, tmp_path):
        support = self._r10_support(tmp_path)
        lane = ad.ROOT / "scenarios" / self.GATE_LANE
        artifact_path = lane / "spec_validation_r10_bool_boundary_candidate.json"
        artifact = json.loads(artifact_path.read_text())
        artifact["spec_source"]["path"] = f"scenarios/{self.GATE_LANE}/mumei/ymd2ord.mm"
        artifact_path.write_text(json.dumps(artifact, indent=2) + "\n")
        support["validation_artifact"]["sha256"] = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
        self._write_support_packet(tmp_path, support)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("spec_source/spec input mismatch" in problem for problem in out["problems"])

    def test_validation_artifact_malformed_provenance_fail_closed(self, tmp_path):
        support = self._r10_support(tmp_path)
        lane = ad.ROOT / "scenarios" / self.GATE_LANE
        artifact_path = lane / "spec_validation_r10_bool_boundary_candidate.json"
        artifact = json.loads(artifact_path.read_text())
        artifact["validation_provenance"]["inputs"] = []
        artifact_path.write_text(json.dumps(artifact, indent=2) + "\n")
        support["validation_artifact"]["sha256"] = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
        self._write_support_packet(tmp_path, support)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("provenance lacks a digest-bound spec input" in problem for problem in out["problems"])

    def test_validation_artifact_digest_mismatch_fail_closed(self, tmp_path):
        support = self._r10_support(tmp_path)
        support["validation_artifact"]["sha256"] = "0" * 64
        self._write_support_packet(tmp_path, support)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("validation artifact digest mismatch" in problem for problem in out["problems"])

    def test_validation_artifact_ambiguous_requirement_row_fail_closed(self, tmp_path):
        support = self._r10_support(tmp_path)
        lane = ad.ROOT / "scenarios" / self.GATE_LANE
        artifact_path = lane / "spec_validation_r10_bool_boundary_candidate.json"
        artifact = json.loads(artifact_path.read_text())
        target = next(r for r in artifact["requirements"] if r["requirement_id"] == "REQ-R10")
        artifact["requirements"].append(dict(target))
        artifact_path.write_text(json.dumps(artifact, indent=2) + "\n")
        support["validation_artifact"]["sha256"] = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
        self._write_support_packet(tmp_path, support)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("exactly one target requirement row" in problem for problem in out["problems"])

    def test_validation_artifact_extra_requirement_row_scope_violation_fail_closed(self, tmp_path):
        support = self._r10_support(tmp_path)
        lane = ad.ROOT / "scenarios" / self.GATE_LANE
        artifact_path = lane / "spec_validation_r10_bool_boundary_candidate.json"
        artifact = json.loads(artifact_path.read_text())
        extra = dict(artifact["requirements"][0])
        extra["requirement_id"] = "REQ-R7"
        artifact["requirements"].append(extra)
        artifact["requirements_summary"]["total"] = 2
        artifact["requirements_summary"]["valid"] = 2
        artifact_path.write_text(json.dumps(artifact, indent=2) + "\n")
        support["validation_artifact"]["sha256"] = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
        self._write_support_packet(tmp_path, support)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("requirements evidence is not isolated to exactly one row" in problem for problem in out["problems"])

    def test_validation_scope_violation_fail_closed(self, tmp_path):
        support = self._r10_support(tmp_path)
        lane = ad.ROOT / "scenarios" / self.GATE_LANE
        artifact_path = lane / "spec_validation_r10_bool_boundary_candidate.json"
        artifact = json.loads(artifact_path.read_text())
        artifact["validation_provenance"]["inputs"]["traceability_scope"]["live_traceability_used"] = True
        artifact_path.write_text(json.dumps(artifact, indent=2) + "\n")
        support["validation_artifact"]["sha256"] = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
        self._write_support_packet(tmp_path, support)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("scope" in problem for problem in out["problems"])

    def test_support_reference_path_outside_lane_fail_closed(self, tmp_path):
        support = self._r10_support(tmp_path)
        support["proof_certificate"]["path"] = "proofs/human-decision-application/ymd2ord-r10-formalization/bool_boundary.proof.json"
        self._write_support_packet(tmp_path, support)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("path escapes the declared lane scope" in problem for problem in out["problems"])

    def test_support_reference_symlink_lane_escape_fail_closed(self, tmp_path):
        support = self._r10_support(tmp_path)
        lane = ad.ROOT / "scenarios" / self.GATE_LANE
        cert_path = lane / "r10_candidate" / "bool_boundary.proof.json"
        outside = tmp_path / "outside-proof.json"
        shutil.copyfile(cert_path, outside)
        cert_path.unlink()
        cert_path.symlink_to(outside)
        self._write_support_packet(tmp_path, support)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("symlink component" in problem for problem in out["problems"])

    def test_certificate_clause_content_mismatch_fail_closed(self, tmp_path):
        support = self._r10_support(tmp_path)
        lane = ad.ROOT / "scenarios" / self.GATE_LANE
        cert_path = lane / "r10_candidate" / "bool_boundary.proof.json"
        cert = json.loads(cert_path.read_text())
        atom = next(a for a in cert["atoms"] if a["name"] == "bool_to_i64")
        atom["ensures"] = "result == 0"
        cert_path.write_text(json.dumps(cert, indent=2) + "\n")
        cert_digest = hashlib.sha256(cert_path.read_bytes()).hexdigest()

        candidate_path = lane / "r10_formalization_candidate.json"
        candidate = json.loads(candidate_path.read_text())
        candidate["formal_artifacts"]["proof_certificate"]["sha256"] = cert_digest
        candidate_path.write_text(json.dumps(candidate, indent=2) + "\n")
        support["candidate_artifact"]["sha256"] = hashlib.sha256(candidate_path.read_bytes()).hexdigest()

        validation_path = lane / "spec_validation_r10_bool_boundary_candidate.json"
        validation = json.loads(validation_path.read_text())
        validation["validation_provenance"]["inputs"]["boundary_proof_certificate"]["sha256"] = cert_digest
        validation_path.write_text(json.dumps(validation, indent=2) + "\n")
        support["validation_artifact"]["sha256"] = hashlib.sha256(validation_path.read_bytes()).hexdigest()

        support["proof_certificate"]["sha256"] = cert_digest
        support["consumer_recheck"]["certificates"][0]["sha256"] = cert_digest
        self._write_support_packet(tmp_path, support)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("proof certificate atom 'bool_to_i64' ensures does not match" in problem for problem in out["problems"])

    def test_unavailable_verify_cert_binary_fail_closed(self, tmp_path):
        support = self._r10_support(tmp_path)
        lane = ad.ROOT / "scenarios" / self.GATE_LANE
        trace_path = lane / "agent_traceability.json"
        trace = json.loads(trace_path.read_text())
        target = next(r for r in trace["requirements"] if r["requirement_id"] == "REQ-R10")
        target["linked_clauses"] = support["proposed_linked_clauses"]
        trace_path.write_text(json.dumps(trace, ensure_ascii=False) + "\n")
        self._write_support_packet(tmp_path, support)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), str(tmp_path / "missing-mumei"), tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("consumer recheck failed" in problem for problem in out["problems"])

    def test_tampered_certificate_verify_cert_recheck_fail_closed(self, tmp_path):
        support = self._r10_support(tmp_path)
        lane = ad.ROOT / "scenarios" / self.GATE_LANE
        cert_path = lane / "r10_candidate" / "bool_boundary.proof.json"
        cert = json.loads(cert_path.read_text())
        cert["atoms"][0]["proof_hash"] = "0" * 64
        cert_path.write_text(json.dumps(cert, indent=2) + "\n")
        cert_digest = hashlib.sha256(cert_path.read_bytes()).hexdigest()

        candidate_path = lane / "r10_formalization_candidate.json"
        candidate = json.loads(candidate_path.read_text())
        candidate["formal_artifacts"]["proof_certificate"]["sha256"] = cert_digest
        candidate_path.write_text(json.dumps(candidate, indent=2) + "\n")
        support["candidate_artifact"]["sha256"] = hashlib.sha256(candidate_path.read_bytes()).hexdigest()

        validation_path = lane / "spec_validation_r10_bool_boundary_candidate.json"
        validation = json.loads(validation_path.read_text())
        validation["validation_provenance"]["inputs"]["boundary_proof_certificate"]["sha256"] = cert_digest
        validation_path.write_text(json.dumps(validation, indent=2) + "\n")
        support["validation_artifact"]["sha256"] = hashlib.sha256(validation_path.read_bytes()).hexdigest()

        support["proof_certificate"]["sha256"] = cert_digest
        support["consumer_recheck"]["certificates"][0]["sha256"] = cert_digest
        self._write_support_packet(tmp_path, support)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("consumer recheck failed" in problem for problem in out["problems"])

    def test_certificate_digest_mismatch_fail_closed(self, tmp_path):
        support = self._r10_support(tmp_path)
        support["proof_certificate"]["sha256"] = "0" * 64
        self._write_support_packet(tmp_path, support)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("proof certificate digest mismatch" in problem for problem in out["problems"])

    def test_trusted_dependency_certificate_atom_fail_closed(self, tmp_path):
        support = self._r10_support(tmp_path)
        lane = ad.ROOT / "scenarios" / self.GATE_LANE
        cert_path = lane / "mumei" / "ymd2ord.proof.json"
        cert = json.loads(cert_path.read_text())
        cert["atoms"][0]["status"] = "trusted"
        cert_path.write_text(json.dumps(cert, indent=2) + "\n")
        cert_digest = hashlib.sha256(cert_path.read_bytes()).hexdigest()

        candidate_path = lane / "r10_formalization_candidate.json"
        candidate = json.loads(candidate_path.read_text())
        candidate["formal_artifacts"]["dependency_proof_certificate"]["sha256"] = cert_digest
        candidate["formal_artifacts"]["dependency_proof_certificate"]["atom_status"] = "trusted"
        candidate_path.write_text(json.dumps(candidate, indent=2) + "\n")
        support["candidate_artifact"]["sha256"] = hashlib.sha256(candidate_path.read_bytes()).hexdigest()

        validation_path = lane / "spec_validation_r10_bool_boundary_candidate.json"
        validation = json.loads(validation_path.read_text())
        validation["validation_provenance"]["inputs"]["dependency_proof_certificate"]["sha256"] = cert_digest
        validation_path.write_text(json.dumps(validation, indent=2) + "\n")
        support["validation_artifact"]["sha256"] = hashlib.sha256(validation_path.read_bytes()).hexdigest()
        support["consumer_recheck"]["certificates"][1]["sha256"] = cert_digest

        self._write_support_packet(tmp_path, support)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("consumer recheck certificate" in problem and "is not verified" in problem for problem in out["problems"])

    def test_consumer_certificate_set_mismatch_fail_closed(self, tmp_path):
        support = self._r10_support(tmp_path)
        support["consumer_recheck"]["certificates"] = support["consumer_recheck"]["certificates"][:1]
        self._write_support_packet(tmp_path, support)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("consumer recheck certificate set does not exactly match" in problem for problem in out["problems"])

    def test_consumer_certificate_contract_pair_mismatch_fail_closed(self, tmp_path):
        support = self._r10_support(tmp_path)
        support["consumer_recheck"]["certificates"][0]["contract_sha256"] = "0" * 64
        self._write_support_packet(tmp_path, support)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("contract digest mismatch" in problem or "contract is not one of the digest-bound" in problem for problem in out["problems"])

    def test_unavailable_certificate_is_invalid_not_absent(self, tmp_path):
        support = self._r10_support(tmp_path)
        support["proof_certificate"] = {"required": False, "unavailable_reason": "certificate unavailable in this fixture"}
        self._write_support_packet(tmp_path, support)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("proof certificate unavailable" in problem for problem in out["problems"])

    def test_malformed_formalization_section_fail_closed(self, tmp_path):
        lane = ad.ROOT / "scenarios" / self.GATE_LANE
        packet = lane / "decision_packets" / "R10.json"
        packet_doc = json.loads(packet.read_text())
        packet_doc["formalization"] = "agent_proposed_unendorsed"
        packet.write_text(json.dumps(packet_doc))
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("formalization section" in problem for problem in out["problems"])

    def test_malformed_support_contract_fail_closed(self, tmp_path):
        support = self._r10_support(tmp_path)
        del support["candidate_artifact"]
        self._write_support_packet(tmp_path, support)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("keys differ from the closed v0 layout" in problem for problem in out["problems"])

    @pytest.mark.parametrize(
        "self_certification",
        [
            "independently verified by the producer",
            "production-ready evidence",
            "LGTM",
            "correctness verified by the producer",
            "trusted evidence",
        ],
    )
    def test_producer_self_certification_language_fail_closed(self, tmp_path, self_certification):
        support = self._r10_support(tmp_path)
        support["boundary"] += "; " + self_certification
        self._write_support_packet(tmp_path, support)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("producer self-certification" in problem for problem in out["problems"])

    def test_multiple_mm_without_exact_declaration_is_ambiguous_and_row_stays_open(self, tmp_path):
        lane = ad.ROOT / "scenarios" / self.GATE_LANE
        packet = lane / "decision_packets" / "R10.json"
        packet_doc = json.loads(packet.read_text())
        packet_doc["digest_bound_references"] = []
        packet.write_text(json.dumps(packet_doc))
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["revalidation"]["status"] == "not_established"
        assert "ambiguity fails closed" in out["revalidation"]["reason"]
        assert self.GATE_ROW in out["readiness_diff"]["after_open_rows"]

    def test_validation_evidence_symlink_multiple_mm_fail_closed(self, tmp_path):
        lane = ad.ROOT / "scenarios" / self.GATE_LANE
        artifact_path = lane / "spec_validation_after_epoch_refinement_reqlinked.json"
        outside = tmp_path / "outside-validation.json"
        shutil.copyfile(artifact_path, outside)
        artifact_path.unlink()
        artifact_path.symlink_to(outside)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["revalidation"]["status"] == "not_established"
        assert "symlink component" in out["revalidation"]["reason"]
        assert self.GATE_ROW in out["readiness_diff"]["after_open_rows"]

    def test_stale_validation_evidence_digest_multiple_mm_fail_closed(self, tmp_path):
        lane = ad.ROOT / "scenarios" / self.GATE_LANE
        packet = lane / "decision_packets" / "R10.json"
        packet_doc = json.loads(packet.read_text())
        packet_doc["digest_bound_references"][0]["sha256"] = "0" * 64
        packet.write_text(json.dumps(packet_doc))
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["revalidation"]["status"] == "not_established"
        assert "stale validation input fails closed" in out["revalidation"]["reason"]
        assert self.GATE_ROW in out["readiness_diff"]["after_open_rows"]

    def test_validation_spec_source_mismatch_multiple_mm_fail_closed(self, tmp_path):
        lane = ad.ROOT / "scenarios" / self.GATE_LANE
        artifact_path = lane / "spec_validation_after_epoch_refinement_reqlinked.json"
        artifact = json.loads(artifact_path.read_text())
        artifact["spec_source"]["path"] = f"scenarios/{self.GATE_LANE}/mumei/adjacent_date.mm"
        artifact_path.write_text(json.dumps(artifact, indent=2) + "\n")
        packet = lane / "decision_packets" / "R10.json"
        packet_doc = json.loads(packet.read_text())
        packet_doc["digest_bound_references"][0]["sha256"] = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
        packet.write_text(json.dumps(packet_doc))
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["revalidation"]["status"] == "not_established"
        assert "spec_source/spec input mismatch" in out["revalidation"]["reason"]
        assert self.GATE_ROW in out["readiness_diff"]["after_open_rows"]

    def test_malformed_validation_provenance_multiple_mm_fail_closed(self, tmp_path):
        lane = ad.ROOT / "scenarios" / self.GATE_LANE
        artifact_path = lane / "spec_validation_after_epoch_refinement_reqlinked.json"
        artifact = json.loads(artifact_path.read_text())
        artifact["validation_provenance"]["inputs"] = []
        artifact_path.write_text(json.dumps(artifact, indent=2) + "\n")
        packet = lane / "decision_packets" / "R10.json"
        packet_doc = json.loads(packet.read_text())
        packet_doc["digest_bound_references"][0]["sha256"] = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
        packet.write_text(json.dumps(packet_doc))
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["revalidation"]["status"] == "not_established"
        assert "lacks a digest-bound spec input" in out["revalidation"]["reason"]
        assert self.GATE_ROW in out["readiness_diff"]["after_open_rows"]

    def test_hidden_post_copy_mutation_fail_closed(self, tmp_path, monkeypatch):
        fixed_tmp = tmp_path / "fixed-apply-tmp"

        class FixedTemporaryDirectory:
            def __init__(self, prefix=None):
                fixed_tmp.mkdir()

            def __enter__(self):
                return str(fixed_tmp)

            def __exit__(self, exc_type, exc, tb):
                shutil.rmtree(fixed_tmp, ignore_errors=True)
                return False

        original_transition = ad.apply_decided_row_transition

        def poisoned_transition(*args, **kwargs):
            new_text, changes, doc_changes = original_transition(*args, **kwargs)
            (fixed_tmp / "lane_copy" / "hidden-post-copy-edit.txt").write_text("hidden edit", encoding="utf-8")
            cache_file = fixed_tmp / "lane_copy" / "mumei" / ".mumei" / "cache" / "verification_cache.json"
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text("{}", encoding="utf-8")
            reqs = json.loads(new_text)
            other = next(r for r in reqs["requirements"] if r["id"] != self.GATE_ROW)
            other["hidden_post_copy_field"] = "hidden mutation"
            new_text = json.dumps(reqs, indent=2) + "\n"
            scenario_json = fixed_tmp / "lane_copy" / "scenario.json"
            scenario_json.write_text(scenario_json.read_text(encoding="utf-8") + " ", encoding="utf-8")
            return new_text, changes, doc_changes

        monkeypatch.setattr(ad.tempfile, "TemporaryDirectory", FixedTemporaryDirectory)
        monkeypatch.setattr(ad, "apply_decided_row_transition", poisoned_transition)
        out = ad.apply_decision(self.GATE_LANE, self.GATE_ROW, self._event(tmp_path), self._real_mumei(), tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("hidden post-copy lane mutation" in problem and "hidden-post-copy-edit.txt" in problem for problem in out["problems"])
        assert any("modified:scenario.json" in problem for problem in out["problems"])
        assert any("added:mumei/.mumei/cache/verification_cache.json" in problem for problem in out["problems"])
        assert any("non-target requirements row changed" in problem for problem in out["problems"])
