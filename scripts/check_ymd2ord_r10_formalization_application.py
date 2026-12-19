#!/usr/bin/env python3
"""Consumer check for the disclosed ymd2ord R10 formalization application."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import check_ymd2ord_r10_formalization_candidate as candidate_checker

ROOT = Path(__file__).resolve().parents[1]
APPLICATION_DIR = Path("proofs/human-decision-application/ymd2ord-r10-formalization")
APPLICATION_PATH = APPLICATION_DIR / "application.json"
APPLICATION_SCHEMA = "mumei-demo.ymd2ord-r10-formalization-application/v0"
CANDIDATE_PATH = candidate_checker.CANDIDATE_PATH
PACKET_PATH = candidate_checker.PACKET_PATH
DECISION_APPLICATION_PATH = candidate_checker.APPLICATION_PATH
CONTRACT_PATH = candidate_checker.CONTRACT_PATH
DEPENDENCY_PATH = candidate_checker.DEPENDENCY_PATH
CERT_PATH = candidate_checker.CERT_PATH
DEPENDENCY_CERT_PATH = candidate_checker.DEPENDENCY_CERT_PATH
VALIDATION_PATH = candidate_checker.VALIDATION_PATH

strict_json = candidate_checker.strict_json
_expect = candidate_checker._expect
_expect_exact_keys = candidate_checker._expect_exact_keys
_check_reference_bytes = candidate_checker._check_reference_bytes


def _diff_paths(obj_a, obj_b, path=""):
    diffs = []
    if type(obj_a) is not type(obj_b):
        return [path or "$"]
    if isinstance(obj_a, dict):
        for key in sorted(set(obj_a) | set(obj_b)):
            child = f"{path}.{key}" if path else key
            if key not in obj_a or key not in obj_b:
                diffs.append(child)
            else:
                diffs.extend(_diff_paths(obj_a[key], obj_b[key], child))
    elif isinstance(obj_a, list):
        if len(obj_a) != len(obj_b):
            diffs.append((path or "$") + ".length")
        else:
            for index, (item_a, item_b) in enumerate(zip(obj_a, obj_b)):
                diffs.extend(_diff_paths(item_a, item_b, f"{path}[{index}]"))
    elif obj_a != obj_b:
        diffs.append(path or "$")
    return diffs


def _canonical_sha256(value: object) -> str:
    rendered = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(rendered.encode("utf-8")).hexdigest()


def _load_byte_reference(root: Path, problems: list[str], reference: object, expected_path: Path, label: str) -> bytes | None:
    if not isinstance(reference, dict):
        problems.append(f"{label} reference must be an object")
        return None
    _expect(reference.get("path") == str(expected_path), problems, f"{label} path mismatch")
    path = root / expected_path
    if not path.is_file():
        problems.append(f"{label} artifact missing: {expected_path}")
        return None
    data = path.read_bytes()
    _expect(reference.get("sha256") == hashlib.sha256(data).hexdigest(), problems, f"{label} sha256 does not match pinned artifact bytes")
    return data


def _validate_before_after_bytes(root: Path, app: dict, candidate: dict, problems: list[str]) -> None:
    applied = app.get("applied_changes")
    if not isinstance(applied, dict):
        problems.append("applied changes missing or malformed")
        return
    _expect_exact_keys(applied, {"application_class", "requirements", "traceability", "linked_clauses_exactly_match_candidate", "atomicity_boundary"}, "applied changes", problems)
    _expect(applied.get("application_class") == "formalization_evidence_application", problems, "application class mismatch")
    _expect(applied.get("linked_clauses_exactly_match_candidate") is True, problems, "application does not assert exact candidate-clause correspondence")
    _expect("consumers fail closed" in str(applied.get("atomicity_boundary", "")), problems, "atomicity boundary does not require fail-closed consumer treatment")

    requirements = applied.get("requirements")
    if not isinstance(requirements, dict):
        problems.append("requirements application change missing or malformed")
    else:
        _expect_exact_keys(requirements, {"before", "after", "row_fields"}, "requirements application change", problems)
        req_before = _load_byte_reference(root, problems, requirements.get("before"), APPLICATION_DIR / "requirements.before.json", "requirements before bytes")
        req_after = _load_byte_reference(root, problems, requirements.get("after"), APPLICATION_DIR / "requirements.after.json", "requirements after bytes")
        before_ref = requirements.get("before") if isinstance(requirements.get("before"), dict) else {}
        _expect_exact_keys(before_ref, {"path", "sha256", "derivation"}, "requirements before reference", problems)
        _expect("reconstructed pre-formalization state" in str(before_ref.get("derivation", "")) and "never a rewrite" in str(before_ref.get("derivation", "")), problems, "requirements before reference does not disclose reconstruction provenance")
        live_req = (root / "scenarios/real_migration_ymd2ord/requirements.json").read_bytes()
        _expect(req_after == live_req, problems, "requirements after bytes do not match the live requirements exactly")
        fields = requirements.get("row_fields")
        _expect_exact_keys(fields, {"status", "rationale"}, "requirements row field changes", problems)
        if isinstance(fields, dict):
            status = fields.get("status") if isinstance(fields.get("status"), dict) else {}
            rationale = fields.get("rationale") if isinstance(fields.get("rationale"), dict) else {}
            _expect((status.get("before"), status.get("after")) == ("unformalized", "formalized"), problems, "requirements status transition is not exactly unformalized -> formalized")
            _expect("not approval, production acceptance, host equivalence" in str(rationale.get("after", "")), problems, "requirements rationale missing boundary language")
        if req_before is not None and req_after is not None:
            before_doc, before_error = strict_json(root / APPLICATION_DIR / "requirements.before.json")
            after_doc, after_error = strict_json(root / APPLICATION_DIR / "requirements.after.json")
            if before_error or after_error or before_doc is None or after_doc is None:
                problems.append("requirements before/after byte copies are not strict unambiguous JSON")
            else:
                diffs = _diff_paths(before_doc, after_doc)
                indices = [i for i, row in enumerate(after_doc.get("requirements", [])) if isinstance(row, dict) and row.get("id") == "R10"]
                expected = {f"requirements[{indices[0]}].status", f"requirements[{indices[0]}].rationale"} if len(indices) == 1 else set()
                _expect(set(diffs) == expected, problems, f"requirements before/after divergence is not exactly the R10 status/rationale application: {diffs}")

    traceability = applied.get("traceability")
    proposed_links = ((candidate.get("proposed_traceability_row") or {}).get("linked_clauses") or [])
    if not isinstance(traceability, dict):
        problems.append("traceability application change missing or malformed")
        return
    _expect_exact_keys(traceability, {"before", "after", "row_fields", "provenance_requirements_sha256"}, "traceability application change", problems)
    trace_before = _load_byte_reference(root, problems, traceability.get("before"), APPLICATION_DIR / "traceability.before.json", "traceability before bytes")
    trace_after = _load_byte_reference(root, problems, traceability.get("after"), APPLICATION_DIR / "traceability.after.json", "traceability after bytes")
    before_ref = traceability.get("before") if isinstance(traceability.get("before"), dict) else {}
    _expect_exact_keys(before_ref, {"path", "sha256", "derivation"}, "traceability before reference", problems)
    _expect("reconstructed pre-formalization state" in str(before_ref.get("derivation", "")) and "never a rewrite" in str(before_ref.get("derivation", "")), problems, "traceability before reference does not disclose reconstruction provenance")
    live_trace = (root / "scenarios/real_migration_ymd2ord/agent_traceability.json").read_bytes()
    _expect(trace_after == live_trace, problems, "traceability after bytes do not match the live traceability exactly")
    provenance_pin = traceability.get("provenance_requirements_sha256")
    _expect_exact_keys(provenance_pin, {"before", "after"}, "traceability provenance digest transition", problems)
    fields = traceability.get("row_fields")
    _expect_exact_keys(fields, {"status", "rationale", "linked_clauses"}, "traceability row field changes", problems)
    if isinstance(fields, dict):
        status = fields.get("status") if isinstance(fields.get("status"), dict) else {}
        links = fields.get("linked_clauses") if isinstance(fields.get("linked_clauses"), dict) else {}
        _expect((status.get("before"), status.get("after")) == ("unformalized", "formalized"), problems, "traceability status transition is not exactly unformalized -> formalized")
        _expect(links.get("before") == [], problems, "traceability linked clauses did not start empty")
        _expect(links.get("after") == proposed_links, problems, "traceability linked clauses do not exactly match candidate clauses")
        _expect(links.get("canonical_sha256") == _canonical_sha256(proposed_links), problems, "canonical linked-clauses digest mismatch")
    if trace_before is not None and trace_after is not None:
        before_doc, before_error = strict_json(root / APPLICATION_DIR / "traceability.before.json")
        after_doc, after_error = strict_json(root / APPLICATION_DIR / "traceability.after.json")
        if before_error or after_error or before_doc is None or after_doc is None:
            problems.append("traceability before/after byte copies are not strict unambiguous JSON")
        else:
            if isinstance(provenance_pin, dict):
                before_pin = ((before_doc.get("provenance") or {}).get("requirements_sha256"))
                after_pin = ((after_doc.get("provenance") or {}).get("requirements_sha256"))
                _expect(provenance_pin.get("before") == before_pin, problems, "traceability before provenance digest does not match the pinned before bytes")
                _expect(provenance_pin.get("after") == after_pin, problems, "traceability after provenance digest does not match the pinned after bytes")
                req_before_bytes = (root / APPLICATION_DIR / "requirements.before.json").read_bytes()
                req_after_bytes = (root / APPLICATION_DIR / "requirements.after.json").read_bytes()
                _expect(before_pin == hashlib.sha256(req_before_bytes).hexdigest(), problems, "traceability before provenance digest does not match requirements before bytes")
                _expect(after_pin == hashlib.sha256(req_after_bytes).hexdigest(), problems, "traceability after provenance digest does not match requirements after bytes")
            diffs = _diff_paths(before_doc, after_doc)
            indices = [i for i, row in enumerate(after_doc.get("requirements", [])) if isinstance(row, dict) and row.get("requirement_id") == "REQ-R10"]
            if len(indices) == 1:
                idx = indices[0]
                expected = {"provenance.requirements_sha256", f"requirements[{idx}].status", f"requirements[{idx}].rationale", f"requirements[{idx}].linked_clauses.length"}
            else:
                expected = set()
            _expect(set(diffs) == expected, problems, f"traceability before/after divergence is not exactly the disclosed R10 application: {diffs}")


def _validate_historical_traceability_input_binding(root: Path, chain: dict, problems: list[str]) -> None:
    binding = chain.get("historical_traceability_input_binding")
    if not isinstance(binding, dict):
        problems.append("historical traceability input binding missing or malformed")
        return
    _expect_exact_keys(
        binding,
        {
            "affected_validation_artifacts", "binding_version", "byte_state_path", "byte_state_resolution",
            "byte_state_sha256", "chain_continuity", "logical_path", "live_traceability_sha256", "note",
            "path_semantics", "sha256_semantics",
        },
        "historical traceability input binding",
        problems,
    )
    _expect(binding.get("binding_version") == "v0", problems, "historical traceability input binding version mismatch")
    _expect(binding.get("path_semantics") == "logical_input_name", problems, "historical traceability input path semantics are not explicitly logical")
    _expect(binding.get("sha256_semantics") == "exact_validation_time_input_bytes", problems, "historical traceability input sha256 semantics are not explicitly validation-time bytes")
    _expect(binding.get("byte_state_resolution") == "disclosed_formalization_chain_state", problems, "historical traceability byte-state resolution mismatch")

    r7_after_rel = Path("proofs/human-decision-application/ymd2ord-r7-formalization/traceability.after.json")
    r10_before_rel = APPLICATION_DIR / "traceability.before.json"
    r10_after_rel = APPLICATION_DIR / "traceability.after.json"
    live_rel = Path("scenarios/real_migration_ymd2ord/agent_traceability.json")
    _expect(binding.get("byte_state_path") == str(r7_after_rel), problems, "historical traceability byte-state path mismatch")
    _expect(binding.get("logical_path") == str(live_rel), problems, "historical traceability logical path mismatch")
    continuity = binding.get("chain_continuity")
    _expect_exact_keys(continuity, {"r7_after_equals_r10_before", "r10_after_equals_live_traceability"}, "historical traceability chain continuity", problems)
    if isinstance(continuity, dict):
        _expect(continuity.get("r7_after_equals_r10_before") is True, problems, "historical traceability binding does not assert R7/R10 continuity")
        _expect(continuity.get("r10_after_equals_live_traceability") is True, problems, "historical traceability binding does not assert R10/live continuity")

    r7_after_path = root / r7_after_rel
    if not r7_after_path.is_file():
        problems.append("historical traceability byte-state artifact missing")
        byte_state = None
    else:
        byte_state = r7_after_path.read_bytes()
    if byte_state is not None:
        byte_state_sha256 = hashlib.sha256(byte_state).hexdigest()
        _expect(binding.get("byte_state_sha256") == byte_state_sha256, problems, "historical traceability byte-state sha256 mismatch")
        r10_before = (root / r10_before_rel).read_bytes()
        r10_after = (root / r10_after_rel).read_bytes()
        live = (root / live_rel).read_bytes()
        _expect(r10_before == byte_state, problems, "historical traceability byte-state does not exactly continue into R10 before bytes")
        _expect(live == r10_after, problems, "live traceability does not exactly match R10 after bytes")
        _expect(binding.get("live_traceability_sha256") == hashlib.sha256(live).hexdigest(), problems, "historical traceability live sha256 mismatch")
    else:
        byte_state_sha256 = None

    affected = binding.get("affected_validation_artifacts")
    _expect(isinstance(affected, list) and len(affected) == 2, problems, "historical traceability binding must pin exactly two affected validation artifacts")
    if isinstance(affected, list):
        expected_paths = {
            "scenarios/real_migration_ymd2ord/spec_validation_after_epoch_refinement_reqlinked.json",
            "scenarios/real_migration_ymd2ord/spec_validation_r7_adjacent_reqlinked.json",
        }
        seen = set()
        for index, entry in enumerate(affected):
            if not isinstance(entry, dict):
                problems.append(f"historical validation artifact entry {index} malformed")
                continue
            _expect_exact_keys(entry, {"path", "sha256", "traceability_input_path", "traceability_input_sha256"}, f"historical validation artifact entry {index}", problems)
            path = entry.get("path")
            seen.add(path)
            artifact_path = root / str(path)
            if not artifact_path.is_file():
                problems.append(f"historical validation artifact missing: {path}")
                continue
            artifact_bytes = artifact_path.read_bytes()
            _expect(entry.get("sha256") == hashlib.sha256(artifact_bytes).hexdigest(), problems, f"historical validation artifact sha256 mismatch: {path}")
            artifact, error = strict_json(artifact_path)
            if error or artifact is None:
                problems.append(f"historical validation artifact unreadable: {path}")
                continue
            trace_ref = ((artifact.get("validation_provenance") or {}).get("inputs") or {}).get("traceability") or {}
            _expect(entry.get("traceability_input_path") == trace_ref.get("path") == str(live_rel), problems, f"historical validation artifact traceability logical path mismatch: {path}")
            _expect(byte_state_sha256 is not None and entry.get("traceability_input_sha256") == trace_ref.get("sha256") == byte_state_sha256, problems, f"historical validation artifact traceability digest does not pin the disclosed byte-state bytes: {path}")
        _expect(seen == expected_paths, problems, "historical traceability binding affected artifact set mismatch")

    note = str(binding.get("note", ""))
    _expect("logical traceability input" in note and "exact validation-time input bytes" in note and "path-only or live-byte interpretation is invalid" in note, problems, "historical traceability input binding note does not exclude path-only/live-byte interpretation")


def _validate_validation_chain(root: Path, app: dict, problems: list[str]) -> None:
    chain = app.get("validation_chain")
    if not isinstance(chain, dict):
        problems.append("validation chain missing or malformed")
        return
    _expect_exact_keys(chain, {"scope_rule", "candidate_artifact", "dependency_contract", "dependency_proof_certificate", "boundary_contract", "boundary_proof_certificate", "consumer_recheck", "historical_traceability_input_binding"}, "validation chain", problems)
    scope_rule = str(chain.get("scope_rule", ""))
    _expect("consumed packet schema has no linked_clauses member" in scope_rule and "historical bytes are immutable" in scope_rule and "candidate-scoped" in scope_rule, problems, "validation chain does not disclose the scoped packet-linkage deviation")
    artifact_ref = chain.get("candidate_artifact")
    if isinstance(artifact_ref, dict):
        _expect_exact_keys(artifact_ref, {"path", "sha256", "role", "requirement_rollup", "atom_status", "validation_schema"}, "candidate validation reference", problems)
        _expect(artifact_ref.get("requirement_rollup") == "valid", problems, "candidate validation reference does not record valid REQ-R10 roll-up")
        _expect(artifact_ref.get("atom_status") == "valid", problems, "candidate validation reference does not record valid atom status")
        _expect(artifact_ref.get("validation_schema") == "mumei-agent.spec-validation/v1", problems, "candidate validation schema pin mismatch")
    _check_reference_bytes(root, problems, artifact_ref, VALIDATION_PATH, "candidate validation artifact")
    _check_reference_bytes(root, problems, chain.get("dependency_contract"), DEPENDENCY_PATH, "validation dependency contract")
    _check_reference_bytes(root, problems, chain.get("dependency_proof_certificate"), DEPENDENCY_CERT_PATH, "validation dependency proof certificate")
    _check_reference_bytes(root, problems, chain.get("boundary_contract"), CONTRACT_PATH, "validation boundary contract")
    _check_reference_bytes(root, problems, chain.get("boundary_proof_certificate"), CERT_PATH, "validation boundary proof certificate")
    _validate_historical_traceability_input_binding(root, chain, problems)

    consumer_recheck = chain.get("consumer_recheck")
    if not isinstance(consumer_recheck, dict):
        problems.append("consumer recheck method missing or malformed")
    else:
        _expect_exact_keys(consumer_recheck, {"method", "certificate_recheck", "boundary"}, "consumer recheck method", problems)
        method = str(consumer_recheck.get("method", ""))
        certificate_recheck = str(consumer_recheck.get("certificate_recheck", ""))
        boundary = str(consumer_recheck.get("boundary", ""))
        _expect("check_ymd2ord_r10_formalization_candidate.py" in method and "check_ymd2ord_r10_formalization_application.py" in method and "verify_ymd2ord_evidence.py" in method and "read-only" in method, problems, "consumer recheck method does not pin the read-only candidate, application, and hidden-edit validators")
        _expect("verify-cert bool_boundary.proof.json bool_boundary.mm" in certificate_recheck and "verify-cert ymd2ord.proof.json ymd2ord.mm" in certificate_recheck, problems, "consumer recheck method does not pin both certificate rechecks")
        _expect("never approval" in boundary and "production acceptance" in boundary and "host Python type-dispatch equivalence" in boundary, problems, "consumer recheck boundary is incomplete")


def _validate_application_document(root: Path, candidate: dict, problems: list[str]) -> None:
    app, error = strict_json(root / APPLICATION_PATH)
    if error or app is None:
        problems.append(error or "formalization application missing")
        return
    expected_keys = {
        "schema", "lane", "requirement_id", "traceability_requirement_id", "state", "candidate",
        "original_decision_application", "applied_changes", "validation_chain", "evidence_basis", "boundary",
    }
    _expect(set(app) == expected_keys, problems, "formalization application top-level keys differ from the closed v0 layout")
    _expect(app.get("schema") == APPLICATION_SCHEMA, problems, "formalization application schema mismatch")
    _expect(app.get("lane") == "real_migration_ymd2ord", problems, "formalization application lane mismatch")
    _expect(app.get("requirement_id") == "R10", problems, "formalization application row mismatch")
    _expect(app.get("traceability_requirement_id") == "REQ-R10", problems, "formalization application traceability row mismatch")
    _expect(app.get("state") == "applied", problems, "formalization application state mismatch")

    candidate_ref = app.get("candidate")
    if isinstance(candidate_ref, dict):
        _expect_exact_keys(candidate_ref, {"path", "sha256", "candidate_id", "schema"}, "application candidate reference", problems)
        _expect(candidate_ref.get("candidate_id") == candidate.get("candidate_id"), problems, "application candidate id mismatch")
        _expect(candidate_ref.get("schema") == candidate.get("schema"), problems, "application candidate schema mismatch")
    _check_reference_bytes(root, problems, candidate_ref, CANDIDATE_PATH, "application candidate")

    original = app.get("original_decision_application")
    if not isinstance(original, dict):
        problems.append("original decision application reference missing or malformed")
    else:
        _expect_exact_keys(original, {"packet", "application", "event_url", "boundary"}, "original decision application reference", problems)
        _expect(original.get("event_url") == "https://github.com/mumei-lang/mumei-demo/issues/811#issuecomment-7723038122", problems, "original decision event URL mismatch")
        packet_ref = original.get("packet")
        if isinstance(packet_ref, dict):
            _expect_exact_keys(packet_ref, {"path", "sha256", "formalization_state"}, "original packet reference", problems)
            _expect(packet_ref.get("formalization_state") == "absent", problems, "original packet must record absent formalization")
        application_ref = original.get("application")
        if isinstance(application_ref, dict):
            _expect_exact_keys(application_ref, {"path", "sha256", "row_status_after_accept"}, "original application reference", problems)
            _expect(application_ref.get("row_status_after_accept") == "unformalized", problems, "original application must record the unformalized accept outcome")
        _check_reference_bytes(root, problems, packet_ref, PACKET_PATH, "original decision packet")
        _check_reference_bytes(root, problems, application_ref, DECISION_APPLICATION_PATH, "original decision application")
        _expect("business/domain decision record only" in str(original.get("boundary", "")), problems, "original decision boundary missing")

    _validate_before_after_bytes(root, app, candidate, problems)
    _validate_validation_chain(root, app, problems)

    basis = app.get("evidence_basis")
    if isinstance(basis, dict):
        _expect_exact_keys(basis, {"sufficient_basis", "insufficient_alone"}, "evidence basis", problems)
        sufficient = str(basis.get("sufficient_basis", ""))
        _expect("exact formal requires/ensures clauses" in sufficient and "proof certificate" in sufficient and "verify-cert" in sufficient and "independently" in sufficient and "solver-backed" in sufficient, problems, "evidence basis does not pin exact clauses plus certificate recheck and independent solver-backed validation")
        _expect("linked-clauses-only ingestion rehearsal gate is not used" in sufficient, problems, "evidence basis does not exclude the linked-clauses-only rehearsal gate as formal application evidence")
        insufficient = basis.get("insufficient_alone")
        _expect(isinstance(insufficient, list) and "finite host or model observations" in insufficient and any("hash equality" in str(item) for item in insufficient), problems, "evidence basis does not reject finite observation/hash equality alone")
    else:
        problems.append("evidence basis missing or malformed")
    boundary = str(app.get("boundary", ""))
    for phrase in ("never approval", "production acceptance", "host Python type-dispatch equivalence", "business adequacy", "never sufficient formalization evidence by themselves"):
        _expect(phrase in boundary, problems, f"application boundary missing required phrase: {phrase}")


def validate_application(root: Path) -> list[str]:
    """Fail-closed public wrapper for candidate plus disclosed application evidence."""
    try:
        problems = candidate_checker.validate_candidate(root)
        candidate, error = strict_json(root / CANDIDATE_PATH)
        if candidate is None or error:
            if not any("candidate" in problem for problem in problems):
                problems.append(error or "candidate unreadable for application validation")
            return problems
        _validate_application_document(root, candidate, problems)
        return problems
    except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError) as exc:
        return [f"application validation error: {type(exc).__name__}"]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Validate the disclosed ymd2ord R10 formalization application: exact before/after bytes, "
            "candidate clause correspondence, validation-chain support, and optional proof-certificate recheck."
        )
    )
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--mumei-bin", default=None)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    root = args.root.resolve()
    problems = validate_application(root)
    binary = args.mumei_bin or candidate_checker.find_mumei(root)
    recheck = "skipped"
    if not problems and binary:
        ok, detail = candidate_checker.recheck_certificate(root, binary)
        recheck = "passed" if ok else "failed"
        if not ok:
            problems.append(detail)
    result = {"status": "passed" if not problems else "failed", "certificate_recheck": recheck, "problems": problems}
    print(json.dumps(result, indent=2))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
