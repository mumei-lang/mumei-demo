"""W1 writer-containment regression tests: generate_decision_packets,
integrate_decision_packet_edges, build_migration_trust_report,
build_starlette_positive_control_report, extract_adjudication_worksheet
migrated onto canonical evidence_containment write helpers.

Write-surface classification (per-script table in the PR body):
- decision packets / pack.json: intentional regenerable output (atomic_replace_bytes)
- migration trust report / adjudication worksheet: user-supplied output path
  semantics with pre-planted symlink/nonregular closure (atomic_replace_bytes)
- starlette positive-control report: immutable evidence (write_bytes_once_or_identical)

All fixtures in tmp_path only. Active same-directory racing attackers are out
of scope for every surface (output roots are private controlled directories);
pre-planted symlinks and non-regular artifacts are always closed.
"""
from __future__ import annotations

import json
import os
import shutil
import stat
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import evidence_containment as ec  # noqa: E402
import generate_decision_packets as gdp  # noqa: E402
import integrate_decision_packet_edges as ide  # noqa: E402
import build_migration_trust_report as mtr  # noqa: E402
import build_starlette_positive_control_report as spc  # noqa: E402
from migration_decision_fixtures import restore_open_rows  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
SCENARIOS = REPO / "scenarios"


@pytest.fixture()
def mirror_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Mirror the scenario lanes into tmp_path and point the module-level
    REPO_ROOT at the mirror. Reopen one consumed row in the test copy so
    packet writes remain exercised after the last live packet was retired."""
    dest = tmp_path / "repo"
    for lane in gdp.LANES:
        shutil.copytree(SCENARIOS / lane, dest / "scenarios" / lane)
    monkeypatch.setattr(gdp, "REPO_ROOT", dest)
    restore_open_rows(dest / "scenarios" / "real_migration_ymd2ord", ("R10",))
    gdp.write_all(dest)
    return dest


# ---------------------------------------------------------------------------
# generate_decision_packets — intentional regenerable output
# ---------------------------------------------------------------------------


def test_packets_write_all_byte_exact_vs_open_fixture(mirror_repo: Path) -> None:
    repo = mirror_repo
    before = {p: p.read_bytes() for p in (repo / "scenarios").rglob("decision_packets/*") if p.is_file()}
    assert before, "the open fixture must generate packet bytes"
    for path in before:
        path.unlink()
    written = gdp.write_all(repo)
    assert written, "non-vacuity: packets must actually be written"
    assert {path: path.read_bytes() for path in written} == before


def test_packets_write_all_idempotent(mirror_repo: Path) -> None:
    repo = mirror_repo
    gdp.write_all(repo)
    before = {p: p.read_bytes() for p in (repo / "scenarios").rglob("*.json")}
    written = gdp.write_all(repo)
    assert written
    for path, data in before.items():
        assert path.read_bytes() == data


def test_packets_write_all_replaces_differing_regenerable_bytes(mirror_repo: Path) -> None:
    """Regenerable semantics: a stale/differing committed packet is replaced,
    unlike immutable evidence — the non-vacuity contrast of this batch."""
    repo = mirror_repo
    victim = next((repo / "scenarios").rglob("decision_packets/*.json"))
    expected = victim.read_bytes()
    victim.write_bytes(b"stale-bytes")
    gdp.write_all(repo)
    assert victim.read_bytes() != b"stale-bytes"
    assert victim.read_bytes() == expected


def test_packets_write_all_refuses_symlinked_target(mirror_repo: Path, tmp_path: Path) -> None:
    repo = mirror_repo
    victim_outside = tmp_path / "victim.json"
    victim_outside.write_bytes(b"victim-bytes")
    target = next((repo / "scenarios").rglob("decision_packets/*.json"))
    real_bytes = target.read_bytes()
    target.unlink()
    target.symlink_to(victim_outside)
    with pytest.raises(ec.SymlinkTargetRefused):
        gdp.write_all(repo)
    assert victim_outside.read_bytes() == b"victim-bytes", "symlink victim bytes must never be touched"


def test_packets_write_all_refuses_symlinked_parent(mirror_repo: Path, tmp_path: Path) -> None:
    repo = mirror_repo
    outside = tmp_path / "outside"
    outside.mkdir()
    packet_dir = next((repo / "scenarios").rglob("decision_packets/*.json")).parent
    real_dir = tmp_path / "real_packets"
    shutil.move(str(packet_dir), str(real_dir))
    packet_dir.symlink_to(outside)
    with pytest.raises(ec.SymlinkTargetRefused):
        gdp.write_all(repo)
    assert not list(outside.iterdir()), "nothing may be written through the symlinked parent"


def test_packets_write_all_refuses_fifo_target(mirror_repo: Path) -> None:
    repo = mirror_repo
    target = next((repo / "scenarios").rglob("decision_packets/*.json"))
    target.unlink()
    os.mkfifo(target)
    with pytest.raises(ec.OverwriteConflict):
        gdp.write_all(repo)
    assert stat.S_ISFIFO(os.lstat(target).st_mode), "the FIFO itself must never be replaced or written"


# ---------------------------------------------------------------------------
# integrate_decision_packet_edges — intentional regenerable output
# ---------------------------------------------------------------------------


def mirror_lane_edges(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict:
    lanes = {}
    for key, lane_dir in ide.LANES.items():
        dest = tmp_path / "scenarios" / lane_dir.name
        shutil.copytree(lane_dir, dest)
        lanes[key] = dest
    monkeypatch.setattr(ide, "LANES", lanes)
    return lanes


def test_edges_regeneration_byte_exact(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    monkeypatch.setattr(sys, "argv", ["integrate_decision_packet_edges.py"])
    lanes = mirror_lane_edges(tmp_path, monkeypatch)
    before = {key: (d / "evidence" / "pack.json").read_bytes() for key, d in lanes.items()}
    assert ide.main() == 0
    capsys.readouterr()
    for key, data in before.items():
        assert (lanes[key] / "evidence" / "pack.json").read_bytes() == data, "in-place regeneration must be byte-exact"


def test_edges_stale_pack_is_replaced_atomically(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    monkeypatch.setattr(sys, "argv", ["integrate_decision_packet_edges.py"])
    lanes = mirror_lane_edges(tmp_path, monkeypatch)
    key = sorted(lanes)[0]
    pack = lanes[key] / "evidence" / "pack.json"
    original = pack.read_bytes()
    pack.write_bytes(original + b"\n")  # valid JSON, byte-drifted surface
    assert pack.read_bytes() != original
    ide.main()
    capsys.readouterr()
    assert pack.read_bytes() == original


def test_edges_refuses_symlinked_pack(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    monkeypatch.setattr(sys, "argv", ["integrate_decision_packet_edges.py"])
    lanes = mirror_lane_edges(tmp_path, monkeypatch)
    key = sorted(lanes)[0]
    pack = lanes[key] / "evidence" / "pack.json"
    victim = tmp_path / "victim-pack.json"
    victim.write_bytes(pack.read_bytes() + b"\n")  # parseable but byte-drifted
    victim_bytes = victim.read_bytes()
    pack.unlink()
    pack.symlink_to(victim)
    rc = ide.main()
    out = capsys.readouterr().out
    assert rc != 0, "a symlinked pack must fail closed, never write"
    assert "symlink" in out
    assert victim.read_bytes() == victim_bytes, "symlink victim bytes must never be touched"
    assert pack.is_symlink(), "refusal never replaces the symlink itself"


# ---------------------------------------------------------------------------
# build_migration_trust_report — user-supplied output path semantics
# ---------------------------------------------------------------------------


def mirror_trust_lane(tmp_path: Path) -> Path:
    dest = tmp_path / "scenarios"
    shutil.copytree(SCENARIOS / "real_migration_easter3", dest / "real_migration_easter3")
    return dest


def build_trust_report_text(root: Path) -> bytes:
    report = mtr.build_report(root, ["real_migration_easter3"])
    return (json.dumps(report, indent=2) + "\n").encode("utf-8")


def test_trust_report_output_byte_exact(tmp_path: Path) -> None:
    root = mirror_trust_lane(tmp_path)
    expected = build_trust_report_text(root)
    out = tmp_path / "trust.json"
    rc = mtr.main(["--root", str(root), "--lane", "real_migration_easter3", "--output", str(out)])
    assert rc in (0, 1)
    assert out.read_bytes() == expected


def test_trust_report_output_replacement_is_intentional(tmp_path: Path) -> None:
    root = mirror_trust_lane(tmp_path)
    out = tmp_path / "trust.json"
    out.write_bytes(b"previous-run-bytes")
    mtr.main(["--root", str(root), "--lane", "real_migration_easter3", "--output", str(out)])
    assert out.read_bytes() == build_trust_report_text(root), "user-supplied output replacement is the intentional CLI contract"


def test_trust_report_refuses_symlinked_output(tmp_path: Path) -> None:
    root = mirror_trust_lane(tmp_path)
    victim = tmp_path / "victim.json"
    victim.write_bytes(b"victim-bytes")
    out = tmp_path / "trust.json"
    out.symlink_to(victim)
    with pytest.raises(ec.SymlinkTargetRefused):
        mtr.main(["--root", str(root), "--lane", "real_migration_easter3", "--output", str(out)])
    assert victim.read_bytes() == b"victim-bytes"


def test_trust_report_refuses_directory_output(tmp_path: Path) -> None:
    root = mirror_trust_lane(tmp_path)
    out = tmp_path / "trust-dir"
    out.mkdir()
    with pytest.raises(ec.OverwriteConflict):
        mtr.main(["--root", str(root), "--lane", "real_migration_easter3", "--output", str(out)])
    assert out.is_dir(), "the directory itself must never be replaced"


# ---------------------------------------------------------------------------
# build_starlette_positive_control_report — immutable evidence write-once
# ---------------------------------------------------------------------------


def install_starlette_fixture_repo(tmp_path: Path) -> Path:
    import test_starlette_positive_control_report as fixture_mod
    repo, _artifact = fixture_mod.install_fixture_repo(tmp_path)
    return repo


def run_starlette_main(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        sys,
        "argv",
        ["build_starlette_positive_control_report.py", "--repo-root", str(repo)],
    )
    assert spc.main() == 0


def test_starlette_report_write_once_then_identical_tolerated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = install_starlette_fixture_repo(tmp_path)
    run_starlette_main(repo, monkeypatch)
    report = repo / spc.REPORT_PATH
    first = report.read_bytes()
    assert first
    run_starlette_main(repo, monkeypatch)
    assert report.read_bytes() == first, "identical deterministic regeneration is tolerated byte-exact"


def test_starlette_report_refuses_differing_bytes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = install_starlette_fixture_repo(tmp_path)
    report = repo / spc.REPORT_PATH
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_bytes(b"differing-pre-existing-evidence")
    with pytest.raises(ec.OverwriteConflict):
        run_starlette_main(repo, monkeypatch)
    assert report.read_bytes() == b"differing-pre-existing-evidence", "differing evidence bytes are never clobbered"


def test_starlette_report_refuses_symlinked_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = install_starlette_fixture_repo(tmp_path)
    victim = tmp_path / "victim.md"
    victim.write_bytes(b"victim-evidence-bytes")
    report = repo / spc.REPORT_PATH
    report.parent.mkdir(parents=True, exist_ok=True)
    report.symlink_to(victim)
    with pytest.raises(ec.SymlinkTargetRefused):
        run_starlette_main(repo, monkeypatch)
    assert victim.read_bytes() == b"victim-evidence-bytes"


# ---------------------------------------------------------------------------
# extract_adjudication_worksheet — user-supplied output path semantics
# ---------------------------------------------------------------------------


def worksheet_specimen_root(tmp_path: Path) -> Path:
    import test_run_specimen_audits as rsa_tests
    specimens = tmp_path / "specimens"
    d = rsa_tests._mini_specimen(specimens)
    audit_dir = d / "audit"
    audit_dir.mkdir()
    coverage = {
        "specimen": "py-01-x", "language": "python",
        "meta": {"generated_at": "2026-11-25T00:00:00Z",
                 "mumei_agent_commit": "569f478fe5b35f", "mumei_commit": "a0fc10fdefb3"},
        "findings": [{"file": "app.py", "kind": "verification_violations", "text": "t",
                      "status": "unreviewed"}],
        "fixed": {"findings": []},
        "reviews_used": [],
    }
    (audit_dir / "coverage.json").write_text(json.dumps(coverage))
    return specimens


def run_worksheet_main(specimens: Path, output: Path | None = None) -> int:
    import extract_adjudication_worksheet as eaw
    argv = ["--specimens-root", str(specimens)]
    if output is not None:
        argv += ["--output", str(output)]
    return eaw.main(argv)


def test_worksheet_writes_and_replaces_intentionally(tmp_path: Path) -> None:
    specimens = worksheet_specimen_root(tmp_path)
    out = tmp_path / "worksheet.md"
    assert run_worksheet_main(specimens, out) == 0
    first = out.read_bytes()
    assert first
    assert run_worksheet_main(specimens, out) == 0
    assert out.read_bytes() == first, "byte-exact deterministic regeneration over the same inputs"


def test_worksheet_refuses_symlinked_output(tmp_path: Path) -> None:
    specimens = worksheet_specimen_root(tmp_path)
    victim = tmp_path / "victim.md"
    victim.write_bytes(b"victim-worksheet-bytes")
    out = tmp_path / "worksheet.md"
    out.symlink_to(victim)
    with pytest.raises(ec.SymlinkTargetRefused):
        run_worksheet_main(specimens, out)
    assert victim.read_bytes() == b"victim-worksheet-bytes"


def test_worksheet_output_path_is_lexical_not_resolved(tmp_path: Path) -> None:
    """A symlinked output path must be refused as itself — never resolved away."""
    specimens = worksheet_specimen_root(tmp_path)
    victim = tmp_path / "victim.md"
    victim.write_bytes(b"victim")
    link = tmp_path / "aliased.md"
    link.symlink_to(victim)
    with pytest.raises(ec.SymlinkTargetRefused):
        run_worksheet_main(specimens, link)


# ---------------------------------------------------------------------------
# non-vacuity: naive write follows symlinks, strict write refuses (juxtaposed)
# ---------------------------------------------------------------------------


def test_nonvacuity_naive_write_text_follows_symlink_but_strict_refuses(tmp_path: Path) -> None:
    victim = tmp_path / "victim.txt"
    victim.write_bytes(b"precious")
    link = tmp_path / "out.txt"
    link.symlink_to(victim)
    # the old naive surface rewrites the victim through the symlink
    link.write_text("naive-clobber", encoding="utf-8")
    assert victim.read_bytes() == b"naive-clobber", "sanity: naive writes really do follow symlinks"
    victim.write_bytes(b"precious")
    with pytest.raises(ec.SymlinkTargetRefused):
        ec.atomic_replace_bytes(link, b"strict-bytes")
    assert victim.read_bytes() == b"precious"


def test_nonvacuity_naive_overwrite_succeeds_where_write_once_refuses(tmp_path: Path) -> None:
    target = tmp_path / "artifact.json"
    target.write_bytes(b"version-1")
    target.write_bytes(b"version-2")  # naive clobber succeeds silently
    assert target.read_bytes() == b"version-2"
    with pytest.raises(ec.OverwriteConflict):
        ec.write_bytes_once_or_identical(target, b"version-3")
    assert target.read_bytes() == b"version-2"


def test_atomic_replace_leaves_no_partial_target(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "out.json"

    def boom(*args, **kwargs):
        raise OSError("simulated rename failure")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError, match="simulated rename failure"):
        ec.atomic_replace_bytes(target, b"payload")
    assert not target.exists(), "a partial target must never survive a failed replace"


def test_private_mode_is_owner_only(tmp_path: Path) -> None:
    target = tmp_path / "secret-keying-material.json"
    ec.atomic_replace_bytes(target, b"private", private=True)
    mode = stat.S_IMODE(os.lstat(target).st_mode)
    assert mode == 0o600, f"private output must stay owner-only, got {oct(mode)}"


def test_write_once_private_mode_owner_only(tmp_path: Path) -> None:
    target = tmp_path / "private-evidence.json"
    ec.write_bytes_once_or_identical(target, b"private-evidence", private=True)
    assert stat.S_IMODE(os.lstat(target).st_mode) == 0o600


# ---------------------------------------------------------------------------
# integrate_decision_packet_edges — closure-before-comparison regressions
# ---------------------------------------------------------------------------


def test_edges_byte_identical_outside_victim_symlink_never_passes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    """Non-vacuous repro of the independent-review bypass: victim bytes exactly
    equal to the regenerated ideal must not turn a symlinked pack into a pass."""
    monkeypatch.setattr(sys, "argv", ["integrate_decision_packet_edges.py"])
    lanes = mirror_lane_edges(tmp_path, monkeypatch)
    key = sorted(lanes)[0]
    pack = lanes[key] / "evidence" / "pack.json"
    ideal = pack.read_bytes()
    victim = tmp_path / "outside-victim.json"
    victim.write_bytes(ideal)  # byte-identical outside victim
    pack.unlink()
    pack.symlink_to(victim)

    rc = ide.main()
    out = capsys.readouterr().out
    assert rc != 0, "a byte-identical symlink victim must never produce a passing integration"
    assert "symlink" in out
    assert victim.read_bytes() == ideal, "victim bytes are never touched"
    assert pack.is_symlink(), "the refusal never writes through or replaces the symlink itself"

    # operator remediation path: remove the symlink and restore the committed
    # pack bytes (e.g. git checkout), then re-running passes and the passing
    # state contains no symlink anywhere
    pack.unlink()
    pack.write_bytes(ideal)
    rc2 = ide.main()
    capsys.readouterr()
    assert rc2 == 0
    assert not pack.is_symlink(), "the passing state must not retain any symlink"
    assert pack.is_file() and pack.read_bytes() == ideal
    for lane_dir in lanes.values():
        assert not (lane_dir / "evidence" / "pack.json").is_symlink()


def test_edges_check_mode_also_fails_on_symlinked_pack(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    monkeypatch.setattr(sys, "argv", ["integrate_decision_packet_edges.py", "--check"])
    lanes = mirror_lane_edges(tmp_path, monkeypatch)
    key = sorted(lanes)[0]
    pack = lanes[key] / "evidence" / "pack.json"
    victim = tmp_path / "outside-victim.json"
    victim.write_bytes(pack.read_bytes())
    pack.unlink()
    pack.symlink_to(victim)
    rc = ide.main()
    capsys.readouterr()
    assert rc != 0


def test_edges_refuses_symlinked_parent_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    monkeypatch.setattr(sys, "argv", ["integrate_decision_packet_edges.py"])
    lanes = mirror_lane_edges(tmp_path, monkeypatch)
    key = sorted(lanes)[0]
    evidence = lanes[key] / "evidence"
    outside = tmp_path / "outside-evidence"
    shutil.move(str(evidence), str(outside))
    evidence.symlink_to(outside)
    rc = ide.main()
    out = capsys.readouterr().out
    assert rc != 0
    assert "parent component is a symlink" in out


def test_edges_refuses_nonregular_pack_target(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    monkeypatch.setattr(sys, "argv", ["integrate_decision_packet_edges.py"])
    lanes = mirror_lane_edges(tmp_path, monkeypatch)
    key = sorted(lanes)[0]
    pack = lanes[key] / "evidence" / "pack.json"
    pack.unlink()
    os.mkfifo(pack)
    rc = ide.main()
    out = capsys.readouterr().out
    assert rc != 0
    assert "not a regular file" in out
    assert stat.S_ISFIFO(os.lstat(pack).st_mode), "the FIFO is never replaced or written"


def test_edges_byte_identical_regular_file_is_intentional_noop(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    """Clean regular byte-identical pack: no write needed, no problem — the
    documented no-op semantics, and the file stays the same regular inode."""
    monkeypatch.setattr(sys, "argv", ["integrate_decision_packet_edges.py"])
    lanes = mirror_lane_edges(tmp_path, monkeypatch)
    key = sorted(lanes)[0]
    pack = lanes[key] / "evidence" / "pack.json"
    before_stat = os.lstat(pack)
    rc = ide.main()
    capsys.readouterr()
    assert rc == 0
    after_stat = os.lstat(pack)
    assert before_stat.st_ino == after_stat.st_ino, "byte-identical regular file must be a no-op, not a rewrite"
