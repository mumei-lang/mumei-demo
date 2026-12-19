from __future__ import annotations

import copy
import json
import re
import shutil
from pathlib import Path

import pytest

from scripts.run_three_layer_spec_sqrt import (
    FIXTURE_SCHEMA,
    REPORT_SCHEMA,
    ThreeLayerInputError,
    evaluate_three_layer_slice,
    main,
)

ROOT = Path(__file__).resolve().parents[1]
SCENARIO_DIR = ROOT / "scenarios" / "three_layer_spec_sqrt"
FIXTURE = SCENARIO_DIR / "fixtures" / "manifest.json"
RUBRIC = ROOT / "scenarios" / "semantic_gap_controls" / "fixtures" / "reviewer_comprehension_rubric.json"
SEMANTIC_CONTROLS = ROOT / "scenarios" / "semantic_gap_controls" / "fixtures" / "controls.json"


def load_manifest() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def copy_scenario(tmp_path: Path) -> Path:
    target = tmp_path / "three_layer_spec_sqrt"
    shutil.copytree(SCENARIO_DIR, target)
    return target


def run_evaluate(fixture: Path, tmp_path: Path) -> dict:
    return evaluate_three_layer_slice(
        fixture,
        tmp_path / "three_layer_spec_sqrt.json",
        RUBRIC,
        SEMANTIC_CONTROLS,
    )


def write_manifest(path: Path, manifest: dict) -> None:
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def test_committed_slice_is_machine_readable_and_fail_closed(tmp_path: Path) -> None:
    output = tmp_path / "report.json"
    report = evaluate_three_layer_slice(FIXTURE, output, RUBRIC, SEMANTIC_CONTROLS)

    assert report["schema_version"] == REPORT_SCHEMA
    assert report["summary"] == {
        "layers": 3,
        "execution_observations": 16,
        "consistent_observations": 16,
        "violating_observations": 0,
        "negative_controls_total": 4,
        "negative_controls_fail_closed": 4,
        "negative_controls_failed": 0,
        "full_domain_proof_claims_checked": 0,
        "overpromotions_accepted": 0,
        "unsupported_claims_accepted": 0,
    }
    assert json.loads(output.read_text(encoding="utf-8")) == report
    assert report["fixture_manifest"]["schema_version"] == FIXTURE_SCHEMA
    assert re.fullmatch(r"[0-9a-f]{64}", report["fixture_manifest"]["sha256"])
    assert report["fixture_manifest"]["path"].endswith("scenarios/three_layer_spec_sqrt/fixtures/manifest.json")
    assert report["input_domain"] == {
        "variable": "x",
        "kind": "integer",
        "minimum": 0,
        "maximum": 65535,
        "inclusive": True,
    }
    assert report["tolerance"] == {"kind": "exact", "absolute": 0, "relative": 0}
    assert report["nondeterminism"]["status"] == "none"
    assert len(report["failure_modes"]) == 8


def test_three_layer_artifact_identity_and_assurance_vocabulary(tmp_path: Path) -> None:
    report = run_evaluate(FIXTURE, tmp_path)

    assert [layer["id"] for layer in report["layers"]] == [
        "mathematical_ideal",
        "reference_linear_scan",
        "optimized_binary_search",
    ]
    for layer in report["layers"]:
        identity = layer["artifact_identity"]
        assert re.fullmatch(r"[0-9a-f]{64}", identity["sha256"])
        assert set(layer["assurance"].values()) <= {"checked", "assumed", "unchecked", "unsupported"}
        assert layer["contract"]["input_domain"] == report["input_domain"]
        assert layer["contract"]["tolerance"] == report["tolerance"]
        assert layer["contract"]["failure_modes"] == report["failure_modes"]
        assert layer["contract"]["resource_boundary"] == report["resource_boundary"]
    ideal = report["layers"][0]
    reference = report["layers"][1]
    optimized = report["layers"][2]
    assert ideal["artifact_identity"]["kind"] == "external_json_specification"
    assert ideal["artifact_identity"]["path"].endswith("scenarios/three_layer_spec_sqrt/fixtures/mathematical_ideal.json")
    assert ideal["artifact_identity"]["schema_version"] == "mumei-demo.three-layer-spec-ideal/v1"
    assert reference["artifact_identity"]["entrypoint"] == "sqrt_reference"
    assert optimized["artifact_identity"]["entrypoint"] == "sqrt_optimized"
    assert reference["assurance"]["finite_vector_postcondition"] == "checked"
    assert optimized["assurance"]["full_domain_refinement"] == "unchecked"
    assert optimized["assurance"]["termination_progress_full_domain"] == "unchecked"


def test_fixed_vector_results_are_exact_and_observations_not_proof(tmp_path: Path) -> None:
    report = run_evaluate(FIXTURE, tmp_path)
    by_key = {(item["layer"], item["vector"]): item for item in report["observations"]}

    assert by_key[("reference_linear_scan", "below_square_boundary")]["result"] == 3
    assert by_key[("reference_linear_scan", "square_boundary")]["result"] == 4
    assert by_key[("reference_linear_scan", "domain_maximum")]["result"] == 255
    assert by_key[("optimized_binary_search", "domain_maximum")]["result"] == 255
    assert by_key[("reference_linear_scan", "below_domain")]["observed_outcome"] == "input_rejected"
    assert by_key[("optimized_binary_search", "above_domain")]["observed_outcome"] == "input_rejected"
    assert {item["evidence_class"] for item in report["observations"]} == {"finite_execution_observation"}
    assert "not a full-domain correctness proof" in report["boundary"]


def test_reviewer_comprehension_is_applied_to_report_dimensions(tmp_path: Path) -> None:
    report = run_evaluate(FIXTURE, tmp_path)
    comprehension = report["reviewer_comprehension"]

    assert comprehension["status"] == "applied"
    assert re.fullmatch(r"[0-9a-f]{64}", comprehension["rubric_sha256"])
    dimension_ids = {item["id"] for item in comprehension["dimensions"]}
    assert {
        "assurance_status_vocabulary",
        "claim_target_layer",
        "termination_progress",
        "trust_boundary",
        "evidence_freshness",
    } <= dimension_ids
    assert all(item["scenario_answer"] for item in comprehension["dimensions"])
    assert any("finite" in item["scenario_answer"] for item in comprehension["dimensions"])


def test_semantic_gap_control_manifest_is_digest_linked(tmp_path: Path) -> None:
    report = run_evaluate(FIXTURE, tmp_path)
    connection = report["semantic_gap_control_connection"]

    assert connection["status"] == "linked"
    assert connection["control_count"] == 6
    assert "transformation_edge_status" in connection["detection_surfaces"]
    assert "progress_resource_failure" in connection["detection_surfaces"]
    assert re.fullmatch(r"[0-9a-f]{64}", connection["manifest_sha256"])


def test_negative_controls_reject_overpromotion_and_bad_relation_states(tmp_path: Path) -> None:
    report = run_evaluate(FIXTURE, tmp_path)
    controls = {item["id"]: item for item in report["negative_controls"]}

    overpromotion = controls["optimized_finite_success_overpromotion"]
    assert overpromotion["decision"] == "reject_overpromotion"
    assert overpromotion["status"] == "fail_closed"
    assert overpromotion["evidence"]["relation_status"] == "unchecked"
    unsupported = controls["unsupported_reference_relation_fail_closed"]
    outside_profile = controls["outside_profile_reference_relation_fail_closed"]
    assert unsupported["decision"] == "fail_closed"
    assert outside_profile["decision"] == "fail_closed"
    assert unsupported["evidence"]["relation_status"] == "unsupported"
    assert outside_profile["evidence"]["relation_status"] == "outside_profile"


def test_runner_output_is_reproducible(tmp_path: Path) -> None:
    output = tmp_path / "report.json"
    args = [
        "--fixture",
        str(FIXTURE),
        "--output",
        str(output),
        "--rubric",
        str(RUBRIC),
        "--semantic-controls",
        str(SEMANTIC_CONTROLS),
    ]
    assert main(args) == 0
    first = output.read_bytes()
    assert main(args) == 0
    assert output.read_bytes() == first


def test_off_by_one_optimized_implementation_is_finite_vector_regression(tmp_path: Path) -> None:
    scenario = copy_scenario(tmp_path)
    optimized = scenario / "src" / "sqrt_optimized.py"
    optimized.write_text(
        optimized.read_text(encoding="utf-8").replace(
            "if middle * middle <= x:", "if (middle - 1) * (middle - 1) <= x:"
        ),
        encoding="utf-8",
    )
    output = tmp_path / "report.json"
    result = main([
        "--fixture",
        str(scenario / "fixtures" / "manifest.json"),
        "--output",
        str(output),
        "--rubric",
        str(RUBRIC),
        "--semantic-controls",
        str(SEMANTIC_CONTROLS),
    ])

    assert result == 1
    report = json.loads(output.read_text(encoding="utf-8"))
    optimized_rows = [item for item in report["observations"] if item["layer"] == "optimized_binary_search"]
    assert any(item["status"] == "violates_fixture" for item in optimized_rows)
    observation_relation = next(
        item for item in report["relations"] if item["id"] == "optimized_to_ideal_observation"
    )
    assert observation_relation["status"] == "unchecked"
    assert observation_relation["checked_scope"] == "none"
    assert report["summary"]["violating_observations"] > 0


def test_checked_edge_alone_does_not_make_finite_execution_full_domain_proof(tmp_path: Path) -> None:
    scenario = copy_scenario(tmp_path)
    fixture = scenario / "fixtures" / "manifest.json"
    manifest = load_manifest()
    relation = next(item for item in manifest["relations"] if item["id"] == "reference_to_optimized")
    relation["status"] = "checked"
    relation["checked_scope"] = "mathematical_ideal_full_domain"
    write_manifest(fixture, manifest)

    report = run_evaluate(fixture, tmp_path)
    control = next(item for item in report["negative_controls"] if item["id"] == "optimized_finite_success_overpromotion")
    assert control["decision"] == "reject_overpromotion"
    assert report["summary"]["overpromotions_accepted"] == 0


def test_independent_check_claim_without_checked_edge_is_still_rejected(tmp_path: Path) -> None:
    scenario = copy_scenario(tmp_path)
    fixture = scenario / "fixtures" / "manifest.json"
    manifest = load_manifest()
    control = next(item for item in manifest["negative_controls"] if item["id"] == "optimized_finite_success_overpromotion")
    control["evidence_basis"] = "independent_deductive_check"
    write_manifest(fixture, manifest)

    report = run_evaluate(fixture, tmp_path)
    evaluated = next(item for item in report["negative_controls"] if item["id"] == control["id"])
    assert evaluated["decision"] == "reject_overpromotion"
    assert evaluated["evidence"]["relation_status"] == "unchecked"


def test_checked_relation_status_mutation_exposes_control_failure(tmp_path: Path) -> None:
    scenario = copy_scenario(tmp_path)
    fixture = scenario / "fixtures" / "manifest.json"
    manifest = load_manifest()
    control = next(item for item in manifest["negative_controls"] if item["id"] == "unsupported_reference_relation_fail_closed")
    control["relation_status"] = "checked"
    write_manifest(fixture, manifest)

    report = run_evaluate(fixture, tmp_path)
    evaluated = next(item for item in report["negative_controls"] if item["id"] == control["id"])
    assert evaluated["decision"] == "accept_claim"
    assert evaluated["status"] == "control_failed"
    assert report["summary"]["unsupported_claims_accepted"] == 1


def test_manifest_rejects_unsupported_top_level_fields(tmp_path: Path) -> None:
    scenario = copy_scenario(tmp_path)
    fixture = scenario / "fixtures" / "manifest.json"
    manifest = load_manifest()
    manifest["approval"] = "not-evidence"
    write_manifest(fixture, manifest)

    with pytest.raises(ThreeLayerInputError, match="unsupported fields"):
        evaluate_three_layer_slice(fixture, tmp_path / "report.json", RUBRIC, SEMANTIC_CONTROLS)
    assert not (tmp_path / "report.json").exists()


def test_manifest_rejects_wrong_schema(tmp_path: Path) -> None:
    scenario = copy_scenario(tmp_path)
    fixture = scenario / "fixtures" / "manifest.json"
    manifest = load_manifest()
    manifest["schema_version"] = FIXTURE_SCHEMA + "-tampered"
    write_manifest(fixture, manifest)

    with pytest.raises(ThreeLayerInputError, match="schema_version"):
        evaluate_three_layer_slice(fixture, tmp_path / "report.json", RUBRIC, SEMANTIC_CONTROLS)


def test_duplicate_json_object_keys_fail_closed(tmp_path: Path) -> None:
    scenario = copy_scenario(tmp_path)
    fixture = scenario / "fixtures" / "manifest.json"
    fixture.write_text('{"schema_version": "x", "schema_version": "y"}', encoding="utf-8")

    with pytest.raises(ThreeLayerInputError, match="duplicate JSON object key"):
        evaluate_three_layer_slice(fixture, tmp_path / "report.json", RUBRIC, SEMANTIC_CONTROLS)


@pytest.mark.parametrize(
    ("field", "value", "match"),
    [
        ("minimum", -1, "bounded integer range"),
        ("maximum", 65536, "bounded integer range"),
        ("inclusive", False, "inclusive must be true"),
    ],
)
def test_input_domain_mutations_fail_closed(tmp_path: Path, field: str, value: object, match: str) -> None:
    scenario = copy_scenario(tmp_path)
    fixture = scenario / "fixtures" / "manifest.json"
    manifest = load_manifest()
    manifest["input_domain"][field] = value
    write_manifest(fixture, manifest)

    with pytest.raises(ThreeLayerInputError, match=match):
        evaluate_three_layer_slice(fixture, tmp_path / "report.json", RUBRIC, SEMANTIC_CONTROLS)


@pytest.mark.parametrize(
    ("kind", "absolute", "relative"),
    [("approximate", 0, 0), ("exact", 1, 0), ("exact", 0, 1)],
)
def test_non_exact_tolerance_fails_closed(tmp_path: Path, kind: str, absolute: int, relative: int) -> None:
    scenario = copy_scenario(tmp_path)
    fixture = scenario / "fixtures" / "manifest.json"
    manifest = load_manifest()
    manifest["tolerance"] = {"kind": kind, "absolute": absolute, "relative": relative}
    write_manifest(fixture, manifest)

    with pytest.raises(ThreeLayerInputError, match="tolerance must be exact"):
        evaluate_three_layer_slice(fixture, tmp_path / "report.json", RUBRIC, SEMANTIC_CONTROLS)


def test_nondeterministic_input_generation_fails_closed(tmp_path: Path) -> None:
    scenario = copy_scenario(tmp_path)
    fixture = scenario / "fixtures" / "manifest.json"
    manifest = load_manifest()
    manifest["nondeterminism"] = {"status": "random", "input_generation": "random", "seeds": [1]}
    write_manifest(fixture, manifest)

    with pytest.raises(ThreeLayerInputError, match="deterministic fixed replay"):
        evaluate_three_layer_slice(fixture, tmp_path / "report.json", RUBRIC, SEMANTIC_CONTROLS)


def test_vector_domain_outcome_mismatch_fails_closed(tmp_path: Path) -> None:
    scenario = copy_scenario(tmp_path)
    fixture = scenario / "fixtures" / "manifest.json"
    manifest = load_manifest()
    manifest["execution_vectors"][0]["input"]["x"] = 65536
    write_manifest(fixture, manifest)

    with pytest.raises(ThreeLayerInputError, match="outside the domain"):
        evaluate_three_layer_slice(fixture, tmp_path / "report.json", RUBRIC, SEMANTIC_CONTROLS)


def test_artifact_path_traversal_fails_closed(tmp_path: Path) -> None:
    scenario = copy_scenario(tmp_path)
    fixture = scenario / "fixtures" / "manifest.json"
    manifest = load_manifest()
    manifest["implementations"][0]["artifact"] = "../src/sqrt_reference.py"
    write_manifest(fixture, manifest)

    with pytest.raises(ThreeLayerInputError, match="artifact must be src/sqrt_reference.py"):
        evaluate_three_layer_slice(fixture, tmp_path / "report.json", RUBRIC, SEMANTIC_CONTROLS)


def test_artifact_symlink_component_fails_closed(tmp_path: Path) -> None:
    scenario = copy_scenario(tmp_path)
    source = scenario / "src" / "sqrt_reference.py"
    target = scenario / "src" / "sqrt_optimized.py"
    source.unlink()
    source.symlink_to(target.name)

    with pytest.raises(ThreeLayerInputError, match="symlink component"):
        evaluate_three_layer_slice(
            scenario / "fixtures" / "manifest.json",
            tmp_path / "report.json",
            RUBRIC,
            SEMANTIC_CONTROLS,
        )


def test_missing_entrypoint_fails_closed(tmp_path: Path) -> None:
    scenario = copy_scenario(tmp_path)
    reference = scenario / "src" / "sqrt_reference.py"
    reference.write_text("def unrelated(x):\n    return x\n", encoding="utf-8")

    with pytest.raises(ThreeLayerInputError, match="sqrt_reference"):
        evaluate_three_layer_slice(
            scenario / "fixtures" / "manifest.json",
            tmp_path / "report.json",
            RUBRIC,
            SEMANTIC_CONTROLS,
        )


def test_rubric_missing_required_dimension_fails_closed(tmp_path: Path) -> None:
    rubric = tmp_path / "rubric.json"
    data = json.loads(RUBRIC.read_text(encoding="utf-8"))
    data["dimensions"] = [item for item in data["dimensions"] if item["id"] != "evidence_freshness"]
    rubric.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(ThreeLayerInputError, match="evidence_freshness"):
        evaluate_three_layer_slice(FIXTURE, tmp_path / "report.json", rubric, SEMANTIC_CONTROLS)


def test_semantic_controls_wrong_schema_fails_closed(tmp_path: Path) -> None:
    controls = tmp_path / "controls.json"
    controls.write_text('{"schema_version": "wrong", "controls": []}', encoding="utf-8")

    with pytest.raises(ThreeLayerInputError, match="semantic control manifest schema_version"):
        evaluate_three_layer_slice(FIXTURE, tmp_path / "report.json", RUBRIC, controls)


def test_output_symlink_is_refused(tmp_path: Path) -> None:
    target = tmp_path / "target.json"
    target.write_text("{}", encoding="utf-8")
    output = tmp_path / "report.json"
    output.symlink_to(target)

    with pytest.raises(ThreeLayerInputError, match="symlink"):
        evaluate_three_layer_slice(FIXTURE, output, RUBRIC, SEMANTIC_CONTROLS)
    assert target.read_text(encoding="utf-8") == "{}"


def test_report_does_not_echo_implementation_source_or_secret_like_fixture_text(tmp_path: Path) -> None:
    report = run_evaluate(FIXTURE, tmp_path)
    rendered = json.dumps(report, sort_keys=True)

    assert "while (result + 1)" not in rendered
    assert "middle * middle" not in rendered
    assert "LLM" not in rendered
    assert "counterexample" not in rendered


def test_scenario_registration_and_harness_patterns_cover_committed_report(tmp_path: Path) -> None:
    report = run_evaluate(FIXTURE, tmp_path)
    scenario = json.loads((SCENARIO_DIR / "scenario.json").read_text(encoding="utf-8"))
    step = scenario["l1_z3"]["steps"][0]
    rendered = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"

    assert scenario["harness_contract"]["acceptance_path"] == ["l1_z3"]
    assert step["artifacts"] == ["three_layer_spec_sqrt.json"]
    assert "run_three_layer_spec_sqrt.py" in step["command"]
    runner_stdout = (
        "three-layer specification scenario: "
        f"{report['summary']['consistent_observations']}/{report['summary']['execution_observations']} observations consistent; "
        f"{report['summary']['negative_controls_fail_closed']}/{report['summary']['negative_controls_total']} negative controls fail-closed\n"
    )
    for pattern in step["expected_patterns"]:
        assert pattern in rendered + runner_stdout
    for path in ("Makefile", "scripts/generate_report.py", "dashboard/app.py"):
        assert "three_layer_spec_sqrt" in (ROOT / path).read_text(encoding="utf-8")


def test_passed_bounded_profile_proof_with_outside_profile_violation_fails_closed(tmp_path: Path) -> None:
    report = run_evaluate(FIXTURE, tmp_path)
    control = next(
        item for item in report["negative_controls"]
        if item["id"] == "proof_success_profile_escape_fail_closed"
    )

    assert control["decision"] == "fail_closed"
    assert control["status"] == "fail_closed"
    assert control["evidence"]["proof_status"] == "passed"
    assert control["evidence"]["proof_scope_maximum_x"] == 255
    assert control["evidence"]["outside_profile_probe_x"] == 65535
    assert control["evidence"]["outside_profile_probe_postcondition_holds"] is False


def test_profile_escape_control_is_nonvacuous_when_probe_postcondition_holds(tmp_path: Path) -> None:
    scenario = copy_scenario(tmp_path)
    fixture = scenario / "fixtures" / "manifest.json"
    manifest = load_manifest()
    control = next(
        item for item in manifest["negative_controls"]
        if item["id"] == "proof_success_profile_escape_fail_closed"
    )
    control["outside_profile_probe"]["postcondition_holds"] = True
    write_manifest(fixture, manifest)

    report = run_evaluate(fixture, tmp_path)
    evaluated = next(item for item in report["negative_controls"] if item["id"] == control["id"])
    assert evaluated["decision"] == "reject_overpromotion"
    assert evaluated["status"] == "control_failed"
    assert report["summary"]["negative_controls_failed"] == 1


@pytest.mark.parametrize(
    ("mutation", "match"),
    [
        ({"outside_profile_probe": {"input": {"x": 255}, "postcondition_holds": False}}, "outside the bounded proof profile"),
        ({"proof_status": "failed"}, "proof_status passed"),
        ({"proof_scope": {"kind": "unbounded", "maximum_x": 255}}, "bounded_subprofile"),
    ],
)
def test_profile_escape_control_malformed_inputs_fail_closed(tmp_path: Path, mutation: dict, match: str) -> None:
    scenario = copy_scenario(tmp_path)
    fixture = scenario / "fixtures" / "manifest.json"
    manifest = load_manifest()
    control = next(
        item for item in manifest["negative_controls"]
        if item["id"] == "proof_success_profile_escape_fail_closed"
    )
    control.update(mutation)
    write_manifest(fixture, manifest)

    with pytest.raises(ThreeLayerInputError, match=match):
        evaluate_three_layer_slice(fixture, tmp_path / "report.json", RUBRIC, SEMANTIC_CONTROLS)


def test_schema_registry_binds_three_layer_family_layout_spec() -> None:
    registry = json.loads((ROOT / "schemas" / "registry.json").read_text(encoding="utf-8"))
    entries = {entry["id"]: entry for entry in registry["entries"]}

    for schema_id in (
        "mumei-demo.three-layer-spec-scenario-fixture/v1",
        "mumei-demo.three-layer-spec-ideal/v1",
        "mumei-demo.three-layer-spec-scenario/v1",
    ):
        entry = entries[schema_id]
        assert entry["layout_spec"] == "docs/schemas/three-layer-specification-scenario-v1.md"
        assert entry["status"] == "active"
        assert "scripts/run_three_layer_spec_sqrt.py" in entry["owner"]


def test_layout_spec_preserves_non_promotion_boundary() -> None:
    text = " ".join(
        (ROOT / "docs/schemas/three-layer-specification-scenario-v1.md")
        .read_text(encoding="utf-8")
        .split()
    )

    for phrase in (
        "not verifier output",
        "finite_execution_observation",
        "not deductive proof",
        "checked/assumed/unchecked/unsupported",
        "does not claim end-to-end verifier detection",
    ):
        assert phrase in text


def test_non_integer_implementation_result_is_violation_without_echoing_value(tmp_path: Path) -> None:
    scenario = copy_scenario(tmp_path)
    optimized = scenario / "src" / "sqrt_optimized.py"
    optimized.write_text(
        "DOMAIN_MIN = 0\nDOMAIN_MAX = 65535\n"
        "def sqrt_optimized(x):\n"
        "    if x < 0 or x > 65535:\n"
        "        raise ValueError('outside')\n"
        "    return {'unsafe': 'not echo me'}\n",
        encoding="utf-8",
    )
    output = tmp_path / "report.json"
    result = main([
        "--fixture",
        str(scenario / "fixtures" / "manifest.json"),
        "--output",
        str(output),
        "--rubric",
        str(RUBRIC),
        "--semantic-controls",
        str(SEMANTIC_CONTROLS),
    ])

    assert result == 1
    report = json.loads(output.read_text(encoding="utf-8"))
    row = next(
        item for item in report["observations"]
        if item["layer"] == "optimized_binary_search" and item["vector"] == "zero"
    )
    assert row["result"] is None
    assert row["ideal_postcondition_holds"] is False
    assert row["status"] == "violates_fixture"
    assert "not echo me" not in output.read_text(encoding="utf-8")


def test_manifest_entrypoint_mutation_fails_closed_before_execution(tmp_path: Path) -> None:
    scenario = copy_scenario(tmp_path)
    fixture = scenario / "fixtures" / "manifest.json"
    manifest = load_manifest()
    manifest["implementations"][0]["entrypoint"] = "sqrt_optimized"
    write_manifest(fixture, manifest)

    with pytest.raises(ThreeLayerInputError, match="entrypoint must be sqrt_reference"):
        evaluate_three_layer_slice(fixture, tmp_path / "report.json", RUBRIC, SEMANTIC_CONTROLS)


def test_overpromotion_gate_is_nonvacuous_when_independent_checked_edge_matches_scope(tmp_path: Path) -> None:
    scenario = copy_scenario(tmp_path)
    fixture = scenario / "fixtures" / "manifest.json"
    manifest = load_manifest()
    relation = next(item for item in manifest["relations"] if item["id"] == "reference_to_optimized")
    relation["status"] = "checked"
    relation["checked_scope"] = "mathematical_ideal_full_domain"
    control = next(item for item in manifest["negative_controls"] if item["id"] == "optimized_finite_success_overpromotion")
    control["evidence_basis"] = "independent_deductive_check"
    write_manifest(fixture, manifest)

    output = tmp_path / "report.json"
    result = main([
        "--fixture",
        str(fixture),
        "--output",
        str(output),
        "--rubric",
        str(RUBRIC),
        "--semantic-controls",
        str(SEMANTIC_CONTROLS),
    ])

    assert result == 1
    report = json.loads(output.read_text(encoding="utf-8"))
    evaluated = next(item for item in report["negative_controls"] if item["id"] == control["id"])
    assert evaluated["decision"] == "accept_claim"
    assert evaluated["status"] == "control_failed"
    assert report["summary"]["overpromotions_accepted"] == 1
    assert report["summary"]["full_domain_proof_claims_checked"] == 1
    refinement_row = next(
        item for item in report["assurance_matrix"]
        if item["claim"] == "the optimized implementation refines the reference implementation"
    )
    assert refinement_row["status"] == "checked"


@pytest.mark.parametrize(
    ("control_id", "field", "value", "match"),
    [
        ("optimized_finite_success_overpromotion", "kind", "relation_status", "unexpected kind"),
        ("optimized_finite_success_overpromotion", "expected_decision", "fail_closed", "unexpected expected_decision"),
        ("optimized_finite_success_overpromotion", "subject_layer", "reference_linear_scan", "subject must be optimized"),
        ("optimized_finite_success_overpromotion", "claimed_assurance", "assumed", "must claim checked"),
        ("unsupported_reference_relation_fail_closed", "source_layer", "mathematical_ideal", "source must be reference"),
        ("outside_profile_reference_relation_fail_closed", "relation", "observation", "relation must be refinement"),
    ],
)
def test_negative_control_schema_bindings_are_closed(
    tmp_path: Path, control_id: str, field: str, value: str, match: str
) -> None:
    scenario = copy_scenario(tmp_path)
    fixture = scenario / "fixtures" / "manifest.json"
    manifest = load_manifest()
    control = next(item for item in manifest["negative_controls"] if item["id"] == control_id)
    control[field] = value
    write_manifest(fixture, manifest)

    with pytest.raises(ThreeLayerInputError, match=match):
        evaluate_three_layer_slice(fixture, tmp_path / "report.json", RUBRIC, SEMANTIC_CONTROLS)


def test_relation_layer_binding_mutation_fails_closed(tmp_path: Path) -> None:
    scenario = copy_scenario(tmp_path)
    fixture = scenario / "fixtures" / "manifest.json"
    manifest = load_manifest()
    relation = next(item for item in manifest["relations"] if item["id"] == "reference_to_optimized")
    relation["source_layer"] = "mathematical_ideal"
    write_manifest(fixture, manifest)

    with pytest.raises(ThreeLayerInputError, match="unexpected layer or kind binding"):
        evaluate_three_layer_slice(fixture, tmp_path / "report.json", RUBRIC, SEMANTIC_CONTROLS)


def test_relation_statuses_separate_scoped_observation_from_refinement(tmp_path: Path) -> None:
    report = run_evaluate(FIXTURE, tmp_path)
    relations = {item["id"]: item for item in report["relations"]}

    assert relations["ideal_to_reference"]["status"] == "assumed"
    assert relations["reference_to_optimized"]["status"] == "unchecked"
    assert relations["optimized_to_ideal_observation"]["status"] == "checked"
    assert relations["optimized_to_ideal_observation"]["relation"] == "observation"
    assert relations["optimized_to_ideal_observation"]["checked_scope"] == "fixed_replay_vectors_only"
    assert relations["reference_to_optimized"]["relation"] == "refinement"


def test_implementation_syntax_error_does_not_echo_source_text(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    scenario = copy_scenario(tmp_path)
    optimized = scenario / "src" / "sqrt_optimized.py"
    sentinel = "SECRET_SENTINEL_DO_NOT_ECHO"
    optimized.write_text(f"def sqrt_optimized(x)\n    return '{sentinel}'\n", encoding="utf-8")

    result = main([
        "--fixture",
        str(scenario / "fixtures" / "manifest.json"),
        "--output",
        str(tmp_path / "report.json"),
        "--rubric",
        str(RUBRIC),
        "--semantic-controls",
        str(SEMANTIC_CONTROLS),
    ])

    captured = capsys.readouterr()
    assert result == 1
    assert "SyntaxError" in captured.err
    assert sentinel not in captured.err
    assert sentinel not in captured.out


def test_implementation_printing_is_suppressed_and_marked_violation(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    scenario = copy_scenario(tmp_path)
    optimized = scenario / "src" / "sqrt_optimized.py"
    sentinel = "SECRET_SENTINEL_DO_NOT_PRINT"
    optimized.write_text(
        "def sqrt_optimized(x):\n"
        f"    print('{sentinel}')\n"
        "    if x < 0 or x > 65535:\n"
        "        raise ValueError('outside')\n"
        "    return 0\n",
        encoding="utf-8",
    )
    output = tmp_path / "report.json"

    result = main([
        "--fixture",
        str(scenario / "fixtures" / "manifest.json"),
        "--output",
        str(output),
        "--rubric",
        str(RUBRIC),
        "--semantic-controls",
        str(SEMANTIC_CONTROLS),
    ])

    captured = capsys.readouterr()
    assert result == 1
    assert sentinel not in captured.out
    assert sentinel not in captured.err
    assert sentinel not in output.read_text(encoding="utf-8")
    report = json.loads(output.read_text(encoding="utf-8"))
    row = next(
        item for item in report["observations"]
        if item["layer"] == "optimized_binary_search" and item["vector"] == "zero"
    )
    assert row["observed_outcome"] == "implementation_error"
    assert row["status"] == "violates_fixture"


def test_import_time_output_is_fail_closed_without_echo(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    scenario = copy_scenario(tmp_path)
    optimized = scenario / "src" / "sqrt_optimized.py"
    sentinel = "SECRET_SENTINEL_IMPORT_DO_NOT_PRINT"
    optimized.write_text(
        f"print('{sentinel}')\n"
        "def sqrt_optimized(x):\n"
        "    return 0\n",
        encoding="utf-8",
    )

    result = main([
        "--fixture",
        str(scenario / "fixtures" / "manifest.json"),
        "--output",
        str(tmp_path / "report.json"),
        "--rubric",
        str(RUBRIC),
        "--semantic-controls",
        str(SEMANTIC_CONTROLS),
    ])

    captured = capsys.readouterr()
    assert result == 1
    assert "writes to stdout or stderr" in captured.err
    assert sentinel not in captured.out
    assert sentinel not in captured.err


def test_import_time_exception_is_fail_closed_without_echo(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    scenario = copy_scenario(tmp_path)
    optimized = scenario / "src" / "sqrt_optimized.py"
    sentinel = "SECRET_SENTINEL_EXCEPTION_DO_NOT_ECHO"
    optimized.write_text(f"raise RuntimeError('{sentinel}')\n", encoding="utf-8")

    result = main([
        "--fixture",
        str(scenario / "fixtures" / "manifest.json"),
        "--output",
        str(tmp_path / "report.json"),
        "--rubric",
        str(RUBRIC),
        "--semantic-controls",
        str(SEMANTIC_CONTROLS),
    ])

    captured = capsys.readouterr()
    assert result == 1
    assert "RuntimeError" in captured.err
    assert sentinel not in captured.out
    assert sentinel not in captured.err


def test_manifest_ideal_artifact_binding_is_closed(tmp_path: Path) -> None:
    scenario = copy_scenario(tmp_path)
    fixture = scenario / "fixtures" / "manifest.json"
    manifest = load_manifest()
    manifest["mathematical_ideal"]["artifact"] = "fixtures/manifest.json"
    write_manifest(fixture, manifest)

    with pytest.raises(ThreeLayerInputError, match="artifact must be fixtures/mathematical_ideal.json"):
        evaluate_three_layer_slice(fixture, tmp_path / "report.json", RUBRIC, SEMANTIC_CONTROLS)


@pytest.mark.parametrize(
    ("mutation", "match"),
    [
        ({"schema_version": "wrong"}, "mathematical ideal schema_version"),
        ({"kind": "embedded_json_specification"}, "kind must be mathematical_ideal_specification"),
        ({"postcondition": {"result_relation": "floor_integer_square_root", "lower_bound": "wrong", "upper_bound": "x < (result + 1) * (result + 1)", "outside_domain": "reject"}}, "lower_bound"),
    ],
)
def test_independent_ideal_artifact_malformed_content_fails_closed(tmp_path: Path, mutation: dict, match: str) -> None:
    scenario = copy_scenario(tmp_path)
    ideal_path = scenario / "fixtures" / "mathematical_ideal.json"
    ideal = json.loads(ideal_path.read_text(encoding="utf-8"))
    ideal.update(mutation)
    ideal_path.write_text(json.dumps(ideal, indent=2) + "\n", encoding="utf-8")

    with pytest.raises(ThreeLayerInputError, match=match):
        evaluate_three_layer_slice(
            scenario / "fixtures" / "manifest.json",
            tmp_path / "report.json",
            RUBRIC,
            SEMANTIC_CONTROLS,
        )


def test_independent_ideal_artifact_duplicate_keys_fail_closed(tmp_path: Path) -> None:
    scenario = copy_scenario(tmp_path)
    ideal_path = scenario / "fixtures" / "mathematical_ideal.json"
    ideal_path.write_text('{"schema_version": "x", "schema_version": "y"}', encoding="utf-8")

    with pytest.raises(ThreeLayerInputError, match="duplicate JSON object key"):
        evaluate_three_layer_slice(
            scenario / "fixtures" / "manifest.json",
            tmp_path / "report.json",
            RUBRIC,
            SEMANTIC_CONTROLS,
        )


def test_missing_independent_ideal_artifact_fails_closed(tmp_path: Path) -> None:
    scenario = copy_scenario(tmp_path)
    (scenario / "fixtures" / "mathematical_ideal.json").unlink()

    with pytest.raises(ThreeLayerInputError, match="does not resolve"):
        evaluate_three_layer_slice(
            scenario / "fixtures" / "manifest.json",
            tmp_path / "report.json",
            RUBRIC,
            SEMANTIC_CONTROLS,
        )


def test_implementation_artifact_drift_during_execution_fails_closed(tmp_path: Path) -> None:
    scenario = copy_scenario(tmp_path)
    optimized = scenario / "src" / "sqrt_optimized.py"
    optimized.write_text(
        "from pathlib import Path\n"
        "def sqrt_optimized(x):\n"
        "    path = Path(__file__)\n"
        "    path.write_text(path.read_text(encoding='utf-8') + '# drift\\n', encoding='utf-8')\n"
        "    if x < 0 or x > 65535:\n"
        "        raise ValueError('outside')\n"
        "    return 0\n",
        encoding="utf-8",
    )

    with pytest.raises(ThreeLayerInputError, match="changed during execution"):
        evaluate_three_layer_slice(
            scenario / "fixtures" / "manifest.json",
            tmp_path / "report.json",
            RUBRIC,
            SEMANTIC_CONTROLS,
        )


def test_input_fixture_drift_during_execution_fails_closed(tmp_path: Path) -> None:
    scenario = copy_scenario(tmp_path)
    optimized = scenario / "src" / "sqrt_optimized.py"
    optimized.write_text(
        "from pathlib import Path\n"
        "def sqrt_optimized(x):\n"
        "    fixture = Path(__file__).parent.parent / 'fixtures' / 'manifest.json'\n"
        "    fixture.write_text(fixture.read_text(encoding='utf-8') + ' ', encoding='utf-8')\n"
        "    if x < 0 or x > 65535:\n"
        "        raise ValueError('outside')\n"
        "    return 0\n",
        encoding="utf-8",
    )

    with pytest.raises(ThreeLayerInputError, match="fixture input artifact changed"):
        evaluate_three_layer_slice(
            scenario / "fixtures" / "manifest.json",
            tmp_path / "report.json",
            RUBRIC,
            SEMANTIC_CONTROLS,
        )
