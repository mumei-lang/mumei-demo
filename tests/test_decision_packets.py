"""Tests for human decision packets (mumei-demo#543)."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import generate_decision_packets as gdp  # noqa: E402
from migration_decision_fixtures import consumed_packet, copy_open_lane  # noqa: E402

REPO = Path(__file__).resolve().parent.parent


def committed_packet(lane: str, rid: str) -> dict:
    return json.loads(consumed_packet(lane, rid).read_text())


# ---------- coverage ----------

def test_every_open_row_has_exactly_one_packet():
    assert gdp.validate_coverage(REPO) == []
    total = 0
    for lane in gdp.LANES:
        rows = gdp.open_rows(REPO / "scenarios" / lane)
        # post-decision state: easter3 has zero open rows (R2 decided accept per
        # mumei-demo#561 issuecomment-7405836083) — per-lane non-vacuity holds
        # only for lanes with remaining open rows; the aggregate guard below
        # keeps the surface non-vacuous
        packet_dir = REPO / "scenarios" / lane / "decision_packets"
        assert sorted(p.stem for p in packet_dir.glob("*.json")) == sorted(r["id"] for r in rows)
        total += len(rows)
    assert total == 0  # all five live packets were consumed; omitted-coverage is tested on an open-row mirror


def test_no_closed_row_gets_a_packet():
    for lane in gdp.LANES:
        data = json.loads((REPO / "scenarios" / lane / "requirements.json").read_text())
        closed = [r["id"] for r in data["requirements"] if not gdp.is_open_row(r)]
        packet_dir = REPO / "scenarios" / lane / "decision_packets"
        for rid in closed:
            assert not (packet_dir / f"{rid}.json").exists(), f"closed row {rid} must not have a packet"


def test_committed_packets_validate_clean():
    assert gdp.validate_all(REPO) == []


def test_committed_packets_not_stale():
    assert gdp.check_all(REPO) == []


def test_every_packet_is_pending_human_decision():
    for lane in gdp.LANES:
        for path in (REPO / "scenarios" / lane / "decision_packets").glob("*.json"):
            packet = json.loads(path.read_text())
            assert packet["state"] == "pending_human_decision"
            assert "pending_human_decision" in packet["state"]
            for prohibited in ("decision_record", "approval", "human_decision", "signoff"):
                assert prohibited not in packet


def test_markdown_packet_exists_for_every_json_packet():
    for lane in gdp.LANES:
        packet_dir = REPO / "scenarios" / lane / "decision_packets"
        for path in packet_dir.glob("*.json"):
            md = packet_dir / f"{path.stem}.md"
            assert md.exists()
            text = md.read_text()
            assert "Decision question" in text
            assert "pending_human_decision" in text


def test_determinism_byte_identical_regeneration():
    first = gdp.generate(REPO)
    second = gdp.generate(REPO)
    assert first == second


def test_required_references_digest_match():
    for lane in gdp.LANES:
        for path in (REPO / "scenarios" / lane / "decision_packets").glob("*.json"):
            packet = json.loads(path.read_text())
            present = [r for r in packet["digest_bound_references"] if r["present"]]
            assert any(r["label"] == "requirement_artifact" for r in present)
            assert any(r["label"] == "traceability_artifact" for r in present)
            for ref in present:
                assert ref["sha256"] == gdp._sha256(REPO / ref["path"])


# ---------- negative tests ----------

def test_negative_digest_mismatch():
    packet = committed_packet("real_migration_ymd2ord", "R10")
    broken = copy.deepcopy(packet)
    for ref in broken["digest_bound_references"]:
        if ref["present"]:
            ref["sha256"] = "0" * 64
            break
    problems = gdp.validate_packet(broken, REPO)
    assert any("digest mismatch" in p for p in problems)


def test_negative_missing_referenced_artifact():
    packet = committed_packet("real_migration_ymd2ord", "R10")
    broken = copy.deepcopy(packet)
    for ref in broken["digest_bound_references"]:
        if ref["present"]:
            ref["path"] = "scenarios/real_migration_easter3/does_not_exist.json"
            break
    problems = gdp.validate_packet(broken, REPO)
    assert any("referenced artifact missing" in p for p in problems)


def test_negative_omitted_open_row_detected_by_validator(tmp_path, monkeypatch):
    """Non-vacuous: removing a committed packet must make validate_coverage flag the omission."""
    lane = "real_migration_ymd2ord"
    monkeypatch.setattr(gdp, "LANES", [lane])
    path = copy_open_lane(tmp_path, lane, ("R10",)) / "decision_packets" / "R10.json"
    original = path.read_bytes()
    try:
        path.unlink()
        assert any(r["id"] == "R10" for r in gdp.open_rows(path.parent.parent))
        problems = gdp.validate_coverage(tmp_path)
        assert any("R10" in p and "omitted open row" in p for p in problems), problems
    finally:
        path.write_bytes(original)
    assert gdp.validate_coverage(REPO) == []


def test_negative_extra_packet_for_closed_row_detected(tmp_path, monkeypatch):
    """Non-vacuous: fabricating a packet for a non-open row must be flagged."""
    lane = "real_migration_ymd2ord"
    monkeypatch.setattr(gdp, "LANES", [lane])
    packet_dir = copy_open_lane(tmp_path, lane, ("R10",)) / "decision_packets"
    fabricated = packet_dir / "R1.json"
    assert not fabricated.exists()
    try:
        fabricated.write_bytes((packet_dir / "R10.json").read_bytes())
        problems = gdp.validate_coverage(tmp_path)
        assert any("R1" in p and "not open" in p for p in problems), problems
    finally:
        fabricated.unlink()
    assert gdp.validate_coverage(REPO) == []


def test_ymd2ord_validation_evidence_is_after_epoch_reqlinked():
    """Pin: ymd2ord's current validation evidence is the post-epoch-refinement artifact."""
    for rid in ("R7", "R10", "R10"):
        packet = committed_packet("real_migration_ymd2ord", rid)
        entries = [r for r in packet["digest_bound_references"] if r["label"] == "validation_evidence"]
        assert len(entries) == 1
        assert entries[0]["present"]
        assert entries[0]["path"].endswith("spec_validation_after_epoch_refinement_reqlinked.json")
        assert entries[0]["sha256"] != gdp._sha256(REPO / entries[0]["path"]), "consumption preserves the reviewed artifact pin"


def test_validation_evidence_at_most_one_entry_per_packet():
    for lane in gdp.LANES:
        for path in (REPO / "scenarios" / lane / "decision_packets").glob("*.json"):
            packet = json.loads(path.read_text())
            entries = [r for r in packet["digest_bound_references"] if r["label"] == "validation_evidence"]
            assert len(entries) <= 1, f"{lane}/{path.name}: duplicate validation_evidence labels"
            assert entries, f"{lane}/{path.name}: validation evidence reference missing"


def test_negative_fabricated_human_decision():
    packet = committed_packet("real_migration_ymd2ord", "R10")
    for key in ("decision_record", "approval", "human_decision", "signoff"):
        broken = copy.deepcopy(packet)
        broken[key] = {"by": "someone", "decision": "accept"}
        problems = gdp.validate_packet(broken, REPO)
        assert any("fabricated" in p for p in problems), key


def test_negative_approval_vocabulary_in_status():
    packet = committed_packet("real_migration_ymd2ord", "R10")
    for bad in ("approved", "adequate", "correct", "resolved", "accepted", "endorsed"):
        broken = copy.deepcopy(packet)
        broken["state"] = bad
        problems = gdp.validate_packet(broken, REPO)
        assert problems, bad
        assert any("state must be exactly" in p or "vocabulary" in p for p in problems), bad


def test_negative_decision_surface_keys_rejected():
    packet = committed_packet("real_migration_ymd2ord", "R10")
    for key in ("decision", "outcome", "verdict", "resolution"):
        broken = copy.deepcopy(packet)
        broken[key] = "accept"
        problems = gdp.validate_packet(broken, REPO)
        assert any("fabricated decision surface" in p for p in problems), key


def test_negative_malformed_alternative_set():
    packet = committed_packet("real_migration_ymd2ord", "R10")
    broken = copy.deepcopy(packet)
    broken["alternatives"] = broken["alternatives"][:3]
    assert any("canonical set" in p for p in gdp.validate_packet(broken, REPO))
    broken2 = copy.deepcopy(packet)
    broken2["alternatives"][0]["consequences"] = ""
    assert any("missing consequences" in p for p in gdp.validate_packet(broken2, REPO))
    broken3 = copy.deepcopy(packet)
    broken3["alternatives"] = [{"alternative": "accept", "consequences": "x"}]
    assert any("canonical set" in p for p in gdp.validate_packet(broken3, REPO))


def test_negative_stale_check_mode(tmp_path, monkeypatch):
    # corrupt a copy in tmp and confirm --check semantics via check_all on drifted bytes
    lane = "real_migration_ymd2ord"
    path = copy_open_lane(tmp_path, lane, ("R10",)) / "decision_packets" / "R10.json"
    monkeypatch.setattr(gdp, "LANES", [lane])
    monkeypatch.setattr(gdp, "REPO_ROOT", tmp_path)
    gdp.write_all(tmp_path)
    original = path.read_bytes()
    try:
        packet = json.loads(original)
        packet["rationale"] = packet["rationale"] + " tampered"
        path.write_bytes((json.dumps(packet, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode())
        problems = gdp.check_all(tmp_path)
        assert any("R10.json" in p and "drift" in p for p in problems)
    finally:
        path.write_bytes(original)
    assert gdp.check_all(tmp_path) == []


def test_negative_evidence_absence_not_zero():
    packet = committed_packet("real_migration_ymd2ord", "R10")
    broken = copy.deepcopy(packet)
    broken["digest_bound_references"] = [
        {**r, "absence_reason": ""} if not r["present"] else r for r in broken["digest_bound_references"]
    ]
    if all(r["present"] for r in broken["digest_bound_references"]):
        broken["digest_bound_references"].append({"label": "finite_host_observations", "path": "x", "present": False})
    problems = gdp.validate_packet(broken, REPO)
    assert any("absence_reason" in p for p in problems)


def test_negative_closed_status_in_packet():
    packet = committed_packet("real_migration_ymd2ord", "R10")
    broken = copy.deepcopy(packet)
    for bad in ("validated", "formalized", "approved"):
        broken["current_status"] = bad
        problems = gdp.validate_packet(broken, REPO)
        assert any("open status" in p for p in problems), bad


def test_negative_schema_and_missing_keys():
    packet = committed_packet("real_migration_ymd2ord", "R10")
    broken = copy.deepcopy(packet)
    broken["schema"] = "anything/v9"
    assert any("schema" in p for p in gdp.validate_packet(broken, REPO))
    for key in ("decision_question", "boundary", "formalization", "evidence_needed_before_adequacy"):
        broken2 = copy.deepcopy(packet)
        del broken2[key]
        assert any(key in p for p in gdp.validate_packet(broken2, REPO)), key


def test_negative_absent_validation_evidence_fails_closed():
    """A packet whose validation_evidence reference is absent must never validate clean."""
    packet = committed_packet("real_migration_ymd2ord", "R10")
    broken = copy.deepcopy(packet)
    for ref in broken["digest_bound_references"]:
        if ref["label"] == "validation_evidence":
            ref["present"] = False
            ref.pop("sha256", None)
            ref["absence_reason"] = "simulated missing artifact"
    problems = gdp.validate_packet(broken, REPO)
    assert any("validation_evidence" in pr and "mandatory" in pr for pr in problems), problems


def test_negative_missing_required_reference_labels():
    packet = committed_packet("real_migration_ymd2ord", "R10")
    broken = copy.deepcopy(packet)
    broken["digest_bound_references"] = [r for r in broken["digest_bound_references"] if r["label"] != "traceability_artifact"]
    assert any("traceability_artifact" in p for p in gdp.validate_packet(broken, REPO))


def test_cli_check_and_validate_green():
    for flag in ("--check", "--validate"):
        result = subprocess.run(
            [sys.executable, "scripts/generate_decision_packets.py", flag],
            cwd=REPO, capture_output=True, text=True,
        )
        assert result.returncode == 0, (flag, result.stderr)


def test_unformalized_rows_have_no_formalization():
    packet = committed_packet("real_migration_ymd2ord", "R7")
    assert packet["formalization"]["state"] == "absent"
    # P1 was decided+retired (mumei-demo#570 human decision accept, 2026-12-04);
    # the pre-decision pin migrates to P6, still open and agent-proposed
    packet2 = committed_packet("real_migration_payment_ledger", "P6")
    assert packet2["formalization"]["state"] == "agent_proposed_unendorsed"
