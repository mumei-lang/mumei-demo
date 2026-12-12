"""W2b writer containment tests for generate_iteration2_freeze_plan.py.

The output plan is an immutable measurement contract written via
write_bytes_once_or_identical: identical regeneration tolerated, differing
pre-existing output refused, pre-planted symlink/non-regular contamination
closed before any byte is written. All paths are tmp_path only; no secret
values are ever written to output.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / "scripts" / "generate_iteration2_freeze_plan.py"
REAL_REPORT = ROOT / "proofs" / "replacement_recheck" / "measurement_report.json"
REF = "proofs/replacement_recheck/measurement_report.json"

SENTINEL = "w2b-test-sentinel-not-a-real-secret"


def run_generator(out, extra_args=None):
    cmd = [sys.executable, str(SCRIPT),
           "--iteration1-report", str(REAL_REPORT), "--artifact-reference", REF,
           "--output", str(out)]
    if extra_args:
        cmd.extend(extra_args)
    return subprocess.run(cmd, capture_output=True, text=True)


def test_clean_write_success(tmp_path):
    out = tmp_path / "plan.json"
    proc = run_generator(out)
    assert proc.returncode == 0, proc.stdout
    assert out.is_file()
    plan = json.loads(out.read_text())
    assert plan["plan_digest"]


def test_identical_rerun_tolerated_bytes_unchanged(tmp_path):
    out = tmp_path / "plan.json"
    first = run_generator(out)
    assert first.returncode == 0
    before = out.read_bytes()
    second = run_generator(out)
    assert second.returncode == 0, second.stdout
    assert "PASS" in second.stdout
    assert out.read_bytes() == before


def test_differing_preexisting_output_refused(tmp_path):
    out = tmp_path / "plan.json"
    out.write_text('{"different": true}\n')
    before = out.read_bytes()
    proc = run_generator(out)
    assert proc.returncode != 0
    assert "refused" in proc.stdout or "FAIL" in proc.stdout
    assert out.read_bytes() == before


@pytest.mark.parametrize("identical", [True, False], ids=["byte-identical", "differing"])
def test_outside_victim_symlink_refused_victim_unchanged(tmp_path, identical):
    victim = tmp_path / "victim.json"
    out = tmp_path / "plan.json"
    if identical:
        proc = run_generator(out)
        assert proc.returncode == 0
        victim.write_bytes(out.read_bytes())
        out.unlink()
    else:
        victim.write_text('{"victim": "content"}\n')
    before = victim.read_bytes()
    out.symlink_to(victim)
    proc = run_generator(out)
    assert proc.returncode != 0
    assert victim.read_bytes() == before
    assert out.is_symlink()  # symlink itself untouched, never followed


def test_parent_symlink_refused(tmp_path):
    real_dir = tmp_path / "real"
    real_dir.mkdir()
    link_dir = tmp_path / "linkdir"
    link_dir.symlink_to(real_dir)
    out = link_dir / "plan.json"
    proc = run_generator(out)
    assert proc.returncode != 0
    assert not (real_dir / "plan.json").exists()


def test_fifo_target_refused(tmp_path):
    out = tmp_path / "plan.json"
    os.mkfifo(out)
    proc = run_generator(out)
    assert proc.returncode != 0
    assert not out.is_file() or out.stat().st_size == 0


def test_directory_target_refused(tmp_path):
    out = tmp_path / "plan.json"
    out.mkdir()
    proc = run_generator(out)
    assert proc.returncode != 0
    assert out.is_dir()
    assert list(out.iterdir()) == []


def test_no_partial_residue_on_refusal(tmp_path):
    out = tmp_path / "plan.json"
    out.write_text('{"different": true}\n')
    before_entries = sorted(p.name for p in tmp_path.iterdir())
    proc = run_generator(out)
    assert proc.returncode != 0
    after_entries = sorted(p.name for p in tmp_path.iterdir())
    assert before_entries == after_entries


def test_validation_failure_writes_nothing(tmp_path):
    out = tmp_path / "plan.json"
    bad_report = tmp_path / "bad.json"
    bad_report.write_text('{"schema": "wrong"}\n')
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--iteration1-report", str(bad_report),
         "--artifact-reference", REF, "--output", str(out)],
        capture_output=True, text=True,
    )
    assert proc.returncode != 0
    assert not out.exists()


def test_deterministic_golden_bytes(tmp_path):
    out1 = tmp_path / "a.json"
    out2 = tmp_path / "b.json"
    assert run_generator(out1).returncode == 0
    assert run_generator(out2).returncode == 0
    assert out1.read_bytes() == out2.read_bytes()


def test_nonvacuity_naive_write_would_clobber(tmp_path):
    """Nonvacuity: a naive write_text overwrite WOULD clobber a differing
    victim — proving the strict containment is what refuses, not some
    incidental property of the test setup."""
    victim = tmp_path / "victim.json"
    victim.write_text('{"victim": true}\n')
    victim.write_text('{"clobbered": true}\n')  # naive overwrite succeeds
    assert json.loads(victim.read_text()) == {"clobbered": True}
    # strict path: fresh differing target is refused
    victim2 = tmp_path / "victim2.json"
    victim2.write_text('{"victim": true}\n')
    proc = run_generator(victim2)
    assert proc.returncode != 0
    assert json.loads(victim2.read_text()) == {"victim": True}


def test_no_secret_shaped_bytes_in_output(tmp_path):
    out = tmp_path / "plan.json"
    victim = tmp_path / "victim.json"
    victim.write_text(SENTINEL)
    out.symlink_to(victim)
    proc = run_generator(out)
    assert proc.returncode != 0
    assert SENTINEL not in proc.stdout
    assert SENTINEL not in proc.stderr
    assert victim.read_text() == SENTINEL


MIGRATION_GOLDEN_SHA256 = "6fa371ae63dddd830a40e751367d102df814e01ba5869b7b6a1c16fa62dc173e"


def test_migration_byte_exact_proof(tmp_path):
    """The migrated write must produce bytes identical to the pre-migration
    legacy writer output for the same input. The golden sha256 was captured
    from the legacy `Path.write_text` implementation at the pre-migration
    commit before migration; byte equality is pinned by digest."""
    import hashlib
    out = tmp_path / "plan.json"
    assert run_generator(out).returncode == 0
    assert hashlib.sha256(out.read_bytes()).hexdigest() == MIGRATION_GOLDEN_SHA256
