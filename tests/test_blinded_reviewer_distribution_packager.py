"""Synthetic positive/negative tests for blinded reviewer distribution packaging."""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import package_blinded_reviewer_distribution as pkg
import t7c2_blinded_packets as t7
import track_a_adjudication as ta


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def _commit_all(repo: Path) -> str:
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "fixture")
    return _git(repo, "rev-parse", "HEAD")


def _write_json(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pkg.canonical_json_bytes(doc))


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _track_fixture_inputs(tmp_path: Path) -> tuple[Path, Path]:
    proof = tmp_path / "proof"
    repo_root = tmp_path / "project"
    (repo_root / "src").mkdir(parents=True)
    (repo_root / "LICENSE").write_text("MIT License\n", encoding="utf-8")
    (repo_root / "src" / "foo.py").write_text("def foo(x):\n    return x\n", encoding="utf-8")
    (repo_root / "src" / "bar.py").write_text("def bar(x):\n    return x + 1\n", encoding="utf-8")
    _git(repo_root, "init", "-q")
    _git(repo_root, "config", "user.email", "fixture@example.invalid")
    _git(repo_root, "config", "user.name", "Fixture")
    commit_sha = _commit_all(repo_root)
    findings = [
        {
            "schema": "mumei.audit-findings/v1",
            "category": "code",
            "severity": "error",
            "confidence": "medium",
            "verification_basis": "deterministic-static-analysis",
            "evidence_tier": "verified_defect_evidence",
            "message": "Python function `fixture_leak_probe` discards an error return",
            "source_file": "/tmp/project/src/foo.py",
            "line": None,
            "triage_bucket": "code_review",
            "fingerprint": "f" * 64,
        }
    ]
    _write_json(proof / "fixture.audit.json", {"success": True, "findings": findings})
    _write_json(proof / "fixture.sarif.json", {"version": "2.1.0", "runs": [{"results": []}]})
    manifest = {
        "schema": "mumei-demo.track-a-oss-corpus-manifest/v0",
        "lane": "deterministic_static_lane_no_llm",
        "llm_calls_permitted": False,
        "preregistration": "docs/analysis/2026-12-08-oss-audit-and-human-review-t7c2-preregistration.md",
        "runs": [
            {
                "audit_json": "fixture.audit.json",
                "audit_json_sha256": ta.sha256_file(proof / "fixture.audit.json"),
                "sarif_json": "fixture.sarif.json",
                "sarif_json_sha256": ta.sha256_file(proof / "fixture.sarif.json"),
                "commit_sha": commit_sha,
                "file_count": 2,
                "files": ["src/foo.py", "src/bar.py"],
                "language": "python",
                "repo": "example/project",
                "run_id": "fixture",
                "target_glob": "src/*.py",
                "url": "https://example.invalid/project",
            }
        ],
        "target_code_executed": False,
        "toolchain": {"mumei_agent_commit_sha": "1" * 40, "mumei_commit_sha": "2" * 40},
        "total_files": 2,
        "total_repositories": 1,
    }
    _write_json(proof / "corpus_manifest.json", manifest)
    _write_json(proof / "triage_verdicts.json", {"schema": "mumei-demo.track-a-oss-triage/v0", "verdicts": []})
    return proof, repo_root


@pytest.fixture(scope="module")
def track_base(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("track-packager-base")
    proof, repo_root = _track_fixture_inputs(root)
    output = root / "out"
    assert ta.main(
        [
            "generate-packets",
            "--proof-dir",
            str(proof),
            "--repo-source",
            f"example/project={repo_root}",
            "--output-dir",
            str(output),
            "--salt",
            "ab" * 32,
        ]
    ) == 0
    return output


@pytest.fixture()
def track_input(track_base: Path, tmp_path: Path) -> Path:
    dest = tmp_path / "input"
    shutil.copytree(track_base, dest)
    manifest_path = dest / "coordinator" / "manifest.json"
    answer_path = dest / "coordinator" / "answer-key.json"
    manifest = _load_json(manifest_path)
    answer = _load_json(answer_path)
    proof_dest = tmp_path / "proof"
    shutil.copytree(Path(manifest["proof_dir"]), proof_dest)
    manifest["proof_dir"] = str(proof_dest)
    answer["proof_dir"] = str(proof_dest)
    _write_json(answer_path, answer)
    manifest["answer_key_sha256"] = hashlib.sha256(answer_path.read_bytes()).hexdigest()
    _write_json(manifest_path, manifest)
    return dest


@pytest.fixture(scope="module")
def t7_base(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    root = tmp_path_factory.mktemp("t7-packager-base")
    out = root / "bundle"
    answer = root / "answer.json"
    t7.write_blinded_bundle(out, answer_key_path=answer)
    return out, answer


@pytest.fixture()
def t7_input(t7_base: tuple[Path, Path], tmp_path: Path) -> tuple[Path, Path]:
    source, source_answer = t7_base
    dest = tmp_path / "input"
    answer = tmp_path / "answer.json"
    shutil.copytree(source, dest)
    shutil.copy2(source_answer, answer)
    return dest, answer


def _z3_backed_external_cohort() -> tuple[t7.CohortCase, ...]:
    out: list[t7.CohortCase] = []
    for case in t7.DEFAULT_COHORT:
        relation = "weakening" if case.strength_relation == "vacuous" else case.strength_relation
        vacuous = case.strength_relation == "vacuous"
        out.append(
            dataclasses.replace(
                case,
                strength_relation=relation,
                z3_strength_report={
                    "solver_engine": "z3",
                    "z3_version": "5.4.1-test",
                    "comparison_schema": "mumei-agent.spec-strength/v1",
                    "relation": relation,
                    "weakening_detected": relation in ("weakening", "incomparable"),
                    "vacuity_detected": vacuous,
                    "before_requires_satisfiable": True,
                    "after_requires_satisfiable": not vacuous,
                    "contract_satisfiable": not vacuous,
                    "before_spec_sha256": hashlib.sha256(case.before_contract.encode()).hexdigest(),
                    "after_spec_sha256": hashlib.sha256(case.after_contract.encode()).hexdigest(),
                    "raw_report_sha256": hashlib.sha256((case.case_key + ":raw").encode()).hexdigest(),
                    "reasons": ["unit-test Z3-shaped fixture"],
                    "checks": {
                        "after_requires_satisfiable": not vacuous,
                        "after_contract_satisfiable": not vacuous,
                        "after_contract_realizable": not vacuous,
                        "before_requires_satisfiable": True,
                        "before_ensures_tautological": False,
                        "after_ensures_tautological": False,
                        "req_before_implies_after": False,
                        "req_after_implies_before": True,
                        "ens_after_implies_before_on_after_req": True,
                        "ens_before_implies_after_on_after_req": True,
                    },
                    "interpretation_ceiling": "unit-test fixture",
                },
            )
        )
    return tuple(out)


def _write_t7_production_shape(tmp_path: Path) -> tuple[Path, Path]:
    out = tmp_path / "production-input"
    answer = tmp_path / "production-answer.json"
    t7.write_blinded_bundle(
        out,
        answer_key_path=answer,
        cohort=_z3_backed_external_cohort(),
        salt="ab" * 16,
        rehearsal_only=False,
    )
    return out, answer


def _run_packager(
    tmp_path: Path,
    workflow: str,
    input_dir: Path,
    *,
    answer_key: Path | None = None,
    allow_rehearsal: bool = False,
    inventory: bool = False,
    name: str = "out",
    extra_args: list[str] | None = None,
) -> tuple[int, Path, Path, Path]:
    zip_path = tmp_path / f"{name}.zip"
    report_path = tmp_path / f"{name}-report.json"
    inventory_path = tmp_path / f"{name}-inventory.json"
    argv = [
        "package",
        "--workflow",
        workflow,
        "--input-dir",
        str(input_dir),
        "--output-zip",
        str(zip_path),
        "--report-out",
        str(report_path),
    ]
    if answer_key is not None:
        argv.extend(["--answer-key", str(answer_key)])
    if allow_rehearsal:
        argv.append("--allow-rehearsal")
    if inventory:
        argv.extend(["--private-inventory-out", str(inventory_path)])
    argv.extend(extra_args or [])
    return pkg.main(argv), zip_path, report_path, inventory_path


def _first_track_packet(input_dir: Path) -> Path:
    return sorted((input_dir / "reviewer" / "packets").glob("*.json"))[0]


def _first_t7_packet(input_dir: Path) -> Path:
    return sorted((input_dir / "packets").glob("*.json"))[0]


def _resign_track_packet(input_dir: Path, packet_path: Path) -> None:
    packet_id = packet_path.stem
    packet_sha = hashlib.sha256(packet_path.read_bytes()).hexdigest()
    manifest_path = input_dir / "coordinator" / "manifest.json"
    answer_path = input_dir / "coordinator" / "answer-key.json"
    manifest = _load_json(manifest_path)
    answer = _load_json(answer_path)
    for entry in manifest["packets"]:
        if entry["packet_id"] == packet_id:
            entry["packet_sha256"] = packet_sha
    for unit in answer["units"]:
        if unit["packet_id"] == packet_id:
            unit["packet_sha256"] = packet_sha
    _write_json(answer_path, answer)
    manifest["answer_key_sha256"] = hashlib.sha256(answer_path.read_bytes()).hexdigest()
    _write_json(manifest_path, manifest)


def _resign_t7_packet(input_dir: Path, packet_path: Path) -> None:
    packet_id = packet_path.stem
    packet_sha = hashlib.sha256(packet_path.read_bytes()).hexdigest()
    manifest_path = input_dir / "packets_manifest.json"
    manifest = _load_json(manifest_path)
    for entry in manifest["packets"]:
        if entry["packet_id"] == packet_id:
            entry["sha256"] = packet_sha
    _write_json(manifest_path, manifest)


def test_track_a_generated_shape_packages_deterministically_with_digest_inventory(track_input: Path, tmp_path: Path) -> None:
    rc, zip_path, report_path, inventory_path = _run_packager(
        tmp_path, "track-a", track_input, inventory=True, name="first"
    )
    assert rc == 0
    zip_bytes = zip_path.read_bytes()
    report = _load_json(report_path)
    assert report["schema"] == pkg.SCHEMA_REPORT
    assert report["zip"]["sha256"] == hashlib.sha256(zip_bytes).hexdigest()
    assert report["zip"]["bytes"] == len(zip_bytes)
    assert report["zip"]["file_count"] == 3
    assert len(report["files"]) == 3
    with zipfile.ZipFile(zip_path) as archive:
        names = archive.namelist()
        assert names == sorted(names)
        assert names[0] == "blinded-verdicts-template.json"
        assert sum(name.startswith("packets/") for name in names) == 2
        assert all("answer" not in name and "coordinator" not in name for name in names)
        assert {(info.date_time, info.create_system, info.external_attr >> 16, info.compress_type) for info in archive.infolist()} == {
            ((1980, 1, 1, 0, 0, 0), 0, 0o444, zipfile.ZIP_STORED)
        }
    inventory_bytes = inventory_path.read_bytes()
    inventory = json.loads(inventory_bytes)
    assert inventory["schema"] == pkg.SCHEMA_PRIVATE_INVENTORY
    assert len(inventory["excluded_private_artifacts"]) == 3
    assert stat.S_IMODE(inventory_path.stat().st_mode) == 0o600
    forbidden_private_strings = ["ab" * 32, "f" * 64, "fixture_leak_probe"]
    for payload in (zip_bytes, report_path.read_bytes(), inventory_bytes):
        for private in forbidden_private_strings:
            assert private.encode() not in payload

    rc2, zip2, _, _ = _run_packager(tmp_path, "track-a", track_input, name="second")
    assert rc2 == 0
    assert zip2.read_bytes() == zip_bytes


def test_t7c2_rehearsal_fixture_packages_only_with_explicit_allow(t7_input: tuple[Path, Path], tmp_path: Path) -> None:
    input_dir, answer = t7_input
    rc, _, _, _ = _run_packager(tmp_path, "t7c2", input_dir, answer_key=answer, name="blocked")
    assert rc == 2

    rc, zip_path, report_path, inventory_path = _run_packager(
        tmp_path,
        "t7c2",
        input_dir,
        answer_key=answer,
        allow_rehearsal=True,
        inventory=True,
        name="allowed",
    )
    assert rc == 0
    report = _load_json(report_path)
    assert report["workflow_details"]["rehearsal_only"] is True
    assert report["zip"]["file_count"] == 13
    with zipfile.ZipFile(zip_path) as archive:
        assert "verdict_sheet_template.json" in archive.namelist()
        assert all(name != "packets_manifest.json" for name in archive.namelist())
    inventory = json.loads(inventory_path.read_bytes())
    assert len(inventory["excluded_private_artifacts"]) == 2


def test_rejects_answer_key_file_inside_reviewer_packet_directory(track_input: Path, tmp_path: Path) -> None:
    shutil.copy2(
        track_input / "coordinator" / "answer-key.json",
        track_input / "reviewer" / "packets" / "answer-key.json",
    )
    rc, _, _, _ = _run_packager(tmp_path, "track-a", track_input)
    assert rc == 2


def test_rejects_t7_answer_key_inside_reviewer_packet_directory(t7_input: tuple[Path, Path], tmp_path: Path) -> None:
    input_dir, answer = t7_input
    shutil.copy2(answer, input_dir / "packets" / "answer_key.json")
    rc, _, _, _ = _run_packager(tmp_path, "t7c2", input_dir, answer_key=answer, allow_rehearsal=True)
    assert rc == 2


def test_rejects_expected_verdict_key_in_t7_packet(t7_input: tuple[Path, Path], tmp_path: Path) -> None:
    input_dir, answer = t7_input
    packet_path = _first_t7_packet(input_dir)
    packet = _load_json(packet_path)
    packet["expected_verdict"] = "approve_spec_change"
    _write_json(packet_path, packet)
    _resign_t7_packet(input_dir, packet_path)
    rc, _, _, _ = _run_packager(tmp_path, "t7c2", input_dir, answer_key=answer, allow_rehearsal=True)
    assert rc == 2


def test_rejects_producer_triage_key_in_track_packet(track_input: Path, tmp_path: Path) -> None:
    packet_path = _first_track_packet(track_input)
    packet = _load_json(packet_path)
    packet["producer_triage"] = {"verdict": "false_positive"}
    _write_json(packet_path, packet)
    _resign_track_packet(track_input, packet_path)
    rc, _, _, _ = _run_packager(tmp_path, "track-a", track_input)
    assert rc == 2


def test_rejects_secret_looking_key_in_packet(t7_input: tuple[Path, Path], tmp_path: Path) -> None:
    input_dir, answer = t7_input
    packet_path = _first_t7_packet(input_dir)
    packet = _load_json(packet_path)
    packet["api_token"] = "synthetic-test-sentinel"
    _write_json(packet_path, packet)
    _resign_t7_packet(input_dir, packet_path)
    rc, _, _, _ = _run_packager(tmp_path, "t7c2", input_dir, answer_key=answer, allow_rehearsal=True)
    assert rc == 2


def test_strict_json_rejects_duplicate_object_key(track_input: Path, tmp_path: Path) -> None:
    packet_path = _first_track_packet(track_input)
    packet_path.write_text('{"schema":"x","schema":"y"}\n', encoding="utf-8")
    rc, _, _, _ = _run_packager(tmp_path, "track-a", track_input)
    assert rc == 2


def test_strict_json_rejects_nonstandard_numeric_constant(t7_input: tuple[Path, Path], tmp_path: Path) -> None:
    input_dir, answer = t7_input
    packet_path = _first_t7_packet(input_dir)
    packet_path.write_text('{"schema": NaN}\n', encoding="utf-8")
    rc, _, _, _ = _run_packager(tmp_path, "t7c2", input_dir, answer_key=answer, allow_rehearsal=True)
    assert rc == 2


def test_rejects_nonobject_json_artifact(track_input: Path, tmp_path: Path) -> None:
    packet_path = _first_track_packet(track_input)
    packet_path.write_text("[]\n", encoding="utf-8")
    rc, _, _, _ = _run_packager(tmp_path, "track-a", track_input)
    assert rc == 2


def test_rejects_oversized_artifact_before_parsing(t7_input: tuple[Path, Path], tmp_path: Path) -> None:
    input_dir, answer = t7_input
    packet_path = _first_t7_packet(input_dir)
    packet_path.write_bytes(b" " * (pkg.DEFAULT_MAX_FILE_BYTES + 1))
    rc, _, _, _ = _run_packager(tmp_path, "t7c2", input_dir, answer_key=answer, allow_rehearsal=True)
    assert rc == 2


def test_rejects_symlinked_packet(track_input: Path, tmp_path: Path) -> None:
    packet_path = _first_track_packet(track_input)
    target = packet_path.read_bytes()
    packet_path.unlink()
    substitute = track_input / "substitute.json"
    substitute.write_bytes(target)
    os.symlink(substitute, packet_path)
    rc, _, _, _ = _run_packager(tmp_path, "track-a", track_input)
    assert rc == 2


@pytest.mark.parametrize("arcname", ["../escape.json", "/absolute.json", "a//b.json", "a/../b.json", "a\\b.json"])
def test_zip_member_path_policy_rejects_traversal_absolute_and_denormalized_paths(arcname: str) -> None:
    with pytest.raises(pkg.PackagingError):
        pkg.validate_arcname(arcname)


def test_rejects_packet_file_substitution_by_digest_pin(track_input: Path, tmp_path: Path) -> None:
    packet_path = _first_track_packet(track_input)
    original = packet_path.read_bytes()
    packet_path.write_bytes(original + b"\n")
    rc, _, _, _ = _run_packager(tmp_path, "track-a", track_input)
    assert rc == 2


def test_rejects_prefilled_track_human_judgment_template(track_input: Path, tmp_path: Path) -> None:
    template_path = track_input / "reviewer" / "blinded-verdicts-template.json"
    template = _load_json(template_path)
    template["packets"][0]["review_duration_seconds"] = 10
    _write_json(template_path, template)
    rc, _, _, _ = _run_packager(tmp_path, "track-a", track_input)
    assert rc == 2


def test_rejects_prefilled_t7_human_judgment_template(t7_input: tuple[Path, Path], tmp_path: Path) -> None:
    input_dir, answer = t7_input
    template_path = input_dir / "verdict_sheet_template.json"
    template = _load_json(template_path)
    template["verdicts"][0]["verdict"] = "approve_spec_change"
    _write_json(template_path, template)
    rc, _, _, _ = _run_packager(tmp_path, "t7c2", input_dir, answer_key=answer, allow_rehearsal=True)
    assert rc == 2


def test_rejects_unexpected_file_in_input_tree(track_input: Path, tmp_path: Path) -> None:
    (track_input / "notes.txt").write_text("coordinator notes\n", encoding="utf-8")
    rc, _, _, _ = _run_packager(tmp_path, "track-a", track_input)
    assert rc == 2


def test_detects_track_machine_fingerprint_leak_after_consistent_resigning(track_input: Path, tmp_path: Path) -> None:
    packet_path = _first_track_packet(track_input)
    packet = _load_json(packet_path)
    packet["license_notice"] += "\n" + "f" * 64 + "\n"
    _write_json(packet_path, packet)
    _resign_track_packet(track_input, packet_path)
    rc, _, _, _ = _run_packager(tmp_path, "track-a", track_input)
    assert rc == 2


def test_detects_t7_case_key_leak_after_consistent_resigning(t7_input: tuple[Path, Path], tmp_path: Path) -> None:
    input_dir, answer = t7_input
    packet_path = _first_t7_packet(input_dir)
    packet = _load_json(packet_path)
    answer_doc = _load_json(answer)
    case_key = next(entry["case_key"] for entry in answer_doc["entries"] if entry["packet_id"] == packet["packet_id"])
    packet["domain_context"] += "\ncase identifier: " + case_key
    _write_json(packet_path, packet)
    _resign_t7_packet(input_dir, packet_path)
    rc, _, _, _ = _run_packager(tmp_path, "t7c2", input_dir, answer_key=answer, allow_rehearsal=True)
    assert rc == 2


def test_rejects_unsanitized_auto_provisional_key_in_t7_z3_report(t7_input: tuple[Path, Path], tmp_path: Path) -> None:
    input_dir, answer = t7_input
    packet_path = _first_t7_packet(input_dir)
    packet = _load_json(packet_path)
    packet["strength_report"]["z3_report"] = {"auto_provisional_eligible": True}
    _write_json(packet_path, packet)
    _resign_t7_packet(input_dir, packet_path)
    rc, _, _, _ = _run_packager(tmp_path, "t7c2", input_dir, answer_key=answer, allow_rehearsal=True)
    assert rc == 2


def test_rejects_answer_key_digest_mismatch(t7_input: tuple[Path, Path], tmp_path: Path) -> None:
    input_dir, answer = t7_input
    answer.write_bytes(answer.read_bytes() + b"\n")
    rc, _, _, _ = _run_packager(tmp_path, "t7c2", input_dir, answer_key=answer, allow_rehearsal=True)
    assert rc == 2


def test_existing_output_requires_explicit_overwrite(track_input: Path, tmp_path: Path) -> None:
    rc, zip_path, _, _ = _run_packager(tmp_path, "track-a", track_input)
    assert rc == 0
    rc2, _, _, _ = _run_packager(tmp_path, "track-a", track_input)
    assert rc2 == 2
    rc3, zip3, _, _ = _run_packager(tmp_path, "track-a", track_input, extra_args=["--overwrite"])
    assert rc3 == 0
    assert zip3.read_bytes() == zip_path.read_bytes()


def test_additional_private_artifact_inventory_contains_digest_not_bytes(track_input: Path, tmp_path: Path) -> None:
    private = tmp_path / "private-seed.json"
    secret_text = "synthetic-private-fixture-text"
    private.write_text(json.dumps({"seed": secret_text}), encoding="utf-8")
    rc, _, _, inventory_path = _run_packager(
        tmp_path,
        "track-a",
        track_input,
        inventory=True,
        extra_args=["--private-artifact", str(private)],
    )
    assert rc == 0
    payload = inventory_path.read_bytes()
    inventory = json.loads(payload)
    assert len(inventory["excluded_private_artifacts"]) == 4
    assert secret_text.encode() not in payload
    assert inventory["excluded_private_artifacts"][-1]["sha256"] == hashlib.sha256(private.read_bytes()).hexdigest()


def test_t7c2_production_shaped_z3_bundle_packages_without_rehearsal_override(tmp_path: Path) -> None:
    input_dir, answer = _write_t7_production_shape(tmp_path)
    rc, zip_path, report_path, _ = _run_packager(tmp_path, "t7c2", input_dir, answer_key=answer, name="production")
    assert rc == 0
    report = _load_json(report_path)
    assert report["workflow_details"]["rehearsal_only"] is False
    assert report["workflow_details"]["z3_strength_reports_verified"] is True
    assert report["workflow_details"]["production_gate"] == "production-required"
    with zipfile.ZipFile(zip_path) as archive:
        assert len(archive.namelist()) == 13


def test_t7c2_production_shape_rejects_handwritten_strength_evidence(tmp_path: Path) -> None:
    input_dir, answer = _write_t7_production_shape(tmp_path)
    packet_path = _first_t7_packet(input_dir)
    packet = _load_json(packet_path)
    packet["strength_report"] = {
        "provenance": "rehearsal_handwritten",
        "strength_relation": packet["strength_report"]["strength_relation"],
        "summary": packet["strength_report"]["summary"],
    }
    _write_json(packet_path, packet)
    _resign_t7_packet(input_dir, packet_path)
    rc, _, _, _ = _run_packager(tmp_path, "t7c2", input_dir, answer_key=answer, name="handwritten-production")
    assert rc == 2


def test_t7c2_rejects_malformed_answer_key_entry_shape(t7_input: tuple[Path, Path], tmp_path: Path) -> None:
    input_dir, answer = t7_input
    answer_doc = _load_json(answer)
    del answer_doc["entries"][0]["case_key"]
    _write_json(answer, answer_doc)
    manifest_path = input_dir / "packets_manifest.json"
    manifest = _load_json(manifest_path)
    manifest["answer_key_sha256"] = hashlib.sha256(answer.read_bytes()).hexdigest()
    _write_json(manifest_path, manifest)
    rc, _, _, _ = _run_packager(tmp_path, "t7c2", input_dir, answer_key=answer, allow_rehearsal=True)
    assert rc == 2


def test_rejects_track_triage_input_digest_mismatch(track_input: Path, tmp_path: Path) -> None:
    manifest = _load_json(track_input / "coordinator" / "manifest.json")
    triage_path = Path(manifest["proof_dir"]) / "triage_verdicts.json"
    triage_path.write_bytes(triage_path.read_bytes() + b"\n")
    rc, _, _, _ = _run_packager(tmp_path, "track-a", track_input, name="triage-mismatch")
    assert rc == 2


def test_detects_track_producer_triage_rationale_leak(track_input: Path, tmp_path: Path) -> None:
    manifest_path = track_input / "coordinator" / "manifest.json"
    answer_path = track_input / "coordinator" / "answer-key.json"
    manifest = _load_json(manifest_path)
    answer = _load_json(answer_path)
    triage_path = Path(manifest["proof_dir"]) / "triage_verdicts.json"
    rationale = "synthetic producer rationale that must never reach reviewers"
    _write_json(
        triage_path,
        {
            "schema": "mumei-demo.track-a-oss-triage/v0",
            "verdicts": [
                {
                    "c13_category": "false_positive",
                    "finding_text": "synthetic finding",
                    "index": 0,
                    "rationale": rationale,
                    "repo": "example/project",
                    "root_cause_bucket": "synthetic_bucket",
                    "run_id": "fixture",
                }
            ],
        },
    )
    triage_sha = hashlib.sha256(triage_path.read_bytes()).hexdigest()
    manifest["triage_verdicts_sha256"] = triage_sha
    answer["triage_verdicts_sha256"] = triage_sha
    _write_json(answer_path, answer)
    manifest["answer_key_sha256"] = hashlib.sha256(answer_path.read_bytes()).hexdigest()
    _write_json(manifest_path, manifest)

    packet_path = _first_track_packet(track_input)
    packet = _load_json(packet_path)
    packet["license_notice"] += "\n" + rationale + "\n"
    _write_json(packet_path, packet)
    _resign_track_packet(track_input, packet_path)
    rc, _, _, _ = _run_packager(tmp_path, "track-a", track_input, name="triage-leak")
    assert rc == 2


def test_strict_json_rejects_lone_unicode_surrogate(track_input: Path, tmp_path: Path) -> None:
    packet_path = _first_track_packet(track_input)
    packet_path.write_text('{"schema":"\\ud800"}\n', encoding="utf-8")
    rc, _, _, _ = _run_packager(tmp_path, "track-a", track_input, name="surrogate")
    assert rc == 2
