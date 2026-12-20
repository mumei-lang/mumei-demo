"""Validation-chain support contracts for copied-lane formalization gates.

This module is intentionally narrow: it validates machine-readable support for
an accept-transition formalization gate. It does not redesign ingestion, it
never executes producer text, and it never treats a syntactic linked-clauses
list as evidence by itself.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path, PurePosixPath

SUPPORT_SCHEMA = "mumei-demo.formalization-support/v0"
HEX64 = re.compile(r"^[0-9a-f]{64}$")
PRODUCER_SELF_CERTIFICATION = re.compile(
    r"\b(approved|production[- ]ready|sign[- ]?off|lgtm|correctness verified|"
    r"independently verified|independent verification|trusted evidence|"
    r"freshness guaranteed|policy accepted)\b",
    re.IGNORECASE,
)

SUPPORT_KEYS = {
    "schema",
    "lane",
    "requirement_id",
    "traceability_requirement_id",
    "application_state",
    "candidate_artifact",
    "proposed_linked_clauses",
    "contract_artifacts",
    "validation_artifact",
    "proof_certificate",
    "consumer_recheck",
    "boundary",
}
REF_KEYS = {"path", "sha256"}
CONTRACT_KEYS = {"path", "sha256", "role"}
VALIDATION_REF_KEYS = {"path", "sha256", "schema", "requirement_id", "required_validation_rollup", "scope"}
SCOPE_KEYS = {"kind", "live_traceability_used", "included_requirement_ids"}
CONSUMER_RECHECK_KEYS = {"method", "read_only", "producer_text_executed", "certificates"}
CERTIFICATE_REF_KEYS = {"path", "sha256", "role", "contract_path", "contract_sha256"}
CLAUSE_KEYS = {"atom", "clause_text", "clause_type", "role"}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def strict_loads(text: str):
    def no_duplicates(pairs):
        out = {}
        for key, value in pairs:
            if key in out:
                raise ValueError(f"duplicate key {key!r}")
            out[key] = value
        return out

    return json.loads(text, object_pairs_hook=no_duplicates)


def strict_load_file(path: Path):
    try:
        return strict_loads(path.read_text(encoding="utf-8")), None
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        return None, f"{type(exc).__name__}: {exc}"


def _expect(condition: bool, problems: list[str], message: str) -> None:
    if not condition:
        problems.append(message)


def _exact_keys(value: object, expected: set[str], label: str, problems: list[str]) -> bool:
    if not isinstance(value, dict):
        problems.append(f"{label} malformed")
        return False
    exact = set(value) == expected
    _expect(exact, problems, f"{label} keys differ from the closed v0 layout")
    return exact


def _hex(value: object) -> bool:
    return isinstance(value, str) and bool(HEX64.fullmatch(value))


def _lane_relative_path(value: object, lane: str) -> bool:
    if not isinstance(value, str) or not value:
        return False
    path = PurePosixPath(value)
    prefix = PurePosixPath("scenarios") / lane
    return not path.is_absolute() and ".." not in path.parts and (path == prefix or prefix in path.parents)


def _reference_path_in_scope(value: object, lane: str) -> bool:
    return _lane_relative_path(value, lane)


def _path_has_symlink_component(root: Path, relative_path: str) -> bool:
    current = root
    for part in PurePosixPath(relative_path).parts:
        current = current / part
        if current.is_symlink():
            return True
    return False


def _validate_ref_file(root: Path, lane: str, ref: object, label: str, problems: list[str], *, parse_json: bool = True) -> tuple[Path | None, dict | None]:
    if not _exact_keys(ref, REF_KEYS, label, problems):
        return None, None
    path_value = ref.get("path")
    digest = ref.get("sha256")
    _expect(_reference_path_in_scope(path_value, lane), problems, f"{label} path escapes the declared lane scope")
    _expect(_hex(digest), problems, f"{label} sha256 malformed")
    if not isinstance(path_value, str) or not _hex(digest):
        return None, None
    path = root / path_value
    _expect(not _path_has_symlink_component(root, path_value), problems, f"{label} path uses a symlink component — lane-scope escape fails closed")
    if not path.is_file():
        problems.append(f"{label} artifact missing")
        return path, None
    actual = sha256_bytes(path.read_bytes())
    _expect(actual == digest, problems, f"{label} digest mismatch")
    if not parse_json:
        return path, None
    doc, error = strict_load_file(path)
    if error or doc is None:
        problems.append(f"{label} artifact unreadable or malformed")
        return path, None
    return path, doc


def _provenance_inputs(doc: dict) -> dict:
    provenance = doc.get("validation_provenance")
    if not isinstance(provenance, dict):
        return {}
    inputs = provenance.get("inputs")
    return inputs if isinstance(inputs, dict) else {}


def _scan_producer_self_certification(node: object, path: str, problems: list[str]) -> None:
    if isinstance(node, str) and PRODUCER_SELF_CERTIFICATION.search(node):
        problems.append(f"producer self-certification language at {path} — support requires independently recheckable artifact bindings, not trust text")
    elif isinstance(node, dict):
        for key, value in node.items():
            _scan_producer_self_certification(value, f"{path}.{key}", problems)
    elif isinstance(node, list):
        for index, value in enumerate(node):
            _scan_producer_self_certification(value, f"{path}[{index}]", problems)


def _canonical_clause(clause: dict) -> str:
    return json.dumps(clause, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _validate_clauses(support: dict, trace_doc: dict, lane: str, row: str, problems: list[str]) -> set[str]:
    clauses = support.get("proposed_linked_clauses")
    _expect(isinstance(clauses, list) and bool(clauses), problems, "proposed linked clauses missing or empty")
    atoms: set[str] = set()
    if not isinstance(clauses, list):
        return atoms
    seen = set()
    for index, clause in enumerate(clauses):
        if not _exact_keys(clause, CLAUSE_KEYS, f"proposed linked clause {index}", problems):
            continue
        atom = clause.get("atom")
        text = clause.get("clause_text")
        clause_type = clause.get("clause_type")
        role = clause.get("role")
        _expect(isinstance(atom, str) and bool(atom), problems, f"proposed linked clause {index} atom missing")
        _expect(isinstance(text, str) and bool(text.strip()), problems, f"proposed linked clause {index} clause text missing")
        _expect(clause_type in {"requires", "ensures"}, problems, f"proposed linked clause {index} clause type outside requires/ensures")
        _expect(isinstance(role, str) and bool(role), problems, f"proposed linked clause {index} role missing")
        if isinstance(atom, str):
            atoms.add(atom)
        canonical = _canonical_clause(clause)
        _expect(canonical not in seen, problems, f"duplicate proposed linked clause {index}")
        seen.add(canonical)

    req_id = f"REQ-{row}"
    rows = trace_doc.get("requirements") if isinstance(trace_doc, dict) else None
    matches = [item for item in rows or [] if isinstance(item, dict) and item.get("requirement_id") == req_id]
    _expect(len(matches) == 1, problems, f"traceability row {req_id} absent or ambiguous")
    if len(matches) == 1:
        _expect(matches[0].get("linked_clauses") == clauses, problems, "traceability linked clauses do not exactly match the digest-bound support contract")
    return atoms


def _mm_atom_names(path: Path) -> set[str]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return set()
    return set(re.findall(r"(?m)^atom\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(", text))


def _normalized_ws(text: str) -> str:
    return " ".join(text.split())


def _compact_ws(text: str) -> str:
    return "".join(text.split())


def _mm_atom_span(text: str, atom: str) -> str | None:
    match = re.search(rf"(?m)^atom\s+{re.escape(atom)}\b", text)
    if match is None:
        return None
    following = re.search(r"(?m)^atom\s+\w+\b", text[match.end():])
    end = match.end() + following.start() if following else len(text)
    return text[match.start():end]


def _mm_atom_clauses(path: Path, atom: str) -> dict[str, str | None]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return {"requires": None, "ensures": None}
    span = _mm_atom_span(text, atom)
    if span is None:
        return {"requires": None, "ensures": None}
    clauses: dict[str, str | None] = {}
    for kind in ("requires", "ensures"):
        match = re.search(rf"{kind}:\s*(.*?);", span, re.DOTALL)
        clauses[kind] = _normalized_ws(match.group(1)) if match else None
    return clauses


def validate_support_contract(support: object, *, root: Path, lane: str, row: str, trace_doc: dict) -> list[str]:
    """Validate a versioned formalization-support contract fail-closed.

    The validator checks exact digest/content correspondence. It does not run
    producer-supplied commands and does not promote verifier output, finite
    observation, or digest equality alone into formalization evidence.
    """
    problems: list[str] = []
    if not _exact_keys(support, SUPPORT_KEYS, "formalization support contract", problems):
        return problems
    assert isinstance(support, dict)
    _scan_producer_self_certification(support, "formalization", problems)
    _expect(support.get("schema") == SUPPORT_SCHEMA, problems, "formalization support schema mismatch")
    _expect(support.get("lane") == lane, problems, "formalization support lane mismatch")
    _expect(support.get("requirement_id") == row, problems, "formalization support row mismatch")
    _expect(support.get("traceability_requirement_id") == f"REQ-{row}", problems, "formalization support traceability row mismatch")
    _expect(support.get("application_state") == "unapplied", problems, "formalization support must declare the unapplied state for an open-row transition")

    clause_atoms = _validate_clauses(support, trace_doc, lane, row, problems)

    _candidate_path, candidate = _validate_ref_file(root, lane, support.get("candidate_artifact"), "candidate artifact", problems)
    contract_artifacts = support.get("contract_artifacts")
    _expect(isinstance(contract_artifacts, list) and bool(contract_artifacts), problems, "contract artifact set missing or empty")
    contract_refs = []
    if isinstance(contract_artifacts, list):
        seen_paths = set()
        for index, artifact in enumerate(contract_artifacts):
            label = f"contract artifact {index}"
            if not _exact_keys(artifact, CONTRACT_KEYS, label, problems):
                continue
            role = artifact.get("role")
            _expect(isinstance(role, str) and bool(role), problems, f"{label} role missing")
            path_value = artifact.get("path")
            _expect(isinstance(path_value, str) and path_value.endswith(".mm"), problems, f"{label} is not a .mm artifact")
            path, _doc = _validate_ref_file(root, lane, {k: artifact.get(k) for k in REF_KEYS}, label, problems, parse_json=False)
            if path is not None:
                contract_refs.append((artifact, path))
                if path_value in seen_paths:
                    problems.append(f"{label} duplicates another contract artifact path")
                seen_paths.add(path_value)

    contract_atom_paths: dict[str, list[Path]] = {}
    for _ref, contract_path in contract_refs:
        for contract_atom in _mm_atom_names(contract_path):
            contract_atom_paths.setdefault(contract_atom, []).append(contract_path)
    for clause_atom in sorted(clause_atoms):
        present = clause_atom in contract_atom_paths
        _expect(present, problems, f"linked clause atom {clause_atom!r} is absent from the digest-bound contract artifact set")
        if present:
            _expect(len(contract_atom_paths[clause_atom]) == 1, problems, f"linked clause atom {clause_atom!r} is ambiguous across the digest-bound contract artifact set")
    clauses = support.get("proposed_linked_clauses")
    if isinstance(clauses, list):
        for index, clause in enumerate(clauses):
            if not isinstance(clause, dict):
                continue
            atom = clause.get("atom")
            clause_type = clause.get("clause_type")
            if not isinstance(atom, str) or clause_type not in {"requires", "ensures"} or len(contract_atom_paths.get(atom, [])) != 1:
                continue
            artifact_clauses = _mm_atom_clauses(contract_atom_paths[atom][0], atom)
            actual = artifact_clauses.get(clause_type)
            expected = clause.get("clause_text")
            _expect(
                isinstance(expected, str) and actual is not None and _normalized_ws(expected) == actual,
                problems,
                f"proposed linked clause {index} text does not match the digest-bound contract artifact clause",
            )

    if isinstance(candidate, dict):
        candidate_schema = candidate.get("schema")
        _expect(
            isinstance(candidate_schema, str) and candidate_schema.startswith("mumei-demo.") and "formalization-candidate/v" in candidate_schema,
            problems,
            "candidate schema is not a versioned mumei-demo formalization-candidate schema",
        )
        _expect(candidate.get("state") == "candidate_unapplied", problems, "candidate artifact does not declare candidate_unapplied state")
        _expect(candidate.get("lane") == lane, problems, "candidate lane identity mismatch")
        _expect(candidate.get("requirement_id") == row, problems, "candidate row identity mismatch")
        _expect(candidate.get("traceability_requirement_id") == f"REQ-{row}", problems, "candidate traceability identity mismatch")
        proposed = candidate.get("proposed_traceability_row")
        _expect(isinstance(proposed, dict), problems, "candidate proposed traceability row malformed")
        if isinstance(proposed, dict):
            _expect(proposed.get("linked_clauses") == support.get("proposed_linked_clauses"), problems, "support clauses differ from candidate proposed clauses")
        formal = candidate.get("formal_artifacts")
        _expect(isinstance(formal, dict), problems, "candidate formal artifacts malformed")
        if isinstance(formal, dict):
            candidate_contract_refs = {
                (value.get("path"), value.get("sha256"))
                for key, value in formal.items()
                if isinstance(value, dict) and "contract" in key and "proof_certificate" not in key
            }
            for artifact, _path in contract_refs:
                _expect((artifact.get("path"), artifact.get("sha256")) in candidate_contract_refs, problems, f"contract artifact {artifact.get('path')} is not digest-bound in the candidate")

    validation_ref = support.get("validation_artifact")
    validation_doc = None
    if _exact_keys(validation_ref, VALIDATION_REF_KEYS, "validation artifact reference", problems):
        assert isinstance(validation_ref, dict)
        scope = validation_ref.get("scope")
        _exact_keys(scope, SCOPE_KEYS, "validation artifact scope", problems)
        _validation_path, validation_doc = _validate_ref_file(
            root,
            lane,
            {"path": validation_ref.get("path"), "sha256": validation_ref.get("sha256")},
            "validation artifact",
            problems,
        )
        _expect(_hex(validation_ref.get("sha256")), problems, "validation artifact sha256 malformed")

    if isinstance(validation_doc, dict):
        assert isinstance(validation_ref, dict)
        _expect(validation_ref.get("schema") == "mumei-agent.spec-validation/v1", problems, "validation artifact schema is not the supported spec-validation/v1 schema")
        _expect(validation_ref.get("requirement_id") == f"REQ-{row}", problems, "validation artifact reference row identity mismatch")
        _expect(validation_doc.get("schema") == validation_ref.get("schema"), problems, "validation artifact schema mismatch")
        requirements = validation_doc.get("requirements")
        _expect(isinstance(requirements, list) and len(requirements) == 1, problems, "validation artifact scope violation: requirements evidence is not isolated to exactly one row")
        matches = [item for item in requirements or [] if isinstance(item, dict) and item.get("requirement_id") == f"REQ-{row}"]
        _expect(len(matches) == 1, problems, "validation artifact does not contain exactly one target requirement row")
        summary = validation_doc.get("requirements_summary")
        if isinstance(requirements, list):
            valid_count = sum(1 for item in requirements if isinstance(item, dict) and item.get("validation_rollup") == "valid")
            _expect(
                isinstance(summary, dict) and summary.get("total") == len(requirements) and summary.get("valid") == valid_count,
                problems,
                "validation artifact requirements summary is inconsistent with scoped rows",
            )
        if len(matches) == 1:
            target = matches[0]
            _expect(target.get("validation_rollup") == validation_ref.get("required_validation_rollup"), problems, "validation artifact roll-up mismatch")
            _expect(target.get("validation_rollup") == "valid", problems, "validation artifact roll-up is not valid")
            _expect(target.get("traceability_status") == "formalized", problems, "validation artifact does not validate the target as formalized")
            _expect(target.get("approval_state") == "unreviewed", problems, "validation artifact approval state is not honestly unreviewed")
            _expect(set(target.get("linked_atoms") or []) == clause_atoms, problems, "validation artifact linked atoms do not exactly cover the support clause atoms")
        atoms = validation_doc.get("atoms")
        _expect(isinstance(atoms, list), problems, "validation artifact atom evidence missing")
        if isinstance(atoms, list):
            for clause_atom in sorted(clause_atoms):
                atom_matches = [item for item in atoms if isinstance(item, dict) and item.get("atom") == clause_atom]
                _expect(len(atom_matches) == 1, problems, f"validation artifact atom {clause_atom!r} absent or ambiguous")
                if len(atom_matches) == 1:
                    atom_doc = atom_matches[0]
                    _expect(atom_doc.get("status") == "valid", problems, f"validation artifact atom {clause_atom!r} is not valid")
                    traceability = atom_doc.get("traceability")
                    _expect(isinstance(traceability, dict) and traceability.get("status") == "linked", problems, f"validation artifact atom {clause_atom!r} is not linked")
                    if isinstance(traceability, dict):
                        _expect(traceability.get("requirement_ids") == [f"REQ-{row}"], problems, f"validation artifact atom {clause_atom!r} requirement linkage mismatch")
                    checks = atom_doc.get("checks")
                    _expect(isinstance(checks, dict) and bool(checks), problems, f"validation artifact atom {clause_atom!r} check evidence missing")
                    if isinstance(checks, dict):
                        for check_name, check in checks.items():
                            _expect(isinstance(check, dict) and check.get("status") == "valid", problems, f"validation artifact atom {clause_atom!r} check {check_name} is not valid")
                            if isinstance(check, dict):
                                _expect(check.get("findings") == [], problems, f"validation artifact atom {clause_atom!r} check {check_name} carries findings despite valid status")
        inputs = _provenance_inputs(validation_doc)
        spec_ref = inputs.get("spec")
        _expect(isinstance(spec_ref, dict), problems, "validation artifact provenance lacks a digest-bound spec input")
        if isinstance(spec_ref, dict):
            _expect(
                any(spec_ref.get("path") == artifact.get("path") and spec_ref.get("sha256") == artifact.get("sha256") for artifact, _path in contract_refs),
                problems,
                "validation artifact spec input is not one of the digest-bound contract artifacts",
            )
            spec_source = validation_doc.get("spec_source")
            _expect(isinstance(spec_source, dict), problems, "validation artifact spec_source malformed")
            if isinstance(spec_source, dict):
                _expect(spec_source.get("path") == spec_ref.get("path"), problems, "validation artifact spec_source/spec input mismatch")
        trace_scope = inputs.get("traceability_scope")
        declared_scope = validation_ref.get("scope") if isinstance(validation_ref, dict) else {}
        _expect(isinstance(trace_scope, dict), problems, "validation artifact provenance lacks an explicit traceability scope")
        if isinstance(trace_scope, dict) and isinstance(declared_scope, dict):
            for key in SCOPE_KEYS:
                if key in trace_scope or key in declared_scope:
                    _expect(trace_scope.get(key) == declared_scope.get(key), problems, f"validation artifact scope mismatch: {key}")
            _expect(trace_scope.get("included_requirement_ids") == [f"REQ-{row}"], problems, "validation artifact scope does not isolate exactly the target row")
            _expect(trace_scope.get("live_traceability_used") is False, problems, "validation artifact scope violation: live traceability was used")

    proof = support.get("proof_certificate")
    proof_required = False
    proof_doc = None
    if not isinstance(proof, dict):
        problems.append("proof certificate reference malformed")
    elif proof.get("required") is True:
        proof_required = True
        _expect(set(proof) == REF_KEYS | {"required"}, problems, "proof certificate reference keys differ from the closed v0 layout")
        _proof_path, proof_doc = _validate_ref_file(root, lane, {"path": proof.get("path"), "sha256": proof.get("sha256")}, "proof certificate", problems)
    elif proof.get("required") is False:
        problems.append("proof certificate unavailable — valid formalization requires an exact pinned certificate; use honest absence for an unformalized accept instead")
    else:
        problems.append("proof certificate reference must declare required true with exact path and sha256")

    if proof_required and isinstance(proof_doc, dict):
        _expect(proof_doc.get("all_verified") is True, problems, "proof certificate does not record all_verified true")
        cert_atoms = {
            atom.get("name"): atom
            for atom in proof_doc.get("atoms") or []
            if isinstance(atom, dict)
        }
        clauses = support.get("proposed_linked_clauses")
        clauses_by_key = {
            (clause.get("atom"), clause.get("clause_type")): clause
            for clause in clauses or []
            if isinstance(clause, dict)
        } if isinstance(clauses, list) else {}
        for clause_atom in sorted(clause_atoms):
            atom = cert_atoms.get(clause_atom)
            _expect(isinstance(atom, dict), problems, f"proof certificate lacks linked atom {clause_atom!r}")
            if isinstance(atom, dict):
                _expect(atom.get("status") == "verified", problems, f"proof certificate atom {clause_atom!r} is not verified")
                for clause_type in ("requires", "ensures"):
                    clause = clauses_by_key.get((clause_atom, clause_type))
                    if clause is None:
                        continue
                    cert_clause = atom.get(clause_type)
                    _expect(
                        isinstance(cert_clause, str) and isinstance(clause.get("clause_text"), str) and _compact_ws(cert_clause) == _compact_ws(clause["clause_text"]),
                        problems,
                        f"proof certificate atom {clause_atom!r} {clause_type} does not match the digest-bound proposed clause",
                    )
        if isinstance(validation_doc, dict):
            inputs = _provenance_inputs(validation_doc)
            matching_input = False
            for value in inputs.values():
                if isinstance(value, dict) and proof is not None and value.get("path") == proof.get("path") and value.get("sha256") == proof.get("sha256"):
                    matching_input = True
            _expect(matching_input, problems, "validation artifact provenance does not pin the declared proof certificate")
    consumer = support.get("consumer_recheck")
    consumer_cert_refs = []
    consumer_cert_docs = []
    if _exact_keys(consumer, CONSUMER_RECHECK_KEYS, "consumer recheck", problems):
        assert isinstance(consumer, dict)
        _expect(consumer.get("method") == "mumei_verify_cert", problems, "consumer recheck method is not the exact certificate-recheck method")
        _expect(consumer.get("read_only") is True, problems, "consumer recheck must declare read_only true")
        _expect(consumer.get("producer_text_executed") is False, problems, "consumer recheck must declare producer_text_executed false")
        certificates = consumer.get("certificates")
        _expect(isinstance(certificates, list), problems, "consumer recheck certificate set malformed")
        if isinstance(certificates, list):
            seen = set()
            for index, certificate in enumerate(certificates):
                label = f"consumer recheck certificate {index}"
                if not _exact_keys(certificate, CERTIFICATE_REF_KEYS, label, problems):
                    continue
                _expect(isinstance(certificate.get("role"), str) and bool(certificate["role"]), problems, f"{label} role missing")
                contract_pair = {"path": certificate.get("contract_path"), "sha256": certificate.get("contract_sha256")}
                _validate_ref_file(root, lane, contract_pair, f"{label} contract", problems, parse_json=False)
                _expect(
                    any(contract_pair.get("path") == artifact.get("path") and contract_pair.get("sha256") == artifact.get("sha256") for artifact, _path in contract_refs),
                    problems,
                    f"{label} contract is not one of the digest-bound contract artifacts",
                )
                path, doc = _validate_ref_file(root, lane, {"path": certificate.get("path"), "sha256": certificate.get("sha256")}, label, problems)
                key = (certificate.get("path"), certificate.get("sha256"))
                _expect(key not in seen, problems, f"{label} duplicates another certificate reference")
                seen.add(key)
                if path is not None:
                    consumer_cert_refs.append(certificate)
                    consumer_cert_docs.append((certificate, doc))

    candidate_certificate_refs = set()
    if isinstance(candidate, dict):
        formal = candidate.get("formal_artifacts")
        if isinstance(formal, dict):
            for key, value in formal.items():
                if "proof_certificate" in key and isinstance(value, dict):
                    candidate_certificate_refs.add((value.get("path"), value.get("sha256")))
    consumer_certificate_keys = {(ref.get("path"), ref.get("sha256")) for ref in consumer_cert_refs}
    if isinstance(candidate, dict):
        _expect(consumer_certificate_keys == candidate_certificate_refs, problems, "consumer recheck certificate set does not exactly match the candidate certificate artifacts")
    for certificate, doc in consumer_cert_docs:
        if isinstance(doc, dict):
            _expect(doc.get("all_verified") is True, problems, f"consumer recheck certificate {certificate.get('path')} does not record all_verified true")
            atoms = doc.get("atoms")
            _expect(isinstance(atoms, list) and bool(atoms), problems, f"consumer recheck certificate {certificate.get('path')} atom evidence missing")
            if isinstance(atoms, list):
                for atom in atoms:
                    if isinstance(atom, dict):
                        _expect(atom.get("status") == "verified", problems, f"consumer recheck certificate {certificate.get('path')} atom {atom.get('name')!r} is not verified")
        else:
            problems.append(f"consumer recheck certificate {certificate.get('path')} artifact unreadable or malformed")
    if proof_required and isinstance(proof, dict):
        _expect((proof.get("path"), proof.get("sha256")) in consumer_certificate_keys, problems, "consumer recheck does not include the declared proof certificate")
    if isinstance(validation_doc, dict):
        inputs = _provenance_inputs(validation_doc)
        for certificate in consumer_cert_refs:
            matching_input = any(
                isinstance(value, dict) and value.get("path") == certificate.get("path") and value.get("sha256") == certificate.get("sha256")
                for value in inputs.values()
            )
            _expect(matching_input, problems, f"validation artifact provenance does not pin consumer certificate {certificate.get('path')}")

    boundary = support.get("boundary")
    _expect(isinstance(boundary, str), problems, "formalization support boundary missing")
    if isinstance(boundary, str):
        for phrase in ("not approval", "production acceptance", "host equivalence", "business adequacy", "semantic-equivalence"):
            _expect(phrase in boundary, problems, f"formalization support boundary missing required phrase: {phrase}")

    return problems


def support_evidence_reference(support: dict | None) -> dict | None:
    """Return a bounded machine-readable reference to validated support.

    The full support object is producer-controlled free text and remains in
    the digest-bound packet. Application/rehearsal outputs therefore pin its
    canonical JSON digest instead of echoing unbounded clause or boundary
    text into a new output surface.
    """
    if support is None:
        return None
    canonical = json.dumps(support, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return {
        "schema": support.get("schema"),
        "lane": support.get("lane"),
        "requirement_id": support.get("requirement_id"),
        "traceability_requirement_id": support.get("traceability_requirement_id"),
        "sha256": hashlib.sha256(canonical).hexdigest(),
        "canonicalization": "json sort_keys=true separators=(comma,colon) ensure_ascii=false utf-8",
    }


def recheck_support_certificates(support: dict, *, root: Path, mumei_bin: str) -> list[str]:
    """Read-only consumer recheck of digest-bound certificates against their declared contracts.

    The complete declared contract/certificate set is copied into one flat
    throwaway directory because certificate recheck may need sibling import
    artifacts for dependency resolution. Verifier writes never contaminate the
    lane, and producer text is never executed; the only executed input is the
    local Mumei verifier binary.
    """
    import shutil
    import subprocess
    import tempfile

    problems = []
    consumer = support.get("consumer_recheck") if isinstance(support.get("consumer_recheck"), dict) else {}
    certificates = consumer.get("certificates") if isinstance(consumer.get("certificates"), list) else []
    sources = []
    for certificate in certificates:
        sources.extend([str(certificate.get("path")), str(certificate.get("contract_path"))])
    by_name: dict[str, str] = {}
    for source in sources:
        name = PurePosixPath(source).name
        if by_name.get(name, source) != source:
            problems.append("consumer recheck artifact basenames are ambiguous in the flat recheck directory")
    if problems:
        return problems
    try:
        with tempfile.TemporaryDirectory(prefix="formalization-cert-recheck-") as tmp:
            work = Path(tmp)
            for source in sorted(set(sources)):
                shutil.copyfile(root / source, work / PurePosixPath(source).name)
            for index, certificate in enumerate(certificates):
                label = f"consumer recheck certificate {index}"
                cert_name = PurePosixPath(str(certificate.get("path"))).name
                contract_name = PurePosixPath(str(certificate.get("contract_path"))).name
                try:
                    proc = subprocess.run(
                        [mumei_bin, "verify-cert", cert_name, contract_name],
                        cwd=work,
                        text=True,
                        capture_output=True,
                        timeout=60,
                        check=False,
                    )
                except (OSError, subprocess.TimeoutExpired) as exc:
                    problems.append(f"{label} verify-cert could not run: {type(exc).__name__}")
                    continue
                output = proc.stdout + "\n" + proc.stderr
                if proc.returncode != 0:
                    problems.append(f"{label} verify-cert exited nonzero — consumer recheck failed")
                elif re.search(r"(?m)^All verified: true$", output) is None:
                    problems.append(f"{label} verify-cert output does not report all verified")
    except (OSError, ValueError) as exc:
        problems.append(f"consumer recheck setup failed: {type(exc).__name__}")
    return problems


def assess_packet_formalization(packet_bytes: bytes, *, root: Path, lane: str, row: str, trace_path: Path) -> dict:
    """Classify formalization support for an accept decision.

    Returns ``valid`` only for an exactly validating support contract,
    ``absent`` when support is honestly absent, and ``invalid`` for malformed,
    unavailable, stale, or contradictory evidence. Absence permits an
    unformalized accept; invalid evidence fails closed.
    """
    packet = strict_loads(packet_bytes.decode("utf-8"))
    formalization = packet.get("formalization")
    if not isinstance(formalization, dict):
        return {"status": "invalid", "problems": ["packet formalization section missing or malformed"]}
    state = formalization.get("state")
    if state not in ("absent", "agent_proposed_unendorsed"):
        return {"status": "invalid", "problems": [f"unexpected packet formalization state {state!r}"]}
    support = formalization.get("validation_chain_support")
    if state == "absent":
        if support is not None:
            return {"status": "invalid", "problems": ["packet declares absent formalization but carries validation-chain support"]}
        return {"status": "absent", "problems": []}
    if support is None:
        return {"status": "absent", "problems": []}
    trace_doc, error = strict_load_file(trace_path)
    if error or trace_doc is None:
        return {"status": "invalid", "problems": [f"traceability evidence unreadable: {error}"]}
    problems = validate_support_contract(support, root=root, lane=lane, row=row, trace_doc=trace_doc)
    if problems:
        return {"status": "invalid", "problems": problems, "support": support}
    return {"status": "valid", "problems": [], "support": support}


def declared_validation_spec(packet: dict, *, root: Path, lane: str) -> tuple[str | None, list[str]]:
    """Resolve the exact .mm artifact declared by the packet's validation evidence.

    The declaration is digest-bound twice: packet reference -> validation
    artifact, and validation provenance -> spec input. It is used only to
    disambiguate lanes containing multiple live `.mm` files.
    """
    problems: list[str] = []
    refs = packet.get("digest_bound_references")
    if not isinstance(refs, list):
        return None, ["packet carries no digest-bound reference list — multiple-.mm validation is ambiguous"]
    matches = [ref for ref in refs if isinstance(ref, dict) and ref.get("label") == "validation_evidence"]
    if len(matches) != 1:
        return None, ["packet validation evidence reference absent or ambiguous — multiple-.mm validation is ambiguous"]
    ref = matches[0]
    if set(ref) != {"label", "path", "present", "sha256"} or ref.get("present") is not True:
        return None, ["packet validation evidence reference malformed or absent — multiple-.mm validation is ambiguous"]
    path_value = ref.get("path")
    if not _lane_relative_path(path_value, lane) or not _hex(ref.get("sha256")):
        return None, ["packet validation evidence reference escapes lane scope or has malformed digest"]
    artifact_path = root / str(path_value)
    if _path_has_symlink_component(root, str(path_value)):
        return None, ["packet validation evidence path uses a symlink component — lane-scope escape fails closed"]
    if not artifact_path.is_file():
        return None, ["packet validation evidence artifact missing — multiple-.mm validation is ambiguous"]
    if sha256_bytes(artifact_path.read_bytes()) != ref.get("sha256"):
        return None, ["packet validation evidence digest mismatch — stale validation input fails closed"]
    artifact, error = strict_load_file(artifact_path)
    if error or artifact is None or not isinstance(artifact, dict):
        return None, ["packet validation evidence artifact malformed — multiple-.mm validation is ambiguous"]
    if artifact.get("schema") != "mumei-agent.spec-validation/v1":
        return None, ["packet validation evidence schema is not spec-validation/v1 — multiple-.mm validation is ambiguous"]
    inputs = _provenance_inputs(artifact)
    spec = inputs.get("spec")
    spec_source = artifact.get("spec_source")
    if not isinstance(spec, dict) or not _hex(spec.get("sha256")):
        return None, ["validation evidence lacks a digest-bound spec input — multiple-.mm validation is ambiguous"]
    spec_path = spec.get("path")
    if not isinstance(spec_source, dict) or spec_source.get("path") != spec_path:
        return None, ["validation evidence spec_source/spec input mismatch — multiple-.mm validation is ambiguous"]
    prefix = f"scenarios/{lane}/mumei/"
    if not isinstance(spec_path, str) or not spec_path.startswith(prefix) or not spec_path.endswith(".mm") or ".." in PurePosixPath(spec_path).parts:
        return None, ["validation evidence spec input does not declare exactly one lane mumei .mm artifact"]
    spec_file = root / spec_path
    if _path_has_symlink_component(root, spec_path):
        return None, ["declared validation spec path uses a symlink component — lane-scope escape fails closed"]
    if not spec_file.is_file():
        return None, ["declared validation spec artifact missing"]
    if sha256_bytes(spec_file.read_bytes()) != spec.get("sha256"):
        return None, ["declared validation spec digest mismatch — stale validation input fails closed"]
    return spec_path, []


def select_copied_lane_specs(packet: dict, *, root: Path, lane: str, spec_files: list[Path]) -> tuple[list[Path], list[str]]:
    """Select the exact copied-lane specs to revalidate, never first-glob.

    A single live `.mm` is unambiguous. With multiple live `.mm` files, the
    packet must digest-bind validation evidence whose provenance declares one
    exact lane `.mm` input; otherwise the caller must fail closed as ambiguous.
    """
    ordered = sorted(spec_files, key=lambda path: path.name)
    if len(ordered) <= 1:
        return ordered, []
    declared, problems = declared_validation_spec(packet, root=root, lane=lane)
    if problems:
        return [], problems
    name = PurePosixPath(str(declared)).name
    matches = [path for path in ordered if path.name == name]
    if len(matches) != 1:
        return [], ["declared validation spec is absent or ambiguous in the copied lane"]
    return matches, []
