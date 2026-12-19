#!/usr/bin/env python3
"""Consumer check for the unapplied ymd2ord R7 formalization candidate."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import ingest_human_decision as ihd

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE_SCHEMA = "mumei-demo.ymd2ord-r7-formalization-candidate/v0"
CANDIDATE_PATH = Path("scenarios/real_migration_ymd2ord/r7_formalization_candidate.json")
CONTRACT_PATH = Path("scenarios/real_migration_ymd2ord/mumei/adjacent_date.mm")
DEPENDENCY_PATH = Path("scenarios/real_migration_ymd2ord/mumei/ymd2ord.mm")
CERT_PATH = Path("scenarios/real_migration_ymd2ord/mumei/adjacent_date.proof.json")
PACKET_PATH = Path("proofs/human-decision-application/ymd2ord-r7-decided/decision-packet.consumed.json")
APPLICATION_PATH = Path("proofs/human-decision-application/ymd2ord-r7-decided/application.json")
EXPECTED_ENSURES = "result == ordinal.ymd2ord_epoch_day(year_a, month_a, day_a) + 1"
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
    "verification",
    "non_goals",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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


def extract_contract_clauses(path: Path) -> tuple[str, str]:
    text = path.read_text(encoding="utf-8")
    requires = text.split("  requires: ", 1)[1].split(";\n  ensures: ", 1)[0]
    ensures = text.split(";\n  ensures: ", 1)[1].split(";", 1)[0]
    return normalized(requires), normalized(ensures)


def _expect(condition: bool, problems: list[str], message: str) -> None:
    if not condition:
        problems.append(message)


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


def validate_candidate(root: Path) -> list[str]:
    problems: list[str] = []
    candidate_file = root / CANDIDATE_PATH
    candidate, error = strict_json(candidate_file)
    if error or candidate is None:
        return [error or "candidate missing"]

    _expect(set(candidate) == EXPECTED_TOP_KEYS, problems, "candidate top-level keys differ from the closed v0 layout")
    _expect(candidate.get("schema") == CANDIDATE_SCHEMA, problems, "candidate schema mismatch")
    _expect(candidate.get("candidate_id") == "ymd2ord-r7-adjacent-epoch-day", problems, "candidate id mismatch")
    _expect(candidate.get("lane") == "real_migration_ymd2ord", problems, "candidate lane mismatch")
    _expect(candidate.get("requirement_id") == "R7", problems, "candidate requirement id mismatch")
    _expect(candidate.get("traceability_requirement_id") == "REQ-R7", problems, "candidate traceability id mismatch")
    _expect(candidate.get("requirement_text") == "adjacent valid dates differ by one epoch day", problems, "candidate requirement text mismatch")
    _expect(candidate.get("state") == "candidate_unapplied", problems, "candidate must remain explicitly unapplied")

    packet = candidate.get("packet")
    packet_doc = _check_reference(root, problems, packet, PACKET_PATH, "decision packet")
    if isinstance(packet, dict):
        _expect(packet.get("schema") == "mumei-demo.human-decision-packet/v0", problems, "decision packet schema pin mismatch")
        _expect(packet.get("formalization_state_at_decision") == "absent", problems, "decision-time formalization state pin mismatch")
        linkage_boundary = packet.get("linked_clauses_boundary", "")
        _expect("consumed packet schema has no linked_clauses member" in linkage_boundary, problems, "candidate does not explain why packet bytes cannot carry linked_clauses")
        _expect("live traceability linked_clauses intentionally remain empty" in linkage_boundary, problems, "candidate does not pin the unapplied linked-clauses boundary")
    if packet_doc is not None:
        _expect(packet_doc.get("schema") == "mumei-demo.human-decision-packet/v0", problems, "pinned packet schema mismatch")
        _expect(packet_doc.get("lane") == "real_migration_ymd2ord", problems, "pinned packet lane mismatch")
        _expect(packet_doc.get("requirement_id") == "R7", problems, "pinned packet row mismatch")
        _expect((packet_doc.get("formalization") or {}).get("state") == "absent", problems, "pinned packet no longer records absent formalization at decision time")

    boundary = candidate.get("application_boundary")
    application_doc = _check_reference(root, problems, boundary, APPLICATION_PATH, "decision application")
    if isinstance(boundary, dict):
        _expect(boundary.get("row_status_after_accept") == "unformalized", problems, "application boundary must pin the still-unformalized row state")
        note = boundary.get("note", "")
        _expect("separate decision-application PR" in note, problems, "application boundary does not reserve row-state application for a separate PR")
    if application_doc is not None:
        readiness = application_doc.get("readiness_diff") or {}
        row_change = readiness.get("row_status_change") or {}
        _expect(application_doc.get("row") == "R7", problems, "pinned application row mismatch")
        _expect(application_doc.get("decision") == "accept", problems, "pinned application decision mismatch")
        _expect(row_change.get("after") == "unformalized", problems, "pinned application does not keep R7 unformalized")

    requirements_doc, req_error = strict_json(root / "scenarios/real_migration_ymd2ord/requirements.json")
    if req_error or requirements_doc is None:
        problems.append(req_error or "requirements unreadable")
    else:
        rows = [row for row in requirements_doc.get("requirements", []) if row.get("id") == "R7"]
        _expect(len(rows) == 1 and rows[0].get("status") == "unformalized", problems, "live requirements R7 row must remain unformalized in the candidate PR")

    trace_doc, trace_error = strict_json(root / "scenarios/real_migration_ymd2ord/agent_traceability.json")
    if trace_error or trace_doc is None:
        problems.append(trace_error or "traceability unreadable")
    else:
        rows = [row for row in trace_doc.get("requirements", []) if row.get("requirement_id") == "REQ-R7"]
        _expect(len(rows) == 1, problems, "live traceability REQ-R7 row absent or ambiguous")
        if len(rows) == 1:
            _expect(rows[0].get("status") == "unformalized", problems, "live traceability REQ-R7 status must remain unformalized")
            _expect(rows[0].get("linked_clauses") == [], problems, "live traceability linked_clauses must remain untouched before application")

    proposed = candidate.get("proposed_traceability_row")
    if not isinstance(proposed, dict):
        problems.append("proposed traceability row missing or malformed")
        links = []
    else:
        _expect(proposed.get("requirement_id") == "REQ-R7", problems, "proposed row id mismatch")
        _expect(proposed.get("status") == "formalized", problems, "proposed row must be the future formalized state")
        _expect((proposed.get("approval") or {}).get("state") == "unreviewed", problems, "proposed row must not claim review")
        links = proposed.get("linked_clauses") if isinstance(proposed.get("linked_clauses"), list) else []
        _expect(len(links) == 2, problems, "proposed row must link exactly the requires and ensures clauses")
    by_type = {link.get("clause_type"): link for link in links if isinstance(link, dict)}
    requires_link = by_type.get("requires")
    ensures_link = by_type.get("ensures")
    _expect(requires_link is not None and ensures_link is not None, problems, "requires/ensures linked clauses missing")
    for link in (requires_link, ensures_link):
        if link is not None:
            _expect(link.get("atom") == "adjacent_epoch_day", problems, "linked clause atom mismatch")
    if ensures_link is not None:
        _expect(ensures_link.get("clause_text") == EXPECTED_ENSURES, problems, "ensures linked clause is not the exact two-input plus-one relation")
        _expect(ensures_link.get("role") == "two_input_epoch_day_difference_is_one", problems, "ensures linked clause role mismatch")
    if requires_link is not None:
        _expect(requires_link.get("role") == "bounded_two_date_domain_and_calendar_adjacency", problems, "requires linked clause role mismatch")

    artifacts = candidate.get("formal_artifacts")
    if not isinstance(artifacts, dict):
        problems.append("formal artifact references missing or malformed")
        artifacts = {}
    _check_reference_bytes(root, problems, artifacts.get("contract"), CONTRACT_PATH, "contract")
    _check_reference_bytes(root, problems, artifacts.get("dependency_contract"), DEPENDENCY_PATH, "dependency contract")
    _check_reference_bytes(root, problems, artifacts.get("proof_certificate"), CERT_PATH, "proof certificate")

    contract_file = root / CONTRACT_PATH
    cert_file = root / CERT_PATH
    if contract_file.is_file() and requires_link is not None and ensures_link is not None:
        try:
            source_requires, source_ensures = extract_contract_clauses(contract_file)
        except (IndexError, OSError) as exc:
            problems.append(f"contract clause extraction failed: {type(exc).__name__}")
        else:
            _expect(source_requires == requires_link.get("clause_text"), problems, "requires linked clause diverges from adjacent_date.mm")
            _expect(source_ensures == ensures_link.get("clause_text"), problems, "ensures linked clause diverges from adjacent_date.mm")

    cert, cert_error = strict_json(cert_file)
    if cert_error or cert is None:
        problems.append(cert_error or "proof certificate unreadable")
    else:
        atoms = cert.get("atoms") if isinstance(cert.get("atoms"), list) else []
        _expect(cert.get("file") == "adjacent_date.mm", problems, "proof certificate file binding mismatch")
        _expect(cert.get("all_verified") is True, problems, "proof certificate is not all_verified")
        _expect(len(atoms) == 1, problems, "proof certificate must contain exactly adjacent_epoch_day")
        if len(atoms) == 1 and isinstance(atoms[0], dict):
            atom = atoms[0]
            _expect(atom.get("name") == "adjacent_epoch_day", problems, "proof certificate atom mismatch")
            _expect(atom.get("status") == "verified", problems, "proof certificate atom is not verified")
            _expect(atom.get("z3_check_result") == "unsat", problems, "proof certificate solver result is not unsat")
            _expect(atom.get("dependencies") == ["ymd2ord_epoch_day"], problems, "proof certificate dependency mismatch")
            if requires_link is not None:
                _expect(compact(str(atom.get("requires", ""))) == compact(str(requires_link.get("clause_text", ""))), problems, "certificate requires clause does not match linked clause modulo whitespace")
            if ensures_link is not None:
                _expect(compact(str(atom.get("ensures", ""))) == compact(str(ensures_link.get("clause_text", ""))), problems, "certificate ensures clause does not match linked clause modulo whitespace")
            verification = candidate.get("verification") if isinstance(candidate.get("verification"), dict) else {}
            _expect(verification.get("proof_hash") == atom.get("proof_hash"), problems, "verification proof hash does not match certificate")
            _expect(verification.get("z3_check_result") == atom.get("z3_check_result"), problems, "verification solver result does not match certificate")
            _expect(verification.get("dependency_hashes") == atom.get("dependency_hashes"), problems, "verification dependency hashes do not match certificate")
        certificate_ref = artifacts.get("proof_certificate") if isinstance(artifacts.get("proof_certificate"), dict) else {}
        _expect(certificate_ref.get("certificate_hash") == cert.get("certificate_hash"), problems, "certificate hash pin mismatch")

    verification = candidate.get("verification")
    if not isinstance(verification, dict):
        problems.append("verification section missing or malformed")
    else:
        _expect(verification.get("method") == "mumei verify --proof-cert, rechecked with mumei verify-cert", problems, "verification method mismatch")
        _expect(verification.get("evidence_class") == "solver_symbolic_contract_verification", problems, "verification evidence class mismatch")
        _expect(verification.get("status") == "verified", problems, "verification status mismatch")
        connection = verification.get("r4_evidence_connection")
        if not isinstance(connection, dict):
            problems.append("R4 evidence connection missing or malformed")
        else:
            _expect(connection.get("requirement_id") == "R4", problems, "R4 evidence connection requirement id mismatch")
            _expect(connection.get("traceability_requirement_id") == "REQ-R4", problems, "R4 evidence connection traceability id mismatch")
            _expect(connection.get("dependency_atom") == "ordinal.ymd2ord_epoch_day", problems, "R4 evidence connection dependency atom mismatch")
            artifacts = candidate.get("formal_artifacts") if isinstance(candidate.get("formal_artifacts"), dict) else {}
            dependency_contract = artifacts.get("dependency_contract") if isinstance(artifacts.get("dependency_contract"), dict) else {}
            _expect(connection.get("dependency_contract_sha256") == dependency_contract.get("sha256"), problems, "R4 evidence connection dependency contract digest mismatch")
            _expect(connection.get("dependency_hash_in_adjacent_certificate") == (verification.get("dependency_hashes") or {}).get("atom:ordinal::ymd2ord_epoch_day"), problems, "R4 evidence connection adjacent dependency hash mismatch")
            dependency_cert_ref = connection.get("dependency_proof_certificate")
            if not isinstance(dependency_cert_ref, dict):
                problems.append("R4 dependency proof certificate reference missing or malformed")
            else:
                dependency_cert_path = root / "scenarios/real_migration_ymd2ord/mumei/ymd2ord.proof.json"
                _expect(dependency_cert_ref.get("path") == str(dependency_cert_path.relative_to(root)), problems, "R4 dependency proof certificate path mismatch")
                if dependency_cert_path.is_file():
                    _expect(dependency_cert_ref.get("sha256") == sha256(dependency_cert_path), problems, "R4 dependency proof certificate sha256 mismatch")
                    dependency_cert, dependency_cert_error = strict_json(dependency_cert_path)
                    if dependency_cert_error or dependency_cert is None:
                        problems.append(dependency_cert_error or "R4 dependency proof certificate unreadable")
                    else:
                        _expect(dependency_cert_ref.get("certificate_hash") == dependency_cert.get("certificate_hash"), problems, "R4 dependency certificate hash mismatch")
                        dependency_atoms = [atom for atom in dependency_cert.get("atoms", []) if isinstance(atom, dict) and atom.get("name") == "ymd2ord_epoch_day"]
                        _expect(len(dependency_atoms) == 1, problems, "R4 dependency certificate must contain ymd2ord_epoch_day exactly once")
                        if len(dependency_atoms) == 1:
                            dependency_atom = dependency_atoms[0]
                            _expect(dependency_cert_ref.get("atom_proof_hash") == dependency_atom.get("proof_hash"), problems, "R4 dependency atom proof hash mismatch")
                            _expect(dependency_cert_ref.get("atom_status") == dependency_atom.get("status") == "verified", problems, "R4 dependency atom is not verified")
                            _expect(dependency_cert_ref.get("atom_z3_check_result") == dependency_atom.get("z3_check_result") == "unsat", problems, "R4 dependency solver result is not unsat")
                else:
                    problems.append("R4 dependency proof certificate artifact missing")
            connection_boundary = connection.get("boundary", "")
            _expect("does not by itself prove adjacency" in connection_boundary, problems, "R4 evidence connection boundary does not separate ordinal evidence from adjacency")
        boundary_text = verification.get("boundary", "")
        for phrase in (
            "symbolic solver verification",
            "Finite input observations and hash equality are not the formalization basis",
            "does not establish host datetime equivalence",
            "production acceptance",
        ):
            _expect(phrase in boundary_text, problems, f"verification boundary missing required phrase: {phrase}")

    non_goals = candidate.get("non_goals")
    _expect(isinstance(non_goals, list) and "applying the R7 requirements row-state transition to formalized" in non_goals, problems, "non-goals do not exclude row-state application")
    return problems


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
    with tempfile.TemporaryDirectory(prefix="ymd2ord-r7-cert-") as tmp:
        work = Path(tmp)
        for source in (CONTRACT_PATH, DEPENDENCY_PATH, CERT_PATH):
            shutil.copyfile(root / source, work / source.name)
        proc = subprocess.run(
            [binary, "verify-cert", CERT_PATH.name, CONTRACT_PATH.name],
            cwd=work,
            text=True,
            capture_output=True,
            timeout=60,
            check=False,
        )
    output = proc.stdout + proc.stderr
    if proc.returncode != 0:
        return False, "verify-cert exited nonzero"
    if "All verified: true" not in output or "1 proven" not in output:
        return False, "verify-cert output does not report one proven atom"
    return True, "verify-cert rechecked the pinned certificate against the pinned sources"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Validate the unapplied ymd2ord R7 formalization candidate: digest bindings, "
            "exact clause linkage, live-row non-application, and optional proof-certificate recheck."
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
