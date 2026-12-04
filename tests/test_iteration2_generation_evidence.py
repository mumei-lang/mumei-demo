"""Negative-heavy tests for the iteration-2 generation policy / evidence validators.

Synthetic fixtures only — no real generation, no LLM execution, no real candidates.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import validate_iteration2_generation_evidence as ge  # noqa: E402

DIGEST = "a" * 64
DIGEST2 = "b" * 64


def valid_policy():
    return {
        "schema_version": ge.POLICY_SCHEMA,
        "policy_id": "iteration2-generation-policy-v1",
        "inputs_allowlist": list(ge.REQUIRED_INPUTS_ALLOWLIST),
        "forbidden_inputs": list(ge.REQUIRED_FORBIDDEN_INPUTS),
        "uniform_blind_declaration": ge.POLICY_UNIFORM_BLIND_DECLARATION,
        "cohort_independence_declaration": ge.POLICY_COHORT_INDEPENDENCE_DECLARATION,
        "llm_identity": {
            "provider": "synthetic-provider",
            "model": "synthetic-model-v0",
            "prompt_template_sha256": DIGEST,
            "decode_parameters": {"seed": 42, "temperature": "0"},
        },
        "output_artifact_rule": {
            "artifact_format": "mumei-demo.iteration2-candidate/v1",
            "digest_algorithm": "sha256",
            "per_row_artifacts": True,
        },
        "candidate_artifact_format": "mumei-demo.iteration2-candidate/v1",
        "llm_output_boundary": ge.POLICY_LLM_BOUNDARY,
    }


def valid_evidence():
    return {
        "schema_version": ge.EVIDENCE_SCHEMA,
        "policy_document": {"reference": "synthetic://policy", "sha256": DIGEST},
        "workspace_manifest": [
            {"path": "candidates/PY03-D05/run1.json", "sha256": DIGEST, "byte_count": 100},
            {"path": "prompts/strengthen.txt", "sha256": DIGEST2, "byte_count": 50},
        ],
        "access_log": [
            {"artifact_reference": "synthetic://benchmark-metadata", "artifact_sha256": DIGEST, "declared_purpose": "original benchmark defect metadata input"},
        ],
        "completion_declaration": {
            "declared_timestamp": "2026-12-05T00:00:00Z",
            "candidate_manifest_digest": DIGEST,
            "actor_identity": "synthetic-generation-session",
        },
        "trust_boundary": ge.EVIDENCE_TRUST_BOUNDARY,
        "timestamped_commitment": None,
        "row_artifact_chain": [
            {
                "cohort_key": {"id": "PY03-D05", "run": 1},
                "prompt_reference": "generation/prompts/PY03-D05/run1.txt",
                "prompt_sha256": DIGEST,
                "draft_reference": "generation/drafts/PY03-D05/run1.json",
                "draft_sha256": DIGEST2,
                "candidate_reference": "artifact://candidates/PY03-D05/run1.json",
                "candidate_sha256": DIGEST,
            }
        ],
    }


def test_policy_positive():
    assert ge.validate_generation_policy(valid_policy()) == []


def test_evidence_positive():
    assert ge.validate_generation_evidence(valid_evidence()) == []


def test_policy_schema_mismatch():
    policy = valid_policy()
    policy["schema_version"] = "wrong"
    assert any("schema" in p for p in ge.validate_generation_policy(policy))


def test_policy_exact_keys_extra():
    policy = valid_policy()
    policy["extra"] = 1
    assert any("exact keys" in p for p in ge.validate_generation_policy(policy))


def test_forbidden_input_missing():
    policy = valid_policy()
    policy["forbidden_inputs"] = ge.REQUIRED_FORBIDDEN_INPUTS[:2]
    assert any("missing required verbatim forbidden input" in p for p in ge.validate_generation_policy(policy))


def test_forbidden_input_duplicate():
    policy = valid_policy()
    policy["forbidden_inputs"] = ge.REQUIRED_FORBIDDEN_INPUTS + [ge.REQUIRED_FORBIDDEN_INPUTS[0]]
    assert any("duplicates prohibited" in p for p in ge.validate_generation_policy(policy))


def test_inputs_allowlist_missing_required():
    policy = valid_policy()
    policy["inputs_allowlist"] = ["original benchmark defect metadata"]
    assert any("missing required verbatim input" in p for p in ge.validate_generation_policy(policy))


def test_cohort_assignment_in_allowlist_rejected():
    policy = valid_policy()
    policy["inputs_allowlist"] = ge.REQUIRED_INPUTS_ALLOWLIST + ["cohort assignments"]
    assert any("cohort" in p for p in ge.validate_generation_policy(policy))


def test_uniform_blind_declaration_wrong():
    policy = valid_policy()
    policy["uniform_blind_declaration"] = "visible rows may use outcomes"
    assert any("uniform-blind" in p for p in ge.validate_generation_policy(policy))


def test_cohort_independence_declaration_wrong():
    policy = valid_policy()
    policy["cohort_independence_declaration"] = "we look at cohorts sometimes"
    assert any("cohort-independence" in p for p in ge.validate_generation_policy(policy))


def test_llm_identity_missing_fields():
    policy = valid_policy()
    del policy["llm_identity"]["prompt_template_sha256"]
    assert any("exact keys" in p for p in ge.validate_generation_policy(policy))
    policy2 = valid_policy()
    policy2["llm_identity"]["prompt_template_sha256"] = "bad"
    assert any("malformed sha256" in p for p in ge.validate_generation_policy(policy2))
    policy3 = valid_policy()
    policy3["llm_identity"]["decode_parameters"] = {}
    assert any("decode_parameters" in p for p in ge.validate_generation_policy(policy3))


def test_decode_parameters_float_rejected():
    policy = valid_policy()
    policy["llm_identity"]["decode_parameters"] = {"temperature": 0.7}
    problems = ge.validate_generation_policy(policy)
    assert any("scalars only" in p or "floats prohibited" in p for p in problems)


def test_output_artifact_rule_wrong_format():
    policy = valid_policy()
    policy["output_artifact_rule"]["artifact_format"] = "arbitrary"
    assert any("iteration2-candidate/v1" in p for p in ge.validate_generation_policy(policy))


def test_llm_boundary_wrong():
    policy = valid_policy()
    policy["llm_output_boundary"] = "LLM output is trustworthy"
    assert any("boundary" in p for p in ge.validate_generation_policy(policy))


def test_secret_like_key_rejected():
    policy = valid_policy()
    policy["llm_identity"]["api_key"] = "x"
    assert any("secret-looking key" in p for p in ge.validate_generation_policy(policy))
    policy2 = valid_policy()
    policy2["llm_identity"]["decode_parameters"]["auth_token"] = "x"
    assert any("secret-looking key" in p for p in ge.validate_generation_policy(policy2))


def test_secret_like_long_string_value_rejected():
    evidence = valid_evidence()
    evidence["access_log"][0]["declared_purpose"] = "using the bearer token for authentication purposes"
    assert any("secret-looking string" in p for p in ge.validate_generation_evidence(evidence))


def test_float_anywhere_rejected():
    evidence = valid_evidence()
    evidence["workspace_manifest"][0]["byte_count"] = 100.0
    assert any("floats prohibited" in p or "byte_count" in p for p in ge.validate_generation_evidence(evidence))


def test_evidence_absolute_path_rejected():
    evidence = valid_evidence()
    evidence["workspace_manifest"][0]["path"] = "/etc/passwd"
    assert any("absolute paths prohibited" in p for p in ge.validate_generation_evidence(evidence))


def test_evidence_path_traversal_rejected():
    evidence = valid_evidence()
    evidence["workspace_manifest"][0]["path"] = "../outside.json"
    assert any("path traversal prohibited" in p for p in ge.validate_generation_evidence(evidence))


def test_evidence_duplicate_path_rejected():
    evidence = valid_evidence()
    evidence["workspace_manifest"].append(dict(evidence["workspace_manifest"][0]))
    assert any("duplicate path" in p for p in ge.validate_generation_evidence(evidence))


def test_evidence_digest_malformed():
    evidence = valid_evidence()
    evidence["workspace_manifest"][0]["sha256"] = "zz"
    assert any("malformed sha256" in p for p in ge.validate_generation_evidence(evidence))
    evidence2 = valid_evidence()
    evidence2["completion_declaration"]["candidate_manifest_digest"] = "0"
    assert any("candidate_manifest_digest" in p for p in ge.validate_generation_evidence(evidence2))


def test_access_log_iteration2_outcome_rejected():
    evidence = valid_evidence()
    evidence["access_log"].append({
        "artifact_reference": "synthetic://iteration-2-outcomes-draft",
        "artifact_sha256": DIGEST,
        "declared_purpose": "checking iteration-2 outcome report",
    })
    assert any("iteration-2" in p for p in ge.validate_generation_evidence(evidence))


def test_access_log_cohort_assignment_rejected():
    evidence = valid_evidence()
    evidence["access_log"].append({
        "artifact_reference": "synthetic://cohort-assignment-table",
        "artifact_sha256": DIGEST,
        "declared_purpose": "cohort assignment consultation",
    })
    assert any("cohort" in p and "independence" in p for p in ge.validate_generation_evidence(evidence))


def test_timestamped_commitment_optional_null_ok():
    evidence = valid_evidence()
    assert ge.validate_generation_evidence(evidence) == []
    evidence["timestamped_commitment"] = {"kind": "sigsum", "reference": "synthetic://sigsum-proof", "note": "opaque reference, not verified in this lane"}
    assert ge.validate_generation_evidence(evidence) == []


def test_timestamped_commitment_verified_claim_rejected():
    evidence = valid_evidence()
    evidence["timestamped_commitment"] = {"kind": "sigsum", "reference": "x", "note": "verified timestamp proves authentic ordering"}
    assert any("never claim verified authenticity" in p for p in ge.validate_generation_evidence(evidence))


def test_timestamped_commitment_bad_kind():
    evidence = valid_evidence()
    evidence["timestamped_commitment"] = {"kind": "magic", "reference": "x", "note": ""}
    assert any("kind" in p for p in ge.validate_generation_evidence(evidence))


def test_trust_boundary_wrong():
    evidence = valid_evidence()
    evidence["trust_boundary"] = "everything here is verified"
    assert any("trust_boundary" in p for p in ge.validate_generation_evidence(evidence))


def test_evidence_exact_keys_extra():
    evidence = valid_evidence()
    evidence["verified"] = True
    assert any("exact keys" in p for p in ge.validate_generation_evidence(evidence))


def test_cli_positive_and_negative(tmp_path):
    import hashlib
    policy_file = tmp_path / "policy.json"
    raw = json.dumps(valid_policy()).encode("utf-8")
    policy_file.write_bytes(raw)
    evidence_file = tmp_path / "evidence.json"
    chained = valid_evidence()
    chained["policy_document"]["sha256"] = hashlib.sha256(raw).hexdigest()
    evidence_file.write_text(json.dumps(chained))
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "validate_iteration2_generation_evidence.py"),
         "--policy", str(policy_file), "--evidence", str(evidence_file)],
        capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stdout
    bad = valid_policy()
    bad["forbidden_inputs"] = []
    policy_file.write_text(json.dumps(bad))
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "validate_iteration2_generation_evidence.py"),
         "--policy", str(policy_file)],
        capture_output=True, text=True,
    )
    assert proc.returncode != 0


def test_cli_duplicate_json_keys_rejected(tmp_path):
    policy_file = tmp_path / "policy.json"
    policy_file.write_text('{"schema_version": "a", "schema_version": "b"}')
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "validate_iteration2_generation_evidence.py"),
         "--policy", str(policy_file)],
        capture_output=True, text=True,
    )
    assert proc.returncode != 0
    assert "duplicate" in proc.stdout


def test_cli_policy_digest_chain_mismatch_fail_closed(tmp_path):
    import hashlib
    policy_file = tmp_path / "policy.json"
    policy_file.write_bytes(json.dumps(valid_policy()).encode("utf-8"))
    evidence_file = tmp_path / "evidence.json"
    # evidence pins an arbitrary digest that does not match the policy bytes
    evidence_file.write_text(json.dumps(valid_evidence()))
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "validate_iteration2_generation_evidence.py"),
         "--policy", str(policy_file), "--evidence", str(evidence_file)],
        capture_output=True, text=True,
    )
    assert proc.returncode != 0
    assert "digest chain broken" in proc.stdout
    # whitespace-only difference must also break the chain
    raw2 = json.dumps(valid_policy(), indent=2).encode("utf-8")
    policy_file.write_bytes(raw2)
    chained = valid_evidence()
    chained["policy_document"]["sha256"] = hashlib.sha256(json.dumps(valid_policy()).encode("utf-8")).hexdigest()
    evidence_file.write_text(json.dumps(chained))
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "validate_iteration2_generation_evidence.py"),
         "--policy", str(policy_file), "--evidence", str(evidence_file)],
        capture_output=True, text=True,
    )
    assert proc.returncode != 0
    assert "digest chain broken" in proc.stdout


def test_allowlist_forbidden_concept_contradiction():
    for bad in (
        "iteration-1 outcome fields",
        "iteration-2 evaluation plan",
        "measurement artifacts",
        "decision table contents",
        "classification feedback",
        "cohort assignment table",
    ):
        policy = valid_policy()
        policy["inputs_allowlist"] = ge.REQUIRED_INPUTS_ALLOWLIST + [bad]
        problems = ge.validate_generation_policy(policy)
        assert any("forbidden concept" in p for p in problems), bad


def test_row_artifact_chain_required():
    evidence = valid_evidence()
    del evidence["row_artifact_chain"]
    assert any("exact keys" in p for p in ge.validate_generation_evidence(evidence))


def test_row_artifact_chain_malformed_entries():
    evidence = valid_evidence()
    evidence["row_artifact_chain"][0]["prompt_reference"] = "/absolute"
    assert any("prompt_reference" in p for p in ge.validate_generation_evidence(evidence))
    evidence2 = valid_evidence()
    evidence2["row_artifact_chain"][0]["draft_sha256"] = "bad"
    assert any("draft_sha256" in p for p in ge.validate_generation_evidence(evidence2))
    evidence3 = valid_evidence()
    evidence3["row_artifact_chain"].append(dict(evidence3["row_artifact_chain"][0]))
    assert any("duplicate" in p for p in ge.validate_generation_evidence(evidence3))
    evidence4 = valid_evidence()
    evidence4["row_artifact_chain"][0]["prompt_reference"] = "../escape"
    assert any("prompt_reference" in p for p in ge.validate_generation_evidence(evidence4))
