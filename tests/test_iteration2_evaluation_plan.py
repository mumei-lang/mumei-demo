"""Negative-heavy tests for iteration-2 evaluation-plan freeze machinery."""
from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import validate_iteration2_evaluation_plan as freeze  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = ROOT / "proofs" / "replacement_recheck" / "iteration2_evaluation_plan.schema.json"
CANDIDATE_SCHEMA_PATH = ROOT / "proofs" / "replacement_recheck" / "iteration2_candidate.schema.json"


def key(cid: str, run: int = 1) -> dict:
    return {"id": cid, "run": run}


def label(buggy: str = "refuted", fixed: str = "proven", fa: bool = False, correct: bool = True) -> dict:
    return {
        "buggy_outcome": buggy,
        "fixed_outcome": fixed,
        "is_false_acceptance": fa,
        "is_correct_behavior": correct,
    }


def cohort(entries: list[tuple[str, int]], fa: bool = False) -> dict:
    keys = [key(cid, run) for cid, run in entries]
    return {
        "keys": keys,
        "denominators": {
            "rows": len(keys),
            "distinct_defects": len({cid for cid, _run in entries}),
        },
        "baseline_labels": {
            f"{cid}/run{run}": label(fa=fa, correct=not fa)
            for cid, run in entries
        },
    }


def valid_plan() -> dict:
    return {
        "schema_version": freeze.PLAN_SCHEMA_VERSION,
        "candidate_generation": {
            "policy_id": "policy-template-v1",
            "candidate_bytes": {
                "manifest_digest": "1" * 64,
                "manifest_reference": "proofs/replacement_recheck/iteration2/candidates.json",
                "byte_count": 1,
            },
            "provenance": {"producer": "template-only-not-a-candidate"},
        },
        "cohorts": {
            "training": cohort([("AA01-D01", 1), ("AA01-D01", 2)]),
            "confirmatory": cohort([("BB01-D02", 1)], fa=True),
            "held_out": cohort([("CC01-D03", 1)], fa=True),
            "auxiliary": cohort([("DD01-D04", 1)]),
        },
        "classification": {
            "schema_version": freeze.CLASSIFICATION_SCHEMA_VERSION,
            "decision_table": [
                {"classification": "false_acceptance_resolution", "when": "baseline FA and post buggy refuted and post fixed proven and control pass"},
                {"classification": "over_strengthening_indicator", "when": "post buggy refuted and post fixed not proven"},
                {"classification": "regression", "when": "baseline correct row degrades"},
                {"classification": "correct_behavior_retained", "when": "baseline correct row retains post fixed proven and buggy refuted"},
                {"classification": "not_resolved", "when": "baseline FA row does not meet strict resolution"},
                {"classification": "not_established", "when": "missing, digest, operational, control, or inapplicable evidence"},
            ],
            "not_established_rules": ["never hidden from the denominator"],
            "merged_outcome_fields_prohibited": ["buggy_outcome", "fixed_outcome"],
        },
        "vacuity_control": {
            "procedure": "fixed port with ensures:false plus independently replayable requires witness",
            "failure_classification": "not_established",
            "resolution_promotion_prohibited": True,
            "direct_requires_witness": "design blocker: CLI output surface does not expose witness",
        },
        "digest_manifest": {
            "canonicalization": freeze.CANONICALIZATION,
            "plan_digest_algorithm": "sha256",
            "artifacts": [{"path": "proofs/replacement_recheck/iteration2/candidates.json", "sha256": "1" * 64, "bytes": 1}],
        },
        "negative_controls": [{"name": "control failure", "invariant": "control failure is never resolution"}],
        "post_outcome_invalidation": {
            "conditions": ["any cohort, classification, control, or candidate-rule change after outcome observation"],
            "effect": "the evaluation claim is invalidated and a new frozen iteration is required",
        },
    }


def valid_candidate() -> dict:
    return {
        "schema_version": freeze.CANDIDATE_SCHEMA_VERSION,
        "atom": "applyDiscount",
        "params": [{"name": "amount", "type": "i64"}, {"name": "percent", "type": "i64"}],
        "types": {"amount": "i64", "percent": "i64"},
        "struct_defs": ["struct Parsed {\n    ok: bool,\n    value: i64,\n}"],
        "requires": "amount >= 0",
        "ensures": "result.ok => result.value <= amount",
        "provenance": {"generator": "pre-registered policy fixture"},
        "policy_id": "policy-template-v1",
    }


class TestPlanFreeze:
    def test_valid_plan_passes_and_digest_is_deterministic(self) -> None:
        plan = valid_plan()
        assert freeze.validate_plan(plan) == []
        reordered = dict(reversed(list(plan.items())))
        assert freeze.plan_digest(plan) == freeze.plan_digest(reordered)
        assert freeze.plan_digest(plan) == freeze.plan_digest(copy.deepcopy(plan))

    def test_embedded_digest_must_match_canonical_bytes(self) -> None:
        plan = valid_plan()
        plan["plan_digest"] = freeze.plan_digest(plan)
        assert freeze.validate_plan(plan) == []
        plan["classification"]["not_established_rules"].append("late rule")
        assert any("plan_digest" in problem for problem in freeze.validate_plan(plan))

    def test_unknown_schema_and_unknown_top_level_field_fail_closed(self) -> None:
        plan = valid_plan()
        plan["schema_version"] = "unknown"
        assert any("unknown schema" in problem for problem in freeze.validate_plan(plan))
        plan = valid_plan()
        plan["unexpected"] = True
        assert any("shape mismatch" in problem for problem in freeze.validate_plan(plan))

    def test_cohort_overlap_is_rejected(self) -> None:
        plan = valid_plan()
        plan["cohorts"]["held_out"]["keys"] = copy.deepcopy(plan["cohorts"]["confirmatory"]["keys"])
        plan["cohorts"]["held_out"]["baseline_labels"] = copy.deepcopy(plan["cohorts"]["confirmatory"]["baseline_labels"])
        assert any("overlaps" in problem for problem in freeze.validate_plan(plan))

    def test_empty_and_inconsistent_denominators_are_rejected(self) -> None:
        plan = valid_plan()
        plan["cohorts"]["training"]["keys"] = []
        plan["cohorts"]["training"]["baseline_labels"] = {}
        assert any("empty cohort denominator" in problem for problem in freeze.validate_plan(plan))
        plan = valid_plan()
        plan["cohorts"]["training"]["denominators"]["rows"] = 99
        plan["cohorts"]["training"]["denominators"]["distinct_defects"] = 99
        problems = freeze.validate_plan(plan)
        assert any("denominators.rows" in problem for problem in problems)
        assert any("distinct_defects" in problem for problem in problems)

    def test_zero_candidate_byte_count_is_rejected(self) -> None:
        plan = valid_plan()
        plan["candidate_generation"]["candidate_bytes"]["byte_count"] = 0
        assert any("positive integer" in problem for problem in freeze.validate_plan(plan))

    def test_baseline_labels_must_exactly_cover_keys(self) -> None:
        plan = valid_plan()
        del plan["cohorts"]["training"]["baseline_labels"]["AA01-D01/run2"]
        assert any("exactly cover" in problem for problem in freeze.validate_plan(plan))

    def test_merged_outcome_field_is_rejected_outside_baseline_labels(self) -> None:
        plan = valid_plan()
        plan["classification"]["outcome"] = "merged"
        problems = freeze.validate_plan(plan)
        assert any("shape mismatch" in problem for problem in problems)
        plan = valid_plan()
        plan["post_outcome_invalidation"]["merged_outcome"] = True
        assert any("merged outcome" in problem for problem in freeze.validate_plan(plan))

    def test_baseline_labels_name_outside_cohorts_does_not_exempt_outcomes(self) -> None:
        plan = valid_plan()
        plan["candidate_generation"]["provenance"]["baseline_labels"] = {"buggy_outcome": "proven"}
        assert any("outside baseline_labels" in problem for problem in freeze.validate_plan(plan))

    def test_undefined_or_incomplete_classification_is_rejected(self) -> None:
        plan = valid_plan()
        plan["classification"]["decision_table"][0]["classification"] = "resolution"
        problems = freeze.validate_plan(plan)
        assert any("undefined classification" in problem for problem in problems)
        plan = valid_plan()
        plan["classification"]["decision_table"] = plan["classification"]["decision_table"][:-1]
        assert any("exactly once" in problem for problem in freeze.validate_plan(plan))

    def test_non_string_outcomes_and_prohibited_field_entries_fail_closed(self) -> None:
        plan = valid_plan()
        plan["cohorts"]["training"]["baseline_labels"]["AA01-D01/run1"]["buggy_outcome"] = ["refuted"]
        assert any("unknown baseline outcome" in problem for problem in freeze.validate_plan(plan))
        plan = valid_plan()
        plan["classification"]["merged_outcome_fields_prohibited"] = [["buggy_outcome"], "fixed_outcome"]
        assert any("must prohibit" in problem for problem in freeze.validate_plan(plan))

    def test_control_failure_cannot_be_promoted(self) -> None:
        plan = valid_plan()
        plan["vacuity_control"]["failure_classification"] = "false_acceptance_resolution"
        plan["vacuity_control"]["resolution_promotion_prohibited"] = False
        problems = freeze.validate_plan(plan)
        assert any("control failure must be not_established" in problem for problem in problems)
        assert any("must be true" in problem for problem in problems)

    def test_digest_manifest_rejects_bad_digest_and_unsafe_path(self) -> None:
        plan = valid_plan()
        plan["digest_manifest"]["artifacts"][0]["sha256"] = "not-a-digest"
        plan["digest_manifest"]["artifacts"][0]["path"] = "../outside.json"
        problems = freeze.validate_plan(plan)
        assert any("malformed sha256" in problem for problem in problems)
        assert any("unsafe path" in problem for problem in problems)

    def test_digest_manifest_must_bind_candidate_bytes_exactly(self) -> None:
        plan = valid_plan()
        plan["digest_manifest"]["artifacts"] = []
        assert any("required non-empty array" in problem for problem in freeze.validate_plan(plan))
        plan = valid_plan()
        plan["digest_manifest"]["artifacts"][0]["sha256"] = "2" * 64
        assert any("candidate bytes digest" in problem for problem in freeze.validate_plan(plan))
        plan = valid_plan()
        plan["digest_manifest"]["artifacts"][0]["path"] = "proofs/replacement_recheck/other.json"
        assert any("missing artifact entry" in problem for problem in freeze.validate_plan(plan))
        plan = valid_plan()
        plan["digest_manifest"]["artifacts"].append(copy.deepcopy(plan["digest_manifest"]["artifacts"][0]))
        assert any("duplicate artifact path" in problem for problem in freeze.validate_plan(plan))

    def test_boolean_denominators_are_rejected(self) -> None:
        plan = valid_plan()
        plan["cohorts"]["confirmatory"]["denominators"]["rows"] = True
        plan["cohorts"]["confirmatory"]["denominators"]["distinct_defects"] = True
        assert any("must be integers" in problem for problem in freeze.validate_plan(plan))

    def test_digest_manifest_candidate_byte_count_mismatch_is_rejected(self) -> None:
        plan = valid_plan()
        plan["digest_manifest"]["artifacts"][0]["bytes"] = 2
        assert any("byte_count does not match" in problem for problem in freeze.validate_plan(plan))

    def test_report_binding_accepts_matching_plan_digest_only(self) -> None:
        plan = valid_plan()
        digest = freeze.plan_digest(plan)
        assert freeze.validate_report_plan_binding({"evaluation_plan_digest": digest}, plan) == []
        assert freeze.validate_report_plan_binding({"evaluation_plan_digest": "0" * 64}, plan)

    def test_schema_file_is_parseable_and_versioned(self) -> None:
        schema = json.loads(SCHEMA_PATH.read_text())
        assert schema["properties"]["schema_version"]["const"] == freeze.PLAN_SCHEMA_VERSION
        assert schema["properties"]["digest_manifest"]["properties"]["canonicalization"]["const"] == freeze.CANONICALIZATION
        candidate_schema = json.loads(CANDIDATE_SCHEMA_PATH.read_text())
        assert candidate_schema["properties"]["schema_version"]["const"] == freeze.CANDIDATE_SCHEMA_VERSION
        assert set(candidate_schema["required"]) == freeze.CANDIDATE_FIELDS

    def test_cli_outputs_machine_readable_digest(self, tmp_path: Path) -> None:
        path = tmp_path / "plan.json"
        path.write_text(json.dumps(valid_plan()))
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "validate_iteration2_evaluation_plan.py"), str(path)],
            capture_output=True, text=True,
        )
        assert proc.returncode == 0
        output = json.loads(proc.stdout)
        assert output["valid"] is True
        assert len(output["plan_digest"]) == 64

    def test_cli_rejects_duplicate_keys_and_non_finite_constants(self, tmp_path: Path) -> None:
        path = tmp_path / "plan.json"
        path.write_text('{"schema_version":"x","schema_version":"y"}')
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "validate_iteration2_evaluation_plan.py"), str(path)],
            capture_output=True, text=True,
        )
        assert proc.returncode == 1
        assert json.loads(proc.stdout)["valid"] is False
        path.write_text('{"schema_version":NaN}')
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "validate_iteration2_evaluation_plan.py"), str(path)],
            capture_output=True, text=True,
        )
        assert proc.returncode == 1
        assert json.loads(proc.stdout)["valid"] is False


class TestOutcomeBlindAdmission:
    def test_valid_candidate_records_unknown_witness_without_separation_claim(self) -> None:
        record = freeze.admission_record(valid_candidate())
        assert record["valid"] is True
        assert record["witness_diagnostic"]["status"] == "unknown"
        assert record["witness_diagnostic"]["evidence_class"] == "caller_supplied_pre_execution_diagnostic_unverified"
        assert record["semantic_adequacy"] == "not_evaluated"
        assert "not_claimed" in record["separation_capability"]

    def test_retained_and_excluded_witness_statuses_are_recordable(self) -> None:
        for status in ("retained", "excluded"):
            record = freeze.admission_record(valid_candidate(), status, "pre-execution replay diagnostic fixture")
            assert record["witness_diagnostic"]["status"] == status
            assert "not_claimed" in record["separation_capability"]

    def test_invalid_witness_status_is_rejected(self) -> None:
        record = freeze.admission_record(valid_candidate(), "proven")
        assert record["valid"] is False
        assert any("witness_status" in problem for problem in record["problems"])

    def test_candidate_missing_required_fields_fails_closed(self) -> None:
        for field in ("atom", "params", "types", "struct_defs", "requires", "ensures", "provenance", "policy_id"):
            candidate = valid_candidate()
            del candidate[field]
            record = freeze.admission_record(candidate)
            assert record["valid"] is False, field
            assert any("shape mismatch" in problem for problem in record["problems"])

    def test_candidate_unknown_field_and_bad_params_fail_closed(self) -> None:
        candidate = valid_candidate()
        candidate["unexpected"] = True
        assert freeze.admission_record(candidate)["valid"] is False
        candidate = valid_candidate()
        candidate["params"][0] = {"name": "amount"}
        assert freeze.admission_record(candidate)["valid"] is False

    def test_candidate_types_must_match_params_verbatim(self) -> None:
        candidate = valid_candidate()
        candidate["types"]["percent"] = "u64"
        record = freeze.admission_record(candidate)
        assert record["valid"] is False
        assert any("verbatim" in problem for problem in record["problems"])
        candidate = valid_candidate()
        del candidate["types"]["percent"]
        assert freeze.admission_record(candidate)["valid"] is False

    def test_duplicate_or_non_string_params_fail_closed(self) -> None:
        candidate = valid_candidate()
        candidate["params"].append({"name": "amount", "type": "i64"})
        candidate["types"] = {"amount": "i64", "percent": "i64"}
        assert any("duplicate parameter" in problem for problem in freeze.admission_record(candidate)["problems"])
        candidate = valid_candidate()
        candidate["params"][0]["type"] = 64
        assert freeze.admission_record(candidate)["valid"] is False

    def test_empty_witness_basis_is_rejected(self) -> None:
        record = freeze.admission_record(valid_candidate(), "retained", "")
        assert record["valid"] is False
        assert any("witness_basis" in problem for problem in record["problems"])

    def test_candidate_policy_must_match_frozen_plan_policy_when_supplied(self) -> None:
        record = freeze.admission_record(valid_candidate(), expected_policy_id="other-policy")
        assert record["valid"] is False
        assert any("policy_id" in problem for problem in record["problems"])
        assert freeze.admission_record(valid_candidate(), expected_policy_id="policy-template-v1")["valid"] is True

    def test_non_string_classification_value_fails_closed_without_crash(self) -> None:
        plan = valid_plan()
        plan["classification"]["decision_table"][0]["classification"] = ["not_established"]
        problems = freeze.validate_plan(plan)
        assert any("undefined classification" in problem for problem in problems)

    def test_admission_output_is_deterministic(self) -> None:
        assert freeze.admission_record(valid_candidate()) == freeze.admission_record(valid_candidate())
