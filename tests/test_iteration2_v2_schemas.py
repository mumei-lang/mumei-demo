"""Synthetic-fixture negative-heavy tests for iteration-2 v2 schema validators.

No real candidate cohorts, no real measurement outcomes — every fixture is
synthetic. The validators never execute solver or binary artifacts.
"""
import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import validate_iteration2_v2_schemas as v2  # noqa: E402

DIGEST = "a" * 64


def canonical_table():
    return [
        {"precedence": 1, "classification": "not_established",
         "conditions": {"solver_operational_failure": "any", "vacuity_control_failure": "any",
                        "baseline_false_acceptance": "any", "baseline_correct_behavior": "any",
                        "post_buggy": "any", "post_fixed": "any"}},  # placeholder — replaced below
    ]


def valid_table():
    """Table exactly expressing the frozen precedence oracle."""
    return [
        {"precedence": 1, "classification": "not_established", "role": "guard",
         "conditions": {"solver_operational_failure": True}},
        {"precedence": 2, "classification": "not_established", "role": "guard",
         "conditions": {"vacuity_control_failure": True}},
        {"precedence": 3, "classification": "false_acceptance_resolution", "role": "decision",
         "conditions": {"baseline_false_acceptance": True, "post_buggy": "refuted", "post_fixed": "proven"}},
        {"precedence": 4, "classification": "over_strengthening_indicator", "role": "decision",
         "conditions": {"baseline_false_acceptance": True, "post_buggy": "refuted", "post_fixed": "not_proven"}},
        {"precedence": 5, "classification": "not_resolved", "role": "decision",
         "conditions": {"baseline_false_acceptance": True, "post_buggy": "not_refuted"}},
        {"precedence": 6, "classification": "correct_behavior_retained", "role": "decision",
         "conditions": {"baseline_correct_behavior": True, "post_buggy": "refuted", "post_fixed": "proven"}},
        {"precedence": 7, "classification": "regression", "role": "decision",
         "conditions": {"baseline_correct_behavior": True}},
        {"precedence": 8, "classification": "not_established", "role": "catchall", "conditions": {}},
    ]


COHORT_DEFECT = {"training": "PY03-D05", "confirmatory": "PY04-D10", "held_out": "SOL03-D02", "auxiliary": "TS03-D09"}


def cohort(name):
    defect = COHORT_DEFECT[name]
    return {
        "keys": [{"id": defect, "run": 1}],
        "denominators": {"rows": 1, "distinct_defects": 1},
        "baseline_labels": {
            f"{defect}/run1": {
                "buggy_outcome": "proven", "fixed_outcome": "proven",
                "is_false_acceptance": True, "is_correct_behavior": False,
            }
        },
        "baseline_labels_binding": {
            "artifact_schema": "mumei-demo.iteration1-measurement-report/v1",
            "artifact_reference": "synthetic://iteration1-report",
            "sha256": DIGEST,
            "row_mapping": {f"{defect}/run1": "artifact-row-0"},
        },
        "baseline_composition": {
            "false_acceptance_rows": 1,
            "correct_behavior_rows": 0,
            "false_acceptance_distinct_defects": 1,
            "correct_behavior_distinct_defects": 0,
            "unclassified_rows": 0,
        },
        "role": name,
        "selection_rule": {"kind": "deterministic_outcome_blind", "rule_text": "defect-id hash ordering fixed at freeze", "outcome_blind": True},
    }


def valid_plan():
    return {
        "schema_version": v2.PLAN_V2_SCHEMA,
        "declared_iteration1_visible_rows": {
            "rows": [{"id": "PY03-D05", "run": 1}],
            "visibility": "binary",
            "boundary": v2.VISIBLE_ROWS_BOUNDARY,
            "post_hoc_tuning_prohibited": True,
        },
        "candidate_generation": {
            "policy_id": "synthetic-policy-v0",
            "candidate_bytes": {"manifest_digest": DIGEST, "manifest_reference": "synthetic://candidates", "byte_count": 100},
            "provenance": {"class": "synthetic", "note": "synthetic fixture"},
            "policy_document": None,
            "refusals": None,
            "refused_rows": None,
        },
        "cohorts": {name: cohort(name) for name in v2.COHORT_NAMES},
        "classification": {
            "schema_version": "mumei-demo.iteration2-classification/v2",
            "decision_table": valid_table(),
            "not_established_rules": ["solver operational failure", "vacuity control failure"],
            "merged_outcome_fields_prohibited": ["outcome", "merged_outcome", "post_replacement_outcome"],
        },
        "vacuity_control": {
            "procedure": "replay pinned witness against candidate requires",
            "failure_classification": "not_established",
            "resolution_promotion_prohibited": True,
            "verdict_vocabulary": sorted(v2.VACUITY_VOCABULARY),
        },
        "admission_vocabulary_boundary": {
            "retention_vocabulary": sorted(v2.RETENTION_VOCABULARY),
            "vacuity_vocabulary": sorted(v2.VACUITY_VOCABULARY),
            "direct_injection_prohibited": True,
            "retention_source": "baseline_defect_witness_retention_evaluator_only",
        },
        "digest_manifest": {"canonicalization": v2.CANONICALIZATION, "canonicalization_spec": v2.CANONICALIZATION_SPEC, "plan_digest_algorithm": "sha256"},
        "negative_controls": ["requires_witness_never_admission_vocabulary"],
        "post_outcome_invalidation": {"rules": list(v2.REQUIRED_INVALIDATION_RULES)},
        "measurement_executor": {"mode": "synthetic_no_measurement"},
        "arithmetic_semantics_assumption": "witness replay arithmetic semantics (intermediate overflow, bitvector width) is unpinned in this schema lane — cited artifacts carry their own evaluation semantics as a boundary assumption",
    }


def valid_row():
    return {
        "cohort_key": {"id": "PY03-D05", "run": 1},
        "baseline_label_reference": {"buggy_outcome": "proven", "fixed_outcome": "proven", "is_false_acceptance": True, "is_correct_behavior": False, "artifact_row_reference": "artifact-row-0"},
        "post_replacement_buggy_outcome": "refuted",
        "post_replacement_fixed_outcome": "proven",
        "operational_failure": None,
        "vacuity_control_evidence": {
            "verdict": "nonempty_witness_replayed",
            "artifact_schema": v2.REPLAY_WITNESS_SCHEMA,
            "artifact_digest": DIGEST,
            "boundary": v2.REPLAY_WITNESS_BOUNDARY,
        },
        "baseline_witness_retention": {
            "verdict": "retained",
            "evaluator_identity": "evaluate_baseline_witness_retention.py@v0",
            "artifact_schema": v2.BASELINE_RETENTION_SCHEMA,
            "artifact_digest": DIGEST,
            "witness_provenance_classification": "mumei_counterexample_on_buggy",
            "not_evaluated_reason": None,
            "artifact_reason": None,
        },
        "classification": "false_acceptance_resolution",
        "evidence_artifacts": [{"reference": "synthetic://row-evidence", "sha256": DIGEST}],
        "candidate_artifact": {"reference": "synthetic://candidate/PY03-D05/run1", "sha256": DIGEST},
    }


def valid_report():
    return {
        "schema_version": v2.REPORT_V1_SCHEMA,
        "evaluation_plan_digest": DIGEST,
        "cohort": "confirmatory",
        "rows": [valid_row()],
        "aggregation": {"rows_measured": 1, "distinct_defects": 1, "cohort": "confirmatory", "generation_refused": []},
        "synthetic": True,
    }


# ---------------------------------------------------------------------------
# positive
# ---------------------------------------------------------------------------

def test_valid_plan_passes():
    assert v2.validate_plan_v2(valid_plan()) == []


def test_valid_plan_with_correct_digest_passes():
    plan = valid_plan()
    plan["plan_digest"] = v2.plan_digest(plan)
    assert v2.validate_plan_v2(plan) == []


def test_valid_report_passes():
    assert v2.validate_report(valid_report(), expected_plan_digest=DIGEST) == []


# ---------------------------------------------------------------------------
# plan negatives
# ---------------------------------------------------------------------------

def problems_of(plan):
    return " | ".join(v2.validate_plan_v2(plan))


def test_plan_digest_mismatch():
    plan = valid_plan()
    plan["plan_digest"] = "b" * 64
    assert "digest mismatch" in problems_of(plan)


def test_visible_rows_non_machine_verifiable():
    plan = valid_plan()
    plan["declared_iteration1_visible_rows"]["rows"] = [{"note": "freeform"}]
    assert "machine-verifiable" in problems_of(plan)


def test_visible_rows_wrong_boundary():
    plan = valid_plan()
    plan["declared_iteration1_visible_rows"]["boundary"] = "weakened"
    assert "boundary" in problems_of(plan)


def test_cohort_overlap():
    plan = valid_plan()
    plan["cohorts"]["held_out"]["keys"] = [{"id": "PY03-D05", "run": 1}]
    assert "overlaps" in problems_of(plan)


def test_empty_denominator():
    plan = valid_plan()
    plan["cohorts"]["training"]["keys"] = []
    assert "empty cohort denominator" in problems_of(plan)


def test_decision_table_dropping_fixed_proven():
    plan = valid_plan()
    table = valid_table()
    table[2]["conditions"] = {"baseline_false_acceptance": True, "post_buggy": "refuted"}  # fixed proven dropped
    plan["classification"]["decision_table"] = table
    assert "oracle" in problems_of(plan)


def test_decision_table_refuted_not_proven_confusion():
    plan = valid_plan()
    table = valid_table()
    table[2]["conditions"]["post_fixed"] = "not_refuted"  # invalid token — refuted/not proven confusion
    plan["classification"]["decision_table"] = table
    out = problems_of(plan)
    assert "strictly distinct" in out or "oracle" in out


def test_decision_table_precedence_reorder_breaks_oracle():
    plan = valid_plan()
    table = valid_table()
    # regression before resolution — resolution would be shadowed for correct rows
    table[2], table[6] = table[6], table[2]
    for i, row in enumerate(table):
        row["precedence"] = i + 1
    plan["classification"]["decision_table"] = table
    # reordered table with correct precedence numbering still converges for FA rows;
    # break oracle by making regression match FA rows too
    table[2]["conditions"]["baseline_false_acceptance"] = True
    assert "oracle" in problems_of(plan)


def test_merged_field_in_cohort():
    plan = valid_plan()
    plan["cohorts"]["training"]["merged_outcome"] = "polluted"
    assert "merged outcome fields are prohibited" in problems_of(plan)


def test_vacuity_vocabulary_wrong():
    plan = valid_plan()
    plan["vacuity_control"]["verdict_vocabulary"] = ["retained", "excluded"]
    assert "vacuity" in problems_of(plan).lower()


def test_admission_boundary_wrong_source():
    plan = valid_plan()
    plan["admission_vocabulary_boundary"]["retention_source"] = "any witness"
    assert "retention_source" in problems_of(plan)


# ---------------------------------------------------------------------------
# report negatives
# ---------------------------------------------------------------------------

def rproblems(report, digest=DIGEST):
    return " | ".join(v2.validate_report(report, expected_plan_digest=digest))


def test_report_plan_digest_mismatch():
    report = valid_report()
    assert "does not match the frozen plan digest" in rproblems(report, digest="c" * 64)


def test_report_merged_field_in_row():
    report = valid_report()
    report["rows"][0]["post_replacement_outcome"] = "merged"
    assert "merged outcome fields are prohibited" in rproblems(report)


def test_report_bare_outcome_field_in_row():
    report = valid_report()
    report["rows"][0]["buggy_outcome"] = "proven"
    assert "bare outcome field" in rproblems(report)


def test_witness_vocabulary_laundering_in_vacuity():
    report = valid_report()
    report["rows"][0]["vacuity_control_evidence"]["verdict"] = "retained"
    assert "laundering" in rproblems(report)


def test_witness_vocabulary_laundering_in_retention():
    report = valid_report()
    report["rows"][0]["baseline_witness_retention"]["verdict"] = "nonempty_witness_replayed"
    assert "laundering" in rproblems(report)


def test_retention_not_evaluated_requires_reason():
    report = valid_report()
    report["rows"][0]["baseline_witness_retention"] = {
        "verdict": "not_evaluated", "evaluator_identity": "evaluate_baseline_witness_retention.py@v0",
        "artifact_schema": None, "artifact_digest": None,
        "witness_provenance_classification": "undeclared", "not_evaluated_reason": None,
        "artifact_reason": None,
    }
    assert "not_evaluated_reason" in rproblems(report)


def test_retention_evaluated_requires_evaluator_identity():
    report = valid_report()
    report["rows"][0]["baseline_witness_retention"]["evaluator_identity"] = "some-other-tool"
    assert "evaluator_identity" in rproblems(report)


def test_missing_evidence_artifact_digest():
    report = valid_report()
    report["rows"][0]["evidence_artifacts"] = [{"reference": "x", "sha256": "not-a-digest"}]
    assert "malformed or missing digest" in rproblems(report)


def test_empty_evidence_artifacts():
    report = valid_report()
    report["rows"][0]["evidence_artifacts"] = []
    assert "mandatory" in rproblems(report)


def test_aggregation_mismatch():
    report = valid_report()
    report["aggregation"]["rows_measured"] = 2
    assert "rows_measured" in rproblems(report)


def test_empty_rows_prohibited():
    report = valid_report()
    report["rows"] = []
    assert "empty denominator" in rproblems(report)


def test_vacuity_witness_verdict_requires_v0_schema_and_boundary():
    report = valid_report()
    report["rows"][0]["vacuity_control_evidence"]["artifact_schema"] = "wrong-schema"
    assert "artifact_schema" in rproblems(report)
    report2 = valid_report()
    report2["rows"][0]["vacuity_control_evidence"]["boundary"] = "weakened boundary"
    assert "boundary" in rproblems(report2)


def test_post_outcomes_never_baseline_labels():
    report = valid_report()
    report["rows"][0]["post_replacement_buggy_outcome"] = "false_acceptance"
    assert "never a baseline label" in rproblems(report)


def test_v1_machinery_untouched():
    # v1 validator must still import and validate independently
    import validate_iteration2_evaluation_plan as v1
    assert v1.PLAN_SCHEMA_VERSION == "mumei-demo.iteration2-evaluation-plan/v1"
    assert v2.PLAN_V2_SCHEMA != v1.PLAN_SCHEMA_VERSION


# ---------------------------------------------------------------------------
# adversarial checklist coverage (67 review)
# ---------------------------------------------------------------------------

def cross(report, plan):
    return " | ".join(v2.validate_report_against_plan(report, plan))


def cross_fixture():
    plan = valid_plan()
    plan["plan_digest"] = v2.plan_digest(plan)
    report = valid_report()
    # row must be in confirmatory cohort: PY04-D10/run1
    row = report["rows"][0]
    row["cohort_key"] = {"id": "PY04-D10", "run": 1}
    row["classification"] = "false_acceptance_resolution"
    report["evaluation_plan_digest"] = v2.plan_digest({k: v for k, v in plan.items() if k != "plan_digest"})
    return report, plan


def test_cross_valid_pair_passes():
    report, plan = cross_fixture()
    assert v2.validate_report_against_plan(report, plan) == []


def test_cross_classification_reapply_mismatch():
    report, plan = cross_fixture()
    report["rows"][0]["classification"] = "not_resolved"
    assert "re-application" in cross(report, plan)


def test_cross_cohort_coverage_missing_row():
    report, plan = cross_fixture()
    report["rows"] = []
    # empty rows caught at shape level; cross coverage with wrong key instead
    report["rows"] = [dict(report["rows"][0])] if report["rows"] else []
    report2, plan2 = cross_fixture()
    report2["rows"][0]["cohort_key"] = {"id": "TS03-D09", "run": 1}
    assert "exactly cover" in cross(report2, plan2)


def test_cross_plan_digest_mismatch():
    report, plan = cross_fixture()
    report["evaluation_plan_digest"] = "f" * 64
    assert "does not match" in cross(report, plan)


def test_baseline_labels_mutual_exclusion():
    plan = valid_plan()
    label = plan["cohorts"]["training"]["baseline_labels"]["PY03-D05/run1"]
    label["is_false_acceptance"] = True
    label["is_correct_behavior"] = True
    assert "mutually exclusive" in problems_of(plan)


def test_baseline_labels_binding_missing_digest():
    plan = valid_plan()
    plan["cohorts"]["training"]["baseline_labels_binding"]["sha256"] = "nope"
    assert "verbatim binding" in problems_of(plan)


def test_baseline_labels_binding_row_mapping_incomplete():
    plan = valid_plan()
    plan["cohorts"]["training"]["baseline_labels_binding"]["row_mapping"] = {}
    assert "row_mapping" in problems_of(plan)


def test_visible_rows_must_be_training_only():
    plan = valid_plan()
    # visible row PY03-D05/run1 is in training — move training cohort key elsewhere
    plan["cohorts"]["training"]["keys"] = [{"id": "ZZ99-D01", "run": 1}]
    plan["cohorts"]["training"]["baseline_labels"] = {"ZZ99-D01/run1": {"buggy_outcome": "proven", "fixed_outcome": "proven", "is_false_acceptance": True, "is_correct_behavior": False}}
    plan["cohorts"]["training"]["baseline_labels_binding"]["row_mapping"] = {"ZZ99-D01/run1": "artifact-row-0"}
    assert "training-only" in problems_of(plan)


def test_visible_rows_never_in_held_out():
    plan = valid_plan()
    plan["cohorts"]["held_out"]["keys"] = [{"id": "PY03-D05", "run": 1}]
    plan["cohorts"]["held_out"]["baseline_labels"] = {"PY03-D05/run1": {"buggy_outcome": "proven", "fixed_outcome": "proven", "is_false_acceptance": True, "is_correct_behavior": False}}
    plan["cohorts"]["held_out"]["baseline_labels_binding"]["row_mapping"] = {"PY03-D05/run1": "artifact-row-0"}
    plan["cohorts"]["held_out"]["keys"] = [{"id": "PY03-D05", "run": 2}]
    plan["cohorts"]["held_out"]["baseline_labels"] = {"PY03-D05/run2": {"buggy_outcome": "proven", "fixed_outcome": "proven", "is_false_acceptance": True, "is_correct_behavior": False}}
    plan["cohorts"]["held_out"]["baseline_labels_binding"]["row_mapping"] = {"PY03-D05/run2": "artifact-row-1"}
    plan["declared_iteration1_visible_rows"]["rows"] = [{"id": "PY03-D05", "run": 1}]
    # run2 in held_out is fine; now poison: declare run1 visible and place it in held_out via overlap trick
    plan2 = valid_plan()
    plan2["cohorts"]["held_out"]["keys"] = [{"id": "PY03-D05", "run": 1}]
    plan2["cohorts"]["held_out"]["baseline_labels"] = {"PY03-D05/run1": {"buggy_outcome": "proven", "fixed_outcome": "proven", "is_false_acceptance": True, "is_correct_behavior": False}}
    plan2["cohorts"]["held_out"]["baseline_labels_binding"]["row_mapping"] = {"PY03-D05/run1": "artifact-row-1"}
    out = problems_of(plan2)
    assert "held_out" in out


def test_provenance_class_enum_pin():
    plan = valid_plan()
    plan["candidate_generation"]["provenance"] = {"class": "invented-class"}
    assert "provenance" in problems_of(plan)
    plan2 = valid_plan()
    del plan2["candidate_generation"]["provenance"]["class"]
    assert "provenance.class" in problems_of(plan2)


def test_report_synthetic_marker_required():
    report = valid_report()
    del report["synthetic"]
    assert "synthetic" in rproblems(report)


def test_retention_undeclared_provenance_never_retained():
    report = valid_report()
    report["rows"][0]["baseline_witness_retention"]["witness_provenance_classification"] = "undeclared"
    assert "undeclared provenance" in rproblems(report)


def test_retention_vacuity_artifact_schema_rejected():
    report = valid_report()
    report["rows"][0]["baseline_witness_retention"]["artifact_schema"] = v2.REPLAY_WITNESS_SCHEMA
    assert "never retention evidence" in rproblems(report)


def test_canonicalization_spec_required_verbatim():
    plan = valid_plan()
    plan["digest_manifest"]["canonicalization_spec"] = "python json.dumps default"
    assert "canonicalization_spec" in problems_of(plan)


def test_arithmetic_semantics_assumption_required():
    plan = valid_plan()
    del plan["arithmetic_semantics_assumption"]
    assert "arithmetic_semantics_assumption" in problems_of(plan)
    plan2 = valid_plan()
    plan2["arithmetic_semantics_assumption"] = "solved"
    assert "unpinned" in problems_of(plan2)


def test_catchall_exactly_once_and_last():
    plan = valid_plan()
    table = valid_table()
    table.append({"precedence": 9, "classification": "not_established", "role": "catchall", "conditions": {}})
    plan["classification"]["decision_table"] = table
    assert "exactly one catchall" in problems_of(plan)
    plan2 = valid_plan()
    table2 = valid_table()
    table2[0]["role"] = "catchall"  # wrong position — two catchalls after swap too
    table2[-1]["role"] = "guard"
    plan2["classification"]["decision_table"] = table2
    assert "catchall" in problems_of(plan2)


def test_guard_must_be_not_established():
    plan = valid_plan()
    table = valid_table()
    table[0]["classification"] = "regression"
    plan["classification"]["decision_table"] = table
    assert "guard" in problems_of(plan)


# ---------------------------------------------------------------------------
# blocking review round 2: cross-wiring, label exactness, identity, float/dup
# ---------------------------------------------------------------------------

def test_cli_cross_mismatch_exit_nonzero(tmp_path):
    import subprocess
    report, plan = cross_fixture()
    report["rows"][0]["classification"] = "not_resolved"  # contradicts re-application
    pf = tmp_path / "plan.json"
    rf = tmp_path / "report.json"
    pf.write_text(json.dumps(plan))
    rf.write_text(json.dumps(report))
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "validate_iteration2_v2_schemas.py"),
         "--plan", str(pf), "--report", str(rf)],
        capture_output=True, text=True,
    )
    assert proc.returncode != 0
    assert "re-application" in proc.stdout


def test_cli_cross_coverage_mismatch_exit_nonzero(tmp_path):
    import subprocess
    report, plan = cross_fixture()
    report["rows"][0]["cohort_key"] = {"id": "TS03-D09", "run": 1}
    report["rows"][0]["baseline_label_reference"]["artifact_row_reference"] = "artifact-row-0"
    pf = tmp_path / "plan.json"
    rf = tmp_path / "report.json"
    pf.write_text(json.dumps(plan))
    rf.write_text(json.dumps(report))
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "validate_iteration2_v2_schemas.py"),
         "--plan", str(pf), "--report", str(rf)],
        capture_output=True, text=True,
    )
    assert proc.returncode != 0
    assert "exactly cover" in proc.stdout


def test_cli_valid_pair_exit_zero(tmp_path):
    import subprocess
    report, plan = cross_fixture()
    pf = tmp_path / "plan.json"
    rf = tmp_path / "report.json"
    pf.write_text(json.dumps(plan))
    rf.write_text(json.dumps(report))
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "validate_iteration2_v2_schemas.py"),
         "--plan", str(pf), "--report", str(rf)],
        capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stdout


def test_cross_baseline_outcome_tampered():
    report, plan = cross_fixture()
    report["rows"][0]["baseline_label_reference"]["buggy_outcome"] = "refuted"
    assert "tampered baseline reference" in cross(report, plan) or "contradict" in cross(report, plan)


def test_cross_row_mapping_reference_mismatch():
    report, plan = cross_fixture()
    report["rows"][0]["baseline_label_reference"]["artifact_row_reference"] = "artifact-row-999"
    assert "row_mapping" in cross(report, plan)


def test_real_provenance_class_positive():
    report = valid_report()
    report["rows"][0]["baseline_witness_retention"]["witness_provenance_classification"] = "mumei_counterexample_on_buggy"
    assert v2.validate_report(report, expected_plan_digest=DIGEST) == []
    report2 = valid_report()
    report2["rows"][0]["baseline_witness_retention"]["witness_provenance_classification"] = "hand_picked"
    assert v2.validate_report(report2, expected_plan_digest=DIGEST) == []


def test_unknown_provenance_class_negative():
    report = valid_report()
    report["rows"][0]["baseline_witness_retention"]["witness_provenance_classification"] = "replay_captured"
    assert "declared witness provenance class" in rproblems(report)


def test_identity_prefix_suffix_spoofing():
    report = valid_report()
    report["rows"][0]["baseline_witness_retention"]["evaluator_identity"] = "evil_evaluate_baseline_witness_retention.py@v0"
    assert "exactly equal" in rproblems(report)
    report2 = valid_report()
    report2["rows"][0]["baseline_witness_retention"]["evaluator_identity"] = "evaluate_baseline_witness_retention.py@v0-extra"
    assert "exactly equal" in rproblems(report2)


def test_float_in_plan_rejected():
    plan = valid_plan()
    plan["candidate_generation"]["provenance"]["confidence"] = 0.5
    assert "floats are prohibited" in problems_of(plan)


def test_float_in_report_rejected():
    report = valid_report()
    report["aggregation"]["score"] = 1.5
    assert "floats are prohibited" in rproblems(report)


def test_cli_duplicate_keys_rejected(tmp_path):
    import subprocess
    pf = tmp_path / "plan.json"
    # duplicate schema_version key — python dict would silently keep the last
    pf.write_text('{"schema_version": "a", "schema_version": "b"}')
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "validate_iteration2_v2_schemas.py"), "--plan", str(pf)],
        capture_output=True, text=True,
    )
    assert proc.returncode != 0
    assert "duplicate" in proc.stdout


# ---------------------------------------------------------------------------
# correct_behavior oracle pins — #586 strict semantics, never inverted
# ---------------------------------------------------------------------------

def oracle(**kw):
    state = {"solver_operational_failure": False, "vacuity_control_failure": False,
             "baseline_false_acceptance": False, "baseline_correct_behavior": True,
             "post_buggy": False, "post_fixed": False}
    state.update(kw)
    return v2._canonical_oracle(state)


def test_oracle_pin_correct_retained_requires_buggy_refuted_and_fixed_proven():
    assert oracle(post_buggy=True, post_fixed=True) == "correct_behavior_retained"


def test_oracle_pin_buggy_not_refuted_is_regression():
    assert oracle(post_buggy=False, post_fixed=True) == "regression"


def test_oracle_pin_fixed_not_proven_is_regression():
    assert oracle(post_buggy=True, post_fixed=False) == "regression"


def test_oracle_pin_fa_resolution_requires_both():
    fa = {"baseline_false_acceptance": True, "baseline_correct_behavior": False}
    assert oracle(**fa, post_buggy=True, post_fixed=True) == "false_acceptance_resolution"
    assert oracle(**fa, post_buggy=True, post_fixed=False) == "over_strengthening_indicator"
    assert oracle(**fa, post_buggy=False, post_fixed=True) == "not_resolved"


def test_fixture_table_matches_oracle_on_correct_rows():
    table = valid_table()
    state = {"solver_operational_failure": False, "vacuity_control_failure": False,
             "baseline_false_acceptance": False, "baseline_correct_behavior": True,
             "post_buggy": True, "post_fixed": True}
    assert v2._classify_with_table(table, state) == "correct_behavior_retained"
    state["post_buggy"] = False
    assert v2._classify_with_table(table, state) == "regression"
    state["post_buggy"] = True
    state["post_fixed"] = False
    assert v2._classify_with_table(table, state) == "regression"


# ---------------------------------------------------------------------------
# real corpus distribution: FA=(proven,proven), correct=(refuted,proven)
# ---------------------------------------------------------------------------

def test_honest_fa_row_reaches_resolution_positive():
    # real corpus FA semantics: baseline proved BOTH buggy and fixed —
    # the honest row must still reach false_acceptance_resolution
    report, plan = cross_fixture()
    assert v2.validate_report_against_plan(report, plan) == []
    assert report["rows"][0]["baseline_label_reference"]["buggy_outcome"] == "proven"
    assert report["rows"][0]["baseline_label_reference"]["fixed_outcome"] == "proven"
    assert report["rows"][0]["classification"] == "false_acceptance_resolution"


def test_correct_row_distribution_positive():
    # correct baseline: refuted buggy, proven fixed — replacement preserving
    # separation is correct_behavior_retained
    report, plan = cross_fixture()
    plan["cohorts"]["confirmatory"]["baseline_labels"]["PY04-D10/run1"] = {
        "buggy_outcome": "refuted", "fixed_outcome": "proven",
        "is_false_acceptance": False, "is_correct_behavior": True,
    }
    plan["plan_digest"] = v2.plan_digest({k: v for k, v in plan.items() if k != "plan_digest"})
    report["evaluation_plan_digest"] = v2.plan_digest(plan)
    row = report["rows"][0]
    row["baseline_label_reference"] = {
        "buggy_outcome": "refuted", "fixed_outcome": "proven",
        "is_false_acceptance": False, "is_correct_behavior": True,
        "artifact_row_reference": "artifact-row-0",
    }
    row["classification"] = "correct_behavior_retained"
    assert v2.validate_report_against_plan(report, plan) == []


def test_boolean_tampering_rejected():
    report, plan = cross_fixture()
    report["rows"][0]["baseline_label_reference"]["is_false_acceptance"] = False
    out = cross(report, plan)
    assert "tampered baseline boolean" in out


def test_outcome_pair_never_rederives_classification_inputs():
    # a row whose outcomes happen to look like correct-behavior patterns but
    # whose pinned booleans say FA must classify by the booleans, not the pair
    report, plan = cross_fixture()
    row = report["rows"][0]
    row["baseline_label_reference"]["buggy_outcome"] = "refuted"
    row["baseline_label_reference"]["fixed_outcome"] = "proven"
    # booleans stay FA=True — outcomes now contradict plan verbatim labels anyway,
    # so instead verify reapply uses booleans: FA + buggy refuted + fixed proven
    # with FA booleans -> resolution semantics come from booleans
    row2 = valid_row()
    row2["baseline_label_reference"]["buggy_outcome"] = "refuted"
    row2["baseline_label_reference"]["fixed_outcome"] = "proven"
    row2["baseline_label_reference"]["is_false_acceptance"] = True
    row2["baseline_label_reference"]["is_correct_behavior"] = False
    table = valid_table()
    got = v2.reapply_classification(table, row2)
    # FA booleans + buggy refuted + fixed proven -> false_acceptance_resolution,
    # NEVER correct_behavior_retained regardless of the outcome pair pattern
    assert got == "false_acceptance_resolution"


# ---------------------------------------------------------------------------
# provenance vocabulary separation (v2 refinement)
# ---------------------------------------------------------------------------


def test_candidate_producer_declared_positive():
    plan = valid_plan()
    plan["candidate_generation"]["provenance"] = {
        "class": "producer_declared",
        "trust_basis": v2.PRODUCER_DECLARED_TRUST_BASIS,
    }
    plan["candidate_generation"]["policy_document"] = {"reference": "synthetic://policy", "sha256": DIGEST}
    plan["candidate_generation"]["refusals"] = {"reference": "synthetic://refusals", "sha256": DIGEST, "byte_count": 2}
    plan["candidate_generation"]["refused_rows"] = []
    plan["measurement_executor"] = {"mode": "pinned_binary", "source_commit": "a" * 40, "binary_sha256": DIGEST, "version": "mumei-v0"}
    assert problems_of(plan) == ""


def test_candidate_producer_declared_missing_trust_basis():
    plan = valid_plan()
    plan["candidate_generation"]["provenance"] = {"class": "producer_declared"}
    assert "trust_basis" in problems_of(plan)
    plan2 = valid_plan()
    plan2["candidate_generation"]["provenance"] = {
        "class": "producer_declared",
        "trust_basis": "verified provenance",
    }
    assert "never presented as verified" in problems_of(plan2)


def test_candidate_synthetic_marker_positive():
    plan = valid_plan()
    assert plan["candidate_generation"]["provenance"]["class"] == "synthetic"
    assert problems_of(plan) == ""


def test_candidate_witness_class_contamination_negative():
    for witness_class in ("mumei_counterexample_on_buggy", "hand_picked", "undeclared"):
        plan = valid_plan()
        plan["candidate_generation"]["provenance"] = {"class": witness_class}
        assert "witness retention provenance classes are never valid here" in problems_of(plan)


def test_witness_candidate_class_contamination_negative():
    report = valid_report()
    report["rows"][0]["baseline_witness_retention"]["witness_provenance_classification"] = "producer_declared"
    assert "candidate generation provenance classes are never valid here" in rproblems(report)


def _move_auxiliary_out_of_the_way(plan):
    """The default auxiliary fixture cohort uses TS03-D09; real-corpus-shaped
    confirmatory cohorts need that defect id, so reseat auxiliary."""
    aux = plan["cohorts"]["auxiliary"]
    for key in list(aux["baseline_labels"]):
        label = aux["baseline_labels"].pop(key)
        aux["baseline_labels"]["ZZ01-D99/run1"] = label
    aux["keys"] = [{"id": "ZZ01-D99", "run": 1}]
    aux["baseline_labels_binding"]["row_mapping"] = {"ZZ01-D99/run1": "artifact-row-aux"}
    return plan


# ---------------------------------------------------------------------------
# machine-readable cohort composition (v2 refinement)
# ---------------------------------------------------------------------------


def real_corpus_shaped_cohort():
    """Cohort mirroring the real iteration-1 corpus semantics: false-acceptance
    rows are (proven, proven), correct-behavior rows are (refuted, proven)."""
    labels = {}
    keys = []
    mapping = {}
    # one false-acceptance defect with 3 runs — matches TS03-D09 in the real corpus
    for run in (1, 2, 3):
        key = f"TS03-D09/run{run}"
        keys.append({"id": "TS03-D09", "run": run})
        labels[key] = {
            "buggy_outcome": "proven", "fixed_outcome": "proven",
            "is_false_acceptance": True, "is_correct_behavior": False,
        }
        mapping[key] = f"artifact-row-{run}"
    # two correct-behavior defects, multiple runs
    for defect, runs in (("GO03-D06", 3), ("PY01-D10", 2)):
        for run in range(1, runs + 1):
            key = f"{defect}/run{run}"
            keys.append({"id": defect, "run": run})
            labels[key] = {
                "buggy_outcome": "refuted", "fixed_outcome": "proven",
                "is_false_acceptance": False, "is_correct_behavior": True,
            }
            mapping[key] = f"artifact-row-{defect}-{run}"
    return {
        "keys": keys,
        "denominators": {"rows": 8, "distinct_defects": 3},
        "baseline_labels": labels,
        "baseline_labels_binding": {
            "artifact_schema": "mumei-demo.iteration1-measurement-report/v1",
            "artifact_reference": "synthetic://iteration1-report",
            "sha256": DIGEST,
            "row_mapping": mapping,
        },
        "baseline_composition": {
            "false_acceptance_rows": 3,
            "correct_behavior_rows": 5,
            "false_acceptance_distinct_defects": 1,
            "correct_behavior_distinct_defects": 2,
            "unclassified_rows": 0,
        },
        "role": "confirmatory",
        "selection_rule": {"kind": "deterministic_outcome_blind", "rule_text": "defect-id hash ordering fixed at freeze", "outcome_blind": True},
    }


def test_composition_recompute_positive_real_corpus_shape():
    plan = _move_auxiliary_out_of_the_way(valid_plan())
    plan["cohorts"]["confirmatory"] = real_corpus_shaped_cohort()
    assert problems_of(plan) == ""


def test_composition_tampered_negative():
    plan = valid_plan()
    plan["cohorts"]["training"]["baseline_composition"]["false_acceptance_rows"] = 0
    assert "recomputed 1 from baseline labels" in problems_of(plan)


def test_composition_distinct_defects_tampered_negative():
    plan = _move_auxiliary_out_of_the_way(valid_plan())
    cohort = real_corpus_shaped_cohort()
    cohort["baseline_composition"]["correct_behavior_distinct_defects"] = 5
    plan["cohorts"]["confirmatory"] = cohort
    assert "correct_behavior_distinct_defects: recomputed 2" in problems_of(plan)


def test_composition_rows_mismatch_negative():
    plan = _move_auxiliary_out_of_the_way(valid_plan())
    cohort = real_corpus_shaped_cohort()
    cohort["baseline_composition"]["correct_behavior_rows"] = 4
    plan["cohorts"]["confirmatory"] = cohort
    assert "correct_behavior_rows: recomputed 5" in problems_of(plan)


def test_composition_unclassified_rows_positive():
    plan = _move_auxiliary_out_of_the_way(valid_plan())
    cohort = real_corpus_shaped_cohort()
    # add a neither-fa-nor-correct row — honest unclassified evidence position
    cohort["keys"].append({"id": "RS01-D04", "run": 1})
    cohort["baseline_labels"]["RS01-D04/run1"] = {
        "buggy_outcome": "inconclusive", "fixed_outcome": "inconclusive",
        "is_false_acceptance": False, "is_correct_behavior": False,
    }
    cohort["baseline_labels_binding"]["row_mapping"]["RS01-D04/run1"] = "artifact-row-rs"
    cohort["denominators"] = {"rows": 9, "distinct_defects": 4}
    cohort["baseline_composition"]["unclassified_rows"] = 1
    plan["cohorts"]["confirmatory"] = cohort
    assert problems_of(plan) == ""


def test_composition_missing_negative():
    plan = valid_plan()
    del plan["cohorts"]["training"]["baseline_composition"]
    assert "shape mismatch" in problems_of(plan)


def test_composition_non_integer_negative():
    plan = valid_plan()
    plan["cohorts"]["training"]["baseline_composition"]["false_acceptance_rows"] = True
    assert "non-negative integer" in problems_of(plan)


# ---------------------------------------------------------------------------
# task 44: candidate binding + executor identity + invalidation rules
# ---------------------------------------------------------------------------

def manifest_for(keys):
    return {
        "schema_version": v2.CANDIDATE_MANIFEST_SCHEMA,
        "entries": [
            {"cohort_key": k, "artifact_reference": f"synthetic://candidate/{k['id']}/run{k['run']}", "sha256": DIGEST, "byte_count": 10}
            for k in keys
        ],
    }


def test_manifest_valid_positive():
    m = manifest_for([{"id": "PY03-D05", "run": 1}])
    assert v2.validate_candidate_manifest(m, expected_keys={"PY03-D05/run1"}) == []


def test_manifest_schema_mismatch():
    m = manifest_for([{"id": "PY03-D05", "run": 1}])
    m["schema_version"] = "wrong"
    assert any("schema" in p for p in v2.validate_candidate_manifest(m))


def test_manifest_duplicate_key():
    m = manifest_for([{"id": "PY03-D05", "run": 1}, {"id": "PY03-D05", "run": 1}])
    assert any("duplicate" in p for p in v2.validate_candidate_manifest(m))


def test_manifest_coverage_missing_extra():
    m = manifest_for([{"id": "PY03-D05", "run": 1}])
    out = v2.validate_candidate_manifest(m, expected_keys={"PY03-D05/run1", "PY04-D10/run1"})
    assert any("missing" in p for p in out)
    out2 = v2.validate_candidate_manifest(m, expected_keys=set())
    assert any("extra" in p for p in out2)


def test_manifest_wrong_digest_bytecount():
    m = manifest_for([{"id": "PY03-D05", "run": 1}])
    m["entries"][0]["sha256"] = "nope"
    assert any("sha256" in p for p in v2.validate_candidate_manifest(m))
    m2 = manifest_for([{"id": "PY03-D05", "run": 1}])
    m2["entries"][0]["byte_count"] = 0
    assert any("byte_count" in p for p in v2.validate_candidate_manifest(m2))


def test_report_candidate_mismatch_binding():
    report = valid_report()
    manifest = manifest_for([{"id": "PY03-D05", "run": 1}])
    assert v2.validate_report_rows_against_manifest(report, manifest) == []
    report2 = valid_report()
    report2["rows"][0]["candidate_artifact"]["sha256"] = "c" * 64
    assert any("mismatch" in p for p in v2.validate_report_rows_against_manifest(report2, manifest))


def test_missing_policy_document_for_producer_declared():
    plan = valid_plan()
    plan["candidate_generation"]["provenance"] = {"class": "producer_declared", "trust_basis": v2.PRODUCER_DECLARED_TRUST_BASIS}
    assert any("policy_document" in p for p in v2.validate_plan_v2(plan))


PINNED_EXECUTOR = {"mode": "pinned_binary", "source_commit": "a" * 40, "binary_sha256": DIGEST, "version": "mumei-v0"}


def test_producer_declared_with_policy_document_valid():
    plan = valid_plan()
    plan["candidate_generation"]["provenance"] = {"class": "producer_declared", "trust_basis": v2.PRODUCER_DECLARED_TRUST_BASIS}
    plan["candidate_generation"]["policy_document"] = {"reference": "synthetic://policy", "sha256": DIGEST}
    plan["candidate_generation"]["refusals"] = {"reference": "synthetic://refusals", "sha256": DIGEST, "byte_count": 2}
    plan["candidate_generation"]["refused_rows"] = []
    plan["measurement_executor"] = dict(PINNED_EXECUTOR)
    assert v2.validate_plan_v2(plan) == []


def test_synthetic_mode_disguise_rejected():
    plan = valid_plan()
    plan["measurement_executor"] = {"mode": "real_binary_honest"}
    assert any("disguise" in p or "unknown mode" in p for p in v2.validate_plan_v2(plan))


def test_pinned_binary_executor_valid_and_malformed():
    plan = valid_plan()
    plan["candidate_generation"]["provenance"] = {"class": "producer_declared", "trust_basis": v2.PRODUCER_DECLARED_TRUST_BASIS}
    plan["candidate_generation"]["policy_document"] = {"reference": "synthetic://policy", "sha256": DIGEST}
    plan["candidate_generation"]["refusals"] = {"reference": "synthetic://refusals", "sha256": DIGEST, "byte_count": 2}
    plan["candidate_generation"]["refused_rows"] = []
    plan["measurement_executor"] = dict(PINNED_EXECUTOR)
    assert v2.validate_plan_v2(plan) == []
    plan2 = valid_plan()
    plan2["measurement_executor"] = dict(PINNED_EXECUTOR)
    plan2["measurement_executor"]["binary_sha256"] = "bad"
    assert any("binary_sha256" in p for p in v2.validate_plan_v2(plan2))


def test_invalidation_rules_missing_and_duplicate():
    plan = valid_plan()
    plan["post_outcome_invalidation"]["rules"] = []
    assert any("rules" in p for p in v2.validate_plan_v2(plan))
    plan2 = valid_plan()
    plan2["post_outcome_invalidation"]["rules"] = list(v2.REQUIRED_INVALIDATION_RULES) + [v2.REQUIRED_INVALIDATION_RULES[0]]
    assert any("duplicate" in p for p in v2.validate_plan_v2(plan2))
    plan3 = valid_plan()
    plan3["post_outcome_invalidation"]["rules"] = ["something else"]
    assert any("missing required verbatim rule" in p for p in v2.validate_plan_v2(plan3))


# ---------------------------------------------------------------------------
# review blocking fixes: executor coherence, exact invalidation keys,
# manifest coverage cross-check
# ---------------------------------------------------------------------------

def test_executor_missing_mode_rejected():
    plan = valid_plan()
    plan["measurement_executor"] = {}
    assert any("mode" in p and "required" in p for p in v2.validate_plan_v2(plan))
    plan2 = valid_plan()
    plan2["measurement_executor"] = {"source_commit": "a" * 40, "binary_sha256": DIGEST, "version": "v0"}
    assert any("mode" in p and "required" in p for p in v2.validate_plan_v2(plan2))


def test_executor_non_hex_commit_rejected():
    plan = valid_plan()
    plan["candidate_generation"]["provenance"] = {"class": "producer_declared", "trust_basis": v2.PRODUCER_DECLARED_TRUST_BASIS}
    plan["candidate_generation"]["policy_document"] = {"reference": "synthetic://policy", "sha256": DIGEST}
    plan["candidate_generation"]["refusals"] = {"reference": "synthetic://refusals", "sha256": DIGEST, "byte_count": 2}
    plan["candidate_generation"]["refused_rows"] = []
    plan["measurement_executor"] = {"mode": "pinned_binary", "source_commit": "not-a-commit", "binary_sha256": DIGEST, "version": "v0"}
    assert any("source_commit" in p and "40-char" in p for p in v2.validate_plan_v2(plan))


def test_coherence_synthetic_provenance_with_pinned_executor_rejected():
    plan = valid_plan()
    plan["measurement_executor"] = dict(PINNED_EXECUTOR)
    problems = v2.validate_plan_v2(plan)
    assert any("coherence" in p and "synthetic" in p for p in problems)


def test_coherence_producer_declared_with_synthetic_executor_rejected():
    plan = valid_plan()
    plan["candidate_generation"]["provenance"] = {"class": "producer_declared", "trust_basis": v2.PRODUCER_DECLARED_TRUST_BASIS}
    plan["candidate_generation"]["policy_document"] = {"reference": "synthetic://policy", "sha256": DIGEST}
    plan["candidate_generation"]["refusals"] = {"reference": "synthetic://refusals", "sha256": DIGEST, "byte_count": 2}
    plan["candidate_generation"]["refused_rows"] = []
    problems = v2.validate_plan_v2(plan)
    assert any("coherence" in p and "pinned_binary" in p for p in problems)


def test_invalidation_exact_keys_extra_rejected():
    plan = valid_plan()
    plan["post_outcome_invalidation"]["partial_salvage_allowed"] = True
    assert any("post_outcome_invalidation" in p and "unknown" in p for p in v2.validate_plan_v2(plan))


def test_plan_manifest_coverage_cross_check():
    plan = valid_plan()
    all_keys = []
    for cohort in plan["cohorts"].values():
        all_keys.extend(cohort["keys"])
    manifest = manifest_for(all_keys)
    assert v2.validate_plan_manifest_coverage(plan, manifest) == []
    missing = manifest_for(all_keys[1:])
    assert any("missing" in p for p in v2.validate_plan_manifest_coverage(plan, missing))
    extra = manifest_for(all_keys + [{"id": "XX99-D01", "run": 1}])
    assert any("not present" in p for p in v2.validate_plan_manifest_coverage(plan, extra))
