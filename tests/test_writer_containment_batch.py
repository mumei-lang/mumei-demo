"""Writer-containment regression tests for the adjudication/evidence-packaging
writer batch: track_a_adjudication, t7c2_blinded_packets,
package_blinded_reviewer_distribution migrated onto canonical
evidence_containment write helpers.

All fixtures in tmp_path only. Covers symlink target/parent refusal,
pre-existing differing bytes, identical regeneration, atomic temp cleanup,
traversal carriers, partial-write absence, private mode preservation, and
old-naive vs strict non-vacuity.
"""
import json
import os
import stat
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import evidence_containment as ec  # noqa: E402
import track_a_adjudication as ta  # noqa: E402
import t7c2_blinded_packets as t7  # noqa: E402
import package_blinded_reviewer_distribution as pkg  # noqa: E402

TRAVERSAL_CARRIERS = ["../escape", "a/../../escape", "/absolute/path", "c:/windows-drive", "a\\backslash", "..\\windows-traversal", "~/tilde", "./dot-prefixed", "a/./dot-component", "a//empty-component", "a/b/../non-normalized"]


# ---------------------------------------------------------------------------
# canonical atomic_replace_bytes / write-once primitives
# ---------------------------------------------------------------------------


def test_atomic_replace_refuses_symlink_target(tmp_path):
    victim = tmp_path / "victim.json"
    victim.write_bytes(b"original")
    link = tmp_path / "out.json"
    link.symlink_to(victim)
    with pytest.raises(ec.SymlinkTargetRefused, match="refusing symlink output path"):
        ec.atomic_replace_bytes(link, b"new bytes")
    assert victim.read_bytes() == b"original", "symlink victim bytes must never be touched"


def test_atomic_replace_refuses_symlink_parent(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    linkdir = tmp_path / "linkdir"
    linkdir.symlink_to(outside)
    with pytest.raises(ec.SymlinkTargetRefused, match="refusing symlink parent component"):
        ec.atomic_replace_bytes(linkdir / "out.json", b"data")
    assert not (outside / "out.json").exists(), "nothing may be written through the symlinked parent"


def test_write_once_refuses_differing_bytes(tmp_path):
    target = tmp_path / "artifact.json"
    ec.write_bytes_once_or_identical(target, b"version-1")
    with pytest.raises(ec.OverwriteConflict, match="refusing to overwrite differing existing artifact"):
        ec.write_bytes_once_or_identical(target, b"version-2-different")
    assert target.read_bytes() == b"version-1"


def test_write_once_tolerates_identical_regeneration(tmp_path):
    target = tmp_path / "artifact.json"
    assert ec.write_bytes_once_or_identical(target, b"same-bytes") == "written"
    assert ec.write_bytes_once_or_identical(target, b"same-bytes") == "identical"
    assert target.read_bytes() == b"same-bytes"


def test_atomic_replace_leaves_no_partial_on_write_failure(tmp_path, monkeypatch):
    target = tmp_path / "out.json"

    def boom(*args, **kwargs):
        raise OSError("simulated write failure")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError, match="simulated write failure"):
        ec.atomic_replace_bytes(target, b"payload")
    assert not target.exists(), "partial target must never survive a write failure"
    leftovers = [p for p in tmp_path.iterdir() if ".tmp-containment" in p.name]
    assert not leftovers, f"temp siblings must be cleaned up: {leftovers}"


def test_atomic_write_temp_cleanup_on_success(tmp_path):
    target = tmp_path / "out.json"
    ec.atomic_write_bytes(target, b"data")
    leftovers = [p for p in tmp_path.iterdir() if ".tmp-containment" in p.name]
    assert not leftovers


def test_private_mode_preserved_owner_only(tmp_path):
    target = tmp_path / "secret.json"
    ec.atomic_replace_bytes(target, b"secret", private=True)
    mode = stat.S_IMODE(target.stat().st_mode)
    assert mode == 0o600, f"private output must be owner-only, got {oct(mode)}"
    target2 = tmp_path / "secret2.json"
    ec.write_bytes_once_or_identical(target2, b"secret", private=True)
    assert stat.S_IMODE(target2.stat().st_mode) == 0o600


def test_non_private_mode_world_readable(tmp_path):
    target = tmp_path / "public.json"
    ec.atomic_replace_bytes(target, b"public")
    mode = stat.S_IMODE(target.stat().st_mode)
    assert mode == 0o644, f"non-private output should be standard 0o644, got {oct(mode)}"


def test_atomic_replace_overwrites_regenerable_output(tmp_path):
    """Regenerable semantics preserved: replace is allowed for atomic_replace
    (unlike write-once) — this is the explicit CLI overwrite behavior."""
    target = tmp_path / "report.json"
    ec.atomic_replace_bytes(target, b"v1")
    ec.atomic_replace_bytes(target, b"v2")
    assert target.read_bytes() == b"v2"


def test_write_once_concurrent_appearance_conflict(tmp_path):
    target = tmp_path / "race.json"
    target.write_bytes(b"appeared-concurrently")
    with pytest.raises(ec.OverwriteConflict):
        ec.atomic_write_bytes(target, b"too-late")


def test_old_naive_write_follows_symlink_nonvacuity(tmp_path):
    """Non-vacuity: the pre-migration naive write_bytes/os.open pattern really
    does follow a symlinked output path — the migration closes a real hole."""
    victim = tmp_path / "victim.json"
    victim.write_bytes(b"original")
    link = tmp_path / "link.json"
    link.symlink_to(victim)
    link.write_bytes(b"OVERWRITTEN")  # naive pathlib write follows the symlink
    assert victim.read_bytes() == b"OVERWRITTEN", "non-vacuity: naive write really follows symlinks"
    victim.write_bytes(b"original")
    fd = os.open(link, os.O_WRONLY | os.O_TRUNC)
    os.close(fd)
    assert victim.read_bytes() == b"", "non-vacuity: naive os.open without O_NOFOLLOW truncates the victim"


# ---------------------------------------------------------------------------
# script-level: track_a write helpers
# ---------------------------------------------------------------------------


def test_track_a_evidence_write_refuses_symlinked_packet_path(tmp_path):
    target = tmp_path / "packet.json"
    victim = tmp_path / "victim.json"
    victim.write_bytes(b"original")
    target.symlink_to(victim)
    with pytest.raises(ec.SymlinkTargetRefused):
        ta.write_evidence_json(target, {"a": 1})
    assert victim.read_bytes() == b"original"


def test_track_a_private_evidence_owner_only(tmp_path):
    target = tmp_path / "answer-key.json"
    ta.write_private_evidence_json(target, {"secret": True})
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    # canonical byte shape unchanged
    assert target.read_bytes() == ta.canonical_bytes({"secret": True})


def test_track_a_private_evidence_write_once(tmp_path):
    target = tmp_path / "answer-key.json"
    ta.write_private_evidence_json(target, {"v": 1})
    ta.write_private_evidence_json(target, {"v": 1})  # identical regeneration tolerated
    with pytest.raises(ec.OverwriteConflict):
        ta.write_private_evidence_json(target, {"v": 2})


def test_track_a_user_output_atomic_replace_private(tmp_path):
    target = tmp_path / "score.json"
    ta.write_private_json(target, {"v": 1})
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    ta.write_private_json(target, {"v": 2})  # regenerable overwrite preserved
    assert json.loads(target.read_bytes()) == {"v": 2}


def test_track_a_user_output_symlink_refused(tmp_path):
    victim = tmp_path / "victim.json"
    victim.write_bytes(b"original")
    link = tmp_path / "score.json"
    link.symlink_to(victim)
    with pytest.raises(ec.SymlinkTargetRefused):
        ta.write_private_json(link, {"v": 1})
    assert victim.read_bytes() == b"original"


# ---------------------------------------------------------------------------
# script-level: t7c2 write helpers
# ---------------------------------------------------------------------------


def test_t7c2_evidence_write_atomic_and_symlink_refused(tmp_path):
    target = tmp_path / "pkt-x.json"
    t7._write_evidence_bytes(target, b'{"pkt": 1}')
    assert target.read_bytes() == b'{"pkt": 1}'
    assert not [p for p in tmp_path.iterdir() if ".tmp-containment" in p.name]
    victim = tmp_path / "victim.json"
    victim.write_bytes(b"original")
    link = tmp_path / "linked-pkt.json"
    link.symlink_to(victim)
    with pytest.raises(ec.SymlinkTargetRefused):
        t7._write_evidence_bytes(link, b"evil")
    assert victim.read_bytes() == b"original"


def test_t7c2_private_bytes_owner_only(tmp_path):
    target = tmp_path / "answer-key.json"
    t7._write_private_evidence_bytes(target, b'{"key": true}')
    assert stat.S_IMODE(target.stat().st_mode) == 0o600


def test_t7c2_bundle_rerun_regenerates_atomically(tmp_path):
    """The intentional same-dir regeneration workflow still works — canonical
    atomic replace, not silent partial overwrite."""
    out_dir = tmp_path / "blinded"
    key_path = tmp_path / "private" / "key.json"
    key_path.parent.mkdir(parents=True)
    t7.write_blinded_bundle(out_dir, answer_key_path=key_path, rehearsal_only=True)
    first = (out_dir / "packets_manifest.json").read_bytes()
    t7.write_blinded_bundle(out_dir, answer_key_path=key_path, rehearsal_only=True)
    second = (out_dir / "packets_manifest.json").read_bytes()
    assert first == second, "identical regeneration must be byte-stable"


# ---------------------------------------------------------------------------
# script-level: packager
# ---------------------------------------------------------------------------


def test_packager_inventory_private_mode_and_symlink_refusal(tmp_path):
    target = tmp_path / "inventory.json"
    pkg.write_owner_only_bytes(target, b'{"inv": 1}')
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    victim = tmp_path / "victim.json"
    victim.write_bytes(b"original")
    link = tmp_path / "inv-link.json"
    link.symlink_to(victim)
    with pytest.raises(ec.SymlinkTargetRefused):
        pkg.write_owner_only_bytes(link, b"evil")
    assert victim.read_bytes() == b"original"


def test_packager_deterministic_zip_byte_stable(tmp_path):
    from scripts.package_blinded_reviewer_distribution import ArtifactBytes
    arts = (
        ArtifactBytes(path=Path("x"), arcname="b/pkt-2.json", data=b'{"b":2}', role="packet"),
        ArtifactBytes(path=Path("y"), arcname="a/pkt-1.json", data=b'{"a":1}', role="packet"),
    )
    z1 = tmp_path / "z1.zip"
    z2 = tmp_path / "z2.zip"
    pkg.write_deterministic_zip(arts, z1)
    pkg.write_deterministic_zip(arts, z2)
    assert z1.read_bytes() == z2.read_bytes(), "deterministic zip must be byte-stable"
    with zipfile.ZipFile(z1) as zf:
        assert sorted(zf.namelist()) == ["a/pkt-1.json", "b/pkt-2.json"]


def test_packager_zip_symlink_target_refused(tmp_path):
    from scripts.package_blinded_reviewer_distribution import ArtifactBytes
    victim = tmp_path / "victim.zip"
    victim.write_bytes(b"original")
    link = tmp_path / "dist.zip"
    link.symlink_to(victim)
    arts = (ArtifactBytes(path=Path("x"), arcname="a.json", data=b"{}", role="packet"),)
    with pytest.raises(ec.SymlinkTargetRefused):
        pkg.write_deterministic_zip(arts, link)
    assert victim.read_bytes() == b"original", "zip victim must never be written through symlink"


@pytest.mark.parametrize("carrier", TRAVERSAL_CARRIERS)
def test_strict_relpath_carriers_rejected(carrier):
    assert ec.strict_relpath(carrier) is None


def test_strict_relpath_accepts_clean():
    assert ec.strict_relpath("packets/pkt-abc.json") is not None


def test_canonical_wiring():
    root = Path(__file__).resolve().parents[1]
    for script in ("track_a_adjudication.py", "t7c2_blinded_packets.py", "package_blinded_reviewer_distribution.py"):
        source = (root / "scripts" / script).read_text()
        assert "evidence_containment" in source, script
        assert "atomic_replace_bytes" in source, script
    # naive direct-write patterns retired from evidence write paths
    ta_src = (root / "scripts" / "track_a_adjudication.py").read_text()
    assert "write_bytes_once_or_identical" in ta_src
    t7_src = (root / "scripts" / "t7c2_blinded_packets.py").read_text()
    assert "(packets_dir / f\"{pkt['packet_id']}.json\").write_bytes" not in t7_src
