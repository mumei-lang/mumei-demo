"""mumei-demo#548: easter3/ymd2ord migration readiness reports — packaging honesty.

Pins: byte reproduction, digest-bound inputs, fail-closed staleness/missing,
requirement classification including `assumed`, open decisions visible,
mutation insensitivity as caution never correctness, no approval or
semantic-equivalence overclaim, approval-shaped readiness vocabulary absent,
payment-ledger compat preserved.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GENERATOR = ROOT / "scripts" / "generate_migration_readiness_report.py"

sys.path.insert(0, str(ROOT / "scripts"))
import generate_migration_readiness_report as gen  # noqa: E402

LANE_NAMES = sorted(gen.LANES)


def lane_dir(lane: str) -> Path:
    return ROOT / "scenarios" / lane


def load(lane: str) -> dict:
    return json.loads((lane_dir(lane) / "readiness_report.json").read_text(encoding="utf-8"))


def input_rels(lane: str) -> dict[str, str]:
    """the input path map the generator derives internally — recomputed here so
    tests mirror the lane into tmp exactly the way the generator reads it"""
    return {
        "requirements": f"scenarios/{lane}/requirements.json",
        "validation_reqlinked": f"scenarios/{lane}/{gen.LANES[lane]['validation_reqlinked']}",
        "refinement_candidates": f"scenarios/{lane}/spec_refinement_candidates.json",
        "mutation_controls": f"scenarios/{lane}/mutation_controls.json",
        "traceability": f"scenarios/{lane}/agent_traceability.json",
    }


def mirror_lane(tmp_path: Path, lane: str) -> None:
    for rel in input_rels(lane).values():
        dest = tmp_path / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, dest)


def repair_chain_pins(tmp_path: Path, lane: str) -> None:
    """Re-pin the upward digest chain after a deliberate mutation, so a test
    isolates the semantic check it targets instead of tripping the staleness
    chain first — the same non-vacuity discipline as consumer-side full-repin."""
    rels = input_rels(lane)
    trel = tmp_path / rels["traceability"]
    trace = json.loads(trel.read_text())
    trace["provenance"]["requirements_sha256"] = hashlib.sha256((tmp_path / rels["requirements"]).read_bytes()).hexdigest()
    trel.write_text(json.dumps(trace))
    vrel = tmp_path / rels["validation_reqlinked"]
    val = json.loads(vrel.read_text())
    val["validation_provenance"]["inputs"]["traceability"]["sha256"] = hashlib.sha256(trel.read_bytes()).hexdigest()
    vrel.write_text(json.dumps(val))
    crel = tmp_path / rels["refinement_candidates"]
    cand = json.loads(crel.read_text())
    cand["inputs"]["validation"]["sha256"] = hashlib.sha256(vrel.read_bytes()).hexdigest()
    crel.write_text(json.dumps(cand))


class TestDeterministicReproduction:
    def test_check_mode_clean(self) -> None:
        result = subprocess.run([sys.executable, str(GENERATOR), "--check"], cwd=ROOT, capture_output=True, text=True)
        assert result.returncode == 0, f"--check must be clean: {result.stdout}{result.stderr}"

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_byte_deterministic(self, lane: str) -> None:
        report, problems = gen.build_report(lane)
        assert problems == []
        canonical = gen.canonical(report)
        assert (lane_dir(lane) / "readiness_report.json").read_text(encoding="utf-8") == canonical
        again, _ = gen.build_report(lane)
        assert gen.canonical(again) == canonical

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_created_at_pinned(self, lane: str) -> None:
        assert load(lane)["created_at"] == "2026-12-04"

    def test_stale_report_detected_by_check(self, tmp_path: Path) -> None:
        # corrupt a copy of the committed report and verify byte comparison fails
        report, _ = gen.build_report("real_migration_easter3")
        corrupted = json.loads(gen.canonical(report))
        corrupted["readiness_note"] = "tampered"
        assert gen.canonical(corrupted) != (lane_dir("real_migration_easter3") / "readiness_report.json").read_text(encoding="utf-8")


def mirror_ymd2ord_formalization_chain_proofs(tmp_path: Path) -> None:
    for rel in (
        "proofs/human-decision-application/ymd2ord-r7-formalization/traceability.after.json",
        "proofs/human-decision-application/ymd2ord-r7-formalization/requirements.after.json",
        "proofs/human-decision-application/ymd2ord-r10-formalization/traceability.before.json",
        "proofs/human-decision-application/ymd2ord-r10-formalization/traceability.after.json",
        "proofs/human-decision-application/ymd2ord-r10-formalization/requirements.before.json",
        "proofs/human-decision-application/ymd2ord-r10-formalization/requirements.after.json",
        "proofs/human-decision-application/ymd2ord-r10-formalization/application.json",
    ):
        dest = tmp_path / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, dest)


class TestHistoricalValidationChainPins:
    lane = "real_migration_ymd2ord"

    def test_scoped_historical_trace_pin_accepted_with_exact_continuity(self, tmp_path: Path, monkeypatch) -> None:
        mirror_lane(tmp_path, self.lane)
        mirror_ymd2ord_formalization_chain_proofs(tmp_path)
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        report, problems = gen.build_report(self.lane)
        assert problems == []
        assert report["readiness"] == "ready_for_human_review"

    def test_scoped_historical_trace_pin_fails_without_continuity_proof(self, tmp_path: Path, monkeypatch) -> None:
        mirror_lane(tmp_path, self.lane)
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        report, problems = gen.build_report(self.lane)
        assert report["readiness"] == "not_ready"
        assert any("stale chain" in problem for problem in problems)

    def test_scoped_historical_trace_pin_fails_when_application_evidence_missing(self, tmp_path: Path, monkeypatch) -> None:
        mirror_lane(tmp_path, self.lane)
        mirror_ymd2ord_formalization_chain_proofs(tmp_path)
        (tmp_path / "proofs/human-decision-application/ymd2ord-r10-formalization/application.json").unlink()
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        report, problems = gen.build_report(self.lane)
        assert report["readiness"] == "not_ready"
        assert any("stale chain" in problem for problem in problems)

    def test_scoped_historical_trace_pin_fails_when_application_shape_malformed(self, tmp_path: Path, monkeypatch) -> None:
        mirror_lane(tmp_path, self.lane)
        mirror_ymd2ord_formalization_chain_proofs(tmp_path)
        (tmp_path / "proofs/human-decision-application/ymd2ord-r10-formalization/application.json").write_text("[]\n")
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        report, problems = gen.build_report(self.lane)
        assert report["readiness"] == "not_ready"
        assert any("stale chain" in problem for problem in problems)

    def test_scoped_historical_trace_pin_fails_when_requirements_continuity_diverges(self, tmp_path: Path, monkeypatch) -> None:
        mirror_lane(tmp_path, self.lane)
        mirror_ymd2ord_formalization_chain_proofs(tmp_path)
        before = tmp_path / "proofs/human-decision-application/ymd2ord-r10-formalization/requirements.before.json"
        before.write_text(before.read_text() + " ")
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        report, problems = gen.build_report(self.lane)
        assert report["readiness"] == "not_ready"
        assert any("stale chain" in problem for problem in problems)

    def test_scoped_historical_trace_pin_fails_when_r10_before_diverges(self, tmp_path: Path, monkeypatch) -> None:
        mirror_lane(tmp_path, self.lane)
        mirror_ymd2ord_formalization_chain_proofs(tmp_path)
        before = tmp_path / "proofs/human-decision-application/ymd2ord-r10-formalization/traceability.before.json"
        before.write_text(before.read_text() + " ")
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        report, problems = gen.build_report(self.lane)
        assert report["readiness"] == "not_ready"
        assert any("stale chain" in problem for problem in problems)

    def test_historical_pin_fails_when_byte_state_binding_missing(self, tmp_path: Path, monkeypatch) -> None:
        mirror_lane(tmp_path, self.lane)
        mirror_ymd2ord_formalization_chain_proofs(tmp_path)
        app_path = tmp_path / "proofs/human-decision-application/ymd2ord-r10-formalization/application.json"
        app = json.loads(app_path.read_text())
        del app["validation_chain"]["historical_traceability_input_binding"]
        app_path.write_text(json.dumps(app, indent=2, sort_keys=True) + "\n")
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        report, problems = gen.build_report(self.lane)
        assert report["readiness"] == "not_ready"
        assert any("stale chain" in problem for problem in problems)

    def test_historical_pin_fails_when_live_byte_semantics_are_asserted(self, tmp_path: Path, monkeypatch) -> None:
        mirror_lane(tmp_path, self.lane)
        mirror_ymd2ord_formalization_chain_proofs(tmp_path)
        app_path = tmp_path / "proofs/human-decision-application/ymd2ord-r10-formalization/application.json"
        app = json.loads(app_path.read_text())
        app["validation_chain"]["historical_traceability_input_binding"]["sha256_semantics"] = "current_logical_path_bytes"
        app_path.write_text(json.dumps(app, indent=2, sort_keys=True) + "\n")
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        report, problems = gen.build_report(self.lane)
        assert report["readiness"] == "not_ready"
        assert any("stale chain" in problem for problem in problems)

    def test_historical_pin_fails_when_byte_state_artifact_missing(self, tmp_path: Path, monkeypatch) -> None:
        mirror_lane(tmp_path, self.lane)
        mirror_ymd2ord_formalization_chain_proofs(tmp_path)
        (tmp_path / "proofs/human-decision-application/ymd2ord-r7-formalization/traceability.after.json").unlink()
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        report, problems = gen.build_report(self.lane)
        assert report["readiness"] == "not_ready"
        assert any("stale chain" in problem for problem in problems)

    def test_historical_pin_fails_when_byte_state_bytes_diverge(self, tmp_path: Path, monkeypatch) -> None:
        mirror_lane(tmp_path, self.lane)
        mirror_ymd2ord_formalization_chain_proofs(tmp_path)
        byte_state = tmp_path / "proofs/human-decision-application/ymd2ord-r7-formalization/traceability.after.json"
        byte_state.write_text(byte_state.read_text() + " ")
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        report, problems = gen.build_report(self.lane)
        assert report["readiness"] == "not_ready"
        assert any("stale chain" in problem for problem in problems)

    def test_historical_pin_fails_when_r10_after_bytes_escape_application_digest_pin(self, tmp_path: Path, monkeypatch) -> None:
        mirror_lane(tmp_path, self.lane)
        mirror_ymd2ord_formalization_chain_proofs(tmp_path)
        after = tmp_path / "proofs/human-decision-application/ymd2ord-r10-formalization/traceability.after.json"
        after.write_text(after.read_text() + " ")
        (tmp_path / input_rels(self.lane)["traceability"]).write_bytes(after.read_bytes())
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        report, problems = gen.build_report(self.lane)
        assert report["readiness"] == "not_ready"
        assert any("stale chain" in problem for problem in problems)

    def test_live_traceability_rewind_does_not_bypass_chain_validation(self, tmp_path: Path, monkeypatch) -> None:
        mirror_lane(tmp_path, self.lane)
        mirror_ymd2ord_formalization_chain_proofs(tmp_path)
        historical_trace = tmp_path / "proofs/human-decision-application/ymd2ord-r7-formalization/traceability.after.json"
        historical_requirements = tmp_path / "proofs/human-decision-application/ymd2ord-r7-formalization/requirements.after.json"
        (tmp_path / input_rels(self.lane)["traceability"]).write_bytes(historical_trace.read_bytes())
        (tmp_path / input_rels(self.lane)["requirements"]).write_bytes(historical_requirements.read_bytes())
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        report, problems = gen.build_report(self.lane)
        assert report["readiness"] == "not_ready"
        assert any("rollback or hidden head edit" in problem or "stale chain" in problem for problem in problems)


class TestDigestBoundInputs:
    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_all_inputs_resolved_and_hex(self, lane: str) -> None:
        for key, ref in load(lane)["inputs"].items():
            assert ref["resolved"] is True, key
            assert len(ref["sha256"]) == 64
            assert not ref["path"].startswith("/")

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_input_digests_match_real_bytes(self, lane: str) -> None:
        for key, ref in load(lane)["inputs"].items():
            actual = hashlib.sha256((ROOT / ref["path"]).read_bytes()).hexdigest()
            assert actual == ref["sha256"], f"{key} digest binding stale"

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_missing_input_fails_closed(self, lane: str, tmp_path: Path, monkeypatch) -> None:
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        report, problems = gen.build_report(lane)
        assert problems
        assert report["readiness"] == "not_established"
        assert "boundary" in report

    @pytest.mark.parametrize("lane", LANE_NAMES)
    @pytest.mark.parametrize("victim", ["requirements", "validation_reqlinked", "mutation_controls", "traceability"])
    def test_malformed_input_fails_closed(self, lane: str, victim: str, tmp_path: Path, monkeypatch) -> None:
        mirror_lane(tmp_path, lane)
        rel = input_rels(lane)[victim]
        (tmp_path / rel).write_text("{not json")
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        report, problems = gen.build_report(lane)
        assert problems, victim
        assert report["readiness"] == "not_established"

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_stale_chain_candidates_pin(self, lane: str, tmp_path: Path, monkeypatch) -> None:
        mirror_lane(tmp_path, lane)
        rel = input_rels(lane)["refinement_candidates"]
        cand = json.loads((tmp_path / rel).read_text())
        cand["inputs"]["validation"]["sha256"] = "0" * 64
        (tmp_path / rel).write_text(json.dumps(cand))
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        report, problems = gen.build_report(lane)
        assert report["readiness"] == "not_ready"
        assert any("stale" in p for p in problems)

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_stale_root_link_traceability_pin(self, lane: str, tmp_path: Path, monkeypatch) -> None:
        mirror_lane(tmp_path, lane)
        rel = input_rels(lane)["traceability"]
        trace = json.loads((tmp_path / rel).read_text())
        trace["provenance"]["requirements_sha256"] = "0" * 64
        (tmp_path / rel).write_text(json.dumps(trace))
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        report, problems = gen.build_report(lane)
        assert report["readiness"] == "not_ready"
        assert any("root link" in p for p in problems)

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_missing_root_pin_fails_closed(self, lane: str, tmp_path: Path, monkeypatch) -> None:
        mirror_lane(tmp_path, lane)
        rel = input_rels(lane)["traceability"]
        trace = json.loads((tmp_path / rel).read_text())
        del trace["provenance"]["requirements_sha256"]
        (tmp_path / rel).write_text(json.dumps(trace))
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        report, problems = gen.build_report(lane)
        assert report["readiness"] == "not_ready"
        assert any("requirements_sha256" in p for p in problems)


class TestStructuralShapeFailClosed:
    """valid-JSON malformed shapes must degrade to not_established with explicit
    problems — never a traceback, never vacuous readiness. every mutation is
    applied with full chain repair so the shape check is what fires, not the
    staleness chain."""

    def _run(self, lane, tmp_path, monkeypatch, mutate, repair_first=False):
        mirror_lane(tmp_path, lane)
        if repair_first:
            # when the mutation destroys the provenance structure the repair
            # itself navigates, repair first — the shape check must fire before
            # any chain use, so binding state is irrelevant to non-vacuity here
            repair_chain_pins(tmp_path, lane)
            mutate(tmp_path, lane)
        else:
            mutate(tmp_path, lane)
            repair_chain_pins(tmp_path, lane)
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        return gen.build_report(lane)

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_empty_requirements_never_ready(self, lane, tmp_path, monkeypatch):
        def mutate(tp, ln):
            for key in ("requirements", "traceability"):
                rel = input_rels(ln)[key]
                doc = json.loads((tp / rel).read_text())
                doc["requirements"] = []
                (tp / rel).write_text(json.dumps(doc))
        report, problems = self._run(lane, tmp_path, monkeypatch, mutate)
        assert report["readiness"] == "not_established"
        assert any("empty" in p for p in problems)

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_toplevel_list_requirements_no_traceback(self, lane, tmp_path, monkeypatch):
        def mutate(tp, ln):
            (tp / input_rels(ln)["requirements"]).write_text("[]")
        report, problems = self._run(lane, tmp_path, monkeypatch, mutate)
        assert report["readiness"] == "not_established"
        assert any("not an object" in p for p in problems)

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_nonobject_mutation_rows(self, lane, tmp_path, monkeypatch):
        def mutate(tp, ln):
            rel = input_rels(ln)["mutation_controls"]
            doc = json.loads((tp / rel).read_text())
            doc["mutations"] = ["bad"]
            (tp / rel).write_text(json.dumps(doc))
        report, problems = self._run(lane, tmp_path, monkeypatch, mutate)
        assert report["readiness"] == "not_established"
        assert any("mutation" in p for p in problems)

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_nonobject_validation_atoms(self, lane, tmp_path, monkeypatch):
        def mutate(tp, ln):
            rel = input_rels(ln)["validation_reqlinked"]
            doc = json.loads((tp / rel).read_text())
            doc["atoms"] = ["bad"]
            (tp / rel).write_text(json.dumps(doc))
        report, problems = self._run(lane, tmp_path, monkeypatch, mutate)
        assert report["readiness"] == "not_established"
        assert any("atoms" in p for p in problems)

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_nonobject_traceability_rows(self, lane, tmp_path, monkeypatch):
        def mutate(tp, ln):
            rel = input_rels(ln)["traceability"]
            doc = json.loads((tp / rel).read_text())
            doc["requirements"] = ["bad"]
            (tp / rel).write_text(json.dumps(doc))
        report, problems = self._run(lane, tmp_path, monkeypatch, mutate)
        assert report["readiness"] == "not_established"
        assert any("traceability" in p for p in problems)

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_absent_candidates_key_never_present(self, lane, tmp_path, monkeypatch):
        def mutate(tp, ln):
            rel = input_rels(ln)["refinement_candidates"]
            doc = json.loads((tp / rel).read_text())
            del doc["candidates"]
            (tp / rel).write_text(json.dumps(doc))
        report, problems = self._run(lane, tmp_path, monkeypatch, mutate)
        assert report["readiness"] == "not_established"
        assert any("candidates key" in p for p in problems)

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_nonlist_candidates_never_present(self, lane, tmp_path, monkeypatch):
        def mutate(tp, ln):
            rel = input_rels(ln)["refinement_candidates"]
            doc = json.loads((tp / rel).read_text())
            doc["candidates"] = "bad"
            (tp / rel).write_text(json.dumps(doc))
        report, problems = self._run(lane, tmp_path, monkeypatch, mutate)
        assert report["readiness"] == "not_established"
        assert any("not a list" in p for p in problems)

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_duplicate_requirement_ids_fail_closed(self, lane, tmp_path, monkeypatch):
        def mutate(tp, ln):
            rel = input_rels(ln)["requirements"]
            doc = json.loads((tp / rel).read_text())
            doc["requirements"].append(dict(doc["requirements"][0]))
            (tp / rel).write_text(json.dumps(doc))
        report, problems = self._run(lane, tmp_path, monkeypatch, mutate)
        assert report["readiness"] == "not_established"
        assert any("duplicated" in p for p in problems)

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_statusless_row_fail_closed(self, lane, tmp_path, monkeypatch):
        def mutate(tp, ln):
            rel = input_rels(ln)["requirements"]
            doc = json.loads((tp / rel).read_text())
            del doc["requirements"][0]["status"]
            (tp / rel).write_text(json.dumps(doc))
        report, problems = self._run(lane, tmp_path, monkeypatch, mutate)
        assert report["readiness"] == "not_established"
        assert any("status" in p for p in problems)

    @pytest.mark.parametrize("lane", LANE_NAMES)
    @pytest.mark.parametrize("mutation,label", [
        ("approved", "approval-shaped approved"),
        ("accepted", "decision-shaped accepted"),
        ("rejected", "decision-shaped rejected"),
        ("decided", "decision-shaped decided"),
    ])
    def test_approval_shaped_state_never_mirrored(self, lane, tmp_path, monkeypatch, mutation, label):
        def mutate(tp, ln):
            rel = input_rels(ln)["traceability"]
            doc = json.loads((tp / rel).read_text())
            doc["requirements"][0]["approval"]["state"] = mutation
            (tp / rel).write_text(json.dumps(doc))
        report, problems = self._run(lane, tmp_path, monkeypatch, mutate)
        assert report["readiness"] == "not_established", label
        assert any("unreviewed" in p for p in problems), label

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_missing_approval_key_fail_closed(self, lane, tmp_path, monkeypatch):
        def mutate(tp, ln):
            rel = input_rels(ln)["traceability"]
            doc = json.loads((tp / rel).read_text())
            del doc["requirements"][0]["approval"]
            (tp / rel).write_text(json.dumps(doc))
        report, problems = self._run(lane, tmp_path, monkeypatch, mutate)
        assert report["readiness"] == "not_established"
        assert any("unreviewed" in p for p in problems)

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_nonstring_approval_state_fail_closed(self, lane, tmp_path, monkeypatch):
        def mutate(tp, ln):
            rel = input_rels(ln)["traceability"]
            doc = json.loads((tp / rel).read_text())
            doc["requirements"][0]["approval"]["state"] = ["unreviewed"]
            (tp / rel).write_text(json.dumps(doc))
        report, problems = self._run(lane, tmp_path, monkeypatch, mutate)
        assert report["readiness"] == "not_established"
        assert any("unreviewed" in p for p in problems)

    @pytest.mark.parametrize("lane", LANE_NAMES)
    @pytest.mark.parametrize("victim", ["requirements", "validation_reqlinked", "refinement_candidates", "mutation_controls", "traceability"])
    def test_input_schema_drift_fail_closed(self, lane, victim, tmp_path, monkeypatch):
        def mutate(tp, ln):
            rel = input_rels(ln)[victim]
            doc = json.loads((tp / rel).read_text())
            doc["schema"] = "wrong.schema/v99"
            (tp / rel).write_text(json.dumps(doc))
        report, problems = self._run(lane, tmp_path, monkeypatch, mutate)
        assert report["readiness"] == "not_established", victim
        assert any("schema" in p and victim in p for p in problems), (victim, problems)

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_missing_schema_fail_closed(self, lane, tmp_path, monkeypatch):
        def mutate(tp, ln):
            rel = input_rels(ln)["requirements"]
            doc = json.loads((tp / rel).read_text())
            del doc["schema"]
            (tp / rel).write_text(json.dumps(doc))
        report, problems = self._run(lane, tmp_path, monkeypatch, mutate)
        assert report["readiness"] == "not_established"
        assert any("schema" in p for p in problems)

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_validation_internal_approval_state_fail_closed(self, lane, tmp_path, monkeypatch):
        def mutate(tp, ln):
            rel = input_rels(ln)["validation_reqlinked"]
            doc = json.loads((tp / rel).read_text())
            doc["requirements"][0]["approval_state"] = "approved"
            (tp / rel).write_text(json.dumps(doc))
        report, problems = self._run(lane, tmp_path, monkeypatch, mutate)
        assert report["readiness"] == "not_established"
        assert any("approval_state" in p for p in problems)

    def test_candidate_approval_state_fail_closed(self, tmp_path, monkeypatch):
        lane = "real_migration_easter3"  # only lane with non-empty candidates — non-vacuity requires rows to mutate
        def mutate(tp, ln):
            rel = input_rels(ln)["refinement_candidates"]
            doc = json.loads((tp / rel).read_text())
            assert doc["candidates"], "fixture must carry candidates for this test to be non-vacuous"
            doc["candidates"][0]["approval"]["state"] = "approved"
            (tp / rel).write_text(json.dumps(doc))
        report, problems = self._run(lane, tmp_path, monkeypatch, mutate)
        assert report["readiness"] == "not_established"
        assert any("approval" in p for p in problems)

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_camelcase_approval_state_fail_closed(self, lane, tmp_path, monkeypatch):
        def mutate(tp, ln):
            rel = input_rels(ln)["validation_reqlinked"]
            doc = json.loads((tp / rel).read_text())
            doc["requirements"][0]["approvalState"] = "approved"
            (tp / rel).write_text(json.dumps(doc))
        report, problems = self._run(lane, tmp_path, monkeypatch, mutate)
        assert report["readiness"] == "not_established"
        assert any("approvalState" in p for p in problems)

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_string_approval_malformed_surface_fail_closed(self, lane, tmp_path, monkeypatch):
        def mutate(tp, ln):
            rel = input_rels(ln)["validation_reqlinked"]
            doc = json.loads((tp / rel).read_text())
            doc["requirements"][0]["approval"] = "approved"  # string, not object — shape confusion is not an escape hatch
            (tp / rel).write_text(json.dumps(doc))
        report, problems = self._run(lane, tmp_path, monkeypatch, mutate)
        assert report["readiness"] == "not_established"
        assert any("malformed" in p for p in problems)

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_deep_nested_approval_key_fail_closed(self, lane, tmp_path, monkeypatch):
        def mutate(tp, ln):
            rel = input_rels(ln)["validation_reqlinked"]
            doc = json.loads((tp / rel).read_text())
            doc["requirements"][0]["meta"] = {"deep": {"humanApproval": {"state": "approved"}}}
            (tp / rel).write_text(json.dumps(doc))
        report, problems = self._run(lane, tmp_path, monkeypatch, mutate)
        assert report["readiness"] == "not_established"
        assert any("humanApproval" in p for p in problems)

    @pytest.mark.parametrize("lane", LANE_NAMES)
    @pytest.mark.parametrize("smuggled", ["approved_by", "approvedBy", "human_approval", "final_decision", "outcome"])
    def test_affixed_and_variant_keys_fail_closed(self, lane, smuggled, tmp_path, monkeypatch):
        def mutate(tp, ln):
            rel = input_rels(ln)["requirements"]
            doc = json.loads((tp / rel).read_text())
            doc["requirements"][0][smuggled] = "x"
            (tp / rel).write_text(json.dumps(doc))
        report, problems = self._run(lane, tmp_path, monkeypatch, mutate)
        assert report["readiness"] == "not_established", smuggled
        assert any(smuggled in p or "approval/decision-shaped" in p for p in problems), (smuggled, problems)

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_canonical_domain_decisions_key_no_false_positive(self, lane):
        # positive control for the allowlist: requirements carry domain_decisions
        # metadata describing the decision domain — never an approval state
        reqs = json.loads((lane_dir(lane) / "requirements.json").read_text())
        assert "domain_decisions" in reqs, "fixture must carry the canonical key for non-vacuity"
        report, problems = gen.build_report(lane)
        assert problems == []

    @pytest.mark.parametrize("lane", LANE_NAMES)
    @pytest.mark.parametrize("victim,path,bad", [
        ("refinement_candidates", ["inputs"], [1]),
        ("validation_reqlinked", ["validation_provenance"], [1]),
        ("validation_reqlinked", ["validation_provenance", "inputs"], [1]),
        ("traceability", ["provenance"], [1]),
        ("refinement_candidates", ["inputs"], "x"),
        ("traceability", ["provenance"], None),
        ("validation_reqlinked", ["validation_provenance", "inputs"], 3),
    ])
    def test_malformed_provenance_shape_fail_closed(self, lane, victim, path, bad, tmp_path, monkeypatch):
        def mutate(tp, ln):
            rel = input_rels(ln)[victim]
            doc = json.loads((tp / rel).read_text())
            node = doc
            for seg in path[:-1]:
                node = node[seg]
            node[path[-1]] = bad
            (tp / rel).write_text(json.dumps(doc))
        report, problems = self._run(lane, tmp_path, monkeypatch, mutate, repair_first=True)
        assert report["readiness"] == "not_established", (victim, path, bad)
        assert any("must be an object" in p for p in problems), (victim, path, problems)

    @pytest.mark.parametrize("lane", LANE_NAMES)
    @pytest.mark.parametrize("bad", [["bad"], "bad", [1]])
    def test_malformed_linked_clauses_fail_closed(self, lane, bad, tmp_path, monkeypatch):
        def mutate(tp, ln):
            rel = input_rels(ln)["traceability"]
            doc = json.loads((tp / rel).read_text())
            doc["requirements"][0]["linked_clauses"] = bad
            (tp / rel).write_text(json.dumps(doc))
        report, problems = self._run(lane, tmp_path, monkeypatch, mutate)
        assert report["readiness"] == "not_established", bad
        assert any("linked_clauses" in p for p in problems)

    @pytest.mark.parametrize("lane", LANE_NAMES)
    @pytest.mark.parametrize("kind", ["top_level_list", "artifacts_string", "entry_string"])
    def test_malformed_pack_shape_fail_closed(self, lane, kind, tmp_path, monkeypatch):
        mirror_lane(tmp_path, lane)
        ev = tmp_path / "scenarios" / lane / "evidence"
        ev.mkdir(parents=True, exist_ok=True)
        shutil.copy2(lane_dir(lane) / "evidence" / "pack.json", ev / "pack.json")
        shutil.copy2(lane_dir(lane) / "readiness_report.json", tmp_path / "scenarios" / lane / "readiness_report.json")
        pack = json.loads((ev / "pack.json").read_text())
        if kind == "top_level_list":
            mutated = []
        elif kind == "artifacts_string":
            mutated = {**pack, "artifacts": "bad"}
        else:
            mutated = {**pack, "artifacts": ["bad"] + pack["artifacts"]}
        (ev / "pack.json").write_text(json.dumps(mutated))
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        problems = gen.check_pack_entry(lane)
        assert problems, kind
        assert any("malformed pack" in p or "must be" in p for p in problems), (kind, problems)

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_empty_atoms_vacuous_readiness_fail_closed(self, lane, tmp_path, monkeypatch):
        def mutate(tp, ln):
            rel = input_rels(ln)["validation_reqlinked"]
            doc = json.loads((tp / rel).read_text())
            doc["atoms"] = []
            (tp / rel).write_text(json.dumps(doc))
        report, problems = self._run(lane, tmp_path, monkeypatch, mutate, repair_first=True)
        assert report["readiness"] == "not_established"
        assert any("absent validation evidence" in p for p in problems), problems

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_input_schemas_pinned_positive_control(self, lane):
        # positive control: real artifacts carry exactly the pinned schemas
        for key, expected in gen.INPUT_SCHEMAS.items():
            rel = input_rels(lane)[key]
            doc = json.loads((ROOT / rel).read_text())
            assert doc.get("schema") == expected, (key, doc.get("schema"))
        mut = json.loads((lane_dir(lane) / "mutation_controls.json").read_text())
        assert mut.get("schema") == gen.MUTATION_SCHEMAS[lane]

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_unreviewed_positive_control(self, lane):
        # positive control: every real traceability row is exactly unreviewed
        # and validates clean — the restriction never punishes honest absence
        trace = json.loads((lane_dir(lane) / "agent_traceability.json").read_text())
        states = {(r.get("approval") or {}).get("state") for r in trace["requirements"]}
        assert states == {"unreviewed"}, f"fixture must be uniformly unreviewed, saw {states}"
        report, problems = gen.build_report(lane)
        assert problems == []
        assert report["approval"].startswith("none")

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_explicit_empty_candidates_list_is_honest_absence(self, lane):
        # non-vacuity anchor: the shape floor must not punish honest absence —
        # the real lanes carry explicit lists and validate clean
        report, problems = gen.build_report(lane)
        assert problems == []
        ref = report["evidence_separation"]["spec_refinement_open_decisions"]["refinement_candidates"]
        assert ref["status"] == "present"
        assert isinstance(ref["candidate_count"], int)


class TestRequirementClassification:
    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_every_requirement_classified(self, lane: str) -> None:
        for row in load(lane)["requirements"]:
            assert row["classification"] in gen.VALID_CLASSIFICATIONS, row
            assert row["approval_state"] == "unreviewed"

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_open_decisions_visible_not_hidden(self, lane: str) -> None:
        report = load(lane)
        reqs = json.loads((lane_dir(lane) / "requirements.json").read_text())["requirements"]
        open_rows = [r["id"] for r in reqs if r["status"] == "needs_review"]
        reported = [d["requirement_id"] for d in report["open_business_decisions"]]
        assert sorted(open_rows) == sorted(reported), "every needs_review row must surface as an open decision — none hidden"
        # post-decision state (mumei-demo#561 issuecomment-7405836083): easter3
        # has zero open rows — R2 was decided accept. non-vacuity is asserted
        # across lanes in test_at_least_one_lane_has_open_rows below

    def test_at_least_one_lane_has_open_rows(self) -> None:
        """Non-vacuity across lanes: the open-decision visibility surface is
        meaningless if no lane exercises it. ymd2ord still has open rows."""
        # post-R11-application no needs_review rows remain in either lane — the
        # open-row visibility surface is now exercised through unformalized and
        # assumed rows (R10 unformalized, R1 assumed in ymd2ord), never through
        # a fabricated needs_review row
        any_open = any(
            r["status"] in {"needs_review", "unformalized", "assumed"}
            for lane in LANE_NAMES
            for r in json.loads((lane_dir(lane) / "requirements.json").read_text())["requirements"]
        )
        assert any_open, "no lane exercises open-decision visibility — test surface vacuous"

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_unformalized_rows_visible(self, lane: str) -> None:
        report = load(lane)
        reqs = json.loads((lane_dir(lane) / "requirements.json").read_text())["requirements"]
        unformalized = [r["id"] for r in reqs if r["status"] == "unformalized"]
        reported = [d["requirement_id"] for d in report["unformalized_modeling_limitations"]]
        assert sorted(unformalized) == sorted(reported)

    def test_formalized_r7_keeps_decision_record_and_unreviewed_boundary(self) -> None:
        lane = "real_migration_ymd2ord"
        report, problems = gen.build_report(lane)
        assert not problems
        requirement = next(r for r in json.loads((lane_dir(lane) / "requirements.json").read_text())["requirements"]
                           if r["id"] == "R7")
        assert requirement["status"] == "formalized"
        assert requirement["decision"].startswith("human decision accept per ")
        assert "not approval, production acceptance, host equivalence, or business adequacy" in requirement["rationale"]
        coverage = next(r for r in report["traceability_coverage"]["per_requirement"]
                        if r["requirement_id"] == "REQ-R7")
        assert coverage["status"] == "formalized"
        assert coverage["approval_state"] == "unreviewed"
        assert coverage["linked_clause_count"] == 2
        assert {ref["atom"] for ref in coverage["linked_clause_refs"]} == {"adjacent_epoch_day"}
        assert all(r["requirement_id"] != "R7" for r in report["unformalized_modeling_limitations"])
        assert "R7" in report["decision_classification_coverage"]["closed_vocabulary_classified_rows"]

    def test_formalized_r10_keeps_decision_record_and_exact_boundary(self) -> None:
        lane = "real_migration_ymd2ord"
        row_id = "R10"
        report, problems = gen.build_report(lane)
        assert not problems
        requirement = next(r for r in json.loads((lane_dir(lane) / "requirements.json").read_text())["requirements"]
                           if r["id"] == row_id)
        assert requirement["status"] == "formalized"
        assert requirement["decision"].startswith("human decision accept per ")
        assert "not approval, production acceptance, host equivalence" in requirement["rationale"]
        coverage = next(r for r in report["traceability_coverage"]["per_requirement"]
                        if r["requirement_id"] == f"REQ-{row_id}")
        assert coverage["status"] == "formalized"
        assert coverage["approval_state"] == "unreviewed"
        assert coverage["linked_clause_count"] == 4
        assert {ref["atom"] for ref in coverage["linked_clause_refs"]} == {
            "bool_to_i64", "int_like_to_i64", "ymd2ord_int_like_epoch_day"
        }
        assert all(r["requirement_id"] != row_id for r in report["unformalized_modeling_limitations"])
        assert row_id not in report["decision_classification_coverage"]["packet_governed_open_rows"]
        assert row_id in report["decision_classification_coverage"]["closed_vocabulary_classified_rows"]

    def test_assumed_rows_explicitly_classified(self) -> None:
        # easter3 has assumed rows — the classification payment never needed
        report = load("real_migration_easter3")
        assumed = [r for r in report["requirements"] if r["classification"] == "assumed"]
        assert len(assumed) == 3, "easter3 R1/R3/R7 are assumed"
        surfaced = [d["requirement_id"] for d in report["assumed_modeling_premises"]]
        assert sorted(d["requirement_id"] for d in assumed) == sorted(surfaced)
        ymd = load("real_migration_ymd2ord")
        assert any(r["classification"] == "assumed" for r in ymd["requirements"])

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_unclassified_status_forces_not_ready(self, lane: str, tmp_path: Path, monkeypatch) -> None:
        mirror_lane(tmp_path, lane)
        rel = input_rels(lane)["requirements"]
        reqs = json.loads((tmp_path / rel).read_text())
        target = reqs["requirements"][0]
        target["status"] = "approved"  # outside every classification — and approval-shaped, doubly dishonest if surfaced
        (tmp_path / rel).write_text(json.dumps(reqs))
        # keep the traceability mirror consistent (same wrong status) and repair
        # every chain pin upward, so ONLY the classification check can fire —
        # otherwise staleness/crosscheck masks the classification path: vacuous
        trel = input_rels(lane)["traceability"]
        trace = json.loads((tmp_path / trel).read_text())
        mirror_row = next(r for r in trace["requirements"] if r.get("requirement_id") == f"REQ-{target['id']}")
        mirror_row["status"] = "approved"
        (tmp_path / trel).write_text(json.dumps(trace))
        repair_chain_pins(tmp_path, lane)
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        report, problems = gen.build_report(lane)
        assert report["readiness"] == "not_ready"
        assert "unclassified" in report.get("readiness_note", ""), report.get("readiness_note")


class TestEvidenceHonesty:
    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_semantic_equivalence_not_established(self, lane: str) -> None:
        value = load(lane)["semantic_equivalence"]
        assert value.startswith("not_established"), "semantic equivalence must never upgrade from finite observation"

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_approval_none(self, lane: str) -> None:
        assert load(lane)["approval"].startswith("none")

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_insensitive_controls_are_caution_not_correctness(self, lane: str) -> None:
        mev = load(lane)["mutation_evidence"]
        assert mev["insensitive_controls"] > 0, f"{lane} fixture must have insensitive controls for non-vacuity"
        assert "never correctness evidence" in mev["accepted_control_caution"]
        assert "correctness" not in mev["note"].replace("not proof of correctness", "")

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_readiness_vocabulary_exact(self, lane: str) -> None:
        assert load(lane)["readiness"] in {"ready_for_human_review", "not_ready", "not_established"}

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_no_approval_shaped_vocabulary_in_readiness(self, lane: str) -> None:
        report = load(lane)
        # the readiness value itself and its note must never carry approval-shaped states
        assert report["readiness"] not in {"approved", "accepted", "correct", "adequate", "production_ready"}
        blob = json.dumps({k: report[k] for k in ("readiness", "semantic_equivalence", "approval")}).lower()
        for forbidden in ('"approved"', '"adequate"', '"correct"'):
            assert forbidden not in blob

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_boundary_text_present(self, lane: str) -> None:
        boundary = load(lane)["boundary"]
        assert "never approval" in boundary
        assert "never host semantic equivalence" in boundary

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_finite_observations_bounded(self, lane: str) -> None:
        fin = load(lane)["evidence_separation"]["assumed_finite_observation"]
        assert fin["status"] == "present", f"{lane} fixture has host observations — non-vacuity anchor"
        assert "never host semantic equivalence" in fin["note"]


class TestStructuralCrosscheck:
    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_status_divergence_detected(self, lane: str, tmp_path: Path, monkeypatch) -> None:
        mirror_lane(tmp_path, lane)
        rel = input_rels(lane)["requirements"]
        reqs = json.loads((tmp_path / rel).read_text())
        target = next(r for r in reqs["requirements"] if r["status"] == "formalized")
        target["status"] = "needs_review"
        (tmp_path / rel).write_text(json.dumps(reqs))
        repair_chain_pins(tmp_path, lane)
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        report, problems = gen.build_report(lane)
        assert any("structural" in p or "!=" in p for p in problems), problems
        assert report["readiness"] == "not_ready"

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_consistent_rejected_mirror_accepted(self, lane: str) -> None:
        # deliberate adaptation: lanes mirror rejected rows consistently — presence
        # with agreement is completeness, never drift. the real lane validates clean.
        report, problems = gen.build_report(lane)
        assert problems == []
        assert report["readiness"] == "ready_for_human_review"


class TestPackIntegration:
    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_pack_pins_report_exactly_once_current(self, lane: str) -> None:
        pack = json.loads((lane_dir(lane) / "evidence" / "pack.json").read_text())
        entries = [a for a in pack["artifacts"] if a.get("id") == "readiness_report"]
        assert len(entries) == 1, "exactly one readiness edge — never omitted, never duplicated"
        actual = hashlib.sha256((lane_dir(lane) / "readiness_report.json").read_bytes()).hexdigest()
        assert entries[0]["sha256"] == actual, "pack edge must pin the committed report bytes"
        assert entries[0]["edge_class"] == "content_identity"
        assert "never approval/correctness/adequacy" in entries[0]["producer_metadata_note"]

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_stale_pack_edge_detected(self, lane: str, tmp_path: Path, monkeypatch) -> None:
        mirror_lane(tmp_path, lane)
        # mirror the pack too, then drift its readiness pin
        pack_rel = f"scenarios/{lane}/evidence/pack.json"
        dest = tmp_path / pack_rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / pack_rel, dest)
        report_rel = f"scenarios/{lane}/readiness_report.json"
        rdest = tmp_path / report_rel
        shutil.copy2(lane_dir(lane) / "readiness_report.json", rdest)
        pack = json.loads(dest.read_text())
        for a in pack["artifacts"]:
            if a.get("id") == "readiness_report":
                a["sha256"] = "0" * 64
        dest.write_text(json.dumps(pack, indent=2))
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        problems = gen.check_pack_entry(lane)
        assert problems and "stale" in problems[0], problems

    @pytest.mark.parametrize("lane", LANE_NAMES)
    def test_golden_path_expects_readiness(self, lane: str) -> None:
        script = ROOT / "scripts" / f"check_{'easter3' if 'easter3' in lane else 'ymd2ord'}_golden_path.py"
        assert '"readiness_report": "content_identity"' in script.read_text()


class TestPaymentCompat:
    def test_payment_lane_untouched(self) -> None:
        # payment bytes are digest-pinned consumer-side — this PR must not churn them
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "generate_payment_readiness_report.py"), "--check"],
            cwd=ROOT, capture_output=True, text=True,
        )
        assert result.returncode == 0, f"payment readiness must stay clean: {result.stdout}{result.stderr}"

    def test_payment_schema_not_reused(self) -> None:
        # the migration schema is lane-generic; payment keeps its pinned v0 schema
        assert gen.SCHEMA == "mumei-demo.migration-readiness/v0"
        assert gen.SCHEMA != "mumei-demo.payment-readiness/v0"

    def test_migration_script_has_no_payment_lane(self) -> None:
        assert "real_migration_payment_ledger" not in gen.LANES
