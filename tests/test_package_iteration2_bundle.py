"""Synthetic-fixture tests for iteration-2 bundle packaging machinery.

All bundles produced here are explicit synthetic fixtures — never real
measurement evidence. The packager is outcome-blind: tests assert byte/digest
mapping and reference resolution, never outcome content.
"""
import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))
import measure_iteration2 as meas  # noqa: E402
import package_iteration2_bundle as pkg  # noqa: E402
import validate_iteration2_v2_schemas as v2  # noqa: E402
import test_measure_iteration2 as mfix  # noqa: E402

ROOT = Path(__file__).parent.parent
def _repo_head() -> str:
    import subprocess

    proc = subprocess.run(
        ["git", "rev-parse", "HEAD"], capture_output=True, text=True,
        cwd=Path(__file__).resolve().parents[1],
    )
    head = proc.stdout.strip()
    return head if len(head) == 40 else "0" * 40


COMMIT = _repo_head()  # must be a real commit of this repo — packager validation is fail-closed
FOREIGN_COMMIT = "97ba62552706d95bd3c322c9e927a19359b8c65d"  # mumei-agent merge commit — never a mumei-demo commit


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture()
def measured(tmp_path):
    """Run the executor synthetic rehearsal, then package its outputs."""
    binary = mfix.write_mock_binary(tmp_path)
    plan = mfix.make_plan(binary)
    fx = mfix.build_fixture(tmp_path, plan)
    iteration1 = mfix.make_iteration1_fixture(tmp_path, plan, fx)
    result, out = mfix.run_measurement(tmp_path, plan, fx, binary, iteration1=iteration1)
    assert result["status"] == "completed", result
    plan_path = tmp_path / "plan.json"
    return {"binary": binary, "plan": plan, "fx": fx, "tmp": tmp_path, "out": out, "plan_path": plan_path, "iteration1": iteration1}


def make_generation_workspace(tmp_path: Path) -> tuple[Path, Path]:
    workspace = tmp_path / "gen-workspace"
    workspace.mkdir(parents=True, exist_ok=True)
    (workspace / "prompt_template.txt").write_bytes(b"synthetic prompt template bytes")
    row_out = workspace / "rows"
    row_out.mkdir(exist_ok=True)
    (row_out / "TS03-D09_run1.draft.txt").write_bytes(b"synthetic llm draft output bytes")
    evidence = {
        "schema_version": "mumei-demo.iteration2-generation-evidence/v0",
        "policy_document": {"reference": "artifact://policy-document", "sha256": "0" * 64},
        "workspace_manifest": [
            {"path": "prompt_template.txt", "sha256": sha(b"synthetic prompt template bytes"), "byte_count": len(b"synthetic prompt template bytes")},
        ],
        "access_log": [],
        "completion_declaration": "synthetic fixture declaration",
        "trust_boundary": "synthetic fixture boundary",
        "timestamped_commitment": None,
    }
    evidence_path = tmp_path / "generation_evidence.json"
    evidence_path.write_bytes(json.dumps(evidence, sort_keys=True).encode())
    return workspace, evidence_path


def package_bundle(measured, tmp_path, synthetic=True, with_generation=True):
    workspace, evidence_path = make_generation_workspace(tmp_path)
    bundle = tmp_path / "bundle"
    result = pkg.package(
        measured["plan_path"], measured["out"], measured["fx"]["candidate_dir"], measured["iteration1"], bundle,
        candidate_manifest_path=measured["fx"]["manifest_path"],
        producer_merge_commit=COMMIT, synthetic=synthetic,
        generation_workspace=workspace if with_generation else None,
        generation_evidence_path=evidence_path if with_generation else None,
    )
    return result, bundle


def load_pin(bundle: Path) -> dict:
    return json.loads((bundle / "PINNED_SOURCE.json").read_text())


def test_pinned_source_exact_shape(measured, tmp_path):
    result, bundle = package_bundle(measured, tmp_path)
    assert result["status"] == "packaged"
    pin = load_pin(bundle)
    assert set(pin) == {"schema", "synthetic_fixture", "boundary", "producer_reference", "files"}
    assert pin["schema"] == "mumei-audit-consumer-pilot.iteration2-v2-evidence-bundle/v1"
    assert pin["synthetic_fixture"] is True
    assert pin["boundary"] == pkg.SYNTHETIC_BUNDLE_BOUNDARY
    assert pin["producer_reference"]["repository"] == "mumei-lang/mumei-demo"
    assert pin["producer_reference"]["merge_commit"] == COMMIT


def test_file_digests_match_bytes(measured, tmp_path):
    result, bundle = package_bundle(measured, tmp_path)
    pin = load_pin(bundle)
    for entry in pin["files"]:
        data = (bundle / entry["path"]).read_bytes()
        assert sha(data) == entry["sha256"], entry["path"]
        if entry["role"] == "artifact":
            assert set(entry) == {"path", "sha256", "role", "reference"}
        else:
            assert set(entry) == {"path", "sha256", "role"}


def test_roles_present_for_completed_measurement(measured, tmp_path):
    result, bundle = package_bundle(measured, tmp_path)
    pin = load_pin(bundle)
    roles = {}
    for entry in pin["files"]:
        roles.setdefault(entry["role"], []).append(entry)
    assert len(roles["plan"]) == 1
    assert len(roles["measurement_manifest"]) == 1
    assert len(roles["report"]) == 4
    assert "invalidation_record" not in roles


def test_access_log_references_resolve_with_matching_digests(measured, tmp_path):
    """Every measurement-manifest access log entry resolves to a bundle artifact
    whose bytes recompute to the logged digest — the consumer strict-resolution precondition."""
    result, bundle = package_bundle(measured, tmp_path)
    pin = load_pin(bundle)
    artifacts = {e["reference"]: e for e in pin["files"] if e["role"] == "artifact"}
    manifest = json.loads((measured["out"] / "measurement_manifest.json").read_text())
    unresolved = []
    mismatched = []
    for entry in manifest["artifact_access_log"]:
        target = artifacts.get(entry["artifact_reference"])
        if target is None:
            unresolved.append(entry["artifact_reference"])
        elif target["sha256"] != entry["artifact_sha256"]:
            mismatched.append(entry["artifact_reference"])
    assert unresolved == [], f"unresolved: {unresolved[:3]}"
    assert mismatched == [], f"mismatched: {mismatched[:3]}"


def test_report_evidence_references_resolve(measured, tmp_path):
    result, bundle = package_bundle(measured, tmp_path)
    pin = load_pin(bundle)
    artifacts = {e["reference"]: e for e in pin["files"] if e["role"] == "artifact"}
    report = json.loads((measured["out"] / "report.training.json").read_text())
    for row in report["rows"]:
        target = artifacts.get(row["candidate_artifact"]["reference"])
        assert target is not None
        assert target["sha256"] == row["candidate_artifact"]["sha256"]
        for evidence in row["evidence_artifacts"]:
            target = artifacts.get(evidence["reference"])
            assert target is not None, evidence["reference"]
            assert target["sha256"] == evidence["sha256"]


def test_reference_path_convention(measured, tmp_path):
    """artifact:// references resolve to the same relative path inside the bundle."""
    result, bundle = package_bundle(measured, tmp_path)
    pin = load_pin(bundle)
    for entry in pin["files"]:
        if entry["role"] == "artifact" and entry["reference"].startswith("artifact://"):
            expected = entry["reference"][len("artifact://"):]
            # generation workspace files keep exact relative paths; generated/input artifacts follow the same convention
            assert entry["path"] == expected or entry["path"] in {"candidate-manifest", "iteration1.json"}, (entry["path"], expected)


def test_aborted_measurement_packaged_as_is(tmp_path):
    """Abort shape: record present, no completion manifest, missing cohort reports — packager never repairs."""
    binary = mfix.write_mock_binary(tmp_path)
    plan = mfix.make_plan(binary)
    fx = mfix.build_fixture(tmp_path, plan)
    iteration1 = mfix.make_iteration1_fixture(tmp_path, plan, fx)
    key = mfix.all_cohort_keys(plan)[0]
    target = fx["candidate_dir"] / "candidates" / key["id"] / f"run{key['run']}"
    mfix.tampered_same_length(target)
    result, out = mfix.run_measurement(tmp_path, plan, fx, binary, iteration1=iteration1)
    assert result["status"] == "aborted"
    bundle = tmp_path / "bundle"
    pkg.package(
        tmp_path / "plan.json", out, fx["candidate_dir"], iteration1, bundle,
        candidate_manifest_path=fx["manifest_path"],
        producer_merge_commit=COMMIT, synthetic=True,
    )
    pin = load_pin(bundle)
    roles = {}
    for entry in pin["files"]:
        roles.setdefault(entry["role"], []).append(entry)
    assert len(roles.get("invalidation_record", [])) == 1
    assert "measurement_manifest" not in roles
    # invalidation record evidence_reference resolves inside the bundle
    artifacts = {e["reference"]: e for e in pin["files"] if e["role"] == "artifact"}
    record = json.loads((bundle / roles["invalidation_record"][0]["path"]).read_text())
    ev = record["evidence_reference"]
    assert artifacts[ev["reference"]]["sha256"] == ev["sha256"]


def test_real_shaped_boundary_when_not_synthetic(measured, tmp_path):
    result, bundle = package_bundle(measured, tmp_path, synthetic=False)
    pin = load_pin(bundle)
    assert pin["synthetic_fixture"] is False
    assert pin["boundary"] == pkg.REAL_SHAPED_BUNDLE_BOUNDARY


def test_packaging_deterministic(measured, tmp_path):
    result1, bundle1 = package_bundle(measured, tmp_path / "a")
    result2, bundle2 = package_bundle(measured, tmp_path / "b")
    pin1 = (bundle1 / "PINNED_SOURCE.json").read_bytes()
    pin2 = (bundle2 / "PINNED_SOURCE.json").read_bytes()
    assert pin1 == pin2


def test_missing_executor_outputs_not_fabricated(measured, tmp_path):
    """A missing cohort report is never fabricated — the bundle simply lacks it."""
    (measured["out"] / "report.held_out.json").unlink()
    result, bundle = package_bundle(measured, tmp_path)
    pin = load_pin(bundle)
    reports = [e for e in pin["files"] if e["role"] == "report"]
    assert len(reports) == 3
    assert not any("held_out" in e["path"] for e in reports)


def test_generation_workspace_paths_preserved(measured, tmp_path):
    result, bundle = package_bundle(measured, tmp_path)
    pin = load_pin(bundle)
    paths = {e["path"] for e in pin["files"]}
    assert "prompt_template.txt" in paths
    assert "rows/TS03-D09_run1.draft.txt" in paths
    assert "generation_evidence.json" in paths
    for entry in pin["files"]:
        if entry["path"] in {"prompt_template.txt", "rows/TS03-D09_run1.draft.txt", "generation_evidence.json"}:
            assert entry["reference"] == f"artifact://{entry['path']}"


def test_packager_never_reads_outcome_content(measured, tmp_path):
    """Outcome-blindness structural test: corrupting report row CONTENT (not the
    file name or byte structure) must not change packaging behavior — the
    packager copies bytes without interpreting them."""
    report_path = measured["out"] / "report.training.json"
    original = report_path.read_bytes()
    mutated = original.replace(b"proven", b"pr0ven")
    if mutated != original:
        report_path.write_bytes(mutated)
    result, bundle = package_bundle(measured, tmp_path)
    pin = load_pin(bundle)
    report_entries = [e for e in pin["files"] if e["role"] == "report"]
    assert len(report_entries) == 4  # packaged regardless of content mutations


def test_cli_end_to_end(measured, tmp_path):
    import subprocess
    workspace, evidence_path = make_generation_workspace(tmp_path)
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "package_iteration2_bundle.py"),
         "--plan", str(measured["plan_path"]),
         "--executor-output", str(measured["out"]),
         "--candidate-dir", str(measured["fx"]["candidate_dir"]),
         "--iteration1-artifact", str(measured["iteration1"]),
         "--candidate-manifest", str(measured["fx"]["manifest_path"]),
         "--output-dir", str(tmp_path / "cli-bundle"),
         "--producer-merge-commit", COMMIT,
         "--synthetic",
         "--generation-workspace", str(workspace),
         "--generation-evidence", str(evidence_path)],
        capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stderr[-300:]
    result = json.loads(proc.stdout)
    assert result["status"] == "packaged"
    assert (tmp_path / "cli-bundle" / "PINNED_SOURCE.json").is_file()


def test_cli_incomplete_exits_nonzero_without_pin_source(measured, tmp_path):
    import subprocess
    output = tmp_path / "cli-incomplete-bundle"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "package_iteration2_bundle.py"),
         "--plan", str(measured["plan_path"]),
         "--executor-output", str(measured["out"]),
         "--candidate-dir", str(measured["fx"]["candidate_dir"]),
         "--iteration1-artifact", str(measured["iteration1"]),
         "--output-dir", str(output),
         "--producer-merge-commit", COMMIT,
         "--synthetic"],
        capture_output=True, text=True,
    )
    assert proc.returncode != 0
    result = json.loads(proc.stdout)
    assert result["status"] == "incomplete"
    assert "candidate manifest" in result["reason"]
    assert not (output / "PINNED_SOURCE.json").exists()


def test_plan_role_bytes_match_frozen_plan(measured, tmp_path):
    result, bundle = package_bundle(measured, tmp_path)
    pin = load_pin(bundle)
    plan_entry = [e for e in pin["files"] if e["role"] == "plan"][0]
    assert (bundle / plan_entry["path"]).read_bytes() == measured["plan_path"].read_bytes()
    plan_doc = json.loads(measured["plan_path"].read_text())
    assert v2.validate_plan_v2(plan_doc) == []


def test_workspace_path_dedupe_identical_bytes(measured, tmp_path):
    """Workspace file with the same relative path AND same bytes as a candidate
    artifact dedupes into a single entry — no duplicate."""
    result, bundle = package_bundle(measured, tmp_path)
    # add a workspace file matching a candidate path+bytes, repackage
    key = mfix.all_cohort_keys(measured["plan"])[0]
    candidate = measured["fx"]["candidate_dir"] / "candidates" / key["id"] / f"run{key['run']}"
    workspace = tmp_path / "gen-workspace"
    dup = workspace / "candidates" / key["id"]
    dup.mkdir(parents=True, exist_ok=True)
    (dup / f"run{key['run']}").write_bytes(candidate.read_bytes())
    bundle2 = tmp_path / "bundle-dedupe"
    result = pkg.package(
        measured["plan_path"], measured["out"], measured["fx"]["candidate_dir"], measured["iteration1"], bundle2,
        candidate_manifest_path=measured["fx"]["manifest_path"],
        producer_merge_commit=COMMIT, synthetic=True,
        generation_workspace=workspace,
    )
    assert result["status"] == "packaged", result
    pin = load_pin(bundle2)
    dupes = [e for e in pin["files"] if e["path"] == f"candidates/{key['id']}/run{key['run']}"]
    assert len(dupes) == 1


def test_workspace_path_collision_differing_bytes_fails_closed(measured, tmp_path):
    workspace, _evidence = make_generation_workspace(tmp_path)
    key = mfix.all_cohort_keys(measured["plan"])[0]
    dup = workspace / "candidates" / key["id"]
    dup.mkdir(parents=True, exist_ok=True)
    (dup / f"run{key['run']}").write_bytes(b"different bytes entirely")
    bundle = tmp_path / "bundle-collision"
    result = pkg.package(
        measured["plan_path"], measured["out"], measured["fx"]["candidate_dir"], measured["iteration1"], bundle,
        candidate_manifest_path=measured["fx"]["manifest_path"],
        producer_merge_commit=COMMIT, synthetic=True,
        generation_workspace=workspace,
    )
    assert result["status"] == "incomplete"
    assert "collision" in result["reason"]
    assert not (bundle / "PINNED_SOURCE.json").exists()


def test_missing_candidate_bytes_incomplete_no_pin_source(measured, tmp_path):
    """Silent-skip prohibition: missing candidate bytes → status incomplete, no PINNED_SOURCE."""
    key = mfix.all_cohort_keys(measured["plan"])[0]
    target = measured["fx"]["candidate_dir"] / "candidates" / key["id"] / f"run{key['run']}"
    target.unlink()
    result, bundle = package_bundle(measured, tmp_path)
    assert result["status"] == "incomplete"
    assert not (bundle / "PINNED_SOURCE.json").exists()


def test_missing_policy_bytes_incomplete(measured, tmp_path):
    (measured["fx"]["candidate_dir"] / "policy-document").unlink()
    result, bundle = package_bundle(measured, tmp_path)
    assert result["status"] == "incomplete"
    assert "policy" in result["reason"]
    assert not (bundle / "PINNED_SOURCE.json").exists()


def test_unrecognized_executor_output_file_fails_closed(measured, tmp_path):
    """A glob miss — executor output file with unrecognized name — is never silently dropped."""
    (measured["out"] / "mystery_scratch.json").write_bytes(b"{}")
    result, bundle = package_bundle(measured, tmp_path)
    assert result["status"] == "incomplete"
    assert "unrecognized" in result["reason"]


def test_missing_generated_artifact_incomplete(measured, tmp_path):
    """Access-log-required reference absent from disk → incomplete, never a packaged bundle."""
    key = mfix.all_cohort_keys(measured["plan"])[0]
    (measured["out"] / f"vacuity_{key['id']}_run{key['run']}.json").unlink()
    result, bundle = package_bundle(measured, tmp_path)
    assert result["status"] == "incomplete"
    assert "not packaged" in result["reason"] or "required reference" in result["reason"]
    assert not (bundle / "PINNED_SOURCE.json").exists()


def test_declared_digest_inconsistency_fails_closed(measured, tmp_path):
    """Packaged bytes disagreeing with an access-log declared digest → input inconsistency."""
    key = mfix.all_cohort_keys(measured["plan"])[0]
    artifact = measured["out"] / f"vacuity_{key['id']}_run{key['run']}.json"
    artifact.write_bytes(b'{"tampered": "post-measurement"}')
    result, bundle = package_bundle(measured, tmp_path)
    assert result["status"] == "incomplete"
    assert "declared digest" in result["reason"] or "inconsistenc" in result["reason"]


def test_multiple_iteration1_references_fail_closed(measured, tmp_path):
    """Distinct binding references across cohorts must not silently collapse."""
    import copy as _copy
    plan = _copy.deepcopy(measured["plan"])
    for name, cohort in plan["cohorts"].items():
        binding = cohort.get("baseline_labels_binding")
        if binding is not None and name != "training":
            binding["artifact_reference"] = f"proofs/other/{name}.json"
    plan_path = tmp_path / "plan-multi.json"
    plan_path.write_text(json.dumps(plan, sort_keys=True))
    result = pkg.package(
        plan_path, measured["out"], measured["fx"]["candidate_dir"], measured["iteration1"], tmp_path / "bundle-multi",
        candidate_manifest_path=measured["fx"]["manifest_path"],
        producer_merge_commit=COMMIT, synthetic=True,
    )
    assert result["status"] == "incomplete"
    assert "collapse" in result["reason"] or "multiple distinct" in result["reason"]


def test_manifest_reference_derived_path_dedupes_workspace_copy(measured, tmp_path):
    """Blocking: manifest reference artifact://candidates/manifest.json packages at
    that exact path; a workspace copy with identical bytes dedupes instead of
    producing a duplicate reference."""
    workspace, _ev = make_generation_workspace(tmp_path)
    manifest_bytes = measured["fx"]["manifest_path"].read_bytes()
    (workspace / "candidates").mkdir(exist_ok=True)
    (workspace / "candidates" / "manifest.json").write_bytes(manifest_bytes)
    result = pkg.package(
        measured["plan_path"], measured["out"], measured["fx"]["candidate_dir"], measured["iteration1"], tmp_path / "bundle-refderived",
        candidate_manifest_path=measured["fx"]["manifest_path"],
        producer_merge_commit=COMMIT, synthetic=True,
        generation_workspace=workspace,
    )
    assert result["status"] == "packaged", result.get("reason")
    pin = load_pin(tmp_path / "bundle-refderived")
    manifest_entries = [e for e in pin["files"] if e.get("reference") == "artifact://candidates/manifest.json"]
    assert len(manifest_entries) == 1
    assert manifest_entries[0]["path"] == "candidates/manifest.json"


def test_workspace_evidence_json_skipped(measured, tmp_path):
    workspace, evidence_path = make_generation_workspace(tmp_path)
    (workspace / "evidence.json").write_bytes(b'{"workspace": "copy of evidence"}')
    result = pkg.package(
        measured["plan_path"], measured["out"], measured["fx"]["candidate_dir"], measured["iteration1"], tmp_path / "bundle-evskip",
        candidate_manifest_path=measured["fx"]["manifest_path"],
        producer_merge_commit=COMMIT, synthetic=True,
        generation_workspace=workspace, generation_evidence_path=evidence_path,
    )
    assert result["status"] == "packaged"
    pin = load_pin(tmp_path / "bundle-evskip")
    evidence_entries = [e for e in pin["files"] if e["path"] == "evidence.json" or e["path"].endswith("/evidence.json")]
    assert evidence_entries == []
    canonical = [e for e in pin["files"] if e["path"] == "generation_evidence.json"]
    assert len(canonical) == 1



def test_runner_shaped_benchmark_input_self_contained_in_bundle(measured, tmp_path):
    # self-containment packaging proof: a generation workspace carrying the runner's
    # inputs/benchmark.json layout is packaged verbatim — the bundle carries the
    # benchmark input bytes with a digest the consumer recomputes over bundle bytes,
    # never producer-declared-only. the byte-exact copy itself and the access log
    # artifact:// reference are pinned in the generation runner tests; end-to-end
    # generation→measurement pipeline consistency is real-execution future work
    # (synthetic fixtures here use independent measurement candidates by design)
    workspace, evidence_path = make_generation_workspace(tmp_path)
    benchmark_bytes = b"synthetic benchmark input bytes for self-containment"
    inputs_dir = workspace / "inputs"
    inputs_dir.mkdir(exist_ok=True)
    (inputs_dir / "benchmark.json").write_bytes(benchmark_bytes)

    bundle = tmp_path / "bundle-inputs"
    pkg.package(
        measured["plan_path"], measured["out"], measured["fx"]["candidate_dir"], measured["iteration1"], bundle,
        candidate_manifest_path=measured["fx"]["manifest_path"],
        producer_merge_commit=COMMIT, synthetic=True,
        generation_workspace=workspace, generation_evidence_path=evidence_path,
    )
    pin = load_pin(bundle)
    entries = {e["path"]: e for e in pin["files"]}
    assert "inputs/benchmark.json" in entries, "benchmark input copy must be packaged into the bundle"
    bundled = bundle / "inputs" / "benchmark.json"
    assert bundled.is_file()
    assert bundled.read_bytes() == benchmark_bytes, "bundle bytes must byte-equal the workspace input copy"
    assert entries["inputs/benchmark.json"]["sha256"] == hashlib.sha256(benchmark_bytes).hexdigest(), \
        "consumer recomputes this digest over bundle bytes — it must match the input identity"


def test_producer_revision_foreign_commit_refused(tmp_path):
    """defect regression: a mumei-agent merge commit must never be accepted as
    the mumei-demo producer reference — the round-2 invocation error class."""
    from package_iteration2_bundle import validate_producer_revision

    problem = validate_producer_revision(FOREIGN_COMMIT)
    assert problem is not None
    assert "not a commit of mumei-lang/mumei-demo" in problem


def test_producer_revision_real_head_accepted():
    from package_iteration2_bundle import validate_producer_revision

    assert validate_producer_revision(COMMIT) is None


def test_producer_revision_malformed_refused():
    from package_iteration2_bundle import validate_producer_revision

    assert validate_producer_revision("not-a-commit") is not None
    assert validate_producer_revision("") is not None
    assert validate_producer_revision("c" * 40) is not None  # well-formed but not a repo commit
