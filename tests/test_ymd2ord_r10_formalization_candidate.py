from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_ymd2ord_r10_formalization_application as application_checker  # noqa: E402
import check_ymd2ord_r10_formalization_candidate as checker  # noqa: E402
import generate_reqlinked_validation as reqlinked  # noqa: E402

FIXTURE = ROOT / "scenarios" / "real_migration_ymd2ord"
CANDIDATE = FIXTURE / "r10_formalization_candidate.json"
CERT = FIXTURE / "r10_candidate" / "bool_boundary.proof.json"
VALIDATION = FIXTURE / "spec_validation_r10_bool_boundary_candidate.json"


def load_candidate() -> dict:
    return json.loads(CANDIDATE.read_text(encoding="utf-8"))


def copy_evidence_root(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    for relative in (
        "scenarios/real_migration_ymd2ord/r10_formalization_candidate.json",
        "scenarios/real_migration_ymd2ord/requirements.json",
        "scenarios/real_migration_ymd2ord/agent_traceability.json",
        "scenarios/real_migration_ymd2ord/r10_candidate/bool_boundary.mm",
        "scenarios/real_migration_ymd2ord/mumei/ymd2ord.mm",
        "scenarios/real_migration_ymd2ord/mumei/ymd2ord.proof.json",
        "scenarios/real_migration_ymd2ord/r10_candidate/bool_boundary.proof.json",
        "scenarios/real_migration_ymd2ord/spec_validation_r10_bool_boundary_candidate.json",
        "scenarios/real_migration_ymd2ord/spec_validation_after_epoch_refinement_reqlinked.json",
        "scenarios/real_migration_ymd2ord/spec_validation_r7_adjacent_reqlinked.json",
        "proofs/human-decision-application/ymd2ord-r10-decided/decision-packet.consumed.json",
        "proofs/human-decision-application/ymd2ord-r10-decided/application.json",
        "proofs/human-decision-application/ymd2ord-r7-formalization/traceability.after.json",
        "proofs/human-decision-application/ymd2ord-r10-formalization/application.json",
        "proofs/human-decision-application/ymd2ord-r10-formalization/requirements.before.json",
        "proofs/human-decision-application/ymd2ord-r10-formalization/requirements.after.json",
        "proofs/human-decision-application/ymd2ord-r10-formalization/traceability.before.json",
        "proofs/human-decision-application/ymd2ord-r10-formalization/traceability.after.json",
    ):
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, target)
    return root


def mutate_json(path: Path, mutation) -> None:
    doc = json.loads(path.read_text(encoding="utf-8"))
    mutation(doc)
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def mutate_candidate(root: Path, mutation) -> None:
    mutate_json(root / checker.CANDIDATE_PATH, mutation)


def mutate_validation(root: Path, mutation) -> None:
    mutate_json(root / checker.VALIDATION_PATH, mutation)


def test_committed_candidate_validates_cleanly() -> None:
    assert checker.validate_candidate(ROOT) == []


def test_cli_reports_passed_certificate_recheck_when_verifier_available() -> None:
    binary = os.environ.get("MUMEI_BIN") or str(ROOT.parent / "mumei" / "target" / "debug" / "mumei")
    if not Path(binary).is_file():
        pytest.skip("mumei binary is not available")
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "check_ymd2ord_r10_formalization_candidate.py"), "--mumei-bin", binary],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    result = json.loads(proc.stdout)
    assert result["status"] == "passed"
    assert result["certificate_recheck"] == "passed"
    assert result["problems"] == []


def test_application_cli_reports_passed_certificate_recheck_when_verifier_available() -> None:
    binary = os.environ.get("MUMEI_BIN") or str(ROOT.parent / "mumei" / "target" / "debug" / "mumei")
    if not Path(binary).is_file():
        pytest.skip("mumei binary is not available")
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "check_ymd2ord_r10_formalization_application.py"), "--mumei-bin", binary],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    result = json.loads(proc.stdout)
    assert result["status"] == "passed"
    assert result["certificate_recheck"] == "passed"
    assert result["problems"] == []


def test_candidate_is_historically_unapplied_and_live_rows_match_disclosed_application() -> None:
    candidate = load_candidate()
    assert candidate["state"] == "candidate_unapplied"
    assert candidate["application_boundary"]["row_status_after_accept"] == "unformalized"
    requirements = json.loads((FIXTURE / "requirements.json").read_text(encoding="utf-8"))
    traceability = json.loads((FIXTURE / "agent_traceability.json").read_text(encoding="utf-8"))
    assert next(row for row in requirements["requirements"] if row["id"] == "R10")["status"] == "formalized"
    trace_row = next(row for row in traceability["requirements"] if row["requirement_id"] == "REQ-R10")
    assert trace_row["status"] == "formalized"
    assert trace_row["linked_clauses"] == candidate["proposed_traceability_row"]["linked_clauses"]
    application = json.loads((ROOT / application_checker.APPLICATION_PATH).read_text(encoding="utf-8"))
    assert application["state"] == "applied"
    assert application["applied_changes"]["linked_clauses_exactly_match_candidate"] is True


def test_committed_application_validates_cleanly() -> None:
    assert application_checker.validate_application(ROOT) == []


def test_unapplied_candidate_artifacts_stay_outside_live_input_surface() -> None:
    live_specs = {path.name for path in (FIXTURE / "mumei").glob("*.mm")}
    live_certificates = {path.name for path in (FIXTURE / "mumei").glob("*.proof.json")}
    assert "bool_boundary.mm" not in live_specs
    assert "bool_boundary.proof.json" not in live_certificates
    assert (FIXTURE / "r10_candidate" / "bool_boundary.mm").is_file()
    assert CERT.is_file()


def test_evidence_pack_marks_unapplied_candidate_as_non_adoption_evidence() -> None:
    pack = json.loads((FIXTURE / "evidence" / "pack.json").read_text(encoding="utf-8"))
    entries = {artifact["id"]: artifact for artifact in pack["artifacts"]}
    for artifact_id in (
        "spec_validation_r10_bool_boundary_candidate",
        "r10_bool_boundary_contract",
        "r10_formalization_candidate",
        "r10_bool_boundary_proof_certificate",
    ):
        entry = entries[artifact_id]
        assert entry["adoption_evidence"] is False
        assert "/mumei/bool_boundary" not in entry["path"]
        assert "never" in entry["producer_note"].lower()


def test_r10_validation_pack_regeneration_preserves_non_adoption_metadata(tmp_path: Path) -> None:
    pack_path = tmp_path / "pack.json"
    original_id = reqlinked.R10_BOOL_BOUNDARY["after_pack_artifact_id"]
    pack_path.write_text(json.dumps({"artifacts": [{"id": original_id}]}), encoding="utf-8")
    extra = reqlinked.R10_BOOL_BOUNDARY["pack_entry_extra"]
    assert extra["adoption_evidence"] is False

    reqlinked._update_pack(
        pack_path,
        reqlinked.R10_BOOL_BOUNDARY["pack_artifact_id"],
        "scenarios/real_migration_ymd2ord/spec_validation_r10_bool_boundary_candidate.json",
        "0" * 64,
        reqlinked.R10_BOOL_BOUNDARY["pack_metadata_note"],
        after_id=original_id,
        extra_fields=extra,
    )

    regenerated = json.loads(pack_path.read_text(encoding="utf-8"))
    entry = next(item for item in regenerated["artifacts"] if item["id"] == reqlinked.R10_BOOL_BOUNDARY["pack_artifact_id"])
    assert entry["adoption_evidence"] is False
    assert "never adoption" in entry["producer_note"].lower()
    assert "unapplied" in entry["producer_note"].lower()


def test_linked_clauses_exactly_match_contract_source() -> None:
    candidate = load_candidate()
    links = candidate["proposed_traceability_row"]["linked_clauses"]
    by_key = {(link["atom"], link["clause_type"]): link for link in links}
    assert set(by_key) == {
        ("bool_to_i64", "ensures"),
        ("int_like_to_i64", "ensures"),
        ("ymd2ord_int_like_epoch_day", "requires"),
        ("ymd2ord_int_like_epoch_day", "ensures"),
    }
    for atom, clause_type in by_key:
        source = checker.extract_atom_clauses(FIXTURE / "r10_candidate" / "bool_boundary.mm", atom)
        assert by_key[(atom, clause_type)]["clause_text"] == source[clause_type]


def test_bool_conversion_and_converted_domain_clauses_are_explicit() -> None:
    links = load_candidate()["proposed_traceability_row"]["linked_clauses"]
    by_role = {link["role"]: link["clause_text"] for link in links}
    assert by_role["false_true_to_zero_one"] == "result == (if value { 1 } else { 0 })"
    assert "if bool_value { 1 } else { 0 }" in by_role["tagged_int_like_input_conversion"]
    requires = by_role["converted_values_inherit_valid_date_domain"]
    assert "year_is_bool" in requires and ">= 1970" in requires and "<= 9999" in requires
    assert "month_is_bool" in requires and ">= 1" in requires and "<= 12" in requires
    assert "day_is_bool" in requires and "% 400 == 0" in requires
    ensures = by_role["converted_values_applied_to_epoch_day"]
    assert ensures.startswith("result == ordinal.ymd2ord_epoch_day(")
    assert "year_int" in ensures and "month_int" in ensures and "day_int" in ensures


def test_digest_pins_match_packet_application_sources_validation_and_certificates() -> None:
    candidate = load_candidate()
    references = [
        candidate["packet"],
        candidate["application_boundary"],
        candidate["formal_artifacts"]["contract"],
        candidate["formal_artifacts"]["dependency_contract"],
        candidate["formal_artifacts"]["proof_certificate"],
        candidate["formal_artifacts"]["dependency_proof_certificate"],
        candidate["validation_chain"]["artifact"],
    ]
    for reference in references:
        assert reference["sha256"] == checker.sha256(ROOT / reference["path"])
        assert len(reference["sha256"]) == 64
    certificate = json.loads(CERT.read_text(encoding="utf-8"))
    assert candidate["formal_artifacts"]["proof_certificate"]["certificate_hash"] == certificate["certificate_hash"]


def test_certificate_binds_exact_clauses_atoms_and_dependencies() -> None:
    candidate = load_candidate()
    certificate = json.loads(CERT.read_text(encoding="utf-8"))
    assert certificate["all_verified"] is True
    assert [atom["name"] for atom in certificate["atoms"]] == list(checker.ATOMS)
    links = {(link["atom"], link["clause_type"]): link["clause_text"] for link in candidate["proposed_traceability_row"]["linked_clauses"]}
    for atom in certificate["atoms"]:
        assert atom["status"] == "verified"
        assert atom["z3_check_result"] == "unsat"
        for clause_type in ("requires", "ensures"):
            if (atom["name"], clause_type) in links:
                assert checker.compact(atom[clause_type]) == checker.compact(links[(atom["name"], clause_type)])
    wrapper = next(atom for atom in certificate["atoms"] if atom["name"] == "ymd2ord_int_like_epoch_day")
    assert "atom:ordinal::ymd2ord_epoch_day" in wrapper["dependency_hashes"]
    assert candidate["verification"]["atoms"][-1]["proof_hash"] == wrapper["proof_hash"]


def test_validation_artifact_independently_checks_required_clauses() -> None:
    validation = json.loads(VALIDATION.read_text(encoding="utf-8"))
    assert validation["summary"] == {"atoms": 3, "invalid": 0, "not_checkable": 0, "unknown": 0, "valid": 3, "warning": 0}
    assert validation["requirements_summary"] == {"total": 1, "valid": 1}
    assert validation["requirements"][0]["validation_rollup"] == "valid"
    for atom in validation["atoms"]:
        assert atom["status"] == "valid"
        assert set(atom["checks"]) == checker.REQUIRED_CHECKS
        assert all(check["status"] == "valid" for check in atom["checks"].values())
    scope = validation["validation_provenance"]["inputs"]["traceability_scope"]
    assert scope["kind"] == "candidate_scoped_proposed_traceability"
    assert scope["live_traceability_used"] is False
    assert scope["included_requirement_ids"] == ["REQ-R10"]


def test_boundary_interpretation_distinguishes_bool_year_from_nonempty_valid_inputs() -> None:
    interpretation = load_candidate()["boundary_interpretation"]
    assert "0 or 1" in interpretation["bool_year_case"]
    assert "1970" in interpretation["bool_year_case"]
    assert "not treated as a separate vacuous proof artifact" in interpretation["bool_year_case"]
    assert "valid tagged integer inputs exist" in interpretation["valid_int_like_nonempty_case"]
    assert "cannot rest on bool year inputs alone" in interpretation["valid_int_like_nonempty_case"]
    assert "do not prove Python host type dispatch" in interpretation["host_boundary"]


def test_packet_boundary_discloses_immutable_schema_deviation() -> None:
    boundary = load_candidate()["packet"]["linked_clauses_boundary"]
    assert "consumed packet schema has no linked_clauses member" in boundary
    assert "historical bytes are immutable" in boundary
    assert "proposed_traceability_row" in boundary
    assert "separate decision-application PR" in boundary


def test_digest_mutation_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)

    def mutate(doc):
        doc["formal_artifacts"]["contract"]["sha256"] = "0" * 64

    mutate_candidate(root, mutate)
    assert any("boundary contract sha256" in problem for problem in checker.validate_candidate(root))


def test_packet_digest_mutation_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)

    def mutate(doc):
        doc["packet"]["sha256"] = "0" * 64

    mutate_candidate(root, mutate)
    assert any("decision packet sha256" in problem for problem in checker.validate_candidate(root))


def test_application_digest_mutation_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)

    def mutate(doc):
        doc["application_boundary"]["sha256"] = "0" * 64

    mutate_candidate(root, mutate)
    assert any("decision application sha256" in problem for problem in checker.validate_candidate(root))


def test_validation_digest_mutation_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)

    def mutate(doc):
        doc["validation_chain"]["artifact"]["sha256"] = "0" * 64

    mutate_candidate(root, mutate)
    assert any("candidate validation artifact sha256" in problem for problem in checker.validate_candidate(root))


def test_clause_mutation_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)

    def mutate(doc):
        for link in doc["proposed_traceability_row"]["linked_clauses"]:
            if link["role"] == "false_true_to_zero_one":
                link["clause_text"] = link["clause_text"].replace("{ 1 }", "{ 2 }", 1)

    mutate_candidate(root, mutate)
    problems = checker.validate_candidate(root)
    assert any("conversion clause" in problem or "diverges from bool_boundary" in problem or "certificate bool_to_i64" in problem for problem in problems)


def test_missing_validation_artifact_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    (root / checker.VALIDATION_PATH).unlink()
    assert any("candidate validation artifact artifact missing" in problem for problem in checker.validate_candidate(root))


def test_missing_certificate_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    (root / checker.CERT_PATH).unlink()
    assert any("boundary proof certificate artifact missing" in problem for problem in checker.validate_candidate(root))


def test_tampered_certificate_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    certificate_path = root / checker.CERT_PATH

    def mutate(doc):
        doc["atoms"][0]["proof_hash"] = "0" * 64

    mutate_json(certificate_path, mutate)
    problems = checker.validate_candidate(root)
    assert any("proof hash mismatch" in problem or "certificate hash pin mismatch" in problem for problem in problems)


def test_application_rehearsal_gate_evidence_claim_is_required(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    app_path = root / application_checker.APPLICATION_PATH

    def mutate(doc):
        doc["evidence_basis"]["sufficient_basis"] = doc["evidence_basis"]["sufficient_basis"].replace(
            "; the linked-clauses-only ingestion rehearsal gate is not used as formal application evidence", ""
        )

    mutate_json(app_path, mutate)
    problems = application_checker.validate_application(root)
    assert any("rehearsal gate" in problem for problem in problems)


def test_application_recheck_method_must_pin_application_checker(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    app_path = root / application_checker.APPLICATION_PATH

    def mutate(doc):
        doc["validation_chain"]["consumer_recheck"]["method"] = doc["validation_chain"]["consumer_recheck"]["method"].replace(
            "python3 scripts/check_ymd2ord_r10_formalization_application.py validates the closed application evidence shape, exact before/after bytes, atomicity boundary, validation-chain pins, and this recheck method; ", ""
        )

    mutate_json(app_path, mutate)
    problems = application_checker.validate_application(root)
    assert any("consumer recheck method" in problem for problem in problems)


def test_historical_traceability_binding_is_machine_readable() -> None:
    app = json.loads((ROOT / application_checker.APPLICATION_PATH).read_text(encoding="utf-8"))
    binding = app["validation_chain"]["historical_traceability_input_binding"]
    assert binding["path_semantics"] == "logical_input_name"
    assert binding["sha256_semantics"] == "exact_validation_time_input_bytes"
    assert binding["byte_state_resolution"] == "disclosed_formalization_chain_state"
    assert binding["byte_state_path"] == "proofs/human-decision-application/ymd2ord-r7-formalization/traceability.after.json"
    assert binding["byte_state_sha256"] == "98507d7f3dad6064c93e1be32e7c0647bd49de8c43a4b12d246bbc5580899b3d"
    assert len(binding["affected_validation_artifacts"]) == 2
    assert "path-only or live-byte interpretation is invalid" in binding["note"]


def test_missing_historical_traceability_binding_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    app_path = root / application_checker.APPLICATION_PATH

    def mutate(doc):
        del doc["validation_chain"]["historical_traceability_input_binding"]

    mutate_json(app_path, mutate)
    problems = application_checker.validate_application(root)
    assert any("historical traceability input binding missing" in problem or "validation chain keys differ" in problem for problem in problems)


def test_live_byte_interpretation_of_historical_input_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    app_path = root / application_checker.APPLICATION_PATH

    def mutate(doc):
        binding = doc["validation_chain"]["historical_traceability_input_binding"]
        binding["sha256_semantics"] = "current_logical_path_bytes"

    mutate_json(app_path, mutate)
    problems = application_checker.validate_application(root)
    assert any("sha256 semantics" in problem for problem in problems)


def test_historical_byte_state_digest_mismatch_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    app_path = root / application_checker.APPLICATION_PATH

    def mutate(doc):
        doc["validation_chain"]["historical_traceability_input_binding"]["byte_state_sha256"] = "0" * 64

    mutate_json(app_path, mutate)
    problems = application_checker.validate_application(root)
    assert any("byte-state sha256 mismatch" in problem for problem in problems)


def test_historical_byte_state_file_mutation_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    byte_state = root / "proofs/human-decision-application/ymd2ord-r7-formalization/traceability.after.json"
    byte_state.write_bytes(byte_state.read_bytes() + b" ")
    problems = application_checker.validate_application(root)
    assert any("byte-state sha256 mismatch" in problem or "do not continue exactly" in problem for problem in problems)


def test_validation_rollup_nonvalid_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)

    def mutate(doc):
        doc["requirements"][0]["validation_rollup"] = "warning"

    mutate_validation(root, mutate)
    assert any("validation roll-up is not valid" in problem for problem in checker.validate_candidate(root))


def test_validation_atom_check_nonvalid_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)

    def mutate(doc):
        doc["atoms"][0]["checks"]["postcondition_vacuity"]["status"] = "warning"
        doc["atoms"][0]["status"] = "warning"

    mutate_validation(root, mutate)
    problems = checker.validate_candidate(root)
    assert any("postcondition_vacuity is not valid" in problem or "atom bool_to_i64 is not valid" in problem for problem in problems)


def test_validation_check_basis_mutation_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)

    def mutate(doc):
        doc["atoms"][0]["checks"]["postcondition_vacuity"]["basis"] = "deterministic"

    mutate_validation(root, mutate)
    assert any("postcondition_vacuity basis mismatch" in problem for problem in checker.validate_candidate(root))


def test_validation_valid_check_with_findings_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)

    def mutate(doc):
        doc["atoms"][0]["checks"]["clause_informativeness"]["findings"] = ["unexpected finding"]

    mutate_validation(root, mutate)
    assert any("carries findings despite valid status" in problem for problem in checker.validate_candidate(root))


def test_dependency_certificate_metadata_mutation_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)

    def mutate(doc):
        doc["formal_artifacts"]["dependency_proof_certificate"]["verifier_policy_version"] = 0

    mutate_candidate(root, mutate)
    assert any("verifier-policy pin mismatch" in problem for problem in checker.validate_candidate(root))


def test_validation_scope_violation_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)

    def mutate(doc):
        scope = doc["validation_provenance"]["inputs"]["traceability_scope"]
        scope["live_traceability_used"] = True

    mutate_validation(root, mutate)
    assert any("must not use live traceability" in problem for problem in checker.validate_candidate(root))


def test_validation_scope_digest_mismatch_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)

    def mutate(doc):
        scope = doc["validation_provenance"]["inputs"]["traceability_scope"]
        scope["derived_sha256"] = "0" * 64

    mutate_validation(root, mutate)
    assert any("derived input digest mismatch" in problem for problem in checker.validate_candidate(root))


def test_live_row_rollback_mutation_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    trace_path = root / "scenarios/real_migration_ymd2ord/agent_traceability.json"

    def mutate(doc):
        row = next(row for row in doc["requirements"] if row["requirement_id"] == "REQ-R10")
        row["status"] = "unformalized"

    mutate_json(trace_path, mutate)
    problems = checker.validate_candidate(root)
    assert any("live traceability REQ-R10 status must be formalized" in problem for problem in problems)


def test_live_clause_mismatch_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    trace_path = root / "scenarios/real_migration_ymd2ord/agent_traceability.json"

    def mutate(doc):
        row = next(row for row in doc["requirements"] if row["requirement_id"] == "REQ-R10")
        row["linked_clauses"][0]["clause_text"] = row["linked_clauses"][0]["clause_text"].replace("{ 1 }", "{ 2 }", 1)

    mutate_json(trace_path, mutate)
    assert any("exactly match the digest-pinned candidate clauses" in problem for problem in checker.validate_candidate(root))


def test_application_before_digest_mismatch_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    application_path = root / application_checker.APPLICATION_PATH

    def mutate(doc):
        doc["applied_changes"]["requirements"]["before"]["sha256"] = "0" * 64

    mutate_json(application_path, mutate)
    assert any("requirements before bytes sha256" in problem for problem in application_checker.validate_application(root))


def test_application_after_byte_mismatch_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    after_path = root / application_checker.APPLICATION_DIR / "requirements.after.json"
    after_path.write_bytes(after_path.read_bytes().replace(b'"formalized"', b'"unformalized"', 1))
    problems = application_checker.validate_application(root)
    assert any("requirements after bytes" in problem for problem in problems)


def test_application_hidden_live_edit_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    requirements_path = root / "scenarios/real_migration_ymd2ord/requirements.json"

    def mutate(doc):
        row = next(row for row in doc["requirements"] if row["id"] == "R10")
        row["hidden_edit"] = True

    mutate_json(requirements_path, mutate)
    assert any("requirements after bytes do not match the live requirements exactly" in problem for problem in application_checker.validate_application(root))


def test_malformed_application_shape_fails_closed_without_exception(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    (root / application_checker.APPLICATION_PATH).write_text(json.dumps({"schema": application_checker.APPLICATION_SCHEMA}) + "\n", encoding="utf-8")
    problems = application_checker.validate_application(root)
    assert problems
    assert any("top-level keys differ" in problem or "application validation error" in problem for problem in problems)
    assert all(not problem.startswith("Traceback") for problem in problems)


def test_host_boundary_overclaim_mutation_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)

    def mutate(doc):
        doc["boundary_interpretation"]["host_boundary"] = "is_bool proves Python host type dispatch"

    mutate_candidate(root, mutate)
    assert any("host boundary interpretation is incomplete" in problem for problem in checker.validate_candidate(root))


def test_bool_year_boundary_mutation_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)

    def mutate(doc):
        doc["boundary_interpretation"]["bool_year_case"] = "bool year inputs are simply accepted"

    mutate_candidate(root, mutate)
    assert any("bool-year boundary interpretation is incomplete" in problem for problem in checker.validate_candidate(root))


def test_malformed_proposed_row_with_validation_chain_fails_closed_without_system_exit(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)

    def mutate(doc):
        doc["proposed_traceability_row"] = []

    mutate_candidate(root, mutate)
    problems = checker.validate_candidate(root)
    assert problems
    assert any("proposed traceability row missing or malformed" in problem for problem in problems)
    assert all("SystemExit" not in problem for problem in problems)


def test_malformed_candidate_shape_fails_closed_without_exception(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    (root / checker.CANDIDATE_PATH).write_text(json.dumps({"schema": checker.CANDIDATE_SCHEMA, "proposed_traceability_row": []}) + "\n", encoding="utf-8")
    problems = checker.validate_candidate(root)
    assert problems
    assert all(not problem.startswith("Traceback") for problem in problems)
