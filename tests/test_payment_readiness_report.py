"""mumei-demo#539: payment-ledger readiness report — deterministic packaging honesty.

Pins: byte reproduction, digest-bound inputs, fail-closed staleness/missing,
requirement classification surfacing, open business decisions visible,
no approval/semantic-equivalence overclaim, no LLM execution surface.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LANE = ROOT / "scenarios" / "real_migration_payment_ledger"
REPORT_PATH = LANE / "readiness_report.json"
GENERATOR = ROOT / "scripts" / "generate_payment_readiness_report.py"

sys.path.insert(0, str(ROOT / "scripts"))
import generate_payment_readiness_report as gen  # noqa: E402


def load() -> dict:
    return json.loads(REPORT_PATH.read_text(encoding="utf-8"))


class TestDeterministicReproduction:
    def test_check_mode_clean(self) -> None:
        result = subprocess.run([sys.executable, str(GENERATOR), "--check"], cwd=ROOT, capture_output=True, text=True)
        assert result.returncode == 0, f"--check must be clean: {result.stdout}{result.stderr}"

    def test_byte_deterministic(self, tmp_path: Path) -> None:
        report, problems = gen.build_report()
        assert problems == []
        canonical = json.dumps(report, indent=2, sort_keys=True) + "\n"
        assert REPORT_PATH.read_text(encoding="utf-8") == canonical
        again, _ = gen.build_report()
        assert json.dumps(again, indent=2, sort_keys=True) == canonical.rstrip("\n")

    def test_created_at_is_real_date(self) -> None:
        assert load()["created_at"] == "2026-12-03"


class TestDigestBoundInputs:
    def test_all_inputs_resolved_and_hex(self) -> None:
        for key, ref in load()["inputs"].items():
            assert ref["resolved"] is True, key
            assert len(ref["sha256"]) == 64
            assert not ref["path"].startswith("/")

    def test_input_digests_match_real_bytes(self) -> None:
        import hashlib
        for key, ref in load()["inputs"].items():
            actual = hashlib.sha256((ROOT / ref["path"]).read_bytes()).hexdigest()
            assert actual == ref["sha256"], f"{key} digest binding stale"

    def test_missing_input_fails_closed(self, monkeypatch, tmp_path: Path) -> None:
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        report, problems = gen.build_report()
        assert problems
        assert report["readiness"] == "not_established"
        assert "boundary" in report

    def test_real_chain_consistency(self) -> None:
        report, _ = gen.build_report()
        cand_digest = report["inputs"]["validation_reqlinked"]["sha256"]
        cand_input = json.loads((LANE / "spec_refinement_candidates.json").read_text())["inputs"]["validation"]["sha256"]
        assert cand_input == cand_digest, "chain consistency holds on the real lane"

    def test_stale_chain_logic_negative(self, tmp_path: Path, monkeypatch) -> None:
        # mirror the lane into tmp, corrupt the candidates input pin, expect not_ready
        import shutil
        for rel in gen.INPUTS.values():
            dest = tmp_path / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / rel, dest)
        cand = json.loads((tmp_path / gen.INPUTS["refinement_candidates"]).read_text())
        cand["inputs"]["validation"]["sha256"] = "0" * 64
        (tmp_path / gen.INPUTS["refinement_candidates"]).write_text(json.dumps(cand))
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        report, problems = gen.build_report()
        assert report["readiness"] == "not_ready"
        assert any("stale" in p or "DIFFERENT" in p for p in problems)


class TestRequirementClassification:
    def test_every_requirement_enumerated(self) -> None:
        report = load()
        source = json.loads((LANE / "requirements.json").read_text())["requirements"]
        assert len(report["requirements"]) == len(source) == 18

    def test_classifications_within_vocabulary(self) -> None:
        for req in load()["requirements"]:
            assert req["classification"] in {"formalized", "unformalized", "rejected", "needs_review"}
            assert req["approval_state"] == "unreviewed"

    def test_open_business_decisions_visible(self) -> None:
        decisions = {d["requirement_id"] for d in load()["open_business_decisions"]}
        # remainder ownership (P6) remains open; overdraft legality (L2) was decided
        # accept 2026-12-04 (mumei-demo#575), rounding (P7) accept 2026-12-05
        # (mumei-demo#583) and fee treatment (L6) accept 2026-12-05 (mumei-demo#584) —
        # decided rows must NOT surface as open anymore
        for required_open in ("P6",):
            assert required_open in decisions, f"{required_open} must stay visible as open"
        assert "L2" not in decisions, "L2 was decided — decided rows never surface as open"
        assert "P7" not in decisions, "P7 was decided — decided rows never surface as open"
        assert "L6" not in decisions, "L6 was decided — decided rows never surface as open"
        for d in load()["open_business_decisions"]:
            assert "OPEN" in d["note"]
            assert "never approval" in d["note"]

    def test_open_decision_text_is_mirrored_not_dropped(self) -> None:
        # business decision text must be mirrored — null here would silently hide what is open
        decisions = {d["requirement_id"]: d for d in load()["open_business_decisions"]}
        for required in ("P6",):
            assert decisions[required]["business_decision"], f"{required} business_decision must be mirrored non-empty"
            assert decisions[required]["business_decision"].startswith("OPEN"), required
            assert decisions[required]["rationale"], f"{required} rationale must be mirrored"

    def test_unformalized_rows_are_not_business_decisions(self) -> None:
        # L3/L5 are bounded-domain modeling limitations, NOT rounding/remainder-style business decisions
        decisions = {d["requirement_id"] for d in load()["open_business_decisions"]}
        assert "L3" not in decisions and "L5" not in decisions
        limitations = {d["requirement_id"]: d for d in load()["unformalized_modeling_limitations"]}
        assert "L3" in limitations and "L5" in limitations
        assert "not a business decision" in limitations["L3"]["note"]


class TestBoundaries:
    def test_readiness_is_not_approval(self) -> None:
        report = load()
        assert report["readiness"] == "ready_for_human_review"
        assert "never approval" in report["readiness_note"]
        assert report["approval"].startswith("none")

    def test_no_semantic_equivalence_claim(self) -> None:
        report = load()
        assert report["semantic_equivalence"].startswith("not_established")
        assert "never upgrade" in report["semantic_equivalence"]
        blob = json.dumps(report)
        assert '"semantic_equivalence": "established"' not in blob
        assert '"semantic_equivalence": "proven"' not in blob

    def test_evidence_separation_classes_present(self) -> None:
        sep = load()["evidence_separation"]
        for key in ("verified", "refuted", "unverifiable_not_established", "assumed_finite_observation", "spec_refinement_open_decisions"):
            assert key in sep, key

    def test_boundary_pins_negations(self) -> None:
        boundary = load()["boundary"]
        assert "never approval" in boundary
        assert "never host semantic equivalence" in boundary or "never" in boundary and "semantic equivalence" in boundary

    def test_no_llm_surface_in_generator(self) -> None:
        source = GENERATOR.read_text()
        assert "llm" not in source.lower() or "No LLM execution" in source or "no LLM" in source
        assert "openai" not in source.lower()
        assert "api_key" not in source.lower()

    def test_absent_evidence_is_not_established_not_coverage(self) -> None:
        report = load()
        fin = report["evidence_separation"]["assumed_finite_observation"]
        assert fin["status"] in ("present", "not_established")
        assert "never host semantic equivalence" in fin["note"]


class TestMutationSurfacing:
    def test_mutation_counts_pinned(self) -> None:
        ev = load()["mutation_evidence"]
        assert ev["total_controls"] == 7
        assert ev["rejecting_controls"] == 5
        assert ev["insensitive_controls"] == 2

    def test_accepted_controls_visible(self) -> None:
        ev = load()["mutation_evidence"]
        assert sorted(ev["accepted_control_ids"]) == ["M2", "M7"]
        assert "INSENSITIVE" in ev["accepted_control_caution"]
        assert "never correctness evidence" in ev["accepted_control_caution"]


class TestMissingPinFailsClosed:
    def _mirror(self, tmp_path):
        import shutil
        lane = tmp_path / "scenarios" / "real_migration_payment_ledger"
        lane.mkdir(parents=True)
        src = Path(__file__).parent.parent / "scenarios" / "real_migration_payment_ledger"
        for name in ("requirements.json", "spec_validation_current_reqlinked.json",
                     "spec_refinement_candidates.json", "mutation_controls.json", "agent_traceability.json"):
            shutil.copy(src / name, lane / name)
        return lane

    def test_missing_candidates_pin_fails_closed(self, tmp_path, monkeypatch) -> None:
        import scripts.generate_payment_readiness_report as gen
        lane = self._mirror(tmp_path)
        cand_path = lane / "spec_refinement_candidates.json"
        cand = json.loads(cand_path.read_text())
        del cand["inputs"]["validation"]["sha256"]  # pin missing entirely
        cand_path.write_text(json.dumps(cand))
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        report, problems = gen.build_report()
        assert report["readiness"] == "not_ready"
        assert any("no well-formed sha256 pin" in p for p in problems)

    def test_malformed_candidates_pin_fails_closed(self, tmp_path, monkeypatch) -> None:
        import scripts.generate_payment_readiness_report as gen
        lane = self._mirror(tmp_path)
        cand_path = lane / "spec_refinement_candidates.json"
        cand = json.loads(cand_path.read_text())
        cand["inputs"]["validation"]["sha256"] = "not-a-hex-digest"
        cand_path.write_text(json.dumps(cand))
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        report, problems = gen.build_report()
        assert report["readiness"] == "not_ready"
        assert any("no well-formed sha256 pin" in p for p in problems)

    def test_missing_traceability_pin_fails_closed(self, tmp_path, monkeypatch) -> None:
        import scripts.generate_payment_readiness_report as gen
        lane = self._mirror(tmp_path)
        val_path = lane / "spec_validation_current_reqlinked.json"
        val = json.loads(val_path.read_text())
        del val["validation_provenance"]["inputs"]["traceability"]["sha256"]
        val_path.write_text(json.dumps(val))
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        # candidates pin also breaks since validation bytes changed — either way it must fail closed
        report, problems = gen.build_report()
        assert report["readiness"] == "not_ready"
        assert problems


class TestTraceabilityCoverageSurfacing:
    def test_per_requirement_coverage_present(self) -> None:
        cov = load()["traceability_coverage"]
        per = {e["requirement_id"]: e for e in cov["per_requirement"]}
        assert len(per) == 14
        for rid in ("REQ-P6", "REQ-P7", "REQ-L6", "REQ-L3", "REQ-L5"):
            assert per[rid]["linked_clause_count"] == 0, f"{rid} unlinked is a fact, not a negative"
        assert per["REQ-L2"]["linked_clause_count"] == 1
        assert per["REQ-L2"]["linked_clause_refs"][0]["atom"] == "new_source_balance"
        assert per["REQ-L2"]["linked_clause_refs"][0]["clause_type"] == "requires"

    def test_coverage_summary_facts(self) -> None:
        cov = load()["traceability_coverage"]
        by = cov["coverage_by_status"]
        # P1/L2 moved needs_review -> formalized (both linked) by the 2026-12-04
        # human decision applications (mumei-demo#570/#575), and P7/L6 by the
        # 2026-12-05 applications (mumei-demo#583/#584) — both were UNLINKED open
        # rows, so formalized gains two unlinked rows: formalized 9->11 (9 linked),
        # needs_review 3->1 (P6 only)
        assert by["formalized"] == {"count": 11, "linked": 9, "unlinked": 2}
        assert by["needs_review"] == {"count": 1, "linked": 0, "unlinked": 1}
        assert by["unformalized"] == {"count": 2, "linked": 0, "unlinked": 2}
        assert sorted(cov["unlinked_open_or_unformalized"]) == ["REQ-L3", "REQ-L5", "REQ-P6"]

    def test_coverage_never_overclaimed(self) -> None:
        cov = load()["traceability_coverage"]
        assert "never approval, correctness, or adequacy" in cov["note"]
        for e in cov["per_requirement"]:
            assert e["approval_state"] == "unreviewed"

    def test_traceability_pin_present_in_artifact(self) -> None:
        import hashlib
        lane = Path(__file__).parent.parent / "scenarios" / "real_migration_payment_ledger"
        tr = json.loads((lane / "agent_traceability.json").read_text())
        pin = tr["provenance"].get("requirements_sha256")
        assert pin == hashlib.sha256((lane / "requirements.json").read_bytes()).hexdigest()


class TestRootLinkFailClosed:
    def _mirror(self, tmp_path):
        import shutil
        lane = tmp_path / "scenarios" / "real_migration_payment_ledger"
        lane.mkdir(parents=True)
        src = Path(__file__).parent.parent / "scenarios" / "real_migration_payment_ledger"
        for name in ("requirements.json", "spec_validation_current_reqlinked.json",
                     "spec_refinement_candidates.json", "mutation_controls.json", "agent_traceability.json"):
            shutil.copy(src / name, lane / name)
        return lane

    def test_missing_requirements_pin_fails_closed(self, tmp_path, monkeypatch) -> None:
        import scripts.generate_payment_readiness_report as gen
        lane = self._mirror(tmp_path)
        tr_path = lane / "agent_traceability.json"
        tr = json.loads(tr_path.read_text())
        del tr["provenance"]["requirements_sha256"]
        tr_path.write_text(json.dumps(tr))
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        report, problems = gen.build_report()
        assert report["readiness"] == "not_ready"
        assert any("requirements_sha256" in p for p in problems)

    def test_stale_requirements_pin_fails_closed(self, tmp_path, monkeypatch) -> None:
        import scripts.generate_payment_readiness_report as gen
        lane = self._mirror(tmp_path)
        tr_path = lane / "agent_traceability.json"
        tr = json.loads(tr_path.read_text())
        tr["provenance"]["requirements_sha256"] = "0" * 64
        tr_path.write_text(json.dumps(tr))
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        report, problems = gen.build_report()
        assert report["readiness"] == "not_ready"
        assert any("stale root link" in p or "requirements_sha256" in p for p in problems)

    def test_structural_status_mismatch_fails_closed(self, tmp_path, monkeypatch) -> None:
        import scripts.generate_payment_readiness_report as gen
        lane = self._mirror(tmp_path)
        # flip one traceability row status without touching requirements.json —
        # bytes change so pins also break, but structural mismatch must be among problems
        tr_path = lane / "agent_traceability.json"
        tr = json.loads(tr_path.read_text())
        row = next(x for x in tr["requirements"] if x["requirement_id"] == "REQ-P2")
        row["status"] = "needs_review"
        tr_path.write_text(json.dumps(tr))
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        report, problems = gen.build_report()
        assert report["readiness"] == "not_ready"
        assert any("REQ-P2" in p and "status" in p for p in problems)

    def test_unknown_traceability_row_fails_closed(self, tmp_path, monkeypatch) -> None:
        import scripts.generate_payment_readiness_report as gen
        lane = self._mirror(tmp_path)
        tr_path = lane / "agent_traceability.json"
        tr = json.loads(tr_path.read_text())
        tr["requirements"].append({
            "requirement_id": "REQ-ZZ9", "status": "formalized",
            "extracted_text": "phantom", "linked_clauses": [], "approval": {"state": "unreviewed"},
        })
        tr_path.write_text(json.dumps(tr))
        monkeypatch.setattr(gen, "ROOT", tmp_path)
        report, problems = gen.build_report()
        assert report["readiness"] == "not_ready"
        assert any("REQ-ZZ9" in p for p in problems)


class TestWorkflowRegistration:
    def test_test_file_registered_in_evidence_contract(self) -> None:
        workflow = (ROOT / ".github" / "workflows" / "integration.yml").read_text()
        assert "tests/test_payment_readiness_report.py" in workflow

    def test_check_mode_wired_or_tested(self) -> None:
        # --check reproduction coverage runs via test_check_mode_clean in CI
        workflow = (ROOT / ".github" / "workflows" / "integration.yml").read_text()
        assert "test_payment_readiness_report" in workflow
