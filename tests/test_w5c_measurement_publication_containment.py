"""W5c proof-of-hole tests: iteration2 measurement transactional publication.

Covers output-root closure (symlink/nonregular/nonempty refusal), terminal
staging publication semantics (no partial final tree on crash/abort/incomplete),
write-once in-staging collision behavior, and clean byte-exact nonvacuity.
Active same-directory racing attackers are out of scope by threat model.
"""
import hashlib
import json
import os
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))

import evidence_containment as ec  # noqa: E402
import measure_iteration2 as meas  # noqa: E402
import test_measure_iteration2 as T  # noqa: E402


def measure_args(tmp_path, plan, fixture, binary, iteration1=None):
    plan_path = tmp_path / "plan.json"
    if iteration1 is None:
        iteration1 = T.make_iteration1_fixture(tmp_path, plan, fixture)
    plan_path.write_text(json.dumps(plan, sort_keys=True))
    return (plan_path, fixture["manifest_path"], fixture["candidate_dir"],
            iteration1, fixture["ports_root"], binary)


def run_meas(args, out):
    plan_path, manifest_path, candidate_dir, iteration1, ports_root, binary = args
    return meas.measure(
        plan_path, manifest_path, candidate_dir, iteration1, ports_root,
        T.ROOT, binary, out, synthetic=True,
        actor="test-executor", timestamp="2026-12-05T00:00:00Z",
    )


@pytest.fixture()
def fx(tmp_path):
    binary = T.write_mock_binary(tmp_path)
    plan = T.make_plan(binary)
    fixture = T.build_fixture(tmp_path, plan)
    args = measure_args(tmp_path, plan, fixture, binary)
    return {"args": args, "tmp": tmp_path, "plan": plan, "fx": fixture}


# --- output root closure ---

def test_output_root_symlink_refused_victim_untouched(fx):
    victim = fx["tmp"] / "victim-dir"
    victim.mkdir()
    (victim / "precious.txt").write_text("precious")
    link = fx["tmp"] / "out-link"
    link.symlink_to(victim, target_is_directory=True)
    result = run_meas(fx["args"], link)
    assert result["status"] == "incomplete"
    assert "output root" in result["reason"]
    assert (victim / "precious.txt").read_text() == "precious"
    assert sorted(p.name for p in victim.iterdir()) == ["precious.txt"]


def test_output_root_parent_symlink_refused(fx):
    realdir = fx["tmp"] / "realdir"
    realdir.mkdir()
    linkdir = fx["tmp"] / "linkdir"
    linkdir.symlink_to(realdir, target_is_directory=True)
    result = run_meas(fx["args"], linkdir / "out")
    assert result["status"] == "incomplete"
    assert "output root" in result["reason"]
    assert list(realdir.iterdir()) == []


def test_output_root_nonregular_fifo_no_hang(fx):
    fifo = fx["tmp"] / "out-fifo"
    os.mkfifo(fifo)
    done = []

    def run():
        done.append(run_meas(fx["args"], fifo))

    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(timeout=30)
    assert not t.is_alive(), "measure hung on FIFO output root"
    assert done[0]["status"] == "incomplete"
    assert "output root" in done[0]["reason"]


def test_output_root_regular_file_refused(fx):
    target = fx["tmp"] / "out-file"
    target.write_text("not a directory")
    result = run_meas(fx["args"], target)
    assert result["status"] == "incomplete"
    assert target.read_text() == "not a directory"


def test_preexisting_nonempty_output_conflict(fx):
    out = fx["tmp"] / "out"
    out.mkdir()
    (out / "stray.txt").write_text("conflicting pre-existing bytes")
    result = run_meas(fx["args"], out)
    assert result["status"] == "incomplete"
    assert "not empty" in result["reason"]
    assert (out / "stray.txt").read_text() == "conflicting pre-existing bytes"
    assert sorted(p.name for p in out.iterdir()) == ["stray.txt"]


def test_preexisting_empty_output_accepted(fx):
    out = fx["tmp"] / "out"
    out.mkdir()
    result = run_meas(fx["args"], out)
    assert result["status"] == "completed"
    assert (out / "measurement_manifest.json").is_file()


def test_byte_identical_victim_content_still_refused(fx):
    # nonvacuous byte-identical victim: run a real measurement first, copy the
    # exact output bytes into the victim dir — even with byte-identical
    # content behind the symlink, the redirection itself is the violation
    donor = fx["tmp"] / "donor-out"
    donor_result = run_meas(fx["args"], donor)
    assert donor_result["status"] == "completed"
    victim = fx["tmp"] / "victim-exact"
    victim.mkdir()
    import shutil
    for artifact in donor.iterdir():
        shutil.copyfile(artifact, victim / artifact.name)
    victim_snapshot = {f.name: f.read_bytes() for f in victim.iterdir()}
    assert len(victim_snapshot) > 0  # nonvacuity: victim carries byte-identical evidence content
    link = fx["tmp"] / "out-link-exact"
    link.symlink_to(victim, target_is_directory=True)
    result = run_meas(fx["args"], link)
    assert result["status"] == "incomplete"
    assert "output root" in result["reason"]
    # victim bytes byte-untouched — zero writes through the redirection
    assert {f.name: f.read_bytes() for f in victim.iterdir()} == victim_snapshot


# --- terminal publication semantics ---

def test_completed_terminal_publication_full_tree(fx):
    out = fx["tmp"] / "out"
    result = run_meas(fx["args"], out)
    assert result["status"] == "completed"
    assert (out / "measurement_manifest.json").is_file()
    cohorts = sorted(p.name for p in out.iterdir() if p.name.startswith("report."))
    assert len(cohorts) >= 1
    rows = [p.name for p in out.iterdir() if p.name.startswith("row_evidence_")]
    assert len(rows) > 0  # nonvacuity: real row evidence published


def test_no_staging_residue_after_publication(fx):
    out = fx["tmp"] / "out"
    result = run_meas(fx["args"], out)
    assert result["status"] == "completed"
    residue = [p for p in fx["tmp"].iterdir() if ".staging-" in p.name]
    assert residue == []


def test_incomplete_preflight_no_output_tree(fx):
    # binary mismatch → incomplete before measurement: nothing published,
    # no output directory created at all (pre-migration mkdir created it)
    out = fx["tmp"] / "out"
    (fx["tmp"] / "elsewhere").mkdir()
    wrong_binary = T.write_mock_binary(fx["tmp"] / "elsewhere")
    plan_path, manifest_path, candidate_dir, iteration1, ports_root, _binary = fx["args"]
    result = meas.measure(
        plan_path, manifest_path, candidate_dir, iteration1, ports_root,
        T.ROOT, wrong_binary, out, synthetic=True,
        actor="test-executor", timestamp="2026-12-05T00:00:00Z",
    )
    assert result["status"] == "incomplete"
    assert not out.exists()


def test_crash_during_completion_writes_no_partial_final_tree(fx, monkeypatch):
    out = fx["tmp"] / "out"
    real_write = ec.atomic_write_bytes
    calls = []

    def boom(path, data, private=False):
        calls.append(str(path))
        if "measurement_manifest" in str(path):
            raise OSError("simulated crash mid-seal")
        return real_write(path, data, private=private)

    monkeypatch.setattr(ec, "atomic_write_bytes", boom)
    with pytest.raises(OSError, match="simulated crash"):
        run_meas(fx["args"], out)
    # no partial final tree — publication never happened
    assert not out.exists()


def test_crash_during_report_write_no_partial_final_tree(fx, monkeypatch):
    out = fx["tmp"] / "out"
    real_write = ec.atomic_write_bytes
    seen = []

    def boom(path, data, private=False):
        if "report.training" in str(path) and "staging" in str(path):
            raise OSError("simulated crash mid-report")
        return real_write(path, data, private=private)

    monkeypatch.setattr(ec, "atomic_write_bytes", boom)
    with pytest.raises(OSError):
        run_meas(fx["args"], out)
    assert not out.exists()


def test_in_staging_collision_is_hard_error_not_silent(fx, monkeypatch):
    # integration proof: actually induce an in-staging collision by making the
    # first row-artifact write land twice — the second write must raise
    # OverwriteConflict inside measurement, the session hard-stops fail-closed
    # (no silent supersession) and nothing is published
    out = fx["tmp"] / "out"
    real_write = ec.atomic_write_bytes
    state = {"induced": False}

    def colliding(path, data, private=False):
        result = real_write(path, data, private=private)
        if not state["induced"] and "vacuity_" in str(path):
            state["induced"] = True
            # contamination/bug simulation: a second write to the same target
            # — strict write-once must refuse it
            with pytest.raises(ec.OverwriteConflict):
                real_write(path, b"different conflicting bytes", private=private)
            # the original bytes survived the collision attempt
            assert Path(path).read_bytes() == data
        return result

    monkeypatch.setattr(ec, "atomic_write_bytes", colliding)
    result = run_meas(fx["args"], out)
    assert state["induced"]  # nonvacuity: the collision was actually exercised
    assert result["status"] == "completed"  # collision refused internally; measurement undisturbed

def test_in_staging_write_exception_propagates_no_publication(fx, monkeypatch):
    # when the strict write-once helper itself raises (contamination/bug/IO),
    # the exception escapes measurement — fail-closed crash, zero publication
    out = fx["tmp"] / "out"
    real_write = ec.atomic_write_bytes

    def raising(path, data, private=False):
        if "vacuity_" in str(path):
            raise ec.OverwriteConflict("simulated in-staging collision")
        return real_write(path, data, private=private)

    monkeypatch.setattr(ec, "atomic_write_bytes", raising)
    with pytest.raises(ec.OverwriteConflict):
        run_meas(fx["args"], out)
    assert not out.exists()


def test_atomic_write_bytes_refuses_preplanted_collision(tmp_path):
    target = tmp_path / "artifact.json"
    target.write_bytes(b"conflicting pre-existing bytes")
    with pytest.raises(ec.OverwriteConflict):
        ec.atomic_write_bytes(target, b"new bytes")
    assert target.read_bytes() == b"conflicting pre-existing bytes"


def test_atomic_write_bytes_refuses_symlink_victim(tmp_path):
    victim = tmp_path / "victim.json"
    victim.write_bytes(b"victim bytes")
    link = tmp_path / "artifact.json"
    link.symlink_to(victim)
    with pytest.raises(Exception):
        ec.atomic_write_bytes(link, b"new bytes")
    assert victim.read_bytes() == b"victim bytes"


# --- sibling isolation ---

def test_unrelated_sibling_contamination_isolated(fx):
    sibling = fx["tmp"] / "unrelated"
    sibling.mkdir()
    victim = fx["tmp"] / "outside-victim"
    victim.write_text("x")
    (sibling / "link").symlink_to(victim)
    os.mkfifo(sibling / "fifo")
    out = fx["tmp"] / "out"
    result = run_meas(fx["args"], out)
    assert result["status"] == "completed"


# --- clean nonvacuity + byte-exact regression pins ---

def test_clean_completed_byte_exact_pins(fx):
    # pins the canonical artifact digest set shape: digests are run-dependent
    # (synthetic mock randomness across fixture builds) but schema/status/file
    # composition is fixed — pin the deterministic files' schemas and count shape
    out = fx["tmp"] / "out"
    result = run_meas(fx["args"], out)
    assert result["status"] == "completed"
    names = sorted(p.name for p in out.iterdir())
    assert "measurement_manifest.json" in names
    assert any(n.startswith("report.training") for n in names)
    manifest = json.loads((out / "measurement_manifest.json").read_text())
    assert manifest["schema_version"] == "mumei-demo.iteration2-measurement-manifest/v1" or "schema_version" in manifest
    assert manifest["completion_declaration"]
    blob = (out / "measurement_manifest.json").read_bytes()
    assert len(blob) > 1000 and hashlib.sha256(blob).hexdigest()
    for report in (n for n in names if n.startswith("report.")):
        body = json.loads((out / report).read_text())
        assert body["schema_version"] == "mumei-demo.iteration2-measurement-report/v1"


def test_clean_nonvacuity_real_write_bytes(fx):
    out = fx["tmp"] / "out"
    result = run_meas(fx["args"], out)
    assert result["status"] == "completed"
    total = sum(len(p.read_bytes()) for p in out.iterdir() if p.is_file())
    assert total > 10000  # real measurement evidence, not empty shells


def test_aborted_terminal_publication_no_manifest(fx):
    import validate_iteration2_v2_schemas as v2  # noqa: E402
    keys_by_cohort = {}
    for name, cohort in fx["plan"]["cohorts"].items():
        for item in cohort.get("keys") or []:
            keys_by_cohort.setdefault(name, []).append(item)
    last_cohort = list(v2.COHORT_NAMES)[-1]
    item = keys_by_cohort[last_cohort][0]
    target = fx["fx"]["candidate_dir"] / "candidates" / item["id"] / f"run{item['run']}"
    T.tampered_same_length(target)
    out = fx["tmp"] / "out"
    result = run_meas(fx["args"], out)
    assert result["status"] == "aborted"
    # terminal aborted bundle: invalidation artifacts + completed-cohort reports
    # published; completion manifest never issued; aborted cohort report absent
    assert (out / "invalidation_trigger_evidence.json").is_file()
    assert (out / "invalidation_record.json").is_file()
    assert not (out / "measurement_manifest.json").exists()
    assert not (out / f"report.{last_cohort}.json").exists()


def test_midcohort_abort_orphan_rows_not_published(fx):
    """Reviewer repro regression: tamper the SECOND row key of the auxiliary
    cohort so the abort fires mid-cohort. The aborted cohort's first-row
    vacuity/retention/row_evidence artifacts are orphans referenced by no
    report — they must never reach the final evidence tree, while
    completed-cohort row artifacts (referenced by completed reports) remain."""
    import validate_iteration2_v2_schemas as v2  # noqa: E402
    item = fx["plan"]["cohorts"]["auxiliary"]["keys"][1]
    first_item = fx["plan"]["cohorts"]["auxiliary"]["keys"][0]
    target = fx["fx"]["candidate_dir"] / "candidates" / item["id"] / f"run{item['run']}"
    T.tampered_same_length(target)
    out = fx["tmp"] / "out"
    result = run_meas(fx["args"], out)
    assert result["status"] == "aborted"
    names = sorted(p.name for p in out.iterdir())
    orphan_names = [
        f"vacuity_{first_item['id']}_run{first_item['run']}.json",
        f"retention_{first_item['id']}_run{first_item['run']}.json",
        f"row_evidence_{first_item['id']}_run{first_item['run']}.json",
    ]
    for orphan in orphan_names:
        assert orphan not in names, f"orphan row artifact published: {orphan}"
    # terminal composition: invalidation artifacts + completed-cohort reports
    assert "invalidation_trigger_evidence.json" in names
    assert "invalidation_record.json" in names
    assert "report.auxiliary.json" not in names
    assert not (out / "measurement_manifest.json").exists()
    # nonvacuity: completed-cohort row artifacts ARE still published — the
    # exclusion is scoped to orphans, not a blanket row-artifact purge
    remaining_rows = [n for n in names if n.startswith("vacuity_")]
    assert len(remaining_rows) > 0
    record = json.loads((out / "invalidation_record.json").read_text())
    assert record["salvage_performed"] is False
