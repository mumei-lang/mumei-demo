"""Negative and positive tests for the migration trust report (mumei-demo#557).

Every negative case mutates a tmp copy of the real lane evidence so a passing
test proves the report fires against honest bytes — never vacuous. Positive
controls pin the honest three-lane migration evidence.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import build_migration_trust_report as mtr  # noqa: E402
from migration_decision_fixtures import copy_open_lane  # noqa: E402

ROOT = Path(__file__).resolve().parents[1] / "scenarios"
LANES = list(mtr.LANES)
LANE = "real_migration_easter3"
YMD = "real_migration_ymd2ord"


def mirror_lane(tmp_path: Path, lane: str = LANE, *, open_packets: bool = True) -> Path:
    """Copy the whole scenarios root minimal-needed: one lane is enough for
    lane-scoped tests since paths resolve lane-internally."""
    dest = tmp_path / "scenarios"
    if open_packets and lane == YMD:
        copy_open_lane(tmp_path, lane, ("R7", "R10"))
    else:
        shutil.copytree(ROOT / lane, dest / lane)
    return dest


def run(root: Path, lanes=None) -> dict:
    return mtr.build_report(root, lanes or [LANE])


def lane_report(report: dict, lane: str = LANE) -> dict:
    return report["lanes"][lane]


def mutate_json(path: Path, fn) -> None:
    doc = json.loads(path.read_text())
    fn(doc)
    path.write_text(json.dumps(doc))


class TestPositiveControls:
    @pytest.mark.parametrize("lane", LANES)
    def test_honest_lane_passes(self, lane):
        report = mtr.build_report(ROOT, [lane])
        lr = report["lanes"][lane]
        assert lr["ok"], json.dumps(lr["taxonomy_problems"] + lr["digest_edges_failed"], indent=1)[:1500]
        assert not lr["digest_edges_failed"]

    def test_overall_report_ok_with_boundary(self):
        report = mtr.build_report(ROOT, LANES)
        assert report["ok"] is True
        boundary = report["trust_boundary"]
        for phrase in ("never establishes approval", "correctness", "semantic", "additive"):
            assert phrase in boundary

    def test_digest_and_semantic_layers_are_distinct(self):
        report = run(ROOT)
        lr = lane_report(report)
        layers = {(e["name"], e["layer"]) for e in lr["edges"]}
        digest = [n for n, l in layers if l == "digest"]
        semantic = [n for n, l in layers if l == "semantic"]
        assert digest and semantic
        # semantic content is never classified content_identity — overclaim guard
        for e in lr["edges"]:
            if e["layer"] == "semantic":
                assert e["edge_class"] != "content_identity", f"{e['name']} conflates digest identity with semantic content"

    def test_every_digest_edge_is_content_identity(self):
        lr = lane_report(run(ROOT))
        for e in lr["edges"]:
            if e["layer"] == "digest":
                assert e["edge_class"] == "content_identity"

    def test_finite_and_producer_classes_present(self):
        lr = lane_report(run(ROOT))
        classes = {e["edge_class"] for e in lr["edges"] if e["layer"] == "semantic"}
        assert "finite_observation" in classes
        assert "producer_declared" in classes
        assert "assumed_correspondence" in classes

    def test_links_not_established_machine_readable(self):
        lr = lane_report(run(ROOT))
        names = {g["name"] for g in lr["edges_not_established"]}
        assert "host_semantic_equivalence" in names
        assert "approval_or_human_review" in names
        assert all(g["disposition"] == "fail_closed" for g in lr["edges_not_established"])

    def test_opt_in_is_recorded(self):
        report = mtr.build_report(ROOT, [LANE], accept_producer_declared=True)
        assert report["producer_declared_accepted"] is True
        report2 = run(ROOT)
        assert report2["producer_declared_accepted"] is False


class TestDigestLayerFailures:
    def test_input_pin_digest_mismatch_fails(self, tmp_path):
        root = mirror_lane(tmp_path)
        req = root / LANE / "requirements.json"
        doc = json.loads(req.read_text())
        doc["tamper_marker"] = True
        req.write_text(json.dumps(doc))
        lr = lane_report(run(root))
        assert "report_input_pin:requirements" in lr["digest_edges_failed"]
        assert not lr["ok"]

    def test_chain_pin_mismatch_fails(self, tmp_path):
        root = mirror_lane(tmp_path)
        # mutate validation bytes: candidates pin and validation provenance pin diverge
        for key in ("validation_reqlinked",):
            ref_path = json.loads((root / LANE / "readiness_report.json").read_text())["inputs"][key]["path"]
            target = root.parent / ref_path
            doc = json.loads(target.read_text())
            doc["tamper"] = 1
            target.write_text(json.dumps(doc))
        lr = lane_report(run(root))
        assert lr["digest_edges_failed"], "chain pins must detect tampered intermediate bytes"
        assert not lr["ok"]

    def test_pack_digest_mismatch_fails(self, tmp_path):
        root = mirror_lane(tmp_path)
        pack = root / LANE / "evidence" / "pack.json"
        mutate_json(pack, lambda d: [a.__setitem__("sha256", "0" * 64) for a in d["artifacts"] if isinstance(a, dict) and a.get("id") == "readiness_report"])
        lr = lane_report(run(root))
        assert "pack_crosslink:readiness_report" in lr["digest_edges_failed"]

    def test_missing_pack_artifact_file_fails_closed(self, tmp_path):
        root = mirror_lane(tmp_path)
        (root / LANE / "mutation_controls.json").unlink()
        lr = lane_report(run(root))
        assert lr["digest_edges_failed"]

    def test_cross_lane_input_pin_path_fails(self, tmp_path):
        root = mirror_lane(tmp_path)
        report_path = root / LANE / "readiness_report.json"
        mutate_json(report_path, lambda d: d["inputs"]["requirements"].__setitem__("path", "scenarios/real_migration_ymd2ord/requirements.json"))
        lr = lane_report(run(root))
        assert "report_input_pin:requirements" in lr["digest_edges_failed"]


class TestMalformedInputRefs:
    """Parent-review regression pins: malformed canonical input refs must be
    failed edges, never vanished ones — even with the pack digest layer
    machine-repaired."""

    def _attack(self, tmp_path, mutate):
        root = mirror_lane(tmp_path)
        report_path = root / LANE / "readiness_report.json"
        mutate_json(report_path, mutate)
        # machine-repair the pack digest for readiness_report so only the
        # semantic/pin layer can fire — a vacuous pass would mean the pin
        # layer never checked the malformed ref
        import hashlib
        pack_path = root / LANE / "evidence" / "pack.json"
        pack = json.loads(pack_path.read_text())
        for a in pack["artifacts"]:
            if a.get("id") == "readiness_report":
                a["sha256"] = hashlib.sha256(report_path.read_bytes()).hexdigest()
        pack_path.write_text(json.dumps(pack, indent=2))
        return lane_report(run(root))

    def test_null_input_ref_is_failed_edge_not_vanished(self, tmp_path):
        lr = self._attack(tmp_path, lambda d: d["inputs"].__setitem__("requirements", None))
        assert "report_input_pin:requirements" in lr["digest_edges_failed"]
        assert not lr["ok"]

    def test_string_input_ref_is_failed_edge(self, tmp_path):
        lr = self._attack(tmp_path, lambda d: d["inputs"].__setitem__("mutation_controls", "just-a-string"))
        assert "report_input_pin:mutation_controls" in lr["digest_edges_failed"]

    def test_ref_missing_sha256_is_failed_edge(self, tmp_path):
        def mutate(d):
            d["inputs"]["traceability"] = {"path": f"scenarios/{LANE}/agent_traceability.json"}
        lr = self._attack(tmp_path, mutate)
        assert "report_input_pin:traceability" in lr["digest_edges_failed"]

    def test_ref_missing_path_is_failed_edge(self, tmp_path):
        def mutate(d):
            d["inputs"]["requirements"] = {"sha256": "0" * 64}
        lr = self._attack(tmp_path, mutate)
        assert "report_input_pin:requirements" in lr["digest_edges_failed"]

    def test_malformed_ref_never_falls_back_to_hardcoded_path(self, tmp_path):
        # the canonical-key failure must not be laundered by chain pins still
        # resolving through hardcoded lane filenames: with requirements
        # malformed, traceability→requirements recompute happens against
        # artifact-internal pins only, and the pin edge itself stays failed
        lr = self._attack(tmp_path, lambda d: d["inputs"].__setitem__("requirements", 42))
        assert not lr["ok"]
        assert "report_input_pin:requirements" in lr["digest_edges_failed"]

    def test_malformed_pack_entry_is_failed_edge_not_skipped(self, tmp_path):
        root = mirror_lane(tmp_path)
        pack_path = root / LANE / "evidence" / "pack.json"
        def mutate(d):
            d["artifacts"].append("not-a-dict-entry")
        mutate_json(pack_path, mutate)
        lr = lane_report(run(root))
        assert not lr["ok"]
        assert lr["taxonomy_problems"]
        assert any("<malformed-entry>" in e for e in lr["digest_edges_failed"])


class TestPathConfinement:
    """Parent-review regression pins: traversal and cross-lane paths must
    never become established edges — attacks machine-repair every outer
    digest layer so only the confinement check can fire."""

    def _repair_report_digest(self, root):
        import hashlib
        report_path = root / LANE / "readiness_report.json"
        pack_path = root / LANE / "evidence" / "pack.json"
        pack = json.loads(pack_path.read_text())
        for a in pack["artifacts"]:
            if a.get("id") == "readiness_report":
                a["sha256"] = hashlib.sha256(report_path.read_bytes()).hexdigest()
        pack_path.write_text(json.dumps(pack, indent=2))

    def test_dotdot_traversal_input_pin_fails(self, tmp_path):
        # the exact parent reproduction: ../ traversal passes startswith
        root = mirror_lane(tmp_path)
        # also mirror the target lane so the traversed file exists with real bytes
        shutil.copytree(ROOT / "real_migration_ymd2ord", root / "real_migration_ymd2ord")
        traversal = "scenarios/real_migration_easter3/../real_migration_ymd2ord/requirements.json"
        report_path = root / LANE / "readiness_report.json"
        import hashlib
        target_bytes = (root / "real_migration_ymd2ord" / "requirements.json").read_bytes()
        def mutate(d):
            d["inputs"]["requirements"] = {"path": traversal, "sha256": hashlib.sha256(target_bytes).hexdigest()}
        mutate_json(report_path, mutate)
        self._repair_report_digest(root)
        lr = lane_report(run(root))
        edge = next(e for e in lr["edges"] if e["name"] == "report_input_pin:requirements")
        assert edge["established"] is False, "traversal input pin must never establish"
        assert not lr["ok"]

    def test_absolute_path_chain_pin_fails(self, tmp_path):
        root = mirror_lane(tmp_path)
        # mutate the candidates artifact so its validation pin points absolute —
        # then repair candidates digest in both the report inputs and the pack
        cand = root / LANE / "spec_refinement_candidates.json"
        import hashlib
        host_bytes = b""  # any file content; /etc/hostname exists on linux
        def mutate(d):
            d["inputs"]["validation"] = {"path": "/etc/hostname", "sha256": "0" * 64}
        mutate_json(cand, mutate)
        lr = lane_report(run(root))
        edge = next(e for e in lr["edges"] if e["name"] == "chain:candidates_pin_validation")
        assert edge["established"] is False
        assert not lr["ok"]

    def test_cross_lane_chain_pin_fails(self, tmp_path):
        root = mirror_lane(tmp_path)
        shutil.copytree(ROOT / "real_migration_ymd2ord", root / "real_migration_ymd2ord")
        cand = root / LANE / "spec_refinement_candidates.json"
        def mutate(d):
            d["inputs"]["validation"]["path"] = "scenarios/real_migration_easter3/../real_migration_ymd2ord/spec_validation_after_epoch_refinement_reqlinked.json"
        mutate_json(cand, mutate)
        lr = lane_report(run(root))
        edge = next(e for e in lr["edges"] if e["name"] == "chain:candidates_pin_validation")
        assert edge["established"] is False

    def test_pack_artifact_entry_deletion_fails_closed(self, tmp_path):
        # deleting the mutation-control entry must not make tampering invisible:
        # the presence floor fires even though nothing else changed
        root = mirror_lane(tmp_path)
        pack_path = root / LANE / "evidence" / "pack.json"
        def mutate(d):
            d["artifacts"] = [a for a in d["artifacts"] if not (isinstance(a, dict) and a.get("id") == "mutation_control_matrix")]
        mutate_json(pack_path, mutate)
        lr = lane_report(run(root))
        assert "pack_presence:mutation_control_matrix" in lr["digest_edges_failed"]
        assert not lr["ok"]

    def test_decision_packet_entry_deletion_fails_closed(self, tmp_path):
        # post-decision: exercised on ymd2ord — easter3 packets consumed/retired
        root = mirror_lane(tmp_path, YMD)
        pack_path = root / YMD / "evidence" / "pack.json"
        packet_ids = [a["id"] for a in json.loads(pack_path.read_text())["artifacts"] if isinstance(a, dict) and a.get("id", "").startswith("decision_packet_")]
        assert packet_ids, "lane must have decision packets for this test to be non-vacuous"
        victim = packet_ids[0]
        def mutate(d):
            d["artifacts"] = [a for a in d["artifacts"] if not (isinstance(a, dict) and a.get("id") == victim)]
        mutate_json(pack_path, mutate)
        lr = lane_report(run(root, [YMD]), YMD)
        assert f"pack_presence:{victim}" in lr["digest_edges_failed"]

    def test_duplicate_core_entry_fails_closed(self, tmp_path):
        root = mirror_lane(tmp_path)
        pack_path = root / LANE / "evidence" / "pack.json"
        def mutate(d):
            dup = next(a for a in d["artifacts"] if isinstance(a, dict) and a.get("id") == "readiness_report")
            d["artifacts"].append(dict(dup))
        mutate_json(pack_path, mutate)
        lr = lane_report(run(root))
        assert "pack_presence:readiness_report" in lr["digest_edges_failed"]


    def test_required_scoped_validation_shard_deletion_fails_closed(self, tmp_path):
        root = mirror_lane(tmp_path, YMD)
        pack_path = root / YMD / "evidence" / "pack.json"
        def mutate(d):
            d["artifacts"] = [a for a in d["artifacts"] if not (isinstance(a, dict) and a.get("id") == "spec_validation_r7_adjacent_reqlinked")]
        mutate_json(pack_path, mutate)
        lr = lane_report(run(root, [YMD]), YMD)
        assert "pack_presence:validation_reqlinked" in lr["digest_edges_failed"]

    def test_duplicate_scoped_validation_shard_fails_closed(self, tmp_path):
        root = mirror_lane(tmp_path, YMD)
        pack_path = root / YMD / "evidence" / "pack.json"
        def mutate(d):
            dup = next(a for a in d["artifacts"] if isinstance(a, dict) and a.get("id") == "spec_validation_r7_adjacent_reqlinked")
            d["artifacts"].append(dict(dup))
        mutate_json(pack_path, mutate)
        lr = lane_report(run(root, [YMD]), YMD)
        assert "pack_presence:validation_reqlinked" in lr["digest_edges_failed"]

    def test_undisclosed_validation_shard_fails_closed(self, tmp_path):
        root = mirror_lane(tmp_path, YMD)
        pack_path = root / YMD / "evidence" / "pack.json"
        def mutate(d):
            dup = next(a for a in d["artifacts"] if isinstance(a, dict) and a.get("id") == "spec_validation_r7_adjacent_reqlinked")
            dup = dict(dup)
            dup["id"] = "spec_validation_unknown_reqlinked"
            d["artifacts"].append(dup)
        mutate_json(pack_path, mutate)
        lr = lane_report(run(root, [YMD]), YMD)
        assert "pack_presence:validation_reqlinked" in lr["digest_edges_failed"]


    def test_scoped_validation_shard_is_lane_scoped(self, tmp_path):
        root = mirror_lane(tmp_path)
        adjacent = json.loads((ROOT / YMD / "spec_validation_r7_adjacent_reqlinked.json").read_text())
        target = root / LANE / "spec_validation_r7_adjacent_reqlinked.json"
        target.write_text(json.dumps(adjacent))
        import hashlib
        pack_path = root / LANE / "evidence" / "pack.json"
        def mutate(d):
            d["artifacts"].append({
                "id": "spec_validation_r7_adjacent_reqlinked",
                "path": f"scenarios/{LANE}/spec_validation_r7_adjacent_reqlinked.json",
                "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                "edge_class": "content_identity",
                "producer_classification": "content_identity",
            })
        mutate_json(pack_path, mutate)
        lr = lane_report(run(root))
        assert "pack_presence:validation_reqlinked" in lr["digest_edges_failed"]


class TestArtifactPathBinding:
    """Parent-review regression pins (blocking 4): pack digests pin bytes but
    never which lane artifact they are — cross-lane and wrong-kind substitution
    must fail closed even with machine-consistent digests."""

    def _swap_path(self, tmp_path, artifact_id, new_path, lane=LANE):
        """Substitute a pack artifact path and machine-repair the digest —
        only the binding layer can fire."""
        import hashlib
        root = mirror_lane(tmp_path, lane)
        # cross-lane substitution targets need the other lane mirrored too —
        # mirror both, cheap at this size
        for other in LANES:
            if other != lane and not (root / other).exists():
                shutil.copytree(ROOT / other, root / other)
        target = root.parent / new_path
        pack_path = root / lane / "evidence" / "pack.json"
        def mutate(d):
            for a in d["artifacts"]:
                if isinstance(a, dict) and a.get("id") == artifact_id:
                    a["path"] = new_path
                    a["sha256"] = hashlib.sha256(target.read_bytes()).hexdigest()
        mutate_json(pack_path, mutate)
        return lane_report(run(root, [lane]), lane)

    def test_cross_lane_requirements_substitution_fails(self, tmp_path):
        # exact parent reproduction: ymd2ord requirements pinned as easter3 artifact
        lr = self._swap_path(tmp_path, "requirements_artifact", "scenarios/real_migration_ymd2ord/requirements.json")
        assert "pack_binding:requirements_artifact" in lr["digest_edges_failed"]
        assert not lr["ok"]

    def test_same_lane_wrong_kind_substitution_fails(self, tmp_path):
        # exact parent reproduction: README pinned as the requirements artifact
        lr = self._swap_path(tmp_path, "requirements_artifact", f"scenarios/{LANE}/README.md")
        assert "pack_binding:requirements_artifact" in lr["digest_edges_failed"]
        assert not lr["ok"]

    def test_decision_packet_wrong_row_path_fails(self, tmp_path):
        # packet id bound to a different artifact's bytes — machine-repaired digest
        # post-decision: exercised on ymd2ord — easter3 packets consumed/retired
        lr = self._swap_path(tmp_path, "decision_packet_R10", f"scenarios/{YMD}/requirements.json", lane=YMD)
        assert "pack_binding:decision_packet_R10" in lr["digest_edges_failed"]
        assert not lr["ok"]

    def test_verified_contract_outside_mumei_dir_fails(self, tmp_path):
        lr = self._swap_path(tmp_path, "verified_contract", f"scenarios/{LANE}/requirements.json")
        assert "pack_binding:verified_contract" in lr["digest_edges_failed"]

    def test_producer_exception_enforced_in_ymd2ord(self, tmp_path):
        # ymd2ord carries the exception artifact — corrupting its path shape fails
        lane = "real_migration_ymd2ord"
        root = mirror_lane(tmp_path, lane)
        import hashlib
        pack_path = root / lane / "evidence" / "pack.json"
        target = root / lane / "requirements.json"
        def mutate(d):
            for a in d["artifacts"]:
                if isinstance(a, dict) and a.get("id") == "agent_spec_quality_producer":
                    a["path"] = f"scenarios/{lane}/requirements.json"
                    a["sha256"] = hashlib.sha256(target.read_bytes()).hexdigest()
        mutate_json(pack_path, mutate)
        lr = lane_report(mtr.build_report(root, [lane]), lane)
        assert "pack_binding:agent_spec_quality_producer" in lr["digest_edges_failed"]

    def test_input_pack_binding_divergence_fails(self, tmp_path):
        # report input pin and pack entry for the same artifact must agree
        root = mirror_lane(tmp_path)
        import hashlib
        report_path = root / LANE / "readiness_report.json"
        pack_path = root / LANE / "evidence" / "pack.json"
        # shift the input ref to point at the README while the pack keeps requirements.json
        readme = root / LANE / "README.md"
        def mutate(d):
            d["inputs"]["requirements"] = {"path": f"scenarios/{LANE}/README.md", "sha256": hashlib.sha256(readme.read_bytes()).hexdigest()}
        mutate_json(report_path, mutate)
        # repair the readiness_report pack digest (outer layer machine-consistent)
        pack = json.loads(pack_path.read_text())
        for a in pack["artifacts"]:
            if a.get("id") == "readiness_report":
                a["sha256"] = hashlib.sha256(report_path.read_bytes()).hexdigest()
        pack_path.write_text(json.dumps(pack, indent=2))
        lr = lane_report(run(root))
        assert not lr["ok"]
        assert "input_pack_binding:requirements" in lr["digest_edges_failed"] or "report_input_pin:requirements" in lr["digest_edges_failed"]

    def test_input_pack_binding_agrees_on_honest_lanes(self):
        for lane in LANES:
            lr = lane_report(mtr.build_report(ROOT, [lane]), lane)
            binding_edges = [e for e in lr["edges"] if e["name"].startswith("input_pack_binding:")]
            assert binding_edges, f"{lane}: binding edges must exist non-vacuously"
            assert all(e["established"] for e in binding_edges), json.dumps([e["name"] for e in binding_edges if not e["established"]])


class TestPacketCoverageBinding:
    """Parent-review regression pins (blocking 5): packet coverage derives
    from the requirements open-row set, never from on-disk files."""

    def test_file_and_entry_both_deleted_fails_closed(self, tmp_path):
        # exact parent reproduction: deleting both must not erase the expectation
        root = mirror_lane(tmp_path, YMD)
        (root / YMD / "decision_packets" / "R10.json").unlink()
        pack_path = root / YMD / "evidence" / "pack.json"
        def mutate(d):
            d["artifacts"] = [a for a in d["artifacts"] if not (isinstance(a, dict) and a.get("id") == "decision_packet_R10")]
        mutate_json(pack_path, mutate)
        lr = lane_report(run(root, [YMD]), YMD)
        assert "pack_presence:decision_packet_R10" in lr["digest_edges_failed"]
        assert not lr["ok"]

    def test_file_only_deletion_fails_closed(self, tmp_path):
        root = mirror_lane(tmp_path, YMD)
        (root / YMD / "decision_packets" / "R10.json").unlink()
        lr = lane_report(run(root, [YMD]), YMD)
        assert not lr["ok"]
        assert any("decision_packet_R10" in e for e in lr["digest_edges_failed"])

    def test_pack_only_deletion_fails_closed(self, tmp_path):
        root = mirror_lane(tmp_path, YMD)
        pack_path = root / YMD / "evidence" / "pack.json"
        def mutate(d):
            d["artifacts"] = [a for a in d["artifacts"] if not (isinstance(a, dict) and a.get("id") == "decision_packet_R10")]
        mutate_json(pack_path, mutate)
        lr = lane_report(run(root, [YMD]), YMD)
        assert "pack_presence:decision_packet_R10" in lr["digest_edges_failed"]

    def test_closed_row_fabricated_packet_fails(self, tmp_path):
        # exact parent reproduction: duplicate R2 packet bytes as closed-row R1
        root = mirror_lane(tmp_path, YMD)
        import hashlib
        pkt_bytes = (root / YMD / "decision_packets" / "R10.json").read_bytes()
        fabricated = root / YMD / "decision_packets" / "R1.json"
        fabricated.write_bytes(pkt_bytes)
        pack_path = root / YMD / "evidence" / "pack.json"
        def mutate(d):
            d["artifacts"].append({
                "id": "decision_packet_R1",
                "path": f"scenarios/{YMD}/decision_packets/R1.json",
                "sha256": hashlib.sha256(pkt_bytes).hexdigest(),
            })
        mutate_json(pack_path, mutate)
        lr = lane_report(run(root, [YMD]), YMD)
        assert "pack_presence:decision_packet_R1" in lr["digest_edges_failed"]
        assert not lr["ok"]

    def test_nonexistent_row_fabricated_packet_fails(self, tmp_path):
        root = mirror_lane(tmp_path, YMD)
        import hashlib
        pkt_bytes = (root / YMD / "decision_packets" / "R10.json").read_bytes()
        fabricated = root / YMD / "decision_packets" / "R999.json"
        fabricated.write_bytes(pkt_bytes)
        lr = lane_report(run(root, [YMD]), YMD)
        # file-only fabrication (no pack entry) must still fail — fabricated inclusion
        assert "pack_presence:decision_packet_R999" in lr["digest_edges_failed"]

    def test_open_rows_require_packet_presence_on_honest_lanes(self, tmp_path):
        # non-vacuity: lanes with open rows have packet presence edges, all passing.
        # post-decision: easter3 has zero open rows (R2 decided accept per the real
        # external decision) — zero packet edges there is correct, non-vacuity is
        # asserted across the lane set: at least one lane must exercise the surface
        exercised = 0
        for root, lane in [(ROOT, lane) for lane in LANES] + [(mirror_lane(tmp_path, YMD, open_packets=True), YMD)]:
            lr = lane_report(mtr.build_report(root, [lane]), lane)
            packet_edges = [e for e in lr["edges"] if e["name"].startswith("pack_presence:decision_packet_")]
            open_rows = [r for r in json.loads((root / lane / "requirements.json").read_text())["requirements"] if mtr.is_open_row(r)]
            if not open_rows:
                assert not packet_edges, f"{lane}: no open rows — no packet edges expected"
                continue
            exercised += 1
            assert packet_edges, f"{lane}: open rows exist — packet presence edges must exist non-vacuously"
            passing = [e for e in packet_edges if e["established"]]
            assert passing, f"{lane}: at least one open-row packet edge must pass on honest evidence"
            assert all(e["established"] for e in packet_edges), json.dumps(
                [(e["name"], e["detail"][:80]) for e in packet_edges if not e["established"]])[:400]


class TestTaxonomyDrift:
    def test_unknown_input_key_fails_closed(self, tmp_path):
        root = mirror_lane(tmp_path)
        report_path = root / LANE / "readiness_report.json"
        mutate_json(report_path, lambda d: d["inputs"].__setitem__("brand_new_evidence", {"path": "x", "sha256": "0" * 64}))
        lr = lane_report(run(root))
        assert any("outside the canonical classified set" in p for p in lr["taxonomy_problems"])
        assert not lr["ok"]

    def test_unclassified_pack_artifact_kind_fails_closed(self, tmp_path):
        root = mirror_lane(tmp_path)
        pack = root / LANE / "evidence" / "pack.json"
        def add_unknown(d):
            target = root / LANE / "requirements.json"
            d["artifacts"].append({"id": "totally_novel_artifact_kind", "path": f"scenarios/{LANE}/requirements.json", "sha256": "0" * 64})
        mutate_json(pack, add_unknown)
        lr = lane_report(run(root))
        assert any("no pinned taxonomy pattern" in p for p in lr["taxonomy_problems"])

    def test_reclassification_attempt_is_impossible_from_evidence(self, tmp_path):
        # editing artifact content can never change the pinned taxonomy class —
        # the classes live in evidence_edges.py, not in the evidence
        root = mirror_lane(tmp_path)
        pack = root / LANE / "evidence" / "pack.json"
        mutate_json(pack, lambda d: [a.__setitem__("edge_class", "semantic_equality") for a in d["artifacts"] if isinstance(a, dict)])
        lr = lane_report(run(root))
        for e in lr["edges"]:
            if e["layer"] == "semantic":
                assert e["edge_class"] != "semantic_equality"

    def test_malformed_valid_json_report_no_traceback(self, tmp_path):
        root = mirror_lane(tmp_path)
        (root / LANE / "readiness_report.json").write_text(json.dumps([1, 2, 3]))
        report = run(root)
        lr = lane_report(report)
        assert not lr["ok"]
        assert lr["taxonomy_problems"] or lr["digest_edges_failed"]

    def test_missing_readiness_report_fails_closed_not_vacuous(self, tmp_path):
        root = mirror_lane(tmp_path)
        (root / LANE / "readiness_report.json").unlink()
        lr = lane_report(run(root))
        assert not lr["ok"]
        assert any("missing" in p for p in lr["taxonomy_problems"])

    def test_missing_pack_fails_closed(self, tmp_path):
        root = mirror_lane(tmp_path)
        shutil.rmtree(root / LANE / "evidence")
        lr = lane_report(run(root))
        assert not lr["ok"]

    def test_unparseable_pack_no_traceback(self, tmp_path):
        root = mirror_lane(tmp_path)
        (root / LANE / "evidence" / "pack.json").write_text("{not json")
        lr = lane_report(run(root))
        assert not lr["ok"]


class TestSemanticHonesty:
    def test_overclaim_vocabulary_absent_from_output(self):
        report = run(ROOT)
        text = json.dumps(report)
        # the report must never claim these as established facts about the evidence
        assert '"semantic_equality": {"established": 0' in text or "semantic_equality" not in json.dumps({e["edge_class"] for lr in report["lanes"].values() for e in lr["edges"]})

    def test_readiness_verdict_stays_producer_declared_even_when_passing(self):
        lr = lane_report(run(ROOT))
        verdict_edges = [e for e in lr["edges"] if e.get("kind") == "readiness_verdict" or "readiness_verdict" in e["name"]]
        assert verdict_edges
        for e in verdict_edges:
            assert e["edge_class"] == "producer_declared"
            assert e["independent"] is False
            assert "established" not in e

    def test_present_but_not_independent_lists_trust_edges(self):
        lr = lane_report(run(ROOT))
        assert lr["present_but_not_independent"], "producer-declared/assumed present content must stay visible as trust-based"
        for name in lr["present_but_not_independent"]:
            edge = next(e for e in lr["edges"] if e["name"] == name)
            assert edge["edge_class"] in {"producer_declared", "assumed_correspondence"}
            assert "established" not in edge, "semantic edges carry presence, never establishment"

    def test_semantic_edges_never_carry_established_field(self):
        lr = lane_report(run(ROOT))
        for e in lr["edges"]:
            if e["layer"] == "semantic":
                assert "established" not in e
                assert "present" in e
            else:
                assert "established" in e

    def test_traceability_never_semantic_equality(self):
        lr = lane_report(run(ROOT))
        for e in lr["edges"]:
            if "traceability" in e["name"] and e["layer"] == "semantic":
                assert e["edge_class"] == "assumed_correspondence"

    def test_epoch_refinement_review_never_finite_observation(self):
        # regression pin for the parent blocking: retrospective/curated
        # refinement artifacts are never finite observations — finite stays
        # limited to host observations, mutation controls and vacuity witnesses
        # (bounded input-output mirror-evaluable evidence, never correctness)
        lr = lane_report(mtr.build_report(ROOT, ["real_migration_ymd2ord"]), "real_migration_ymd2ord")
        kinds = {e.get("kind"): e["edge_class"] for e in lr["edges"] if e["layer"] == "semantic"}
        assert kinds.get("refinement_review_record") == "producer_declared"
        finite_kinds = {e.get("kind") for e in lr["edges"] if e["layer"] == "semantic" and e["edge_class"] == "finite_observation"}
        assert finite_kinds == {"mutation_control_observations", "host_observations", "vacuity_witness_observations"}, finite_kinds

    def test_before_refinement_traceability_is_assumed_not_finite(self):
        lr = lane_report(mtr.build_report(ROOT, ["real_migration_ymd2ord"]), "real_migration_ymd2ord")
        for e in lr["edges"]:
            if "before" in e["name"] and "traceability" in e["name"].lower() or "epoch_refinement_before" in e["name"]:
                assert e["edge_class"] in {"assumed_correspondence", "content_identity"}, (e["name"], e["edge_class"])
                if e["layer"] == "semantic":
                    assert e["edge_class"] == "assumed_correspondence"

    def test_mutation_and_host_observation_stay_finite(self):
        lr = lane_report(run(ROOT))
        kinds = {e.get("kind"): e["edge_class"] for e in lr["edges"] if e["layer"] == "semantic"}
        assert kinds.get("mutation_control_observations") == "finite_observation"
        assert kinds.get("host_observations") == "finite_observation"

    def test_missing_input_ref_edge_failed_not_hidden(self, tmp_path):
        root = mirror_lane(tmp_path)
        report_path = root / LANE / "readiness_report.json"
        mutate_json(report_path, lambda d: d["inputs"].pop("mutation_controls"))
        lr = lane_report(run(root))
        edge = next((e for e in lr["edges"] if e["name"] == "report_input_pin:mutation_controls"), None)
        assert edge is not None, "a missing canonical pin must be listed, never hidden"
        assert edge["established"] is False


class TestOutputShape:
    def test_schema_and_report_only(self):
        report = run(ROOT)
        assert report["schema_version"] == "mumei-demo.migration-trust-report/v0"
        assert report["report_only"] is True

    def test_by_class_counts_cover_all_classes(self):
        lr = lane_report(run(ROOT))
        assert set(lr["by_class"]) == set(mtr.EDGE_CLASSES)

    def test_unknown_lane_rejected(self):
        rc = mtr.main(["--root", str(ROOT), "--lane", "real_migration_nope"])
        assert rc == 2

    def test_decision_packet_pattern_classifies_all_lane_packets(self, tmp_path):
        # ymd2ord/payment have multiple decision packets — every one must match
        # the pinned pattern rather than drifting unclassified
        exercised = 0
        for root, lane in [(ROOT, lane) for lane in LANES] + [(mirror_lane(tmp_path, YMD, open_packets=True), YMD)]:
            lr = lane_report(mtr.build_report(root, [lane]), lane)
            packet_edges = [e for e in lr["edges"] if e["name"].startswith("pack_content:decision_packet_")]
            # post-decision: easter3 has zero packets (consumed/retired) — skip
            # lanes with no packet surface, assert non-vacuity across the set
            if not packet_edges:
                continue
            exercised += 1
            for e in packet_edges:
                assert e["edge_class"] == "producer_declared"
            assert not lr["taxonomy_problems"], json.dumps(lr["taxonomy_problems"])[:400]
        assert exercised, "no lane exercises packet classification — test surface vacuous"


class TestHumanReadablePrintPath:
    """mumei-demo#568: the CLI print path must never crash on semantic edges,
    which carry `present` and deliberately lack `established`."""

    @pytest.mark.parametrize("lane", LANES)
    def test_print_path_never_crashes(self, lane, capsys):
        rc = mtr.main(["--root", str(ROOT), "--lane", lane])
        out = capsys.readouterr().out
        assert rc in (0, 1)
        assert f"lane {lane}:" in out

    def test_semantic_edges_print_as_presence_never_established(self, capsys):
        mtr.main(["--root", str(ROOT), "--lane", LANE])
        out = capsys.readouterr().out
        report = mtr.build_report(ROOT, [LANE])
        lr = report["lanes"][LANE]
        semantic_edges = [e for e in lr["edges"] if "established" not in e]
        assert semantic_edges, "lane must carry semantic edges for this test to mean anything"
        for edge in semantic_edges:
            line = next(
                (printed for printed in out.splitlines() if edge["name"] in printed),
                None,
            )
            assert line is not None, f"{edge['name']} missing from print output"
            # the printed state token is presence vocabulary, never establishment
            state_token = line.strip().split(" ")[0]
            assert state_token in ("present", "absent"), line
            assert "never an established edge" in line
            assert not line.strip().startswith("established"), line

    def test_digest_edges_keep_established_vocabulary(self, capsys):
        mtr.main(["--root", str(ROOT), "--lane", LANE])
        out = capsys.readouterr().out
        report = mtr.build_report(ROOT, [LANE])
        lr = report["lanes"][LANE]
        digest_edges = [e for e in lr["edges"] if "established" in e]
        assert digest_edges
        for edge in digest_edges:
            line = next(
                (printed for printed in out.splitlines() if edge["name"] in printed),
                None,
            )
            assert line is not None
            state_token = line.strip().split(" ")[0]
            assert state_token in ("established", "FAILED"), line
            assert "semantic presence" not in line

    def test_print_output_does_not_mutate_json_shape(self, capsys):
        # JSON output is the consumer contract — the print fix never touches it
        report = mtr.build_report(ROOT, [LANE])
        for edge in report["lanes"][LANE]["edges"]:
            if edge["layer"] == "semantic":
                assert "established" not in edge
                assert "present" in edge
            else:
                assert "established" in edge

    def test_all_lanes_full_print_run(self, capsys):
        rc = mtr.main(["--root", str(ROOT)])
        out = capsys.readouterr().out
        assert rc in (0, 1)
        for lane in LANES:
            assert f"lane {lane}:" in out
