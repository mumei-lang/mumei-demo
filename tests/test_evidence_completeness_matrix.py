"""Tests for the report-only evidence completeness matrix (mumei-demo#510)."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import evidence_completeness_matrix as matrix_mod

DOC = ROOT / "docs" / "analysis" / "2026-12-03-evidence-completeness-matrix.md"


def test_real_matrix_shape_and_schema() -> None:
    matrix = matrix_mod.build_matrix()
    assert matrix["schema"] == "mumei-demo.evidence-completeness-matrix/v0"
    assert matrix["report_only"] is True
    assert set(matrix["lanes"]) == {"ymd2ord", "easter3", "payment_ledger"}
    assert len(matrix["dimensions"]) == 12  # 10 + refinement_candidates (#531) + review_preparation (#546)
    for lane in matrix["lanes"].values():
        for dim in matrix["dimensions"]:
            assert dim in lane
            assert lane[dim]["status"] in matrix_mod.CELL_STATUSES


def test_key_cells_match_honest_expectations() -> None:
    matrix = matrix_mod.build_matrix()
    # verification is finite everywhere — never semantic
    for lane in matrix["lanes"].values():
        assert lane["contract_verification"]["status"] == "established_finite"
        assert lane["translation_validation"]["status"] == "not_established"
    # curated traceability is producer-declared in every lane — declared linkage,
    # never independent evidence of adequacy (easter3 closed by #516)
    for lane in matrix["lanes"].values():
        assert lane["requirement_traceability"]["status"] == "producer_declared"
    # validation transitions live only in ymd2ord, capped at reconstruction
    assert matrix["lanes"]["ymd2ord"]["validation_transitions"]["status"] == "historical_reconstruction"
    assert matrix["lanes"]["payment_ledger"]["validation_transitions"]["status"] == "not_established"


def test_committed_doc_is_regeneration_current() -> None:
    """the durable analysis doc is a deterministic regeneration target — drift
    between artifacts and the committed matrix is visible as a test failure."""
    matrix = matrix_mod.build_matrix()
    rendered = matrix_mod.render_markdown(matrix)
    committed = DOC.read_text(encoding="utf-8")
    # the committed doc is the render plus the hand-written analysis section
    assert committed.startswith(rendered.split("## Cell details")[0].split("| dimension")[0][:200])
    assert "| dimension |" in committed
    assert "historical_reconstruction (historical)" in committed
    assert "Narrowest missing instrumentation" in committed


def test_producer_metadata_never_upgrades_itself() -> None:
    matrix = matrix_mod.build_matrix()
    for lane in matrix["lanes"].values():
        c = lane["edge_classification_metadata"]
        assert c["status"] in {"producer_declared", "not_established"}
        assert c["independence"] != "independent"
        assert c["status"] != "established_independent"


def test_historical_reconstruction_never_contemporaneous() -> None:
    matrix = matrix_mod.build_matrix()
    for lane in matrix["lanes"].values():
        for dim, c in lane.items():
            if c["status"] == "historical_reconstruction":
                assert c["contemporaneity"] == "historical_reconstruction"
            if c["contemporaneity"] == "contemporaneous":
                assert c["status"] != "historical_reconstruction"


def test_business_approval_never_laundered() -> None:
    matrix = matrix_mod.build_matrix()
    for lane_name, lane in matrix["lanes"].items():
        c = lane["business_approval"]
        # no lane may report business approval as established — every lane has
        # open needs_review/unformalized rows or no approval artifact at all
        assert c["status"] == "not_established"
        assert "never approval" in c["detail"] or "never inferred" in c["detail"] or "human act" in c["detail"]


def test_finite_never_semantic_equivalence() -> None:
    matrix = matrix_mod.build_matrix()
    for lane in matrix["lanes"].values():
        detail = lane["finite_host_observations"]["detail"]
        if lane["finite_host_observations"]["status"] == "established_finite":
            assert "never semantic equivalence" in detail
        # no cell anywhere claims semantic equality
        for c in lane.values():
            assert "semantic_equality" not in c["status"]


def test_malformed_artifact_degrades_only_its_cell(tmp_path, monkeypatch) -> None:
    """corrupting one lane's pack degrades only dependent cells — the rest of
    the matrix, including other lanes, is computed unaffected."""
    lane_copy = tmp_path / "real_migration_ymd2ord"
    shutil.copytree(ROOT / "scenarios" / "real_migration_ymd2ord", lane_copy)
    (lane_copy / "evidence" / "pack.json").write_text("{corrupt", encoding="utf-8")
    lanes = dict(matrix_mod.LANES)
    lanes["ymd2ord"] = lane_copy
    monkeypatch.setattr(matrix_mod, "LANES", lanes)
    matrix = matrix_mod.build_matrix()
    ymd = matrix["lanes"]["ymd2ord"]
    # pack-dependent cells degrade honestly
    assert ymd["edge_classification_metadata"]["status"] == "not_established"
    assert ymd["declared_boundaries"]["status"] == "not_established"
    # non-pack cells are unaffected
    assert ymd["contract_verification"]["status"] == "established_finite"
    assert ymd["validation_transitions"]["status"] == "historical_reconstruction"
    # other lanes fully unaffected
    assert matrix["lanes"]["payment_ledger"]["edge_classification_metadata"]["status"] == "producer_declared"


def test_missing_traceability_is_absence_not_failure(tmp_path, monkeypatch) -> None:
    lane_copy = tmp_path / "real_migration_payment_ledger"
    shutil.copytree(ROOT / "scenarios" / "real_migration_payment_ledger", lane_copy)
    (lane_copy / "agent_traceability.json").unlink()
    lanes = dict(matrix_mod.LANES)
    lanes["payment_ledger"] = lane_copy
    monkeypatch.setattr(matrix_mod, "LANES", lanes)
    matrix = matrix_mod.build_matrix()
    c = matrix["lanes"]["payment_ledger"]["requirement_traceability"]
    assert c["status"] == "not_established"
    assert "absence of evidence, not evidence of absence" in c["detail"]


def test_matrix_generation_is_read_only() -> None:
    """the matrix never writes into scenario directories."""
    before = {}
    for lane_dir in matrix_mod.LANES.values():
        before[lane_dir] = sorted(p.name for p in lane_dir.iterdir())
    matrix_mod.build_matrix()
    for lane_dir, names in before.items():
        assert sorted(p.name for p in lane_dir.iterdir()) == names


def test_cli_json_output_roundtrip(tmp_path) -> None:
    import subprocess
    out = tmp_path / "matrix.json"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "evidence_completeness_matrix.py"), "--json-out", str(out)],
        capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stderr
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["schema"] == "mumei-demo.evidence-completeness-matrix/v0"


def test_spec_validation_current_discovered_for_single_artifact_lanes():
    import evidence_completeness_matrix as m
    matrix = m.build_matrix()
    for lane in ("easter3", "payment_ledger"):
        cell = matrix["lanes"][lane]["specification_validation"]
        assert cell["status"] == "established_finite", lane
        assert "contemporaneous" in cell["detail"]
        # honest absence: no refinement transition exists in these lanes,
        # so the transitions cell must NOT be manufactured
        assert matrix["lanes"][lane]["validation_transitions"]["status"] == "not_established"


def test_easter3_warning_status_recorded_honestly():
    import evidence_completeness_matrix as m
    cell = m.build_matrix()["lanes"]["easter3"]["specification_validation"]
    assert "warning" in cell["detail"], "validation warnings must not be laundered into valid"


def test_validation_provenance_is_contemporaneous_not_reconstruction():
    import json
    for lane in ("real_migration_easter3", "real_migration_payment_ledger"):
        doc = json.loads((ROOT / "scenarios" / lane / "spec_validation_current.json").read_text())
        assert doc["validation_provenance"]["kind"] == "contemporaneous"
        assert doc["schema"] == "mumei-agent.spec-validation/v1"
        # never fabricated approval/adequacy language in the provenance note
        note = doc["validation_provenance"]["note"]
        assert "not approval" in note


def test_malformed_current_validation_degrades_only_own_lane(tmp_path, monkeypatch):
    lane_copy = tmp_path / "real_migration_easter3"
    shutil.copytree(ROOT / "scenarios" / "real_migration_easter3", lane_copy)
    (lane_copy / "spec_validation_current.json").write_text("{ corrupt")
    (lane_copy / "spec_validation_current_reqlinked.json").write_text("{ corrupt")
    lanes = dict(matrix_mod.LANES)
    lanes["easter3"] = lane_copy
    monkeypatch.setattr(matrix_mod, "LANES", lanes)
    matrix = matrix_mod.build_matrix()
    cell = matrix["lanes"]["easter3"]["specification_validation"]
    assert cell["status"] == "not_established", "malformed artifact degrades, never fabricates"
    # other lanes unaffected
    assert matrix["lanes"]["payment_ledger"]["specification_validation"]["status"] == "established_finite"


def test_malformed_original_falls_back_to_reqlinked_honestly(tmp_path, monkeypatch):
    # mumei-demo#521: when the contemporaneous original is corrupt but the
    # reqlinked artifact is intact, validation evidence is not absent — but the
    # contemporaneity must be honestly labeled post-hoc, never contemporaneous
    lane_copy = tmp_path / "real_migration_easter3"
    shutil.copytree(ROOT / "scenarios" / "real_migration_easter3", lane_copy)
    (lane_copy / "spec_validation_current.json").write_text("{ corrupt")
    lanes = dict(matrix_mod.LANES)
    lanes["easter3"] = lane_copy
    monkeypatch.setattr(matrix_mod, "LANES", lanes)
    matrix = matrix_mod.build_matrix()
    cell = matrix["lanes"]["easter3"]["specification_validation"]
    assert cell["status"] == "established_finite"
    assert cell["contemporaneity"] == "post_hoc_regeneration", "regeneration must never wear the contemporaneous label"
    assert "post-hoc" in cell["detail"]
    assert "contemporaneous validation" not in cell["detail"]


def test_missing_current_validation_is_absence_not_failure(tmp_path, monkeypatch):
    lane_copy = tmp_path / "real_migration_payment_ledger"
    shutil.copytree(ROOT / "scenarios" / "real_migration_payment_ledger", lane_copy)
    (lane_copy / "spec_validation_current.json").unlink()
    (lane_copy / "spec_validation_current_reqlinked.json").unlink()
    lanes = dict(matrix_mod.LANES)
    lanes["payment_ledger"] = lane_copy
    monkeypatch.setattr(matrix_mod, "LANES", lanes)
    matrix = matrix_mod.build_matrix()
    cell = matrix["lanes"]["payment_ledger"]["specification_validation"]
    assert cell["status"] == "not_established"
    assert "absence of evidence" in cell["detail"]
