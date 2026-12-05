"""Hermetic tests for scripts/package_iteration2_sidecar.py — round-4
packaging machinery implementing the round-3 consumer fail-closed findings."""
import json
import sys
import tarfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import package_iteration2_sidecar as ps  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def make_inputs(tmp_path: Path, *, with_witness: bool = True):
    exe = tmp_path / "bin" / "mumei"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"fake-executor-bytes")
    z3dir = tmp_path / "z3"
    z3dir.mkdir()
    (z3dir / "libz3.so").write_bytes(b"fake-z3-bytes")
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({
        "cohorts": {"training": {"keys": [{"id": "PY05-D01", "run": 1}, {"id": "PY05-D01", "run": 2}]}}
    }))
    proofs = tmp_path / "proofs"
    port = proofs / "python" / "py-05-intutils" / "PY05-D01"
    port.mkdir(parents=True)
    (port / "buggy.mm").write_bytes(b"buggy-port")
    (port / "fixed.mm").write_bytes(b"fixed-port")
    bundle = tmp_path / "bundle.tar.gz"
    bundle.write_bytes(b"fake-bundle")
    vac = tmp_path / "vac"
    vac.mkdir()
    for run in (1, 2):
        artifact = {"witness_sha256": "ab" * 32}
        if with_witness:
            artifact["witness_raw_values"] = {"x": 1}
        (vac / f"vacuity_PY05-D01_run{run}.json").write_text(json.dumps(artifact))
    import hashlib
    win = proofs / "replacement_recheck" / "inputs"
    win.mkdir(parents=True)
    (win / "PY05-D01.input.txt").write_bytes(b"witness-input-bytes")
    digest = hashlib.sha256(b"witness-input-bytes").hexdigest()
    (proofs / "replacement_recheck" / "baseline_defect_witnesses.json").write_text(json.dumps({
        "witnesses": [{"defect_id": "PY05-D01", "replay_path": str((win / "PY05-D01.input.txt").relative_to(proofs.parent)), "sha256": digest}]
    }))
    out = tmp_path / "out"
    out.mkdir()
    return dict(mumei_bin=exe, z3_lib_dir=z3dir, plan_path=plan, proofs_root=proofs,
                bundle_tarball=bundle, producer_revision="0" * 40, output_dir=out, vacuity_dir=vac)


def test_complete_issuance_flat_root_exec_bit_and_witnesses(tmp_path):
    result = ps.build_sidecar(**make_inputs(tmp_path))
    assert result["status"] == "complete", result
    tarball = Path(result["sidecar_tarball"])
    with tarfile.open(tarball, "r:gz") as tar:
        members = tar.getmembers()
        names = [m.name for m in members]
        # flat root — never nested (round-3 packaging defect class)
        assert not any(n.startswith("it2") or "/it2" in n for n in names)
        assert "sidecar_manifest.json" in names
        assert "inventory.json" in names
        assert "smoke_replay.sh" in names
        exe = [m for m in members if m.name == "executor/mumei"]
        assert exe and exe[0].mode & 0o111, "executor must carry the executable bit through the tarball"
        assert "z3-runtime/lib/libz3.so" in names
        assert "vacuity-witnesses/PY05-D01_run1.json" in names
    manifest = json.loads((Path(result["manifest"])).read_bytes())
    assert manifest["measured_rows"] == 2
    row = manifest["ports"]["PY05-D01/run1"]
    assert row["vacuity_control_witness_raw_values"] == {"x": 1}
    assert manifest["invocation_contract"]["argv"] == ["<executor>", "verify", "--json", "case.mm"]
    assert "LD_LIBRARY_PATH" in manifest["invocation_contract"]["loader_environment"]
    # binding digest is the bundle tarball digest, never the sidecar itself
    import hashlib
    bundle_digest = hashlib.sha256((tmp_path / "bundle.tar.gz").read_bytes()).hexdigest()
    assert manifest["binding"]["target_bundle_tarball_sha256"] == bundle_digest


def test_missing_witness_raw_values_fails_closed(tmp_path):
    inputs = make_inputs(tmp_path, with_witness=False)
    result = ps.build_sidecar(**inputs)
    assert result["status"] == "incomplete"
    assert "witness_raw_values" in result["reason"]


def test_missing_libz3_fails_closed(tmp_path):
    inputs = make_inputs(tmp_path)
    (inputs["z3_lib_dir"] / "libz3.so").unlink()
    result = ps.build_sidecar(**inputs)
    assert result["status"] == "incomplete"
    assert "libz3" in result["reason"]


def test_missing_bundle_fails_closed(tmp_path):
    inputs = make_inputs(tmp_path)
    inputs["bundle_tarball"].unlink()
    result = ps.build_sidecar(**inputs)
    assert result["status"] == "incomplete"
    assert "bundle" in result["reason"]


def test_missing_port_fails_closed_never_skipped(tmp_path):
    inputs = make_inputs(tmp_path)
    # plan references a defect with no port directory
    inputs["plan_path"].write_text(json.dumps({
        "cohorts": {"training": {"keys": [{"id": "PY99-D01", "run": 1}]}}
    }))
    result = ps.build_sidecar(**inputs)
    assert result["status"] == "incomplete"
    assert "port directory not found" in result["reason"]


def test_reconciliation_requires_post_upload_redownload(tmp_path):
    result = ps.build_sidecar(**make_inputs(tmp_path))
    assert result["status"] == "complete"
    recon = json.loads((tmp_path / "out" / "reconciliation.json").read_bytes())
    steps = " ".join(recon["post_upload_procedure"])
    assert "re-download" in steps and "sha256" in steps
    assert recon["sidecar_tarball_sha256"] == result["sidecar_tarball_sha256"]


def test_vacuity_witness_inclusion_in_evaluator_artifact():
    """replay_requires_witness v1: measured artifacts must carry witness raw
    values verbatim — the round-3 missing_evidence design-gap fix. The values
    are auxiliary replay evidence, never classification inputs."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import replay_requires_witness as rw
    assert rw.SCHEMA.endswith("/v1"), "schema bump records the witness-inclusion surface change"
    src = (ROOT / "scripts" / "replay_requires_witness.py").read_text()
    assert "witness_raw_values" in src
    assert "never a classification decision-table input" in src

def test_refused_rows_are_annotated_not_required(tmp_path):
    """a generation-refused row needs no vacuity witness: the packager annotates
    the refusal verbatim instead of failing closed or silently skipping"""
    inputs = make_inputs(tmp_path)
    # refuse run2: delete its vacuity artifact, declare it generation-refused
    (inputs["vacuity_dir"] / "vacuity_PY05-D01_run2.json").unlink()
    refusals = tmp_path / "refusals.json"
    refusals.write_text(json.dumps({"entries": [{"cohort_key": {"id": "PY05-D01", "run": 2}}]}))
    inputs["refusals_path"] = refusals
    result = ps.build_sidecar(**inputs)
    assert result["status"] == "complete", result
    with tarfile.open(result["sidecar_tarball"], "r:gz") as tar:
        m = json.loads(tar.extractfile("sidecar_manifest.json").read())
    row2 = m["ports"]["PY05-D01/run2"]
    assert "generation_refused" in row2["vacuity_witness_absent_reason"]
    assert "vacuity_control_witness_raw_values" not in row2
    row1 = m["ports"]["PY05-D01/run1"]
    assert row1["vacuity_control_witness_raw_values"] == {"x": 1}


def test_refused_row_without_refusals_doc_still_fails_closed(tmp_path):
    """missing vacuity artifact without a refusals declaration stays fail-closed"""
    inputs = make_inputs(tmp_path)
    (inputs["vacuity_dir"] / "vacuity_PY05-D01_run2.json").unlink()
    result = ps.build_sidecar(**inputs)
    assert result["status"] == "incomplete"
    assert "vacuity artifact missing" in result["reason"]


def test_extraction_not_established_is_honest_absence_not_failure(tmp_path):
    """round-6 canonical conditional semantics: when witness extraction is honestly
    impossible (ensures_unsat without requires_witness surface), the artifact records
    the extraction failure verbatim and the packager annotates rather than failing"""
    inputs = make_inputs(tmp_path, with_witness=False)
    for run in (1, 2):
        (inputs["vacuity_dir"] / f"vacuity_PY05-D01_run{run}.json").write_text(json.dumps({
            "witness_sha256": "ab" * 32,
            "extraction": {"status": "not_established", "failure_type": "ensures_unsat",
                           "reason": "ensures_unsat observed but no requires_witness in output — binary witness surface absent"},
        }))
    result = ps.build_sidecar(**inputs)
    assert result["status"] == "complete", result
    with tarfile.open(result["sidecar_tarball"], "r:gz") as tar:
        m = json.loads(tar.extractfile("sidecar_manifest.json").read())
    row1 = m["ports"]["PY05-D01/run1"]
    assert "extraction_not_established" in row1["vacuity_witness_absent_reason"]
    assert "vacuity_control_witness_raw_values" not in row1
