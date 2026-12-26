"""Closed-world checks for the unified reviewer CLI and dashboard projection."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from contextlib import nullcontext
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock

from jsonschema import Draft202012Validator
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
OUTPUT_SCHEMA = ROOT / "schemas/unified-reviewer-ux-v1.schema.json"


def encode(value):
    return json.dumps(value, sort_keys=True).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def review_one(kind, value):
    raw = value if isinstance(value, bytes) else encode(value)
    review = ux.build_review({kind: raw}, {kind: sha(raw)}, (kind,))
    return review, review["artifacts"][kind]


@pytest.mark.parametrize("with_native", [False, True])
@pytest.mark.parametrize("case", ["rejected", "missing"])
def test_review_matrix_v2_keeps_release_display_only(with_native, case):
    native = None
    if with_native:
        native = {
            "sha256": HEX,
            "matrix": {
                "schema_version": ux.CHAIN_SCHEMA,
                "native_bundle_build_id": HEX,
                "atoms": {"increment": {stage: {"status": "unchecked"} for stage in ux.STAGES}},
            },
        }
    book = ROOT / "tests" / "fixtures" / f"dual_checker_claimbook_{case}.json"
    _, baseline = review_one("evidence_matrix", matrix.build_matrix(native))
    _, row = review_one("evidence_matrix", matrix.build_matrix(native, dual_checker_report=book))
    assert row["input_schema"] == "mumei-demo.evidence-completeness-matrix/v2"
    assert row["status"] == baseline["status"] == "review_ready"
    for field in ("layers", "recorded_observations", "fail_closed_reasons"):
        assert row[field] == baseline[field]


def sample_scenario():
    return {
        "scenario": "test",
        "version": "1.0.0",
        "layers": {"l1_z3": {"status": "PASS", "steps": [
            {"status": "PASS"},
            {"status": "REJECTED", "expect_failure": True, "exit_code": 1, "expected_exit": 1},
        ]}},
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
    assert rows["evidence_matrix"]["layers"]["assumed"]
    text = ux.render_markdown(review)
    assert "Producer runtime provenance" in text and "Recorded verify-cert evaluation (not replayed)" in text


def test_output_schema_agrees_with_fixed_artifact_inventory():
    schema = json.loads(OUTPUT_SCHEMA.read_bytes())
    Draft202012Validator.check_schema(schema)
    report = ux.build_review({})
    assert schema["properties"]["schema"]["const"] == report["schema"]
    assert set(schema["required"]) == set(report)
    assert set(schema["$defs"]["kind"]["enum"]) == set(report["artifacts"])
    assert all(set(schema["$defs"]["artifact"]["required"]) == set(row) for row in report["artifacts"].values())


@pytest.mark.parametrize(("raw", "status"), [
    (None, "incomplete"),
    (BENCH.read_bytes(), "review_ready"),
    (b"", "rejected"),
])
def test_emitted_schema_and_determinism_across_hash_seeds(tmp_path, raw, status):
    args = [sys.executable, str(CLI), "--require", "verified_kernel_benchmarks", "--format", "both"]
    if raw is not None:
        path = tmp_path / "input.json"
        path.write_bytes(raw)
        args += ["--artifact", f"verified_kernel_benchmarks={path}", "--expected-sha256", f"verified_kernel_benchmarks={sha(raw)}"]
    runs = [subprocess.run(args, capture_output=True, env={**os.environ, "PYTHONHASHSEED": seed})
            for seed in ("1", "2")]
    assert runs[0].stdout == runs[1].stdout
    assert all(run.returncode == int(status != "review_ready") and run.stderr == b"" for run in runs)
    payload, markdown = runs[0].stdout.split(b"\n# Unified Reviewer UX", 1)
    report = json.loads(payload)
    assert report["status"] == status
    assert markdown
    Draft202012Validator(json.loads(OUTPUT_SCHEMA.read_bytes())).validate(report)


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
    (b'{"value": Infinity}', "malformed_json"),
    (b'{"value": -Infinity}', "malformed_json"),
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


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="FIFO is not supported on this platform")
def test_refuses_fifo_without_opening_it(tmp_path):
    path = tmp_path / "evidence"
    os.mkfifo(path)
    result = subprocess.run([sys.executable, str(CLI), "--require", "machine_tv",
                             "--artifact", f"machine_tv={path}"], capture_output=True, timeout=5)
    assert result.returncode == 1 and not result.stderr
    assert json.loads(result.stdout)["artifacts"]["machine_tv"]["fail_closed_reasons"] == ["unreadable_artifact"]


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


def test_embedded_runtime_is_assumed_and_unknown_revisions_are_rejected():
    runtime = json.loads(RUNTIME.read_bytes())
    certificate = json.loads(CERT.read_bytes())
    certificate["runtime_effective_configuration"] = runtime
    report, row = review_one("proof_certificate", certificate)
    assert report["status"] == "review_ready"
    assert "proof_certificate" in report["layers"]["assumed"]
    assert row["producer_runtime_provenance"] and row["recorded_consumer_policy_evaluation"] is None
    for section, field in (("static_mapping", "mapping_revision"), ("producer", "producer_schema_revision")):
        changed = {**runtime, section: {**runtime[section], field: "unknown"}}
        report, row = review_one("runtime_config", changed)
        assert report["status"] == "rejected"
        assert row["fail_closed_reasons"] == ["unknown_schema_version"]


def test_failed_spec_validation_cannot_be_hidden_by_certificate_summary():
    certificate = json.loads(CERT.read_bytes())
    certificate["atoms"][0]["spec_validation_result"] = {"is_satisfiable": False}
    report, row = review_one("proof_certificate", certificate)
    assert report["status"] == "rejected"
    assert row["fail_closed_reasons"] == ["certificate_proof_not_established"]
    assert not row["layers"]["checked"]


@pytest.mark.parametrize("failure", ["unexpected_rejection", "harness_attention"])
def test_scenario_gates_require_supporting_outcomes(failure):
    doc = sample_scenario()
    if failure == "unexpected_rejection":
        doc["layers"]["l1_z3"]["steps"][1]["expect_failure"] = False
        reason = "scenario_unconfirmed_expected_failure"
    else:
        doc["harness_contract_compliance"].update(passed=7, status="ATTENTION")
        reason = "scenario_harness_not_compliant"
    report, row = review_one("scenario_result", doc)
    assert report["status"] == "rejected"
    assert row["fail_closed_reasons"] == [reason]


@pytest.mark.parametrize(("events", "replace_input"), [
    ([], False),
    ([{"kind": "eof", "request_id": 2, "value": None}], False),
    ([{"kind": "eof", "request_id": 2, "value": None}], True),
])
def test_io_pass_needs_nonempty_consistent_trace(events, replace_input):
    doc, _ = io.run_scenario(io.SPEC_PATH.read_bytes(), controls=False)
    doc["observations"][0]["observable_events"] = events
    if replace_input:
        doc["observations"][0]["input_events"] = events
    report, row = review_one("io_behavioral_refinement", doc)
    assert report["status"] == "rejected"
    assert not row["layers"]["checked"]


@pytest.mark.parametrize("field", ["input_events", "observable_events"])
@pytest.mark.parametrize("problem", ["missing", "not_a_list", "unexpectedly_empty"])
def test_io_negative_control_requires_recorded_trace(field, problem):
    doc, exit_code = io.run_scenario(io.SPEC_PATH.read_bytes(), controls=True)
    assert exit_code == 1
    assert review_one("io_behavioral_refinement", doc)[0]["status"] == "review_ready"
    control = next(row for row in doc["controls"] if row["id"] == "wrong_response_id")
    if problem == "missing":
        del control[field]
    else:
        control[field] = {} if problem == "not_a_list" else []
    report, row = review_one("io_behavioral_refinement", doc)
    assert report["status"] == "rejected"
    assert row["fail_closed_reasons"] == ["io_negative_controls_not_established"]
    assert not row["layers"]["checked"]


def test_io_review_accepts_legacy_reports_without_failure_projection():
    doc, _ = io.run_scenario(io.SPEC_PATH.read_bytes(), controls=False)
    del doc["transformation_edge"]
    del doc["immediate_failure_control"]
    assert review_one("io_behavioral_refinement", doc)[0]["status"] == "review_ready"


@pytest.mark.parametrize("problem", [
    "failure_as_witness", "altered_occurrence", "missing_control", "false_as_number", "forged_pending",
])
def test_io_review_rejects_inconsistent_failure_projection(problem):
    doc, _ = io.run_scenario(io.SPEC_PATH.read_bytes(), controls=False)
    mapping = doc["transformation_edge"]["failure_mapping"]
    control = doc["immediate_failure_control"]
    if problem == "failure_as_witness":
        mapping["success_witness"] = control["evidence"]
    elif problem == "altered_occurrence":
        mapping["event_occurrences"][0]["evidence"]["sha256"] = "0" * 64
    elif problem == "missing_control":
        del doc["immediate_failure_control"]
    elif problem == "false_as_number":
        control["accepted_as_success"] = 0
    else:
        failure = next(row for row in doc["observations"] if row["id"] == "abort_first")
        failure["pending_request_at_checked_prefix"] = True
        doc["transformation_edge"], doc["immediate_failure_control"] = io.project_failure_mapping(
            doc["observations"], doc["spec_sha256"],
        )
    report, row = review_one("io_behavioral_refinement", doc)
    assert report["status"] == "rejected"
    assert row["fail_closed_reasons"] == ["io_failure_mapping_not_established"]
    assert not row["layers"]["checked"]


def test_dashboard_view_imports_without_streamlit():
    result = subprocess.run(
        [sys.executable, "-c", "import sys; sys.modules['streamlit'] = None; "
         "from dashboard.app import main; from dashboard.unified_reviewer_view import build_view; "
         "assert build_view({}, {})['status'] == 'incomplete'"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    assert result.stderr == ""


@pytest.mark.parametrize(("raw", "status"), [(None, "incomplete"), (b"", "rejected"), (BENCH.read_bytes(), "review_ready")])
def test_dashboard_review_handles_uploaded_bytes(raw, status):
    from dashboard.unified_reviewer_view import render_view

    st = Mock()
    st.multiselect.return_value = ["verified_kernel_benchmarks"]
    st.form.side_effect = lambda _: nullcontext()
    upload = BytesIO(raw) if raw is not None else None
    if upload:
        upload.seek(len(raw))
    st.file_uploader.return_value = upload
    st.text_input.return_value = sha(raw) if raw is not None else ""
    st.form_submit_button.return_value = True
    render_view(st)
    assert st.method_calls[2][0] == "multiselect"
    assert st.method_calls[3][0] == "form"
    assert f"Consumer review: {status}" in st.markdown.call_args.args[0]


def test_dashboard_empty_selection_does_not_open_form():
    from dashboard.unified_reviewer_view import render_view

    st = Mock()
    st.multiselect.return_value = []
    render_view(st)
    st.warning.assert_called_once()
    st.form.assert_not_called()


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
    nested = tmp_path / "nested"
    nested.mkdir()
    traversing = subprocess.run(
        [*cmd, "--artifact", f"human_intake={missing}", "--json-out", str(nested / ".." / missing.name)],
        capture_output=True, text=True,
    )
    duplicate_output = subprocess.run(
        [*cmd, "--json-out", str(missing), "--markdown-out", str(missing)], capture_output=True, text=True,
    )
    assert traversing.returncode == duplicate_output.returncode == 1
    assert not missing.exists()
    assert path.read_bytes() == raw
    for artifact in (first.stdout, first.stderr, overwrite.stderr, invalid.stderr, rejected.stdout, rejected.stderr,
                     json_out.read_text(), md_out.read_text()):
        assert all(secret not in artifact for secret in secrets)
