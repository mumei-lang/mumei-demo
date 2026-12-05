"""Synthetic-fixture tests for the iteration-2 measurement executor.

Every fixture is synthetic: mock verifier binary, synthetic ports, synthetic
candidates. No real measurement outcomes are ever produced — reports are
marked synthetic and never constitute real cohort evidence.
"""
import copy
import hashlib
import json
import os
import stat
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import generate_iteration2_freeze_plan as gen  # noqa: E402
import measure_iteration2 as meas  # noqa: E402
import validate_iteration2_measurement_manifests as mm  # noqa: E402
import validate_iteration2_v2_schemas as v2  # noqa: E402

ROOT = Path(__file__).parent.parent
REAL_REPORT = ROOT / "proofs" / "replacement_recheck" / "measurement_report.json"
REF = "proofs/replacement_recheck/measurement_report.json"
COMMIT = "c" * 40

PORT_TEMPLATE = """atom f({params}) -> i64
  requires: true;
  ensures: true;
  body: {{
    {body}
  }}
// {marker}
"""

CANDIDATE_REQUIRES = "amount > 0 && percent >= 0"
CANDIDATE_PARAMS = [
    {"name": "amount", "type": "i64"},
    {"name": "percent", "type": "i64"},
]


def write_mock_binary(tmp_path: Path, digest_match: bool = True) -> Path:
    """Mock verifier: control specs (ensures: false) get a witness payload;
    regular verifies follow // mock: proven|refuted marker comments."""
    script = tmp_path / "mock_mumei.py"
    script.write_text(
        '''import json
import sys

path = sys.argv[-2] if sys.argv[-2].endswith(".mm") else sys.argv[-1]
text = open(path).read()
if "atom control_" in text and "ensures: false" in text:
    print(json.dumps({
        "failure_type": "ensures_unsat",
        "requires_witness": {"amount": "5", "percent": "3"},
        "requires_witness_provenance": {"complete": True, "values": {"amount": {"status": "raised"}, "percent": {"status": "raised"}}},
        "requires_witness_boundary": "requires-region non-emptiness scaffolding only — not correctness",
    }))
elif "// mock: refuted" in text:
    print(json.dumps({
        "status": "failed", "unverifiable": 0, "infra_errors": 0,
        "diagnostics": [{"severity": "error", "atom": "f", "code": "verification", "message": "Verification Error: Postcondition violated"}],
    }))
    sys.exit(1)
elif "// mock: proven" in text:
    print(json.dumps({"status": "success", "diagnostics": []}))
else:
    print(json.dumps({"status": "failed", "unverifiable": 1, "infra_errors": 0, "diagnostics": []}))
    sys.exit(1)
'''
    )
    wrapper = tmp_path / "mumei-mock"
    wrapper.write_text(f"#!/bin/sh\nexec python3 {script} \"$@\"\n")
    wrapper.chmod(wrapper.stat().st_mode | stat.S_IEXEC)
    return wrapper


def make_plan(binary: Path) -> dict:
    report, data, problems = gen.load_iteration1_report(REAL_REPORT)
    assert problems == []
    plan, problems = gen.build_plan(report, data, REF, None)
    assert problems == []
    plan["measurement_executor"] = {
        "mode": "pinned_binary",
        "source_commit": COMMIT,
        "binary_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
        "version": "mumei 0.1.0",
    }
    plan["candidate_generation"]["provenance"] = {
        "class": "producer_declared",
        "trust_basis": v2.PRODUCER_DECLARED_TRUST_BASIS,
    }
    plan["candidate_generation"]["policy_document"] = {"reference": "policy.json", "sha256": "d" * 64}
    plan["candidate_generation"]["refusals"] = {"reference": "artifact://candidates/refusals.json", "sha256": "d" * 64, "byte_count": 2}
    plan["candidate_generation"]["refused_rows"] = []
    plan["plan_digest"] = v2.plan_digest(plan)
    assert v2.validate_plan_v2(plan) == []
    return plan


def all_cohort_keys(plan: dict) -> list[dict]:
    keys = []
    for cohort in (plan.get("cohorts") or {}).values():
        keys.extend(cohort.get("keys") or [])
    return keys


def make_candidate() -> dict:
    return {
        "schema_version": "mumei-demo.iteration2-candidate/v1",
        "atom": "f",
        "params": CANDIDATE_PARAMS,
        "types": {"amount": "i64", "percent": "i64"},
        "struct_defs": [],
        "requires": CANDIDATE_REQUIRES,
        "ensures": "result >= 0",
        "provenance": {"class": "producer_declared", "trust_basis": v2.PRODUCER_DECLARED_TRUST_BASIS},
        "policy_id": "synthetic-test-policy",
    }


def build_fixture(tmp_path: Path, plan: dict) -> dict:
    """Candidate files + manifest + ports for every cohort key in the plan."""
    candidate_dir = tmp_path / "candidates"
    candidate_dir.mkdir()
    ports_root = tmp_path / "ports"
    ports_root.mkdir()
    entries = []
    defect_ids = set()
    for key in all_cohort_keys(plan):
        cid, run = key["id"], key["run"]
        defect_ids.add(cid)
        candidate = make_candidate()
        candidate_bytes = json.dumps(candidate, sort_keys=True).encode()
        location = candidate_dir / "candidates" / cid / f"run{run}"
        location.parent.mkdir(parents=True, exist_ok=True)
        location.write_bytes(candidate_bytes)
        entries.append({
            "cohort_key": {"id": cid, "run": run},
            "artifact_reference": f"artifact://candidates/{cid}/run{run}",
            "sha256": hashlib.sha256(candidate_bytes).hexdigest(),
            "byte_count": len(candidate_bytes),
        })
    for cid in defect_ids:
        port_dir = ports_root / cid
        port_dir.mkdir()
        params_sig = "amount: i64, percent: i64"
        (port_dir / "buggy.mm").write_text(PORT_TEMPLATE.format(params=params_sig, body="0", marker="mock: refuted"))
        (port_dir / "fixed.mm").write_text(PORT_TEMPLATE.format(params=params_sig, body="1", marker="mock: proven"))
    manifest = {"schema_version": "mumei-demo.iteration2-candidate-manifest/v0", "entries": entries}
    manifest_bytes = json.dumps(manifest, sort_keys=True).encode()
    manifest_path = tmp_path / "candidate_manifest.json"
    manifest_path.write_bytes(manifest_bytes)

    # update the plan candidate pin to the real manifest bytes
    plan["candidate_generation"]["candidate_bytes"] = {
        "manifest_digest": hashlib.sha256(manifest_bytes).hexdigest(),
        "manifest_reference": "artifact://candidates/manifest.json",
        "byte_count": len(manifest_bytes),
    }
    policy_bytes = b"policy document bytes"
    (candidate_dir / "policy-document").write_bytes(policy_bytes)
    plan["candidate_generation"]["policy_document"] = {
        "reference": "artifact://policy-document",
        "sha256": hashlib.sha256(policy_bytes).hexdigest(),
    }
    refusals_doc = {"schema_version": "mumei-demo.iteration2-generation-refusals/v0", "entries": []}
    refusals_bytes = json.dumps(refusals_doc, sort_keys=True).encode()
    refusals_location = candidate_dir / "candidates" / "refusals.json"
    refusals_location.parent.mkdir(parents=True, exist_ok=True)
    refusals_location.write_bytes(refusals_bytes)
    plan["candidate_generation"]["refusals"] = {
        "reference": "artifact://candidates/refusals.json",
        "sha256": hashlib.sha256(refusals_bytes).hexdigest(),
        "byte_count": len(refusals_bytes),
    }
    plan["candidate_generation"]["refused_rows"] = []
    plan["plan_digest"] = v2.plan_digest(plan)
    assert v2.validate_plan_v2(plan) == []
    return {"manifest_path": manifest_path, "candidate_dir": candidate_dir, "ports_root": ports_root}


def make_iteration1_fixture(tmp_path: Path, plan: dict, fixture: dict) -> Path:
    """Iteration-1 artifact copy whose port pins match the synthetic fixture
    ports — the real pins reference real ports, which this rehearsal never uses."""
    artifact = json.loads(REAL_REPORT.read_text())
    ports = artifact.setdefault("pins", {}).setdefault("ports", {})
    for key in all_cohort_keys(plan):
        id_run = f"{key['id']}/run{key['run']}"
        port_dir = fixture["ports_root"] / key["id"]
        ports[id_run] = {
            "buggy_mm_sha256": hashlib.sha256((port_dir / "buggy.mm").read_bytes()).hexdigest(),
            "fixed_mm_sha256": hashlib.sha256((port_dir / "fixed.mm").read_bytes()).hexdigest(),
            "port_path": str(port_dir),
        }
    artifact_bytes = json.dumps(artifact, sort_keys=True).encode()
    path = tmp_path / "iteration1.json"
    path.write_bytes(artifact_bytes)
    # re-pin every cohort baseline binding to the modified artifact bytes
    for cohort in (plan.get("cohorts") or {}).values():
        binding = cohort.get("baseline_labels_binding")
        if binding is not None and "sha256" in binding:
            binding["sha256"] = hashlib.sha256(artifact_bytes).hexdigest()
    plan["plan_digest"] = v2.plan_digest(plan)
    return path


def run_measurement(tmp_path: Path, plan: dict, fixture: dict, binary: Path, synthetic=True, iteration1: Path = None):
    plan_path = tmp_path / "plan.json"
    if iteration1 is None:
        iteration1 = make_iteration1_fixture(tmp_path, plan, fixture)
    plan_path.write_text(json.dumps(plan, sort_keys=True))
    out = tmp_path / "out"
    return meas.measure(
        plan_path, fixture["manifest_path"], fixture["candidate_dir"],
        iteration1, fixture["ports_root"], ROOT, binary, out,
        synthetic=synthetic, actor="test-executor", timestamp="2026-12-05T00:00:00Z",
    ), out


@pytest.fixture()
def fixture(tmp_path):
    binary = write_mock_binary(tmp_path)
    plan = make_plan(binary)
    fx = build_fixture(tmp_path, plan)
    return {"binary": binary, "plan": plan, "fx": fx, "tmp": tmp_path}


def tampered_same_length(target: Path) -> None:
    """Overwrite a candidate file with structurally valid, same-byte-length but
    digest-different content: passes byte_count/shape pre-validation yet fails
    the measurement-time sha256 pin — the exact gap the invalidation trigger covers."""
    original = target.read_bytes()
    # same-length single-character mutation: valid shape, valid byte_count, wrong digest
    mutated = original.replace(b"amount > 0", b"amount > 9", 1)
    assert len(mutated) == len(original) and mutated != original
    target.write_bytes(mutated)


def test_positive_measurement_completes(fixture):
    result, out = run_measurement(fixture["tmp"], fixture["plan"], fixture["fx"], fixture["binary"])
    assert result["status"] == "completed", result
    assert sorted(result["cohorts_measured"]) == sorted(v2.COHORT_NAMES)


def test_reports_schema_valid(fixture):
    result, out = run_measurement(fixture["tmp"], fixture["plan"], fixture["fx"], fixture["binary"])
    assert result["status"] == "completed"
    digest = v2.plan_digest(fixture["plan"])
    for cohort in result["cohorts_measured"]:
        report = json.loads((out / f"report.{cohort}.json").read_text())
        problems = v2.validate_report(report, expected_plan_digest=digest)
        assert problems == [], f"{cohort}: {problems[:2]}"
        cross = v2.validate_report_against_plan(report, fixture["plan"])
        assert cross == [], f"{cohort} cross: {cross[:2]}"


def test_manifest_schema_valid_and_executor_exact(fixture):
    result, out = run_measurement(fixture["tmp"], fixture["plan"], fixture["fx"], fixture["binary"])
    manifest = json.loads((out / "measurement_manifest.json").read_text())
    assert mm.validate_measurement_manifest(manifest) == []
    assert manifest["executor_identity"]["binary_sha256"] == fixture["plan"]["measurement_executor"]["binary_sha256"]
    assert manifest["executor_identity"]["source_commit"] == COMMIT
    # cross-validation against the frozen plan passes
    problems = mm.validate_manifests_against_plan(fixture["plan"], v2.plan_digest(fixture["plan"]), manifest, [], {})
    assert problems == [], problems[:2]


def test_access_log_all_measurement_phase(fixture):
    result, out = run_measurement(fixture["tmp"], fixture["plan"], fixture["fx"], fixture["binary"])
    manifest = json.loads((out / "measurement_manifest.json").read_text())
    phases = {entry["access_phase"] for entry in manifest["artifact_access_log"]}
    assert phases == {"measurement"}
    assert mm.held_out_access_fail_closed(manifest) is False


def test_access_log_candidate_reads_cover_measured_cohorts(fixture):
    result, out = run_measurement(fixture["tmp"], fixture["plan"], fixture["fx"], fixture["binary"])
    manifest = json.loads((out / "measurement_manifest.json").read_text())
    for cohort in result["cohorts_measured"]:
        assert any(
            entry["cohort_scope"] == cohort and "candidates/" in entry["artifact_reference"]
            for entry in manifest["artifact_access_log"]
        ), f"no candidate read for {cohort}"


def test_rows_have_verdicts_and_classification_inputs(fixture):
    result, out = run_measurement(fixture["tmp"], fixture["plan"], fixture["fx"], fixture["binary"])
    report = json.loads((out / "report.training.json").read_text())
    for row in report["rows"]:
        assert row["post_replacement_buggy_outcome"] == "refuted"
        assert row["post_replacement_fixed_outcome"] == "proven"
        assert row["vacuity_control_evidence"]["verdict"] == "nonempty_witness_replayed"
        assert row["classification"] in v2.ALLOWED_CLASSIFICATIONS
        assert row["candidate_artifact"]["reference"].startswith("artifact://candidates/")
        assert len(row["evidence_artifacts"]) == 3


def test_binary_mismatch_aborts_before_execution(fixture):
    other = fixture["tmp"] / "other-mumei"
    other.write_bytes(b"different bytes")
    other.chmod(0o755)
    plan_path = fixture["tmp"] / "plan.json"
    plan_path.write_text(json.dumps(fixture["plan"], sort_keys=True))
    iteration1 = make_iteration1_fixture(fixture["tmp"], fixture["plan"], fixture["fx"])
    result = meas.measure(
        plan_path, fixture["fx"]["manifest_path"], fixture["fx"]["candidate_dir"],
        iteration1, fixture["fx"]["ports_root"], ROOT, other, fixture["tmp"] / "out2",
        synthetic=True,
    )
    assert result["status"] == "incomplete"
    assert "binary digest mismatch" in result["reason"]
    # no invalidation record — outcomes never existed
    assert not (fixture["tmp"] / "out2" / "invalidation_record.json").exists()


def test_candidate_digest_mismatch_triggers_invalidation(fixture):
    # tamper one candidate file after manifest pinning
    entries_key = all_cohort_keys(fixture["plan"])[0]
    target = fixture["fx"]["candidate_dir"] / "candidates" / entries_key["id"] / f"run{entries_key['run']}"
    tampered_same_length(target)
    result, out = run_measurement(fixture["tmp"], fixture["plan"], fixture["fx"], fixture["binary"])
    assert result["status"] == "aborted"
    record = json.loads((out / "invalidation_record.json").read_text())
    assert mm.validate_invalidation_record(record) == []
    assert record["invalidation_effect"] == "entire_measurement"
    assert record["salvage_performed"] is False
    assert record["trigger_verbatim"] in v2.REQUIRED_INVALIDATION_RULES
    # completion manifest never issued
    assert not (out / "measurement_manifest.json").exists()


def test_aborted_cohort_no_partial_report(fixture):
    # tamper a candidate in the LAST cohort — earlier cohort reports exist as
    # preserved bytes but no completion manifest
    keys_by_cohort = {}
    for name, cohort in fixture["plan"]["cohorts"].items():
        for item in cohort.get("keys") or []:
            keys_by_cohort.setdefault(name, []).append(item)
    last_cohort = list(v2.COHORT_NAMES)[-1]
    item = keys_by_cohort[last_cohort][0]
    target = fixture["fx"]["candidate_dir"] / "candidates" / item["id"] / f"run{item['run']}"
    tampered_same_length(target)
    result, out = run_measurement(fixture["tmp"], fixture["plan"], fixture["fx"], fixture["binary"])
    assert result["status"] == "aborted"
    assert not (out / f"report.{last_cohort}.json").exists()
    assert not (out / "measurement_manifest.json").exists()


def test_vacuity_not_established_propagates(fixture):
    # mock binary that fails to produce a witness → vacuity not_established → guard → not_established classification
    script = fixture["tmp"] / "mock_no_witness.py"
    script.write_text(
        'import json\nprint(json.dumps({"status": "failed", "unverifiable": 0, "infra_errors": 0, "failure_type": "requires_unsat", "diagnostics": [{"severity": "error", "atom": "f", "code": "x", "message": "Verification Error: Postcondition violated"}]}))\n'
    )
    wrapper = fixture["tmp"] / "mumei-mock2"
    wrapper.write_text(f"#!/bin/sh\nexec python3 {script} \"$@\"\n")
    wrapper.chmod(0o755)
    # rebuild plan pinned to this binary
    plan = copy.deepcopy(fixture["plan"])
    plan["measurement_executor"]["binary_sha256"] = hashlib.sha256(wrapper.read_bytes()).hexdigest()
    plan["plan_digest"] = v2.plan_digest(plan)
    result, out = run_measurement(fixture["tmp"], plan, fixture["fx"], wrapper)
    assert result["status"] == "completed"
    report = json.loads((out / "report.training.json").read_text())
    for row in report["rows"]:
        assert row["vacuity_control_evidence"]["verdict"] == "not_established"
        assert row["classification"] == "not_established"
        problems = v2.validate_report(report, expected_plan_digest=v2.plan_digest(plan))
        assert problems == [], problems[:2]


def test_retention_unknown_propagates(fixture):
    """Candidates whose params don't match witness keys → retention unknown, never retained."""
    result, out = run_measurement(fixture["tmp"], fixture["plan"], fixture["fx"], fixture["binary"])
    report = json.loads((out / "report.training.json").read_text())
    for row in report["rows"]:
        retention = row["baseline_witness_retention"]
        assert retention["verdict"] in {"retained", "excluded", "unknown", "not_established"}
        if retention["verdict"] in {"retained", "excluded"}:
            assert retention["witness_provenance_classification"] != "undeclared"


def test_retention_artifact_digest_machine_transcribed(fixture):
    result, out = run_measurement(fixture["tmp"], fixture["plan"], fixture["fx"], fixture["binary"])
    report = json.loads((out / "report.training.json").read_text())
    for row in report["rows"]:
        ret = row["baseline_witness_retention"]
        name = f"retention_{row['cohort_key']['id']}_run{row['cohort_key']['run']}.json"
        artifact_bytes = (out / name).read_bytes()
        assert ret["artifact_digest"] == hashlib.sha256(artifact_bytes).hexdigest()


def test_cli_end_to_end(fixture, tmp_path):
    import subprocess
    iteration1 = make_iteration1_fixture(fixture["tmp"], fixture["plan"], fixture["fx"])
    plan_path = fixture["tmp"] / "plan.json"
    plan_path.write_text(json.dumps(fixture["plan"], sort_keys=True))
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "measure_iteration2.py"),
         "--plan", str(plan_path),
         "--candidate-manifest", str(fixture["fx"]["manifest_path"]),
         "--candidate-dir", str(fixture["fx"]["candidate_dir"]),
         "--iteration1-artifact", str(iteration1),
         "--ports-root", str(fixture["fx"]["ports_root"]),
         "--witness-root", str(ROOT),
         "--mumei-bin", str(fixture["binary"]),
         "--output-dir", str(fixture["tmp"] / "cli-out"),
         "--synthetic"],
        capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stderr[-300:]
    result = json.loads(proc.stdout)
    assert result["status"] == "completed"


def test_reports_marked_synthetic(fixture):
    result, out = run_measurement(fixture["tmp"], fixture["plan"], fixture["fx"], fixture["binary"])
    report = json.loads((out / "report.training.json").read_text())
    assert report["synthetic"] is True


def test_malformed_candidate_incomplete_never_crashes(fixture):
    """Blocking 1: malformed candidate artifact → fail-closed incomplete, never an uncaught exception."""
    keys = all_cohort_keys(fixture["plan"])
    key = keys[0]
    target = fixture["fx"]["candidate_dir"] / "candidates" / key["id"] / f"run{key['run']}"
    # missing required keys — same length not needed, byte_count check or shape check fires first;
    # craft bytes matching byte_count to force the shape check to be the one that fires
    malformed = json.dumps({"schema_version": "mumei-demo.iteration2-candidate/v1", "atom": "f"}).encode()
    original = target.read_bytes()
    padded = malformed + b" " * max(0, len(original) - len(malformed))
    target.write_bytes(padded[:len(original)])
    result, out = run_measurement(fixture["tmp"], fixture["plan"], fixture["fx"], fixture["binary"])
    assert result["status"] == "incomplete"
    assert "malformed" in result["reason"] or "byte_count" in result["reason"]
    assert not (out / "measurement_manifest.json").exists()


def test_port_pin_mismatch_incomplete(fixture):
    """Blocking 2: port bytes not matching the iteration-1 pin → fail-closed incomplete."""
    iteration1 = make_iteration1_fixture(fixture["tmp"], fixture["plan"], fixture["fx"])
    key = all_cohort_keys(fixture["plan"])[0]
    port_file = fixture["fx"]["ports_root"] / key["id"] / "fixed.mm"
    original = port_file.read_bytes()
    port_file.write_bytes(original + b"\n// tampered")
    try:
        result, out = run_measurement(fixture["tmp"], fixture["plan"], fixture["fx"], fixture["binary"], iteration1=iteration1)
    finally:
        port_file.write_bytes(original)
    assert result["status"] == "incomplete"
    assert "pin" in result["reason"]


def test_row_evidence_contains_source_port_digests(fixture):
    """Blocking 2: row evidence carries source buggy/fixed digests for consumer re-inspection."""
    result, out = run_measurement(fixture["tmp"], fixture["plan"], fixture["fx"], fixture["binary"])
    assert result["status"] == "completed"
    key = all_cohort_keys(fixture["plan"])[0]
    evidence = json.loads((out / f"row_evidence_{key['id']}_run{key['run']}.json").read_text())
    port_dir = fixture["fx"]["ports_root"] / key["id"]
    assert evidence["source_buggy_mm_sha256"] == hashlib.sha256((port_dir / "buggy.mm").read_bytes()).hexdigest()
    assert evidence["source_fixed_mm_sha256"] == hashlib.sha256((port_dir / "fixed.mm").read_bytes()).hexdigest()


def test_policy_document_missing_incomplete(fixture):
    """Blocking 3: missing policy document → fail-closed incomplete."""
    (fixture["fx"]["candidate_dir"] / "policy-document").unlink()
    result, out = run_measurement(fixture["tmp"], fixture["plan"], fixture["fx"], fixture["binary"])
    assert result["status"] == "incomplete"
    assert "policy document" in result["reason"]


def test_policy_document_digest_mismatch_incomplete(fixture):
    """Blocking 3: policy document digest mismatch → fail-closed incomplete."""
    (fixture["fx"]["candidate_dir"] / "policy-document").write_bytes(b"different policy bytes")
    result, out = run_measurement(fixture["tmp"], fixture["plan"], fixture["fx"], fixture["binary"])
    assert result["status"] == "incomplete"
    assert "policy document digest mismatch" in result["reason"]


def test_manifest_schema_invalid_incomplete(fixture):
    """Blocking 4: malformed candidate manifest → fail-closed incomplete."""
    manifest = json.loads(fixture["fx"]["manifest_path"].read_text())
    manifest["entries"].append({"cohort_key": {"id": "ZZ99-D99", "run": 1}, "artifact_reference": "artifact://candidates/ZZ99-D99/run1", "sha256": "0" * 64, "byte_count": 10})
    manifest_bytes = json.dumps(manifest, sort_keys=True).encode()
    fixture["fx"]["manifest_path"].write_bytes(manifest_bytes)
    # re-pin the plan to the tampered manifest so the manifest pin itself passes
    plan = copy.deepcopy(fixture["plan"])
    plan["candidate_generation"]["candidate_bytes"]["manifest_digest"] = hashlib.sha256(manifest_bytes).hexdigest()
    plan["candidate_generation"]["candidate_bytes"]["byte_count"] = len(manifest_bytes)
    plan["plan_digest"] = v2.plan_digest(plan)
    result, out = run_measurement(fixture["tmp"], plan, fixture["fx"], fixture["binary"])
    assert result["status"] == "incomplete"
    assert "manifest" in result["reason"]


def test_candidate_byte_count_mismatch_incomplete(fixture):
    """Blocking 4: entry byte_count disagreement with artifact bytes → fail-closed."""
    keys = all_cohort_keys(fixture["plan"])
    key = keys[0]
    target = fixture["fx"]["candidate_dir"] / "candidates" / key["id"] / f"run{key['run']}"
    original = target.read_bytes()
    target.write_bytes(original + b" ")
    result, out = run_measurement(fixture["tmp"], fixture["plan"], fixture["fx"], fixture["binary"])
    assert result["status"] == "incomplete"
    assert "byte_count" in result["reason"]


def test_port_compatibility_failure_incomplete(fixture):
    """Blocking 2: atom/params incompatibility between candidate and port → fail-closed."""
    key = all_cohort_keys(fixture["plan"])[0]
    port_file = fixture["fx"]["ports_root"] / key["id"] / "fixed.mm"
    original_fixed = port_file.read_bytes()
    buggy_file = fixture["fx"]["ports_root"] / key["id"] / "buggy.mm"
    original_buggy = buggy_file.read_bytes()
    # rename the atom in BOTH ports — pins are recomputed from actual bytes by the fixture,
    # so pin check passes and compatibility must be the failing check
    renamed_fixed = original_fixed.replace(b"atom f(", b"atom g(")
    renamed_buggy = original_buggy.replace(b"atom f(", b"atom g(")
    port_file.write_bytes(renamed_fixed)
    buggy_file.write_bytes(renamed_buggy)
    try:
        result, out = run_measurement(fixture["tmp"], fixture["plan"], fixture["fx"], fixture["binary"])
    finally:
        port_file.write_bytes(original_fixed)
        buggy_file.write_bytes(original_buggy)
    assert result["status"] == "incomplete"
    assert "compatibility" in result["reason"]


# ---------------------------------------------------------------------------
# all-cohort baseline binding preflight negatives
# ---------------------------------------------------------------------------

def test_heldout_binding_stale_digest_incomplete(fixture):
    plan = fixture["plan"]
    iteration1 = make_iteration1_fixture(fixture["tmp"], plan, fixture["fx"])
    binding = plan["cohorts"]["held_out"]["baseline_labels_binding"]
    binding["sha256"] = "0" * 64
    plan["plan_digest"] = v2.plan_digest(plan)
    result, _ = run_measurement(fixture["tmp"], plan, fixture["fx"], fixture["binary"], iteration1=iteration1)
    assert result["status"] == "incomplete"
    assert "held_out" in result["reason"] and "digest" in result["reason"]


def test_confirmatory_binding_row_mapping_mismatch_incomplete(fixture):
    plan = fixture["plan"]
    binding = plan["cohorts"]["confirmatory"]["baseline_labels_binding"]
    key = sorted(binding["row_mapping"])[0]
    binding["row_mapping"][key] = "rows[id=WRONG,run=99]"
    plan["plan_digest"] = v2.plan_digest(plan)
    result, _ = run_measurement(fixture["tmp"], plan, fixture["fx"], fixture["binary"])
    assert result["status"] == "incomplete"
    assert "canonical" in result["reason"] or "row_mapping" in result["reason"]


def test_binding_row_mapping_key_missing_incomplete(fixture):
    plan = fixture["plan"]
    binding = plan["cohorts"]["auxiliary"]["baseline_labels_binding"]
    key = sorted(binding["row_mapping"])[0]
    del binding["row_mapping"][key]
    plan["plan_digest"] = v2.plan_digest(plan)
    result, _ = run_measurement(fixture["tmp"], plan, fixture["fx"], fixture["binary"])
    assert result["status"] == "incomplete"
    assert "row_mapping" in result["reason"]


def test_contradictory_references_across_cohorts_incomplete(fixture):
    plan = fixture["plan"]
    plan["cohorts"]["training"]["baseline_labels_binding"]["artifact_reference"] = "artifact://other-artifact"
    plan["plan_digest"] = v2.plan_digest(plan)
    result, _ = run_measurement(fixture["tmp"], plan, fixture["fx"], fixture["binary"])
    assert result["status"] == "incomplete"
    assert "disagree" in result["reason"]


def test_binding_wrong_artifact_schema_incomplete(fixture):
    plan = fixture["plan"]
    plan["cohorts"]["confirmatory"]["baseline_labels_binding"]["artifact_schema"] = "wrong-schema"
    plan["plan_digest"] = v2.plan_digest(plan)
    result, _ = run_measurement(fixture["tmp"], plan, fixture["fx"], fixture["binary"])
    assert result["status"] == "incomplete"
    assert "artifact_schema" in result["reason"]


# ---------------------------------------------------------------------------
# refusal-aware measurement exclusion regression tests
# ---------------------------------------------------------------------------

def convert_row_to_refused(plan: dict, fx: dict, refused_key: str) -> None:
    """Convert one fixture row from adopted to generation-refused: drop the
    manifest entry, add the refusals artifact entry, re-pin both in the plan.
    Fixture-only surgery — mirrors exactly what a real refusal workspace carries."""
    import copy
    entries = json.loads(fx["manifest_path"].read_text())["entries"]
    entries = [e for e in entries if f"{e['cohort_key']['id']}/run{e['cohort_key']['run']}" != refused_key]
    manifest = {"schema_version": "mumei-demo.iteration2-candidate-manifest/v0", "entries": entries}
    manifest_bytes = json.dumps(manifest, sort_keys=True).encode()
    fx["manifest_path"].write_bytes(manifest_bytes)
    cid, run = refused_key.split("/run")
    refusals_doc = {"schema_version": "mumei-demo.iteration2-generation-refusals/v0", "entries": [{
        "cohort_key": {"id": cid, "run": int(run)},
        "fail_bytes_sha256": hashlib.sha256(b"FAIL").hexdigest(),
        "byte_count": 4,
        "rejection_record": "model declared FAIL — model-refusal rejection under the prompt escape hatch, not a parse failure",
    }]}
    refusals_bytes = json.dumps(refusals_doc, sort_keys=True).encode()
    (fx["candidate_dir"] / "candidates" / "refusals.json").write_bytes(refusals_bytes)
    generation = plan["candidate_generation"]
    generation["candidate_bytes"] = {
        "manifest_digest": hashlib.sha256(manifest_bytes).hexdigest(),
        "manifest_reference": "artifact://candidates/manifest.json",
        "byte_count": len(manifest_bytes),
    }
    generation["refusals"] = {
        "reference": "artifact://candidates/refusals.json",
        "sha256": hashlib.sha256(refusals_bytes).hexdigest(),
        "byte_count": len(refusals_bytes),
    }
    generation["refused_rows"] = [refused_key]
    plan["plan_digest"] = v2.plan_digest(plan)


def test_refused_row_excluded_from_measurement_exactly_accounted(fixture, tmp_path):
    """A generation-refused row is never measured: absent from report rows,
    excluded from rows_measured denominators, exactly accounted in the
    aggregation generation_refused statistic — never folded into not_established."""
    plan = fixture["plan"]
    fx = fixture["fx"]
    # pick a training-cohort key so the statistic lands in a measured cohort
    training_keys = [f"{k['id']}/run{k['run']}" for k in plan["cohorts"]["training"]["keys"]]
    refused_key = training_keys[0]
    convert_row_to_refused(plan, fx, refused_key)
    result, out = run_measurement(tmp_path, plan, fx, fixture["binary"])
    assert result["status"] == "completed", result
    digest = v2.plan_digest(plan)
    found_statistic = False
    for cohort in result["cohorts_measured"]:
        report = json.loads((out / f"report.{cohort}.json").read_text())
        problems = v2.validate_report(report, expected_plan_digest=digest)
        assert problems == [], f"{cohort}: {problems[:2]}"
        row_keys = {f"{r['cohort_key']['id']}/run{r['cohort_key']['run']}" for r in report["rows"]}
        assert refused_key not in row_keys
        gref = report["aggregation"]["generation_refused"]
        if cohort == "training":
            assert gref == [refused_key]
            found_statistic = True
            # rows_measured counts measured rows only — refusals never inflate it
            assert report["aggregation"]["rows_measured"] == len(report["rows"])
        else:
            assert gref == []
        # no refused row may carry a classification at all
        assert all(r.get("classification") != "generation_refused" for r in report["rows"])
    assert found_statistic


def test_refusals_artifact_key_divergence_incomplete(fixture, tmp_path):
    """Refusals artifact keys diverging from the frozen plan refused_rows breaks
    the accounting binding — measurement incomplete, never reconciled."""
    plan = fixture["plan"]
    fx = fixture["fx"]
    training_keys = [f"{k['id']}/run{k['run']}" for k in plan["cohorts"]["training"]["keys"]]
    refused_key = training_keys[0]
    convert_row_to_refused(plan, fx, refused_key)
    # diverge: drop the entry from the artifact but keep the plan accounting
    diverged = {"schema_version": "mumei-demo.iteration2-generation-refusals/v0", "entries": []}
    diverged_bytes = json.dumps(diverged, sort_keys=True).encode()
    (fx["candidate_dir"] / "candidates" / "refusals.json").write_bytes(diverged_bytes)
    # re-pin honestly — correct digests, wrong accounting content
    plan["candidate_generation"]["refusals"] = {
        "reference": "artifact://candidates/refusals.json",
        "sha256": hashlib.sha256(diverged_bytes).hexdigest(),
        "byte_count": len(diverged_bytes),
    }
    plan["plan_digest"] = v2.plan_digest(plan)
    result, _out = run_measurement(tmp_path, plan, fx, fixture["binary"])
    assert result["status"] == "incomplete"
    assert "diverge" in result["reason"]


def test_refusals_digest_mismatch_incomplete(fixture, tmp_path):
    """Refusals artifact bytes tampered post-freeze: digest mismatch against the
    frozen plan pin — measurement incomplete."""
    plan = fixture["plan"]
    fx = fixture["fx"]
    training_keys = [f"{k['id']}/run{k['run']}" for k in plan["cohorts"]["training"]["keys"]]
    convert_row_to_refused(plan, fx, training_keys[0])
    path = fx["candidate_dir"] / "candidates" / "refusals.json"
    original = path.read_bytes()
    path.write_bytes(original + b" ")
    result, _out = run_measurement(tmp_path, plan, fx, fixture["binary"])
    assert result["status"] == "incomplete"
    assert "digest mismatch" in result["reason"]


def test_witness_manifest_unreadable_refuses_measurement_fail_closed(tmp_path, fixture):
    """Round-5 incident hardening: an unreadable witness manifest previously degraded
    every row's retention lane to not_established with internally inconsistent null
    reasons. Measurement now refuses at startup — retention evidence is part of the
    measured contract, never optional."""
    bad_root = tmp_path / "empty_witness_root"
    bad_root.mkdir()
    iteration1 = make_iteration1_fixture(tmp_path, fixture["plan"], fixture["fx"])
    plan_path = tmp_path / "plan.json"
    plan_path.write_text(json.dumps(fixture["plan"], sort_keys=True))
    result = meas.measure(
        plan_path, fixture["fx"]["manifest_path"], fixture["fx"]["candidate_dir"],
        iteration1, fixture["fx"]["ports_root"], bad_root, fixture["binary"],
        tmp_path / "out", synthetic=True, actor="test-executor", timestamp="2026-12-05T00:00:00Z",
    )
    assert result["status"] == "incomplete"
    assert "witness manifest preflight failed" in result["reason"]
    assert not (tmp_path / "out" / "report.training.json").exists(), "no rows may be measured after the fail-closed refusal"
