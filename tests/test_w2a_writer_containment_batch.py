"""W2a writer containment regression tests — freeze-input assembly scripts.

The five ``assemble_iteration2_round{3..7}_freeze_input.py`` scripts write
regenerable assembly/diagnostic output at fixed ``/tmp`` paths. The migration
to ``evidence_containment.atomic_replace_bytes`` must preserve byte-exact
output for the same checkout/inputs while closing pre-planted symlink and
non-regular target/parent carriers. An active same-directory racing attacker
is out of scope by design. Because the scripts write to fixed /tmp paths,
tests serialize through careful backup/restore of any pre-existing output.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = {
    n: REPO / "scripts" / f"assemble_iteration2_round{n}_freeze_input.py" for n in (3, 4, 5, 6, 7)
}
OUTS = {
    n: Path(f"/tmp/it2-r{n}-freeze-input/baseline_report_round{n}.json") for n in (3, 4, 5, 6, 7)
}


@pytest.fixture()
def preserved_out():
    """Backup/restore the fixed /tmp output tree around each test so the
    shared path never leaks contamination state across tests."""
    backups = {}
    for n, out in OUTS.items():
        if out.is_symlink() or out.exists():
            backups[n] = out.read_bytes() if out.is_file() and not out.is_symlink() else None
    yield
    for n, out in OUTS.items():
        try:
            if out.is_symlink() or out.exists():
                out.unlink()
        except OSError:
            pass
        if n in backups and backups[n] is not None:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(backups[n])


def run_script(n):
    return subprocess.run(
        [sys.executable, str(SCRIPTS[n])], cwd=REPO, capture_output=True, text=True, timeout=120
    )


def plant_parent(n):
    out = OUTS[n]
    shutil.rmtree(out.parent, ignore_errors=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    return out


def remove_out(n):
    out = OUTS[n]
    if out.is_symlink() or out.exists():
        out.unlink()


# --- byte-exact valid regeneration (round6/7 zero-problem assemblies) --------

@pytest.mark.parametrize("n", [6, 7])
def test_same_checkout_zero_problem_output_byte_exact(n, preserved_out):
    remove_out(n)
    first = run_script(n)
    assert first.returncode == 0, first.stderr[-300:]
    first_bytes = OUTS[n].read_bytes()
    doc = json.loads(first_bytes)
    assert doc["problems"] == []
    second = run_script(n)
    assert second.returncode == 0
    assert OUTS[n].read_bytes() == first_bytes


def test_round6_legacy_vs_contained_byte_exact(preserved_out):
    """Migration byte-exactness proof: the pre-migration legacy write_text
    mechanism and the containment helper produce byte-identical output for
    the same checkout and inputs."""
    legacy = subprocess.check_output(
        ["git", "show", "origin/main:scripts/assemble_iteration2_round6_freeze_input.py"], cwd=REPO
    )
    legacy_script = REPO / "scripts" / "_w2a_legacy_tmp.py"
    legacy_script.write_bytes(legacy)
    try:
        remove_out(6)
        result_legacy = subprocess.run(
            [sys.executable, str(legacy_script)], cwd=REPO, capture_output=True, text=True, timeout=120
        )
        assert result_legacy.returncode == 0, result_legacy.stderr[-300:]
        legacy_bytes = OUTS[6].read_bytes()
    finally:
        legacy_script.unlink()
    remove_out(6)
    result_new = run_script(6)
    assert result_new.returncode == 0
    assert OUTS[6].read_bytes() == legacy_bytes


# --- failure rewrite semantics (round3/4/5 corpus divergence) ----------------

@pytest.mark.parametrize("n", [3, 4, 5])
def test_failure_diagnostic_output_rewrite_preserved(n, preserved_out):
    """The corpus-divergence failure artifact must still be written
    atomically over any prior output — write-once would be a semantic
    regression for this surface."""
    out = plant_parent(n)
    remove_out(n)
    stale = b'{"stale": true}\n'
    out.write_bytes(stale)
    result = run_script(n)
    assert result.returncode != 0
    assert out.read_bytes() != stale
    doc = json.loads(out.read_bytes())
    assert any("corpus row count" in p for p in doc["problems"])
    assert doc["measurement_integrity"] == "fail"


# --- containment closure tests -----------------------------------------------

@pytest.mark.parametrize("n", [6, 7])
def test_byte_identical_outside_victim_symlink_refused(n, preserved_out, tmp_path):
    """A pre-planted symlink at the fixed output path must never be followed —
    even when the victim bytes happen to be identical to a fresh output."""
    out = plant_parent(n)
    remove_out(n)
    victim = tmp_path / "victim.json"
    result_clean = run_script(n)
    assert result_clean.returncode == 0
    victim.write_bytes(OUTS[n].read_bytes())
    remove_out(n)
    os.symlink(victim, out)
    victim_before = victim.read_bytes()
    result = run_script(n)
    assert result.returncode != 0
    assert out.is_symlink(), "symlink must remain in place — never replaced or followed"
    assert victim.read_bytes() == victim_before
    assert "symlink" in result.stderr or "Symlink" in result.stderr


@pytest.mark.parametrize("n", [6, 7])
def test_differing_outside_victim_symlink_refused(n, preserved_out, tmp_path):
    out = plant_parent(n)
    remove_out(n)
    victim = tmp_path / "victim.json"
    victim.write_bytes(b'{"important": "victim bytes"}\n')
    os.symlink(victim, out)
    result = run_script(n)
    assert result.returncode != 0
    assert victim.read_bytes() == b'{"important": "victim bytes"}\n'
    assert out.is_symlink()


def test_naive_write_text_would_follow_symlink_nonvacuity(tmp_path):
    """Nonvacuity: legacy naive write_text really does follow the symlink and
    truncate the victim — the strict helper's refusal is a behavior change,
    not a no-op."""
    victim = tmp_path / "victim.json"
    victim.write_bytes(b"precious\n")
    link = tmp_path / "out.json"
    os.symlink(victim, link)
    link.write_text("overwrite")
    assert victim.read_bytes() == b"overwrite"
    import sys as _sys
    _sys.path.insert(0, str(REPO / "scripts"))
    import evidence_containment as ec

    victim2 = tmp_path / "victim2.json"
    victim2.write_bytes(b"precious\n")
    link2 = tmp_path / "out2.json"
    os.symlink(victim2, link2)
    with pytest.raises(ec.SymlinkTargetRefused):
        ec.atomic_replace_bytes(link2, b"overwrite")
    assert victim2.read_bytes() == b"precious\n"


@pytest.mark.parametrize("n", [6, 7])
def test_symlinked_parent_refused(n, preserved_out, tmp_path):
    out = OUTS[n]
    shutil.rmtree(out.parent, ignore_errors=True)
    real = tmp_path / "real-parent"
    real.mkdir()
    os.symlink(real, out.parent)
    victim = real / out.name
    victim.write_bytes(b"untouched\n")
    result = run_script(n)
    assert result.returncode != 0
    assert victim.read_bytes() == b"untouched\n"
    assert out.parent.is_symlink()
    # cleanup so later tests see a regular parent
    out.parent.unlink()


@pytest.mark.parametrize("n", [6, 7])
def test_fifo_target_refused_without_hang(n, preserved_out):
    out = plant_parent(n)
    remove_out(n)
    os.mkfifo(out)
    result = run_script(n)
    assert result.returncode != 0
    assert not out.is_file()


@pytest.mark.parametrize("n", [6, 7])
def test_directory_target_refused(n, preserved_out):
    out = plant_parent(n)
    remove_out(n)
    out.mkdir()
    result = run_script(n)
    assert result.returncode != 0
    assert out.is_dir()
    out.rmdir()


@pytest.mark.parametrize("n", [6, 7])
def test_no_partial_target_after_write(n, preserved_out):
    """The atomic-replace contract: after a successful run the output is a
    complete regular file and no temporary sibling residue exists."""
    out = plant_parent(n)
    remove_out(n)
    result = run_script(n)
    assert result.returncode == 0
    assert out.is_file() and not out.is_symlink()
    residue = [p for p in out.parent.iterdir() if ".tmp-containment" in p.name]
    assert residue == []
    json.loads(out.read_bytes())  # complete parseable JSON


def test_replacement_over_regular_file_is_semantic_contract(preserved_out):
    """W2a semantics: replacement of a pre-existing regular file is the
    intended contract (never write-once) — a stale regular file is replaced."""
    out = plant_parent(6)
    remove_out(6)
    out.write_bytes(b'{"stale": 1}\n')
    result = run_script(6)
    assert result.returncode == 0
    assert out.read_bytes() != b'{"stale": 1}\n'


def test_no_secret_values_in_failure_output(preserved_out, tmp_path):
    """Refusal output must never embed secret-shaped victim content."""
    out = plant_parent(6)
    remove_out(6)
    victim = tmp_path / "victim.json"
    victim.write_bytes(b"SECRET_VALUE_NEVER_PRINTED_0123456789\n")
    os.symlink(victim, out)
    result = run_script(6)
    assert "SECRET_VALUE_NEVER_PRINTED_0123456789" not in result.stdout
    assert "SECRET_VALUE_NEVER_PRINTED_0123456789" not in result.stderr
    remove_out(6)


def test_round3_legacy_vs_contained_failure_byte_exact(preserved_out):
    """Failure-path byte-exactness: the round-3 corpus-divergence diagnostic
    output is byte-identical across the migration for the same checkout."""
    legacy = subprocess.check_output(
        ["git", "show", "origin/main:scripts/assemble_iteration2_round3_freeze_input.py"], cwd=REPO
    )
    legacy_script = REPO / "scripts" / "_w2a_legacy_tmp.py"
    legacy_script.write_bytes(legacy)
    try:
        remove_out(3)
        result_legacy = subprocess.run(
            [sys.executable, str(legacy_script)], cwd=REPO, capture_output=True, text=True, timeout=120
        )
        assert result_legacy.returncode != 0
        legacy_bytes = OUTS[3].read_bytes()
    finally:
        legacy_script.unlink()
    remove_out(3)
    result_new = run_script(3)
    assert result_new.returncode != 0
    assert OUTS[3].read_bytes() == legacy_bytes
