"""Synthetic-fixture tests for iteration-2 measurement manifest machinery.

No real measurement outcomes, no real candidates, no freeze execution — every
fixture is synthetic or produced by the freeze-plan generator in synthetic
no-measurement mode. The validators never execute solver or binary artifacts.
"""
import copy
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import generate_iteration2_freeze_plan as gen  # noqa: E402
import validate_iteration2_measurement_manifests as mm  # noqa: E402
import validate_iteration2_v2_schemas as v2  # noqa: E402

ROOT = Path(__file__).parent.parent
REAL_REPORT = ROOT / "proofs" / "replacement_recheck" / "measurement_report.json"
REF = "proofs/replacement_recheck/measurement_report.json"

DIGEST = "a" * 64
DIGEST2 = "b" * 64
COMMIT = "c" * 40

_PLAN_CACHE = {}


def valid_plan():
    """A schema-valid frozen real-shaped plan — built by the real generator, then
    coherently amended to pinned_binary executor + producer_declared provenance with
    pinned policy document (the generator only emits synthetic dry-run mode)."""
    if "plan" not in _PLAN_CACHE:
        report, data, problems = gen.load_iteration1_report(REAL_REPORT)
        assert problems == []
        plan, problems = gen.build_plan(report, data, REF, None)
        assert problems == []
        plan["measurement_executor"] = {
            "mode": "pinned_binary",
            "source_commit": COMMIT,
            "binary_sha256": DIGEST2,
            "version": "mumei 0.1.0",
        }
        plan["candidate_generation"]["provenance"] = {
            "class": "producer_declared",
            "trust_basis": v2.PRODUCER_DECLARED_TRUST_BASIS,
        }
        plan["candidate_generation"]["policy_document"] = {"reference": "policy.json", "sha256": "d" * 64}
        plan["candidate_generation"]["refusals"] = {"reference": "candidates/refusals.json", "sha256": "d" * 64, "byte_count": 2}
        plan["candidate_generation"]["refused_rows"] = []
        plan["plan_digest"] = v2.plan_digest(plan)
        assert v2.validate_plan_v2(plan) == []
        _PLAN_CACHE["plan"] = plan
    return copy.deepcopy(_PLAN_CACHE["plan"])


def plan_digest_value():
    return v2.plan_digest(valid_plan())


def real_rule():
    return v2.REQUIRED_INVALIDATION_RULES[0]


def valid_record():
    return {
        "schema_version": mm.INVALIDATION_RECORD_SCHEMA,
        "evaluation_plan_digest": plan_digest_value(),
        "trigger_verbatim": real_rule(),
        "trigger_source": "measurement executor observation",
        "trigger_scope": {"cohorts": ["training"], "entire_measurement": False},
        "invalidation_effect": "entire_measurement",
        "evidence_reference": {"reference": "executor-log.json", "sha256": DIGEST2},
        "actor_identity": "measurement-executor-session",
        "declared_timestamp": "2026-12-05T00:00:00Z",
        "trust_boundary": mm.RECORD_TRUST_BOUNDARY,
        "salvage_performed": False,
    }


def valid_manifest():
    return {
        "schema_version": mm.MANIFEST_SCHEMA,
        "evaluation_plan_digest": plan_digest_value(),
        "executor_identity": {
            "binary_version": "mumei 0.1.0",
            "source_commit": COMMIT,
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
                "access_phase": "measurement",
            }
        ],
        "invalidation_declaration": {"invalidation_occurred": False, "record_digests": []},
        "completion_declaration": mm.COMPLETION_DECLARATION,
        "actor_identity": "measurement-executor-session",
        "declared_timestamp": "2026-12-05T00:00:00Z",
        "trust_boundary": mm.MANIFEST_TRUST_BOUNDARY,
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


def test_positive_invalidation_declared_with_digests():
    manifest = valid_manifest()
    manifest["invalidation_declaration"] = {"invalidation_occurred": True, "record_digests": [DIGEST2]}
    assert mm.validate_measurement_manifest(manifest) == []


def test_positive_measurement_phase_held_out_access_is_legitimate():
    """Blocking-1 fix: measuring the held_out cohort REQUIRES reading held_out
    artifacts — measurement-phase access must be valid, only pre-measurement is forbidden."""
    manifest = valid_manifest()
    manifest["cohorts_measured"] = ["held_out"]
    manifest["artifact_access_log"] = [
        {
            "script_identity": "measure_iteration2.py@v0",
            "artifact_reference": "artifact://candidates/held_out",
            "artifact_sha256": DIGEST2,
            "cohort_scope": "held_out",
            "access_phase": "measurement",
        }
    ]
    assert mm.validate_measurement_manifest(manifest) == []
    assert mm.held_out_access_fail_closed(manifest) is False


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


def test_manifest_source_commit_non_hex_rejected():
    manifest = valid_manifest()
    manifest["executor_identity"]["source_commit"] = "not-a-commit-hash"
    assert any("source_commit" in p for p in mm.validate_measurement_manifest(manifest))


def test_manifest_source_commit_uppercase_rejected():
    manifest = valid_manifest()
    manifest["executor_identity"]["source_commit"] = "C" * 40
    assert any("source_commit" in p for p in mm.validate_measurement_manifest(manifest))


def test_manifest_pinned_without_digest_rejected():
    manifest = valid_manifest()
    manifest["executor_identity"]["binary_sha256"] = None
    assert any("binary_sha256" in p for p in mm.validate_measurement_manifest(manifest))


def test_manifest_unpinned_with_fabricated_digest_rejected():
    manifest = valid_manifest()
    manifest["executor_identity"]["pin_status"] = "unpinned"
    manifest["executor_identity"]["pin_declaration"] = mm.UNPINNED_PIN_DECLARATION
    assert any("binary_sha256" in p for p in mm.validate_measurement_manifest(manifest))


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


def test_manifest_access_log_missing_phase_rejected():
    manifest = valid_manifest()
    del manifest["artifact_access_log"][0]["access_phase"]
    assert any("exact keys" in p for p in mm.validate_measurement_manifest(manifest))


def test_manifest_access_log_bad_phase_rejected():
    manifest = valid_manifest()
    manifest["artifact_access_log"][0]["access_phase"] = "during"
    assert any("access_phase" in p for p in mm.validate_measurement_manifest(manifest))


def test_manifest_empty_log_with_measured_cohorts_rejected():
    """Blocking-1 fix: empty log + non-empty cohorts_measured is a contradiction —
    measurement necessarily accesses cohort artifacts."""
    manifest = valid_manifest()
    manifest["artifact_access_log"] = []
    assert any("contradicts" in p for p in mm.validate_measurement_manifest(manifest))


def test_manifest_measured_cohort_without_measurement_coverage_rejected():
    manifest = valid_manifest()
    manifest["artifact_access_log"][0]["access_phase"] = "post_measurement"
    assert any("no measurement-phase entry covers" in p for p in mm.validate_measurement_manifest(manifest))


def test_manifest_completion_declaration_tamper_rejected():
    manifest = valid_manifest()
    manifest["completion_declaration"] = "measurement is complete, trust me"
    assert any("completion_declaration" in p for p in mm.validate_measurement_manifest(manifest))


def test_manifest_missing_key_rejected():
    manifest = valid_manifest()
    del manifest["executor_identity"]
    assert any("exact keys" in p for p in mm.validate_measurement_manifest(manifest))


def test_manifest_cohorts_measured_duplicate_rejected():
    manifest = valid_manifest()
    manifest["cohorts_measured"] = ["training", "training"]
    assert any("cohorts_measured" in p for p in mm.validate_measurement_manifest(manifest))


def test_manifest_trust_boundary_mentions_access_phase():
    """Blocking-1 fix: access_phase declaration must be inside the trust boundary text."""
    assert "access_phase" in mm.MANIFEST_TRUST_BOUNDARY


# --- cross-validation ---

def test_cross_positive_valid_pair():
    plan = valid_plan()
    record = valid_record()
    evidence = b"executor log bytes"
    record["evidence_reference"] = {"reference": "executor-log.json", "sha256": hashlib.sha256(evidence).hexdigest()}
    problems = mm.validate_manifests_against_plan(plan, plan_digest_value(), None, [record], {"executor-log.json": evidence})
    assert problems == []


def test_cross_trigger_not_in_rules_rejected():
    plan = valid_plan()
    record = valid_record()
    record["trigger_verbatim"] = "a paraphrase of the rule"
    evidence = b"e"
    record["evidence_reference"] = {"reference": "executor-log.json", "sha256": hashlib.sha256(evidence).hexdigest()}
    problems = mm.validate_manifests_against_plan(plan, plan_digest_value(), None, [record], {"executor-log.json": evidence})
    assert any("trigger_verbatim" in p for p in problems)


def test_cross_legacy_single_rule_trigger_shape_no_rules():
    """Blocking-4 fix: legacy {rule: ...} shape yields no exact members — records
    quoting it are rejected because the pinned array shape is the only source."""
    plan = valid_plan()
    plan["post_outcome_invalidation"] = {"rule": real_rule()}
    assert mm.plan_invalidation_rule_strings(plan) == set()


def test_cross_record_plan_digest_mismatch_rejected():
    plan = valid_plan()
    record = valid_record()
    record["evaluation_plan_digest"] = DIGEST2
    evidence = b"e"
    record["evidence_reference"] = {"reference": "executor-log.json", "sha256": hashlib.sha256(evidence).hexdigest()}
    problems = mm.validate_manifests_against_plan(plan, plan_digest_value(), None, [record], {"executor-log.json": evidence})
    assert any("evaluation_plan_digest" in p for p in problems)


def test_cross_schema_invalid_plan_rejected():
    """Blocking-4 fix: binding to a schema-invalid plan fails closed."""
    plan = valid_plan()
    del plan["classification"]
    record = valid_record()
    problems = mm.validate_manifests_against_plan(plan, plan_digest_value(), None, [record], {})
    assert any("schema-invalid" in p for p in problems)


def test_cross_plan_embedded_digest_mismatch_rejected():
    plan = valid_plan()
    plan["plan_digest"] = "0" * 64  # tampered embedded digest
    record = valid_record()
    problems = mm.validate_manifests_against_plan(plan, plan_digest_value(), None, [record], {})
    assert any("schema-invalid" in p for p in problems)


def test_cross_manifest_plan_digest_mismatch_rejected():
    plan = valid_plan()
    manifest = valid_manifest()
    manifest["evaluation_plan_digest"] = DIGEST2
    problems = mm.validate_manifests_against_plan(plan, plan_digest_value(), manifest, [], {})
    assert any("manifest evaluation_plan_digest" in p for p in problems)


def test_cross_false_declaration_with_existing_record_rejected():
    plan = valid_plan()
    manifest = valid_manifest()
    record = valid_record()
    problems = mm.validate_manifests_against_plan(plan, plan_digest_value(), manifest, [record], {})
    assert any("declaration contradiction" in p for p in problems)


def test_cross_true_declaration_missing_bytes_rejected():
    plan = valid_plan()
    manifest = valid_manifest()
    manifest["invalidation_declaration"] = {"invalidation_occurred": True, "record_digests": [DIGEST2]}
    problems = mm.validate_manifests_against_plan(plan, plan_digest_value(), manifest, [], {"other/file": b"bytes"})
    assert any("exactly equal" in p for p in problems)


def test_cross_true_declaration_unrelated_bytes_digest_rejected():
    """Blocking-2 reproduction: declaring the digest of unrelated bundle bytes must fail —
    the bytes must parse as a valid plan-bound record, not merely exist."""
    plan = valid_plan()
    junk = b"junk bytes"
    manifest = valid_manifest()
    manifest["invalidation_declaration"] = {"invalidation_occurred": True, "record_digests": [hashlib.sha256(junk).hexdigest()]}
    problems = mm.validate_manifests_against_plan(plan, plan_digest_value(), manifest, [], {"junk.json": junk})
    assert any("exactly equal" in p for p in problems)


def test_cross_true_declaration_exact_match_positive():
    plan = valid_plan()
    record = valid_record()
    evidence = b"executor log bytes"
    record["evidence_reference"] = {"reference": "executor-log.json", "sha256": hashlib.sha256(evidence).hexdigest()}
    record_bytes = json.dumps(record, sort_keys=True).encode()
    record_digest = hashlib.sha256(record_bytes).hexdigest()
    manifest = valid_manifest()
    manifest["invalidation_declaration"] = {"invalidation_occurred": True, "record_digests": [record_digest]}
    bundle = {"records/r0.json": record_bytes, "executor-log.json": evidence}
    problems = mm.validate_manifests_against_plan(plan, plan_digest_value(), manifest, [], bundle)
    assert problems == []


def test_cross_undeclared_valid_record_rejected():
    """Blocking-2 reproduction: a valid record present in bundle bytes but not
    declared in the manifest must fail exact-match."""
    plan = valid_plan()
    record = valid_record()
    evidence = b"executor log bytes"
    record["evidence_reference"] = {"reference": "executor-log.json", "sha256": hashlib.sha256(evidence).hexdigest()}
    record_bytes = json.dumps(record, sort_keys=True).encode()
    other_record = valid_record()
    other_bytes = json.dumps(other_record, sort_keys=True).encode()
    manifest = valid_manifest()
    manifest["invalidation_declaration"] = {"invalidation_occurred": True, "record_digests": [hashlib.sha256(record_bytes).hexdigest()]}
    bundle = {
        "records/r0.json": record_bytes,
        "records/r1.json": other_bytes,  # valid but undeclared
        "executor-log.json": evidence,
    }
    problems = mm.validate_manifests_against_plan(plan, plan_digest_value(), manifest, [], bundle)
    assert any("exactly equal" in p for p in problems)


def test_cross_evidence_reference_missing_rejected():
    """Blocking-3 reproduction: evidence_reference pointing nowhere must fail."""
    plan = valid_plan()
    record = valid_record()
    record["evidence_reference"] = {"reference": "missing.json", "sha256": "0" * 64}
    problems = mm.validate_manifests_against_plan(plan, plan_digest_value(), None, [record], {"other.json": b"x"})
    assert any("not present in bundle" in p for p in problems)


def test_cross_evidence_reference_digest_mismatch_rejected():
    plan = valid_plan()
    record = valid_record()
    record["evidence_reference"] = {"reference": "executor-log.json", "sha256": "0" * 64}
    problems = mm.validate_manifests_against_plan(plan, plan_digest_value(), None, [record], {"executor-log.json": b"real bytes"})
    assert any("digest binding broken" in p for p in problems)


def test_cross_evidence_reference_no_bundle_fail_closed():
    plan = valid_plan()
    record = valid_record()
    problems = mm.validate_manifests_against_plan(plan, plan_digest_value(), None, [record], {})
    assert any("fail closed" in p for p in problems)


def test_wholesale_demotion_single_record_demotes_all():
    assert mm.wholesale_demotion_verdict([valid_record()], plan_digest_value()) is True


def test_wholesale_demotion_wrong_plan_no_demotion():
    assert mm.wholesale_demotion_verdict([valid_record()], DIGEST2) is False


def test_wholesale_demotion_invalid_record_no_demotion():
    record = valid_record()
    record["salvage_performed"] = True
    assert mm.wholesale_demotion_verdict([record], plan_digest_value()) is False


def test_pre_measurement_held_out_access_fail_closed():
    manifest = valid_manifest()
    manifest["artifact_access_log"][0]["cohort_scope"] = "held_out"
    manifest["artifact_access_log"][0]["access_phase"] = "pre_measurement"
    assert mm.held_out_access_fail_closed(manifest) is True


def test_pre_measurement_all_scope_fail_closed():
    manifest = valid_manifest()
    manifest["artifact_access_log"][0]["cohort_scope"] = "all"
    manifest["artifact_access_log"][0]["access_phase"] = "pre_measurement"
    assert mm.held_out_access_fail_closed(manifest) is True


def test_training_only_access_not_fail_closed():
    assert mm.held_out_access_fail_closed(valid_manifest()) is False


def test_post_measurement_held_out_not_fail_closed():
    """Post-measurement access cannot contaminate already-produced outcomes."""
    manifest = valid_manifest()
    manifest["artifact_access_log"][0]["cohort_scope"] = "held_out"
    manifest["artifact_access_log"][0]["access_phase"] = "post_measurement"
    assert mm.held_out_access_fail_closed(manifest) is False




def test_cross_false_declaration_bundle_scan_detects_valid_record():
    """Residual-blocking reproduction: a valid record present only in bundle bytes
    (never passed as a parsed object) must still contradict a false declaration."""
    plan = valid_plan()
    record = valid_record()
    evidence = b"executor log bytes"
    record["evidence_reference"] = {"reference": "executor-log.json", "sha256": hashlib.sha256(evidence).hexdigest()}
    record_bytes = json.dumps(record, sort_keys=True).encode()
    manifest = valid_manifest()  # declares invalidation_occurred false
    bundle = {"records/r0.json": record_bytes, "executor-log.json": evidence}
    problems = mm.validate_manifests_against_plan(plan, plan_digest_value(), manifest, [], bundle)
    assert any("declaration contradiction" in p for p in problems)


def test_cross_pre_measurement_held_out_access_false_declaration_rejected():
    """Residual-blocking reproduction: pre-measurement held_out access is an
    invalidation trigger — a false declaration cannot ignore it."""
    plan = valid_plan()
    manifest = valid_manifest()
    manifest["artifact_access_log"] = [
        {
            "script_identity": "measure_iteration2.py@v0",
            "artifact_reference": "artifact://candidates/held_out",
            "artifact_sha256": DIGEST2,
            "cohort_scope": "held_out",
            "access_phase": "pre_measurement",
        },
        valid_manifest()["artifact_access_log"][0],
    ]
    problems = mm.validate_manifests_against_plan(plan, plan_digest_value(), manifest, [], {"x": b"y"})
    assert any("invalidation trigger" in p for p in problems)


def test_cross_pre_measurement_held_out_access_true_without_record_rejected():
    """True declaration without a record quoting the held_out access rule is insufficient."""
    plan = valid_plan()
    manifest = valid_manifest()
    manifest["artifact_access_log"] = [
        {
            "script_identity": "measure_iteration2.py@v0",
            "artifact_reference": "artifact://candidates/held_out",
            "artifact_sha256": DIGEST2,
            "cohort_scope": "held_out",
            "access_phase": "pre_measurement",
        },
        valid_manifest()["artifact_access_log"][0],
    ]
    # declare invalidation with a record quoting a DIFFERENT rule
    record = valid_record()
    record["trigger_verbatim"] = v2.REQUIRED_INVALIDATION_RULES[1]
    evidence = b"executor log bytes"
    record["evidence_reference"] = {"reference": "executor-log.json", "sha256": hashlib.sha256(evidence).hexdigest()}
    record_bytes = json.dumps(record, sort_keys=True).encode()
    manifest["invalidation_declaration"] = {"invalidation_occurred": True, "record_digests": [hashlib.sha256(record_bytes).hexdigest()]}
    bundle = {"records/r0.json": record_bytes, "executor-log.json": evidence}
    problems = mm.validate_manifests_against_plan(plan, plan_digest_value(), manifest, [], bundle)
    assert any("held_out access rule" in p for p in problems)


def test_cross_pre_measurement_held_out_access_true_with_record_positive():
    """True declaration + valid record quoting the exact held_out rule is consistent."""
    plan = valid_plan()
    manifest = valid_manifest()
    manifest["artifact_access_log"] = [
        {
            "script_identity": "measure_iteration2.py@v0",
            "artifact_reference": "artifact://candidates/held_out",
            "artifact_sha256": DIGEST2,
            "cohort_scope": "held_out",
            "access_phase": "pre_measurement",
        },
        valid_manifest()["artifact_access_log"][0],
    ]
    record = valid_record()  # quotes REQUIRED_INVALIDATION_RULES[0] — the held_out access rule
    evidence = b"executor log bytes"
    record["evidence_reference"] = {"reference": "executor-log.json", "sha256": hashlib.sha256(evidence).hexdigest()}
    record_bytes = json.dumps(record, sort_keys=True).encode()
    manifest["invalidation_declaration"] = {"invalidation_occurred": True, "record_digests": [hashlib.sha256(record_bytes).hexdigest()]}
    bundle = {"records/r0.json": record_bytes, "executor-log.json": evidence}
    problems = mm.validate_manifests_against_plan(plan, plan_digest_value(), manifest, [], bundle)
    assert problems == []




def synthetic_plan():
    """The generator's native dry-run output — synthetic_no_measurement executor."""
    plan = valid_plan()
    plan["measurement_executor"] = {"mode": "synthetic_no_measurement"}
    plan["candidate_generation"]["provenance"] = {"class": "synthetic", "note": "synthetic dry-run placeholder — no real candidate bytes exist; this plan is never a real freeze"}
    plan["candidate_generation"]["policy_document"] = None
    plan["plan_digest"] = v2.plan_digest(plan)
    assert v2.validate_plan_v2(plan) == []
    return plan


def test_cross_synthetic_plan_rejects_completion_manifest():
    """43-blocking reproduction: a completion manifest must never bind to a
    synthetic_no_measurement plan — no measurement exists to complete."""
    plan = synthetic_plan()
    manifest = valid_manifest()
    manifest["evaluation_plan_digest"] = v2.plan_digest(plan)
    problems = mm.validate_manifests_against_plan(plan, v2.plan_digest(plan), manifest, [], {})
    assert any("synthetic_no_measurement" in p for p in problems)


def test_cross_synthetic_plan_record_only_validation_unaffected():
    """Record-only validation against a synthetic plan is fine — records are
    shape/digest evidence independent of measurement existence."""
    plan = synthetic_plan()
    record = valid_record()
    record["evaluation_plan_digest"] = v2.plan_digest(plan)
    evidence = b"executor log bytes"
    record["evidence_reference"] = {"reference": "executor-log.json", "sha256": hashlib.sha256(evidence).hexdigest()}
    problems = mm.validate_manifests_against_plan(plan, v2.plan_digest(plan), None, [record], {"executor-log.json": evidence})
    assert problems == []


def test_cross_executor_binary_sha256_mismatch_rejected():
    plan = valid_plan()
    manifest = valid_manifest()
    manifest["executor_identity"]["binary_sha256"] = "0" * 64
    problems = mm.validate_manifests_against_plan(plan, plan_digest_value(), manifest, [], {})
    assert any("binary_sha256" in p for p in problems)


def test_cross_executor_source_commit_mismatch_rejected():
    plan = valid_plan()
    manifest = valid_manifest()
    manifest["executor_identity"]["source_commit"] = "0" * 40
    problems = mm.validate_manifests_against_plan(plan, plan_digest_value(), manifest, [], {})
    assert any("source_commit" in p for p in problems)


def test_cross_executor_version_mismatch_rejected():
    plan = valid_plan()
    manifest = valid_manifest()
    manifest["executor_identity"]["binary_version"] = "mumei 9.9.9"
    problems = mm.validate_manifests_against_plan(plan, plan_digest_value(), manifest, [], {})
    assert any("binary_version" in p for p in problems)


def test_cross_executor_unpinned_against_pinned_plan_rejected():
    """43-blocking reproduction: an honest unpinned declaration cannot satisfy a
    pinned_binary plan — fail closed."""
    plan = valid_plan()
    manifest = valid_manifest()
    manifest["executor_identity"]["pin_status"] = "unpinned"
    manifest["executor_identity"]["binary_sha256"] = None
    manifest["executor_identity"]["pin_declaration"] = mm.UNPINNED_PIN_DECLARATION
    problems = mm.validate_manifests_against_plan(plan, plan_digest_value(), manifest, [], {})
    assert any("unpinned" in p for p in problems)


def test_cross_executor_exact_match_positive():
    plan = valid_plan()
    manifest = valid_manifest()
    problems = mm.validate_manifests_against_plan(plan, plan_digest_value(), manifest, [], {"x": b"y"})
    assert problems == []


# --- CLI-level integration ---

def test_plan_rules_collection_exact_array_only():
    plan = valid_plan()
    rules = mm.plan_invalidation_rule_strings(plan)
    assert real_rule() in rules
    assert len(rules) == len(v2.REQUIRED_INVALIDATION_RULES)


def test_copy_deepcopy_independence():
    record = copy.deepcopy(valid_record())
    record["trigger_scope"]["cohorts"].append("auxiliary")
    assert valid_record()["trigger_scope"]["cohorts"] == ["training"]
    assert mm.validate_invalidation_record(record) == []
