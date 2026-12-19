from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path

import pytest

from scripts.run_semantic_gap_controls import (
    EVALUATORS,
    REPORT_SCHEMA,
    ControlInputError,
    evaluate_controls,
    main,
)

ROOT = Path(__file__).resolve().parents[1]
SCENARIO_DIR = ROOT / "scenarios" / "semantic_gap_controls"
FIXTURE_DIR = SCENARIO_DIR / "fixtures"
MANIFEST = FIXTURE_DIR / "controls.json"
DESIGN_DOC = ROOT / "docs" / "design" / "three-layer-specification-scenario.md"


def fixture(name: str) -> dict:
    return json.loads((FIXTURE_DIR / name).read_text(encoding="utf-8"))


def test_committed_suite_detects_every_registered_control(tmp_path: Path) -> None:
    output = tmp_path / "semantic_gap_controls.json"
    report = evaluate_controls(MANIFEST, output, DESIGN_DOC)

    assert report["schema_version"] == REPORT_SCHEMA
    assert report["summary"] == {
        "total": 6,
        "detected": 6,
        "not_detected": 0,
        "not_established": 0,
    }
    assert {control["status"] for control in report["controls"]} == {"detected"}
    assert {control["expected_detection_surface"] for control in report["controls"]} == {
        "canonical_contract_diff",
        "transformation_edge_status",
        "vacuity_or_cover_reachability",
        "bounded_profile_boundary",
        "dependency_freshness",
        "progress_resource_failure",
    }
    assert "adapter-level semantic-gap control evaluation only" in report["boundary"]
    assert report["reviewer_comprehension"]["status"] == "registered"
    assert report["three_layer_specification_scenario"]["status"] == "design_decomposed"
    assert json.loads(output.read_text(encoding="utf-8")) == report

    rendered = json.dumps(report, sort_keys=True)
    assert "result == x + 1" not in rendered
    assert "result >= 0" not in rendered


def test_runner_is_reproducible_and_replaces_only_regenerable_output(tmp_path: Path) -> None:
    output = tmp_path / "semantic_gap_controls.json"
    assert main([
        "--controls",
        str(MANIFEST),
        "--output",
        str(output),
        "--design-doc",
        str(DESIGN_DOC),
    ]) == 0
    first = output.read_bytes()
    assert main([
        "--controls",
        str(MANIFEST),
        "--output",
        str(output),
        "--design-doc",
        str(DESIGN_DOC),
    ]) == 0
    assert output.read_bytes() == first


@pytest.mark.parametrize(
    ("evaluator", "fixture_name"),
    [
        ("canonical_surface_diff", "canonical_surface_diff.json"),
        ("transformation_lowering_mismatch", "transformation_lowering_mismatch.json"),
        ("vacuity_unreachable_cover", "vacuity_unreachable_cover.json"),
        ("bounded_profile_escape", "bounded_profile_escape.json"),
        ("dependency_freshness_stale", "dependency_freshness_stale.json"),
        ("resource_exhaustion_no_progress", "resource_exhaustion_no_progress.json"),
    ],
)
def test_committed_negative_control_fixtures_are_positive_controls(evaluator: str, fixture_name: str) -> None:
    detected, evidence, _reason = EVALUATORS[evaluator](fixture(fixture_name))
    assert detected is True
    assert evidence


def test_canonical_surface_diff_mutation_to_same_contract_is_not_detected() -> None:
    data = fixture("canonical_surface_diff.json")
    data["canonical_contract"] = copy.deepcopy(data["surface_contract"])
    detected, evidence, _ = EVALUATORS["canonical_surface_diff"](data)
    assert detected is False
    assert evidence["differing_sections"] == []


def test_lowering_mismatch_mutation_to_same_obligation_is_not_detected() -> None:
    data = fixture("transformation_lowering_mismatch.json")
    data["lowered_obligation"] = copy.deepcopy(data["source_obligation"])
    detected, evidence, _ = EVALUATORS["transformation_lowering_mismatch"](data)
    assert detected is False
    assert evidence["differing_sections"] == []


def test_lowering_control_rejects_non_checked_equivalence_claims() -> None:
    data = fixture("transformation_lowering_mismatch.json")
    data["claimed_relation"]["status"] = "assumed"
    with pytest.raises(ControlInputError, match="checked equivalence"):
        EVALUATORS["transformation_lowering_mismatch"](data)


def test_vacuity_mutation_to_reachable_cover_is_not_detected() -> None:
    data = fixture("vacuity_unreachable_cover.json")
    data["cover_clauses"][0]["status"] = "reachable"
    detected, evidence, _ = EVALUATORS["vacuity_unreachable_cover"](data)
    assert detected is False
    assert evidence["unreachable_cover_labels"] == []


def test_bounded_profile_escape_mutation_to_valid_probe_is_not_detected() -> None:
    data = fixture("bounded_profile_escape.json")
    data["outside_profile_probe"]["postcondition_holds"] = True
    detected, _evidence, _ = EVALUATORS["bounded_profile_escape"](data)
    assert detected is False


def test_bounded_profile_escape_correctly_scoped_claim_is_not_detected() -> None:
    data = fixture("bounded_profile_escape.json")
    data["finite_replay_claim"]["scope"] = "bounded_profile"
    detected, evidence, _ = EVALUATORS["bounded_profile_escape"](data)
    assert detected is False
    assert evidence["finite_replay_claim_scope"] == "bounded_profile"


def test_bounded_profile_rejects_non_finite_numeric_input() -> None:
    data = fixture("bounded_profile_escape.json")
    data["outside_profile_probe"]["input"]["x"] = float("nan")
    with pytest.raises(ControlInputError, match="must be finite"):
        EVALUATORS["bounded_profile_escape"](data)


def test_bounded_profile_probe_inside_declared_domain_fails_closed() -> None:
    data = fixture("bounded_profile_escape.json")
    data["outside_profile_probe"]["input"]["x"] = 255
    with pytest.raises(ControlInputError, match="inside the declared bounded profile"):
        EVALUATORS["bounded_profile_escape"](data)


def test_dependency_freshness_mutation_to_current_bytes_is_not_detected() -> None:
    data = fixture("dependency_freshness_stale.json")
    for dependency in data["dependency_closure"]:
        dependency["current_sha256"] = dependency["certified_sha256"]
    detected, evidence, _ = EVALUATORS["dependency_freshness_stale"](data)
    assert detected is False
    assert evidence["stale_dependencies"] == []


def test_resource_exhaustion_mutation_to_normal_completion_is_not_detected() -> None:
    data = fixture("resource_exhaustion_no_progress.json")
    data["execution"]["outcome"] = "normal_completion"
    data["execution"]["normal_termination"] = True
    detected, _evidence, _ = EVALUATORS["resource_exhaustion_no_progress"](data)
    assert detected is False


def copy_fixture_tree(tmp_path: Path) -> Path:
    target = tmp_path / "fixtures"
    shutil.copytree(FIXTURE_DIR, target)
    return target


def test_manifest_rejects_surface_evaluator_mismatch(tmp_path: Path) -> None:
    fixtures = copy_fixture_tree(tmp_path)
    manifest_path = fixtures / "controls.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["controls"][0]["expected_detection_surface"] = "dependency_freshness"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ControlInputError, match="expected_detection_surface"):
        evaluate_controls(manifest_path, tmp_path / "report.json", DESIGN_DOC)
    assert not (tmp_path / "report.json").exists()


def test_manifest_rejects_duplicate_control_ids(tmp_path: Path) -> None:
    fixtures = copy_fixture_tree(tmp_path)
    manifest_path = fixtures / "controls.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["controls"][1]["id"] = manifest["controls"][0]["id"]
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ControlInputError, match="duplicate control id"):
        evaluate_controls(manifest_path, tmp_path / "report.json", DESIGN_DOC)


def test_fixture_path_traversal_fails_closed(tmp_path: Path) -> None:
    fixtures = copy_fixture_tree(tmp_path)
    manifest_path = fixtures / "controls.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["controls"][0]["fixture"] = "../controls.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ControlInputError, match="strict relative path"):
        evaluate_controls(manifest_path, tmp_path / "report.json", DESIGN_DOC)


def test_fixture_symlink_component_fails_closed(tmp_path: Path) -> None:
    fixtures = copy_fixture_tree(tmp_path)
    (fixtures / "canonical_surface_diff.json").unlink()
    (fixtures / "canonical_surface_diff.json").symlink_to(fixtures / "vacuity_unreachable_cover.json")

    with pytest.raises(ControlInputError, match="symlink component"):
        evaluate_controls(fixtures / "controls.json", tmp_path / "report.json", DESIGN_DOC)


def test_duplicate_json_object_keys_fail_closed(tmp_path: Path) -> None:
    fixtures = copy_fixture_tree(tmp_path)
    canonical_path = fixtures / "canonical_surface_diff.json"
    canonical_path.write_text(
        '{"surface_contract": {}, "surface_contract": {}, "canonical_contract": {}}',
        encoding="utf-8",
    )

    with pytest.raises(ControlInputError, match="duplicate JSON object key"):
        evaluate_controls(fixtures / "controls.json", tmp_path / "report.json", DESIGN_DOC)


def test_manifest_rejects_unsupported_control_fields(tmp_path: Path) -> None:
    fixtures = copy_fixture_tree(tmp_path)
    manifest_path = fixtures / "controls.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["controls"][0]["reviewer_note"] = "unschemaed drift"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ControlInputError, match="unsupported fields"):
        evaluate_controls(manifest_path, tmp_path / "report.json", DESIGN_DOC)


def test_manifest_rejects_unsupported_top_level_fields(tmp_path: Path) -> None:
    fixtures = copy_fixture_tree(tmp_path)
    manifest_path = fixtures / "controls.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["approval"] = "not-a-proof-field"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ControlInputError, match="unsupported fields"):
        evaluate_controls(manifest_path, tmp_path / "report.json", DESIGN_DOC)


def test_reviewer_rubric_rejects_unsupported_top_level_fields(tmp_path: Path) -> None:
    fixtures = copy_fixture_tree(tmp_path)
    rubric_path = fixtures / "reviewer_comprehension_rubric.json"
    rubric = json.loads(rubric_path.read_text(encoding="utf-8"))
    rubric["passing_score"] = "rubber-stamp"
    rubric_path.write_text(json.dumps(rubric), encoding="utf-8")

    with pytest.raises(ControlInputError, match="rubric has unsupported fields"):
        evaluate_controls(fixtures / "controls.json", tmp_path / "report.json", DESIGN_DOC)


def test_reviewer_rubric_rejects_duplicate_dimensions(tmp_path: Path) -> None:
    fixtures = copy_fixture_tree(tmp_path)
    rubric_path = fixtures / "reviewer_comprehension_rubric.json"
    rubric = json.loads(rubric_path.read_text(encoding="utf-8"))
    rubric["dimensions"][1]["id"] = rubric["dimensions"][0]["id"]
    rubric_path.write_text(json.dumps(rubric), encoding="utf-8")

    with pytest.raises(ControlInputError, match="duplicate rubric dimension"):
        evaluate_controls(fixtures / "controls.json", tmp_path / "report.json", DESIGN_DOC)


def test_reviewer_rubric_requires_all_comprehension_dimensions(tmp_path: Path) -> None:
    fixtures = copy_fixture_tree(tmp_path)
    rubric_path = fixtures / "reviewer_comprehension_rubric.json"
    rubric = json.loads(rubric_path.read_text(encoding="utf-8"))
    rubric["dimensions"] = [
        dimension
        for dimension in rubric["dimensions"]
        if dimension["id"] != "evidence_freshness"
    ]
    rubric_path.write_text(json.dumps(rubric), encoding="utf-8")

    with pytest.raises(ControlInputError, match="evidence_freshness"):
        evaluate_controls(fixtures / "controls.json", tmp_path / "report.json", DESIGN_DOC)


def test_undetected_control_exits_nonzero_but_writes_machine_readable_report(tmp_path: Path) -> None:
    fixtures = copy_fixture_tree(tmp_path)
    canonical_path = fixtures / "canonical_surface_diff.json"
    canonical = json.loads(canonical_path.read_text(encoding="utf-8"))
    canonical["canonical_contract"] = canonical["surface_contract"]
    canonical_path.write_text(json.dumps(canonical), encoding="utf-8")
    output = tmp_path / "semantic_gap_controls.json"

    result = main([
        "--controls",
        str(fixtures / "controls.json"),
        "--output",
        str(output),
        "--design-doc",
        str(DESIGN_DOC),
    ])

    assert result == 1
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["summary"]["detected"] == 5
    assert report["summary"]["not_detected"] == 1
    assert report["controls"][0]["id"] == "canonical_surface_diff"
    assert report["controls"][0]["status"] == "not_detected"


def test_output_symlink_is_refused(tmp_path: Path) -> None:
    target = tmp_path / "target.json"
    target.write_text("{}", encoding="utf-8")
    output = tmp_path / "semantic_gap_controls.json"
    output.symlink_to(target)

    with pytest.raises(ControlInputError, match="symlink"):
        evaluate_controls(MANIFEST, output, DESIGN_DOC)
    assert target.read_text(encoding="utf-8") == "{}"


def test_design_document_must_include_all_three_layers_and_slice(tmp_path: Path) -> None:
    broken = tmp_path / "broken-design.md"
    broken.write_text("# incomplete\n", encoding="utf-8")

    with pytest.raises(ControlInputError, match="missing required headings"):
        evaluate_controls(MANIFEST, tmp_path / "report.json", broken)
