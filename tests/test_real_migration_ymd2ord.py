from __future__ import annotations

import json
import os
import shutil
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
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
    assert statuses["R7"] == "unformalized"
    assert statuses["R9"] == "rejected"
    assert statuses["R11"] == "needs_review"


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


def test_reviewed_contract_is_non_vacuous_and_epoch_constant_is_correct():
    text = MM.read_text(encoding="utf-8")
    assert "requires: true" not in text
    assert "ensures: true" not in text
    assert "719163" in text
    assert "719162" not in text
    assert "atom ymd2ord_epoch_day" in text
    assert "year >= 1970 && year <= 9999" in text


@requires_mumei
def test_reviewed_contract_verifies(tmp_path):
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
    assert len(pack["artifacts"]) == 5
    for artifact in pack["artifacts"]:
        actual = hashlib.sha256((ROOT / artifact["path"]).read_bytes()).hexdigest()
        assert actual == artifact["sha256"]
        assert artifact["edge_class"] == "content_identity"
    provenance = next(artifact for artifact in pack["artifacts"] if artifact["id"] == "generated_weak_true_true_provenance")
    assert provenance["role"] == "provenance_only"
    assert provenance["adoption_evidence"] is False
