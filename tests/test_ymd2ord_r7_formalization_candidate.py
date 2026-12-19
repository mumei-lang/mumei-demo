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
import check_ymd2ord_r7_formalization_candidate as checker  # noqa: E402

FIXTURE = ROOT / "scenarios" / "real_migration_ymd2ord"
CANDIDATE = FIXTURE / "r7_formalization_candidate.json"
CERT = FIXTURE / "mumei" / "adjacent_date.proof.json"


def load_candidate() -> dict:
    return json.loads(CANDIDATE.read_text(encoding="utf-8"))


def copy_evidence_root(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    for relative in (
        "scenarios/real_migration_ymd2ord/r7_formalization_candidate.json",
        "scenarios/real_migration_ymd2ord/requirements.json",
        "scenarios/real_migration_ymd2ord/agent_traceability.json",
        "scenarios/real_migration_ymd2ord/mumei/adjacent_date.mm",
        "scenarios/real_migration_ymd2ord/mumei/ymd2ord.mm",
        "scenarios/real_migration_ymd2ord/mumei/ymd2ord.proof.json",
        "scenarios/real_migration_ymd2ord/mumei/adjacent_date.proof.json",
        "scenarios/real_migration_ymd2ord/spec_validation_after_epoch_refinement_reqlinked.json",
        "scenarios/real_migration_ymd2ord/spec_validation_r7_adjacent_reqlinked.json",
        "scenarios/real_migration_ymd2ord/r10_formalization_candidate.json",
        "scenarios/real_migration_ymd2ord/r10_candidate/bool_boundary.mm",
        "scenarios/real_migration_ymd2ord/r10_candidate/bool_boundary.proof.json",
        "scenarios/real_migration_ymd2ord/spec_validation_r10_bool_boundary_candidate.json",
        "proofs/human-decision-application/ymd2ord-r10-decided/decision-packet.consumed.json",
        "proofs/human-decision-application/ymd2ord-r10-decided/application.json",
        "proofs/human-decision-application/ymd2ord-r7-decided/decision-packet.consumed.json",
        "proofs/human-decision-application/ymd2ord-r7-decided/application.json",
        "proofs/human-decision-application/ymd2ord-r7-formalization/application.json",
        "proofs/human-decision-application/ymd2ord-r7-formalization/requirements.before.json",
        "proofs/human-decision-application/ymd2ord-r7-formalization/requirements.after.json",
        "proofs/human-decision-application/ymd2ord-r7-formalization/traceability.before.json",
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


def mutate_candidate(root: Path, mutation) -> None:
    path = root / checker.CANDIDATE_PATH
    doc = json.loads(path.read_text(encoding="utf-8"))
    mutation(doc)
    path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def test_committed_candidate_validates_cleanly() -> None:
    assert checker.validate_candidate(ROOT) == []


def test_cli_reports_passed_certificate_recheck_when_verifier_available() -> None:
    binary = os.environ.get("MUMEI_BIN") or str(ROOT.parent / "mumei" / "target" / "debug" / "mumei")
    if not Path(binary).is_file():
        pytest.skip("mumei binary is not available")
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "check_ymd2ord_r7_formalization_candidate.py"), "--mumei-bin", binary],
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
    assert next(row for row in requirements["requirements"] if row["id"] == "R7")["status"] == "formalized"
    trace_row = next(row for row in traceability["requirements"] if row["requirement_id"] == "REQ-R7")
    assert trace_row["status"] == "formalized"
    assert trace_row["linked_clauses"] == candidate["proposed_traceability_row"]["linked_clauses"]
    application = json.loads((ROOT / checker.FORMALIZATION_APPLICATION_PATH).read_text(encoding="utf-8"))
    assert application["state"] == "applied"
    assert application["applied_changes"]["linked_clauses_exactly_match_candidate"] is True


def test_linked_clauses_exactly_match_contract_source() -> None:
    candidate = load_candidate()
    links = candidate["proposed_traceability_row"]["linked_clauses"]
    assert [link["clause_type"] for link in links] == ["requires", "ensures"]
    assert {link["atom"] for link in links} == {"adjacent_epoch_day"}
    source_requires, source_ensures = checker.extract_contract_clauses(FIXTURE / "mumei" / "adjacent_date.mm")
    assert links[0]["clause_text"] == source_requires
    assert links[1]["clause_text"] == source_ensures == checker.EXPECTED_ENSURES


def test_requires_clause_defines_two_valid_dates_and_calendar_adjacency() -> None:
    clause = load_candidate()["proposed_traceability_row"]["linked_clauses"][0]["clause_text"]
    for variable in ("year_a", "month_a", "day_a", "year_b", "month_b", "day_b"):
        assert variable in clause
    assert "year_a >= 1970" in clause and "year_a <= 9999" in clause
    assert "year_b >= 1970" in clause and "year_b <= 9999" in clause
    assert "day_b == day_a + 1" in clause
    assert "month_b == month_a + 1" in clause
    assert "year_b == year_a + 1" in clause
    assert "year_a % 400 == 0" in clause


def test_digest_pins_match_packet_application_sources_and_certificate() -> None:
    candidate = load_candidate()
    for section, key in (
        (candidate["packet"], None),
        (candidate["application_boundary"], None),
        (candidate["formal_artifacts"]["contract"], None),
        (candidate["formal_artifacts"]["dependency_contract"], None),
        (candidate["formal_artifacts"]["proof_certificate"], None),
    ):
        assert section["sha256"] == checker.sha256(ROOT / section["path"])
        assert len(section["sha256"]) == 64
    certificate = json.loads(CERT.read_text(encoding="utf-8"))
    assert candidate["formal_artifacts"]["proof_certificate"]["certificate_hash"] == certificate["certificate_hash"]


def test_certificate_binds_exact_clauses_proof_and_dependency() -> None:
    candidate = load_candidate()
    certificate = json.loads(CERT.read_text(encoding="utf-8"))
    assert certificate["all_verified"] is True
    assert len(certificate["atoms"]) == 1
    atom = certificate["atoms"][0]
    links = candidate["proposed_traceability_row"]["linked_clauses"]
    assert atom["name"] == "adjacent_epoch_day"
    assert atom["status"] == "verified"
    assert atom["z3_check_result"] == "unsat"
    assert atom["dependencies"] == ["ymd2ord_epoch_day"]
    assert checker.compact(atom["requires"]) == checker.compact(links[0]["clause_text"])
    assert checker.compact(atom["ensures"]) == checker.compact(links[1]["clause_text"])
    assert candidate["verification"]["proof_hash"] == atom["proof_hash"]
    assert candidate["verification"]["dependency_hashes"] == atom["dependency_hashes"]


def test_verification_boundary_rejects_hash_only_and_finite_observation_promotion() -> None:
    boundary = load_candidate()["verification"]["boundary"]
    assert "symbolic solver verification" in boundary
    assert "Finite input observations and hash equality are not the formalization basis" in boundary
    assert "host datetime equivalence" in boundary
    assert "production acceptance" in boundary


def test_digest_mutation_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)

    def mutate(doc):
        doc["formal_artifacts"]["contract"]["sha256"] = "0" * 64

    mutate_candidate(root, mutate)
    assert any("contract sha256" in problem for problem in checker.validate_candidate(root))


def test_ensures_mutation_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)

    def mutate(doc):
        doc["proposed_traceability_row"]["linked_clauses"][1]["clause_text"] = doc["proposed_traceability_row"]["linked_clauses"][1]["clause_text"].replace("+ 1", "+ 2")

    mutate_candidate(root, mutate)
    problems = checker.validate_candidate(root)
    assert any("ensures linked clause" in problem or "certificate ensures" in problem for problem in problems)


def test_applied_state_mutation_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)

    def mutate(doc):
        doc["state"] = "applied"

    mutate_candidate(root, mutate)
    assert any("explicitly unapplied" in problem for problem in checker.validate_candidate(root))


def test_live_traceability_linkage_mutation_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    trace_path = root / "scenarios/real_migration_ymd2ord/agent_traceability.json"
    trace = json.loads(trace_path.read_text(encoding="utf-8"))
    row = next(item for item in trace["requirements"] if item["requirement_id"] == "REQ-R7")
    row["linked_clauses"] = [{"atom": "adjacent_epoch_day"}]
    trace_path.write_text(json.dumps(trace, indent=2) + "\n", encoding="utf-8")
    assert any("exactly match the digest-pinned candidate clauses" in problem for problem in checker.validate_candidate(root))


def test_missing_certificate_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    (root / checker.CERT_PATH).unlink()
    assert any("proof certificate artifact missing" in problem for problem in checker.validate_candidate(root))


def test_duplicate_json_keys_are_rejected(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    path = root / checker.CANDIDATE_PATH
    text = path.read_text(encoding="utf-8")
    marker = '  "candidate_id": "ymd2ord-r7-adjacent-epoch-day",\n'
    assert marker in text
    path.write_text(text.replace(marker, marker + marker, 1), encoding="utf-8")
    assert any("ambiguous JSON" in problem for problem in checker.validate_candidate(root))


def test_packet_linked_clauses_boundary_mutation_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)

    def mutate(doc):
        doc["packet"]["linked_clauses_boundary"] = "the packet directly carries linked clauses"

    mutate_candidate(root, mutate)
    problems = checker.validate_candidate(root)
    assert any("cannot carry linked_clauses" in problem or "unapplied linked-clauses boundary" in problem for problem in problems)


def test_certificate_records_transparent_toolchain_identity() -> None:
    certificate = json.loads(CERT.read_text(encoding="utf-8"))
    identity = certificate["core_build_identity"]
    assert len(identity["git_commit"]) == 40
    assert identity["build_profile"] in {"debug", "release"}
    assert identity["target_triple"] == "x86_64-unknown-linux-gnu"


def test_evidence_pack_pins_candidate_contract_and_certificate_exactly_once() -> None:
    pack = json.loads((FIXTURE / "evidence" / "pack.json").read_text(encoding="utf-8"))
    expected = {
        "r7_adjacent_contract": FIXTURE / "mumei" / "adjacent_date.mm",
        "r7_formalization_candidate": CANDIDATE,
        "r7_adjacent_proof_certificate": CERT,
    }
    for artifact_id, path in expected.items():
        entries = [artifact for artifact in pack["artifacts"] if artifact.get("id") == artifact_id]
        assert len(entries) == 1
        assert entries[0]["path"] == str(path.relative_to(ROOT))
        assert entries[0]["sha256"] == checker.sha256(path)
        assert entries[0]["edge_class"] == "content_identity"
        assert entries[0].get("adoption_evidence") is not True


def test_r4_evidence_connection_binds_imported_ordinal_contract() -> None:
    candidate = load_candidate()
    connection = candidate["verification"]["r4_evidence_connection"]
    dependency_cert_path = FIXTURE / "mumei" / "ymd2ord.proof.json"
    dependency_cert = json.loads(dependency_cert_path.read_text(encoding="utf-8"))
    dependency_atom = next(atom for atom in dependency_cert["atoms"] if atom["name"] == "ymd2ord_epoch_day")
    assert connection["requirement_id"] == "R4"
    assert connection["traceability_requirement_id"] == "REQ-R4"
    assert connection["dependency_atom"] == "ordinal.ymd2ord_epoch_day"
    assert connection["dependency_contract_sha256"] == candidate["formal_artifacts"]["dependency_contract"]["sha256"]
    assert connection["dependency_proof_certificate"]["sha256"] == checker.sha256(dependency_cert_path)
    assert connection["dependency_proof_certificate"]["certificate_hash"] == dependency_cert["certificate_hash"]
    assert connection["dependency_proof_certificate"]["atom_proof_hash"] == dependency_atom["proof_hash"]
    assert connection["dependency_proof_certificate"]["mumei_version"] == dependency_cert["mumei_version"]
    assert connection["dependency_proof_certificate"]["verifier_policy_version"] == dependency_cert["verifier_policy_version"]
    assert connection["dependency_hash_in_adjacent_certificate"] == candidate["verification"]["dependency_hashes"]["atom:ordinal::ymd2ord_epoch_day"]
    assert "does not by itself prove adjacency" in connection["boundary"]


def test_r4_dependency_hash_mutation_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)

    def mutate(doc):
        doc["verification"]["r4_evidence_connection"]["dependency_proof_certificate"]["atom_proof_hash"] = "0" * 64

    mutate_candidate(root, mutate)
    assert any("R4 dependency atom proof hash mismatch" in problem for problem in checker.validate_candidate(root))


def test_malformed_verification_shape_fails_closed_without_exception(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)

    def mutate(doc):
        doc["verification"]["dependency_hashes"] = "not-an-object"

    mutate_candidate(root, mutate)
    problems = checker.validate_candidate(root)
    assert problems
    assert any("candidate validation error" in problem or "adjacent dependency hash mismatch" in problem for problem in problems)


def test_certificate_recheck_missing_binary_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    ok, detail = checker.recheck_certificate(root, str(tmp_path / "missing-mumei"))
    assert ok is False
    assert detail == "verify-cert could not run"


def test_unexpected_nested_key_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)

    def mutate(doc):
        doc["verification"]["unexpected_upgrade"] = "production_approval"

    mutate_candidate(root, mutate)
    assert any("verification section keys differ" in problem for problem in checker.validate_candidate(root))


def test_r4_live_traceability_link_removal_fails_closed(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    trace_path = root / "scenarios/real_migration_ymd2ord/agent_traceability.json"
    trace = json.loads(trace_path.read_text(encoding="utf-8"))
    row = next(item for item in trace["requirements"] if item["requirement_id"] == "REQ-R4")
    row["linked_clauses"] = []
    trace_path.write_text(json.dumps(trace, indent=2) + "\n", encoding="utf-8")
    assert any("requires a live ensures link" in problem for problem in checker.validate_candidate(root))


def test_missing_adjacent_validation_artifact_blocks_row_promotion(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    (root / checker.ADJACENT_VALIDATION_PATH).unlink()
    problems = checker.validate_candidate(root)
    assert any("adjacent validation artifact" in problem and "missing" in problem for problem in problems)


def test_validation_digest_mismatch_blocks_row_promotion(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    app_path = root / checker.FORMALIZATION_APPLICATION_PATH
    app = json.loads(app_path.read_text(encoding="utf-8"))
    app["validation_chain"]["adjacent_artifact"]["sha256"] = "0" * 64
    app_path.write_text(json.dumps(app, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    problems = checker.validate_candidate(root)
    assert any("adjacent validation artifact sha256" in problem for problem in problems)


def test_non_valid_adjacent_rollup_blocks_row_promotion(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    validation_path = root / checker.ADJACENT_VALIDATION_PATH
    validation = json.loads(validation_path.read_text(encoding="utf-8"))
    validation["requirements"][0]["validation_rollup"] = "unknown"
    validation_path.write_text(json.dumps(validation, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    problems = checker.validate_candidate(root)
    assert any("does not independently roll up REQ-R7 as valid" in problem or "sha256" in problem for problem in problems)


def test_live_clause_text_mismatch_blocks_row_promotion(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    trace_path = root / "scenarios/real_migration_ymd2ord/agent_traceability.json"
    trace = json.loads(trace_path.read_text(encoding="utf-8"))
    row = next(item for item in trace["requirements"] if item["requirement_id"] == "REQ-R7")
    row["linked_clauses"][1]["clause_text"] = row["linked_clauses"][1]["clause_text"].replace("+ 1", "+ 2")
    trace_path.write_text(json.dumps(trace, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    problems = checker.validate_candidate(root)
    assert any("exactly match the digest-pinned candidate clauses" in problem or "traceability after bytes" in problem for problem in problems)


def test_hidden_requirements_edit_breaks_atomic_application(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    req_path = root / "scenarios/real_migration_ymd2ord/requirements.json"
    requirements = json.loads(req_path.read_text(encoding="utf-8"))
    row = next(item for item in requirements["requirements"] if item["id"] == "R7")
    row["rationale"] = "hidden edit"
    req_path.write_text(json.dumps(requirements, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    problems = checker.validate_candidate(root)
    assert any("requirements after bytes do not match" in problem for problem in problems)

@pytest.mark.parametrize(
    ("validation_constant", "message"),
    (
        (checker.ADJACENT_VALIDATION_PATH, "adjacent validation artifact schema mismatch"),
        (checker.PRIMARY_VALIDATION_PATH, "primary validation artifact schema mismatch"),
    ),
)
def test_validation_schema_mismatch_blocks_row_promotion(tmp_path: Path, validation_constant: Path, message: str) -> None:
    root = copy_evidence_root(tmp_path)
    validation_path = root / validation_constant
    validation = json.loads(validation_path.read_text(encoding="utf-8"))
    validation["schema"] = "mumei-agent.spec-validation/v0"
    validation_path.write_text(json.dumps(validation, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    problems = checker.validate_candidate(root)
    assert any(message in problem for problem in problems)


def test_missing_r10_historical_input_binding_blocks_r7_chain_validation(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    app_path = root / "proofs/human-decision-application/ymd2ord-r10-formalization/application.json"
    app = json.loads(app_path.read_text(encoding="utf-8"))
    del app["validation_chain"]["historical_traceability_input_binding"]
    app_path.write_text(json.dumps(app, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    problems = checker.validate_candidate(root)
    assert any("R10 formalization chain invalid" in problem and "historical traceability input binding" in problem for problem in problems)


def test_missing_historical_byte_state_blocks_r7_chain_validation(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    (root / "proofs/human-decision-application/ymd2ord-r7-formalization/traceability.after.json").unlink()
    problems = checker.validate_candidate(root)
    assert any("historical traceability byte-state artifact missing" in problem or "R10 formalization chain invalid" in problem for problem in problems)


def test_consumer_recheck_method_mutation_blocks_row_promotion(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    app_path = root / checker.FORMALIZATION_APPLICATION_PATH
    app = json.loads(app_path.read_text(encoding="utf-8"))
    app["validation_chain"]["consumer_recheck"]["method"] = "trust the producer"
    app_path.write_text(json.dumps(app, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    problems = checker.validate_candidate(root)
    assert any("consumer recheck method" in problem for problem in problems)


def test_traceability_provenance_digest_lie_blocks_row_promotion(tmp_path: Path) -> None:
    root = copy_evidence_root(tmp_path)
    app_path = root / checker.FORMALIZATION_APPLICATION_PATH
    app = json.loads(app_path.read_text(encoding="utf-8"))
    app["applied_changes"]["traceability"]["provenance_requirements_sha256"]["after"] = "0" * 64
    app_path.write_text(json.dumps(app, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    problems = checker.validate_candidate(root)
    assert any("traceability after provenance digest" in problem for problem in problems)
