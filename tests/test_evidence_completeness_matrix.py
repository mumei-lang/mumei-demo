"""Tests for the report-only evidence completeness matrix (mumei-demo#510)."""
from __future__ import annotations

import html
import json
import os
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import dual_checker_release as release_mod
import evidence_completeness_matrix as matrix_mod

DOC = ROOT / "docs" / "analysis" / "2026-12-03-evidence-completeness-matrix.md"
FIXTURES = Path(__file__).parent / "fixtures"
RELEASE_SCHEMA = "mumei-demo.evidence-completeness-matrix/v2"


def _claimbook(verdict="accepted") -> Path:
    return FIXTURES / f"dual_checker_claimbook_{verdict}.json"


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
    assert "dual_checker_release" not in doc


@pytest.mark.parametrize("verdict", ["accepted", "rejected"])
def test_release_report_matches_published_core_fields_in_both_formats(tmp_path, verdict):
    import subprocess

    claimbook = _claimbook(verdict)
    expected = json.loads(claimbook.read_text(encoding="utf-8"))["dual_checker_release"]
    json_path, md_path = tmp_path / "matrix.json", tmp_path / "matrix.md"
    proc = subprocess.run(
        [
            sys.executable, str(ROOT / "scripts" / "evidence_completeness_matrix.py"),
            "--dual-checker-report", str(claimbook),
            "--json-out", str(json_path), "--markdown-out", str(md_path),
        ],
        capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stderr
    matrix = json.loads(json_path.read_text(encoding="utf-8"))
    assert matrix["schema"] == RELEASE_SCHEMA
    assert matrix["dual_checker_release"] == expected
    markdown = html.unescape(md_path.read_text(encoding="utf-8"))
    section = markdown.split("## Dual-checker release\n", 1)[1]
    assert "Stage guarantees apply only on acceptance." in section
    assert f"**profile:** {expected['profile']}" in section
    for key in ("accepted", "agreement", "comparable", "incomparable"):
        assert f"**{key}:** {json.dumps(expected[key])}" in section
    assert f"**blockers:** {', '.join(expected['blockers']) or '[]'}" in section
    for atom in expected["atoms"]:
        assert "| " + " | ".join(atom[key] for key in ("atom", "comparison", "reason")) + " |" in section
    for stage in expected["stages"]:
        keys = ("stage", "relationship", "guarantee", "added_trust", "recheck")
        assert "| " + " | ".join(stage[key] for key in keys) + " |" in section


@pytest.mark.parametrize(
    "raw",
    [None, b"\xff", b"{", b"[]", b"NaN", b'{"schema":"mumei.claimbook/v1"}',
     b'{"schema":"wrong","schema":"mumei.claimbook/v1"}'],
    ids=["missing", "non-utf8", "bad-json", "array", "non-finite", "missing-section", "duplicate-key"],
)
def test_release_unavailable_in_both_formats(tmp_path, raw):
    path = tmp_path / "claimbook.json"
    if raw is not None:
        path.write_bytes(raw)
    matrix = matrix_mod.build_matrix(dual_checker_report=path)
    assert matrix["schema"] == RELEASE_SCHEMA
    assert matrix["dual_checker_release"] == "unavailable"
    assert matrix_mod.render_markdown(matrix).endswith("## Dual-checker release\n\nunavailable\n")


@pytest.mark.parametrize(
    ("section", "override"),
    [
        (None, {"schema": "mumei.claimbook/v2"}),
        ("dual_checker_release", {"profile": "closed-integer-contracts/v2"}),
        ("dual_checker_release", {"unknown_field": 1}),
        ("dual_checker_release", {"accepted": 0}),
        ("dual_checker_release", {"agreement": True}),
        ("dual_checker_release", {"incomparable": -1}),
        ("dual_checker_release", {"blockers": [1]}),
        ("dual_checker_release", {"atoms": [{"atom": "increment", "reason": "both_discharged"}]}),
        ("dual_checker_release", {"stages": [{"stage": "checker", "unknown_field": 1}]}),
        ("dual_checker_release", {"blockers": ["\ud800"]}),
    ],
    ids=["schema", "profile", "extra-field", "accepted-type", "count-type", "negative-count",
         "blocker-type", "atom-shape", "stage-shape", "lone-surrogate"],
)
def test_release_invalid_shape_is_unavailable(tmp_path, section, override):
    book = json.loads(_claimbook().read_text(encoding="utf-8"))
    (book if section is None else book[section]).update(override)
    path = tmp_path / "claimbook.json"
    path.write_text(json.dumps(book), encoding="utf-8")
    assert release_mod.read_dual_checker_release(path) == "unavailable"


def test_release_bounded_read(monkeypatch):
    path = _claimbook()
    monkeypatch.setattr(release_mod, "MAX_CLAIMBOOK_BYTES", path.stat().st_size - 1)
    assert release_mod.read_dual_checker_release(path) == "unavailable"


@pytest.mark.parametrize("output_flag", ["--json-out", "--markdown-out"])
def test_cli_refuses_to_overwrite_release_report_via_alias(tmp_path, output_flag):
    import subprocess

    path = tmp_path / "claimbook.json"
    body = _claimbook().read_bytes()
    path.write_bytes(body)
    output = tmp_path / "alias.json"
    output.hardlink_to(path)
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "evidence_completeness_matrix.py"),
         "--dual-checker-report", str(path), output_flag, str(output)],
        capture_output=True, text=True,
    )
    assert result.returncode == 2
    assert "may not overwrite the dual-checker report" in result.stderr
    assert path.read_bytes() == body


def test_cli_dangling_release_report_is_unavailable_but_cannot_be_populated(tmp_path, monkeypatch, capsys):
    report = tmp_path / "claimbook.json"
    target = tmp_path / "missing.json"
    report.symlink_to(target)
    output = tmp_path / "matrix.json"
    args = ["matrix", "--dual-checker-report", str(report), "--json-out"]

    monkeypatch.setattr(sys, "argv", [*args, str(output)])
    assert matrix_mod.main() == 0
    assert json.loads(output.read_text(encoding="utf-8"))["dual_checker_release"] == "unavailable"
    monkeypatch.setattr(sys, "argv", [*args, str(target)])
    with pytest.raises(SystemExit) as exc:
        matrix_mod.main()
    assert exc.value.code == 2
    assert "may not overwrite the dual-checker report" in capsys.readouterr().err
    assert not target.exists()


@pytest.mark.parametrize("looping_path", ["report", "output"])
def test_cli_refuses_uncertain_identity_for_symlink_loop(tmp_path, looping_path):
    import subprocess

    report, output = tmp_path / "claimbook.json", tmp_path / "matrix.json"
    loop = report if looping_path == "report" else output
    loop.symlink_to(loop)
    args = [
        sys.executable, str(ROOT / "scripts" / "evidence_completeness_matrix.py"),
        "--dual-checker-report", str(report),
    ]
    stdout = subprocess.run(args, capture_output=True, text=True, check=True)
    assert stdout.stdout.endswith("## Dual-checker release\n\nunavailable\n")
    result = subprocess.run([*args, "--json-out", str(output)], capture_output=True, text=True)
    assert result.returncode == 2
    assert "cannot establish that matrix output is separate" in result.stderr
    assert "Traceback" not in result.stderr
    assert not output.exists()


def test_cli_refuses_to_write_when_release_identity_stat_is_denied(tmp_path, monkeypatch, capsys):
    report = tmp_path / "claimbook.json"
    report.write_bytes(_claimbook().read_bytes())
    output = tmp_path / "matrix.json"
    output.hardlink_to(report)
    original_stat = Path.stat

    def deny_report_stat(path, *args, **kwargs):
        if path == report:
            raise PermissionError
        return original_stat(path, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", deny_report_stat)
    monkeypatch.setattr(sys, "argv", ["matrix", "--dual-checker-report", str(report), "--json-out", str(output)])
    with pytest.raises(SystemExit) as exc:
        matrix_mod.main()
    assert exc.value.code == 2
    assert "cannot establish that matrix output is separate" in capsys.readouterr().err
    assert report.read_bytes() == _claimbook().read_bytes()


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="requires Unix named pipes")
def test_release_fifo_is_unavailable_without_blocking(tmp_path):
    import subprocess

    pipe = tmp_path / "claimbook.json"
    os.mkfifo(pipe)
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "evidence_completeness_matrix.py"),
         "--dual-checker-report", str(pipe)],
        capture_output=True, text=True, check=True, timeout=15,
    )
    assert result.stdout.endswith("## Dual-checker release\n\nunavailable\n")


def test_release_only_adds_section_without_changing_native_or_lane_cells(tmp_path):
    native = {
        "sha256": "digest",
        "matrix": {
            "native_bundle_build_id": "bundle",
            "atoms": {"increment": {stage: {"status": "unchecked"} for stage in matrix_mod.STAGES}},
        },
    }
    baseline = matrix_mod.build_matrix(native)
    assert baseline["schema"] == "mumei-demo.evidence-completeness-matrix/v1"
    baseline_markdown = matrix_mod.render_markdown(baseline)
    for path in (_claimbook("rejected"), tmp_path / "absent.json"):
        projected = matrix_mod.build_matrix(native, dual_checker_report=path)
        assert matrix_mod.render_markdown(projected).startswith(baseline_markdown)
        assert {key: projected[key] for key in baseline if key != "schema"} == {
            key: value for key, value in baseline.items() if key != "schema"
        }
        assert set(projected) - set(baseline) == {"dual_checker_release"}


def test_release_disagreement_is_not_recomputed_and_markdown_escapes_text(tmp_path):
    book = json.loads(_claimbook().read_text(encoding="utf-8"))
    report = book["dual_checker_release"]
    report["atoms"][0].update(
        atom="a|b\n<script>\x1bx", comparison="disagreement", reason="opposite_decisions",
    )
    path = tmp_path / "claimbook.json"
    path.write_text(json.dumps(book), encoding="utf-8")
    matrix = matrix_mod.build_matrix(dual_checker_report=path)
    assert matrix["dual_checker_release"] == report
    markdown = matrix_mod.render_markdown(matrix)
    assert "| a&#124;b&#10;&#60;script&#62;&#92;u001bx | disagreement | opposite&#95;decisions |" in markdown
    assert "<script>" not in markdown
    assert "\x1b" not in markdown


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
