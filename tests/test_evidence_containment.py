"""Tests for the canonical evidence containment helpers (migration slice).

The matrix is adversarial by design: traversal carriers, symlink games,
overwrite attempts, pre-existing temp artifacts and partial-write detection
must all fail closed, while valid regeneration stays byte-identical.
"""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import evidence_containment as ec  # noqa: E402

# ---------------------------------------------------------------------------
# strict_relpath
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "value",
    [
        "a/b.json",
        "a",
        "a-b_c/d e/f.json",
        "x" * 300,
        "a/1/2/3/deep.json",
    ],
)
def test_strict_relpath_accepts_confined(value):
    assert ec.strict_relpath(value) == value


@pytest.mark.parametrize(
    "value",
    [
        "",  # empty
        "/abs/path",  # absolute
        "~/home",  # tilde
        "c:/drive",  # drive prefix
        "a/../b",  # parent traversal
        "..",  # bare parent
        "../evil",  # leading traversal
        "a/./b",  # dot component
        "./a",  # leading dot
        "a//b",  # empty component
        "a/b/",  # trailing slash empty component
        "a\\b",  # backslash carrier
        "a\x00b",  # NUL byte
        "a/b/../c",  # interior traversal
        ".",
        "a/.",
        "..\\win32",  # windows-style traversal
        "scenarios/../../evil",  # prefix-shaped traversal
    ],
)
def test_strict_relpath_rejects_unsafe(value):
    assert ec.strict_relpath(value) is None


@pytest.mark.parametrize("value", [None, 123, b"a/b", ["a"]])
def test_strict_relpath_rejects_non_string(value):
    assert ec.strict_relpath(value) is None


def test_strict_relpath_prefixed_enforces_allowlist():
    assert ec.strict_relpath_prefixed("scenarios/x/y.json", ("scenarios/", "scripts/")) == "scenarios/x/y.json"
    assert ec.strict_relpath_prefixed("scripts/z.py", ("scenarios/", "scripts/")) == "scripts/z.py"
    assert ec.strict_relpath_prefixed("evil/x", ("scenarios/", "scripts/")) is None
    # prefix confusion: 'scenarios-evil' must not match the 'scenarios/' prefix
    assert ec.strict_relpath_prefixed("scenarios-evil/x", ("scenarios/",)) is None
    assert ec.strict_relpath_prefixed("scenarios/../scripts/x", ("scenarios/",)) is None


# ---------------------------------------------------------------------------
# write_target_problems
# ---------------------------------------------------------------------------


def test_write_target_problems_clean(tmp_path):
    assert ec.write_target_problems(tmp_path, "a/b.json") == []


@pytest.mark.parametrize("evil", ["../escape", "a/../../escape", "/abs", "a\\b"])
def test_write_target_problems_rejects_traversal(tmp_path, evil):
    problems = ec.write_target_problems(tmp_path, evil)
    assert problems, evil


def test_write_target_problems_rejects_symlink_target(tmp_path):
    victim = tmp_path / "victim"
    victim.write_text("x")
    (tmp_path / "link").symlink_to(victim)
    problems = ec.write_target_problems(tmp_path, "link")
    assert any("symlink" in p for p in problems)


def test_write_target_problems_rejects_symlink_parent(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    link = tmp_path / "linkparent"
    link.symlink_to(outside, target_is_directory=True)
    problems = ec.write_target_problems(tmp_path, "linkparent/out.json")
    assert any("symlink" in p for p in problems)


def test_write_target_problems_symlink_parent_escape_resolution(tmp_path):
    """A symlinked parent that escapes the root is caught by resolution too."""
    real_outside = tmp_path.parent / f"{tmp_path.name}-sibling-outside"
    real_outside.mkdir(exist_ok=True)
    try:
        link = tmp_path / "escape-link"
        link.symlink_to(real_outside, target_is_directory=True)
        problems = ec.write_target_problems(tmp_path, "escape-link/out.json")
        assert problems
    finally:
        real_outside.rmdir()


def test_write_target_problems_rejects_file_dir_prefix_conflict(tmp_path):
    blocker = tmp_path / "a"
    blocker.write_text("file bytes")
    problems = ec.write_target_problems(tmp_path, "a/b.json")
    assert any("existing file" in p for p in problems)


# ---------------------------------------------------------------------------
# atomic_write_bytes
# ---------------------------------------------------------------------------


def test_atomic_write_bytes_positive(tmp_path):
    target = tmp_path / "out" / "report.json"
    assert ec.atomic_write_bytes(target, b"payload") == "written"
    assert target.read_bytes() == b"payload"
    # no temp sibling left behind
    leftovers = [p for p in target.parent.iterdir() if p.name != target.name]
    assert not leftovers, leftovers


def test_atomic_write_bytes_refuses_existing_file(tmp_path):
    target = tmp_path / "out.json"
    target.write_bytes(b"old")
    with pytest.raises(ec.OverwriteConflict):
        ec.atomic_write_bytes(target, b"new")
    assert target.read_bytes() == b"old"


def test_atomic_write_bytes_refuses_symlink_target(tmp_path):
    victim = tmp_path / "victim"
    victim.write_bytes(b"precious")
    link = tmp_path / "link.json"
    link.symlink_to(victim)
    with pytest.raises(ec.SymlinkTargetRefused):
        ec.atomic_write_bytes(link, b"evil")
    assert victim.read_bytes() == b"precious"


def test_atomic_write_bytes_dangling_symlink_refused(tmp_path):
    link = tmp_path / "dangling.json"
    link.symlink_to(tmp_path / "nonexistent-target")
    with pytest.raises(ec.SymlinkTargetRefused):
        ec.atomic_write_bytes(link, b"evil")
    assert link.is_symlink()


def test_atomic_write_bytes_preexisting_temp_never_unlinked(tmp_path):
    """A planted predictable-looking temp sibling must survive untouched.

    The canonical design never unlinks pre-existing files: temps are
    randomized mkstemp names, so anything already present is foreign and
    tampering with it would violate overwrite refusal.
    """
    target = tmp_path / "out.json"
    planted = tmp_path / "out.json.planted-temp"
    planted.write_bytes(b"foreign bytes")
    planted_link = tmp_path / "out.json.planted-link"
    victim = tmp_path / "victim"
    victim.write_bytes(b"precious")
    planted_link.symlink_to(victim)
    assert ec.atomic_write_bytes(target, b"payload") == "written"
    assert planted.read_bytes() == b"foreign bytes"
    assert planted_link.is_symlink()
    assert victim.read_bytes() == b"precious"


def test_atomic_write_bytes_no_partial_write_on_failure(tmp_path):
    """When the link step cannot complete, no partial target may exist."""
    target = tmp_path / "sub" / "out.json"
    # simulate failure: make parent creation succeed but monkeypatch os.link
    import unittest.mock as mock

    with mock.patch("evidence_containment.os.link", side_effect=OSError("disk gone")):
        with pytest.raises(OSError):
            ec.atomic_write_bytes(target, b"payload")
    assert not target.exists()
    # the orphan temp is cleaned up by the finally block
    leftovers = list(target.parent.iterdir()) if target.parent.exists() else []
    assert not leftovers, leftovers


def test_atomic_write_bytes_temp_names_unpredictable(tmp_path):
    """Two writes to different targets must not share a predictable temp name."""
    names = []
    import unittest.mock as mock

    real_mkstemp = ec.tempfile.mkstemp

    def spy(*args, **kwargs):
        fd, name = real_mkstemp(*args, **kwargs)
        names.append(Path(name).name)
        return fd, name

    with mock.patch("evidence_containment.tempfile.mkstemp", side_effect=spy):
        ec.atomic_write_bytes(tmp_path / "a.json", b"1")
        ec.atomic_write_bytes(tmp_path / "a.json2", b"2")
    assert len(set(names)) == 2
    assert all(".tmp-containment" in n for n in names)


def test_atomic_write_bytes_unwritable_root_failclosed(tmp_path):
    target = tmp_path / "no-perms" / "out.json"
    (tmp_path / "no-perms").mkdir()
    os.chmod(tmp_path / "no-perms", 0o500)
    try:
        with pytest.raises((OSError, ec.OverwriteConflict)):
            ec.atomic_write_bytes(target, b"payload")
        assert not target.exists()
    finally:
        os.chmod(tmp_path / "no-perms", 0o700)


def test_atomic_write_bytes_file_dir_prefix_conflict_no_traceback_target(tmp_path):
    blocker = tmp_path / "a"
    blocker.write_text("file bytes")
    with pytest.raises(OSError):
        ec.atomic_write_bytes(tmp_path / "a" / "b.json", b"payload")
    assert blocker.read_text() == "file bytes"


# ---------------------------------------------------------------------------
# write_bytes_once_or_identical
# ---------------------------------------------------------------------------


def test_write_once_or_identical_roundtrip(tmp_path):
    target = tmp_path / "out.json"
    assert ec.write_bytes_once_or_identical(target, b"payload") == "written"
    assert ec.write_bytes_once_or_identical(target, b"payload") == "identical"
    assert target.read_bytes() == b"payload"


def test_write_once_or_identical_refuses_drift(tmp_path):
    target = tmp_path / "out.json"
    target.write_bytes(b"original")
    with pytest.raises(ec.OverwriteConflict):
        ec.write_bytes_once_or_identical(target, b"different")
    assert target.read_bytes() == b"original"


def test_write_once_or_identical_refuses_symlink_even_if_bytes_match(tmp_path):
    victim = tmp_path / "victim"
    victim.write_bytes(b"payload")
    link = tmp_path / "link.json"
    link.symlink_to(victim)
    with pytest.raises(ec.SymlinkTargetRefused):
        ec.write_bytes_once_or_identical(link, b"payload")
    assert victim.read_bytes() == b"payload"


def test_write_once_or_identical_symlink_loop_failclosed(tmp_path):
    a = tmp_path / "loop-a"
    b = tmp_path / "loop-b"
    a.symlink_to(b)
    b.symlink_to(a)
    with pytest.raises((ec.SymlinkTargetRefused, OSError)):
        ec.write_bytes_once_or_identical(a, b"payload")


# ---------------------------------------------------------------------------
# mutation regression: naive writers these helpers replace
# ---------------------------------------------------------------------------


def test_mutation_regression_naive_write_would_escape(tmp_path):
    """Demonstrate the mutation this module exists to catch.

    A naive ``root / rel`` write with a traversal relpath escapes the root;
    the canonical validation rejects the same input. If strict_relpath ever
    weakens, this test pair drifts apart and fails.
    """
    evil = "../escaped.json"
    assert ec.strict_relpath(evil) is None
    problems = ec.write_target_problems(tmp_path, evil)
    assert problems
    # the naive write really would escape — proof the mutation is live
    naive_target = tmp_path / evil
    assert naive_target.parent != tmp_path


def test_mutation_regression_naive_temp_unlink_design():
    """The helper never unlinks a pre-existing path — grep-level guard.

    A predictable-temp-unlink implementation reintroduces the TOCTOU window
    this module is designed to close; the canonical source must not contain
    that pattern outside the randomized-mkstemp cleanup in the finally block.
    """
    source = (Path(__file__).resolve().parents[1] / "scripts" / "evidence_containment.py").read_text()
    assert "mkstemp" in source
    # no conditional pre-unlink of the temp before creation
    assert "tmp.exists()" not in source
    assert ".tmp-containment-write" not in source


# ---------------------------------------------------------------------------
# migration wiring: the slice writers use the canonical helper
# ---------------------------------------------------------------------------


def test_packet_writer_delegates_to_canonical_helper():
    source = (Path(__file__).resolve().parents[1] / "scripts" / "build_starlette_positive_control_adjudication_packet.py").read_text()
    assert "evidence_containment" in source
    assert "ec.write_bytes_once_or_identical" in source
    assert "path.write_bytes" not in source


def test_closeout_writer_delegates_to_canonical_helper():
    source = (Path(__file__).resolve().parents[1] / "scripts" / "build_starlette_positive_control_closeout_report.py").read_text()
    assert "evidence_containment" in source
    assert "ec.write_bytes_once_or_identical" in source
    # direct write_bytes on the output path must be gone
    assert "output.write_bytes" not in source


# ---------------------------------------------------------------------------
# parent symlink containment regressions (#854 review repro)
# ---------------------------------------------------------------------------


def test_parent_symlink_write_never_lands_outside(tmp_path):
    """Blocking repro from independent review: linkdir -> outside must not
    receive the write, and the write must fail closed rather than return
    'written' for bytes that escaped the intended root."""
    outside = tmp_path / "outside"
    outside.mkdir()
    linkdir = tmp_path / "linkdir"
    linkdir.symlink_to(outside, target_is_directory=True)
    target = linkdir / "out.json"
    with pytest.raises(ec.SymlinkTargetRefused):
        ec.atomic_write_bytes(target, b"payload")
    assert not (outside / "out.json").exists()
    assert not target.exists()


def test_parent_symlink_write_once_or_identical_refused(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    linkdir = tmp_path / "linkdir"
    linkdir.symlink_to(outside, target_is_directory=True)
    with pytest.raises(ec.SymlinkTargetRefused):
        ec.write_bytes_once_or_identical(linkdir / "out.json", b"payload")
    assert not (outside / "out.json").exists()


def test_deep_parent_symlink_refused(tmp_path):
    """A symlink two components up is still a containment violation."""
    outside = tmp_path / "outside"
    outside.mkdir()
    linkdir = tmp_path / "linkdir"
    linkdir.symlink_to(outside, target_is_directory=True)
    real_sub = outside / "sub"
    real_sub.mkdir()
    with pytest.raises(ec.SymlinkTargetRefused):
        ec.atomic_write_bytes(linkdir / "sub" / "out.json", b"payload")
    assert not (real_sub / "out.json").exists()


def test_mutation_regression_naive_write_would_follow_parent_symlink(tmp_path):
    """Non-vacuity proof: the naive Path.write_bytes really does follow the
    parent symlink and land outside — if the canonical guard weakens, this
    pair of assertions drifts apart."""
    outside = tmp_path / "outside"
    outside.mkdir()
    linkdir = tmp_path / "linkdir"
    linkdir.symlink_to(outside, target_is_directory=True)
    naive = linkdir / "naive.json"
    naive.write_bytes(b"payload")  # naive write: follows, lands outside
    assert (outside / "naive.json").exists()
    (outside / "naive.json").unlink()
    with pytest.raises(ec.SymlinkTargetRefused):
        ec.atomic_write_bytes(linkdir / "canonical.json", b"payload")
    assert not (outside / "canonical.json").exists()


# ---------------------------------------------------------------------------
# failure semantics: loops, directory targets, unwritable parents
# ---------------------------------------------------------------------------


def test_symlink_loop_parent_failclosed_no_traceback(tmp_path):
    """A looped symlink parent is refused as a symlink component, never
    crashing with an unhandled RuntimeError/OSError escape."""
    loop = tmp_path / "loop"
    loop.symlink_to(loop)
    target = loop / "out.json"
    with pytest.raises(ec.SymlinkTargetRefused):
        ec.atomic_write_bytes(target, b"payload")


def test_directory_target_is_overwrite_conflict_not_crash(tmp_path):
    target = tmp_path / "adir"
    target.mkdir()
    with pytest.raises(ec.OverwriteConflict):
        ec.atomic_write_bytes(target, b"payload")
    assert target.is_dir()


def test_directory_target_write_once_or_identical_conflict(tmp_path):
    target = tmp_path / "adir"
    target.mkdir()
    with pytest.raises(ec.OverwriteConflict):
        ec.write_bytes_once_or_identical(target, b"payload")


def test_unwritable_parent_raises_oserror_no_partial(tmp_path):
    ro = tmp_path / "readonly"
    ro.mkdir()
    os.chmod(ro, 0o500)
    try:
        target = ro / "sub" / "out.json"
        with pytest.raises(OSError):
            ec.atomic_write_bytes(target, b"payload")
        assert not target.exists()
    finally:
        os.chmod(ro, 0o700)


def test_parent_symlink_check_precedes_identical_compare(tmp_path):
    """Even when bytes would compare identical through the symlink, the
    symlinked parent is refused first — containment before convenience."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "out.json").write_bytes(b"payload")
    linkdir = tmp_path / "linkdir"
    linkdir.symlink_to(outside, target_is_directory=True)
    with pytest.raises(ec.SymlinkTargetRefused):
        ec.write_bytes_once_or_identical(linkdir / "out.json", b"payload")


def test_write_target_problems_symlink_loop_root_structured(tmp_path):
    """A looped symlink as the root must yield structured problems, never a
    RuntimeError escape."""
    loop = tmp_path / "loop"
    loop.symlink_to(loop)
    problems = ec.write_target_problems(loop / "sub", "a/b.json")
    assert problems, "loop root must fail closed"
    assert any("unresolvable" in p or "symlink" in p for p in problems)


def test_write_target_problems_symlink_loop_target_structured(tmp_path):
    """A looped symlink inside the target path is a structured problem."""
    loop = tmp_path / "loop"
    loop.symlink_to(loop)
    problems = ec.write_target_problems(tmp_path, "loop/out.json")
    assert problems
    assert any("unresolvable" in p or "symlink" in p for p in problems)


def test_write_target_problems_never_raises_on_loop(tmp_path):
    """Non-vacuity: naive resolution really raises RuntimeError, the helper
    converts it."""
    loop = tmp_path / "loop"
    loop.symlink_to(loop)
    with pytest.raises(RuntimeError):
        (tmp_path / "loop" / "out.json").resolve()
    assert ec.write_target_problems(tmp_path, "loop/out.json")
