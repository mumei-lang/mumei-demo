#!/usr/bin/env python3
"""Consumer check for the ymd2ord R10 bool-boundary formalization candidate evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import generate_reqlinked_validation as reqlinked
import ingest_human_decision as ihd

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE_SCHEMA = "mumei-demo.ymd2ord-r10-formalization-candidate/v0"
CANDIDATE_PATH = Path("scenarios/real_migration_ymd2ord/r10_formalization_candidate.json")
CONTRACT_PATH = Path("scenarios/real_migration_ymd2ord/r10_candidate/bool_boundary.mm")
DEPENDENCY_PATH = Path("scenarios/real_migration_ymd2ord/mumei/ymd2ord.mm")
CERT_PATH = Path("scenarios/real_migration_ymd2ord/r10_candidate/bool_boundary.proof.json")
DEPENDENCY_CERT_PATH = Path("scenarios/real_migration_ymd2ord/mumei/ymd2ord.proof.json")
VALIDATION_PATH = Path("scenarios/real_migration_ymd2ord/spec_validation_r10_bool_boundary_candidate.json")
PACKET_PATH = Path("proofs/human-decision-application/ymd2ord-r10-decided/decision-packet.consumed.json")
APPLICATION_PATH = Path("proofs/human-decision-application/ymd2ord-r10-decided/application.json")
ATOMS = ("bool_to_i64", "int_like_to_i64", "ymd2ord_int_like_epoch_day")
REQUIRED_CHECKS = {
    "clause_informativeness",
    "disconnected_clauses",
    "duplicate_clauses",
    "postcondition_vacuity",
    "precondition_satisfiability",
}
EXPECTED_TOP_KEYS = {
    "schema",
    "candidate_id",
    "created_at",
    "lane",
    "requirement_id",
    "traceability_requirement_id",
    "requirement_text",
    "state",
    "application_boundary",
    "packet",
    "proposed_traceability_row",
    "formal_artifacts",
    "validation_chain",
    "verification",
    "boundary_interpretation",
    "non_goals",
}
EXPECTED_ROLES = [
    "false_true_to_zero_one",
    "tagged_int_like_input_conversion",
    "converted_values_inherit_valid_date_domain",
    "converted_values_applied_to_epoch_day",
]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha256_if_file(path: Path) -> str | None:
    return sha256(path) if path.is_file() else None


def compact(text: str) -> str:
    return "".join(text.split())


def normalized(text: str) -> str:
    return " ".join(text.split())


def strict_json(path: Path) -> tuple[dict | None, str | None]:
    try:
        value = ihd.strict_loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        return None, f"{path}: unreadable or ambiguous JSON: {type(exc).__name__}"
    if not isinstance(value, dict):
        return None, f"{path}: top-level JSON value must be an object"
    return value, None


def _expect(condition: bool, problems: list[str], message: str) -> None:
    if not condition:
        problems.append(message)


def _expect_exact_keys(value: object, expected: set[str], label: str, problems: list[str]) -> None:
    _expect(isinstance(value, dict) and set(value) == expected, problems, f"{label} keys differ from the closed v0 layout")


def _check_reference(root: Path, problems: list[str], reference: object, expected_path: Path, label: str) -> dict | None:
    if not isinstance(reference, dict):
        problems.append(f"{label} reference must be an object")
        return None
    _expect(reference.get("path") == str(expected_path), problems, f"{label} path mismatch")
    path = root / expected_path
    if not path.is_file():
        problems.append(f"{label} artifact missing: {expected_path}")
        return None
    _expect(reference.get("sha256") == sha256(path), problems, f"{label} sha256 does not match pinned artifact bytes")
    doc, error = strict_json(path)
    if error:
        problems.append(f"{label}: {error}")
    return doc


def _check_reference_bytes(root: Path, problems: list[str], reference: object, expected_path: Path, label: str) -> None:
    if not isinstance(reference, dict):
        problems.append(f"{label} reference must be an object")
        return
    _expect(reference.get("path") == str(expected_path), problems, f"{label} path mismatch")
    path = root / expected_path
    if not path.is_file():
        problems.append(f"{label} artifact missing: {expected_path}")
        return
    _expect(reference.get("sha256") == sha256(path), problems, f"{label} sha256 does not match pinned artifact bytes")


def _atom_span(text: str, atom: str) -> str:
    match = re.search(rf"^atom\s+{re.escape(atom)}\b", text, re.MULTILINE)
    if match is None:
        raise ValueError(f"atom missing: {atom}")
    following = re.search(r"^atom\s+\w+\b", text[match.end() :], re.MULTILINE)
    end = match.end() + following.start() if following else len(text)
    return text[match.start() : end]


def extract_atom_clauses(path: Path, atom: str) -> dict[str, str | None]:
    span = _atom_span(path.read_text(encoding="utf-8"), atom)
    clauses: dict[str, str | None] = {}
    for kind in ("requires", "ensures"):
        match = re.search(rf"{kind}:\s*(.*?);", span, re.DOTALL)
        clauses[kind] = normalized(match.group(1)) if match else None
    return clauses


def _linked_clause_map(candidate: dict, problems: list[str]) -> dict[tuple[str, str], dict]:
    proposed = candidate.get("proposed_traceability_row")
    if not isinstance(proposed, dict):
        problems.append("proposed traceability row missing or malformed")
        return {}
    _expect_exact_keys(proposed, {"requirement_id", "status", "extracted_text", "linked_clauses", "approval", "rationale"}, "proposed traceability row", problems)
    _expect(proposed.get("requirement_id") == "REQ-R10", problems, "proposed row id mismatch")
    _expect(proposed.get("status") == "formalized", problems, "proposed row must be the future formalized state")
    _expect(proposed.get("extracted_text") == candidate.get("requirement_text"), problems, "proposed row extracted text mismatch")
    _expect_exact_keys(proposed.get("approval"), {"state"}, "proposed row approval", problems)
    _expect((proposed.get("approval") or {}).get("state") == "unreviewed", problems, "proposed row must not claim review")
    rationale = str(proposed.get("rationale", ""))
    _expect("is_bool tags are input representations inside the bounded Mumei model" in rationale, problems, "proposed row rationale does not bound is_bool host-type meaning")
    _expect("separate decision application" in rationale, problems, "proposed row rationale does not reserve application")
    links = proposed.get("linked_clauses") if isinstance(proposed.get("linked_clauses"), list) else []
    _expect(len(links) == 4, problems, "proposed row must link exactly four boundary clauses")
    result: dict[tuple[str, str], dict] = {}
    roles = []
    for link in links:
        if not isinstance(link, dict):
            problems.append("linked clause entry malformed")
            continue
        _expect_exact_keys(link, {"atom", "clause_type", "clause_text", "role"}, "linked clause", problems)
        roles.append(link.get("role"))
        key = (str(link.get("atom")), str(link.get("clause_type")))
        if key in result:
            problems.append(f"duplicate linked clause key {key}")
        result[key] = link
    _expect(roles == EXPECTED_ROLES, problems, "linked clause roles/order mismatch")
    return result


def _validate_live_rows_applied(root: Path, candidate: dict, problems: list[str]) -> None:
    requirements, req_error = strict_json(root / "scenarios/real_migration_ymd2ord/requirements.json")
    if req_error or requirements is None:
        problems.append(req_error or "requirements unreadable")
    else:
        rows = [row for row in requirements.get("requirements", []) if isinstance(row, dict) and row.get("id") == "R10"]
        _expect(len(rows) == 1 and rows[0].get("status") == "formalized", problems, "live requirements R10 row must be formalized only through the disclosed application")
        if len(rows) == 1:
            rationale = str(rows[0].get("rationale", ""))
            _expect("not approval, production acceptance, host equivalence" in rationale and "business adequacy" in rationale, problems, "live requirements R10 rationale missing formalized-row boundary")
    traceability, trace_error = strict_json(root / "scenarios/real_migration_ymd2ord/agent_traceability.json")
    if trace_error or traceability is None:
        problems.append(trace_error or "traceability unreadable")
    else:
        rows = [row for row in traceability.get("requirements", []) if isinstance(row, dict) and row.get("requirement_id") == "REQ-R10"]
        _expect(len(rows) == 1, problems, "live traceability REQ-R10 row absent or ambiguous")
        if len(rows) == 1:
            _expect(rows[0].get("status") == "formalized", problems, "live traceability REQ-R10 status must be formalized only through the disclosed application")
            _expect(rows[0].get("linked_clauses") == (candidate.get("proposed_traceability_row") or {}).get("linked_clauses"), problems, "live traceability linked_clauses must exactly match the digest-pinned candidate clauses")


def _validate_validation_artifact(root: Path, candidate: dict, problems: list[str]) -> None:
    chain = candidate.get("validation_chain")
    if not isinstance(chain, dict):
        problems.append("validation chain missing or malformed")
        return
    _expect_exact_keys(chain, {"artifact", "kind", "live_traceability_used", "required_checks", "boundary"}, "validation chain", problems)
    _expect(chain.get("kind") == "candidate_scoped_validation_with_proposed_traceability", problems, "validation chain kind mismatch")
    _expect(chain.get("live_traceability_used") is False, problems, "candidate validation must not consume live traceability")
    _expect(chain.get("required_checks") == sorted(REQUIRED_CHECKS), problems, "validation chain required check list mismatch")
    boundary = str(chain.get("boundary", ""))
    for phrase in ("not a live supplementary requirement-linked shard", "does not validate or authorize live row promotion", "circular byte binding"):
        _expect(phrase in boundary, problems, f"validation chain boundary missing required phrase: {phrase}")
    artifact_ref = chain.get("artifact")
    validation = _check_reference(root, problems, artifact_ref, VALIDATION_PATH, "candidate validation artifact")
    if isinstance(artifact_ref, dict):
        _expect_exact_keys(artifact_ref, {"path", "sha256"}, "candidate validation artifact reference", problems)
    if validation is None:
        return
    _expect(validation.get("schema") == "mumei-agent.spec-validation/v1", problems, "candidate validation artifact schema mismatch")
    _expect(not VALIDATION_PATH.name.endswith("_reqlinked.json"), problems, "candidate validation artifact must not pose as a live reqlinked shard")
    spec_source = validation.get("spec_source") if isinstance(validation.get("spec_source"), dict) else {}
    _expect(spec_source.get("path") == str(CONTRACT_PATH) and spec_source.get("kind") == "mm", problems, "validation artifact does not pin the boundary contract source identity")

    atoms = validation.get("atoms") if isinstance(validation.get("atoms"), list) else []
    by_atom = {atom.get("atom"): atom for atom in atoms if isinstance(atom, dict)}
    _expect(set(by_atom) == set(ATOMS), problems, "validation artifact atom coverage mismatch")
    for atom_name in ATOMS:
        atom = by_atom.get(atom_name)
        if not isinstance(atom, dict):
            continue
        _expect(atom.get("status") == "valid", problems, f"validation artifact atom {atom_name} is not valid")
        _expect((atom.get("traceability") or {}).get("status") == "linked", problems, f"validation artifact atom {atom_name} is not linked")
        _expect((atom.get("traceability") or {}).get("requirement_ids") == ["REQ-R10"], problems, f"validation artifact atom {atom_name} requirement linkage mismatch")
        checks = atom.get("checks") if isinstance(atom.get("checks"), dict) else {}
        _expect(set(checks) == REQUIRED_CHECKS, problems, f"validation artifact atom {atom_name} check coverage mismatch")
        expected_basis = {
            "clause_informativeness": "deterministic",
            "disconnected_clauses": "deterministic",
            "duplicate_clauses": "deterministic",
            "postcondition_vacuity": "solver",
            "precondition_satisfiability": "solver",
        }
        for check_name, check in checks.items():
            if isinstance(check, dict):
                _expect_exact_keys(check, {"basis", "findings", "status"}, f"validation artifact atom {atom_name} check {check_name}", problems)
                _expect(check.get("status") == "valid", problems, f"validation artifact atom {atom_name} check {check_name} is not valid")
                _expect(check.get("basis") == expected_basis[check_name], problems, f"validation artifact atom {atom_name} check {check_name} basis mismatch")
                _expect(check.get("findings") == [], problems, f"validation artifact atom {atom_name} check {check_name} carries findings despite valid status")
    summary = validation.get("summary") if isinstance(validation.get("summary"), dict) else {}
    _expect(summary.get("atoms") == 3 and summary.get("valid") == 3 and summary.get("warning") == 0 and summary.get("invalid") == 0 and summary.get("unknown") == 0, problems, "validation artifact atom summary is not cleanly valid")

    req_rows = [row for row in validation.get("requirements", []) if isinstance(row, dict) and row.get("requirement_id") == "REQ-R10"]
    _expect(len(req_rows) == 1, problems, "validation artifact does not contain exactly one REQ-R10 roll-up")
    if len(req_rows) == 1:
        row = req_rows[0]
        _expect(row.get("validation_rollup") == "valid", problems, "REQ-R10 candidate validation roll-up is not valid")
        _expect(row.get("linked_atoms") == sorted(ATOMS), problems, "REQ-R10 candidate validation linked atom set mismatch")
        _expect(row.get("approval_state") == "unreviewed", problems, "REQ-R10 candidate validation must not claim review")
    _expect((validation.get("requirements_summary") or {}).get("valid") == 1 and (validation.get("requirements_summary") or {}).get("total") == 1, problems, "validation artifact requirement summary mismatch")

    provenance = validation.get("validation_provenance") if isinstance(validation.get("validation_provenance"), dict) else {}
    _expect(provenance.get("kind") == "candidate_scoped_validation_with_proposed_traceability", problems, "validation provenance kind mismatch")
    note = str(provenance.get("note", ""))
    for phrase in ("not a live reqlinked shard", "does not validate live row linkage or promotion", "host type-dispatch equivalence"):
        _expect(phrase in note, problems, f"validation provenance note missing required phrase: {phrase}")
    inputs = provenance.get("inputs") if isinstance(provenance.get("inputs"), dict) else {}
    scope = inputs.get("traceability_scope") if isinstance(inputs.get("traceability_scope"), dict) else {}
    _expect(scope.get("kind") == "candidate_scoped_proposed_traceability", problems, "validation traceability scope kind mismatch")
    _expect(scope.get("live_traceability_used") is False, problems, "validation traceability scope must not use live traceability")
    _expect(scope.get("included_requirement_ids") == ["REQ-R10"], problems, "validation traceability scope is not exactly REQ-R10")
    try:
        trace, _metadata = reqlinked._r10_candidate_traceability(root / CANDIDATE_PATH)
        derived = hashlib.sha256(reqlinked._canonical_json(trace).encode("utf-8")).hexdigest()
    except (OSError, ValueError, TypeError, KeyError, AttributeError, SystemExit):
        derived = None
    _expect(scope.get("derived_sha256") == derived, problems, "validation traceability derived input digest mismatch")
    _expect((inputs.get("spec") or {}).get("sha256") == sha256_if_file(root / CONTRACT_PATH), problems, "validation artifact does not pin the boundary contract digest")
    _expect((inputs.get("dependency_contract") or {}).get("sha256") == sha256_if_file(root / DEPENDENCY_PATH), problems, "validation artifact does not pin the dependency contract digest")
    _expect((inputs.get("dependency_proof_certificate") or {}).get("sha256") == sha256_if_file(root / DEPENDENCY_CERT_PATH), problems, "validation artifact does not pin the dependency certificate digest")
    _expect((inputs.get("boundary_proof_certificate") or {}).get("sha256") == sha256_if_file(root / CERT_PATH), problems, "validation artifact does not pin the boundary certificate digest")
    candidate_input = inputs.get("formalization_candidate") if isinstance(inputs.get("formalization_candidate"), dict) else {}
    _expect(candidate_input.get("path") == str(CANDIDATE_PATH), problems, "validation artifact does not identify the formalization candidate path")
    _expect("avoiding a circular byte binding" in str(candidate_input.get("digest_binding", "")), problems, "validation artifact does not disclose the one-way digest-binding design")


def _validate_candidate(root: Path) -> list[str]:
    problems: list[str] = []
    candidate, error = strict_json(root / CANDIDATE_PATH)
    if error or candidate is None:
        return [error or "candidate missing"]

    _expect(set(candidate) == EXPECTED_TOP_KEYS, problems, "candidate top-level keys differ from the closed v0 layout")
    _expect(candidate.get("schema") == CANDIDATE_SCHEMA, problems, "candidate schema mismatch")
    _expect(candidate.get("candidate_id") == "ymd2ord-r10-bool-boundary-conversion", problems, "candidate id mismatch")
    _expect(candidate.get("lane") == "real_migration_ymd2ord", problems, "candidate lane mismatch")
    _expect(candidate.get("requirement_id") == "R10", problems, "candidate requirement id mismatch")
    _expect(candidate.get("traceability_requirement_id") == "REQ-R10", problems, "candidate traceability id mismatch")
    _expect(candidate.get("requirement_text") == "boolean inputs are excluded or intentionally accepted as integers", problems, "candidate requirement text mismatch")
    _expect(candidate.get("state") == "candidate_unapplied", problems, "candidate must remain explicitly unapplied")

    packet = candidate.get("packet")
    packet_doc = _check_reference(root, problems, packet, PACKET_PATH, "decision packet")
    if isinstance(packet, dict):
        _expect_exact_keys(packet, {"path", "sha256", "schema", "formalization_state_at_decision", "linked_clauses_boundary"}, "decision packet reference", problems)
        _expect(packet.get("schema") == "mumei-demo.human-decision-packet/v0", problems, "decision packet schema pin mismatch")
        _expect(packet.get("formalization_state_at_decision") == "absent", problems, "decision-time formalization state pin mismatch")
        linkage_boundary = str(packet.get("linked_clauses_boundary", ""))
        _expect("consumed packet schema has no linked_clauses member" in linkage_boundary, problems, "candidate does not explain why packet bytes cannot carry linked_clauses")
        _expect("historical bytes are immutable" in linkage_boundary, problems, "candidate does not disclose immutable historical packet bytes")
        _expect("live traceability linked_clauses intentionally remain empty" in linkage_boundary.lower(), problems, "candidate does not pin the unapplied linked-clauses boundary")
    if packet_doc is not None:
        _expect(packet_doc.get("schema") == "mumei-demo.human-decision-packet/v0", problems, "pinned packet schema mismatch")
        _expect(packet_doc.get("lane") == "real_migration_ymd2ord", problems, "pinned packet lane mismatch")
        _expect(packet_doc.get("requirement_id") == "R10", problems, "pinned packet row mismatch")
        _expect((packet_doc.get("formalization") or {}).get("state") == "absent", problems, "pinned packet no longer records absent formalization at decision time")

    application_ref = candidate.get("application_boundary")
    application_doc = _check_reference(root, problems, application_ref, APPLICATION_PATH, "decision application")
    if isinstance(application_ref, dict):
        _expect_exact_keys(application_ref, {"path", "sha256", "row_status_after_accept", "note"}, "application boundary", problems)
        _expect(application_ref.get("row_status_after_accept") == "unformalized", problems, "application boundary must pin the still-unformalized row state")
        _expect("separate decision-application PR" in str(application_ref.get("note", "")), problems, "application boundary does not reserve row-state application for a separate PR")
    if application_doc is not None:
        readiness = application_doc.get("readiness_diff") if isinstance(application_doc.get("readiness_diff"), dict) else {}
        row_change = readiness.get("row_status_change") if isinstance(readiness.get("row_status_change"), dict) else {}
        _expect(application_doc.get("row") == "R10", problems, "pinned application row mismatch")
        _expect(application_doc.get("decision") == "accept", problems, "pinned application decision mismatch")
        _expect(row_change.get("after") == "unformalized", problems, "pinned application does not keep R10 unformalized")

    _validate_live_rows_applied(root, candidate, problems)
    links = _linked_clause_map(candidate, problems)
    expected_link_keys = {
        ("bool_to_i64", "ensures"),
        ("int_like_to_i64", "ensures"),
        ("ymd2ord_int_like_epoch_day", "requires"),
        ("ymd2ord_int_like_epoch_day", "ensures"),
    }
    _expect(set(links) == expected_link_keys, problems, "linked clause atom/type coverage mismatch")

    artifacts = candidate.get("formal_artifacts")
    if not isinstance(artifacts, dict):
        problems.append("formal artifact references missing or malformed")
        artifacts = {}
    else:
        _expect_exact_keys(artifacts, {"contract", "dependency_contract", "proof_certificate", "dependency_proof_certificate"}, "formal artifacts", problems)
        _expect_exact_keys(artifacts.get("contract"), {"path", "sha256"}, "contract reference", problems)
        _expect_exact_keys(artifacts.get("dependency_contract"), {"path", "sha256"}, "dependency contract reference", problems)
        _expect_exact_keys(artifacts.get("proof_certificate"), {"path", "sha256", "certificate_hash"}, "proof certificate reference", problems)
        _expect_exact_keys(artifacts.get("dependency_proof_certificate"), {"path", "sha256", "certificate_hash", "atom_proof_hash", "atom_status", "atom_z3_check_result", "mumei_version", "verifier_policy_version"}, "dependency proof certificate reference", problems)
    _check_reference_bytes(root, problems, artifacts.get("contract"), CONTRACT_PATH, "boundary contract")
    _check_reference_bytes(root, problems, artifacts.get("dependency_contract"), DEPENDENCY_PATH, "dependency contract")
    cert_doc = _check_reference(root, problems, artifacts.get("proof_certificate"), CERT_PATH, "boundary proof certificate")
    dependency_cert_doc = _check_reference(root, problems, artifacts.get("dependency_proof_certificate"), DEPENDENCY_CERT_PATH, "dependency proof certificate")

    contract_file = root / CONTRACT_PATH
    if contract_file.is_file():
        source_clauses = {atom: extract_atom_clauses(contract_file, atom) for atom in ATOMS}
        for key, link in links.items():
            atom_name, clause_type = key
            _expect(source_clauses[atom_name].get(clause_type) == link.get("clause_text"), problems, f"{atom_name} {clause_type} linked clause diverges from bool_boundary.mm")
    bool_link = links.get(("bool_to_i64", "ensures"), {})
    int_link = links.get(("int_like_to_i64", "ensures"), {})
    requires_link = links.get(("ymd2ord_int_like_epoch_day", "requires"), {})
    ensures_link = links.get(("ymd2ord_int_like_epoch_day", "ensures"), {})
    _expect(bool_link.get("clause_text") == "result == (if value { 1 } else { 0 })", problems, "primitive bool conversion clause mismatch")
    _expect(bool_link.get("role") == "false_true_to_zero_one", problems, "primitive bool conversion role mismatch")
    _expect(int_link.get("clause_text") == "result == (if is_bool { if bool_value { 1 } else { 0 } } else { int_value })", problems, "tagged int-like conversion clause mismatch")
    requires_text = str(requires_link.get("clause_text", ""))
    for fragment in (">= 1970", "<= 9999", ">= 1", "<= 12", "year_is_bool", "month_is_bool", "day_is_bool", "% 400 == 0"):
        _expect(fragment in requires_text, problems, f"converted-domain requires clause missing {fragment}")
    ensures_text = str(ensures_link.get("clause_text", ""))
    _expect("result == ordinal.ymd2ord_epoch_day(" in ensures_text and "year_int" in ensures_text and "month_int" in ensures_text and "day_int" in ensures_text, problems, "ensures clause does not apply ordinal to converted values")

    if cert_doc is not None:
        atoms = cert_doc.get("atoms") if isinstance(cert_doc.get("atoms"), list) else []
        _expect(cert_doc.get("file") == "bool_boundary.mm", problems, "boundary proof certificate file binding mismatch")
        _expect(cert_doc.get("all_verified") is True, problems, "boundary proof certificate is not all_verified")
        _expect(len(atoms) == 3, problems, "boundary proof certificate must contain exactly three atoms")
        by_name = {atom.get("name"): atom for atom in atoms if isinstance(atom, dict)}
        _expect(set(by_name) == set(ATOMS), problems, "boundary proof certificate atom coverage mismatch")
        certificate_ref = artifacts.get("proof_certificate") if isinstance(artifacts.get("proof_certificate"), dict) else {}
        _expect(certificate_ref.get("certificate_hash") == cert_doc.get("certificate_hash"), problems, "boundary certificate hash pin mismatch")
        for atom_name in ATOMS:
            atom = by_name.get(atom_name)
            if not isinstance(atom, dict):
                continue
            _expect(atom.get("status") == "verified", problems, f"boundary certificate atom {atom_name} is not verified")
            _expect(atom.get("z3_check_result") == "unsat", problems, f"boundary certificate atom {atom_name} solver result is not unsat")
            for clause_type in ("requires", "ensures"):
                link = links.get((atom_name, clause_type))
                if link is not None:
                    _expect(compact(str(atom.get(clause_type, ""))) == compact(str(link.get("clause_text", ""))), problems, f"certificate {atom_name} {clause_type} does not match linked clause modulo whitespace")
        wrapper = by_name.get("ymd2ord_int_like_epoch_day") if isinstance(by_name.get("ymd2ord_int_like_epoch_day"), dict) else {}
        dependencies = wrapper.get("dependency_hashes") if isinstance(wrapper.get("dependency_hashes"), dict) else {}
        _expect("atom:ordinal::ymd2ord_epoch_day" in dependencies, problems, "wrapper certificate does not pin the ordinal dependency hash")

    if dependency_cert_doc is not None:
        dep_atoms = dependency_cert_doc.get("atoms") if isinstance(dependency_cert_doc.get("atoms"), list) else []
        dep_atom = next((atom for atom in dep_atoms if isinstance(atom, dict) and atom.get("name") == "ymd2ord_epoch_day"), None)
        _expect(dependency_cert_doc.get("all_verified") is True and dep_atom is not None, problems, "dependency proof certificate is not all-verified for ymd2ord_epoch_day")
        dep_ref = artifacts.get("dependency_proof_certificate") if isinstance(artifacts.get("dependency_proof_certificate"), dict) else {}
        if isinstance(dep_atom, dict):
            _expect(dep_ref.get("atom_proof_hash") == dep_atom.get("proof_hash"), problems, "dependency atom proof hash pin mismatch")
            _expect(dep_ref.get("atom_status") == dep_atom.get("status"), problems, "dependency atom status pin mismatch")
            _expect(dep_ref.get("atom_z3_check_result") == dep_atom.get("z3_check_result"), problems, "dependency atom solver-result pin mismatch")
        _expect(dep_ref.get("certificate_hash") == dependency_cert_doc.get("certificate_hash"), problems, "dependency certificate hash pin mismatch")
        _expect(dep_ref.get("mumei_version") == dependency_cert_doc.get("mumei_version"), problems, "dependency certificate mumei-version pin mismatch")
        _expect(dep_ref.get("verifier_policy_version") == dependency_cert_doc.get("verifier_policy_version"), problems, "dependency certificate verifier-policy pin mismatch")

    verification = candidate.get("verification")
    if not isinstance(verification, dict):
        problems.append("verification section missing or malformed")
    else:
        _expect_exact_keys(verification, {"method", "evidence_class", "status", "atoms", "wrapper_atom", "boundary"}, "verification section", problems)
        _expect(verification.get("method") == "mumei verify --proof-cert; consumer rechecks boundary and ordinal dependency certificates with mumei verify-cert", problems, "verification method mismatch")
        _expect(verification.get("evidence_class") == "solver_symbolic_contract_verification", problems, "verification evidence class mismatch")
        _expect(verification.get("status") == "verified", problems, "verification status mismatch")
        _expect(verification.get("wrapper_atom") == "ymd2ord_int_like_epoch_day", problems, "verification wrapper atom mismatch")
        verification_atoms = verification.get("atoms") if isinstance(verification.get("atoms"), list) else []
        _expect([atom.get("atom") for atom in verification_atoms if isinstance(atom, dict)] == list(ATOMS), problems, "verification atom ordering/coverage mismatch")
        if cert_doc is not None:
            cert_atoms = {atom.get("name"): atom for atom in cert_doc.get("atoms", []) if isinstance(atom, dict)}
            for item in verification_atoms:
                if not isinstance(item, dict):
                    continue
                _expect_exact_keys(item, {"atom", "proof_hash", "status", "z3_check_result", "dependency_hashes"}, "verification atom", problems)
                atom = cert_atoms.get(item.get("atom"), {})
                _expect(item.get("proof_hash") == atom.get("proof_hash"), problems, f"verification proof hash mismatch for {item.get('atom')}")
                _expect(item.get("z3_check_result") == atom.get("z3_check_result"), problems, f"verification solver result mismatch for {item.get('atom')}")
                _expect(item.get("dependency_hashes") == atom.get("dependency_hashes"), problems, f"verification dependency hashes mismatch for {item.get('atom')}")
        verification_boundary = str(verification.get("boundary", ""))
        for phrase in ("Finite input observations and hash equality are not the formalization basis", "host Python type-dispatch equivalence", "production acceptance", "implementation approval"):
            _expect(phrase in verification_boundary, problems, f"verification boundary missing required phrase: {phrase}")

    interpretation = candidate.get("boundary_interpretation")
    if not isinstance(interpretation, dict):
        problems.append("boundary interpretation missing or malformed")
    else:
        _expect_exact_keys(interpretation, {"bool_year_case", "valid_int_like_nonempty_case", "host_boundary"}, "boundary interpretation", problems)
        bool_year = str(interpretation.get("bool_year_case", ""))
        nonempty = str(interpretation.get("valid_int_like_nonempty_case", ""))
        host = str(interpretation.get("host_boundary", ""))
        _expect("0 or 1" in bool_year and "1970" in bool_year and "not treated as a separate vacuous proof artifact" in bool_year, problems, "bool-year boundary interpretation is incomplete")
        _expect("precondition-satisfiability" in nonempty and "valid tagged integer inputs exist" in nonempty and "cannot rest on bool year inputs alone" in nonempty, problems, "non-vacuous valid-input interpretation is incomplete")
        _expect("tagged input representations in the bounded Mumei model" in host and "do not prove Python host type dispatch" in host and "semantic equivalence" in host, problems, "host boundary interpretation is incomplete")

    non_goals = candidate.get("non_goals")
    _expect(isinstance(non_goals, list) and any("row-state transition" in item for item in non_goals) and any("live traceability linked_clauses" in item for item in non_goals) and any("host Python type-dispatch equivalence" in item for item in non_goals) and any("finite-input observation or hash equality" in item for item in non_goals), problems, "candidate non-goals are incomplete")

    _validate_validation_artifact(root, candidate, problems)
    return problems


def validate_candidate(root: Path) -> list[str]:
    """Fail-closed public wrapper: malformed artifact shapes become validation problems."""
    try:
        return _validate_candidate(root)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, re.error) as exc:
        return [f"candidate validation error: {type(exc).__name__}"]


def find_mumei(root: Path) -> str | None:
    candidates = []
    if os.environ.get("MUMEI_BIN"):
        candidates.append(Path(os.environ["MUMEI_BIN"]))
    candidates.extend([root.parent / "mumei" / "target" / "release" / "mumei", root.parent / "mumei" / "target" / "debug" / "mumei"])
    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return shutil.which("mumei")


def recheck_certificate(root: Path, binary: str) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory(prefix="ymd2ord-r10-cert-") as tmp:
        work = Path(tmp)
        for source in (CONTRACT_PATH, DEPENDENCY_PATH, CERT_PATH, DEPENDENCY_CERT_PATH):
            shutil.copyfile(root / source, work / source.name)
        try:
            proc = subprocess.run(
                [binary, "verify-cert", CERT_PATH.name, CONTRACT_PATH.name],
                cwd=work,
                text=True,
                capture_output=True,
                timeout=60,
                check=False,
            )
            dependency_proc = subprocess.run(
                [binary, "verify-cert", DEPENDENCY_CERT_PATH.name, DEPENDENCY_PATH.name],
                cwd=work,
                text=True,
                capture_output=True,
                timeout=60,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return False, "verify-cert could not run"
    output = proc.stdout + proc.stderr
    dependency_output = dependency_proc.stdout + dependency_proc.stderr
    if proc.returncode != 0 or dependency_proc.returncode != 0:
        return False, "verify-cert exited nonzero"
    if "All verified: true" not in output or "3 proven" not in output:
        return False, "verify-cert output does not report three proven boundary atoms"
    if "All verified: true" not in dependency_output or "3 proven" not in dependency_output:
        return False, "verify-cert output does not report three proven ordinal dependency atoms"
    dependency_note = "; dependency certificate carries the disclosed superseded-policy warning" if "superseded verifier semantics" in dependency_output else ""
    return True, "verify-cert rechecked the pinned boundary and ordinal dependency certificates against the pinned sources" + dependency_note


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Validate the ymd2ord R10 formalization candidate evidence: digest bindings, "
            "exact proposed clause linkage, candidate-scoped validation support, and optional proof-certificate recheck."
        )
    )
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--mumei-bin", default=None)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    root = args.root.resolve()
    problems = validate_candidate(root)
    binary = args.mumei_bin or find_mumei(root)
    recheck = "skipped"
    if not problems and binary:
        ok, detail = recheck_certificate(root, binary)
        recheck = "passed" if ok else "failed"
        if not ok:
            problems.append(detail)
    result = {"status": "passed" if not problems else "failed", "certificate_recheck": recheck, "problems": problems}
    print(json.dumps(result, indent=2))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
