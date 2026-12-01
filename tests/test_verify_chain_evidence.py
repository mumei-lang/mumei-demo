"""Independent chain-evidence verifier tests use synthetic local artifacts only."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import verify_chain_evidence as chain_verifier  # noqa: E402
from scripts.check_execution_chain import GENESIS, SCHEMA, entry_digest  # noqa: E402
from scripts.verify_chain_evidence import (  # noqa: E402
    LINKS_NOT_ESTABLISHED,
    REQUIRED_ARTIFACTS,
    canonical_verify_manifest,
    main,
)


SOURCE = (
    b"atom divide(total: i64, count: i64)\n"
    b"    requires: count != 0;\n"
    b"    ensures: true;\n"
    b"    body: {\n"
    b"        total / count\n"
    b"    };\n"
    b"\n"
    b"atom main() -> i64\n"
    b"    requires: true;\n"
    b"    ensures: result == 1;\n"
    b"    body: { 1 };\n"
)
AUDIT_REFERENCE = (
    b"// Reference migration target for the CI evidence-pack scenario.\n"
    b"// This contract is intentionally small: it demonstrates the CI verification\n"
    b"// gate shape without claiming equivalence to the Python fixture body.\n"
    b"atom divide(total: i64, count: i64)\n"
    b"    requires: count != 0;\n"
    b"    ensures: true;\n"
    b"    body: {\n"
    b"        total / count\n"
    b"    };\n"
)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, value: dict) -> bytes:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
    path.write_bytes(data)
    return data


@pytest.fixture(autouse=True)
def stub_audit_pack_verifier(monkeypatch):
    def verify(pack_dir, *_args, **_kwargs):
        root = Path(pack_dir)
        actual_files = sorted(
            path.relative_to(root).as_posix()
            for path in root.rglob("*")
            if path.is_file()
        )
        expected_files = sorted(
            {
                "execution-log.jsonl",
                "manifest.json",
                "migration_plan.json",
                "native-bundle.json",
                "reference.proof.json",
            }
        )
        if actual_files != expected_files:
            raise RuntimeError("synthetic pack file set does not match")
        return {}

    monkeypatch.setattr(
        chain_verifier.verify_ci_evidence_pack,
        "verify_evidence_pack",
        verify,
    )


def create_evidence_dir(root: Path) -> Path:
    root.mkdir()
    (root / "chain.mm").write_bytes(SOURCE)
    atom_pairs = [("main", sha(b"main-atom")), ("divide", sha(b"divide-atom"))]
    external_cert = {
        "all_verified": True,
        "certificate_hash": sha(b"external-certificate"),
        # Generated during the execution logged at 2026-11-30T00:00:00Z — the
        # certificate is written before the log entry it belongs to closes.
        "timestamp": "2026-11-29T23:59:59Z",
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
            "atoms": {
                name: {"atom_content_hash": content_hash}
                for name, content_hash in atom_pairs
            },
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

    bench_case, bench_case_error = chain_verifier._reviewed_bench_case()
    bench_pin, bench_pin_error = chain_verifier._reviewed_bench_pin()
    assert bench_case is not None, bench_case_error
    assert bench_pin is not None, bench_pin_error
    bench_source = (
        bench_case["ports"]["fixed"] + chain_verifier.run_machine_tv_bench.ENTRY
    ).encode("utf-8")
    (root / "bench/case.mm").parent.mkdir(parents=True, exist_ok=True)
    (root / "bench/case.mm").write_bytes(bench_source)
    bench_bundle = root / "bench/bundle"
    bench_bundle.mkdir(parents=True)
    bench_members = {
        "proof-cert.json": b"synthetic retained benchmark certificate",
        "program.ll": b"synthetic retained benchmark llvm",
        "program.o": b"synthetic retained benchmark object",
        "program": b"synthetic retained benchmark executable",
    }
    for name, contents in bench_members.items():
        (bench_bundle / name).write_bytes(contents)
    bench_record = {
        "source": {"source_sha256": sha(bench_source)},
        "files": {
            "llvm_ir": {"sha256": sha(bench_members["program.ll"])},
            "object": {"sha256": sha(bench_members["program.o"])},
            "certificate": {"sha256": sha(bench_members["proof-cert.json"])},
            "executable": {"sha256": sha(bench_members["program"])},
        },
    }
    bench_record_bytes = write_json(
        bench_bundle / "native-bundle.json",
        bench_record,
    )
    bench_row = {
        "id": chain_verifier.BENCH_CASE,
        "case_hash": bench_case["case_hash"],
        "source_hash": bench_case["source_hash"],
        "atom": bench_case["atom"],
        "language": bench_case["language"],
        "port_hashes": {
            variant: sha(bench_case["ports"][variant].encode("utf-8"))
            for variant in ("buggy", "fixed")
        },
    }
    for variant in ("buggy", "fixed"):
        bench_row[variant] = {
            "z3": {"outcome": bench_pin[variant][0]},
            "native": {"outcome": bench_pin[variant][1]},
        }
    bench_row["fixed"]["native"]["build_id"] = sha(bench_record_bytes)
    write_json(
        root / "bench/machine_tv_bench.json",
        {
            "schema_version": "mumei-demo.machine-tv-bench/v1",
            "cases": [bench_row],
        },
    )

    audit_reference_digest = sha(AUDIT_REFERENCE)
    (root / "audit-reference.mm").write_bytes(AUDIT_REFERENCE)
    audit_pack = root / "audit-pack"
    audit_pack.mkdir()
    reference_certificate = {
        "all_verified": True,
        "atoms": [
            {
                "name": "divide",
                "content_hash": dict(atom_pairs)["divide"],
                "status": "verified",
                "z3_check_result": "unsat",
            }
        ],
    }
    reference_certificate_bytes = write_json(
        audit_pack / "reference.proof.json",
        reference_certificate,
    )
    migration_plan_bytes = write_json(
        audit_pack / "migration_plan.json",
        {"entries": [{"function_name": "divide", "priority": "high"}]},
    )
    (audit_pack / "native-bundle.json").write_bytes((root / "bundle/native-bundle.json").read_bytes())
    audit_entry = {
        "schema": SCHEMA,
        "prev_chain_digest": GENESIS,
        "input_digest": audit_reference_digest,
        "verdict_digest": sha(b"audit reference verified"),
        "verifier_build": "mumei 0.7.2 test-fixture",
        "declared_at": "2026-11-30T00:00:00Z",
    }
    audit_entry["chain_digest"] = entry_digest(audit_entry)
    (audit_pack / "execution-log.jsonl").write_text(
        json.dumps(audit_entry) + "\n",
        encoding="utf-8",
    )
    write_json(
        audit_pack / "manifest.json",
        {
            "schema": "mumei-demo.ci-evidence-pack/v2",
            "inputs": {
                "reference_contract": {
                    "path": "reference/safe_divide.mm",
                    "sha256": audit_reference_digest,
                }
            },
            "artifacts": [
                {
                    "path": "migration_plan.json",
                    "sha256": sha(migration_plan_bytes),
                },
                {
                    "path": "reference.proof.json",
                    "sha256": sha(reference_certificate_bytes),
                },
            ],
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
            "schema_version": "mumei-demo.chain-evidence/v4",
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


def rewrite_audit_pack_artifact_digest(root: Path, relative_path: str) -> None:
    manifest_path = root / "audit-pack/manifest.json"
    manifest = json.loads(manifest_path.read_text())
    row = next(
        row for row in manifest["artifacts"] if row["path"] == relative_path
    )
    row["sha256"] = sha((root / "audit-pack" / relative_path).read_bytes())
    write_json(manifest_path, manifest)
    rewrite_artifact_digests(root, "audit-pack/manifest.json")


def write_audit_pack_execution_log(root: Path, input_digest: str) -> None:
    entry = {
        "schema": SCHEMA,
        "prev_chain_digest": GENESIS,
        "input_digest": input_digest,
        "verdict_digest": sha(b"audit reference verified"),
        "verifier_build": "mumei 0.7.2 test-fixture",
        "declared_at": "2026-11-30T00:00:00Z",
    }
    entry["chain_digest"] = entry_digest(entry)
    (root / "audit-pack/execution-log.jsonl").write_text(
        json.dumps(entry) + "\n",
        encoding="utf-8",
    )


def test_positive_chain_evidence_verifies(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 0
    assert report["ok"] is True
    assert all(link["ok"] for link in report["links"])
    assert report["links_not_established"] == LINKS_NOT_ESTABLISHED


def test_machine_tv_schema_v2_is_accepted(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    machine_tv_path = root / "machine-tv.json"
    machine_tv = json.loads(machine_tv_path.read_text())
    machine_tv["schema_version"] = "mumei.native-evidence-acceptance/v2"
    machine_tv["z3_version"] = "4.14.1.0"
    machine_tv_path.write_text(json.dumps(machine_tv))
    rewrite_artifact_digests(root, "machine-tv.json")

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 0
    assert report["ok"] is True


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
    artifact_link = next(link for link in report["links"] if link["name"] == "artifact_digests")
    assert artifact_link["detail"] == "unexpected extra file: manifest.json"


@pytest.mark.parametrize(
    ("case", "expected_entries"),
    [
        ("root_file", ["unexpected extra file: verify.json"]),
        ("bundle_file", ["unexpected extra file: bundle/extra.bin"]),
        (
            "hidden_log",
            [
                "unexpected extra directory: .mumei",
                "unexpected extra file: .mumei/execution-log.jsonl",
            ],
        ),
        ("empty_cache", ["unexpected extra directory: .mumei_cache"]),
        ("root_symlink", ["unexpected symlink: stray.mm"]),
    ],
)
def test_directory_closed_world_rejects_unlisted_entries(
    tmp_path,
    capsys,
    case,
    expected_entries,
):
    root = create_evidence_dir(tmp_path / "chain")
    if case == "root_file":
        (root / "verify.json").write_bytes(b"unlisted verification report")
    elif case == "bundle_file":
        (root / "bundle/extra.bin").write_bytes(b"unlisted bundle member")
    elif case == "hidden_log":
        hidden = root / ".mumei"
        hidden.mkdir()
        (hidden / "execution-log.jsonl").write_bytes(b"unlisted execution log")
    elif case == "empty_cache":
        (root / ".mumei_cache").mkdir()
    else:
        (root / "stray.mm").symlink_to("chain.mm")

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 1
    assert_failed_links(report, {"artifact_digests"})
    artifact_link = next(link for link in report["links"] if link["name"] == "artifact_digests")
    assert artifact_link["detail"].split("; ") == expected_entries


@pytest.mark.parametrize(
    ("case", "expected_links"),
    [
        ("foreign_build_id", {"bench_row"}),
        ("changed_case", {"bench_row", "bench_bundle"}),
        ("changed_object", {"bench_bundle"}),
        ("fixed_outcome", {"bench_row"}),
        ("foreign_port_hash", {"bench_row"}),
        ("second_row", {"bench_row"}),
        ("wrong_row_id", {"bench_row"}),
    ],
)
def test_bench_evidence_tampering_fails_expected_links(
    tmp_path,
    capsys,
    case,
    expected_links,
):
    root = create_evidence_dir(tmp_path / "chain")
    report_path = root / "bench/machine_tv_bench.json"
    report = json.loads(report_path.read_text())
    row = report["cases"][0]
    if case == "foreign_build_id":
        row["fixed"]["native"]["build_id"] = sha(b"foreign benchmark build")
        write_json(report_path, report)
        rewrite_artifact_digests(root, "bench/machine_tv_bench.json")
    elif case == "changed_case":
        with (root / "bench/case.mm").open("ab") as file:
            file.write(b"\n")
        rewrite_artifact_digests(root, "bench/case.mm")
    elif case == "changed_object":
        with (root / "bench/bundle/program.o").open("ab") as file:
            file.write(b"tampered")
        rewrite_artifact_digests(root, "bench/bundle/program.o")
    elif case == "fixed_outcome":
        row["fixed"]["native"]["outcome"] = "source_refuted"
        write_json(report_path, report)
        rewrite_artifact_digests(root, "bench/machine_tv_bench.json")
    elif case == "foreign_port_hash":
        row["port_hashes"]["fixed"] = sha(b"foreign fixed port")
        write_json(report_path, report)
        rewrite_artifact_digests(root, "bench/machine_tv_bench.json")
    elif case == "second_row":
        report["cases"].append(json.loads(json.dumps(row)))
        write_json(report_path, report)
        rewrite_artifact_digests(root, "bench/machine_tv_bench.json")
    else:
        row["id"] = "FOREIGN-CASE"
        write_json(report_path, report)
        rewrite_artifact_digests(root, "bench/machine_tv_bench.json")

    exit_code, result = run_verifier(root, capsys)

    assert exit_code == 1
    assert_failed_links(result, expected_links)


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


def test_audit_pack_verifier_error_fails_only_audit_pack(tmp_path, capsys, monkeypatch):
    root = create_evidence_dir(tmp_path / "chain")

    def reject_pack(*_args, **_kwargs):
        raise RuntimeError("synthetic pack validation failure")

    monkeypatch.setattr(
        chain_verifier.verify_ci_evidence_pack,
        "verify_evidence_pack",
        reject_pack,
    )
    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 1
    assert_failed_links(report, {"audit_pack"})
    audit_pack = next(link for link in report["links"] if link["name"] == "audit_pack")
    assert audit_pack["detail"] == "synthetic pack validation failure"


def test_extra_audit_pack_file_is_rejected_by_pack_link(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    (root / "audit-pack/extra.json").write_text("{}", encoding="utf-8")

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 1
    assert link_status(report)["artifact_digests"] is True
    assert_failed_links(report, {"audit_pack"})


def test_changed_audit_reference_fails_audit_reference_link(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    (root / "audit-reference.mm").write_bytes(AUDIT_REFERENCE + b"\n")
    rewrite_artifact_digests(root, "audit-reference.mm")

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 1
    assert_failed_links(report, {"audit_reference"})


def test_foreign_audit_reference_atom_hash_fails_audit_reference_link(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    certificate_path = root / "audit-pack/reference.proof.json"
    certificate = json.loads(certificate_path.read_text())
    certificate["atoms"][0]["content_hash"] = sha(b"foreign divide atom")
    write_json(certificate_path, certificate)
    rewrite_audit_pack_artifact_digest(root, "reference.proof.json")

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 1
    assert_failed_links(report, {"audit_reference"})


def test_missing_reference_atom_from_chain_certificate_fails_certificate_links(
    tmp_path,
    capsys,
):
    root = create_evidence_dir(tmp_path / "chain")
    certificate_path = root / "chain.proof.json"
    certificate = json.loads(certificate_path.read_text())
    certificate["atoms"] = [atom for atom in certificate["atoms"] if atom["name"] != "divide"]
    write_json(certificate_path, certificate)
    rewrite_artifact_digests(root, "chain.proof.json")

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 1
    assert_failed_links(report, {"certificate_source", "audit_reference"})


def test_audit_execution_log_without_reference_digest_fails_audit_reference(
    tmp_path,
    capsys,
):
    root = create_evidence_dir(tmp_path / "chain")
    write_audit_pack_execution_log(root, sha(b"other input"))

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 1
    assert_failed_links(report, {"audit_reference"})


def test_migration_plan_without_high_priority_reference_candidate_fails_candidate(
    tmp_path,
    capsys,
):
    root = create_evidence_dir(tmp_path / "chain")
    write_json(root / "audit-pack/migration_plan.json", {"entries": []})
    rewrite_audit_pack_artifact_digest(root, "migration_plan.json")

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 1
    assert_failed_links(report, {"audit_candidate"})


def test_symlinked_audit_pack_fails_pack_and_nested_artifact_links(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    outside = tmp_path / "outside-audit-pack"
    (root / "audit-pack").rename(outside)
    (root / "audit-pack").symlink_to(outside, target_is_directory=True)

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 1
    assert_failed_links(
        report,
        {"artifact_digests", "audit_pack", "audit_reference", "audit_candidate", "audit_build_id"},
    )
def test_inverted_declared_times_fail_time_consistency(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    log_path = root / "execution-log.jsonl"
    entry = json.loads(log_path.read_text().strip())
    second = dict(entry)
    second["declared_at"] = "2026-11-29T00:00:00Z"
    second["prev_chain_digest"] = entry["chain_digest"]
    second.pop("chain_digest", None)
    second["chain_digest"] = entry_digest(second)
    log_path.write_text(json.dumps(entry) + "\n" + json.dumps(second) + "\n", encoding="utf-8")
    rewrite_artifact_digests(root, "execution-log.jsonl")
    metadata_path = root / "chain-evidence.json"
    metadata = json.loads(metadata_path.read_text())
    metadata["claims"]["chain_head"] = second["chain_digest"]
    write_json(metadata_path, metadata)

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 1
    assert_failed_links(report, {"time_consistency"})


def test_unparseable_declared_time_fails_time_consistency(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    log_path = root / "execution-log.jsonl"
    entry = json.loads(log_path.read_text().strip())
    entry["declared_at"] = "not-a-timestamp"
    entry.pop("chain_digest", None)
    entry["chain_digest"] = entry_digest(entry)
    log_path.write_text(json.dumps(entry) + "\n", encoding="utf-8")
    rewrite_artifact_digests(root, "execution-log.jsonl")
    metadata_path = root / "chain-evidence.json"
    metadata = json.loads(metadata_path.read_text())
    metadata["claims"]["chain_head"] = entry["chain_digest"]
    write_json(metadata_path, metadata)

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 1
    assert_failed_links(report, {"time_consistency"})


def test_certificate_postdating_production_fails_time_consistency(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    cert_path = root / "chain.proof.json"
    cert = json.loads(cert_path.read_text())
    cert["timestamp"] = "2026-12-01T00:00:00Z"
    write_json(cert_path, cert)
    rewrite_artifact_digests(root, "chain.proof.json")

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 1
    assert_failed_links(report, {"time_consistency"})
def write_witness(root: Path, chain_head: str, **overrides) -> None:
    witness = {
        "schema": "mumei-demo.chain-witness/v1",
        "chain_head": chain_head,
        "produced_at": "2026-11-30T00:00:02Z",
        "publication": {
            "kind": "github-actions-run",
            "repository": "mumei-lang/mumei-demo",
            "run_id": "12345678901",
            "run_attempt": "1",
            "commit_sha": "0123456789abcdef0123456789abcdef01234567",
            "workflow": "chain-evidence",
            "server_url": "https://github.com",
        },
    }
    witness.update(overrides)
    write_json(root / "witness.json", witness)
    rewrite_artifact_digests(root, "witness.json")
    metadata_path = root / "chain-evidence.json"
    metadata = json.loads(metadata_path.read_text())
    metadata["artifacts"]["witness.json"] = sha((root / "witness.json").read_bytes())
    write_json(metadata_path, metadata)


def fixture_chain_head(root: Path) -> str:
    entry = json.loads((root / "execution-log.jsonl").read_text().strip())
    return entry["chain_digest"]


def test_present_consistent_witness_passes(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    write_witness(root, fixture_chain_head(root))

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 0
    link = {item["name"]: item for item in report["links"]}["witness_record"]
    assert link["ok"] is True
    assert "internally consistent" in link["detail"]


def test_absent_witness_degrades_but_passes(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 0
    link = {item["name"]: item for item in report["links"]}["witness_record"]
    assert link["ok"] is True
    assert "absent" in link["detail"]


def test_witness_with_foreign_chain_head_fails(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    write_witness(root, sha(b"foreign-head"))

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 1
    assert_failed_links(report, {"witness_record"})


def test_witness_with_malformed_publication_fails(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    head = fixture_chain_head(root)
    write_witness(root, head)
    witness_path = root / "witness.json"
    witness = json.loads(witness_path.read_text())
    witness["publication"]["run_id"] = "not-digits"
    write_json(witness_path, witness)
    rewrite_artifact_digests(root, "witness.json")
    metadata_path = root / "chain-evidence.json"
    metadata = json.loads(metadata_path.read_text())
    metadata["artifacts"]["witness.json"] = sha(witness_path.read_bytes())
    write_json(metadata_path, metadata)

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 1
    assert_failed_links(report, {"witness_record"})


# --- W3 RFC 3161 TSA witness tests ---

import shutil
import subprocess

import scripts.tsa_witness as tsa_witness


@pytest.fixture(scope="module")
def tsa_pki(tmp_path_factory):
    if shutil.which("openssl") is None:
        pytest.skip("openssl binary unavailable")
    directory = tmp_path_factory.mktemp("tsa-pki")
    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-keyout", str(directory / "ca-key.pem"),
         "-out", str(directory / "ca.pem"), "-days", "3650", "-nodes", "-subj", "/CN=Test TSA CA"],
        capture_output=True, check=True,
    )
    subprocess.run(
        ["openssl", "req", "-newkey", "rsa:2048", "-keyout", str(directory / "tsa-key.pem"),
         "-out", str(directory / "tsa.csr"), "-nodes", "-subj", "/CN=Test TSA"],
        capture_output=True, check=True,
    )
    (directory / "ext.cnf").write_text("extendedKeyUsage=critical,timeStamping\n")
    subprocess.run(
        ["openssl", "x509", "-req", "-in", str(directory / "tsa.csr"),
         "-CA", str(directory / "ca.pem"), "-CAkey", str(directory / "ca-key.pem"),
         "-CAcreateserial", "-out", str(directory / "tsa.pem"), "-days", "3650",
         "-extfile", str(directory / "ext.cnf")],
        capture_output=True, check=True,
    )
    return directory


def write_tsa_witness(root: Path, pki: Path, chain_head: str, tmp: Path, **overrides) -> None:
    token_path = tsa_witness.write_test_token(
        chain_head, tmp, pki / "ca.pem", pki / "tsa.pem", pki / "tsa-key.pem"
    )
    (root / "tsa-witness.tsr").write_bytes(token_path.read_bytes())
    metadata = {
        "schema": "mumei-demo.tsa-witness/v1",
        "chain_head": chain_head,
        "tsa_url": "http://test-tsa.invalid",
        "token_file": "tsa-witness.tsr",
        "produced_at": "2026-11-30T00:00:03Z",
        "gentime": tsa_witness.extract_gentime(token_path.read_bytes()),
        "token_sha256": sha(token_path.read_bytes()),
    }
    metadata.update(overrides)
    write_json(root / "tsa-witness.json", metadata)
    metadata_path = root / "chain-evidence.json"
    chain_metadata = json.loads(metadata_path.read_text())
    chain_metadata["artifacts"]["tsa-witness.json"] = sha((root / "tsa-witness.json").read_bytes())
    chain_metadata["artifacts"]["tsa-witness.tsr"] = sha((root / "tsa-witness.tsr").read_bytes())
    write_json(metadata_path, chain_metadata)


def run_verifier_with_ca(root: Path, capsys, ca: Path) -> tuple[int, dict]:
    exit_code = main([str(root), "--json", "--tsa-ca-bundle", str(ca)])
    report = json.loads(capsys.readouterr().out)
    return exit_code, report


def test_consistent_tsa_witness_passes(tmp_path, capsys, tsa_pki):
    root = create_evidence_dir(tmp_path / "chain")
    write_tsa_witness(root, tsa_pki, fixture_chain_head(root), tmp_path)

    exit_code, report = run_verifier_with_ca(root, capsys, tsa_pki / "ca.pem")

    assert exit_code == 0
    link = {item["name"]: item for item in report["links"]}["witness_tsa"]
    assert link["ok"] is True
    assert "verifies offline" in link["detail"]


def test_absent_tsa_witness_degrades_but_passes(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 0
    link = {item["name"]: item for item in report["links"]}["witness_tsa"]
    assert link["ok"] is True
    assert "absent" in link["detail"]


def test_tsa_witness_with_foreign_chain_head_fails(tmp_path, capsys, tsa_pki):
    root = create_evidence_dir(tmp_path / "chain")
    write_tsa_witness(root, tsa_pki, sha(b"foreign-head"), tmp_path)

    exit_code, report = run_verifier_with_ca(root, capsys, tsa_pki / "ca.pem")

    assert exit_code == 1
    assert_failed_links(report, {"witness_tsa"})


def test_tsa_witness_with_wrong_ca_bundle_fails(tmp_path, capsys, tsa_pki):
    root = create_evidence_dir(tmp_path / "chain")
    write_tsa_witness(root, tsa_pki, fixture_chain_head(root), tmp_path)
    foreign_pki = tmp_path / "foreign"
    foreign_pki.mkdir()
    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-keyout", str(foreign_pki / "key.pem"),
         "-out", str(foreign_pki / "ca.pem"), "-days", "3650", "-nodes", "-subj", "/CN=Foreign CA"],
        capture_output=True, check=True,
    )

    exit_code, report = run_verifier_with_ca(root, capsys, foreign_pki / "ca.pem")

    assert exit_code == 1
    assert_failed_links(report, {"witness_tsa"})
    link = {item["name"]: item for item in report["links"]}["witness_tsa"]
    assert "cryptographic verification failed" in link["detail"]


def test_tsa_witness_with_tampered_token_fails(tmp_path, capsys, tsa_pki):
    root = create_evidence_dir(tmp_path / "chain")
    write_tsa_witness(root, tsa_pki, fixture_chain_head(root), tmp_path)
    # overwrite token bytes with a token for a different head, re-digest honestly
    other = tmp_path / "other"
    other.mkdir()
    token_path = tsa_witness.write_test_token(
        sha(b"foreign-head"), other, tsa_pki / "ca.pem", tsa_pki / "tsa.pem", tsa_pki / "tsa-key.pem"
    )
    (root / "tsa-witness.tsr").write_bytes(token_path.read_bytes())
    witness_path = root / "tsa-witness.json"
    metadata = json.loads(witness_path.read_text())
    metadata["token_sha256"] = sha(token_path.read_bytes())
    write_json(witness_path, metadata)
    metadata_path = root / "chain-evidence.json"
    chain_metadata = json.loads(metadata_path.read_text())
    chain_metadata["artifacts"]["tsa-witness.json"] = sha(witness_path.read_bytes())
    chain_metadata["artifacts"]["tsa-witness.tsr"] = sha((root / "tsa-witness.tsr").read_bytes())
    write_json(metadata_path, chain_metadata)

    exit_code, report = run_verifier_with_ca(root, capsys, tsa_pki / "ca.pem")

    assert exit_code == 1
    assert_failed_links(report, {"witness_tsa"})


def test_audit_build_id_consistent_copy_passes(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 0
    link = {item["name"]: item for item in report["links"]}["audit_build_id"]
    assert link["ok"] is True
    assert "matches the chain bundle record" in link["detail"]


def test_audit_build_id_missing_copy_fails(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    (root / "audit-pack/native-bundle.json").unlink()

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 1
    link = {item["name"]: item for item in report["links"]}["audit_build_id"]
    assert link["ok"] is False


def test_audit_build_id_mismatched_copy_fails_exactly(tmp_path, capsys):
    root = create_evidence_dir(tmp_path / "chain")
    record = json.loads((root / "audit-pack/native-bundle.json").read_text())
    record["files"]["object"]["sha256"] = sha(b"foreign object")
    write_json(root / "audit-pack/native-bundle.json", record)

    exit_code, report = run_verifier(root, capsys)

    assert exit_code == 1
    link = {item["name"]: item for item in report["links"]}["audit_build_id"]
    assert link["ok"] is False
    assert "does not match" in link["detail"]
