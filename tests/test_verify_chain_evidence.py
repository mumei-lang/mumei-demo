"""Independent chain-evidence verifier tests use synthetic local artifacts only."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.check_execution_chain import GENESIS, SCHEMA, entry_digest  # noqa: E402
from scripts.verify_chain_evidence import (  # noqa: E402
    LINKS_NOT_ESTABLISHED,
    REQUIRED_ARTIFACTS,
    canonical_verify_manifest,
    main,
)


SOURCE = b"atom main() -> i64\n    requires: true;\n    ensures: result == 1;\n    body: { 1 };\n"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, value: dict) -> bytes:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
    path.write_bytes(data)
    return data


def create_evidence_dir(root: Path) -> Path:
    root.mkdir()
    (root / "chain.mm").write_bytes(SOURCE)
    atom_pairs = [("main", sha(b"main-atom"))]
    external_cert = {
        "all_verified": True,
        "certificate_hash": sha(b"external-certificate"),
        "atoms": [
            {"name": name, "content_hash": content_hash, "status": "verified", "z3_check_result": "unsat"}
            for name, content_hash in atom_pairs
        ],
    }
    bundled_cert = {
        "all_verified": True,
        "certificate_hash": sha(b"bundle-certificate"),
        "atoms": [
            {"name": name, "content_hash": content_hash, "status": "verified", "z3_check_result": "unsat"}
            for name, content_hash in atom_pairs
        ],
    }
    write_json(root / "chain.proof.json", external_cert)
    write_json(root / "bundle/proof-cert.json", bundled_cert)
    (root / "bundle/program.ll").write_bytes(b"fake llvm ir")
    (root / "bundle/program.o").write_bytes(b"fake object")
    (root / "bundle/program").write_bytes(b"fake executable")

    record = {
        "source": {
            "source_sha256": sha(SOURCE),
            "atoms": {"main": {"atom_content_hash": atom_pairs[0][1]}},
        },
        "files": {
            "llvm_ir": {"sha256": sha((root / "bundle/program.ll").read_bytes())},
            "object": {"sha256": sha((root / "bundle/program.o").read_bytes())},
            "certificate": {"sha256": sha((root / "bundle/proof-cert.json").read_bytes())},
            "executable": {"sha256": sha((root / "bundle/program").read_bytes())},
        },
    }
    record_bytes = write_json(root / "bundle/native-bundle.json", record)
    build_id = sha(record_bytes)
    evidence = {"schema_version": "mumei.native-module-consumer-evidence/v1", "build_id": build_id}
    evidence_bytes = write_json(root / "evidence.json", evidence)
    evidence_digest = sha(evidence_bytes)
    components = {
        name: sha((root / relative).read_bytes())
        for name, relative in (
            ("program.ll", "bundle/program.ll"),
            ("program.o", "bundle/program.o"),
            ("proof-cert.json", "bundle/proof-cert.json"),
            ("program", "bundle/program"),
        )
    }
    verify_inputs = {
        "manifest_sha256": sha(canonical_verify_manifest(build_id, evidence_digest)),
        "record_sha256": build_id,
        "components": components,
        "source_sha256": sha(SOURCE),
        "evidence_sha256": evidence_digest,
    }
    write_json(
        root / "verify-result.json",
        {
            "schema_version": "mumei.bundle-verification-result/v1",
            "verdict": "accepted",
            "inputs": verify_inputs,
            "layers": [
                {"layer": name, "status": "passed"}
                for name in ("source", "llvm", "artifact", "evidence")
            ],
        },
    )
    write_json(
        root / "machine-tv.json",
        {
            "schema_version": "mumei.native-evidence-acceptance/v1",
            "accepted": True,
            "build_id": build_id,
            "object_sha256": record["files"]["object"]["sha256"],
            "llvm_sha256": record["files"]["llvm_ir"]["sha256"],
        },
    )

    entry = {
        "schema": SCHEMA,
        "prev_chain_digest": GENESIS,
        "input_digest": sha(SOURCE),
        "verdict_digest": sha(b"verified"),
        "verifier_build": "mumei 0.7.2 test-fixture",
        "declared_at": "2026-11-30T00:00:00Z",
    }
    entry["chain_digest"] = entry_digest(entry)
    (root / "execution-log.jsonl").write_text(json.dumps(entry) + "\n", encoding="utf-8")

    write_json(
        root / "chain-evidence.json",
        {
            "schema_version": "mumei-demo.chain-evidence/v2",
            "producer": {"verifier": "mumei 0.7.2 test-fixture"},
            "artifacts": {
                relative: sha((root / relative).read_bytes())
                for relative in REQUIRED_ARTIFACTS
            },
            "claims": {
                "source_sha256": sha(SOURCE),
                "certificate_hash": external_cert["certificate_hash"],
                "bundle_certificate_hash": bundled_cert["certificate_hash"],
                "build_id": build_id,
                "chain_head": entry["chain_digest"],
            },
            "links_not_established": LINKS_NOT_ESTABLISHED,
        },
    )
    return root


def run_verifier(root: Path, capsys) -> tuple[int, dict]:
    exit_code = main([str(root), "--json"])
    report = json.loads(capsys.readouterr().out)
    return exit_code, report


def link_status(report: dict) -> dict[str, bool]:
    return {link["name"]: link["ok"] for link in report["links"]}


def assert_failed_links(report: dict, expected: set[str]) -> None:
    assert {name for name, ok in link_status(report).items() if not ok} == expected


def rewrite_artifact_digests(root: Path, *relative_paths: str) -> None:
    metadata_path = root / "chain-evidence.json"
    metadata = json.loads(metadata_path.read_text())
    for relative in relative_paths:
        metadata["artifacts"][relative] = sha((root / relative).read_bytes())
    write_json(metadata_path, metadata)


def test_positive_chain_evidence_verifies(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 0
    assert report["ok"] is True
    assert all(link["ok"] for link in report["links"])
    assert report["links_not_established"] == LINKS_NOT_ESTABLISHED


def test_modified_file_without_digest_update_fails_artifact_digests(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    with (root / "chain.proof.json").open("ab") as file:
        file.write(b"\n")

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 1
    assert_failed_links(report, {"artifact_digests"})


@pytest.mark.parametrize("case", ["missing", "extra_key", "traversal", "symlink"])
def test_artifact_path_closed_world_controls(tmp_path, capsys, case):
    root = create_evidence_dir(tmp_path / "chain")
    metadata_path = root / "chain-evidence.json"
    metadata = json.loads(metadata_path.read_text())
    if case == "missing":
        (root / "bundle/program.o").unlink()
    elif case == "extra_key":
        metadata["artifacts"]["extra.bin"] = sha(b"extra")
    elif case == "traversal":
        digest = metadata["artifacts"].pop("chain.mm")
        metadata["artifacts"]["../chain.mm"] = digest
    else:
        outside = tmp_path / "outside.o"
        outside.write_bytes((root / "bundle/program.o").read_bytes())
        (root / "bundle/program.o").unlink()
        (root / "bundle/program.o").symlink_to(outside)
    if case in {"extra_key", "traversal"}:
        write_json(metadata_path, metadata)

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 1
    statuses = link_status(report)
    assert statuses["artifact_digests"] is False
    if case == "missing":
        assert_failed_links(
            report,
            {"artifact_digests", "bundle_members", "machine_tv", "verify_inputs"},
        )
        assert statuses["bundle_members"] is False
        assert statuses["machine_tv"] is False
    elif case == "symlink":
        assert_failed_links(
            report,
            {"artifact_digests", "bundle_members", "machine_tv", "verify_inputs"},
        )
    else:
        assert_failed_links(report, {"artifact_digests"})


def test_changed_source_with_updated_artifact_digest_fails_source_links(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    (root / "chain.mm").write_bytes(SOURCE + b"\n")
    rewrite_artifact_digests(root, "chain.mm")

    exit_code, report = run_verifier(root, capsys)

    statuses = link_status(report)
    assert exit_code == 1
    assert statuses["artifact_digests"] is True
    assert_failed_links(report, {"execution_chain", "bundle_source", "verify_inputs"})


def test_changed_object_with_updated_artifact_digest_fails_member_links(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    with (root / "bundle/program.o").open("ab") as file:
        file.write(b"tampered")
    rewrite_artifact_digests(root, "bundle/program.o")

    exit_code, report = run_verifier(root, capsys)

    statuses = link_status(report)
    assert exit_code == 1
    assert statuses["artifact_digests"] is True
    assert_failed_links(report, {"bundle_members", "machine_tv", "verify_inputs"})


def test_external_certificate_content_hash_tamper_is_detected(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    cert_path = root / "chain.proof.json"
    cert = json.loads(cert_path.read_text())
    cert["atoms"][0]["content_hash"] = sha(b"foreign atom")
    write_json(cert_path, cert)
    rewrite_artifact_digests(root, "chain.proof.json")

    exit_code, report = run_verifier(root, capsys)

    statuses = link_status(report)
    assert exit_code == 1
    assert statuses["artifact_digests"] is True
    assert_failed_links(report, {"certificate_source"})


def test_evidence_build_id_tamper_fails_build_and_pin_links(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    evidence_path = root / "evidence.json"
    evidence = json.loads(evidence_path.read_text())
    evidence["build_id"] = sha(b"foreign build")
    write_json(evidence_path, evidence)
    rewrite_artifact_digests(root, "evidence.json")

    exit_code, report = run_verifier(root, capsys)

    statuses = link_status(report)
    assert exit_code == 1
    assert statuses["artifact_digests"] is True
    assert_failed_links(report, {"build_id", "verify_inputs"})


def test_missing_verify_inputs_is_pre_1600_and_fails_build_link(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    result_path = root / "verify-result.json"
    result = json.loads(result_path.read_text())
    result.pop("inputs")
    write_json(result_path, result)
    rewrite_artifact_digests(root, "verify-result.json")

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 1
    assert_failed_links(report, {"build_id", "verify_inputs"})
    verify_inputs = next(link for link in report["links"] if link["name"] == "verify_inputs")
    assert "pre-#1600" in verify_inputs["detail"]


def test_foreign_verify_component_digest_fails_verify_inputs(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    result_path = root / "verify-result.json"
    result = json.loads(result_path.read_text())
    result["inputs"]["components"]["program.o"] = sha(b"foreign object")
    write_json(result_path, result)
    rewrite_artifact_digests(root, "verify-result.json")

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 1
    assert_failed_links(report, {"verify_inputs"})


def test_foreign_verify_record_digest_fails_build_and_verify_inputs(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    result_path = root / "verify-result.json"
    result = json.loads(result_path.read_text())
    result["inputs"]["record_sha256"] = sha(b"foreign record")
    write_json(result_path, result)
    rewrite_artifact_digests(root, "verify-result.json")

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 1
    assert_failed_links(report, {"build_id", "verify_inputs"})


def test_foreign_verify_evidence_digest_fails_verify_inputs(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    result_path = root / "verify-result.json"
    result = json.loads(result_path.read_text())
    result["inputs"]["evidence_sha256"] = sha(b"foreign evidence")
    write_json(result_path, result)
    rewrite_artifact_digests(root, "verify-result.json")

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 1
    assert_failed_links(report, {"verify_inputs"})


def test_foreign_canonical_manifest_digest_fails_verify_inputs(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    result_path = root / "verify-result.json"
    result = json.loads(result_path.read_text())
    result["inputs"]["manifest_sha256"] = sha(
        canonical_verify_manifest(sha(b"foreign build"), result["inputs"]["evidence_sha256"])
    )
    write_json(result_path, result)
    rewrite_artifact_digests(root, "verify-result.json")

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 1
    assert_failed_links(report, {"verify_inputs"})


def test_extra_verify_input_key_fails_closed_world_check(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    result_path = root / "verify-result.json"
    result = json.loads(result_path.read_text())
    result["inputs"]["signature"] = {"envelope_sha256": sha(b"envelope")}
    write_json(result_path, result)
    rewrite_artifact_digests(root, "verify-result.json")

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 1
    assert_failed_links(report, {"verify_inputs"})


def test_leftover_verify_manifest_is_an_extra_artifact_file(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    (root / "manifest.json").write_bytes(b"leftover producer manifest")

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 1
    assert_failed_links(report, {"artifact_digests"})


def test_machine_tv_build_id_tamper_fails_build_link(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    machine_path = root / "machine-tv.json"
    machine = json.loads(machine_path.read_text())
    machine["build_id"] = sha(b"foreign build")
    write_json(machine_path, machine)
    rewrite_artifact_digests(root, "machine-tv.json")

    exit_code, report = run_verifier(root, capsys)

    statuses = link_status(report)
    assert exit_code == 1
    assert statuses["artifact_digests"] is True
    assert_failed_links(report, {"build_id"})


def test_truncated_execution_log_fails_chain_link(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    (root / "execution-log.jsonl").write_text("", encoding="utf-8")
    rewrite_artifact_digests(root, "execution-log.jsonl")

    exit_code, report = run_verifier(root, capsys)

    statuses = link_status(report)
    assert exit_code == 1
    assert statuses["artifact_digests"] is True
    assert_failed_links(report, {"execution_chain"})


def test_rejected_verify_result_fails_verdict_link(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    result_path = root / "verify-result.json"
    result = json.loads(result_path.read_text())
    result["verdict"] = "rejected"
    write_json(result_path, result)
    rewrite_artifact_digests(root, "verify-result.json")

    exit_code, report = run_verifier(root, capsys)

    statuses = link_status(report)
    assert exit_code == 1
    assert statuses["artifact_digests"] is True
    assert_failed_links(report, {"verify_verdict"})
