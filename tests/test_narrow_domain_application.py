"""Tests for the narrow_domain decision application machinery (slice 1).

Strengthening by construction only: the human-typed exact constraint is
mechanically conjoined onto requires; ensures/body byte-unchanged; confirmatory
narrow never double-strengthens; anything malformed, ambiguous, weakening-
shaped, or unverifiable fails closed with the row left open.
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
import narrow_domain as nd  # noqa: E402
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


def _command(decision="narrow_domain", schema="mumei-demo.human-decision-command/v1", restriction=None, **overrides):
    cmd = {
        "schema": schema,
        "lane": LANE,
        "requirement_id": "R10",
        "decision": decision,
        "rationale": "years 1970..9999 are a deliberate bounded contract domain for this slice",
        "affected_rows": [],
    }
    if schema.endswith("/v1"):
        cmd["domain_restriction"] = restriction if restriction is not None else {
            "atom": "is_leap_year", "clause_type": "requires", "parameter": "year", "added_constraint": "year <= 4099",
        }
    cmd.update(overrides)
    return json.dumps(cmd)


def _record(decision="narrow_domain", restriction=None):
    rec = {
        "schema": vdr.SCHEMA,
        "lane": LANE,
        "row": "R10",
        "decision": decision,
        "rationale": "years 1970..9999 are a deliberate bounded contract domain for this slice",
        "affected_rows": [],
        "authority": {"class": "agent-authored-rehearsal"},
        "packet_binding": {"packet_sha256": hashlib.sha256(consumed_packet(LANE, "R10").read_bytes()).hexdigest()},
    }
    if restriction is not None:
        rec["domain_restriction"] = restriction
    return rec


RESTRICTION = {"atom": "is_leap_year", "clause_type": "requires", "parameter": "year", "added_constraint": "year <= 4099"}


class TestCommandV1Extraction:
    def test_v1_narrow_command_extracts(self):
        cmd, problem = ihd.extract_command(_command())
        assert problem is None
        assert cmd["domain_restriction"]["added_constraint"] == "year <= 4099"

    def test_v1_with_non_narrow_decision_fails_closed(self):
        cmd, problem = ihd.extract_command(_command(decision="accept"))
        assert cmd is None
        assert "mismatch" in problem

    def test_v1_missing_restriction_key_fails(self):
        body = json.loads(_command())
        del body["domain_restriction"]
        cmd, problem = ihd.extract_command(json.dumps(body))
        assert cmd is None
        assert "keys" in problem

    def test_v1_extra_key_fails(self):
        body = json.loads(_command())
        body["notes"] = "natural language contamination"
        cmd, problem = ihd.extract_command(json.dumps(body))
        assert cmd is None
        assert "keys" in problem

    def test_v1_malformed_restriction_fails(self):
        bad = {"atom": "is_leap_year", "clause_type": "ensures", "parameter": "year", "added_constraint": "x"}
        cmd, problem = ihd.extract_command(_command(restriction=bad))
        assert cmd is None
        assert "requires" in problem

    def test_v1_restriction_wrong_keys_fails(self):
        bad = {"atom": "is_leap_year", "clause_type": "requires", "added_constraint": "x"}
        cmd, problem = ihd.extract_command(_command(restriction=bad))
        assert cmd is None

    def test_v0_accept_backward_compatible(self):
        body = _command(decision="accept", schema="mumei-demo.human-decision-command/v0")
        cmd, problem = ihd.extract_command(body)
        assert problem is None
        assert cmd["decision"] == "accept"
        assert "domain_restriction" not in cmd

    def test_unknown_schema_version_fails(self):
        cmd, problem = ihd.extract_command(_command(schema="mumei-demo.human-decision-command/v2"))
        assert cmd is None


class TestRecordRestrictionValidation:
    def test_narrow_with_valid_restriction_passes(self):
        problems = vdr.validate_record(_record(restriction=RESTRICTION), packet_bytes=None, open_rows={"R10"}, lane=LANE)
        assert not any("domain_restriction" in p or "restriction" in p for p in problems)

    def test_restriction_with_accept_decision_fails(self):
        problems = vdr.validate_record(_record(decision="accept", restriction=RESTRICTION), packet_bytes=None, open_rows={"R10"}, lane=LANE)
        assert any("mismatch" in p for p in problems)

    def test_malformed_restriction_in_record_fails(self):
        bad = {"atom": "x", "clause_type": "ensures", "parameter": "y", "added_constraint": "z"}
        problems = vdr.validate_record(_record(restriction=bad), packet_bytes=None, open_rows={"R10"}, lane=LANE)
        assert any("requires" in p for p in problems)


class TestNarrowingUnit:
    def test_strengthening_conjunction_exact_shape(self):
        result = nd.apply_narrowing(SPEC, atom="is_leap_year", added_constraint="year <= 4099")
        assert result["status"] == "strengthened"
        assert "year >= 1970 && year <= 9999 && (year <= 4099);" in result["spec_text"]

    def test_ensures_body_byte_unchanged(self):
        result = nd.apply_narrowing(SPEC, atom="is_leap_year", added_constraint="year <= 4099")
        assert result["status"] == "strengthened"
        for marker in ("ensures:", "body:", "atom days_before_month", "atom ymd2ord_epoch_day"):
            old_section = SPEC[SPEC.index(marker):]
            new_section = result["spec_text"][result["spec_text"].index(marker):]
            assert old_section == new_section

    def test_confirmatory_exact_conjunct_no_double_strengthening(self):
        result = nd.apply_narrowing(SPEC, atom="is_leap_year", added_constraint="year >= 1970")
        assert result["status"] == "confirmatory"
        assert result["spec_text"] == SPEC

    def test_confirmatory_whitespace_insensitive_exact(self):
        result = nd.apply_narrowing(SPEC, atom="is_leap_year", added_constraint="year  >=   1970")
        assert result["status"] == "confirmatory"

    def test_similar_but_distinct_constraint_is_not_confirmatory(self):
        result = nd.apply_narrowing(SPEC, atom="is_leap_year", added_constraint="year >= 1971")
        assert result["status"] == "strengthened"

    def test_missing_atom_never_guessed(self):
        result = nd.apply_narrowing(SPEC, atom="nonexistent_atom", added_constraint="x > 0")
        assert result["status"] == "not_established"

    def test_constraint_cannot_target_ensures(self):
        problems = nd.validate_domain_restriction({"atom": "a", "clause_type": "ensures", "parameter": "p", "added_constraint": "x"})
        assert any("requires" in p for p in problems)


def _write_record(tmp_path, rec):
    rp = tmp_path / "record.json"
    rp.write_text(json.dumps(rec))
    return rp


@pytest.mark.skipif(not Path(MUMEI_BIN).is_file() and MUMEI_BIN == "mumei", reason="mumei binary unavailable")
class TestRehearsalIntegration:
    def test_strengthened_narrow_transitions_row_when_verifier_passes(self, tmp_path):
        rec = _record(restriction=dict(RESTRICTION))
        out = rd.run_rehearsal(LANE, "R10", _write_record(tmp_path, rec), MUMEI_BIN, tmp_path / "out")
        assert out["status"] == "rehearsed"
        assert out["spec_edit"]["mode"] == "strengthened"
        assert out["revalidation"]["status"] == "measured"
        assert out["revalidation"]["verifier_status"] == "success"
        after = json.loads((tmp_path / "out" / "requirements.after.json").read_text())
        row = next(r for r in after["requirements"] if r["id"] == "R10")
        assert row["status"] == "formalized"
        # no decision-shaped provenance laundering into requirements inputs
        assert "decision_provenance" not in row

    def test_confirmatory_narrow_no_double_constraint(self, tmp_path):
        rec = _record(restriction={"atom": "is_leap_year", "clause_type": "requires", "parameter": "year", "added_constraint": "year >= 1970"})
        out = rd.run_rehearsal(LANE, "R10", _write_record(tmp_path, rec), MUMEI_BIN, tmp_path / "out")
        assert out["spec_edit"]["mode"] == "confirmatory"
        assert out["revalidation"]["status"] == "measured"

    def test_unparseable_constraint_never_closes_row(self, tmp_path):
        rec = _record(restriction={"atom": "is_leap_year", "clause_type": "requires", "parameter": "year", "added_constraint": "year ++++ 5"})
        out = rd.run_rehearsal(LANE, "R10", _write_record(tmp_path, rec), MUMEI_BIN, tmp_path / "out")
        after = json.loads((tmp_path / "out" / "requirements.after.json").read_text())
        row = next(r for r in after["requirements"] if r["id"] == "R10")
        assert row["status"] != "formalized"
        assert out["readiness_diff"]["row_status_change"]["after"] != "formalized"

    def test_missing_restriction_never_fabricates(self, tmp_path):
        rec = _record()  # no domain_restriction at all
        out = rd.run_rehearsal(LANE, "R10", _write_record(tmp_path, rec), MUMEI_BIN, tmp_path / "out")
        assert out["narrowing"]["status"] == "not_established"
        assert "invented" in json.dumps(out) or "never invented" in json.dumps(out)

    def test_unknown_atom_stays_open(self, tmp_path):
        rec = _record(restriction={"atom": "no_such_atom", "clause_type": "requires", "parameter": "year", "added_constraint": "year <= 4099"})
        out = rd.run_rehearsal(LANE, "R10", _write_record(tmp_path, rec), MUMEI_BIN, tmp_path / "out")
        after = json.loads((tmp_path / "out" / "requirements.after.json").read_text())
        row = next(r for r in after["requirements"] if r["id"] == "R10")
        assert row["status"] == "unformalized"

    def test_real_lane_bytes_untouched(self, tmp_path):
        before = rd.lane_digests(rd.ROOT / "scenarios" / LANE)
        rec = _record(restriction=dict(RESTRICTION))
        rd.run_rehearsal(LANE, "R10", _write_record(tmp_path, rec), MUMEI_BIN, tmp_path / "out")
        assert rd.lane_digests(rd.ROOT / "scenarios" / LANE) == before

    def test_reformulate_without_revised_clauses_fails_closed(self, tmp_path):
        # reformulate without exact human-typed revised clauses is never
        # fabricated — validation fails closed before any application
        rec = _record(decision="reformulate")
        out = rd.run_rehearsal(LANE, "R10", _write_record(tmp_path, rec), MUMEI_BIN, tmp_path / "out")
        assert out["status"] == "not_established"
        assert any("revised_clauses" in p for p in out["problems"])


def _event_for(cmd_body: str, tmp_path) -> Path:
    """Fixture-recorded external event wrapping a v1 narrow command — the
    offline ingestion path validates internal consistency and actor policy."""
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


@pytest.mark.skipif(not Path(MUMEI_BIN).is_file() and MUMEI_BIN == "mumei", reason="mumei binary unavailable")
class TestApplyPathIntegration:
    """The copied-lane application path (apply_ingested_decision) — the real
    machinery a qualifying external event would use, fixture-event driven."""

    def _apply(self, tmp_path, restriction):
        cmd_body = _command(restriction=restriction)
        event_path = _event_for(cmd_body, tmp_path)
        return aid.apply_decision("real_migration_ymd2ord", "R10", event_path, MUMEI_BIN, tmp_path / "applied")

    def test_apply_strengthened_narrow_formalizes_only_on_measured_success(self, tmp_path):
        out = self._apply(tmp_path, dict(RESTRICTION))
        assert out["status"] == "applied_to_copy"
        assert out["spec_edit"]["mode"] == "strengthened"
        assert out["revalidation"]["status"] == "measured"
        assert out["revalidation"]["verifier_status"] == "success"
        after = json.loads((tmp_path / "applied" / "requirements.after.json").read_text())
        row = next(r for r in after["requirements"] if r["id"] == "R10")
        assert row["status"] == "formalized"
        assert "decision_provenance" not in row

    def test_apply_unparseable_constraint_row_stays_open(self, tmp_path):
        out = self._apply(tmp_path, {"atom": "is_leap_year", "clause_type": "requires", "parameter": "year", "added_constraint": "year ++++ 5"})
        assert out["status"] == "applied_to_copy"
        after = json.loads((tmp_path / "applied" / "requirements.after.json").read_text())
        row = next(r for r in after["requirements"] if r["id"] == "R10")
        assert row["status"] == "unformalized"
        assert out["readiness_diff"]["row_status_change"]["after"] == "unformalized"

    def test_apply_confirmatory_no_double_strengthening(self, tmp_path):
        out = self._apply(tmp_path, {"atom": "is_leap_year", "clause_type": "requires", "parameter": "year", "added_constraint": "year >= 1970"})
        assert out["spec_edit"]["mode"] == "confirmatory"
        assert out["revalidation"]["status"] == "measured"

    def test_apply_real_lane_bytes_untouched(self, tmp_path):
        lane_dir = aid.ROOT / "scenarios" / "real_migration_ymd2ord"
        before = rd.lane_digests(lane_dir)
        self._apply(tmp_path, dict(RESTRICTION))
        assert rd.lane_digests(lane_dir) == before

    def test_apply_missing_restriction_never_applies(self, tmp_path):
        body = json.loads(_command())
        del body["domain_restriction"]
        body["schema"] = "mumei-demo.human-decision-command/v1"
        # v1 without restriction fails extraction — ingestion not_established
        event_path = _event_for(json.dumps(body), tmp_path)
        out = aid.apply_decision("real_migration_ymd2ord", "R10", event_path, MUMEI_BIN, tmp_path / "applied2")
        assert out["status"] == "not_established"

    def test_apply_parameter_constraint_contradiction_fails_closed(self, tmp_path):
        # parameter 'month' never appears in the constraint — cross-field
        # mechanical contradiction, never reconciled by interpretation
        out = self._apply(tmp_path, {"atom": "is_leap_year", "clause_type": "requires", "parameter": "month", "added_constraint": "year <= 4099"})
        assert out["status"] == "not_established" or out.get("narrowing", {}).get("status") == "not_established"


@pytest.mark.skipif(not Path(MUMEI_BIN).is_file() and MUMEI_BIN == "mumei", reason="mumei binary unavailable")
class TestNarrowRevalidationShapeCompat:
    """consumer-pilot#115 digest-binding contract: narrow application artifacts
    must keep top-level spec_sha256/spec_unchanged for single-file revalidation."""

    def test_apply_narrow_strengthened_top_level_fields(self, tmp_path):
        cmd_body = _command()
        event_path = _event_for(cmd_body, tmp_path)
        out = aid.apply_decision(LANE, "R10", event_path, MUMEI_BIN, tmp_path / "applied")
        rev = out["revalidation"]
        assert rev["status"] == "measured"
        assert "spec_sha256" in rev and "spec_unchanged" in rev
        # strengthened edit changed the copied spec bytes
        assert rev["spec_unchanged"] is False
        assert len(rev["spec_sha256"]) == 64

    def test_apply_narrow_confirmatory_spec_unchanged_true(self, tmp_path):
        cmd_body = _command(restriction={"atom": "is_leap_year", "clause_type": "requires", "parameter": "year", "added_constraint": "year >= 1970"})
        event_path = _event_for(cmd_body, tmp_path)
        out = aid.apply_decision(LANE, "R10", event_path, MUMEI_BIN, tmp_path / "applied")
        rev = out["revalidation"]
        assert rev["status"] == "measured"
        # confirmatory narrow performs no edit — copied bytes equal real lane bytes
        assert rev["spec_unchanged"] is True

    def test_rehearsal_narrow_top_level_fields(self, tmp_path):
        rec = _record(restriction=dict(RESTRICTION))
        out = rd.run_rehearsal(LANE, "R10", _write_record(tmp_path, rec), MUMEI_BIN, tmp_path / "out")
        rev = out["revalidation"]
        assert rev["status"] == "measured"
        assert "spec_sha256" in rev and "spec_unchanged" in rev
        assert rev["spec_unchanged"] is False
