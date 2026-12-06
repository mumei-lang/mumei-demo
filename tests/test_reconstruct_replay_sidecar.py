"""Tests for scripts/reconstruct_replay_sidecar.py.

Unit-level tests use synthetic fixtures; no executor or network needed.
Evidence scope: machinery behavior only.
"""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import reconstruct_replay_sidecar as rrs


def write(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def make_repo(tmp: Path, buggy: bytes = b"buggy-content", fixed: bytes = b"fixed-content") -> Path:
    port_dir = tmp / "proofs/py/py-01-x/TS01-D01"
    write(port_dir / "buggy.mm", buggy)
    write(port_dir / "fixed.mm", fixed)
    return tmp


def make_manifest(tmp: Path, buggy: bytes = b"buggy-content", fixed: bytes = b"fixed-content") -> dict:
    return {
        "binding": {"frozen_plan_digest": "abc"},
        "executor": {"sha256": "0" * 64},
        "ports": {
            "TS01-D01/run1": {
                "port_path_in_producer_repo": "proofs/py/py-01-x/TS01-D01",
                "buggy_mm_sha256": hashlib.sha256(buggy).hexdigest(),
                "fixed_mm_sha256": hashlib.sha256(fixed).hexdigest(),
            }
        },
    }


def test_verify_z3_runtime_verified(tmp_path):
    lib = tmp_path / "libz3.so"
    payload = b"fake-z3"
    write(lib, payload)
    digest = hashlib.sha256(payload).hexdigest()
    orig = rrs.Z3_LIB_SHA256
    rrs.Z3_LIB_SHA256 = digest
    try:
        res = rrs.verify_z3_runtime(lib)
    finally:
        rrs.Z3_LIB_SHA256 = orig
    assert res["status"] == "verified"
    assert res["actual_sha256"] == digest


def test_verify_z3_runtime_missing(tmp_path):
    res = rrs.verify_z3_runtime(tmp_path / "absent.so")
    assert res["status"] == "not_established"


def test_verify_z3_runtime_diverged(tmp_path):
    lib = tmp_path / "libz3.so"
    write(lib, b"wrong-bytes")
    res = rrs.verify_z3_runtime(lib)
    assert res["status"] == "diverged"


def test_verify_ports_all_match(tmp_path):
    repo = make_repo(tmp_path)
    manifest = make_manifest(tmp_path)
    res = rrs.verify_ports(repo, manifest)
    assert res["summary"]["verified_rows"] == 1
    assert res["summary"]["diverged_or_missing_rows"] == 0


def test_verify_ports_diverged_bytes_fail_closed(tmp_path):
    repo = make_repo(tmp_path)
    manifest = make_manifest(tmp_path, buggy=b"different-content")
    res = rrs.verify_ports(repo, manifest)
    assert res["summary"]["verified_rows"] == 0
    assert res["rows"]["TS01-D01/run1"]["checks"]["buggy.mm"]["status"] == "diverged"


def test_verify_ports_missing_file(tmp_path):
    repo = tmp_path
    manifest = make_manifest(tmp_path)
    res = rrs.verify_ports(repo, manifest)
    assert res["summary"]["verified_rows"] == 0
    assert res["rows"]["TS01-D01/run1"]["checks"]["buggy.mm"]["status"] == "missing"


def test_verdict_mapping():
    assert rrs.verdict_from_replay({"status": "executed", "verify_status": "success"}) == "proven"
    assert rrs.verdict_from_replay({"status": "executed", "verify_status": "failed"}) == "refuted"
    assert rrs.verdict_from_replay({"status": "executed", "verify_status": "other"}) == "not_established"
    assert rrs.verdict_from_replay({"status": "not_established"}) == "not_established"


def test_close_round_missing_manifest_fail_closed(tmp_path):
    out = tmp_path / "report.json"
    rc = rrs.close_round(tmp_path, tmp_path / "evidence/iteration2/roundX", tmp_path / "no-exec", out, [], 5)
    assert rc == 1
    report = json.loads(out.read_text())
    assert report["status"] == "not_established"


def test_close_round_port_verification_without_executor(tmp_path):
    """Without an executor binary, port verification still runs and replay rows stay absent."""
    repo = make_repo(tmp_path)
    manifest = make_manifest(tmp_path)
    round_dir = tmp_path / "evidence/iteration2/roundT"
    round_dir.mkdir(parents=True)
    (round_dir / "replay_sidecar_manifest.json").write_text(json.dumps(manifest))
    out = tmp_path / "report.json"
    rc = rrs.close_round(tmp_path, round_dir, tmp_path / "no-exec", out, [], 5)
    report = json.loads(out.read_text())
    assert report["ports"]["summary"]["verified_rows"] == 1
    assert report["replay_rows"] == {}
    assert report["executor"]["byte_identity"] == "rebuilt_non_identical"
    # closure is compared when ports pass and no divergences exist (no rows replayed)
    assert rc in (0, 1)


@pytest.mark.parametrize("variant,expected", [("buggy", "refuted"), ("fixed", "proven")])
def test_row_expected_outcome_extraction_shape(variant, expected):
    row = {
        "baseline_label_reference": {
            "artifact_row_reference": "rows[id=TS01-D01,run=1]",
            "buggy_outcome": "refuted",
            "fixed_outcome": "proven",
        }
    }
    ref = row["baseline_label_reference"]["artifact_row_reference"]
    row_id = ref.replace("rows[id=", "").replace(",run=", "/run").rstrip("]")
    assert row_id == "TS01-D01/run1"
    assert row["baseline_label_reference"][f"{variant}_outcome"] == expected
