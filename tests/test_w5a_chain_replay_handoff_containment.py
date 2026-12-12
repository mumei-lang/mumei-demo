"""W5a trusted-child measurement scratch handoff containment tests.

Covers the child-created-output handoff surfaces of
scripts/run_chain_evidence.py (stdout capture writes, child-output hashing,
execution-log/audit-pack/retained-bench copies), the replay manifest write
in scripts/verify_chain_evidence.py, the Go/Rust child-created out.jsonl
reads in scripts/run_native_replay.py, and the new canonical helpers
copy_file_closed / copy_tree_closed / closed_read_bytes in
scripts/evidence_containment.py.

Trust boundary under test: the child binary is trusted for execution, but
every file it creates is untrusted data at the parent handoff — a
pre-planted symlink, FIFO or nonregular must be refused with zero bytes
read or written, never followed, never blocking. Sandbox escape and active
same-directory racing attackers are out of scope, as in W2-W4.

All fixtures are synthetic: fake child executables and static fixture bytes
only. No real compiler/prover/benchmark/replay child, no target execution,
no network, no LLM.
"""
from __future__ import annotations

import hashlib
import json
import os
import stat
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from scripts import check_execution_chain as cec  # noqa: E402
from scripts import evidence_containment as ec  # noqa: E402
from scripts import run_chain_evidence as rce  # noqa: E402
from scripts import verify_chain_evidence as vce  # noqa: E402
from scripts.run_native_replay import read_child_replay_output  # noqa: E402
from scripts.verify_chain_evidence import BENCH_CASE, REQUIRED_ARTIFACTS  # noqa: E402

VERSION_TEXT = "mumei-fixture-version 1.0.0\n"
CERT_HASH = hashlib.sha256(b"fixture-external-cert").hexdigest()
BUNDLE_CERT_HASH = hashlib.sha256(b"fixture-bundle-cert").hexdigest()


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def snap(root: Path) -> dict[str, str]:
    return {str(p.relative_to(root)): sha(p.read_bytes()) for p in sorted(root.rglob("*")) if p.is_file()}


def chain_jsonl(count: int = 2) -> str:
    records = []
    prev = "genesis"
    for index in range(count):
        record = {
            "schema": "mumei.execution-log-entry/v1",
            "prev_chain_digest": prev,
            "input_digest": sha(f"fixture-input-{index}".encode()),
            "verdict_digest": sha(f"fixture-verdict-{index}".encode()),
            "verifier_build": "fixture-build",
            "declared_at": "2026-01-01T00:00:00Z",
        }
        record["chain_digest"] = cec.entry_digest(record)
        records.append(record)
        prev = record["chain_digest"]
    return "".join(json.dumps(r) + "\n" for r in records)


@pytest.fixture()
def read_spy(monkeypatch):
    """Record every Path.read_bytes call target; delegate to the real method."""
    calls: list[str] = []
    original = Path.read_bytes

    def spy(self, *args, **kwargs):
        calls.append(str(self))
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_bytes", spy)
    return calls


# ============================================================================
# canonical helper: closed_read_bytes / read_source_problem
# ============================================================================


def test_closed_read_bytes_clean_nonvacuity(tmp_path):
    source = tmp_path / "clean.json"
    source.write_bytes(b'{"real": "bytes"}\n')
    assert ec.closed_read_bytes(source) == b'{"real": "bytes"}\n'
    assert ec.read_source_problem(source) is None


def test_closed_read_bytes_symlink_victim_zero_read(tmp_path, read_spy):
    victim = tmp_path / "victim.json"
    victim.write_bytes(b"victim-bytes")
    link = tmp_path / "out.json"
    link.symlink_to(victim)
    with pytest.raises(ec.UntrustedSourceRefused, match="symlink"):
        ec.closed_read_bytes(link)
    assert str(victim) not in read_spy, "victim bytes must never be read through the symlink"


def test_closed_read_bytes_byte_identical_symlink_still_refused(tmp_path, read_spy):
    victim = tmp_path / "victim.json"
    victim.write_bytes(b"same-bytes")
    real = tmp_path / "expected-content-holder"
    real.write_bytes(b"same-bytes")
    link = tmp_path / "out.json"
    link.symlink_to(victim)
    with pytest.raises(ec.UntrustedSourceRefused):
        ec.closed_read_bytes(link)
    assert str(victim) not in read_spy


def test_closed_read_bytes_fifo_no_hang(tmp_path):
    fifo = tmp_path / "out.json"
    os.mkfifo(fifo)
    # a blocking open would hang this test; refusal must be immediate
    with pytest.raises(ec.UntrustedSourceRefused, match="not a regular file"):
        ec.closed_read_bytes(fifo)


def test_closed_read_bytes_directory_refused(tmp_path):
    directory = tmp_path / "out.json"
    directory.mkdir()
    with pytest.raises(ec.UntrustedSourceRefused, match="not a regular file"):
        ec.closed_read_bytes(directory)


def test_closed_read_bytes_parent_symlink_component_refused(tmp_path, read_spy):
    real_dir = tmp_path / "real-dir"
    real_dir.mkdir()
    victim = real_dir / "out.json"
    victim.write_bytes(b"victim")
    link_dir = tmp_path / "link-dir"
    link_dir.symlink_to(real_dir, target_is_directory=True)
    with pytest.raises(ec.UntrustedSourceRefused, match="symlink"):
        ec.closed_read_bytes(link_dir / "out.json")
    assert str(victim) not in read_spy


def test_closed_read_bytes_absent_is_file_not_found(tmp_path):
    problem = ec.read_source_problem(tmp_path / "absent.json")
    assert problem is not None and problem.startswith("missing:")
    with pytest.raises(FileNotFoundError):
        ec.closed_read_bytes(tmp_path / "absent.json")


def test_closed_read_bytes_dangling_symlink_refused_not_absent(tmp_path):
    link = tmp_path / "out.json"
    link.symlink_to(tmp_path / "nonexistent-target")
    problem = ec.read_source_problem(link)
    assert problem is not None and "symlink" in problem
    assert not problem.startswith("missing:")
    with pytest.raises(ec.UntrustedSourceRefused):
        ec.closed_read_bytes(link)


# ============================================================================
# canonical helper: copy_file_closed
# ============================================================================


def test_copy_file_closed_clean_nonvacuity(tmp_path, read_spy):
    source = tmp_path / "src" / "artifact.json"
    source.parent.mkdir()
    payload = b'{"artifact": true}\n'
    source.write_bytes(payload)
    destination = tmp_path / "dst" / "artifact.json"
    assert ec.copy_file_closed(source, destination) == "copied"
    assert destination.read_bytes() == payload
    assert sha(destination.read_bytes()) == sha(payload)
    assert str(source) in read_spy, "nonvacuity: the clean copy really reads the source bytes"


def test_copy_file_closed_symlink_victim_zero_read_zero_write(tmp_path, read_spy):
    victim = tmp_path / "victim"
    victim.write_bytes(b"victim-bytes")
    link = tmp_path / "src.json"
    link.symlink_to(victim)
    destination = tmp_path / "dst.json"
    with pytest.raises(ec.UntrustedSourceRefused):
        ec.copy_file_closed(link, destination)
    assert str(victim) not in read_spy, "victim never read"
    assert not destination.exists() and not destination.is_symlink(), "zero bytes written"
    assert victim.read_bytes() == b"victim-bytes"


def test_copy_file_closed_byte_identical_symlink_still_refused(tmp_path):
    victim = tmp_path / "victim"
    victim.write_bytes(b"identical")
    link = tmp_path / "src.json"
    link.symlink_to(victim)
    with pytest.raises(ec.UntrustedSourceRefused):
        ec.copy_file_closed(link, tmp_path / "dst.json")


def test_copy_file_closed_fifo_no_hang(tmp_path):
    fifo = tmp_path / "src.json"
    os.mkfifo(fifo)
    with pytest.raises(ec.UntrustedSourceRefused, match="not a regular file"):
        ec.copy_file_closed(fifo, tmp_path / "dst.json")
    assert not (tmp_path / "dst.json").exists()


def test_copy_file_closed_absent_source_file_not_found(tmp_path):
    with pytest.raises(FileNotFoundError):
        ec.copy_file_closed(tmp_path / "absent.json", tmp_path / "dst.json")


def test_copy_file_closed_destination_preexisting_file_conflict(tmp_path):
    source = tmp_path / "src.json"
    source.write_bytes(b"new-bytes")
    destination = tmp_path / "dst.json"
    destination.write_bytes(b"pre-existing")
    with pytest.raises(ec.OverwriteConflict):
        ec.copy_file_closed(source, destination)
    assert destination.read_bytes() == b"pre-existing", "existing destination bytes never clobbered"


def test_copy_file_closed_destination_symlink_refused(tmp_path):
    source = tmp_path / "src.json"
    source.write_bytes(b"new-bytes")
    victim = tmp_path / "victim"
    victim.write_bytes(b"victim-bytes")
    destination = tmp_path / "dst.json"
    destination.symlink_to(victim)
    with pytest.raises(ec.SymlinkTargetRefused):
        ec.copy_file_closed(source, destination)
    assert victim.read_bytes() == b"victim-bytes", "no write through the destination symlink"


def test_copy_file_closed_destination_directory_collision(tmp_path):
    source = tmp_path / "src.json"
    source.write_bytes(b"new-bytes")
    destination = tmp_path / "dst.json"
    destination.mkdir()
    with pytest.raises(ec.OverwriteConflict):
        ec.copy_file_closed(source, destination)


def test_copy_file_closed_preserve_mode(tmp_path):
    source = tmp_path / "program"
    source.write_bytes(b"#!/bin/sh\n")
    source.chmod(0o755)
    destination = tmp_path / "dst-program"
    ec.copy_file_closed(source, destination, preserve_mode=True)
    assert stat.S_IMODE(destination.stat().st_mode) == 0o755


def test_copy_file_closed_sibling_isolation(tmp_path):
    """Contamination in one handoff never affects a clean sibling copy."""
    victim = tmp_path / "victim"
    victim.write_bytes(b"victim")
    bad = tmp_path / "bad.json"
    bad.symlink_to(victim)
    good = tmp_path / "good.json"
    good.write_bytes(b"good-bytes")
    with pytest.raises(ec.UntrustedSourceRefused):
        ec.copy_file_closed(bad, tmp_path / "dst-bad.json")
    assert ec.copy_file_closed(good, tmp_path / "dst-good.json") == "copied"
    assert (tmp_path / "dst-good.json").read_bytes() == b"good-bytes"


# ============================================================================
# canonical helper: copy_tree_closed
# ============================================================================


def _fixture_tree(root: Path) -> dict[str, bytes]:
    payload = {
        "manifest.json": b'{"fixture": "pack"}\n',
        "sub/member-a.json": b'{"a": 1}\n',
        "sub/deep/member-b.bin": b"\x00\x01\x02",
    }
    for rel, data in payload.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return payload


def test_copy_tree_closed_clean_byte_exact(tmp_path):
    source = tmp_path / "src-tree"
    payload = _fixture_tree(source)
    destination = tmp_path / "dst-tree"
    assert ec.copy_tree_closed(source, destination) == "copied"
    for rel, data in payload.items():
        assert (destination / rel).read_bytes() == data, f"byte-exact copy of {rel}"


def test_copy_tree_closed_nested_symlink_zero_read_zero_write(tmp_path, read_spy):
    source = tmp_path / "src-tree"
    _fixture_tree(source)
    outside = tmp_path / "outside-victim"
    outside.mkdir()
    secret = outside / "secret.json"
    secret.write_bytes(b"outside-secret")
    (source / "sub" / "evil-link").symlink_to(outside, target_is_directory=True)
    destination = tmp_path / "dst-tree"
    with pytest.raises(ec.UntrustedSourceRefused, match="symlink"):
        ec.copy_tree_closed(source, destination)
    assert str(secret) not in read_spy, "victim tree member never read"
    assert not destination.exists(), "zero bytes written anywhere on refusal"


def test_copy_tree_closed_empty_symlink_dir_not_enumerated(tmp_path):
    """A symlink to an empty outside directory still refuses the copy: the
    no-follow walk never descends into it, so emptiness is irrelevant."""
    source = tmp_path / "src-tree"
    _fixture_tree(source)
    empty_outside = tmp_path / "empty-outside"
    empty_outside.mkdir()
    (source / "sub" / "empty-link").symlink_to(empty_outside, target_is_directory=True)
    with pytest.raises(ec.UntrustedSourceRefused, match="symlink"):
        ec.copy_tree_closed(source, tmp_path / "dst-tree")


def test_copy_tree_closed_dangling_symlink_refused(tmp_path):
    source = tmp_path / "src-tree"
    _fixture_tree(source)
    (source / "sub" / "dangling").symlink_to(tmp_path / "nonexistent")
    with pytest.raises(ec.UntrustedSourceRefused, match="symlink"):
        ec.copy_tree_closed(source, tmp_path / "dst-tree")


def test_copy_tree_closed_fifo_member_no_hang(tmp_path):
    source = tmp_path / "src-tree"
    _fixture_tree(source)
    os.mkfifo(source / "sub" / "fifo-member")
    with pytest.raises(ec.UntrustedSourceRefused, match="not a regular file"):
        ec.copy_tree_closed(source, tmp_path / "dst-tree")
    assert not (tmp_path / "dst-tree").exists()


def test_copy_tree_closed_destination_preexisting_conflict(tmp_path):
    source = tmp_path / "src-tree"
    _fixture_tree(source)
    destination = tmp_path / "dst-tree"
    destination.mkdir()
    with pytest.raises(ec.OverwriteConflict):
        ec.copy_tree_closed(source, destination)


def test_copy_tree_closed_source_symlink_refused(tmp_path):
    real = tmp_path / "real-tree"
    _fixture_tree(real)
    link = tmp_path / "src-tree"
    link.symlink_to(real, target_is_directory=True)
    with pytest.raises(ec.UntrustedSourceRefused):
        ec.copy_tree_closed(link, tmp_path / "dst-tree")


def test_copy_tree_closed_nested_empty_directories_carried(tmp_path):
    source = tmp_path / "src-tree"
    _fixture_tree(source)
    (source / "sub" / "empty-dir").mkdir()
    destination = tmp_path / "dst-tree"
    ec.copy_tree_closed(source, destination)
    assert (destination / "sub" / "empty-dir").is_dir()


# ============================================================================
# _run_stage stdout capture closure (real subprocess, fake child executable)
# ============================================================================


def _fake_child(tmp_path: Path, body: str) -> Path:
    child = tmp_path / "fake-mumei"
    child.write_text(f"#!/usr/bin/env python3\n{body}\n", encoding="utf-8")
    child.chmod(0o755)
    return child


def test_run_stage_clean_capture_byte_exact(tmp_path):
    child = _fake_child(tmp_path, "import sys; sys.stdout.write('{\"verdict\": \"verified\"}\\n')")
    work = tmp_path / "work"
    work.mkdir()
    capture = work / "verify.json"
    result = rce._run_stage(child, work, "verify", ["verify"], capture)
    assert result == '{"verdict": "verified"}\n'
    assert capture.read_bytes() == result.encode("utf-8"), "capture file byte-exact with child stdout"


def test_run_stage_capture_preplanted_symlink_no_write_through(tmp_path):
    victim = tmp_path / "victim"
    victim.write_bytes(b"victim-original-bytes")
    body = (
        "import os, sys\n"
        "os.symlink(sys.argv[2], 'verify.json')\n"
        "sys.stdout.write('{}')\n"
    )
    child = _fake_child(tmp_path, body)
    work = tmp_path / "work"
    work.mkdir()
    with pytest.raises(RuntimeError, match="contaminated"):
        rce._run_stage(child, work, "verify", ["verify", str(victim)], work / "verify.json")
    assert victim.read_bytes() == b"victim-original-bytes", "zero bytes written through the symlink"


def test_run_stage_capture_preplanted_regular_file_refused(tmp_path):
    body = (
        "import sys\n"
        "open('verify.json', 'w').write('child-precreated')\n"
        "sys.stdout.write('{}')\n"
    )
    child = _fake_child(tmp_path, body)
    work = tmp_path / "work"
    work.mkdir()
    with pytest.raises(RuntimeError, match="contaminated"):
        rce._run_stage(child, work, "verify", ["verify"], work / "verify.json")


def test_run_stage_capture_preplanted_fifo_no_hang(tmp_path):
    body = (
        "import os, sys\n"
        "os.mkfifo('verify.json')\n"
        "sys.stdout.write('{}')\n"
    )
    child = _fake_child(tmp_path, body)
    work = tmp_path / "work"
    work.mkdir()
    # refusal must be immediate — a write-through-open on a FIFO would hang
    with pytest.raises(RuntimeError, match="contaminated"):
        rce._run_stage(child, work, "verify", ["verify"], work / "verify.json")


# ============================================================================
# produce() integration: child-output handoff attacks and clean byte-exact
# ============================================================================


def fake_run_stage_factory(contaminations: dict | None = None):
    """W4c-style stage fabricator, optionally planting child contamination."""
    contaminations = contaminations or {}

    def fake_run_stage(mumei_bin, output, stage, arguments, stdout_path=None):
        if stage == "version":
            return VERSION_TEXT
        if stage == "verify":
            proof = output / "chain.proof.json"
            if "proof_symlink" in contaminations:
                proof.symlink_to(contaminations["proof_symlink"])
            else:
                proof.write_text(
                    json.dumps({"certificate_hash": CERT_HASH, "verdict": "verified"}), encoding="utf-8"
                )
            log_dir = output / ".mumei"
            log_dir.mkdir(exist_ok=True)
            log = log_dir / "execution-log.jsonl"
            if "log_symlink" in contaminations:
                log.symlink_to(contaminations["log_symlink"])
            else:
                log.write_text(chain_jsonl(), encoding="utf-8")
            if "precreated_manifest_symlink" in contaminations:
                (output / "manifest.json").symlink_to(contaminations["precreated_manifest_symlink"])
            if "precreated_audit_ref_symlink" in contaminations:
                (output / "audit-reference.mm").symlink_to(contaminations["precreated_audit_ref_symlink"])
            if "precreated_audit_ref_fifo" in contaminations:
                os.mkfifo(output / "audit-reference.mm")
            if "precreated_audit_ref_regular" in contaminations:
                (output / "audit-reference.mm").write_bytes(b"child-precreated-regular")
            if stdout_path is not None:
                stdout_path.write_text(json.dumps({"verdict": "verified"}), encoding="utf-8")
            return json.dumps({"verdict": "verified"})
        if stage == "native-bundle build":
            bundle = output / "bundle"
            bundle.mkdir(exist_ok=True)
            record = bundle / "native-bundle.json"
            if "bundle_record_symlink" in contaminations:
                record.symlink_to(contaminations["bundle_record_symlink"])
            elif "bundle_record_fifo" in contaminations:
                os.mkfifo(record)
            else:
                record.write_bytes(b"fixture-native-bundle-json\n")
            (bundle / "proof-cert.json").write_text(
                json.dumps({"certificate_hash": BUNDLE_CERT_HASH}), encoding="utf-8"
            )
            (bundle / "program.ll").write_bytes(b"fixture-program-ll\n")
            (bundle / "program.o").write_bytes(b"fixture-program-o\n")
            (bundle / "program").write_bytes(b"fixture-program\n")
            return ""
        if stage in ("native-bundle recheck-llvm", "native-bundle verify", "native-bundle accept-object"):
            payload = json.dumps({"stage": stage, "status": "ok"})
            if stdout_path is not None:
                stdout_path.write_text(payload, encoding="utf-8")
            return payload
        raise AssertionError(f"unexpected stage {stage!r}")

    return fake_run_stage


def fake_run_bench_stage_factory(contaminations: dict | None = None):
    contaminations = contaminations or {}

    def fake_run_bench_stage(repository, mumei_bin, report_path, retained_root):
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps({"case": BENCH_CASE, "status": "ok"}), encoding="utf-8")
        fixed = retained_root / BENCH_CASE / "fixed"
        (fixed / "bundle").mkdir(parents=True, exist_ok=True)
        (fixed / "case.mm").write_bytes(b"fixture-bench-case-mm\n")
        for name in ("native-bundle.json", "proof-cert.json", "program.ll", "program.o", "program"):
            member = fixed / "bundle" / name
            if "bench_member_symlink" in contaminations and name == "native-bundle.json":
                member.symlink_to(contaminations["bench_member_symlink"])
            else:
                member.write_bytes(f"fixture-bench-{name}\n".encode())
        return 0.001

    return fake_run_bench_stage


def fake_build_evidence_pack_factory(contaminations: dict | None = None):
    contaminations = contaminations or {}

    def fake_build_evidence_pack(scenario_dir, output_dir, agent_repo, agent_python, mumei_bin, native_bundle_record):
        pack = output_dir / "evidence-pack"
        pack.mkdir(parents=True, exist_ok=True)
        (pack / "manifest.json").write_text(json.dumps({"schema": "fixture-pack"}), encoding="utf-8")
        member = pack / "extra-member.json"
        if "pack_member_symlink" in contaminations:
            member.symlink_to(contaminations["pack_member_symlink"])
        else:
            member.write_text(json.dumps({"extra": True}), encoding="utf-8")

    return fake_build_evidence_pack


def _no_witness(chain_head, directory):
    return None


def make_harness(tmp_path, monkeypatch, contaminations: dict | None = None):
    for variable in ("GITHUB_RUN_ID", "GITHUB_REPOSITORY", "GITHUB_RUN_ATTEMPT", "GITHUB_SHA", "GITHUB_WORKFLOW"):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setattr(rce, "_run_stage", fake_run_stage_factory(contaminations))
    monkeypatch.setattr(rce, "_run_bench_stage", fake_run_bench_stage_factory(contaminations))
    monkeypatch.setattr(
        rce.build_ci_evidence_pack, "build_evidence_pack", fake_build_evidence_pack_factory(contaminations)
    )
    monkeypatch.setattr(rce.tsa_witness, "attempt_witness", _no_witness)
    monkeypatch.setattr(rce.sigsum_witness, "attempt_witness", _no_witness)
    binary = tmp_path / "mumei-bin"
    binary.write_bytes(b"fixture-binary")
    source = tmp_path / "chain.mm"
    source.write_bytes(b"fixture-chain-source\n")
    return {
        "binary": binary,
        "source": source,
        "agent_repo": tmp_path / "agent-repo",
        "agent_python": tmp_path / "agent-python",
    }


def produce(harness, output):
    return rce.produce(
        harness["binary"], harness["source"], output, harness["agent_repo"], harness["agent_python"]
    )


# Byte-exact regression pins: this digest map was generated by running the
# PRE-MIGRATION produce() (origin/main b17d77f8, before the W5a handoff
# migration) against the identical fabricated fixtures below, and verified
# byte-identical against the migrated implementation before pinning. The
# migration therefore provably changes no output byte on clean input.
# Witness acquisition is a no-op fake in both runs, so no network/witness
# bytes participate; audit-reference.mm covers the real repo reference
# contract fixture (scenarios/ci_evidence_pack/reference/safe_divide.mm).
PRE_MIGRATION_TREE_PINS = {
    "audit-pack/extra-member.json": "1e0156cdf2c4bb0ea31919c1ec04363ca53e7bbf5091811bb77aed38d0b24d66",
    "audit-pack/manifest.json": "301f85a2e2fc6e1a264b13ca411bdf34106174feefe9d84ed641a3a40a7085e3",
    "audit-reference.mm": "86f1aaa9c846a26dafaa584b0ffb529525b4f83a40b33c61bd0c86ba66955639",
    "bench/bundle/native-bundle.json": "ea038a1725703171d3d5177c3e999007ea8780c3b2fe3844c4eca56a0ab9a4d8",
    "bench/bundle/program": "471329294db43f102b0d8a99f962001e311c7c8dd8734d7b14b4a2794372f5ea",
    "bench/bundle/program.ll": "4bbf72dec41dc28dff407bb8db0bdb0ef47e75a41b505b7983d8047cb2f4f935",
    "bench/bundle/program.o": "99722edb703a55ae08c128c03b2589f4a8c27ec20ad1c5e7dc4e609873d4fab1",
    "bench/bundle/proof-cert.json": "34248de7347440362ecf2f133e302cacc9e09a95ffe52a7bb51193fa6a79d0df",
    "bench/case.mm": "dda428e2ffddd6896d5550f0b0ea3fe3448b4ca3e1110cc5d972de654e6a9e96",
    "bench/machine_tv_bench.json": "9aa77c4787cb1405dbee947c807ad9071dffab1a2742e17afc491974a4d44d5c",
    "bundle/native-bundle.json": "d3b6ae40fe0e3a3163691c40aaf7203acd52e7c61bdb62114ed0631d6db32433",
    "bundle/program": "50a472bf32d0f60b0ccafdee4e63d9b751f38f187f1b22bcda8c364e74739560",
    "bundle/program.ll": "038a80ecc42e0996084600b77661db2617af28f6d7f1e1af7d5f9b01898e676a",
    "bundle/program.o": "0fa4054562e885794570d6943a41ba1fa7cbc67fe22fdaa3bb5387c3d536fec5",
    "bundle/proof-cert.json": "dcafc24c841a4d44f92f57e973e8ced1cd64f51a8715ec38d0eb7c767c51b1ea",
    "chain-evidence.json": "fdf29ff1e4da0893392e4f849ee1b424e23f34db7a4b7066ca88f2f98f219f7b",
    "chain.mm": "9a704456b0b327b939fe10722979d3516051dbd85ff3088c786341c27a740af1",
    "chain.proof.json": "acaa19069730182ffcbedc66e1c1b8cff539be5c314313e78fb2a6e59db6dcb7",
    "evidence.json": "170e6f0a70069df626884d6b9428d667560a77ce79f6765c840c5b6233d65a2d",
    "execution-log.jsonl": "80aa2b5f7d0e1ff95146958abc93f6a4ba390e46ebf942044f3b2fe3645d4110",
    "machine-tv.json": "ca55cbc964d27e01f0d3c8dd1738464e8e8c4d29a1ad6305fadfda79ba4a3cc7",
    "verify-result.json": "60d5f7755a15b80cf44d1023fc739091aed5293249ffed99ccca71dc94943464",
}
PRE_MIGRATION_SUMMARY_SHA256 = "fdf29ff1e4da0893392e4f849ee1b424e23f34db7a4b7066ca88f2f98f219f7b"
PRE_MIGRATION_SUMMARY_BYTES = 3310


def test_produce_clean_tree_byte_exact_pre_migration_pins(tmp_path, monkeypatch):
    """The migrated handoff produces a byte-identical evidence tree to the
    pre-migration implementation: every artifact digest matches the pin map
    generated by the pre-migration produce() on identical fabricated input."""
    harness = make_harness(tmp_path, monkeypatch)
    output = produce(harness, tmp_path / "out")
    tree = snap(output)
    assert tree == PRE_MIGRATION_TREE_PINS, (
        "evidence tree digests diverge from the pre-migration pin map: "
        + json.dumps({k: (tree.get(k), PRE_MIGRATION_TREE_PINS.get(k)) for k in set(tree) | set(PRE_MIGRATION_TREE_PINS) if tree.get(k) != PRE_MIGRATION_TREE_PINS.get(k)}, indent=2)
    )
    summary = (output / "chain-evidence.json").read_bytes()
    assert sha(summary) == PRE_MIGRATION_SUMMARY_SHA256
    assert len(summary) == PRE_MIGRATION_SUMMARY_BYTES


def test_produce_clean_handoffs_publish_complete_tree(tmp_path, monkeypatch):
    """Nonvacuity: with clean child output the migrated handoffs publish the
    complete evidence tree — real bytes at every required artifact."""
    harness = make_harness(tmp_path, monkeypatch)
    output = produce(harness, tmp_path / "out")
    tree = snap(output)
    for relative in REQUIRED_ARTIFACTS:
        assert relative in tree, f"missing {relative}"
    assert "audit-pack/extra-member.json" in tree
    assert "chain-evidence.json" in tree
    summary = json.loads((output / "chain-evidence.json").read_text())
    assert summary["schema_version"] == "mumei-demo.chain-evidence/v4"
    assert summary["claims"]["certificate_hash"] == CERT_HASH


def test_produce_execution_log_symlink_zero_read(tmp_path, monkeypatch, read_spy):
    victim = tmp_path / "log-victim"
    victim.write_bytes(b"victim-log-bytes")
    harness = make_harness(tmp_path, monkeypatch, {"log_symlink": victim})
    with pytest.raises(RuntimeError, match="copy-execution-log"):
        produce(harness, tmp_path / "out")
    assert str(victim) not in read_spy, "symlinked execution log victim never read"
    assert not (tmp_path / "out").exists() or not any((tmp_path / "out").iterdir()), "nothing published"


def test_produce_bundle_record_symlink_zero_read(tmp_path, monkeypatch, read_spy):
    victim = tmp_path / "bundle-victim"
    victim.write_bytes(b"victim-bundle-bytes")
    harness = make_harness(tmp_path, monkeypatch, {"bundle_record_symlink": victim})
    with pytest.raises(RuntimeError, match="contaminated bundle record"):
        produce(harness, tmp_path / "out")
    assert str(victim) not in read_spy, "symlinked bundle record never hashed/read"


def test_produce_bundle_record_byte_identical_symlink_still_refused(tmp_path, monkeypatch):
    victim = tmp_path / "bundle-victim"
    victim.write_bytes(b"fixture-native-bundle-json\n")  # byte-identical to the honest fixture
    harness = make_harness(tmp_path, monkeypatch, {"bundle_record_symlink": victim})
    with pytest.raises(RuntimeError, match="contaminated bundle record"):
        produce(harness, tmp_path / "out")


def test_produce_bundle_record_fifo_no_hang(tmp_path, monkeypatch):
    harness = make_harness(tmp_path, monkeypatch, {"bundle_record_fifo": True})
    with pytest.raises(RuntimeError, match="contaminated bundle record"):
        produce(harness, tmp_path / "out")


def test_produce_precreated_manifest_symlink_no_write_through(tmp_path, monkeypatch):
    victim = tmp_path / "manifest-victim"
    victim.write_bytes(b"victim-manifest-bytes")
    harness = make_harness(tmp_path, monkeypatch, {"precreated_manifest_symlink": victim})
    with pytest.raises(RuntimeError, match="write-manifest"):
        produce(harness, tmp_path / "out")
    assert victim.read_bytes() == b"victim-manifest-bytes", "manifest never written through the symlink"


def test_produce_bench_member_symlink_zero_read(tmp_path, monkeypatch, read_spy):
    victim = tmp_path / "bench-victim"
    victim.write_bytes(b"victim-bench-bytes")
    harness = make_harness(tmp_path, monkeypatch, {"bench_member_symlink": victim})
    with pytest.raises(RuntimeError, match="bench"):
        produce(harness, tmp_path / "out")
    assert str(victim) not in read_spy, "symlinked bench bundle member never copied/read"


def test_produce_audit_pack_member_symlink_zero_read(tmp_path, monkeypatch, read_spy):
    victim = tmp_path / "pack-victim"
    victim.write_bytes(b"victim-pack-bytes")
    harness = make_harness(tmp_path, monkeypatch, {"pack_member_symlink": victim})
    with pytest.raises(RuntimeError, match="audit-pack"):
        produce(harness, tmp_path / "out")
    assert str(victim) not in read_spy, "symlinked evidence-pack member never copied/read"


def test_produce_execution_log_dangling_symlink_not_misclassified(tmp_path, monkeypatch):
    """Error honesty: a dangling symlink at .mumei/execution-log.jsonl is
    contamination, never misreported as ordinary absence ('could not find')."""
    dangling = tmp_path / "nonexistent-target"
    harness = make_harness(tmp_path, monkeypatch, {"log_symlink": dangling})
    with pytest.raises(RuntimeError, match="copy-execution-log") as excinfo:
        produce(harness, tmp_path / "out")
    assert "could not find" not in str(excinfo.value), "contamination must not be misclassified as absence"


def test_produce_audit_reference_precreated_symlink_no_write_through(tmp_path, monkeypatch):
    """A child stage pre-creates audit-reference.mm as a victim symlink in the
    scratch cwd before the parent's static-contract copy; the copy must be
    refused with zero bytes written through — victim unchanged."""
    victim = tmp_path / "audit-ref-victim"
    victim.write_bytes(b"victim-audit-ref-bytes")
    harness = make_harness(tmp_path, monkeypatch, {"precreated_audit_ref_symlink": victim})
    with pytest.raises(RuntimeError, match="audit-pack"):
        produce(harness, tmp_path / "out")
    assert victim.read_bytes() == b"victim-audit-ref-bytes", "no write through the child-precreated symlink"


def test_produce_audit_reference_precreated_fifo_no_hang(tmp_path, monkeypatch):
    """A child stage pre-creates audit-reference.mm as a FIFO; the copy must
    refuse immediately — a follow-the-copy write or open would hang."""
    harness = make_harness(tmp_path, monkeypatch, {"precreated_audit_ref_fifo": True})
    with pytest.raises(RuntimeError, match="audit-pack"):
        produce(harness, tmp_path / "out")


def test_produce_audit_reference_precreated_regular_file_refused(tmp_path, monkeypatch):
    """Even a regular pre-created file at the destination is contamination
    in a fresh scratch tree — exclusive create refuses, never overwrites."""
    harness = make_harness(tmp_path, monkeypatch, {"precreated_audit_ref_regular": True})
    with pytest.raises(RuntimeError, match="audit-pack"):
        produce(harness, tmp_path / "out")


def test_produce_audit_reference_clean_copy_byte_exact(tmp_path, monkeypatch):
    """Nonvacuity: with no child pre-planting, the static contract copy
    lands byte-exact at audit-reference.mm inside the published tree."""
    harness = make_harness(tmp_path, monkeypatch)
    output = produce(harness, tmp_path / "out")
    reference = Path(__file__).parent.parent / "scenarios" / "ci_evidence_pack" / "reference" / "safe_divide.mm"
    assert (output / "audit-reference.mm").read_bytes() == reference.read_bytes()


def test_produce_contamination_publishes_no_partial_evidence(tmp_path, monkeypatch):
    victim = tmp_path / "bundle-victim"
    victim.write_bytes(b"victim")
    harness = make_harness(tmp_path, monkeypatch, {"bundle_record_symlink": victim})
    with pytest.raises(RuntimeError):
        produce(harness, tmp_path / "out")
    output = tmp_path / "out"
    assert not output.exists() or not any(output.iterdir()), "no partial evidence at the final path"
    residue = [p for p in tmp_path.iterdir() if ".staging-" in p.name]
    assert residue == [], "no staging residue left behind"


# ============================================================================
# verify_chain_evidence replay manifest write closure
# ============================================================================


def test_replay_manifest_clean_write_nonvacuity(tmp_path):
    target = tmp_path / "manifest.json"
    payload = b'{"schema_version": "mumei.bundle-verification/v1"}\n'
    assert vce._write_replay_manifest(target, payload) is None
    assert target.read_bytes() == payload


def test_replay_manifest_preplanted_symlink_refused(tmp_path):
    victim = tmp_path / "victim"
    victim.write_bytes(b"victim-original")
    target = tmp_path / "manifest.json"
    target.symlink_to(victim)
    detail = vce._write_replay_manifest(target, b"payload")
    assert detail is not None and "contaminated" in detail
    assert victim.read_bytes() == b"victim-original", "zero bytes written through the symlink"


def test_replay_manifest_preplanted_regular_file_refused(tmp_path):
    target = tmp_path / "manifest.json"
    target.write_bytes(b"child-precreated")
    detail = vce._write_replay_manifest(target, b"payload")
    assert detail is not None
    assert target.read_bytes() == b"child-precreated"


def test_replay_manifest_preplanted_fifo_no_hang(tmp_path):
    target = tmp_path / "manifest.json"
    os.mkfifo(target)
    detail = vce._write_replay_manifest(target, b"payload")
    assert detail is not None, "FIFO refused immediately rather than hanging the write"


# ============================================================================
# verify_chain_evidence._replay integration: fake verify-cert child attacks
# ============================================================================


def _stage_replay_evidence_root(root: Path) -> None:
    """Minimal static fixture tree satisfying _regular_file replay staging."""
    for relative in vce._REPLAY_FILES:
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(f"fixture-{relative}\n".encode())
    (root / "verify-result.json").write_text(
        json.dumps({"inputs": {"chain.mm": "fixture-input", "evidence.json": "fixture-evidence"}}),
        encoding="utf-8",
    )


def _fake_verify_cert_child(tmp_path: Path, *, precreate_manifest_victim: Path | None) -> Path:
    """Fake mumei binary: verify-cert exits 0 (optionally pre-creating a
    manifest.json symlink in its working directory, exactly what a malicious
    or input-induced child could do); native-bundle verify emits an accepted
    verdict with inputs matching the staged verify-result fixture."""
    precreate = ""
    if precreate_manifest_victim is not None:
        precreate = (
            "import os\n"
            "if not os.path.lexists('manifest.json'):\n"
            f"    os.symlink({str(precreate_manifest_victim)!r}, 'manifest.json')\n"
        )
    verdict = json.dumps(
        {
            "verdict": "accepted",
            "layers": [],
            "inputs": {"chain.mm": "fixture-input", "evidence.json": "fixture-evidence"},
        }
    )
    body = (
        "import sys\n"
        + precreate
        + "if sys.argv[1] == 'verify-cert':\n"
        + "    sys.exit(0)\n"
        + "if sys.argv[1:3] == ['native-bundle', 'verify']:\n"
        + f"    sys.stdout.write({verdict!r})\n"
        + "    sys.exit(0)\n"
        + "sys.exit(0)\n"
    )
    child = tmp_path / "fake-mumei-verify"
    child.write_text(f"#!/usr/bin/env python3\n{body}", encoding="utf-8")
    child.chmod(0o755)
    return child


def test_replay_integration_precreated_manifest_symlink_zero_write(tmp_path, monkeypatch):
    """End-to-end through _replay: a fake verify-cert child pre-creates
    manifest.json as a symlink inside the replay scratch root; the parent's
    canonical manifest write must be refused with zero bytes written through
    and the native_bundle_verify check must fail closed."""
    victim = tmp_path / "victim"
    victim.write_bytes(b"victim-original-bytes")
    root = tmp_path / "evidence-root"
    root.mkdir()
    _stage_replay_evidence_root(root)
    child = _fake_verify_cert_child(tmp_path, precreate_manifest_victim=victim)
    monkeypatch.setattr(
        vce.verify_ci_evidence_pack,
        "verify_evidence_pack",
        lambda *a, **k: {"reference_proof_revalidation": "performed"},
    )
    checks = vce._replay(root, child)
    third = next(c for c in checks if c["name"] == "native_bundle_verify")
    assert third["ok"] is False
    assert "contaminated" in third["detail"]
    assert victim.read_bytes() == b"victim-original-bytes", "zero bytes written through the child-precreated symlink"


def test_replay_integration_clean_manifest_accepted(tmp_path, monkeypatch):
    """Nonvacuity: with a clean fake child the manifest write succeeds and
    the native_bundle_verify replay check accepts — the closure does not
    reject legitimate output."""
    root = tmp_path / "evidence-root"
    root.mkdir()
    _stage_replay_evidence_root(root)
    child = _fake_verify_cert_child(tmp_path, precreate_manifest_victim=None)
    monkeypatch.setattr(
        vce.verify_ci_evidence_pack,
        "verify_evidence_pack",
        lambda *a, **k: {"reference_proof_revalidation": "performed"},
    )
    checks = vce._replay(root, child)
    third = next(c for c in checks if c["name"] == "native_bundle_verify")
    assert third["ok"] is True, f"clean replay must accept: {third['detail']}"


def test_replay_integration_child_repoints_staged_input_zero_read(tmp_path, monkeypatch, read_spy):
    """A fake verify-cert child replaces the staged bundle record with a
    symlink after staging; the parent digest recomputation reads zero victim
    bytes and the check fails closed."""
    victim = tmp_path / "record-victim"
    victim.write_bytes(b"victim-record-bytes")
    root = tmp_path / "evidence-root"
    root.mkdir()
    _stage_replay_evidence_root(root)
    repoint = (
        "import os\n"
        "target = os.path.join('bundle', 'native-bundle.json')\n"
        "if os.path.lexists(target) and not os.path.islink(target):\n"
        "    os.unlink(target)\n"
        f"    os.symlink({str(victim)!r}, target)\n"
    )
    verdict = json.dumps({"verdict": "accepted", "layers": [], "inputs": {"chain.mm": "fixture-input", "evidence.json": "fixture-evidence"}})
    body = (
        "import sys\n"
        + repoint
        + "if sys.argv[1] == 'verify-cert':\n"
        + "    sys.exit(0)\n"
        + "if sys.argv[1:3] == ['native-bundle', 'verify']:\n"
        + f"    sys.stdout.write({verdict!r})\n"
        + "    sys.exit(0)\n"
        + "sys.exit(0)\n"
    )
    child = tmp_path / "fake-mumei-verify"
    child.write_text(f"#!/usr/bin/env python3\n{body}", encoding="utf-8")
    child.chmod(0o755)
    monkeypatch.setattr(
        vce.verify_ci_evidence_pack,
        "verify_evidence_pack",
        lambda *a, **k: {"reference_proof_revalidation": "performed"},
    )
    checks = vce._replay(root, child)
    third = next(c for c in checks if c["name"] == "native_bundle_verify")
    assert third["ok"] is False
    assert "contaminated" in third["detail"]
    assert str(victim) not in read_spy, "victim bytes never read as a replay input"


# ============================================================================
# run_native_replay child-created out.jsonl read closure
# ============================================================================


def test_replay_output_clean_read_nonvacuity(tmp_path):
    out = tmp_path / "out.jsonl"
    out.write_text('{"case": "c1", "result": 1}\n', encoding="utf-8")
    assert read_child_replay_output(out) == '{"case": "c1", "result": 1}\n'


def test_replay_output_absent_preserves_legacy_empty_semantics(tmp_path):
    assert read_child_replay_output(tmp_path / "out.jsonl") == ""


def test_replay_output_symlink_victim_zero_read(tmp_path, read_spy):
    victim = tmp_path / "victim.jsonl"
    victim.write_bytes(b'{"case": "evil"}\n')
    link = tmp_path / "out.jsonl"
    link.symlink_to(victim)
    with pytest.raises(RuntimeError, match="contaminated"):
        read_child_replay_output(link)
    assert str(victim) not in read_spy, "victim bytes never parsed as replay rows"


def test_replay_output_byte_identical_symlink_still_refused(tmp_path):
    victim = tmp_path / "victim.jsonl"
    victim.write_bytes(b"same")
    link = tmp_path / "out.jsonl"
    link.symlink_to(victim)
    with pytest.raises(RuntimeError, match="contaminated"):
        read_child_replay_output(link)


def test_replay_output_fifo_no_hang(tmp_path):
    fifo = tmp_path / "out.jsonl"
    os.mkfifo(fifo)
    with pytest.raises(RuntimeError, match="contaminated"):
        read_child_replay_output(fifo)


def test_replay_output_directory_refused(tmp_path):
    directory = tmp_path / "out.jsonl"
    directory.mkdir()
    with pytest.raises(RuntimeError, match="contaminated"):
        read_child_replay_output(directory)


# ---- end-to-end through run_native_driver with a fake go/cargo child ----


def _fake_child_subprocess(monkeypatch, module, victim: Path | None, rows: list[dict] | None = None):
    """Replace subprocess.run inside run_native_replay with a fake child that
    simulates exactly the filesystem effect a real Go/Rust replay child can
    produce: out.jsonl as a symlink to an outside victim (attack) or a
    regular file of JSONL rows (clean). No toolchain ever executes."""

    def fake_run(cmd, **kwargs):
        env = kwargs.get("env") or {}
        out_path = env.get("REPLAY_OUT")
        assert out_path, "fake child expects REPLAY_OUT wiring"
        out = Path(out_path)
        if victim is not None:
            out.symlink_to(victim)
        else:
            out.write_text("".join(json.dumps(r) + "\n" for r in (rows or [])), encoding="utf-8")

        class Result:
            returncode = 0
            stdout = ""
            stderr = ""

        return Result()

    monkeypatch.setattr(module.subprocess, "run", fake_run)


def test_native_driver_go_child_symlinked_out_jsonl_zero_read(tmp_path, monkeypatch, read_spy):
    import run_native_replay as rnr

    victim = tmp_path / "victim.jsonl"
    victim.write_bytes(b'{"case": "evil", "result": 999}\n')
    tree = tmp_path / "specimen"
    tree.mkdir()
    _fake_child_subprocess(monkeypatch, rnr, victim)
    requests = [{"case": "c1", "values": {"x": 1}}]
    with pytest.raises(RuntimeError, match="contaminated"):
        rnr.run_native_driver("go", "go-01-inventory-api", tree, requests)
    assert str(victim) not in read_spy, "victim bytes never read as replay rows through the child-planted symlink"


def test_native_driver_rust_child_symlinked_out_jsonl_zero_read(tmp_path, monkeypatch, read_spy):
    import run_native_replay as rnr

    victim = tmp_path / "victim.jsonl"
    victim.write_bytes(b'{"case": "evil", "result": 999}\n')
    tree = tmp_path / "specimen"
    (tree / "src").mkdir(parents=True)
    (tree / "src" / "main.rs").write_text("fn main() {}\n", encoding="utf-8")
    _fake_child_subprocess(monkeypatch, rnr, victim)
    requests = [{"case": "c1", "values": {"x": 1}}]
    with pytest.raises(RuntimeError, match="contaminated"):
        rnr.run_native_driver("rust", "rs-01-bank-core", tree, requests)
    assert str(victim) not in read_spy


def test_native_driver_go_child_clean_rows_nonvacuity(tmp_path, monkeypatch):
    import run_native_replay as rnr

    tree = tmp_path / "specimen"
    tree.mkdir()
    rows = [{"case": "c1", "result": 42}]
    _fake_child_subprocess(monkeypatch, rnr, None, rows)
    result = rnr.run_native_driver("go", "go-01-inventory-api", tree, [{"case": "c1", "values": {"x": 1}}])
    assert result["c1"]["result"] == 42, "clean child output flows through byte-exact"
