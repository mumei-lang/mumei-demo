"""Closed-world checks for the unified reviewer CLI and dashboard projection."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import evidence_completeness_matrix as matrix  # noqa: E402
import run_io_behavioral_refinement as io  # noqa: E402
import unified_reviewer_ux as ux  # noqa: E402

BENCH = ROOT / "proofs/high-performance-verified-benchmarks/fixture.json"
RUNTIME = ROOT / "tests/fixtures/option-taxonomy/mumei-runtime.json"
BINDING = ROOT / "schemas/option-taxonomy/workflow-lane-binding.v1.json"
CERT = ROOT / "scenarios/real_migration_ymd2ord/mumei/ymd2ord.proof.json"
CLI = ROOT / "scripts/unified_reviewer_ux.py"
HEX = "f" * 64


def encode(value):
    return json.dumps(value, sort_keys=True).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def review_one(kind, value):
    raw = value if isinstance(value, bytes) else encode(value)
    review = ux.build_review({kind: raw}, {kind: sha(raw)}, (kind,))
    return review, review["artifacts"][kind]


def sample_scenario():
    return {
        "scenario": "test",
        "version": "1.0.0",
        "layers": {"l1_z3": {"status": "PASS", "steps": [{"status": "PASS"}, {"status": "REJECTED"}]}},
        "overall_status": "PASS",
        "proof_density": {"verified": 2, "total": 2, "percentage": 100.0},
        "harness_contract_compliance": {"status": "COMPLIANT", "passed": 8, "total": 8},
        "intent_fidelity_summary": {"status": "TRACEABLE", "criteria_passed": 1, "criteria_total": 1},
        "claim_book": {"entries": [{"status": "ok", "total": 1, "by_freshness": {"fresh": 1},
                                   "by_effective_grade": {"G4": 1}, "certificate_integrity": "match"}]},
    }


def sample_claim_book():
    return {
        "schema": ux.CLAIMBOOK_SCHEMA, "certificate_integrity": "match",
        "summary": {"total": 1, "by_freshness": {"fresh": 1}, "by_effective_grade": {"G4": 1}},
        "claims": [{"freshness": "fresh", "effective_grade": "G4"}],
        "trust_inventory": {"schema": "mumei.trust-inventory/v1", "by_kind": {"extern_ffi": 1},
                            "entries": [{"kind": "extern_ffi", "detail": "not projected"}]},
        "trust_gate": {"schema": "mumei.trust-gate/v1", "accepted": True},
    }


def sample_machine():
    return {
        "schema_version": ux.RECHECK_SCHEMA, "expected_build_id": HEX,
        "machine_tv_schema": "mumei.machine-code-tv/v1", "machine_tv_recheck": "checked",
        "discharged_checks": ["artifact_semantics", "claim_truth", "machine_code_leaf_function_tv"],
        "checks_not_performed": ["object_translation_correspondence", "os_exit_status_observation"],
        "register_convention_assumed": "sysv_x86_64_integer_args_rdi_rsi_rdx_rcx_r8_r9_result_rax",
        "normalized": {"exit_code": 0},
        "sequence": {"schema_version": "mumei.verifier-attempt-sequence/v1",
                     "selected_result": {"attempt_number": 1, "output_fingerprint": HEX}},
    }


def sample_policy():
    return {
        "observed_toolchain": {}, "pin_verification": {"status": "unchecked"},
        "runtime_effective_configuration_validation": {"status": "valid", "issues": []},
        "runtime_policy_verification": {"status": "accepted", "failures": []},
        "evidence_pin_verification": {"status": "matched", "consumable": True, "blocking_checks": []},
    }


def test_real_recorded_artifacts_in_one_review(monkeypatch):
    io_report, io_rc = io.run_scenario(io.SPEC_PATH.read_bytes(), controls=True)
    assert io_rc == 1
    artifacts = {
        "proof_certificate": CERT.read_bytes(),
        "runtime_config": RUNTIME.read_bytes(),
        "scenario_result": encode(sample_scenario()),
        "evidence_matrix": encode(matrix.build_matrix()),
        "io_behavioral_refinement": encode(io_report),
        "verified_kernel_benchmarks": BENCH.read_bytes(),
        "machine_tv": encode(sample_machine()),
        "human_intake": encode({"status": "ok", "state": "SEALED", "terminal_state": "sealed", "inconsistencies": []}),
        "claim_book": encode(sample_claim_book()),
        "workflow_lane_binding": BINDING.read_bytes(),
        "verify_cert_policy": encode(sample_policy()),
    }
    pins = {k: sha(raw) for k, raw in artifacts.items()}

    def unavailable(*args, **kwargs):
        pytest.fail("review must not execute any verification command")

    monkeypatch.setattr(subprocess, "run", unavailable)
    review = ux.build_review(artifacts, pins)
    assert review["status"] == "review_ready"
    assert review == ux.build_review(dict(reversed(list(artifacts.items()))), pins)
    assert review["consumer_policy_evaluation"]["scope"] == "recorded_bytes_only"
    assert review["producer_runtime_provenance"] == ["runtime_config"]
    assert set(review["layers"]) == set(ux.LAYERS)
    rows = review["artifacts"]
    assert rows["claim_book"]["recorded_observations"]["trust_inventory_by_kind"]["extern_ffi"] == 1
    assert rows["io_behavioral_refinement"]["recorded_observations"]["controls_matched"] == 14
    assert rows["verified_kernel_benchmarks"]["recorded_observations"]["mode"] == "fixture"
    assert rows["verified_kernel_benchmarks"]["layers"]["not_established"]
    assert rows["runtime_config"]["producer_runtime_provenance"]["effective_settings"]["solver_resource.timeout"]["value"] == 1234
    assert rows["runtime_config"]["recorded_consumer_policy_evaluation"] is None
    assert rows["runtime_config"]["consumer_policy_evaluation"] == {"sha256_pin": "matched"}
    assert rows["verify_cert_policy"]["recorded_consumer_policy_evaluation"]["runtime_policy"] == "accepted"
    assert rows["verify_cert_policy"]["producer_runtime_provenance"] is None
    assert rows["machine_tv"]["layers"]["assumed"]
    assert rows["machine_tv"]["layers"]["unchecked"]
    text = ux.render_markdown(review)
    assert "Producer runtime provenance" in text and "Recorded verify-cert evaluation (not replayed)" in text


def test_output_schema_agrees_with_fixed_artifact_inventory():
    schema = json.loads((ROOT / "schemas/unified-reviewer-ux-v1.schema.json").read_bytes())
    report = ux.build_review({})
    assert schema["properties"]["schema"]["const"] == report["schema"]
    assert set(schema["required"]) == set(report)
    assert set(schema["$defs"]["kind"]["enum"]) == set(report["artifacts"])
    assert all(set(schema["$defs"]["artifact"]["required"]) == set(row) for row in report["artifacts"].values())


def test_default_scope_requires_missing_and_unpinned_files(tmp_path):
    report = ux.build_review({"verified_kernel_benchmarks": BENCH, "machine_tv": tmp_path / "not-recorded.json"})
    assert report["status"] == "incomplete"
    assert report["artifacts"]["machine_tv"]["fail_closed_reasons"] == ["missing_artifact"]
    assert report["artifacts"]["verified_kernel_benchmarks"]["fail_closed_reasons"] == ["digest_not_pinned"]
    assert report["artifacts"]["human_intake"]["fail_closed_reasons"] == ["missing_artifact"]
    assert report["artifacts"]["verify_cert_policy"]["status"] == "not_selected"
    assert report["layers"]["checked"] == []


@pytest.mark.parametrize(("raw", "reason"), [
    (b'{"schema":', "malformed_json"),
    (b'\xff', "malformed_json"),
    (b'{"value": NaN}', "malformed_json"),
    (b'{"value": 1e999}', "malformed_json"),
    (b"[]", "non_object_json"),
    (b'{"nested": {"value": 1, "value": 2}}', "duplicate_json_key"),
    (b'{"schema": "mumei-demo.verified-kernel-benchmarks/v99"}', "unknown_schema_version"),
    (b'{"schema_version": "mumei-demo.verified-kernel-benchmarks/v1"}', "unknown_schema_version"),
    (b'{"schema": "mumei-demo.verified-kernel-benchmarks/v1"}', "malformed_artifact"),
])
def test_invalid_artifacts_never_contribute_checked(raw, reason):
    report, row = review_one("verified_kernel_benchmarks", raw)
    assert report["status"] == "rejected"
    assert row["fail_closed_reasons"] == [reason]
    assert row["layers"]["checked"] == [] and row["layers"]["not_established"]


def test_refuses_symlinks_directories_and_tampered_bytes(tmp_path):
    link = tmp_path / "fixture.json"
    link.symlink_to(BENCH)
    for path in (link, tmp_path):
        result = ux.build_review({"verified_kernel_benchmarks": path}, required=("verified_kernel_benchmarks",))
        assert result["artifacts"]["verified_kernel_benchmarks"]["fail_closed_reasons"] == ["unreadable_artifact"]
    raw = BENCH.read_bytes()
    result = ux.build_review({"verified_kernel_benchmarks": raw + b"\n"}, {"verified_kernel_benchmarks": sha(raw)},
                             required=("verified_kernel_benchmarks",))
    assert result["artifacts"]["verified_kernel_benchmarks"]["fail_closed_reasons"] == ["digest_mismatch"]
    assert result["artifacts"]["verified_kernel_benchmarks"]["consumer_policy_evaluation"]["sha256_pin"] == "mismatch"


@pytest.mark.parametrize("key", ["consumer_verdict", "overall_verdict", "bypass_policy", "trusted_override",
                                 "self_certified_pass", "selfCertifiedPass"])
def test_rejects_producer_self_certification_at_any_depth(key):
    doc = json.loads(BENCH.read_bytes())
    doc["metadata"] = [{"additional": {key: "pass"}}]
    _, row = review_one("verified_kernel_benchmarks", doc)
    assert row["fail_closed_reasons"] == ["producer_self_certified_verdict_rejected"]


def test_failures_from_each_recorded_review_layer_are_not_promoted():
    book = sample_claim_book()
    book["summary"]["by_freshness"] = {"drifted": 1}
    book["claims"][0]["freshness"] = "drifted"
    book["trust_gate"]["accepted"] = False
    proof_status = sample_policy()
    proof_status["evidence_pin_verification"].update(consumable=False, blocking_checks=["dependency_freshness"])
    for kind, doc, reason in (
        ("claim_book", book, "stale_or_drifted"),
        ("claim_book", book, "recorded_trust_gate_rejected"),
        ("verify_cert_policy", proof_status, "stale_or_drifted"),
        ("machine_tv", {**sample_machine(), "inputs_changed": True}, "stale_or_drifted"),
        ("machine_tv", {**sample_machine(), "discharged_checks": ["machine_code_tv_sysv_memory_class_aggregate_abi"]},
         "machine_tv_boundary_violation"),
        ("machine_tv", {**sample_machine(), "discharged_checks": ["freshness"]},
         "machine_tv_boundary_violation"),
        ("machine_tv", {**sample_machine(), "discharged_checks": ["abi_conformance"]},
         "machine_tv_boundary_violation"),
        ("machine_tv", {**sample_machine(), "discharged_checks": ["machine_code_leaf_function_tv"]},
         "machine_tv_recheck_not_established"),
        ("human_intake", {"status": "ok", "state": "NO_CHALLENGE", "terminal_state": None,
                          "inconsistencies": []}, "human_intake_not_sealed"),
    ):
        report, row = review_one(kind, doc)
        assert report["status"] == "rejected"
        assert reason in row["fail_closed_reasons"]
        assert row["layers"]["checked"] == []


def test_honesty_view_detects_hidden_remainder():
    doc = {
        "schema": ux.HONESTY_SCHEMA, "status": "established",
        "rows": [{"requirement_id": "req1", "remainder_classification": "needs_review"}],
        "unformalized_remainder": {"open_rows": ["req1"], "count": 1, "by_classification": {"needs_review": ["req1"]}},
        "coverage_honesty": {"total_rows": 1, "formalized_rows": 0},
    }
    report, row = review_one("coverage_honesty", doc)
    assert report["status"] == "review_ready"
    assert row["recorded_observations"]["open_rows"] == 1
    doc["unformalized_remainder"]["open_rows"].clear()
    report, _ = review_one("coverage_honesty", doc)
    assert report["status"] == "rejected"


def test_dashboard_view_imports_without_streamlit():
    result = subprocess.run(
        [sys.executable, "-c", "import sys; sys.modules['streamlit'] = None; "
         "from dashboard.app import main; from dashboard.unified_reviewer_view import build_view; "
         "assert build_view({}, {})['status'] == 'incomplete'"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    assert result.stderr == ""


def test_cli_outputs_omit_all_untrusted_text_and_never_overwrite(tmp_path):
    sentinel = "fake-review-secret-sentinel"
    secrets = [sentinel, "sk-EXAMPLE_SENTINEL", "ghp_EXAMPLE_SENTINEL",
               "AKIAEXAMPLESENTINEL0", "Bearer EXAMPLE_SENTINEL"]
    doc = sample_scenario()
    doc["scenario"] = secrets[1]
    doc["description"] = " ".join(secrets)
    doc["artifacts"] = [{"api_key": sentinel, "nested": {secrets[2]: secrets[3], "authorization": secrets[4]}}]
    raw = encode(doc)
    path = tmp_path / sentinel
    path.write_bytes(raw)
    cmd = [sys.executable, str(CLI), "--require", "scenario_result", "--artifact", f"scenario_result={path}",
           "--expected-sha256", f"scenario_result={sha(raw)}"]
    json_out, md_out = tmp_path / "review.json", tmp_path / "review.md"
    first = subprocess.run([*cmd, "--format", "both", "--json-out", str(json_out), "--markdown-out", str(md_out)],
                           capture_output=True, text=True, check=True)
    second = subprocess.run([*cmd, "--format", "both"], capture_output=True, text=True, check=True)
    assert first.stdout == second.stdout == json_out.read_text() + md_out.read_text()
    assert json.loads(json_out.read_bytes())["status"] == "review_ready"
    overwrite = subprocess.run([*cmd, "--json-out", str(path)], capture_output=True, text=True)
    invalid = subprocess.run([*cmd, "--format", sentinel], capture_output=True, text=True)
    rejected = subprocess.run([*cmd, "--artifact", f"human_intake={tmp_path / sentinel / sentinel}"],
                              capture_output=True, text=True)
    missing = tmp_path / "absent.json"
    missing_overlap = subprocess.run(
        [*cmd, "--artifact", f"human_intake={missing}", "--json-out", str(missing)],
        capture_output=True, text=True,
    )
    assert (overwrite.returncode, invalid.returncode, rejected.returncode) == (1, 2, 1)
    assert missing_overlap.returncode == 1 and "output refused" in missing_overlap.stderr
    assert not missing.exists()
    assert path.read_bytes() == raw
    for artifact in (first.stdout, first.stderr, overwrite.stderr, invalid.stderr, rejected.stdout, rejected.stderr,
                     json_out.read_text(), md_out.read_text()):
        assert all(secret not in artifact for secret in secrets)
