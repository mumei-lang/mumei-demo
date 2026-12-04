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

ROOT = Path(__file__).resolve().parents[1] / "scenarios"
LANES = list(mtr.LANES)
LANE = "real_migration_easter3"


def mirror_lane(tmp_path: Path, lane: str = LANE) -> Path:
    """Copy the whole scenarios root minimal-needed: one lane is enough for
    lane-scoped tests since paths resolve lane-internally."""
    dest = tmp_path / "scenarios"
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

    def test_established_but_not_independent_lists_trust_edges(self):
        lr = lane_report(run(ROOT))
        assert lr["established_but_not_independent"], "producer-declared/assumed established edges must stay visible as trust-based"
        for name in lr["established_but_not_independent"]:
            edge = next(e for e in lr["edges"] if e["name"] == name)
            assert edge["edge_class"] in {"producer_declared", "assumed_correspondence"}

    def test_traceability_never_semantic_equality(self):
        lr = lane_report(run(ROOT))
        for e in lr["edges"]:
            if "traceability" in e["name"] and e["layer"] == "semantic":
                assert e["edge_class"] == "assumed_correspondence"

    def test_epoch_refinement_review_never_finite_observation(self):
        # regression pin for the parent blocking: retrospective/curated
        # refinement artifacts are never finite observations — finite stays
        # limited to host observations and mutation controls
        lr = lane_report(mtr.build_report(ROOT, ["real_migration_ymd2ord"]), "real_migration_ymd2ord")
        kinds = {e.get("kind"): e["edge_class"] for e in lr["edges"] if e["layer"] == "semantic"}
        assert kinds.get("refinement_review_record") == "producer_declared"
        finite_kinds = {e.get("kind") for e in lr["edges"] if e["layer"] == "semantic" and e["edge_class"] == "finite_observation"}
        assert finite_kinds == {"mutation_control_observations", "host_observations"}, finite_kinds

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

    def test_decision_packet_pattern_classifies_all_lane_packets(self):
        # ymd2ord/payment have multiple decision packets — every one must match
        # the pinned pattern rather than drifting unclassified
        for lane in LANES:
            lr = lane_report(mtr.build_report(ROOT, [lane]), lane)
            packet_edges = [e for e in lr["edges"] if e["name"].startswith("pack_content:decision_packet_")]
            assert packet_edges, f"{lane} has decision packets in pack but none classified"
            for e in packet_edges:
                assert e["edge_class"] == "producer_declared"
            assert not lr["taxonomy_problems"], json.dumps(lr["taxonomy_problems"])[:400]
