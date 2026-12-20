"""Tests for the reformulate decision application machinery (slice 2, command v2).

Replacement carries NO strengthening guarantee: exact human-typed clause
content is mechanically spliced in, the full before/after diff is disclosed,
and the decision stays a business/domain record — never correctness,
adequacy, approval, or semantic-equivalence evidence. Anything malformed,
ambiguous, partial, or unverifiable fails closed with the row left open.
"""

import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import apply_ingested_decision as aid  # noqa: E402
import ingest_human_decision as ihd  # noqa: E402
import reformulate as rf  # noqa: E402
import run_decision_rehearsal as rd  # noqa: E402
import validate_decision_record as vdr  # noqa: E402
from migration_decision_fixtures import consumed_packet, copy_open_lane  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LANE = "real_migration_ymd2ord"


@pytest.fixture(autouse=True)
def open_lane(tmp_path, monkeypatch):
    copy_open_lane(tmp_path, LANE, ("R10",))
    monkeypatch.setattr(aid, "ROOT", tmp_path)
    monkeypatch.setattr(rd, "ROOT", tmp_path)


def _find_mumei_bin():
    if os.environ.get("MUMEI_BIN"):
        return os.environ["MUMEI_BIN"]
    for candidate in (
        ROOT.parent / "mumei" / "target" / "release" / "mumei",
        ROOT.parent / "mumei" / "target" / "debug" / "mumei",
    ):
        try:
            if candidate.is_file():
                return str(candidate)
        except OSError:
            continue
    return "mumei"


MUMEI_BIN = _find_mumei_bin()
SPEC = (ROOT / "scenarios" / LANE / "mumei" / "ymd2ord.mm").read_text()
V2 = "mumei-demo.human-decision-command/v2"

REVISED = [{"atom": "is_leap_year", "clause_type": "requires", "clause_text": "year <= 9999 && year >= 1970"}]


def _command(decision="reformulate", schema=V2, revised=None, **overrides):
    cmd = {
        "schema": schema,
        "lane": LANE,
        "requirement_id": "R10",
        "decision": decision,
        "rationale": "the requires ordering is restated in the house style for readability",
        "affected_rows": [],
    }
    if schema.endswith("/v2"):
        cmd["revised_clauses"] = revised if revised is not None else list(REVISED)
    cmd.update(overrides)
    return json.dumps(cmd)


def _record(decision="reformulate", revised=None):
    rec = {
        "schema": vdr.SCHEMA,
        "lane": LANE,
        "row": "R10",
        "decision": decision,
        "rationale": "the requires ordering is restated in the house style for readability",
        "affected_rows": [],
        "authority": {"class": "agent-authored-rehearsal"},
        "packet_binding": {"packet_sha256": hashlib.sha256(consumed_packet(LANE, "R10").read_bytes()).hexdigest()},
    }
    if revised is not None:
        rec["revised_clauses"] = revised
    return rec


def _write_record(tmp_path, rec):
    p = tmp_path / "record.json"
    p.write_text(json.dumps(rec))
    return p


def _event_for(cmd_body, tmp_path):
    body_sha = hashlib.sha256(cmd_body.encode()).hexdigest()
    event = {
        "schema": "mumei-demo.external-decision-event/v0",
        "record_provenance": {"kind": "test-fixture", "explicitly_synthetic": True, "note": "fixture event for machinery tests — never a real external occurrence claim"},
        "event": {
            "kind": "github_issue_comment",
            "url": "https://github.com/mumei-lang/mumei-demo/issues/565#issuecomment-1",
            "actor": "AkiraTamai",
            "body": cmd_body,
            "body_sha256": body_sha,
        },
    }
    ep = tmp_path / "event.json"
    ep.write_text(json.dumps(event))
    return ep


class TestCommandV2Extraction:
    def test_v2_valid_extracts(self):
        cmd, err = ihd.extract_command(_command())
        assert err is None and cmd["decision"] == "reformulate"
        assert cmd["revised_clauses"][0]["atom"] == "is_leap_year"

    def test_v2_decision_mismatch_fails_closed(self):
        cmd, err = ihd.extract_command(_command(decision="narrow_domain"))
        assert cmd is None and "mismatch" in err

    def test_v2_extra_key_fails_closed(self):
        cmd, err = ihd.extract_command(_command(extra_field="x"))
        assert cmd is None and "extra" in err

    def test_v2_missing_revised_clauses_fails_closed(self):
        body = json.loads(_command())
        del body["revised_clauses"]
        cmd, err = ihd.extract_command(json.dumps(body))
        assert cmd is None

    def test_v2_empty_list_fails_closed(self):
        cmd, err = ihd.extract_command(_command(revised=[]))
        assert cmd is None and "empty" in err

    def test_v2_unknown_clause_type_fails_closed(self):
        cmd, err = ihd.extract_command(_command(revised=[{"atom": "a", "clause_type": "invariant", "clause_text": "x"}]))
        assert cmd is None

    def test_v2_body_clause_type_fails_closed(self):
        cmd, err = ihd.extract_command(_command(revised=[{"atom": "a", "clause_type": "body", "clause_text": "x"}]))
        assert cmd is None and "body" in err

    def test_v2_semicolon_in_text_fails_closed(self):
        cmd, err = ihd.extract_command(_command(revised=[{"atom": "a", "clause_type": "requires", "clause_text": "x; y"}]))
        assert cmd is None

    def test_v2_item_extra_key_fails_closed(self):
        cmd, err = ihd.extract_command(_command(revised=[{"atom": "a", "clause_type": "requires", "clause_text": "x", "note": "n"}]))
        assert cmd is None

    def test_v2_whitespace_padded_text_fails_closed(self):
        padded = [{"atom": "a", "clause_type": "requires", "clause_text": "  year >= 0  "}]
        cmd, err = ihd.extract_command(_command(revised=padded))
        assert cmd is None and "whitespace" in err

    def test_v2_duplicate_target_fails_closed(self):
        dup = [{"atom": "a", "clause_type": "requires", "clause_text": "x"}, {"atom": "a", "clause_type": "requires", "clause_text": "y"}]
        cmd, err = ihd.extract_command(_command(revised=dup))
        assert cmd is None and "uplicate" in err

    def test_v1_regression_still_narrow_only(self):
        narrow = {"schema": "mumei-demo.human-decision-command/v1", "lane": LANE, "requirement_id": "R10", "decision": "reformulate",
                  "rationale": "x" * 25, "affected_rows": [],
                  "domain_restriction": {"atom": "a", "clause_type": "requires", "parameter": "year", "added_constraint": "year <= 5"}}
        cmd, err = ihd.extract_command(json.dumps(narrow))
        assert cmd is None and "narrow_domain" in err


class TestRecordValidation:
    def test_reformulate_without_clauses_fails_closed(self):
        rec = _record()
        problems = vdr.validate_record(rec, packet_bytes=consumed_packet(LANE, "R10").read_bytes(), open_rows={"R10"}, lane=LANE)
        assert any("revised_clauses" in p for p in problems)

    def test_clauses_with_wrong_decision_fail_closed(self):
        rec = _record(decision="accept", revised=list(REVISED))
        problems = vdr.validate_record(rec, packet_bytes=consumed_packet(LANE, "R10").read_bytes(), open_rows={"R10"}, lane=LANE)
        assert any("schema/decision mismatch" in p or "revised_clauses present" in p for p in problems)

    def test_valid_reformulate_record_passes(self):
        rec = _record(revised=list(REVISED))
        problems = vdr.validate_record(rec, packet_bytes=consumed_packet(LANE, "R10").read_bytes(), open_rows={"R10"}, lane=LANE)
        assert problems == []


class TestReformulationUnit:
    def test_exact_replacement_disclosed(self):
        res = rf.apply_reformulation(SPEC, list(REVISED))
        assert res["status"] == "reformulated"
        diff = res["clause_diffs"][0]
        assert diff["before_exact"].strip() == "year >= 1970 && year <= 9999"
        # exact human-typed bytes — never normalized, never stripped
        assert diff["after_exact"] == " year <= 9999 && year >= 1970"

    def test_non_target_bytes_preserved(self):
        res = rf.apply_reformulation(SPEC, list(REVISED))
        new = res["spec_text"]
        # reverting the single replacement reproduces the original spec exactly
        assert new.replace("year <= 9999 && year >= 1970", "year >= 1970 && year <= 9999", 1) == SPEC

    def test_missing_atom_no_partial_write(self):
        res = rf.apply_reformulation(SPEC, [{"atom": "no_such_atom", "clause_type": "requires", "clause_text": "x"}])
        assert res["status"] == "not_established"
        assert "spec_text" not in res

    def test_multi_clause_atomic_application(self):
        both = [
            {"atom": "is_leap_year", "clause_type": "requires", "clause_text": "year <= 9999 && year >= 1970"},
            {"atom": "missing_atom", "clause_type": "requires", "clause_text": "x"},
        ]
        res = rf.apply_reformulation(SPEC, both)
        assert res["status"] == "not_established"

    def test_structure_injection_rejected(self):
        assert rf.validate_revised_clauses([{"atom": "a", "clause_type": "requires", "clause_text": "x\natom evil("}])
        assert rf.validate_revised_clauses([{"atom": "a", "clause_type": "requires", "clause_text": "x body: {"}])

    def test_weakening_shaped_change_is_disclosed_not_hidden(self):
        weaker = [{"atom": "is_leap_year", "clause_type": "requires", "clause_text": "year >= 0"}]
        res = rf.apply_reformulation(SPEC, weaker)
        assert res["status"] == "reformulated"
        diff = res["clause_diffs"][0]
        # the weakening is visible in the exact diff — nothing is hidden
        assert "1970" in diff["before_exact"] and "1970" not in diff["after_exact"]
        assert "no strengthening guarantee" in res["detail"] or "NO strengthening" in res["detail"]


@pytest.mark.skipif(not Path(MUMEI_BIN).is_file() and MUMEI_BIN == "mumei", reason="mumei binary unavailable")
class TestRehearsalIntegration:
    def test_reformulate_measured_success_formalizes(self, tmp_path):
        rec = _record(revised=list(REVISED))
        out = rd.run_rehearsal(LANE, "R10", _write_record(tmp_path, rec), MUMEI_BIN, tmp_path / "out")
        assert out["status"] == "rehearsed"
        assert out["reformulation"]["status"] == "reformulated"
        assert out["revalidation"]["status"] == "measured"
        assert out["revalidation"]["verifier_status"] == "success"
        after = json.loads((tmp_path / "out" / "requirements.after.json").read_text())
        row = next(r for r in after["requirements"] if r["id"] == "R10")
        assert row["status"] == "formalized"
        assert "decision_provenance" not in row

    def test_reformulate_unparseable_row_stays_open(self, tmp_path):
        bad = [{"atom": "is_leap_year", "clause_type": "requires", "clause_text": "year ++++ 5"}]
        rec = _record(revised=bad)
        out = rd.run_rehearsal(LANE, "R10", _write_record(tmp_path, rec), MUMEI_BIN, tmp_path / "out")
        assert out["status"] == "rehearsed"
        after = json.loads((tmp_path / "out" / "requirements.after.json").read_text())
        row = next(r for r in after["requirements"] if r["id"] == "R10")
        assert row["status"] == "unformalized"

    def test_reformulate_weakening_disclosed_not_promoted(self, tmp_path):
        weaker = [{"atom": "is_leap_year", "clause_type": "requires", "clause_text": "year >= 0"}]
        rec = _record(revised=weaker)
        out = rd.run_rehearsal(LANE, "R10", _write_record(tmp_path, rec), MUMEI_BIN, tmp_path / "out")
        diff = out["spec_edit"]["clause_diffs"][0]
        assert "1970" in diff["before_exact"] and "1970" not in diff["after_exact"]
        # weakening is never promoted: the artifact carries explicit boundary
        # language disclaiming approval/correctness/adequacy rather than claiming it
        blob = json.dumps(out).lower()
        assert "never correctness" in blob or "never approval" in blob or "nothing here is approval" in blob
        assert "no strengthening guarantee" in blob

    def test_real_lane_bytes_untouched(self, tmp_path):
        lane_dir = aid.ROOT / "scenarios" / LANE
        before = rd.lane_digests(lane_dir)
        rec = _record(revised=list(REVISED))
        rd.run_rehearsal(LANE, "R10", _write_record(tmp_path, rec), MUMEI_BIN, tmp_path / "out")
        assert rd.lane_digests(lane_dir) == before


@pytest.mark.skipif(not Path(MUMEI_BIN).is_file() and MUMEI_BIN == "mumei", reason="mumei binary unavailable")
class TestApplyPathIntegration:
    def _apply(self, tmp_path, revised):
        event_path = _event_for(_command(revised=revised), tmp_path)
        return aid.apply_decision(LANE, "R10", event_path, MUMEI_BIN, tmp_path / "applied")

    def test_apply_reformulate_measured_success_formalizes(self, tmp_path):
        out = self._apply(tmp_path, list(REVISED))
        assert out["status"] == "applied_to_copy"
        assert out["spec_edit"]["mode"] == "reformulated"
        assert out["revalidation"]["verifier_status"] == "success"
        after = json.loads((tmp_path / "applied" / "requirements.after.json").read_text())
        row = next(r for r in after["requirements"] if r["id"] == "R10")
        assert row["status"] == "formalized"
        assert "decision_provenance" not in row

    def test_apply_revalidation_failure_row_open(self, tmp_path):
        out = self._apply(tmp_path, [{"atom": "is_leap_year", "clause_type": "requires", "clause_text": "year ++++ 5"}])
        assert out["status"] == "applied_to_copy"
        after = json.loads((tmp_path / "applied" / "requirements.after.json").read_text())
        row = next(r for r in after["requirements"] if r["id"] == "R10")
        assert row["status"] == "unformalized"

    def test_apply_real_lane_bytes_untouched(self, tmp_path):
        lane_dir = aid.ROOT / "scenarios" / LANE
        before = rd.lane_digests(lane_dir)
        self._apply(tmp_path, list(REVISED))
        assert rd.lane_digests(lane_dir) == before

    def test_apply_full_diff_disclosure_in_artifact(self, tmp_path):
        out = self._apply(tmp_path, list(REVISED))
        diff = out["spec_edit"]["clause_diffs"][0]
        assert diff["before_exact"].strip() == "year >= 1970 && year <= 9999"
        assert diff["after_exact"].strip() == "year <= 9999 && year >= 1970"

    def test_apply_missing_atom_no_partial_write_row_open(self, tmp_path):
        out = self._apply(tmp_path, [{"atom": "ghost", "clause_type": "requires", "clause_text": "x"}])
        assert out["status"] == "applied_to_copy"
        assert out["spec_edit"] is None
        after = json.loads((tmp_path / "applied" / "requirements.after.json").read_text())
        row = next(r for r in after["requirements"] if r["id"] == "R10")
        assert row["status"] == "unformalized"


class TestMultiFileAtomicity:
    def _spec(self, atom, clause):
        return f"atom {atom}(x: i64) -> i64\n  requires: {clause};\n  ensures: result >= 0;\n  body: {{ x }}\n"

    def test_cross_file_failure_writes_nothing(self, tmp_path):
        f1 = tmp_path / "a.mm"
        f2 = tmp_path / "b.mm"
        f1.write_text(self._spec("alpha", "x >= 1"))
        f2.write_text(self._spec("beta", "x >= 2"))
        before1, before2 = f1.read_text(), f2.read_text()
        record = {"row": "R10", "revised_clauses": [
            {"atom": "alpha", "clause_type": "requires", "clause_text": "x >= 10"},
            {"atom": "beta", "clause_type": "requires", "clause_text": "x >= 20"},
            {"atom": "ghost", "clause_type": "requires", "clause_text": "x"},
        ]}
        status, edit, actions = rf.apply_decision_reformulation(record, [f1, f2])
        assert status["status"] == "not_established"
        assert edit is None
        assert f1.read_text() == before1 and f2.read_text() == before2

    def test_cross_file_success_writes_both(self, tmp_path):
        f1 = tmp_path / "a.mm"
        f2 = tmp_path / "b.mm"
        f1.write_text(self._spec("alpha", "x >= 1"))
        f2.write_text(self._spec("beta", "x >= 2"))
        record = {"row": "R10", "revised_clauses": [
            {"atom": "alpha", "clause_type": "requires", "clause_text": "x >= 10"},
            {"atom": "beta", "clause_type": "requires", "clause_text": "x >= 20"},
        ]}
        status, edit, actions = rf.apply_decision_reformulation(record, [f1, f2])
        assert status["status"] == "reformulated"
        assert "x >= 10" in f1.read_text() and "x >= 20" in f2.read_text()
        assert len(edit["clause_diffs"]) == 2

    def test_atom_in_both_files_ambiguous_fails_closed(self, tmp_path):
        f1 = tmp_path / "a.mm"
        f2 = tmp_path / "b.mm"
        f1.write_text(self._spec("alpha", "x >= 1"))
        f2.write_text(self._spec("alpha", "x >= 2"))
        record = {"row": "R10", "revised_clauses": [{"atom": "alpha", "clause_type": "requires", "clause_text": "x >= 10"}]}
        status, edit, actions = rf.apply_decision_reformulation(record, [f1, f2])
        assert status["status"] == "not_established"
        assert "x >= 10" not in f1.read_text() and "x >= 10" not in f2.read_text()


@pytest.mark.skipif(not Path(MUMEI_BIN).is_file() and MUMEI_BIN == "mumei", reason="mumei binary unavailable")
class TestRevalidationShapeConsumerCompat:
    """consumer-pilot#115 re-computes revalidation["spec_sha256"] and
    revalidation["spec_unchanged"] as a digest-binding contract — the producer
    shape must not regress for single-file verification."""

    def test_apply_reformulate_single_file_top_level_fields(self, tmp_path):
        event_path = _event_for(_command(revised=list(REVISED)), tmp_path)
        out = aid.apply_decision(LANE, "R10", event_path, MUMEI_BIN, tmp_path / "applied")
        rev = out["revalidation"]
        assert rev["status"] == "measured"
        assert "spec_sha256" in rev and "spec_unchanged" in rev
        # spec_sha256 is exactly the per-file sha of the edited copied spec
        assert rev["spec_sha256"] == rev["per_file"][0]["spec_sha256"]
        # the spec WAS edited, so it differs from real-lane bytes
        assert rev["spec_unchanged"] is False

    def test_apply_accepts_accept_decision_top_level_fields(self, tmp_path):
        lane_dir = tmp_path / "scenarios" / LANE
        packet_path = lane_dir / "decision_packets" / "R10.json"
        packet = json.loads(packet_path.read_text())
        validation_rel = f"scenarios/{LANE}/spec_validation_after_epoch_refinement_reqlinked.json"
        packet["digest_bound_references"] = [{
            "label": "validation_evidence",
            "path": validation_rel,
            "present": True,
            "sha256": hashlib.sha256((lane_dir / "spec_validation_after_epoch_refinement_reqlinked.json").read_bytes()).hexdigest(),
        }]
        packet_path.write_text(json.dumps(packet))
        body = json.loads(_command(schema="mumei-demo.human-decision-command/v0", decision="accept"))
        event_path = _event_for(json.dumps(body), tmp_path)
        out = aid.apply_decision(LANE, "R10", event_path, MUMEI_BIN, tmp_path / "applied2")
        rev = out["revalidation"]
        assert rev["status"] == "measured"
        assert "spec_sha256" in rev and "spec_unchanged" in rev
        # unedited copy is byte-identical to the real lane
        assert rev["spec_unchanged"] is True

    def test_rehearsal_reformulate_top_level_fields(self, tmp_path):
        rec = _record(revised=list(REVISED))
        out = rd.run_rehearsal(LANE, "R10", _write_record(tmp_path, rec), MUMEI_BIN, tmp_path / "out")
        rev = out["revalidation"]
        assert rev["status"] == "measured"
        assert "spec_sha256" in rev and "spec_unchanged" in rev
        assert rev["spec_unchanged"] is False
