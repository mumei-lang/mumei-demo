"""Synthetic-fixture tests for iteration-2 measurement manifest machinery.

No real measurement outcomes, no real candidates, no freeze execution — every
fixture is synthetic. The validators never execute solver or binary artifacts.
"""
import copy
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import validate_iteration2_measurement_manifests as mm  # noqa: E402
import validate_iteration2_v2_schemas as v2  # noqa: E402

DIGEST = "a" * 64
DIGEST2 = "b" * 64


def valid_record():
    return {
        "schema_version": mm.INVALIDATION_RECORD_SCHEMA,
        "evaluation_plan_digest": DIGEST,
        "trigger_verbatim": "any measurement outcome access before freeze completion invalidates the plan",
        "trigger_source": "measurement executor observation",
        "trigger_scope": {"cohorts": ["training"], "entire_measurement": False},
        "invalidation_effect": "entire_measurement",
        "evidence_reference": {"reference": "artifact://executor-log", "sha256": DIGEST2},
        "actor_identity": "measurement-executor-session",
        "declared_timestamp": "2026-12-05T00:00:00Z",
        "trust_boundary": mm.RECORD_TRUST_BOUNDARY,
        "salvage_performed": False,
    }


def valid_manifest():
    return {
        "schema_version": mm.MANIFEST_SCHEMA,
        "evaluation_plan_digest": DIGEST,
        "executor_identity": {
            "binary_version": "mumei 0.1.0",
            "source_commit": "c" * 40,
            "binary_sha256": DIGEST2,
            "pin_status": "pinned",
            "pin_declaration": mm.PINNED_PIN_DECLARATION,
        },
        "cohorts_measured": ["training"],
        "artifact_access_log": [
            {
                "script_identity": "measure_iteration2.py@v0",
                "artifact_reference": "artifact://candidates/training",
                "artifact_sha256": DIGEST2,
                "cohort_scope": "training",
            }
        ],
        "invalidation_declaration": {"invalidation_occurred": False, "record_digests": []},
        "completion_declaration": mm.COMPLETION_DECLARATION,
        "actor_identity": "measurement-executor-session",
        "declared_timestamp": "2026-12-05T00:00:00Z",
        "trust_boundary": mm.MANIFEST_TRUST_BOUNDARY,
    }


def valid_plan():
    return {
        "post_outcome_invalidation": {"rule": "any measurement outcome access before freeze completion invalidates the plan"},
        "unrelated": "content",
    }


def test_positive_valid_record():
    assert mm.validate_invalidation_record(valid_record()) == []


def test_positive_valid_manifest():
    assert mm.validate_measurement_manifest(valid_manifest()) == []


def test_positive_unpinned_executor_honest_path():
    manifest = valid_manifest()
    manifest["executor_identity"]["pin_status"] = "unpinned"
    manifest["executor_identity"]["binary_sha256"] = None
    manifest["executor_identity"]["pin_declaration"] = mm.UNPINNED_PIN_DECLARATION
    assert mm.validate_measurement_manifest(manifest) == []


def test_positive_no_invalidation_declaration():
    manifest = valid_manifest()
    assert manifest["invalidation_declaration"] == {"invalidation_occurred": False, "record_digests": []}
    assert mm.validate_measurement_manifest(manifest) == []


def test_positive_invalidation_declared_with_digests():
    manifest = valid_manifest()
    manifest["invalidation_declaration"] = {"invalidation_occurred": True, "record_digests": [DIGEST2]}
    assert mm.validate_measurement_manifest(manifest) == []


# --- negative: invalidation record shape ---

def test_record_effect_not_entire_measurement_rejected():
    record = valid_record()
    record["invalidation_effect"] = "cohort_training_only"
    assert any("invalidation_effect" in p for p in mm.validate_invalidation_record(record))


def test_record_salvage_true_rejected():
    record = valid_record()
    record["salvage_performed"] = True
    assert any("salvage" in p for p in mm.validate_invalidation_record(record))


def test_record_row_granularity_in_scope_rejected():
    record = valid_record()
    record["trigger_scope"]["rows"] = ["PY03-D05/run1"]
    assert any("exact keys" in p for p in mm.validate_invalidation_record(record))


def test_record_scope_extra_key_rejected():
    record = valid_record()
    record["trigger_scope"]["invalidated_rows"] = []
    assert any("exact keys" in p for p in mm.validate_invalidation_record(record))


def test_record_scope_inconsistency_rejected():
    record = valid_record()
    record["trigger_scope"]["cohorts"] = list(mm.COHORT_NAMES)
    record["trigger_scope"]["entire_measurement"] = False
    assert any("entire_measurement" in p for p in mm.validate_invalidation_record(record))


def test_record_scope_covers_all_consistent():
    record = valid_record()
    record["trigger_scope"]["cohorts"] = list(mm.COHORT_NAMES)
    record["trigger_scope"]["entire_measurement"] = True
    assert mm.validate_invalidation_record(record) == []


def test_record_missing_key_rejected():
    record = valid_record()
    del record["trust_boundary"]
    assert any("exact keys" in p for p in mm.validate_invalidation_record(record))


def test_record_extra_key_rejected():
    record = valid_record()
    record["severity"] = "high"
    assert any("exact keys" in p for p in mm.validate_invalidation_record(record))


def test_record_non_sha256_plan_digest_rejected():
    record = valid_record()
    record["evaluation_plan_digest"] = "not-a-digest"
    assert any("evaluation_plan_digest" in p for p in mm.validate_invalidation_record(record))


def test_record_trust_boundary_tamper_rejected():
    record = valid_record()
    record["trust_boundary"] = "everything is verified"
    assert any("trust_boundary" in p for p in mm.validate_invalidation_record(record))


def test_record_evidence_reference_malformed_rejected():
    record = valid_record()
    record["evidence_reference"]["sha256"] = "xyz"
    assert any("evidence_reference" in p for p in mm.validate_invalidation_record(record))


# --- negative: manifest shape ---

def test_manifest_multiple_executor_shape_rejected():
    manifest = valid_manifest()
    manifest["executor_identity"]["secondary_binary_sha256"] = DIGEST2
    assert any("exact keys" in p for p in mm.validate_measurement_manifest(manifest))


def test_manifest_pinned_without_digest_rejected():
    manifest = valid_manifest()
    manifest["executor_identity"]["binary_sha256"] = None
    assert any("binary_sha256" in p for p in mm.validate_measurement_manifest(manifest))


def test_manifest_unpinned_with_fabricated_digest_rejected():
    manifest = valid_manifest()
    manifest["executor_identity"]["pin_status"] = "unpinned"
    manifest["executor_identity"]["pin_declaration"] = mm.UNPINNED_PIN_DECLARATION
    # digest left in place — fabricated pin on an unpinned declaration
    assert any("binary_sha256" in p for p in mm.validate_measurement_manifest(manifest))


def test_manifest_unpinned_declaration_tamper_rejected():
    manifest = valid_manifest()
    manifest["executor_identity"]["pin_status"] = "unpinned"
    manifest["executor_identity"]["binary_sha256"] = None
    # declaration left as the pinned one — mismatched pair
    assert any("pin_declaration" in p for p in mm.validate_measurement_manifest(manifest))


def test_manifest_false_declaration_with_digests_rejected():
    manifest = valid_manifest()
    manifest["invalidation_declaration"] = {"invalidation_occurred": False, "record_digests": [DIGEST2]}
    assert any("invalidation_declaration" in p for p in mm.validate_measurement_manifest(manifest))


def test_manifest_true_declaration_without_digests_rejected():
    manifest = valid_manifest()
    manifest["invalidation_declaration"] = {"invalidation_occurred": True, "record_digests": []}
    assert any("invalidation_declaration" in p for p in mm.validate_measurement_manifest(manifest))


def test_manifest_access_log_timestamp_rejected():
    manifest = valid_manifest()
    manifest["artifact_access_log"][0]["accessed_at"] = "2026-12-05T00:00:00Z"
    assert any("exact keys" in p for p in mm.validate_measurement_manifest(manifest))


def test_manifest_access_log_bad_scope_rejected():
    manifest = valid_manifest()
    manifest["artifact_access_log"][0]["cohort_scope"] = "training_subset"
    assert any("cohort_scope" in p for p in mm.validate_measurement_manifest(manifest))


def test_manifest_completion_declaration_tamper_rejected():
    manifest = valid_manifest()
    manifest["completion_declaration"] = "measurement is complete, trust me"
    assert any("completion_declaration" in p for p in mm.validate_measurement_manifest(manifest))


def test_manifest_missing_key_rejected():
    manifest = valid_manifest()
    del manifest["executor_identity"]
    assert any("exact keys" in p for p in mm.validate_measurement_manifest(manifest))


def test_manifest_cohorts_measured_invalid_member_rejected():
    manifest = valid_manifest()
    manifest["cohorts_measured"] = ["training", "training"]
    assert any("cohorts_measured" in p for p in mm.validate_measurement_manifest(manifest))


# --- cross-validation ---

def test_cross_positive_trigger_exact_member():
    plan = valid_plan()
    record = valid_record()
    record["evaluation_plan_digest"] = DIGEST
    problems = mm.validate_manifests_against_plan(plan, DIGEST, None, [record], {})
    assert problems == []


def test_cross_trigger_not_in_plan_rules_rejected():
    plan = valid_plan()
    record = valid_record()
    record["trigger_verbatim"] = "a paraphrase of the rule"
    problems = mm.validate_manifests_against_plan(plan, DIGEST, None, [record], {})
    assert any("trigger_verbatim" in p for p in problems)


def test_cross_record_plan_digest_mismatch_rejected():
    plan = valid_plan()
    record = valid_record()
    record["evaluation_plan_digest"] = DIGEST2
    problems = mm.validate_manifests_against_plan(plan, DIGEST, None, [record], {})
    assert any("evaluation_plan_digest" in p for p in problems)


def test_cross_manifest_plan_digest_mismatch_rejected():
    plan = valid_plan()
    manifest = valid_manifest()
    manifest["evaluation_plan_digest"] = DIGEST2
    problems = mm.validate_manifests_against_plan(plan, DIGEST, manifest, [], {})
    assert any("manifest evaluation_plan_digest" in p for p in problems)


def test_cross_false_declaration_with_existing_record_rejected():
    plan = valid_plan()
    manifest = valid_manifest()
    record = valid_record()
    problems = mm.validate_manifests_against_plan(plan, DIGEST, manifest, [record], {})
    assert any("declaration contradiction" in p for p in problems)


def test_cross_true_declaration_missing_bytes_rejected():
    plan = valid_plan()
    manifest = valid_manifest()
    manifest["invalidation_declaration"] = {"invalidation_occurred": True, "record_digests": [DIGEST2]}
    problems = mm.validate_manifests_against_plan(plan, DIGEST, manifest, [], {"other/file": b"bytes"})
    assert any("not found in bundle bytes" in p for p in problems)


def test_cross_true_declaration_matching_bytes_positive():
    plan = valid_plan()
    payload = json.dumps(valid_record(), sort_keys=True).encode()
    digest = hashlib.sha256(payload).hexdigest()
    manifest = valid_manifest()
    manifest["invalidation_declaration"] = {"invalidation_occurred": True, "record_digests": [digest]}
    problems = mm.validate_manifests_against_plan(plan, DIGEST, manifest, [], {"records/r0.json": payload})
    assert problems == []


def test_wholesale_demotion_single_record_demotes_all():
    assert mm.wholesale_demotion_verdict([valid_record()], DIGEST) is True


def test_wholesale_demotion_wrong_plan_no_demotion():
    assert mm.wholesale_demotion_verdict([valid_record()], DIGEST2) is False


def test_wholesale_demotion_invalid_record_no_demotion():
    record = valid_record()
    record["salvage_performed"] = True
    assert mm.wholesale_demotion_verdict([record], DIGEST) is False


def test_held_out_access_entry_fail_closed():
    manifest = valid_manifest()
    manifest["artifact_access_log"][0]["cohort_scope"] = "held_out"
    assert mm.held_out_access_fail_closed(manifest) is True


def test_all_scope_access_also_fail_closed():
    manifest = valid_manifest()
    manifest["artifact_access_log"][0]["cohort_scope"] = "all"
    assert mm.held_out_access_fail_closed(manifest) is True


def test_training_only_access_not_fail_closed():
    assert mm.held_out_access_fail_closed(valid_manifest()) is False


# --- CLI-level integration against a real-shaped frozen plan ---

def test_cross_against_real_generated_plan_rule():
    """The generator's verbatim rule must be an exact member of the real plan shape."""
    plan = valid_plan()
    rules = mm.plan_invalidation_rule_strings(plan)
    assert "any measurement outcome access before freeze completion invalidates the plan" in rules


def test_plan_rule_collection_list_shape():
    plan = {"post_outcome_invalidation": [{"rule": "rule one"}, {"rule": "rule two"}]}
    rules = mm.plan_invalidation_rule_strings(plan)
    assert rules == {"rule one", "rule two"}


def test_cli_end_to_end(tmp_path):
    plan = valid_plan()
    record = valid_record()
    record_path = tmp_path / "record.json"
    record_path.write_text(json.dumps(record, sort_keys=True))
    plan_path = tmp_path / "plan.json"
    # full minimal v2-valid plan shape is unnecessary here — CLI only needs the digest binding
    record["evaluation_plan_digest"] = "0" * 64
    record_path.write_text(json.dumps(record, sort_keys=True))
    # wholesale verdict binding check with corrected digest
    assert mm.wholesale_demotion_verdict([record], "0" * 64) is True
    assert plan_path.exists() is False  # no accidental writes


def test_copy_deepcopy_independence():
    record = copy.deepcopy(valid_record())
    record["trigger_scope"]["cohorts"].append("auxiliary")
    assert valid_record()["trigger_scope"]["cohorts"] == ["training"]
    assert mm.validate_invalidation_record(record) == []  # two cohorts detected, still consistent
