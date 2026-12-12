"""W4b containment tests — CI evidence-pack controlled tree replacement.

workspace/ and evidence-pack/ are regenerable output: replacement is
acceptable, but only through closed staging + validated swap — never by
following pre-planted symlinks or destructive reset before a known-good
rebuild. Subprocess measurement internals are monkeypatched fakes; no audit
or target execution happens here.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import build_ci_evidence_pack as pack  # noqa: E402

REPO_ROOT = Path(__file__).parent.parent
SCENARIO_DIR = REPO_ROOT / "scenarios" / "ci_evidence_pack"
SENTINEL = b"fake-test-sentinel-not-a-real-secret"


def _completed(stdout: str = "", returncode: int = 0) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(args=[], returncode=returncode, stdout=stdout, stderr="")


@pytest.fixture(autouse=True)
def migration_execution_unsupported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pack, "migration_execution_supported", lambda **_kwargs: False)


def install_fakes(monkeypatch: pytest.MonkeyPatch, *, fail_build: bool = False) -> None:
    audit = {
        key: []
        for key in (
            "spec_health_issues",
            "verification_violations",
            "cross_validation_gaps",
            "migration_hints",
            "healed_files",
            "heal_errors",
            "trusted_atoms",
        )
    }
    audit.update({
        "verification_status": "unverifiable",
        "next_steps": [],
        "source_file": str(SCENARIO_DIR / "src" / "ledger.py"),
        "migration_hints": [
            {"function_name": "divide", "priority": "high", "reason": "spec precondition assumed",
             "skeleton": "atom divide", "next_step": "review"}
        ],
    })

    def fake_audit(**kwargs):
        kwargs["sarif_output"].write_text(json.dumps({"version": "2.1.0", "runs": [{"results": []}]}), encoding="utf-8")
        kwargs["write_baseline"].write_text(
            json.dumps({"version": pack.BASELINE_SCHEMA, "fingerprints": ["fingerprint-a"]}), encoding="utf-8")
        return audit, _completed(json.dumps(audit))

    def fake_verify(*, pack_dir: Path, **kwargs):
        if fail_build:
            raise pack.EvidencePackError("induced build failure — verification could not complete")
        (pack_dir / "reference.proof.json").write_text(json.dumps({"all_verified": True}), encoding="utf-8")
        return (
            {
                "schema": "mumei-demo.reference-verification/v1",
                "reference_contract": "reference/safe_divide.mm",
                "proof_certificate": "reference.proof.json",
                "verify_exit_code": 0,
                "verify_cert_exit_code": 0,
                "all_verified": True,
                "atoms": [{"name": "divide", "status": "verified", "z3_check_result": "unsat"}],
                "boundary": "reference only",
            },
            "verify log",
            "recheck log",
        )

    monkeypatch.setattr(pack, "run_audit", fake_audit)
    monkeypatch.setattr(pack, "run_reference_verification", fake_verify)


def build(tmp_path: Path, output_dir: Path) -> dict:
    agent_python = tmp_path / "agent-python"
    mumei_bin = tmp_path / "mumei"
    agent_python.write_text("", encoding="utf-8")
    mumei_bin.write_text("", encoding="utf-8")
    return pack.build_evidence_pack(
        scenario_dir=SCENARIO_DIR,
        output_dir=output_dir,
        agent_repo=tmp_path,
        agent_python=agent_python,
        mumei_bin=mumei_bin,
        env={},
    )


# ---------- clean build nonvacuity ----------

def test_clean_build_writes_real_bytes(tmp_path, monkeypatch):
    install_fakes(monkeypatch)
    out = tmp_path / "out"
    manifest = build(tmp_path, out)
    pack_dir = out / "evidence-pack"
    assert (pack_dir / "manifest.json").is_file()
    assert (pack_dir / "audit.sarif").is_file()
    assert (pack_dir / "audit.json").stat().st_size > 10
    assert manifest["schema"] == "mumei-demo.ci-evidence-pack/v2"
    assert (out / "workspace").is_dir()


# ---------- output root/child closures ----------

def test_output_root_symlink_refused_no_write(tmp_path, monkeypatch):
    install_fakes(monkeypatch)
    victim_dir = tmp_path / "victim-dir"
    victim_dir.mkdir()
    (victim_dir / "victim.txt").write_bytes(SENTINEL)
    link = tmp_path / "link-out"
    link.symlink_to(victim_dir)
    with pytest.raises(pack.EvidencePackError):
        build(tmp_path, link)
    assert victim_dir.joinpath("victim.txt").read_bytes() == SENTINEL
    assert len(list(victim_dir.iterdir())) == 1


def test_output_parent_symlink_refused(tmp_path, monkeypatch):
    install_fakes(monkeypatch)
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "parent-link"
    link.symlink_to(real)
    with pytest.raises(pack.EvidencePackError):
        build(tmp_path, link / "out")
    assert not (real / "out").exists()


@pytest.mark.parametrize("child", ["workspace", "evidence-pack"])
def test_output_child_symlink_refused_no_delete_redirect(tmp_path, monkeypatch, child):
    """A pre-planted symlink at the fixed child name must never be followed
    or deleted-through: the destructive reset used to rmtree whatever the
    child pointed into."""
    install_fakes(monkeypatch)
    out = tmp_path / "out"
    out.mkdir()
    victim = tmp_path / "victim-real"
    victim.mkdir()
    (victim / "victim.txt").write_bytes(SENTINEL)
    (out / child).symlink_to(victim)
    with pytest.raises(pack.EvidencePackError):
        build(tmp_path, out)
    assert victim.joinpath("victim.txt").read_bytes() == SENTINEL, "delete redirect closed"
    assert (out / child).is_symlink(), "the planted symlink itself is never removed or replaced"


@pytest.mark.parametrize("child", ["workspace", "evidence-pack"])
def test_output_child_nonregular_refused(tmp_path, monkeypatch, child):
    install_fakes(monkeypatch)
    out = tmp_path / "out"
    out.mkdir()
    (out / child).write_bytes(b"i am a file")
    with pytest.raises(pack.EvidencePackError):
        build(tmp_path, out)
    assert (out / child).read_bytes() == b"i am a file"


# ---------- controlled replacement semantics ----------

def test_failed_rebuild_preserves_preexisting_pack(tmp_path, monkeypatch):
    """chosen contract: a failed BUILD never destroys or degrades the
    previously issued pack — replacement happens only after the new pack is
    completely built and validated."""
    install_fakes(monkeypatch)
    out = tmp_path / "out"
    build(tmp_path, out)
    pack_dir = out / "evidence-pack"
    original_manifest = (pack_dir / "manifest.json").read_bytes()
    # second build with induced failure
    install_fakes(monkeypatch, fail_build=True)
    with pytest.raises(pack.EvidencePackError):
        build(tmp_path, out)
    assert (pack_dir / "manifest.json").read_bytes() == original_manifest, "old pack fully preserved"
    assert (pack_dir / "audit.sarif").is_file()


def test_successful_rebuild_replaces_pack(tmp_path, monkeypatch):
    install_fakes(monkeypatch)
    out = tmp_path / "out"
    build(tmp_path, out)
    pack_dir = out / "evidence-pack"
    (pack_dir / "stale-marker.txt").write_bytes(b"stale")
    build(tmp_path, out)
    assert not (pack_dir / "stale-marker.txt").exists(), "controlled replacement swaps the whole tree"
    assert (pack_dir / "manifest.json").is_file()


def test_no_staging_or_moved_aside_residue(tmp_path, monkeypatch):
    install_fakes(monkeypatch)
    out = tmp_path / "out"
    build(tmp_path, out)
    build(tmp_path, out)
    residue = [n for n in (p.name for p in out.iterdir()) if "staging" in n or "w4b-old" in n or "tmp-containment" in n]
    assert residue == [], residue


def test_no_residue_after_failed_build(tmp_path, monkeypatch):
    install_fakes(monkeypatch)
    out = tmp_path / "out"
    build(tmp_path, out)
    install_fakes(monkeypatch, fail_build=True)
    with pytest.raises(pack.EvidencePackError):
        build(tmp_path, out)
    residue = [n for n in (p.name for p in out.iterdir()) if "staging" in n or "w4b-old" in n or "tmp-containment" in n]
    assert residue == [], residue


# ---------- rebuild byte determinism ----------

def test_rebuild_deterministic_bytes(tmp_path, monkeypatch):
    install_fakes(monkeypatch)
    out1 = tmp_path / "out1"
    out2 = tmp_path / "out2"
    build(tmp_path, out1)
    build(tmp_path, out2)
    def snap(root):
        base = root / "evidence-pack"
        return {str(p.relative_to(base)): p.read_bytes() for p in sorted(base.rglob("*")) if p.is_file()
                and p.name not in ("audit.stderr.log", "reference-verify.log", "reference-verify-cert.log")}
    s1, s2 = snap(out1), snap(out2)
    assert set(s1) == set(s2)
    diffs = [k for k in s1 if s1[k] != s2[k]]
    # audit.json embeds the redacted source path — deterministic across runs
    assert diffs == [], f"deterministic artifacts must be byte-identical across rebuilds: {diffs}"


# ---------- sentinel nonpropagation ----------

def test_sentinel_env_not_propagated_to_packager_metadata(tmp_path, monkeypatch, capsys):
    install_fakes(monkeypatch)
    monkeypatch.setenv("FAKE_SENTINEL_CONFIG", "fake-test-sentinel-not-a-real-secret")
    out = tmp_path / "out"
    build(tmp_path, out)
    captured = capsys.readouterr()
    assert "fake-test-sentinel-not-a-real-secret" not in captured.out + captured.err
    manifest_bytes = (out / "evidence-pack" / "manifest.json").read_bytes()
    assert SENTINEL not in manifest_bytes
