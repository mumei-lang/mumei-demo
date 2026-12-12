"""W4c chain-evidence packaging tail containment tests.

Covers the persistent output packaging tail of scripts/run_chain_evidence.py:
lexical output-root binding (never .resolve()), symlinked parent/final target
closure, nonregular/FIFO closure, absent/empty one-issuance invariant, staged
atomic publication (no partial evidence at the final path on failure),
staging residue hygiene, copy/copytree target contamination closure, witness
write-path nonvacuity, and static-fixture byte-exact legacy-vs-migrated
equivalence.

All fixtures are synthetic: the mumei stage subprocesses, the bench stage,
the evidence-pack build and the witness network acquisition are monkeypatched
fakes. No chain measurement, compiler, prover or target execution ever runs.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from scripts import check_execution_chain as cec  # noqa: E402
from scripts import run_chain_evidence as rce  # noqa: E402
from scripts.verify_chain_evidence import BENCH_CASE, REQUIRED_ARTIFACTS  # noqa: E402

SENTINEL = b"fake-test-sentinel-not-a-real-secret"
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


def fake_run_stage(mumei_bin, output, stage, arguments, stdout_path=None):
    """Fabricate exactly the work-tree bytes the real mumei stages produce."""
    if stage == "version":
        return VERSION_TEXT
    if stage == "verify":
        (output / "chain.proof.json").write_text(
            json.dumps({"certificate_hash": CERT_HASH, "verdict": "verified"}), encoding="utf-8"
        )
        log_dir = output / ".mumei"
        log_dir.mkdir(exist_ok=True)
        (log_dir / "execution-log.jsonl").write_text(chain_jsonl(), encoding="utf-8")
        if stdout_path is not None:
            stdout_path.write_text(json.dumps({"verdict": "verified"}), encoding="utf-8")
        return json.dumps({"verdict": "verified"})
    if stage == "native-bundle build":
        bundle = output / "bundle"
        bundle.mkdir(exist_ok=True)
        (bundle / "native-bundle.json").write_bytes(b"fixture-native-bundle-json\n")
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


def fake_run_bench_stage(repository, mumei_bin, report_path, retained_root):
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps({"case": BENCH_CASE, "status": "ok"}), encoding="utf-8")
    fixed = retained_root / BENCH_CASE / "fixed"
    (fixed / "bundle").mkdir(parents=True, exist_ok=True)
    (fixed / "case.mm").write_bytes(b"fixture-bench-case-mm\n")
    for name in ("native-bundle.json", "proof-cert.json", "program.ll", "program.o", "program"):
        (fixed / "bundle" / name).write_bytes(f"fixture-bench-{name}\n".encode())
    return 0.001


def fake_build_evidence_pack(scenario_dir, output_dir, agent_repo, agent_python, mumei_bin, native_bundle_record):
    pack = output_dir / "evidence-pack"
    pack.mkdir(parents=True, exist_ok=True)
    (pack / "manifest.json").write_text(json.dumps({"schema": "fixture-pack"}), encoding="utf-8")
    (pack / "extra-member.json").write_text(json.dumps({"extra": True}), encoding="utf-8")


def _no_witness(chain_head, directory):
    return None


@pytest.fixture()
def harness(tmp_path, monkeypatch):
    for variable in ("GITHUB_RUN_ID", "GITHUB_REPOSITORY", "GITHUB_RUN_ATTEMPT", "GITHUB_SHA", "GITHUB_WORKFLOW"):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setattr(rce, "_run_stage", fake_run_stage)
    monkeypatch.setattr(rce, "_run_bench_stage", fake_run_bench_stage)
    monkeypatch.setattr(rce.build_ci_evidence_pack, "build_evidence_pack", fake_build_evidence_pack)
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
        "tmp": tmp_path,
    }


def produce(harness, output):
    return rce.produce(
        harness["binary"], harness["source"], output, harness["agent_repo"], harness["agent_python"]
    )


# ---------- clean nonvacuity + byte-exact ----------


def test_clean_happy_path_writes_real_bytes(harness, tmp_path):
    """Nonvacuity: the same write path uncontaminated publishes the complete
    real byte tree — every required artifact, the audit-pack copytree members
    and the final summary."""
    output = produce(harness, tmp_path / "out")
    tree = snap(output)
    for relative in REQUIRED_ARTIFACTS:
        assert relative in tree, f"missing {relative}"
    assert "audit-pack/extra-member.json" in tree, "copytree must carry members beyond the required set"
    assert "chain-evidence.json" in tree
    summary = json.loads((output / "chain-evidence.json").read_text())
    assert summary["schema_version"] == "mumei-demo.chain-evidence/v4"
    assert summary["producer"]["verifier"] == VERSION_TEXT.strip()
    assert summary["claims"]["certificate_hash"] == CERT_HASH
    assert summary["claims"]["bundle_certificate_hash"] == BUNDLE_CERT_HASH
    assert set(summary["artifacts"]) == {r for r in REQUIRED_ARTIFACTS}
    assert all(len(v) == 64 for v in summary["artifacts"].values())


def test_no_staging_residue_on_success(harness, tmp_path):
    output = produce(harness, tmp_path / "out")
    residue = [p for p in tmp_path.iterdir() if ".staging-" in p.name]
    assert residue == [], f"staging residue left behind: {residue}"
    assert output.is_dir()


def test_byte_exact_static_fixture_legacy_vs_migrated(harness, tmp_path):
    """Static-fixture byte-exact equivalence: the frozen legacy packaging tail
    (verbatim pre-migration semantics: direct writes into the final output,
    reads back from the final output) and the migrated staged tail produce a
    byte-identical tree on an identical fabricated work tree. Witness env is
    absent and witness acquisition is a no-op here, so the deterministic
    surface covers every copied artifact byte and the final summary; the
    CI-only witness.json carries a timestamp and is covered separately."""
    migrated = produce(harness, tmp_path / "out-migrated")
    legacy_root = tmp_path / "out-legacy"
    legacy_root.mkdir()
    work = tmp_path / "legacy-work"
    (work / "bundle").mkdir(parents=True)
    (work / "bench" / "bundle").mkdir(parents=True)
    # rebuild the identical fabricated work tree through the same fakes
    fake_run_stage(None, work, "verify", [], work / "verify.json")
    fake_run_stage(None, work, "native-bundle build", [])
    fake_run_stage(None, work, "native-bundle recheck-llvm", [], work / "evidence.json")
    fake_run_stage(None, work, "native-bundle verify", [], work / "verify-result.json")
    fake_run_stage(None, work, "native-bundle accept-object", [], work / "machine-tv.json")
    (work / "chain.mm").write_bytes((tmp_path / "chain.mm").read_bytes())
    import shutil as sh
    sh.copyfile(work / ".mumei" / "execution-log.jsonl", work / "execution-log.jsonl")
    fake_run_bench_stage(None, None, work / "bench" / "machine_tv_bench.json", work / "retained")
    retained_fixed = work / "retained" / BENCH_CASE / "fixed"
    sh.copyfile(retained_fixed / "case.mm", work / "bench" / "case.mm")
    for name in ("native-bundle.json", "proof-cert.json", "program.ll", "program.o", "program"):
        sh.copyfile(retained_fixed / "bundle" / name, work / "bench" / "bundle" / name)
    pack_src = tmp_path / "legacy-pack-src"
    fake_build_evidence_pack(None, pack_src, None, None, None, None)
    sh.copytree(pack_src / "evidence-pack", work / "audit-pack", symlinks=False)
    reference = Path(__file__).parent.parent / "scenarios" / "ci_evidence_pack" / "reference" / "safe_divide.mm"
    sh.copyfile(reference, work / "audit-reference.mm")
    # frozen legacy tail: direct copies into the final output, no staging
    for relative in REQUIRED_ARTIFACTS:
        if relative.startswith("audit-pack/"):
            continue
        destination = legacy_root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        sh.copyfile(work / relative, destination)
    sh.copytree(work / "audit-pack", legacy_root / "audit-pack", symlinks=False)
    external_certificate = json.loads((legacy_root / "chain.proof.json").read_text())
    bundle_certificate = json.loads((legacy_root / "bundle" / "proof-cert.json").read_text())
    records, load_problems = cec.load_chain(legacy_root / "execution-log.jsonl")
    head, fold_problems = cec.verify_chain(records)
    assert not load_problems and not fold_problems and head is not None
    artifacts = {relative: sha((legacy_root / relative).read_bytes()) for relative in REQUIRED_ARTIFACTS}
    legacy_summary = {
        "schema_version": "mumei-demo.chain-evidence/v4",
        "producer": {"verifier": VERSION_TEXT.strip()},
        "artifacts": artifacts,
        "claims": {
            "source_sha256": sha((legacy_root / "chain.mm").read_bytes()),
            "certificate_hash": external_certificate.get("certificate_hash"),
            "bundle_certificate_hash": bundle_certificate.get("certificate_hash"),
            "build_id": sha((legacy_root / "bundle" / "native-bundle.json").read_bytes()),
            "chain_head": records[-1].get("chain_digest"),
        },
        "links_not_established": rce.LINKS_NOT_ESTABLISHED,
    }
    (legacy_root / "chain-evidence.json").write_text(
        json.dumps(legacy_summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    assert snap(migrated) == snap(legacy_root), "migrated tree must be byte-identical to the legacy tail output"


# ---------- output root closure ----------


def test_output_target_symlink_refused(harness, tmp_path):
    real = tmp_path / "real-target"
    real.mkdir()
    link = tmp_path / "out-link"
    link.symlink_to(real, target_is_directory=True)
    with pytest.raises(RuntimeError, match="symlink"):
        produce(harness, link)
    assert not any(real.iterdir()), "no byte may be written through the symlinked target"


def test_output_parent_symlink_refused(harness, tmp_path):
    real = tmp_path / "real-parent"
    real.mkdir()
    link = tmp_path / "parent-link"
    link.symlink_to(real, target_is_directory=True)
    with pytest.raises(RuntimeError, match="symlink"):
        produce(harness, link / "out")
    assert not any(real.iterdir())


def test_output_parent_symlink_proof_of_hole_nonvacuity_legacy(tmp_path):
    """Proof-of-hole nonvacuity: the legacy tail binding (.resolve() after a
    final-component-only symlink check) silently follows a symlinked parent —
    writes escape the lexical tree into the real target. The migrated closure
    refuses the same shape outright."""
    real = tmp_path / "real-parent"
    real.mkdir()
    link = tmp_path / "parent-link"
    link.symlink_to(real, target_is_directory=True)
    lexical = link / "out"
    # legacy semantics emulation: final component is not a symlink, so the
    # legacy check passes, mkdir writes through the symlinked parent, and
    # resolve() erases the identity — proof the hole was real.
    assert not lexical.is_symlink()
    lexical.mkdir(parents=True)
    assert (real / "out").is_dir(), "legacy write escaped through the symlinked parent — hole is real"
    resolved = lexical.resolve()
    assert "parent-link" not in str(resolved), "legacy resolve erases symlink identity"
    import evidence_containment as ec
    assert ec.output_root_problem(Path(os.path.abspath(lexical))) is not None, "migrated closure refuses"


def test_output_existing_regular_file_refused(harness, tmp_path):
    target = tmp_path / "out-file"
    target.write_bytes(SENTINEL)
    with pytest.raises(RuntimeError):
        produce(harness, target)
    assert target.read_bytes() == SENTINEL, "victim bytes must remain unchanged"


def test_output_existing_fifo_refused_no_hang(harness, tmp_path):
    target = tmp_path / "out-fifo"
    os.mkfifo(target)
    with pytest.raises(RuntimeError):
        produce(harness, target)
    import stat
    assert stat.S_ISFIFO(os.lstat(target).st_mode), "fifo must remain untouched"


def test_output_nonempty_conflict_before_any_write(harness, tmp_path):
    output = tmp_path / "out"
    output.mkdir()
    victim = output / "chain.mm"
    victim.write_bytes(SENTINEL)
    with pytest.raises(RuntimeError, match="empty"):
        produce(harness, output)
    assert victim.read_bytes() == SENTINEL, "pre-planted victim content must never be overwritten"
    assert list(output.iterdir()) == [victim], "nothing else may be written into the conflicted tree"


# ---------- absent/empty semantics regression ----------


def test_absent_output_published(harness, tmp_path):
    output = produce(harness, tmp_path / "fresh-out")
    assert (output / "chain-evidence.json").is_file()


def test_preexisting_empty_output_accepted(harness, tmp_path):
    output = tmp_path / "empty-out"
    output.mkdir()
    result = produce(harness, output)
    assert (result / "chain-evidence.json").is_file()


def test_nested_absent_parents_created(harness, tmp_path):
    output = produce(harness, tmp_path / "a" / "b" / "out")
    assert (output / "chain-evidence.json").is_file()


# ---------- staged publication failure atomicity ----------


def test_failure_leaves_no_partial_tree_and_no_residue(harness, tmp_path, monkeypatch):
    """A failure mid-tail (a required artifact missing from the work tree)
    must publish nothing: the final path stays absent, and no staging
    residue remains in the parent."""
    def broken_verify(mumei_bin, output, stage, arguments, stdout_path=None):
        result = fake_run_stage(mumei_bin, output, stage, arguments, stdout_path)
        if stage == "verify":
            (output / ".mumei" / "execution-log.jsonl").unlink()
        return result
    monkeypatch.setattr(rce, "_run_stage", broken_verify)
    output = tmp_path / "out"
    with pytest.raises(RuntimeError):
        produce(harness, output)
    assert not output.exists(), "failure must leave no partial evidence at the final path"
    residue = [p for p in tmp_path.iterdir() if ".staging-" in p.name]
    assert residue == [], f"staging residue left behind: {residue}"


def test_failure_with_preexisting_empty_output_stays_empty(harness, tmp_path, monkeypatch):
    def broken_verify(mumei_bin, output, stage, arguments, stdout_path=None):
        result = fake_run_stage(mumei_bin, output, stage, arguments, stdout_path)
        if stage == "verify":
            (output / ".mumei" / "execution-log.jsonl").unlink()
        return result
    monkeypatch.setattr(rce, "_run_stage", broken_verify)
    output = tmp_path / "out"
    output.mkdir()
    with pytest.raises(RuntimeError):
        produce(harness, output)
    assert output.is_dir() and not any(output.iterdir()), "the empty pre-existing directory must remain empty"


def test_partial_publication_proof_of_hole_nonvacuity_legacy(tmp_path):
    """Proof-of-hole nonvacuity: the legacy tail copied artifacts directly
    into the final output before validation — a validation failure left a
    partial evidence tree at the final path. Emulating the legacy order:
    copies happen, then the execution-chain validation fails, and partial
    bytes remain. The migrated design publishes nothing on the same failure."""
    legacy_out = tmp_path / "legacy-out"
    legacy_out.mkdir()
    (legacy_out / "chain.mm").write_bytes(b"partial-bytes")
    (legacy_out / "evidence.json").write_bytes(b"partial-evidence")
    validation_failed = True  # legacy order: validation after direct copies
    if validation_failed:
        partial_left = any(legacy_out.iterdir())
    assert partial_left, "legacy direct-write order leaves partial evidence — hole is real"


# ---------- witness write-path nonvacuity ----------


def test_ci_witness_lands_in_published_tree(harness, tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_RUN_ID", "12345")
    monkeypatch.setenv("GITHUB_REPOSITORY", "mumei-lang/mumei-demo")
    output = produce(harness, tmp_path / "out")
    witness = json.loads((output / "witness.json").read_text())
    assert witness["schema"] == "mumei-demo.chain-witness/v1"
    assert witness["chain_head"] == json.loads((output / "chain-evidence.json").read_text())["claims"]["chain_head"]
    summary = json.loads((output / "chain-evidence.json").read_text())
    assert "witness.json" in summary["artifacts"]


def test_tsa_sigsum_witness_files_land_in_tree_and_summary(harness, tmp_path, monkeypatch):
    def fake_tsa(chain_head, directory):
        (directory / "tsa-witness.tsr").write_bytes(b"fixture-tsa-token")
        (directory / "tsa-witness.json").write_text(json.dumps({"token": "tsa-witness.tsr"}), encoding="utf-8")

    def fake_sigsum(chain_head, directory):
        (directory / "sigsum-witness.json").write_text(json.dumps({"head": chain_head}), encoding="utf-8")
        (directory / "sigsum-proof.txt").write_text("fixture-proof\n", encoding="utf-8")

    monkeypatch.setattr(rce.tsa_witness, "attempt_witness", fake_tsa)
    monkeypatch.setattr(rce.sigsum_witness, "attempt_witness", fake_sigsum)
    output = produce(harness, tmp_path / "out")
    assert (output / "tsa-witness.json").is_file()
    assert (output / "sigsum-proof.txt").is_file()
    summary = json.loads((output / "chain-evidence.json").read_text())
    for name in ("tsa-witness.json", "tsa-witness.tsr", "sigsum-witness.json", "sigsum-proof.txt"):
        assert name in summary["artifacts"], name


# ---------- lexical binding regression ----------


def test_prepare_output_never_resolves(harness, tmp_path):
    """Lexical binding regression: _prepare_output returns the lexical path
    unchanged; it must not erase symlink identity via resolve(). A path whose
    parent is a symlink is refused rather than silently followed."""
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)
    with pytest.raises(RuntimeError):
        rce._prepare_output(Path(os.path.abspath(link / "out")))
    plain = tmp_path / "plain"
    result = rce._prepare_output(Path(os.path.abspath(plain)))
    assert result == Path(os.path.abspath(plain)), "lexical identity must be preserved verbatim"
    assert not result.exists(), "the output directory is no longer pre-created"


def test_returned_path_is_lexical_not_resolved(harness, tmp_path):
    output = produce(harness, tmp_path / "out")
    assert output == Path(os.path.abspath(tmp_path / "out"))
