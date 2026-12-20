from __future__ import annotations

import json
import os
import re
import shutil
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
FIXTURE = ROOT / "scenarios" / "real_migration_ymd2ord"
SCRIPT = ROOT / "scripts" / "check_ymd2ord_golden_path.py"
MM = FIXTURE / "mumei" / "ymd2ord.mm"


def mumei_bin() -> str | None:
    candidates = []
    if os.environ.get("MUMEI_BIN"):
        candidates.append(Path(os.environ["MUMEI_BIN"]))
    candidates.extend(
        [
            ROOT.parent / "mumei" / "target" / "release" / "mumei",
            ROOT.parent / "mumei" / "target" / "debug" / "mumei",
        ]
    )
    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return shutil.which("mumei")


MUMEI_BIN = mumei_bin()
requires_mumei = pytest.mark.skipif(MUMEI_BIN is None, reason="mumei binary is not available")


def run_checker(tmp_path: Path) -> dict:
    output = tmp_path / "check.json"
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--output", str(output)],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert output.exists()
    return json.loads(output.read_text(encoding="utf-8"))


def load_requirements() -> dict:
    return json.loads((FIXTURE / "requirements.json").read_text(encoding="utf-8"))


def verify_text(text: str, tmp_path: Path) -> subprocess.CompletedProcess[str]:
    target = tmp_path / "probe.mm"
    target.write_text(text, encoding="utf-8")
    return subprocess.run(
        [MUMEI_BIN, "verify", str(target), "--json"],
        cwd=tmp_path,
        text=True,
        capture_output=True,
        check=False,
        timeout=60,
    )


def test_golden_path_checker_schema_and_pass(tmp_path):
    result = run_checker(tmp_path)
    assert result["schema"] == "mumei-demo.ymd2ord-golden-path-check/v0"
    assert result["candidate"] == "dateutil.tz._tzfile._CalendarOffset._ymd2ord"
    assert result["status"] == "pass"
    assert result["errors"] == []
    assert "not host semantic-equivalence proof" in result["evidence_boundary"]


def test_requirement_rows_are_complete_fail_closed_and_rationalized():
    payload = load_requirements()
    rows = payload["requirements"]
    assert [row["id"] for row in rows] == [f"R{i}" for i in range(1, 12)]
    allowed = {"formalized", "unformalized", "rejected", "assumed", "needs_review"}
    assert {row["status"] for row in rows} <= allowed
    assert all(row["rationale"] for row in rows)
    statuses = {row["id"]: row["status"] for row in rows}
    assert statuses["R4"] == "formalized"
    assert statuses["R7"] == "formalized"  # disclosed validation-backed application; approval still unreviewed
    assert statuses["R9"] == "rejected"
    assert statuses["R11"] == "formalized"  # R11 narrow_domain decision applied 2026-12-04 — confirmatory narrow, business/domain record only


def test_host_observation_boundaries_are_pinned():
    observations = {tuple(row["input"]): row["output"] for row in load_requirements()["host_observations"]}
    assert observations[(1970, 1, 1)] == 0
    assert observations[(1970, 3, 1)] == 59
    assert observations[(1972, 2, 29)] == 789
    assert observations[(1972, 3, 1)] == 790
    assert observations[(1969, 12, 31)] == -1
    assert observations[(1971, 2, 28)] == 423
    assert observations[(1971, 3, 1)] == 424
    assert observations[(2000, 2, 29)] == 11016
    assert observations[(2000, 3, 1)] == 11017
    assert observations[(1900, 2, 28)] == -25509
    assert observations[(1900, 3, 1)] == -25508
    payload = load_requirements()
    assert all(row["edge"].startswith("finite_observation") for row in payload["host_observations"])
    assert {row["category"] for row in payload["boundary_checks"]} == {
        "epoch",
        "pre_epoch",
        "month_rollover",
        "leap_year",
        "non_leap_year",
        "century_leap",
        "century_non_leap",
        "adjacent_monotonicity",
    }


def test_agent_drafted_contract_is_non_vacuous_and_epoch_constant_is_correct():
    text = MM.read_text(encoding="utf-8")
    assert "requires: true" not in text
    assert "ensures: true" not in text
    assert "719163" in text
    assert "719162" not in text
    assert "atom ymd2ord_epoch_day" in text
    assert "year >= 1970 && year <= 9999" in text


@requires_mumei
def test_agent_drafted_contract_verifies(tmp_path):
    proc = verify_text(MM.read_text(encoding="utf-8"), tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def load_mutation_controls() -> list[dict]:
    payload = json.loads((FIXTURE / "mutation_controls.json").read_text(encoding="utf-8"))
    assert payload["schema"] == "mumei-demo.ymd2ord-mutation-controls/v0"
    return payload["mutations"]


def test_mutation_controls_cover_analysis_matrix():
    mutations = load_mutation_controls()
    assert [mutation["id"] for mutation in mutations] == [f"M{i}" for i in range(1, 8)]
    assert {mutation["analysis_mutation"] for mutation in mutations} == {
        "missing -1",
        "month-table shift",
        "unconditional leap correction",
        "month >= 2",
        "missing century exceptions",
        "shifted epoch",
        "dropped valid-month precondition",
    }
    assert sum(mutation["expected"] == "rejected" for mutation in mutations) == 6
    assert sum(mutation["expected"] == "accepted_fidelity_gap" for mutation in mutations) == 1


@requires_mumei
@pytest.mark.parametrize("mutation", load_mutation_controls(), ids=lambda mutation: mutation["id"])
def test_mutation_controls_fail_verification(tmp_path, mutation):
    text = MM.read_text(encoding="utf-8")
    assert mutation["old"] in text
    mutated = text.replace(mutation["old"], mutation["new"], 1)
    proc = verify_text(mutated, tmp_path)
    if mutation["expected"] == "rejected":
        assert proc.returncode != 0, f"mutation unexpectedly verified: {mutation['name']}"
    else:
        assert mutation["expected"] == "accepted_fidelity_gap"
        assert proc.returncode == 0, proc.stdout + proc.stderr


def test_fixture_checker_rejects_tampered_host_observation(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("ymd_checker", SCRIPT)
    checker = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(checker)
    payload = load_requirements()
    payload["host_observations"][0]["output"] += 1
    assert checker.validate(payload)


def copy_consumer_tree(tmp_path: Path) -> Path:
    root = tmp_path / "consumer"
    shutil.copytree(FIXTURE, root / "scenarios" / "real_migration_ymd2ord")
    (root / "scripts").mkdir(parents=True)
    shutil.copy2(SCRIPT, root / "scripts" / SCRIPT.name)
    shutil.copy2(ROOT / "scripts" / "verify_ymd2ord_evidence.py", root / "scripts" / "verify_ymd2ord_evidence.py")
    # the checker imports the shared metadata cross-check and the consumer taxonomy
    for dependency in (
        "producer_edge_metadata.py", "evidence_edges.py", "run_decision_rehearsal.py",
        "validate_decision_record.py", "narrow_domain.py", "reformulate.py",
        "apply_ingested_decision.py", "ingest_human_decision.py", "formalization_support.py",
        "check_ymd2ord_r7_formalization_candidate.py",
        "check_ymd2ord_r10_formalization_candidate.py",
        "check_ymd2ord_r10_formalization_application.py",
        "generate_reqlinked_validation.py",
    ):
        shutil.copy2(ROOT / "scripts" / dependency, root / "scripts" / dependency)
    producer = ROOT / "scripts" / "agent_spec_quality_ymd2ord.py"
    if producer.is_file():
        shutil.copy2(producer, root / "scripts" / producer.name)
    # the decision-application evidence is part of the lane evidentiary chain —
    # the chain-extension validation needs it to explain post-epoch divergence
    proofs = Path("proofs") / "human-decision-application"
    for name in ("ymd2ord-r11", "ymd2ord-r7-decided", "ymd2ord-r10-decided", "ymd2ord-r7-formalization", "ymd2ord-r10-formalization"):
        evidence = ROOT / proofs / name
        if evidence.is_dir():
            shutil.copytree(evidence, root / proofs / name)
    (root / "policy").mkdir()
    shutil.copy2(ROOT / "policy" / "authorized_decision_actors.json", root / "policy")
    return root


def load_rechecker():
    spec = importlib.util.spec_from_file_location(
        "ymd_evidence_rechecker", ROOT / "scripts" / "verify_ymd2ord_evidence.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_consumer_recheck_passes_and_separates_established_from_gaps():
    module = load_rechecker()
    report = module.recheck(ROOT)
    assert report["schema"] == "mumei-demo.ymd2ord-consumer-recheck/v0"
    assert report["ok"] is True
    edge_names = {edge["name"]: edge for edge in report["edges"]}
    assert edge_names["requirements_artifact"]["edge_class"] == "content_identity"
    assert edge_names["fixture_checker_and_host_observations"]["edge_class"] == "finite_observation"
    assert "mumei_verification" in edge_names
    assert edge_names["mutation_controls"]["edge_class"] == "finite_observation"
    assert edge_names["mutation_controls"]["status"] in {"established", "not_established"}
    assert edge_names["r7_formalization_candidate_validation"]["status"] == "established"
    assert "never approval or host equivalence" in edge_names["r7_formalization_candidate_validation"]["detail"]
    assert edge_names["r10_formalization_application_validation"]["status"] == "established"
    assert "never approval or host equivalence" in edge_names["r10_formalization_application_validation"]["detail"]
    gaps = {gap["name"] for gap in report["edges_not_established"]}
    assert "host_semantic_equivalence" in gaps
    assert "business_domain_adequacy" in gaps
    assert "years_before_1970" in gaps
    gap_classes = {gap["name"]: gap["edge_class"] for gap in report["edges_not_established"]}
    assert gap_classes["constructor_month_invariant_correspondence"] == "assumed_correspondence"
    assert gap_classes["invalid_date_host_behavior"] == "unsupported"
    provenance = next(edge for edge in report["edges"] if edge["name"] == "generated_weak_true_true_provenance")
    assert provenance["role"] == "provenance_only"


def test_consumer_recheck_fails_closed_on_digest_mismatch(tmp_path):
    module = load_rechecker()
    root = copy_consumer_tree(tmp_path)
    target = root / "scenarios" / "real_migration_ymd2ord" / "requirements.json"
    target.write_text(target.read_text(encoding="utf-8").replace('"output": 0', '"output": 1', 1), encoding="utf-8")
    report = module.recheck(root)
    assert report["ok"] is False
    assert any("sha256 mismatch" in error for error in report["errors"])
    edge = next(edge for edge in report["edges"] if edge["name"] == "requirements_artifact")
    assert edge["status"] == "failed"


def test_consumer_recheck_without_binary_marks_verification_not_established(tmp_path, monkeypatch):
    module = load_rechecker()
    root = copy_consumer_tree(tmp_path)
    monkeypatch.delenv("MUMEI_BIN", raising=False)
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    report = module.recheck(root)
    verification = next(edge for edge in report["edges"] if edge["name"] == "mumei_verification")
    assert verification["status"] == "not_established"
    assert verification["edge_class"] == "finite_observation"
    assert report["ok"] is True


def test_evidence_pack_digests_are_current():
    import hashlib

    pack = json.loads((FIXTURE / "evidence" / "pack.json").read_text(encoding="utf-8"))
    assert pack["schema"] == "mumei-demo.ymd2ord-evidence-pack/v0"
    assert len(pack["artifacts"]) == 25  # scoped R7 validation plus R10 candidate artifacts are additive; R7 and R10 packets were consumed
    for artifact in pack["artifacts"]:
        actual = hashlib.sha256((ROOT / artifact["path"]).read_bytes()).hexdigest()
        assert actual == artifact["sha256"]
        assert artifact["edge_class"] == "content_identity"
    provenance = next(artifact for artifact in pack["artifacts"] if artifact["id"] == "generated_weak_true_true_provenance")
    assert provenance["role"] == "provenance_only"
    assert provenance["adoption_evidence"] is False




# --- decision-application chain-extension validation (R11 narrow_domain) ----


def _chain_extension(report):
    return next(edge for edge in report["edges"] if edge["name"] == "decision_application_chain_extension")


def test_chain_extension_established_on_committed_state():
    module = load_rechecker()
    report = module.recheck(ROOT)
    edge = _chain_extension(report)
    assert edge["status"] == "established", edge["detail"]
    epoch = next(edge for edge in report["edges"] if edge["name"] == "epoch_ordinal_refinement_chain_validation")
    assert epoch["status"] == "established", epoch["detail"]


def test_chain_extension_frozen_snapshot_mismatch_fails(tmp_path, monkeypatch):
    """Tampering the frozen post-epoch snapshot breaks the epoch chain closed."""
    module = load_rechecker()
    root = copy_consumer_tree(tmp_path)
    monkeypatch.delenv("MUMEI_BIN", raising=False)
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    frozen = root / "scenarios" / "real_migration_ymd2ord" / "agent_traceability_after_epoch_refinement.json"
    doc = json.loads(frozen.read_text())
    doc["requirements"][0]["status"] = "tampered"
    frozen.write_text(json.dumps(doc, indent=2) + "\n")
    report = module.recheck(root)
    epoch = next(edge for edge in report["edges"] if edge["name"] == "epoch_ordinal_refinement_chain_validation")
    assert epoch["status"] == "failed"


def test_chain_extension_hidden_status_edit_fails(tmp_path, monkeypatch):
    """A status edit the decision evidence does not disclose is a hidden edit."""
    module = load_rechecker()
    root = copy_consumer_tree(tmp_path)
    monkeypatch.delenv("MUMEI_BIN", raising=False)
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    current = root / "scenarios" / "real_migration_ymd2ord" / "agent_traceability.json"
    doc = json.loads(current.read_text())
    for row in doc["requirements"]:
        if row["requirement_id"] == "REQ-R4":
            row["hidden_edit"] = True
    current.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
    report = module.recheck(root)
    edge = _chain_extension(report)
    assert edge["status"] == "failed"
    assert "hidden" in edge["detail"]


def test_chain_extension_malformed_application_shape_fails_closed(tmp_path, monkeypatch):
    """Malformed decision evidence must fail as evidence, never raise in field validation."""
    module = load_rechecker()
    root = copy_consumer_tree(tmp_path)
    monkeypatch.delenv("MUMEI_BIN", raising=False)
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    app = root / "proofs" / "human-decision-application" / "ymd2ord-r11" / "application.json"
    app.write_text("[]\n")
    report = module.recheck(root)
    edge = _chain_extension(report)
    assert edge["status"] == "failed"
    assert "not an object" in edge["detail"]


def test_chain_extension_malformed_provenance_shape_fails_closed(tmp_path, monkeypatch):
    """A non-object provenance payload must fail closed, never raise while reading its digest pin."""
    module = load_rechecker()
    root = copy_consumer_tree(tmp_path)
    monkeypatch.delenv("MUMEI_BIN", raising=False)
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    current = root / "scenarios" / "real_migration_ymd2ord" / "agent_traceability.json"
    doc = json.loads(current.read_text())
    doc["provenance"] = "malformed"
    current.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
    report = module.recheck(root)
    edge = _chain_extension(report)
    assert edge["status"] == "failed"
    assert "provenance malformed" in edge["detail"]


def test_chain_extension_malformed_requirements_shape_fails_closed(tmp_path, monkeypatch):
    """A non-list requirements payload must fail closed, never raise while counting rows."""
    module = load_rechecker()
    root = copy_consumer_tree(tmp_path)
    monkeypatch.delenv("MUMEI_BIN", raising=False)
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    current = root / "scenarios" / "real_migration_ymd2ord" / "agent_traceability.json"
    doc = json.loads(current.read_text())
    doc["requirements"] = None
    current.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
    report = module.recheck(root)
    edge = _chain_extension(report)
    assert edge["status"] == "failed"
    assert "requirements rows malformed" in edge["detail"]


@pytest.mark.parametrize("mutation", ("missing", "duplicate"))
def test_chain_extension_malformed_r11_row_count_fails_closed(tmp_path, monkeypatch, mutation):
    """Malformed live traceability must produce a failed edge, never an indexing exception."""
    module = load_rechecker()
    root = copy_consumer_tree(tmp_path)
    monkeypatch.delenv("MUMEI_BIN", raising=False)
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    current = root / "scenarios" / "real_migration_ymd2ord" / "agent_traceability.json"
    doc = json.loads(current.read_text())
    if mutation == "missing":
        doc["requirements"] = [row for row in doc["requirements"] if row["requirement_id"] != "REQ-R11"]
    else:
        row = next(row for row in doc["requirements"] if row["requirement_id"] == "REQ-R11")
        doc["requirements"].append(dict(row))
    current.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
    report = module.recheck(root)
    edge = _chain_extension(report)
    assert edge["status"] == "failed"
    assert "REQ-R11 row not exactly once" in edge["detail"]


def test_chain_extension_rollback_to_frozen_snapshot_fails(tmp_path, monkeypatch):
    """Reverting live traceability to the pre-decision snapshot is a hidden rollback."""
    module = load_rechecker()
    root = copy_consumer_tree(tmp_path)
    monkeypatch.delenv("MUMEI_BIN", raising=False)
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    lane_dir = root / "scenarios" / "real_migration_ymd2ord"
    shutil.copyfile(lane_dir / "agent_traceability_after_epoch_refinement.json", lane_dir / "agent_traceability.json")
    report = module.recheck(root)
    edge = _chain_extension(report)
    assert edge["status"] == "failed"
    assert "hidden rollback" in edge["detail"] or "missing application" in edge["detail"]


def test_chain_extension_frozen_byte_mismatch_fails(tmp_path, monkeypatch):
    """A semantically-identical but byte-divergent frozen artifact is not a
    byte-exact pre-decision snapshot — encoding drift must fail closed."""
    module = load_rechecker()
    root = copy_consumer_tree(tmp_path)
    monkeypatch.delenv("MUMEI_BIN", raising=False)
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    frozen = root / "scenarios" / "real_migration_ymd2ord" / "agent_traceability_after_epoch_refinement.json"
    doc = json.loads(frozen.read_text())
    # same semantic content, different encoding — must not pass
    frozen.write_text(json.dumps(doc, indent=4) + "\n")
    report = module.recheck(root)
    edge = _chain_extension(report)
    assert edge["status"] == "failed"
    assert "byte-exact" in edge["detail"]


def test_chain_extension_frozen_provenance_absent_fails(tmp_path, monkeypatch):
    module = load_rechecker()
    root = copy_consumer_tree(tmp_path)
    monkeypatch.delenv("MUMEI_BIN", raising=False)
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    provenance = root / "scenarios" / "real_migration_ymd2ord" / "agent_traceability_after_epoch_refinement.provenance.json"
    provenance.unlink()
    report = module.recheck(root)
    edge = _chain_extension(report)
    assert edge["status"] == "failed"


def test_chain_extension_pinned_digest_tampered_fails(tmp_path, monkeypatch):
    module = load_rechecker()
    root = copy_consumer_tree(tmp_path)
    monkeypatch.delenv("MUMEI_BIN", raising=False)
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    provenance = root / "scenarios" / "real_migration_ymd2ord" / "agent_traceability_after_epoch_refinement.provenance.json"
    doc = json.loads(provenance.read_text())
    doc["source_digest_sha256"] = "0" * 64
    provenance.write_text(json.dumps(doc, indent=2) + "\n")
    report = module.recheck(root)
    edge = _chain_extension(report)
    assert edge["status"] == "failed"
    assert "byte-exact" in edge["detail"]


def test_chain_extension_linkage_edit_fails(tmp_path, monkeypatch):
    module = load_rechecker()
    root = copy_consumer_tree(tmp_path)
    monkeypatch.delenv("MUMEI_BIN", raising=False)
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    current = root / "scenarios" / "real_migration_ymd2ord" / "agent_traceability.json"
    doc = json.loads(current.read_text())
    for row in doc["requirements"]:
        if row["requirement_id"] == "REQ-R11":
            row["linked_clauses"] = [{"atom": "ghost", "clause_type": "requires", "clause_text": "x"}]
    current.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
    report = module.recheck(root)
    edge = _chain_extension(report)
    assert edge["status"] == "failed"


def test_chain_extension_missing_evidence_fails(tmp_path, monkeypatch):
    """Divergence without extension evidence is an unexplained mutation — failed,
    never silently not_established."""
    module = load_rechecker()
    root = copy_consumer_tree(tmp_path)
    monkeypatch.delenv("MUMEI_BIN", raising=False)
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    shutil.rmtree(root / "proofs" / "human-decision-application" / "ymd2ord-r11")
    report = module.recheck(root)
    edge = _chain_extension(report)
    assert edge["status"] == "failed"
    assert "unexplained mutation" in edge["detail"]


def test_chain_extension_missing_adjacent_validation_blocks_promotion(tmp_path, monkeypatch):
    module = load_rechecker()
    root = copy_consumer_tree(tmp_path)
    monkeypatch.delenv("MUMEI_BIN", raising=False)
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    (root / "scenarios" / "real_migration_ymd2ord" / "spec_validation_r7_adjacent_reqlinked.json").unlink()
    report = module.recheck(root)
    edge = _chain_extension(report)
    assert edge["status"] == "failed"
    assert "R7 formalization evidence invalid" in edge["detail"] or "validation" in edge["detail"]


def test_chain_extension_r10_rollback_blocks_formalization(tmp_path, monkeypatch):
    module = load_rechecker()
    root = copy_consumer_tree(tmp_path)
    monkeypatch.delenv("MUMEI_BIN", raising=False)
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    current = root / "scenarios" / "real_migration_ymd2ord" / "agent_traceability.json"
    doc = json.loads(current.read_text())
    row = next(row for row in doc["requirements"] if row["requirement_id"] == "REQ-R10")
    row["status"] = "unformalized"
    current.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
    report = module.recheck(root)
    edge = _chain_extension(report)
    assert edge["status"] == "failed"
    assert "R10" in edge["detail"] or "formalization evidence invalid" in edge["detail"]


def test_chain_extension_r10_clause_mismatch_blocks_formalization(tmp_path, monkeypatch):
    module = load_rechecker()
    root = copy_consumer_tree(tmp_path)
    monkeypatch.delenv("MUMEI_BIN", raising=False)
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    current = root / "scenarios" / "real_migration_ymd2ord" / "agent_traceability.json"
    doc = json.loads(current.read_text())
    row = next(row for row in doc["requirements"] if row["requirement_id"] == "REQ-R10")
    row["linked_clauses"][0]["clause_text"] = row["linked_clauses"][0]["clause_text"].replace("{ 1 }", "{ 2 }", 1)
    current.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
    report = module.recheck(root)
    edge = _chain_extension(report)
    assert edge["status"] == "failed"
    assert "R10" in edge["detail"] or "formalization evidence invalid" in edge["detail"]


def test_chain_extension_missing_r10_validation_blocks_promotion(tmp_path, monkeypatch):
    module = load_rechecker()
    root = copy_consumer_tree(tmp_path)
    monkeypatch.delenv("MUMEI_BIN", raising=False)
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    (root / "scenarios" / "real_migration_ymd2ord" / "spec_validation_r10_bool_boundary_candidate.json").unlink()
    report = module.recheck(root)
    edge = _chain_extension(report)
    assert edge["status"] == "failed"
    assert "R10 formalization evidence invalid" in edge["detail"] or "validation" in edge["detail"]


def test_chain_extension_r10_before_digest_mismatch_blocks_promotion(tmp_path, monkeypatch):
    module = load_rechecker()
    root = copy_consumer_tree(tmp_path)
    monkeypatch.delenv("MUMEI_BIN", raising=False)
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    app_path = root / "proofs" / "human-decision-application" / "ymd2ord-r10-formalization" / "application.json"
    app = json.loads(app_path.read_text())
    app["applied_changes"]["requirements"]["before"]["sha256"] = "0" * 64
    app_path.write_text(json.dumps(app, indent=2, sort_keys=True) + "\n")
    report = module.recheck(root)
    edge = _chain_extension(report)
    assert edge["status"] == "failed"
    assert "sha256" in edge["detail"] or "formalization evidence invalid" in edge["detail"]


def test_chain_extension_missing_r10_application_evidence_fails_closed(tmp_path, monkeypatch):
    module = load_rechecker()
    root = copy_consumer_tree(tmp_path)
    monkeypatch.delenv("MUMEI_BIN", raising=False)
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    shutil.rmtree(root / "proofs" / "human-decision-application" / "ymd2ord-r10-formalization")
    report = module.recheck(root)
    edge = _chain_extension(report)
    assert edge["status"] == "failed"
    assert "R10" in edge["detail"] or "cannot explain" in edge["detail"]


def test_chain_extension_malformed_r10_application_shape_fails_closed(tmp_path, monkeypatch):
    module = load_rechecker()
    root = copy_consumer_tree(tmp_path)
    monkeypatch.delenv("MUMEI_BIN", raising=False)
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    app = root / "proofs" / "human-decision-application" / "ymd2ord-r10-formalization" / "application.json"
    app.write_text("[]\n")
    report = module.recheck(root)
    edge = _chain_extension(report)
    assert edge["status"] == "failed"
    assert "R10" in edge["detail"] or "application validation" in edge["detail"]


def test_chain_extension_malformed_r10_candidate_shape_fails_closed_without_exception(tmp_path, monkeypatch):
    module = load_rechecker()
    root = copy_consumer_tree(tmp_path)
    monkeypatch.delenv("MUMEI_BIN", raising=False)
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    (root / "scenarios" / "real_migration_ymd2ord" / "r10_formalization_candidate.json").write_text("[]\n")
    report = module.recheck(root)
    edge = _chain_extension(report)
    assert edge["status"] == "failed"
    assert "R10" in edge["detail"] or "hidden post-epoch edits" in edge["detail"]


def test_chain_extension_application_digest_mismatch_blocks_promotion(tmp_path, monkeypatch):
    module = load_rechecker()
    root = copy_consumer_tree(tmp_path)
    monkeypatch.delenv("MUMEI_BIN", raising=False)
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    app_path = root / "proofs" / "human-decision-application" / "ymd2ord-r7-formalization" / "application.json"
    app = json.loads(app_path.read_text())
    app["validation_chain"]["adjacent_artifact"]["sha256"] = "0" * 64
    app_path.write_text(json.dumps(app, indent=2, sort_keys=True) + "\n")
    report = module.recheck(root)
    edge = _chain_extension(report)
    assert edge["status"] == "failed"
    assert "sha256" in edge["detail"] or "formalization evidence invalid" in edge["detail"]


def test_chain_extension_command_inconsistency_fails(tmp_path, monkeypatch):
    module = load_rechecker()
    root = copy_consumer_tree(tmp_path)
    monkeypatch.delenv("MUMEI_BIN", raising=False)
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    event_path = root / "proofs" / "human-decision-application" / "ymd2ord-r11" / "external-event.retrieval-recorded.json"
    event = json.loads(event_path.read_text())
    command = json.loads(event["event"]["body"])
    command["requirement_id"] = "R10"
    event["event"]["body"] = json.dumps(command, sort_keys=True)
    event_path.write_text(json.dumps(event, indent=2) + "\n")
    report = module.recheck(root)
    edge = _chain_extension(report)
    assert edge["status"] == "failed"


def test_chain_extension_wrong_requirements_digest_fails(tmp_path, monkeypatch):
    module = load_rechecker()
    root = copy_consumer_tree(tmp_path)
    monkeypatch.delenv("MUMEI_BIN", raising=False)
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    after_path = root / "proofs" / "human-decision-application" / "ymd2ord-r11" / "requirements.after.json"
    doc = json.loads(after_path.read_text())
    doc["boundary_checks"] = {"tampered": True}
    after_path.write_text(json.dumps(doc, indent=2) + "\n")
    report = module.recheck(root)
    edge = _chain_extension(report)
    assert edge["status"] == "failed"


def test_chain_extension_missing_revalidation_success_fails(tmp_path, monkeypatch):
    module = load_rechecker()
    root = copy_consumer_tree(tmp_path)
    monkeypatch.delenv("MUMEI_BIN", raising=False)
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    app_path = root / "proofs" / "human-decision-application" / "ymd2ord-r11" / "application.json"
    app = json.loads(app_path.read_text())
    app["revalidation"]["verifier_status"] = "failed"
    app_path.write_text(json.dumps(app, indent=2) + "\n")
    report = module.recheck(root)
    edge = _chain_extension(report)
    assert edge["status"] == "failed"


def test_chain_extension_stale_packet_fails(tmp_path, monkeypatch):
    """A consumed packet pinning the wrong row is stale retirement evidence."""
    module = load_rechecker()
    root = copy_consumer_tree(tmp_path)
    monkeypatch.delenv("MUMEI_BIN", raising=False)
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    pkt_path = root / "proofs" / "human-decision-application" / "ymd2ord-r11" / "decision-packet.consumed.json"
    pkt = json.loads(pkt_path.read_text())
    pkt["requirement_id"] = "R10"
    pkt_path.write_text(json.dumps(pkt, indent=2) + "\n")
    report = module.recheck(root)
    edge = _chain_extension(report)
    assert edge["status"] == "failed"
    assert "packet" in edge["detail"]


def test_historical_review_artifact_tampering_fails(tmp_path, monkeypatch):
    """The epoch review artifact is immutable history — any edit fails the chain."""
    module = load_rechecker()
    root = copy_consumer_tree(tmp_path)
    monkeypatch.delenv("MUMEI_BIN", raising=False)
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)
    review_path = root / "scenarios" / "real_migration_ymd2ord" / "epoch_ordinal_refinement_review.json"
    review = json.loads(review_path.read_text())
    for entry in review["refinements"]:
        if entry["requirement_id"] == "REQ-R11":
            entry["after"]["status"] = "formalized"
    review_path.write_text(json.dumps(review, indent=2) + "\n")
    report = module.recheck(root)
    epoch = next(edge for edge in report["edges"] if edge["name"] == "epoch_ordinal_refinement_chain_validation")
    assert epoch["status"] == "failed"



# --- agent specification-quality evidence (mumei-demo#483) ------------------

PRODUCER = ROOT / "scripts" / "agent_spec_quality_ymd2ord.py"


def run_producer(tmp_path: Path, env: dict | None = None) -> tuple[dict, int]:
    import subprocess as sp
    output = tmp_path / "agent-spec-quality.json"
    proc = sp.run(
        [sys.executable, str(PRODUCER), "--output", str(output)],
        capture_output=True,
        text=True,
        timeout=600,
        env=env,
    )
    if output.is_file():
        return json.loads(output.read_text()), proc.returncode
    return {}, proc.returncode


def test_producer_fail_closed_without_sibling_checkout(tmp_path: Path) -> None:
    env = dict(os.environ)
    env["MUMEI_AGENT_REPO"] = str(tmp_path / "nonexistent-agent")
    env.pop("MUMEI_BIN", None)
    # point at a location with no sibling repos by overriding the only discovery input
    artifact, rc = run_producer(tmp_path, env=env)
    # the sibling fallback ../mumei-agent may exist on dev machines; both outcomes
    # are acceptable artifact-wise, but not_established must never fabricate
    assert rc == 0
    if artifact.get("status") == "not_established":
        assert artifact["schema"] == "mumei-demo.ymd2ord-agent-spec-quality/v0"
        assert "reason" in artifact
        assert "evidence_boundary" in artifact


def test_producer_not_established_never_fabricates_evidence(tmp_path: Path) -> None:
    import importlib.util as ilu
    spec = ilu.spec_from_file_location("asq", PRODUCER)
    module = ilu.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.find_agent_checkout = lambda: None
    artifact = module.assemble()
    assert artifact["status"] == "not_established"
    assert "contract_fidelity" not in artifact  # missing evidence is explicit, not empty-claimed


@requires_mumei
def test_producer_established_artifact_shape(tmp_path: Path) -> None:
    if not (ROOT.parent / "mumei-agent" / "agent" / "mutation_producer.py").is_file():
        pytest.skip("sibling mumei-agent checkout unavailable")
    env = dict(os.environ)
    env["MUMEI_BIN"] = MUMEI_BIN
    artifact, rc = run_producer(tmp_path, env=env)
    assert rc == 0
    assert artifact["status"] == "established"
    assert artifact["provenance"] == "deterministic-generation"
    fidelity = artifact["contract_fidelity"]
    assert fidelity["schema"] == "mumei-agent.contract-fidelity/v1"
    for contract in fidelity["contracts"]:
        assert contract["status"] in {"supported", "weak", "unsupported", "contradicted", "needs_review"}
    # trust boundary must survive verbatim — no semantic equivalence, no adequacy
    assert "not semantic equivalence" in fidelity["trust_boundary"]
    assert "adequacy" in fidelity["trust_boundary"]


@requires_mumei
def test_negative_control_vacuous_weak_skeleton_not_supported(tmp_path: Path, monkeypatch) -> None:
    """The generated weak true/true skeleton must never classify as supported
    through this pipeline — the canonical negative control."""
    if not (ROOT.parent / "mumei-agent" / "agent" / "mutation_producer.py").is_file():
        pytest.skip("sibling mumei-agent checkout unavailable")
    sys.path.insert(0, str(ROOT.parent / "mumei-agent"))
    try:
        from agent.mutation_producer import assemble_fidelity_inputs
    except ImportError:
        pytest.skip("agent modules not importable")
    weak = FIXTURE / "generated_weak_true_true.mm"
    if not weak.is_file():
        pytest.skip("weak skeleton fixture absent")
    monkeypatch.chdir(tmp_path)
    artifact = assemble_fidelity_inputs(str(weak), mumei_bin=MUMEI_BIN)
    status = artifact["contracts"][0]["status"]
    assert status in ("weak", "unsupported", "contradicted", "needs_review")
    assert status != "supported"


def test_consumer_edge_present_in_recheck_schema() -> None:
    import importlib.util as ilu
    spec = ilu.spec_from_file_location("vy", ROOT / "scripts" / "verify_ymd2ord_evidence.py")
    module = ilu.module_from_spec(spec)
    spec.loader.exec_module(module)
    # validate function exists and its not-established path is non-fatal by design
    assert hasattr(module, "validate_agent_spec_quality")


def test_pack_pins_producer_with_precise_role() -> None:
    pack = json.loads((FIXTURE / "evidence" / "pack.json").read_text())
    entries = {a["id"]: a for a in pack["artifacts"]}
    assert "agent_spec_quality_producer" in entries
    entry = entries["agent_spec_quality_producer"]
    assert entry["role"] == "additive_evidence_producer"
    assert entry["adoption_evidence"] is False
    assert "never" in entry["producer_note"] or "not" in entry["producer_note"]


def test_demo_local_mutation_matrix_retained() -> None:
    """The demo-local matrix remains the acceptance control; agent evidence is additive."""
    matrix = json.loads((FIXTURE / "mutation_controls.json").read_text())
    assert matrix["mutations"], "demo-local mutation matrix must not be dropped"
    expectations = {m["expected"] for m in matrix["mutations"]}
    assert "accepted_fidelity_gap" in expectations  # the valid-month precondition gap is preserved


# --- reviewer-curated traceability wiring (mumei-demo#491) -------------------

TRACE_FIXTURE = ROOT / "scenarios" / "real_migration_ymd2ord" / "agent_traceability.json"


def test_traceability_fixture_is_honestly_provenanced_v1() -> None:
    doc = json.loads(TRACE_FIXTURE.read_text(encoding="utf-8"))
    assert doc["schema"] == "mumei-agent.requirement-traceability/v1"
    assert doc["provenance"]["kind"] == "agent_authored_fixture"
    ids = [r["requirement_id"] for r in doc["requirements"]]
    assert ids == [f"REQ-R{i}" for i in range(1, 12)]


def test_traceability_links_target_real_atoms() -> None:
    doc = json.loads(TRACE_FIXTURE.read_text(encoding="utf-8"))
    atoms = set()
    for contract_path in (
        ROOT / "scenarios" / "real_migration_ymd2ord" / "mumei" / "ymd2ord.mm",
        ROOT / "scenarios" / "real_migration_ymd2ord" / "mumei" / "adjacent_date.mm",
        ROOT / "scenarios" / "real_migration_ymd2ord" / "r10_candidate" / "bool_boundary.mm",
    ):
        contract = contract_path.read_text(encoding="utf-8")
        atoms.update(re.findall(r"atom\s+([A-Za-z_][A-Za-z0-9_]*)", contract))
    linked = [link["atom"] for req in doc["requirements"] for link in req["linked_clauses"]]
    assert linked, "fixture must link at least one clause"
    for atom in linked:
        assert atom in atoms, f"link targets absent atom {atom}"
    r7 = next(req for req in doc["requirements"] if req["requirement_id"] == "REQ-R7")
    assert {link["atom"] for link in r7["linked_clauses"]} == {"adjacent_epoch_day"}


def test_traceability_preserves_honest_gap_rows() -> None:
    doc = json.loads(TRACE_FIXTURE.read_text(encoding="utf-8"))
    statuses = {r["requirement_id"]: r["status"] for r in doc["requirements"]}
    # conversion must never launder honest gaps away
    assert statuses["REQ-R7"] == "formalized"  # disclosed validation-backed application — approval still unreviewed
    assert statuses["REQ-R10"] == "formalized"  # disclosed validation-backed application — approval still unreviewed
    assert statuses["REQ-R9"] == "rejected"
    assert statuses["REQ-R11"] == "formalized"  # decision applied — approval still unreviewed
    r11 = next(r for r in doc["requirements"] if r["requirement_id"] == "REQ-R11")
    assert r11["approval"]["state"] == "unreviewed"


def test_producer_wires_traceability_and_rollup(tmp_path: Path) -> None:
    artifact, rc = run_producer(tmp_path)
    assert rc == 0
    if artifact.get("status") != "established":
        pytest.skip("sibling checkouts or solver unavailable in this environment")
    assert artifact["traceability_provenance"]["kind"] == "agent_authored_fixture"
    fidelity = artifact["contract_fidelity"]
    assert fidelity["inputs"]["traceability"] == "present"
    entry = fidelity["contracts"][0]
    # R7/R10 are deliberately scoped out of ymd2ord-only validation because
    # their linked atoms live in the adjacent/candidate contracts and are
    # covered by their own scoped validation artifacts.
    assert entry["status"] == "supported"
    assert not any("REQ-R10" in reason for reason in entry["reasons"])
    excluded = {item["requirement_id"]: item for item in artifact["traceability_scope"]["excluded_requirements"]}
    assert excluded["REQ-R7"]["covered_by"].endswith("spec_validation_r7_adjacent_reqlinked.json")
    assert excluded["REQ-R10"]["covered_by"].endswith("spec_validation_r10_bool_boundary_candidate.json")
    rollup = artifact["requirements_rollup"]
    assert rollup["total"] == 9  # REQ-R7/REQ-R10 are scoped out of ymd2ord-only validation
    assert rollup.get("valid", 0) >= 4  # R2..R6 validated with solver-positive atoms
    assert rollup.get("not_established", 0) >= 4  # unlinked rows never silently pass


def test_negative_control_link_typo_fails_consumer_validation(tmp_path: Path, monkeypatch) -> None:
    """A typo'd atom link must fail consumer validation closed, never pass silently."""
    shutil.copytree(ROOT / "scripts", tmp_path / "scripts")
    shutil.copytree(ROOT / "scenarios" / "real_migration_ymd2ord", tmp_path / "scenarios" / "real_migration_ymd2ord")
    fixture = tmp_path / "scenarios" / "real_migration_ymd2ord" / "agent_traceability.json"
    doc = json.loads(fixture.read_text(encoding="utf-8"))
    linked_req = next(r for r in doc["requirements"] if r["linked_clauses"])
    linked_req["linked_clauses"][0]["atom"] = "ymd2ord_epoch_dya"
    fixture.write_text(json.dumps(doc), encoding="utf-8")
    agent_repo = ROOT.parent / "mumei-agent"
    if agent_repo.is_dir():
        monkeypatch.setenv("MUMEI_AGENT_REPO", str(agent_repo))
    for suffix in ("release", "debug"):
        binary = ROOT.parent / "mumei" / "target" / suffix / "mumei"
        if binary.is_file():
            monkeypatch.setenv("MUMEI_BIN", str(binary))
            break
    spec = importlib.util.spec_from_file_location(
        "verify_ymd2ord_evidence_copy", tmp_path / "scripts" / "verify_ymd2ord_evidence.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    result = module.validate_agent_spec_quality(tmp_path)
    if result["status"] == "not_established":
        pytest.skip("solver or sibling checkout unavailable in this environment")
    assert result["status"] == "failed"
    assert "ymd2ord_epoch_dya" in result["detail"]


def test_negative_control_non_curated_provenance_fails_closed(tmp_path: Path, monkeypatch) -> None:
    """Mined or LLM-only provenance must never read as curated evidence."""
    shutil.copytree(ROOT / "scripts", tmp_path / "scripts")
    shutil.copytree(ROOT / "scenarios" / "real_migration_ymd2ord", tmp_path / "scenarios" / "real_migration_ymd2ord")
    fixture = tmp_path / "scenarios" / "real_migration_ymd2ord" / "agent_traceability.json"
    doc = json.loads(fixture.read_text(encoding="utf-8"))
    doc["provenance"]["kind"] = "llm-mined"
    fixture.write_text(json.dumps(doc), encoding="utf-8")
    agent_repo = ROOT.parent / "mumei-agent"
    if agent_repo.is_dir():
        monkeypatch.setenv("MUMEI_AGENT_REPO", str(agent_repo))
    for suffix in ("release", "debug"):
        binary = ROOT.parent / "mumei" / "target" / suffix / "mumei"
        if binary.is_file():
            monkeypatch.setenv("MUMEI_BIN", str(binary))
            break
    spec = importlib.util.spec_from_file_location(
        "verify_ymd2ord_evidence_copy2", tmp_path / "scripts" / "verify_ymd2ord_evidence.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    result = module.validate_agent_spec_quality(tmp_path)
    if result["status"] == "not_established":
        pytest.skip("solver or sibling checkout unavailable in this environment")
    assert result["status"] == "failed"
    assert "agent_authored_fixture" in result["detail"]


# --- epoch ordinal refinement evidence (mumei-demo#495) ---------------------

BEFORE_TRACE = FIXTURE / "agent_traceability_before_epoch_refinement.json"
REVIEW = FIXTURE / "epoch_ordinal_refinement_review.json"


def _copy_refinement_tree(tmp_path: Path) -> Path:
    root = copy_consumer_tree(tmp_path)
    return root


def _load_refinement_module():
    return load_rechecker()


def test_epoch_refinement_chain_is_machine_checkable_and_unreviewed():
    before = json.loads(BEFORE_TRACE.read_text(encoding="utf-8"))
    after = json.loads(TRACE_FIXTURE.read_text(encoding="utf-8"))
    review = json.loads(REVIEW.read_text(encoding="utf-8"))
    assert before["schema"] == "mumei-agent.requirement-traceability/v1"
    assert before["provenance"]["kind"] == "agent_authored_fixture"
    assert "reconstruction" in before["provenance"]["note"].lower(), "retrospective reconstruction disclosure must remain explicit"
    assert all(req["approval"]["state"] == "unreviewed" for req in before["requirements"])
    assert after["revision"]["number"] == 2
    assert after["revision"]["parent_revision"] == 1
    assert review["schema"] == "mumei-agent.spec-refinement-review/v1"
    entries = {entry["requirement_id"]: entry for entry in review["refinements"]}
    assert len(entries) == 11
    modified = [rid for rid, entry in entries.items() if entry["change_type"] == "modified"]
    assert modified == ["REQ-R4"]
    r4 = entries["REQ-R4"]
    assert r4["weakening"] is True  # conservative possible-weakening flag, not a semantic weakening verdict
    assert r4["approval"] == {"state": "unreviewed"}
    assert "719162" in r4["before"]["linked_clauses"][0]["clause_text"]
    assert "719163" in r4["after"]["linked_clauses"][0]["clause_text"]
    assert "scenarios/real_migration_ymd2ord/mutation_controls.json" in r4["evidence_refs"]
    assert "not approval" in review["evidence_boundary"]
    assert "host semantic equivalence" in review["evidence_boundary"]
    module = _load_refinement_module()
    result = module.validate_epoch_refinement(ROOT)
    assert result["status"] == "established"
    assert result["edge_class"] == "finite_observation"


def test_epoch_refinement_edge_in_consumer_recheck():
    module = _load_refinement_module()
    report = module.recheck(ROOT)
    edge = next(edge for edge in report["edges"] if edge["name"] == "epoch_ordinal_refinement_chain_validation")
    assert edge["status"] == "established"
    assert edge["edge_class"] == "finite_observation"
    assert "not approval" in edge["detail"] or "refinement evidence" in edge["detail"]


def test_negative_control_refinement_linkage_typo_fails_closed(tmp_path):
    module = _load_refinement_module()
    root = _copy_refinement_tree(tmp_path)
    review_path = root / "scenarios" / "real_migration_ymd2ord" / "epoch_ordinal_refinement_review.json"
    review = json.loads(review_path.read_text(encoding="utf-8"))
    r4 = next(entry for entry in review["refinements"] if entry["requirement_id"] == "REQ-R4")
    r4["after"]["linked_clauses"][0]["clause_text"] = r4["after"]["linked_clauses"][0]["clause_text"].replace("719163", "719164")
    review_path.write_text(json.dumps(review), encoding="utf-8")
    result = module.validate_epoch_refinement(root)
    assert result["status"] == "failed"
    assert "after snapshot inconsistent" in result["detail"] or "corrected epoch constant" in result["detail"]


def test_negative_control_refinement_approval_laundering_fails_closed(tmp_path):
    module = _load_refinement_module()
    root = _copy_refinement_tree(tmp_path)
    review_path = root / "scenarios" / "real_migration_ymd2ord" / "epoch_ordinal_refinement_review.json"
    review = json.loads(review_path.read_text(encoding="utf-8"))
    r4 = next(entry for entry in review["refinements"] if entry["requirement_id"] == "REQ-R4")
    r4["approval"] = {"state": "human_reviewed"}
    review_path.write_text(json.dumps(review), encoding="utf-8")
    result = module.validate_epoch_refinement(root)
    assert result["status"] == "failed"
    assert "without actor" in result["detail"] or "must not claim review approval" in result["detail"]


def test_negative_control_silent_requirement_drop_fails_closed(tmp_path):
    module = _load_refinement_module()
    root = _copy_refinement_tree(tmp_path)
    review_path = root / "scenarios" / "real_migration_ymd2ord" / "epoch_ordinal_refinement_review.json"
    review = json.loads(review_path.read_text(encoding="utf-8"))
    review["refinements"] = [entry for entry in review["refinements"] if entry["requirement_id"] != "REQ-R7"]
    review_path.write_text(json.dumps(review), encoding="utf-8")
    result = module.validate_epoch_refinement(root)
    assert result["status"] == "failed"
    assert "cover exactly" in result["detail"]


def test_negative_control_missing_rationale_fails_closed(tmp_path):
    module = _load_refinement_module()
    root = _copy_refinement_tree(tmp_path)
    review_path = root / "scenarios" / "real_migration_ymd2ord" / "epoch_ordinal_refinement_review.json"
    review = json.loads(review_path.read_text(encoding="utf-8"))
    r4 = next(entry for entry in review["refinements"] if entry["requirement_id"] == "REQ-R4")
    del r4["rationale"]
    review_path.write_text(json.dumps(review), encoding="utf-8")
    result = module.validate_epoch_refinement(root)
    assert result["status"] == "failed"
    assert "lacks rationale" in result["detail"]


def test_negative_control_retrospective_provenance_cannot_be_hidden(tmp_path):
    module = _load_refinement_module()
    root = _copy_refinement_tree(tmp_path)
    before_path = root / "scenarios" / "real_migration_ymd2ord" / "agent_traceability_before_epoch_refinement.json"
    before = json.loads(before_path.read_text(encoding="utf-8"))
    before["provenance"]["note"] = "ordinary curation of the requirement rows"
    before_path.write_text(json.dumps(before), encoding="utf-8")
    result = module.validate_epoch_refinement(root)
    assert result["status"] == "failed"
    assert "retrospective reconstruction" in result["detail"]


def test_pack_pins_refinement_chain_as_non_adoption_evidence():
    pack = json.loads((FIXTURE / "evidence" / "pack.json").read_text(encoding="utf-8"))
    entries = {artifact["id"]: artifact for artifact in pack["artifacts"]}
    for artifact_id in (
        "epoch_refinement_before_traceability",
        "agent_fixture_traceability",
        "epoch_ordinal_refinement_review",
    ):
        assert artifact_id in entries
        assert entries[artifact_id]["adoption_evidence"] is False
    assert entries["epoch_ordinal_refinement_review"]["role"] == "specification_refinement_review"


def test_negative_control_malformed_approval_fails_without_crash(tmp_path):
    module = _load_refinement_module()
    root = _copy_refinement_tree(tmp_path)
    review_path = root / "scenarios" / "real_migration_ymd2ord" / "epoch_ordinal_refinement_review.json"
    review = json.loads(review_path.read_text(encoding="utf-8"))
    r4 = next(entry for entry in review["refinements"] if entry["requirement_id"] == "REQ-R4")
    r4["approval"] = "approved"
    review_path.write_text(json.dumps(review), encoding="utf-8")
    result = module.validate_epoch_refinement(root)
    assert result["status"] == "failed"
    assert "approval" in result["detail"]


def test_negative_control_malformed_traceability_links_fail_without_crash(tmp_path):
    module = _load_refinement_module()
    root = _copy_refinement_tree(tmp_path)
    before_path = root / "scenarios" / "real_migration_ymd2ord" / "agent_traceability_before_epoch_refinement.json"
    before = json.loads(before_path.read_text(encoding="utf-8"))
    r4 = next(entry for entry in before["requirements"] if entry["requirement_id"] == "REQ-R4")
    r4["linked_clauses"] = "not-a-list"
    before_path.write_text(json.dumps(before), encoding="utf-8")
    result = module.validate_epoch_refinement(root)
    assert result["status"] == "failed"
    assert "linked_clauses malformed" in result["detail"]


def test_negative_control_non_object_refinement_json_fails_without_crash(tmp_path):
    module = _load_refinement_module()
    root = _copy_refinement_tree(tmp_path)
    review_path = root / "scenarios" / "real_migration_ymd2ord" / "epoch_ordinal_refinement_review.json"
    review_path.write_text(json.dumps([]), encoding="utf-8")
    result = module.validate_epoch_refinement(root)
    assert result["status"] == "failed"
    assert "must be objects" in result["detail"]


def test_negative_control_non_string_boundary_fails_without_crash(tmp_path):
    module = _load_refinement_module()
    root = _copy_refinement_tree(tmp_path)
    review_path = root / "scenarios" / "real_migration_ymd2ord" / "epoch_ordinal_refinement_review.json"
    review = json.loads(review_path.read_text(encoding="utf-8"))
    review["evidence_boundary"] = None
    review_path.write_text(json.dumps(review), encoding="utf-8")
    result = module.validate_epoch_refinement(root)
    assert result["status"] == "failed"
    assert "evidence boundary" in result["detail"]


# --- producer edge-classification metadata (mumei-demo#500) -----------------

METADATA_MODULE = ROOT / "scripts" / "producer_edge_metadata.py"


def load_metadata_module():
    spec = importlib.util.spec_from_file_location("producer_edge_metadata", METADATA_MODULE)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def load_checker_module():
    spec = importlib.util.spec_from_file_location("ymd_checker_meta", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def write_pack_variant(tmp_path: Path, mutate) -> Path:
    pack = json.loads((FIXTURE / "evidence" / "pack.json").read_text(encoding="utf-8"))
    mutate(pack)
    target = tmp_path / "pack.json"
    target.write_text(json.dumps(pack), encoding="utf-8")
    return target


def test_metadata_agree_real_pack_passes(tmp_path):
    module = load_metadata_module()
    checker = load_checker_module()
    errors, notes = module.crosscheck_producer_metadata(
        FIXTURE / "evidence" / "pack.json", checker.EXPECTED_PRODUCER_CLASSES
    )
    assert errors == []
    assert notes == []  # every artifact claims exactly its honest class — agree, no notes


def test_metadata_absence_is_not_established_note_not_failure(tmp_path):
    module = load_metadata_module()
    checker = load_checker_module()

    def strip_all(pack):
        for artifact in pack["artifacts"]:
            artifact.pop("producer_classification", None)

    errors, notes = module.crosscheck_producer_metadata(
        write_pack_variant(tmp_path, strip_all), checker.EXPECTED_PRODUCER_CLASSES
    )
    assert errors == []
    assert any("not_established" in note for note in notes)


def test_metadata_agree_conservative_weaker_claim_passes_with_note(tmp_path):
    module = load_metadata_module()
    checker = load_checker_module()

    def weaken(pack):
        for artifact in pack["artifacts"]:
            if artifact["id"] == "mutation_control_matrix":
                artifact["producer_classification"] = "content_identity"

    errors, notes = module.crosscheck_producer_metadata(
        write_pack_variant(tmp_path, weaken), checker.EXPECTED_PRODUCER_CLASSES
    )
    assert errors == []
    assert any("agree_conservative" in note for note in notes)


def test_metadata_producer_overclaim_fails(tmp_path):
    module = load_metadata_module()
    checker = load_checker_module()

    def overclaim(pack):
        for artifact in pack["artifacts"]:
            if artifact["id"] == "verified_contract":
                artifact["producer_classification"] = "semantic_equality"

    errors, _ = module.crosscheck_producer_metadata(
        write_pack_variant(tmp_path, overclaim), checker.EXPECTED_PRODUCER_CLASSES
    )
    assert any("producer_overclaim" in error for error in errors)


def test_metadata_unknown_vocabulary_fails_closed(tmp_path):
    module = load_metadata_module()
    checker = load_checker_module()

    def unknown(pack):
        pack["artifacts"][0]["producer_classification"] = "host_semantic_equivalence"

    errors, _ = module.crosscheck_producer_metadata(
        write_pack_variant(tmp_path, unknown), checker.EXPECTED_PRODUCER_CLASSES
    )
    assert any("outside the pinned vocabulary" in error for error in errors)


def test_metadata_terminal_absence_class_as_positive_claim_fails(tmp_path):
    module = load_metadata_module()
    checker = load_checker_module()

    def terminal(pack):
        pack["artifacts"][0]["producer_classification"] = "not_established"

    errors, _ = module.crosscheck_producer_metadata(
        write_pack_variant(tmp_path, terminal), checker.EXPECTED_PRODUCER_CLASSES
    )
    assert any("terminal absence class" in error for error in errors)


def test_metadata_malformed_fails_closed(tmp_path):
    module = load_metadata_module()
    checker = load_checker_module()
    malformed = tmp_path / "pack.json"
    malformed.write_text("{not json", encoding="utf-8")
    errors, _ = module.crosscheck_producer_metadata(malformed, checker.EXPECTED_PRODUCER_CLASSES)
    assert errors and "malformed" in errors[0]

    def wrong_type(pack):
        pack["artifacts"][0]["producer_classification"] = 42

    errors2, _ = module.crosscheck_producer_metadata(
        write_pack_variant(tmp_path, wrong_type), checker.EXPECTED_PRODUCER_CLASSES
    )
    assert any("malformed" in error for error in errors2)


def test_metadata_vocabulary_drift_pinned_to_consumer_taxonomy():
    # The cross-check vocabulary IS the consumer taxonomy — imported, not copied.
    # If scripts/evidence_edges.py changes its class strings, the checker must
    # track that file (a taxonomy-version event), never drift silently.
    module = load_metadata_module()
    spec = importlib.util.spec_from_file_location(
        "evidence_edges_pin", ROOT / "scripts" / "evidence_edges.py"
    )
    taxonomy = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(taxonomy)
    assert module.EDGE_CLASSES == taxonomy.EDGE_CLASSES
    # strength ordering covers exactly the non-terminal classes, contract section 5
    assert set(module.STRENGTH_ORDER) == set(taxonomy.EDGE_CLASSES) - {"unsupported", "not_established"}
    assert module.STRENGTH_ORDER == [
        "assumed_correspondence",
        "producer_declared",
        "content_identity",
        "finite_observation",
        "translation_validation",
        "semantic_equality",
    ]


def test_metadata_expectations_cover_every_pack_artifact():
    checker = load_checker_module()
    pack = json.loads((FIXTURE / "evidence" / "pack.json").read_text(encoding="utf-8"))
    ids = {artifact["id"] for artifact in pack["artifacts"]}
    assert set(checker.EXPECTED_PRODUCER_CLASSES) == ids


def test_metadata_does_not_change_checker_verdict_or_pack_digests(tmp_path):
    # the metadata is additive: the golden-path verdict still passes and no
    # artifact digest, evidence tier, or adoption flag changed with it
    result = run_checker(tmp_path)
    assert result["status"] == "pass"
    assert result["errors"] == []
    pack = json.loads((FIXTURE / "evidence" / "pack.json").read_text(encoding="utf-8"))
    for artifact in pack["artifacts"]:
        assert artifact["edge_class"] == "content_identity"
    matrix = next(a for a in pack["artifacts"] if a["id"] == "mutation_control_matrix")
    assert matrix["adoption_evidence"] is False
    provenance = next(a for a in pack["artifacts"] if a["id"] == "generated_weak_true_true_provenance")
    assert provenance["adoption_evidence"] is False
    assert "producer_declared" in pack["producer_metadata_note"]


def test_metadata_overclaim_yields_verdict_errors(tmp_path):
    # an overclaiming pack produces cross-check errors, which the checker
    # merges into its verdict errors (errors.extend wiring)
    module = load_metadata_module()
    checker = load_checker_module()

    def overclaim(pack):
        for artifact in pack["artifacts"]:
            artifact["producer_classification"] = "translation_validation"

    variant = write_pack_variant(tmp_path, overclaim)
    errors, _ = module.crosscheck_producer_metadata(variant, checker.EXPECTED_PRODUCER_CLASSES)
    assert errors  # every artifact overclaims — cross-check is the verdict input


# --- producer taxonomy-version emission (mumei-demo#506) ---------------------


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_real_pack_emits_version_matching_shared_derivation() -> None:
    meta = load_module("producer_edge_metadata", ROOT / "scripts" / "producer_edge_metadata.py")
    pack = json.loads((FIXTURE / "evidence" / "pack.json").read_text(encoding="utf-8"))
    assert pack["producer_metadata_taxonomy_version"] == meta.producer_metadata_taxonomy_version()


def test_version_validation_passes_on_real_pack() -> None:
    meta = load_module("producer_edge_metadata", ROOT / "scripts" / "producer_edge_metadata.py")
    assert meta.validate_emitted_taxonomy_version(FIXTURE / "evidence" / "pack.json") == []


def test_version_drift_fails_ymd2ord_checker_end_to_end(tmp_path, monkeypatch) -> None:
    """end-to-end: a drifted taxonomy version fails the ymd2ord golden-path CLI."""
    copied = tmp_path / "fixture"
    shutil.copytree(FIXTURE, copied)
    pack_path = copied / "evidence" / "pack.json"
    pack = json.loads(pack_path.read_text(encoding="utf-8"))
    pack["producer_metadata_taxonomy_version"] = "consumer-taxonomy-sha256:0000000000000000"
    pack_path.write_text(json.dumps(pack), encoding="utf-8")
    checker = load_module("check_ymd2ord_golden_path", SCRIPT)
    monkeypatch.setattr(checker, "FIXTURE", copied)
    monkeypatch.setattr(checker, "REQUIREMENTS", copied / "requirements.json")
    monkeypatch.setattr(checker, "MM", copied / "mumei" / "ymd2ord.mm")
    monkeypatch.setattr(sys, "argv", ["check_ymd2ord_golden_path.py"])
    assert checker.main() == 1


def test_version_does_not_upgrade_ymd2ord_evidence() -> None:
    """additive emission only: the pack's stated producer/consumer boundaries and
    per-artifact classifications are untouched."""
    pack = json.loads((FIXTURE / "evidence" / "pack.json").read_text(encoding="utf-8"))
    assert "do not establish host semantic equivalence" in pack["producer_boundary"]
    assert "content identity" in pack["consumer_recheck_boundary"]
    classes = {a["id"]: a.get("producer_classification") for a in pack["artifacts"]}
    assert classes["mutation_control_matrix"] == "finite_observation"
    assert classes["verified_contract"] == "content_identity"


# --- validation transition evidence live-ification (mumei-demo#508) ----------

BEFORE_VALIDATION = FIXTURE / "spec_validation_before_epoch_refinement.json"
AFTER_VALIDATION = FIXTURE / "spec_validation_after_epoch_refinement.json"
REVIEW = FIXTURE / "epoch_ordinal_refinement_review.json"


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_validation_artifacts_exist_with_valid_schema() -> None:
    for path in (BEFORE_VALIDATION, AFTER_VALIDATION):
        doc = load_json(path)
        assert doc["schema"] == "mumei-agent.spec-validation/v1"
        assert isinstance(doc["atoms"], list) and len(doc["atoms"]) == 3
        for atom in doc["atoms"]:
            assert atom["status"] in {"valid", "warning", "invalid", "unknown", "not_checkable"}


def test_before_validation_is_honestly_labeled_historical_reconstruction() -> None:
    before = load_json(BEFORE_VALIDATION)
    prov = before["validation_provenance"]
    assert prov["kind"] == "historical_reconstruction"
    assert "not the byte-original historical artifact" in prov["note"]
    assert "no approval" in prov["note"] or "approval" in prov["note"]
    after = load_json(AFTER_VALIDATION)
    assert after["validation_provenance"]["kind"] == "contemporaneous"


def test_before_spec_reconstruction_is_exactly_the_constant_substitution() -> None:
    """the reconstructed before-spec differs from the current spec only in the
    epoch constant — verification that the reconstruction is minimal and honest."""
    current = (FIXTURE / "mumei" / "ymd2ord.mm").read_text(encoding="utf-8")
    reconstructed = current.replace("719163", "719162")
    assert current.count("719163") == 2  # ensures + body, consistency pair
    # the reconstruction must be a valid spec text differing in exactly the constant
    assert reconstructed.count("719162") == 2
    assert "719162" not in current


def test_transitions_block_established_and_consistent_with_artifacts() -> None:
    review = load_json(REVIEW)
    block = review["validation_transitions"]
    assert block["status"] == "established"
    before = {a["atom"]: a for a in load_json(BEFORE_VALIDATION)["atoms"]}
    after = {a["atom"]: a for a in load_json(AFTER_VALIDATION)["atoms"]}
    assert block["summary"]["total_atoms"] == len(block["atom_transitions"])
    # every transition entry honestly reflects the actual before/after statuses
    for entry in block["atom_transitions"]:
        atom_name = entry["atom"]
        assert before[atom_name]["status"] == entry["before_status"]
        assert after[atom_name]["status"] == entry["after_status"]
        # unchanged statuses must classify as unchanged / no_positive_evidence_unchanged
        if entry["before_status"] == entry["after_status"]:
            positive = {"valid", "warning", "invalid"}
            expected = "unchanged" if entry["before_status"] in positive else "no_positive_evidence_unchanged"
            assert entry["classifications"] == [expected]
    # the honest headline: epoch correction changed no validation status
    counts = block["summary"]["classification_counts"]
    assert counts == {"unchanged": 3}


def test_transitions_block_carries_no_approval_laundering() -> None:
    review = load_json(REVIEW)
    def contains_approval(obj) -> bool:
        if isinstance(obj, dict):
            return "approval" in obj or any(contains_approval(v) for v in obj.values())
        if isinstance(obj, list):
            return any(contains_approval(v) for v in obj)
        return False
    assert not contains_approval(review["validation_transitions"])
    # and refinement approvals are not retroactively fabricated
    for entry in review["refinements"]:
        assert entry["approval"]["state"] in {"unreviewed", "human_reviewed", "rejected"}
        if entry["approval"]["state"] != "unreviewed":
            assert entry["approval"].get("actor")


def test_transitions_trust_boundary_forbids_correctness_inference() -> None:
    review = load_json(REVIEW)
    boundary = review["validation_transitions"].get("trust_boundary", "")
    assert "internal specification-quality transition evidence only" in boundary
    assert "not approval" in boundary
    # README documents that validation cannot see semantic correctness of the constant
    readme = (FIXTURE / "README.md").read_text(encoding="utf-8")
    assert "validation cannot see" in readme


def test_validation_artifacts_pinned_in_pack() -> None:
    import hashlib
    pack = load_json(FIXTURE / "evidence" / "pack.json")
    ids = {a["id"] for a in pack["artifacts"]}
    assert "spec_validation_before_epoch_refinement" in ids
    assert "spec_validation_after_epoch_refinement" in ids
    for artifact in pack["artifacts"]:
        actual = hashlib.sha256((ROOT / artifact["path"]).read_bytes()).hexdigest()
        assert actual == artifact["sha256"], artifact["id"]
        if artifact["id"].startswith("spec_validation"):
            # conservative byte-pinning: no stronger claim than content identity
            assert artifact["producer_classification"] == "content_identity"


def test_fabricated_transition_improvement_detectable_by_consistency() -> None:
    """negative control logic: if the producer claimed contradiction_fixed where
    statuses are unchanged, the consistency relation breaks — pin the invariant."""
    review = load_json(REVIEW)
    block = review["validation_transitions"]
    for entry in block["atom_transitions"]:
        if "contradiction_fixed" in entry["classifications"]:
            assert entry["before_status"] == "invalid" and entry["after_status"] == "valid"
        if "contradiction_introduced" in entry["classifications"]:
            assert entry["after_status"] == "invalid" and entry["before_status"] != "invalid"
        if "atom_added" in entry["classifications"]:
            assert entry["before_status"] is None
        if "atom_removed" in entry["classifications"]:
            assert entry["after_status"] is None


def _sha256_bytes(data: bytes) -> str:
    import hashlib
    return hashlib.sha256(data).hexdigest()


def test_refinement_generator_attribution_is_agent_honest():
    """#530: the retrospective reconstruction was agent-generated — no artifact
    may attribute it to a reviewer. regression scan for the inflated string."""
    inflated = "retrospective reviewer reconstruction"

    def count_inflated(obj):
        """structural occurrence count of the inflated attribution in any JSON value."""
        if isinstance(obj, dict):
            return sum(count_inflated(v) for v in obj.values())
        if isinstance(obj, list):
            return sum(count_inflated(v) for v in obj)
        if isinstance(obj, str):
            return obj.count(inflated)
        return 0

    for name in (
        "agent_traceability.json",
        "agent_traceability_before_epoch_refinement.json",
        "epoch_ordinal_refinement_review.json",
    ):
        doc = json.loads((FIXTURE / name).read_text(encoding="utf-8"))
        correction = doc.get("attribution_correction") or doc.get("provenance", {}).get("attribution_correction") or {}
        correction_value = correction.get("previous_attribution", "")
        total = count_inflated(doc)
        inside_record = correction_value.count(inflated)
        assert total == inside_record == 1, (
            f"{name}: inflated string must appear exactly once and only as the correction record's "
            f"previous_attribution value (total={total}, in record={inside_record})"
        )
    after = json.loads((FIXTURE / "agent_traceability.json").read_text(encoding="utf-8"))
    before = json.loads((FIXTURE / "agent_traceability_before_epoch_refinement.json").read_text(encoding="utf-8"))
    review = json.loads((FIXTURE / "epoch_ordinal_refinement_review.json").read_text(encoding="utf-8"))
    for generator in (
        after["revision"]["generator"],
        before["revision"]["generator"],
        review["generator"],
    ):
        assert generator == "agent-generated retrospective reconstruction for mumei-demo#495"
        assert "reviewer" not in generator


def test_attribution_correction_is_documented_not_silent():
    """the correction itself must be explicitly recorded in each artifact —
    silent byte changes to digest-pinned evidence would be history rewriting."""
    correction_paths = []
    after = json.loads((FIXTURE / "agent_traceability.json").read_text(encoding="utf-8"))
    before = json.loads((FIXTURE / "agent_traceability_before_epoch_refinement.json").read_text(encoding="utf-8"))
    review = json.loads((FIXTURE / "epoch_ordinal_refinement_review.json").read_text(encoding="utf-8"))
    correction_paths = [
        after["provenance"].get("attribution_correction"),
        before["provenance"].get("attribution_correction"),
        review.get("attribution_correction"),
    ]
    for correction in correction_paths:
        assert correction is not None, "correction must be documented in the artifact itself"
        assert correction["previous_attribution"] == "retrospective reviewer reconstruction for mumei-demo#495"
        assert "never silently" in correction["reason"]
        assert correction.get("issue") == "mumei-demo#530"


def test_attribution_correction_implies_no_human_review():
    """the corrected attribution must not smuggle human-review implications back in."""
    review = json.loads((FIXTURE / "epoch_ordinal_refinement_review.json").read_text(encoding="utf-8"))
    generator = review["generator"]
    for token in ("human", "reviewer", "approved", "curated"):
        assert token not in generator.lower()
    # the correction record mentions the previous string only as history
    reason = review["attribution_correction"]["reason"]
    assert "no recorded event supports" in reason


def test_pack_digests_match_corrected_artifact_bytes():
    """digest binding: every pack entry pinning a corrected artifact must match
    the corrected bytes — a stale pin would silently decouple evidence."""
    pack = json.loads((FIXTURE / "evidence" / "pack.json").read_text(encoding="utf-8"))
    pinned = {
        "epoch_refinement_before_traceability": "agent_traceability_before_epoch_refinement.json",
        "agent_fixture_traceability": "agent_traceability.json",
        "epoch_ordinal_refinement_review": "epoch_ordinal_refinement_review.json",
    }
    entries = {artifact["id"]: artifact for artifact in pack["artifacts"]}
    for artifact_id, filename in pinned.items():
        entry = entries[artifact_id]
        actual = _sha256_bytes((FIXTURE / filename).read_bytes())
        pin = entry.get("sha256") or entry.get("digest", "").replace("sha256:", "")
        assert pin == actual, f"{artifact_id}: pack digest does not match corrected artifact bytes"


def test_reqlinked_provenance_input_pins_r7_application_chain_state():
    """The historical R7 support artifact pins the exact post-R7/pre-R10
    traceability byte-state; later disclosed applications do not make it stale."""
    reqlinked = json.loads((FIXTURE / "spec_validation_after_epoch_refinement_reqlinked.json").read_text(encoding="utf-8"))
    pin = reqlinked["validation_provenance"]["inputs"]["traceability"]["sha256"]
    r7_after = ROOT / "proofs" / "human-decision-application" / "ymd2ord-r7-formalization" / "traceability.after.json"
    actual = _sha256_bytes(r7_after.read_bytes())
    assert pin == actual, "reqlinked traceability input pin no longer matches the disclosed R7 application state"
    # the pin path must still be the stable relative form
    assert reqlinked["validation_provenance"]["inputs"]["traceability"]["path"] == "scenarios/real_migration_ymd2ord/agent_traceability.json"


def test_validation_transition_content_preserved():
    """correction touched attribution only — validation transitions, solver
    evidence and refinement rows must be unchanged in structure and content."""
    review = json.loads((FIXTURE / "epoch_ordinal_refinement_review.json").read_text(encoding="utf-8"))
    transitions = review["validation_transitions"]
    assert isinstance(transitions, dict) and len(transitions) >= 1
    # rows are structurally intact; changed rows keep their mandatory rationale
    for entry in review["refinements"]:
        assert "before" in entry and "after" in entry
        if entry.get("change_type") != "unchanged":
            assert entry.get("rationale"), f"{entry.get('requirement_id')}: changed row must keep its rationale"
    r4 = next(e for e in review["refinements"] if e["requirement_id"] == "REQ-R4")
    assert r4.get("rationale") and r4.get("evidence_refs") and "weakening" in r4
    # boundary text untouched — the conditional human-decision language stays
    assert "not approval" in review["evidence_boundary"]


def test_correction_adds_no_approval_upgrade():
    """approval rows stay uniformly unreviewed — attribution correction is not
    a review event and upgrades nothing."""
    for name in ("agent_traceability.json", "agent_traceability_before_epoch_refinement.json"):
        doc = json.loads((FIXTURE / name).read_text(encoding="utf-8"))
        states = {req.get("approval", {}).get("state", "unreviewed") for req in doc["requirements"]}
        assert states == {"unreviewed"}, f"{name}: approval states {states} — correction must not upgrade"


def test_no_unqualified_reviewed_wording_across_lanes_v1():
    # regression scan for the #528 relabeling event: no artifact in any migration lane
    # may use "reviewed" in a way that implies a human review happened — none did.
    # honest phrases are stripped FIRST, then any surviving "reviewed" is a violation:
    # line-level exclusion would miss inflation hiding beside honest vocabulary on the
    # same line (the "reviewed ordinal arithmetic" miss in the first iteration of this PR)
    import pathlib
    import re
    honest_patterns = (
        r"needs_review", r"unreviewed", r"previous_attribution", r"previous_kind",
        r"no recorded human review\w*", r"never (?:human-)?reviewed", r"not reviewed",
        r"without (?:a )?review", r"no reviewed end-to-end fixture", r"relabeling_event",
        r"pending domain review", r"externally reviewed refinement decision", r"re-reviewed",
    )
    root = pathlib.Path(__file__).resolve().parent.parent
    violations = []
    for lane in ("real_migration_easter3", "real_migration_payment_ledger", "real_migration_ymd2ord"):
        for f in (root / "scenarios" / lane).rglob("*"):
            if not f.is_file() or f.suffix not in (".json", ".md"):
                continue
            for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                stripped = line
                for pat in honest_patterns:
                    stripped = re.sub(pat, "", stripped, flags=re.IGNORECASE)
                if "reviewed" in stripped:
                    violations.append(f"{f.name}:{i}: {line.strip()[:100]}")
    assert not violations, "unqualified 'reviewed' implies a human review that never happened:\n" + "\n".join(violations)


def test_pack_artifact_id_is_verified_not_reviewed_v1():
    pack = json.loads((FIXTURE / "evidence" / "pack.json").read_text(encoding="utf-8"))
    ids = [a["id"] for a in pack["artifacts"]]
    assert "verified_contract" in ids
    assert "reviewed_contract" not in ids, "artifact id must state only machine-established qualities"
