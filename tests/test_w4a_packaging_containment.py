"""W4a packaging containment tests — immutable one-issuance tree emission for
the iteration-2 bundle packager and replay sidecar packager.

Covers: reference/key traversal closure, pre-planted symlink/nonregular
contamination, no-delete/no-overwrite conflict discipline, staged publication
atomicity (no partial evidence at the final path), byte-exact migration
equivalence, and residue/secret-shape hygiene. Fixtures are synthetic mock
inputs only — never measurement or target execution.
"""
import hashlib
import json
import os
import sys
import tarfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))
import package_iteration2_bundle as pkg  # noqa: E402
import package_iteration2_sidecar as ps  # noqa: E402
import test_package_iteration2_bundle as tb  # noqa: E402
import test_package_iteration2_sidecar as ts  # noqa: E402

SENTINEL = b"fake-test-sentinel-not-a-real-secret"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture()
def measured(tmp_path):
    binary = tb.mfix.write_mock_binary(tmp_path)
    plan = tb.mfix.make_plan(binary)
    fx = tb.mfix.build_fixture(tmp_path, plan)
    iteration1 = tb.mfix.make_iteration1_fixture(tmp_path, plan, fx)
    result, out = tb.mfix.run_measurement(tmp_path, plan, fx, binary, iteration1=iteration1)
    assert result["status"] == "completed", result
    return {"binary": binary, "plan": plan, "fx": fx, "tmp": tmp_path, "out": out,
            "plan_path": tmp_path / "plan.json", "iteration1": iteration1}


def pack(measured, tmp_path, bundle, **overrides):
    workspace, evidence_path = tb.make_generation_workspace(tmp_path)
    kwargs = dict(
        candidate_manifest_path=measured["fx"]["manifest_path"],
        producer_merge_commit=tb.COMMIT, synthetic=True,
        generation_workspace=workspace, generation_evidence_path=evidence_path,
    )
    kwargs.update(overrides)
    return pkg.package(
        measured["plan_path"], measured["out"], measured["fx"]["candidate_dir"],
        measured["iteration1"], bundle, **kwargs,
    )


def snap(root: Path):
    return {str(p.relative_to(root)): sha(p.read_bytes()) for p in sorted(root.rglob("*")) if p.is_file()}


# ---------- bundle traversal closure ----------

def _mutate_binding_reference(tmp_path, reference):
    """Rewrite every cohort baseline binding artifact_reference in the frozen
    plan. The binding reference is producer-controlled metadata whose bytes
    come from the iteration1 artifact path directly — not digest-coupled to
    the reference string — so the mutation reaches the write phase."""
    plan_path = tmp_path / "plan.json"
    plan = json.loads(plan_path.read_text())
    for cohort in (plan.get("cohorts") or {}).values():
        binding = (cohort or {}).get("baseline_labels_binding") or {}
        if "artifact_reference" in binding:
            binding["artifact_reference"] = reference
    plan_path.write_text(json.dumps(plan))


def test_bundle_reference_traversal_rejected_before_write(measured, tmp_path):
    """artifact:// reference carrying ../ must be rejected before any write —
    and the outside victim must remain untouched post-migration. The policy
    document reference is producer-controlled input whose bytes are not
    digest-coupled to the reference string, so the mutation reaches the write
    phase — nonvacuous end-to-end traversal closure."""
    victim = tmp_path / "victim.txt"
    victim.write_bytes(SENTINEL)
    workspace, evidence_path = tb.make_generation_workspace(tmp_path)
    _mutate_binding_reference(tmp_path, "artifact://../victim.txt")
    bundle = tmp_path / "bundle"
    result = pkg.package(
        measured["plan_path"], measured["out"], measured["fx"]["candidate_dir"],
        measured["iteration1"], bundle,
        candidate_manifest_path=measured["fx"]["manifest_path"],
        producer_merge_commit=tb.COMMIT, synthetic=True,
        generation_workspace=workspace, generation_evidence_path=evidence_path,
    )
    assert result["status"] == "incomplete"
    assert victim.read_bytes() == SENTINEL
    assert not bundle.exists() or not any(bundle.rglob("*")), "no partial evidence tree may be published"


def test_bundle_executor_filename_traversal_rejected_at_write_phase(measured, tmp_path):
    """Executor output filenames feed GENERATED_KINDS regex group (.+) into the
    bundle rel path — vacuity_.._run1.json yields iteration2/vacuity/../run1.
    This reaches the write-phase strict lexical validation end-to-end."""
    (measured["out"] / "vacuity_.._run1.json").write_bytes(b"evil-traversal-bytes")
    bundle = tmp_path / "bundle"
    result = pack(measured, tmp_path, bundle)
    assert result["status"] == "incomplete"
    assert "rejected" in result["reason"] and "traversal" in result["reason"], result["reason"]
    assert not bundle.exists() or not any(bundle.rglob("*"))


@pytest.mark.parametrize("evil", ["artifact:///etc/passwd", "artifact://a\\b", "artifact://a/./b", "artifact://a//b", "artifact://~root/x"])
def test_bundle_reference_absolute_and_backslash_rejected(measured, tmp_path, evil):
    workspace, evidence_path = tb.make_generation_workspace(tmp_path)
    _mutate_binding_reference(tmp_path, evil)
    result = pkg.package(
        measured["plan_path"], measured["out"], measured["fx"]["candidate_dir"],
        measured["iteration1"], tmp_path / "bundle-x",
        candidate_manifest_path=measured["fx"]["manifest_path"],
        producer_merge_commit=tb.COMMIT, synthetic=True,
        generation_workspace=workspace, generation_evidence_path=evidence_path,
    )
    assert result["status"] == "incomplete", evil


def test_bundle_traversal_proof_of_hole_nonvacuity_legacy(measured, tmp_path):
    """Nonvacuity: the legacy unconditional write would have escaped the output
    root — proof the hole was real. Reproduced with plain pathlib writes."""
    out = tmp_path / "bundle"
    out.mkdir()
    victim = tmp_path / "victim.txt"
    victim.write_bytes(SENTINEL)
    # emulate legacy dest.write_bytes with rel='../victim.txt'
    rel = "../victim.txt"
    dest = out / rel
    dest.write_bytes(b"overwritten")
    assert victim.read_bytes() == b"overwritten", "legacy naive write escapes — hole is real"
    # post-migration: strict validation rejects the same rel
    import evidence_containment as ec
    assert ec.strict_relative_path_problem(rel) is not None


# ---------- conflict discipline ----------

def test_bundle_existing_nonempty_output_conflict_no_delete(measured, tmp_path):
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    planted = bundle / "operator-file.txt"
    planted.write_bytes(b"operator-bytes")
    result = pack(measured, tmp_path, bundle)
    assert result["status"] == "conflict"
    assert planted.read_bytes() == b"operator-bytes", "existing output must never be deleted or overwritten"


def test_sidecar_existing_nonempty_output_conflict(tmp_path):
    inp = ts.make_inputs(tmp_path / "in")
    inp["output_dir"].mkdir(exist_ok=True)
    planted = inp["output_dir"] / "planted.txt"
    planted.write_bytes(b"operator-bytes")
    result = ps.build_sidecar(**inp)
    assert result["status"] == "conflict"
    assert planted.read_bytes() == b"operator-bytes"


def test_sidecar_existing_empty_output_accepted(tmp_path):
    inp = ts.make_inputs(tmp_path / "in")
    result = ps.build_sidecar(**inp)
    assert result["status"] == "complete"


# ---------- output root closure ----------

@pytest.mark.parametrize("mod", ["bundle", "sidecar"])
def test_output_root_symlink_refused(measured, tmp_path, mod):
    victim_dir = tmp_path / "victim-dir"
    victim_dir.mkdir()
    (victim_dir / "victim.txt").write_bytes(SENTINEL)
    link = tmp_path / "link-output"
    link.symlink_to(victim_dir)
    if mod == "bundle":
        result = pack(measured, tmp_path, link)
    else:
        inp = ts.make_inputs(tmp_path / "in2")
        inp["output_dir"] = link
        result = ps.build_sidecar(**inp)
    assert result["status"] != "packaged" and result["status"] != "complete"
    assert victim_dir.joinpath("victim.txt").read_bytes() == SENTINEL
    assert len(list(victim_dir.iterdir())) == 1, "nothing may be written through the symlink"


@pytest.mark.parametrize("mod", ["bundle", "sidecar"])
def test_output_parent_symlink_refused(measured, tmp_path, mod):
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "parent-link"
    link.symlink_to(real)
    out = link / "output"
    if mod == "bundle":
        result = pack(measured, tmp_path, out)
    else:
        inp = ts.make_inputs(tmp_path / "in3")
        inp["output_dir"] = out
        result = ps.build_sidecar(**inp)
    assert result["status"] not in ("packaged", "complete")
    assert not (real / "output").exists()


@pytest.mark.parametrize("mod", ["bundle", "sidecar"])
def test_output_root_existing_file_refused(measured, tmp_path, mod):
    out = tmp_path / "file-output"
    out.write_bytes(b"i am a file")
    if mod == "bundle":
        result = pack(measured, tmp_path, out)
    else:
        inp = ts.make_inputs(tmp_path / "in4")
        inp["output_dir"] = out
        result = ps.build_sidecar(**inp)
    assert result["status"] not in ("packaged", "complete")
    assert out.read_bytes() == b"i am a file"


@pytest.mark.parametrize("mod", ["bundle", "sidecar"])
def test_output_root_fifo_refused(measured, tmp_path, mod):
    out = tmp_path / "fifo-output"
    os.mkfifo(out)
    if mod == "bundle":
        result = pack(measured, tmp_path, out)
    else:
        inp = ts.make_inputs(tmp_path / "in5")
        inp["output_dir"] = out
        result = ps.build_sidecar(**inp)
    assert result["status"] not in ("packaged", "complete")
    assert out.exists() and not out.is_dir()


# ---------- sidecar key component closure ----------

def test_sidecar_cohort_key_traversal_rejected_before_write(tmp_path):
    inp = ts.make_inputs(tmp_path / "in")
    plan = json.loads(inp["plan_path"].read_text())
    plan["cohorts"]["training"]["keys"][0]["id"] = "../evil"
    inp["plan_path"].write_text(json.dumps(plan))
    result = ps.build_sidecar(**inp)
    assert result["status"] == "incomplete"
    assert "path component" in result["reason"] or "rejected" in result["reason"]
    out = inp["output_dir"]
    assert not out.exists() or not any(out.iterdir()), "no partial evidence at final path"
    assert not (tmp_path / "in" / "evil").exists()


@pytest.mark.parametrize("evil", ["a/b", "..", ".", "", "a\\b", "x/../y"])
def test_sidecar_cohort_key_separator_variants_rejected(tmp_path, evil):
    inp = ts.make_inputs(tmp_path / f"in{len(evil)}{abs(hash(evil)) % 1000}")
    plan = json.loads(inp["plan_path"].read_text())
    plan["cohorts"]["training"]["keys"][0]["id"] = evil
    inp["plan_path"].write_text(json.dumps(plan))
    result = ps.build_sidecar(**inp)
    assert result["status"] == "incomplete", evil


def test_sidecar_valid_keys_byte_compatible(tmp_path):
    """existing valid keys (e.g. PY05-D01) pass strict validation unchanged."""
    inp = ts.make_inputs(tmp_path / "in")
    result = ps.build_sidecar(**inp)
    assert result["status"] == "complete"
    tree = inp["output_dir"] / "sidecar-tree"
    assert (tree / "ports" / "PY05-D01" / "buggy.mm").read_bytes() == b"buggy-port"


# ---------- tarball symlink victim ----------

def test_sidecar_tarball_position_symlink_victim_untouched(tmp_path):
    """A pre-planted symlink at the tarball position inside a NON-empty output
    is unreachable: output conflict fires before anything is written. And a
    symlink planted at output root itself is refused by root closure."""
    victim = tmp_path / "victim.tar.gz"
    victim.write_bytes(SENTINEL * 4)
    inp = ts.make_inputs(tmp_path / "in")
    out = inp["output_dir"]
    # case 1: output root itself is a symlink to a directory containing the victim path
    link_out = tmp_path / "link-out"
    realdir = tmp_path / "realdir"
    realdir.mkdir()
    (realdir / "it2-replay-sidecar.tar.gz").symlink_to(victim)
    link_out.symlink_to(realdir)
    inp["output_dir"] = link_out
    result = ps.build_sidecar(**inp)
    assert result["status"] not in ("complete",)
    assert victim.read_bytes() == SENTINEL * 4, "symlink victim must never be truncated"


# ---------- staged publication / no partial evidence ----------

def test_sidecar_incomplete_input_leaves_no_final_partial_tree(tmp_path):
    inp = ts.make_inputs(tmp_path / "in", with_witness=False)
    result = ps.build_sidecar(**inp)
    assert result["status"] == "incomplete"
    out = inp["output_dir"]
    assert not (out / "sidecar-tree").exists(), "no partial final tree"
    assert not (out / "it2-replay-sidecar.tar.gz").exists()
    assert not (out / "reconciliation.json").exists()


def test_sidecar_no_staging_residue_after_incomplete(tmp_path):
    inp = ts.make_inputs(tmp_path / "in", with_witness=False)
    parent = inp["output_dir"].parent
    before = set(p.name for p in parent.iterdir())
    ps.build_sidecar(**inp)
    after = set(p.name for p in parent.iterdir())
    residue = [n for n in (after - before) if "staging" in n or "tmp-containment" in n]
    assert residue == [], f"staging residue left behind: {residue}"


def test_sidecar_no_staging_residue_after_success(tmp_path):
    inp = ts.make_inputs(tmp_path / "in")
    parent = inp["output_dir"].parent
    result = ps.build_sidecar(**inp)
    assert result["status"] == "complete"
    residue = [n for n in (p.name for p in parent.iterdir()) if "staging" in n or "tmp-containment" in n]
    assert residue == [], residue


def test_bundle_no_residue_after_success(measured, tmp_path):
    bundle = tmp_path / "bundle"
    result = pack(measured, tmp_path, bundle)
    assert result["status"] == "packaged"
    residue = [n for n in (p.name for p in tmp_path.iterdir()) if "staging" in n or "tmp-containment" in n]
    assert residue == [], residue


def test_sidecar_final_tree_appears_only_on_success(tmp_path):
    inp = ts.make_inputs(tmp_path / "in")
    result = ps.build_sidecar(**inp)
    assert result["status"] == "complete"
    out = inp["output_dir"]
    assert (out / "sidecar-tree" / "sidecar_manifest.json").is_file()
    assert (out / "it2-replay-sidecar.tar.gz").is_file()
    assert (out / "reconciliation.json").is_file()
    # tarball structurally valid
    with tarfile.open(out / "it2-replay-sidecar.tar.gz") as tar:
        names = tar.getnames()
    assert any(n.endswith("sidecar_manifest.json") for n in names)


# ---------- byte-exact migration equivalence ----------

def test_bundle_clean_fresh_output_deterministic_digests(measured, tmp_path):
    b1, b2 = tmp_path / "b1", tmp_path / "b2"
    r1 = pack(measured, tmp_path, b1)
    r2 = pack(measured, tmp_path, b2)
    assert r1["status"] == r2["status"] == "packaged"
    assert snap(b1) == snap(b2), "same inputs must produce byte-exact trees"


def test_sidecar_tree_member_content_deterministic(tmp_path):
    inp1 = ts.make_inputs(tmp_path / "in-a")
    inp2 = ts.make_inputs(tmp_path / "in-b")
    r1 = ps.build_sidecar(**inp1)
    r2 = ps.build_sidecar(**inp2)
    assert r1["status"] == r2["status"] == "complete"
    for rel in ("sidecar-tree/z3-runtime/lib/libz3.so", "sidecar-tree/executor/mumei"):
        assert (inp1["output_dir"] / rel).read_bytes() == (inp2["output_dir"] / rel).read_bytes()


# ---------- secret-shape hygiene ----------

def test_no_sentinel_shaped_output_in_conflict_or_incomplete(measured, tmp_path, capsys):
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "x").write_bytes(SENTINEL)
    result = pack(measured, tmp_path, bundle)
    captured = capsys.readouterr()
    assert SENTINEL not in captured.out.encode() + captured.err.encode()
    assert SENTINEL not in json.dumps(result).encode()

# ---------- sidecar run component closure (reviewer repro regression) ----------

def test_sidecar_run_traversal_reviewer_repro_rejected(tmp_path):
    """Reviewer repro for #862: run='1/../../../../evil' — the traversal-resolved
    vacuity input artifact exists, and the pre-fix implementation overwrote the
    outside victim with witness bytes returning status complete. Post-fix:
    rejected as a path component before any read/write, victim untouched."""
    base = tmp_path / "deep" / "inputroot"
    base.mkdir(parents=True)
    inp = ts.make_inputs(base)
    evilrun = "1/../../../../evil"
    plan = json.loads(inp["plan_path"].read_text())
    plan["cohorts"]["training"]["keys"][0]["run"] = evilrun
    inp["plan_path"].write_text(json.dumps(plan))
    vacdir = inp["vacuity_dir"] / "vacuity_PY05-D01_run1"
    vacdir.mkdir()
    input_artifact = (inp["vacuity_dir"] / f"vacuity_PY05-D01_run{evilrun}.json").resolve()
    input_artifact.parent.mkdir(parents=True, exist_ok=True)
    input_artifact.write_text(json.dumps({"witness_sha256": "ab" * 32, "witness_raw_values": {"x": 1}}))
    victim = base / "evil.json"
    victim.write_bytes(b"VICTIM-ORIGINAL")
    result = ps.build_sidecar(**inp)
    assert result["status"] != "complete", "run traversal must never reach a complete issuance"
    assert victim.read_bytes() == b"VICTIM-ORIGINAL", "outside victim bytes must be unchanged"
    assert not (inp["output_dir"] / "sidecar-tree").exists(), "no partial final tree"


def test_sidecar_run_traversal_counterfactual_nonvacuity(tmp_path):
    """Nonvacuity: a naive f-string path embedding of the same run value does
    resolve the traversal — the hole was real, not theoretical."""
    # mirror the reviewer repro layout exactly: vac nested inside deep/inputroot
    base = tmp_path / "deep" / "inputroot"
    vac = base / "vac"
    nested = vac / "vacuity_PY05-D01_run1"
    nested.mkdir(parents=True)
    evilrun = "1/../../../../evil"
    victim = base / "evil.json"
    victim.write_bytes(b"VICTIM-ORIGINAL")
    naive_path = vac / f"vacuity_PY05-D01_run{evilrun}.json"
    resolved = naive_path.resolve()
    assert vac not in resolved.parents, "naive embedding escapes the vacuity input root — hole confirmed real"
    # and the write-side embedding escapes the sidecar tree identically
    tree = base / "out" / "sidecar-tree"
    write_naive = tree / "vacuity-witnesses" / f"PY05-D01_run{evilrun}.json"
    assert tree not in write_naive.resolve().parents
    assert write_naive.resolve() == victim.resolve(), "write-side naive embedding lands exactly on the victim"
    import evidence_containment as ec
    assert ec.path_component_problem(evilrun) is not None


@pytest.mark.parametrize("evil", ["1/../x", "../2", "1/./2", "1\\2", "", "."])
def test_sidecar_run_separator_variants_rejected(tmp_path, evil):
    inp = ts.make_inputs(tmp_path / f"rin{abs(hash(evil)) % 1000}")
    plan = json.loads(inp["plan_path"].read_text())
    plan["cohorts"]["training"]["keys"][0]["run"] = evil
    inp["plan_path"].write_text(json.dumps(plan))
    result = ps.build_sidecar(**inp)
    assert result["status"] == "incomplete", evil
    assert "run" in result["reason"]


def test_sidecar_integer_run_byte_compatible(tmp_path):
    """integer-like valid runs pass strict validation unchanged — existing
    valid keys (run 1, 2) remain byte-compatible end to end."""
    inp = ts.make_inputs(tmp_path / "in")
    result = ps.build_sidecar(**inp)
    assert result["status"] == "complete"
    tree = inp["output_dir"] / "sidecar-tree"
    assert (tree / "vacuity-witnesses" / "PY05-D01_run1.json").is_file()
    assert (tree / "vacuity-witnesses" / "PY05-D01_run2.json").is_file()


# ---------- output parent non-directory closure ----------

@pytest.mark.parametrize("mod", ["bundle", "sidecar"])
def test_output_parent_regular_file_refused(measured, tmp_path, mod):
    """an existing regular file as the output parent component is a structured
    pre-write refusal — never a crash-only mkdir failure."""
    parent_file = tmp_path / "parent-file"
    parent_file.write_bytes(b"i am a file")
    out = parent_file / "output"
    if mod == "bundle":
        result = pack(measured, tmp_path, out)
    else:
        inp = ts.make_inputs(tmp_path / "in-pf")
        inp["output_dir"] = out
        result = ps.build_sidecar(**inp)
    assert result["status"] in ("conflict", "incomplete"), result
    assert parent_file.read_bytes() == b"i am a file"

