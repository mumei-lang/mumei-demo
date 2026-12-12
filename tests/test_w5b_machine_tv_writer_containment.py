"""W5b machine-TV writer containment tests.

Covers the trusted-child/measurement write surfaces migrated in W5b:
retained machine-TV bundles (immutable one-issuance whole-tree publication),
the regenerable benchmark report, the coherent regenerable stability tree,
the compare diff output, and the instruction-stream pilot object/artifact.

All tests are static/fake-child tests: no live measurement, no network, no
LLM, no real mumei execution, no target execution. Byte-exact pins were
verified identical between the pre-migration implementation (git-extracted
copies) and the migrated implementation in independent module/sys.path
separation during development; the pins are committed here as regression.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import sys
import time
import types
from pathlib import Path

import pytest

# Plain sibling imports matching the machine-TV scripts' own import
# identity: the scripts insert their own directory into sys.path and import
# each other as top-level modules, so `scripts.X` would be a *different*
# module object with distinct exception classes and distinct monkeypatch
# targets. Test must patch exactly the objects the scripts use.
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import check_machine_tv_stability as stability  # noqa: E402
import compare_machine_tv_runs as compare  # noqa: E402
import evidence_containment as ec  # noqa: E402
import generate_machine_tv_instruction_stream_pilot as pilot  # noqa: E402
import run_machine_tv_bench as bench  # noqa: E402

PORT = "atom target(x: i64) -> i64\n    requires: true;\n    ensures: result == x;\n    body: { x };\n"
MANIFEST = b'{"profile":"test-profile"}\n'
BUILD_ID = hashlib.sha256(MANIFEST).hexdigest()
FIXED_NOW = dt.datetime(2026, 1, 1, 0, 0, 0, tzinfo=dt.timezone.utc)
CASE = {
    "id": "FIX01-D01",
    "atom": "target",
    "language": "python",
    "case_hash": "casehash",
    "source_hash": "sourcehash",
    "ports": {"buggy": PORT, "fixed": PORT},
}

REPORT_PIN = ("f54c17ddb45a581a36e4259edd5479b95f87ef60d3c1b2a82631ea882423fe01", 5639)
RETENTION_PINS = {
    "FIX01-D01/buggy/bundle/extra.bin": ("3a2c064241366754de96b827fee4d046e00404a38042bb71073df38ebd6edaad", 19),
    "FIX01-D01/buggy/bundle/native-bundle.json": ("463ca6b922dafeb897d50abeb643f42771640e8a3a749da94c1c52f3a557e982", 27),
    "FIX01-D01/buggy/bundle/sub/nested.txt": ("0a04f7b061561c766e47ac63a6159283cdcab67aa11c1e9a4306522f1d0225e3", 13),
    "FIX01-D01/buggy/case.mm": ("03b3a4ba7c79788977a341983531f5ddf60bcfc450d44b3366aece14afccd816", 173),
    "FIX01-D01/fixed/bundle/extra.bin": ("3a2c064241366754de96b827fee4d046e00404a38042bb71073df38ebd6edaad", 19),
    "FIX01-D01/fixed/bundle/native-bundle.json": ("463ca6b922dafeb897d50abeb643f42771640e8a3a749da94c1c52f3a557e982", 27),
    "FIX01-D01/fixed/bundle/sub/nested.txt": ("0a04f7b061561c766e47ac63a6159283cdcab67aa11c1e9a4306522f1d0225e3", 13),
    "FIX01-D01/fixed/case.mm": ("03b3a4ba7c79788977a341983531f5ddf60bcfc450d44b3366aece14afccd816", 173),
}
STABILITY_PINS = {
    "machine_tv_base.json": ("2242c7f7caf71f70678df7ba9128a1c0ca1d3d0d9e2567029a65291cfc0a5436", 937),
    "machine_tv_diff.json": ("002cd1115bdeb29337ff5b0cb6e6b581699a24c9c2c978ad15bfa86b02c47e47", 1159),
    "machine_tv_repeat.json": ("2242c7f7caf71f70678df7ba9128a1c0ca1d3d0d9e2567029a65291cfc0a5436", 937),
    "summary.md": ("1705fa795ab15de9442ddccc65cafe4b999bea47f7077d3d3e2cef67f058d829", 352),
}
COMPARE_DIFF_PIN = ("002cd1115bdeb29337ff5b0cb6e6b581699a24c9c2c978ad15bfa86b02c47e47", 1159)
PILOT_ARTIFACT_PIN = ("7d2a6092b03020fe27f63b5bf9c343878b11faddc705546aea33474d17d69fc2", 1443)
PILOT_OBJECT_BYTES = b"\x7fELF-fake-object-bytes\n"
PILOT_OBJECT_DIGEST = hashlib.sha256(PILOT_OBJECT_BYTES).hexdigest()


def acceptance():
    return {
        "schema_version": "mumei.native-evidence-acceptance/v1",
        "acceptance": "evaluated",
        "accepted": True,
        "build_id": BUILD_ID,
        "source_machine_tv": {"status": bench.CHECKED},
        "functions": {"target": {"outcome": "equivalent_within_profile"}},
    }


def digest_tree(root):
    out = {}
    if not root.is_dir():
        return out
    for path in sorted(root.rglob("*")):
        if path.is_file() and not path.is_symlink():
            data = path.read_bytes()
            out[path.relative_to(root).as_posix()] = (hashlib.sha256(data).hexdigest(), len(data))
    return out


def pin_of(path):
    data = path.read_bytes()
    return (hashlib.sha256(data).hexdigest(), len(data))


def assert_completes_within(fn, seconds=10):
    """Run fn in a daemon thread and return (outcome, value) — a blocking
    FIFO/device open would hang the thread, failing the test instead of the
    whole suite hanging. Closure must refuse before any open."""
    import threading

    box = {}

    def target():
        try:
            box["outcome"] = ("returned", fn())
        except BaseException as exc:
            box["outcome"] = ("raised", exc)

    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    thread.join(seconds)
    assert not thread.is_alive(), "operation hung — closure must refuse before opening any nonregular object"
    return box["outcome"]


def make_command(build_effect=None, spy=None):
    def command(args, cwd, timeout):
        if spy is not None:
            spy.append(list(args))
        if args[2] == "build":
            bundle = cwd / "bundle"
            bundle.mkdir()
            (bundle / "native-bundle.json").write_bytes(MANIFEST)
            (bundle / "extra.bin").write_bytes(b"extra-bundle-bytes\n")
            sub = bundle / "sub"
            sub.mkdir()
            (sub / "nested.txt").write_bytes(b"nested-bytes\n")
            if build_effect is not None:
                build_effect(cwd, bundle)
            return {"exit": 0, "stdout": "", "stderr": "", "seconds": 0.01}
        return {"exit": 0, "stdout": json.dumps(acceptance()), "stderr": "", "seconds": 0.01}

    return command


def freeze_bench(monkeypatch, build_effect=None):
    """Freeze volatile environmental inputs (controlled fixture inputs, not
    byte exemptions): clock, monotonic sequence, host load, git/verifier
    identity, toolchain observation, fake command timings."""
    fake_dt = types.SimpleNamespace(
        datetime=types.SimpleNamespace(now=lambda tz=None: FIXED_NOW), timezone=dt.timezone
    )
    monkeypatch.setattr(bench, "dt", fake_dt)
    monkeypatch.setattr(bench, "time", types.SimpleNamespace(monotonic=lambda: 1000.0))
    monkeypatch.setattr(
        bench, "host_environment",
        lambda: {"sampled_at": "frozen", "os": "linux", "arch": "x86_64", "cpu_count": 8},
    )
    monkeypatch.setattr(bench, "toolchain_observation", lambda b, t: {"status": "unavailable", "reason": "frozen"})
    # Patch the exact module object bench uses: test_run_contract_bench.py
    # overwrites sys.modules["run_contract_bench"] with a manually reloaded
    # copy, so the name `cb` in this test file is not necessarily the object
    # bench captured at its own import time. bench.cb is authoritative.
    bench_cb = bench.cb
    monkeypatch.setattr(bench_cb, "git_identity", lambda root: {"commit": "frozen"})
    monkeypatch.setattr(bench_cb, "verifier_identity", lambda b: {"version": "frozen"})
    monkeypatch.setattr(bench_cb, "load_cases", lambda: ([dict(CASE, ports=dict(CASE["ports"]))], []))
    monkeypatch.setattr(
        bench_cb, "verify_text",
        lambda mumei_bin, source, timeout: {
            "outcome": "proven", "status": "verified", "seconds": 0.01, "budget_seconds": timeout,
        },
    )
    monkeypatch.setattr(
        bench_cb, "vacuity_result",
        lambda case, verdicts, mumei_bin, timeout: (
            "independent",
            {"outcome": "refuted", "status": "failed", "seconds": 0.01, "budget_seconds": timeout},
        ),
    )
    spy = []
    monkeypatch.setattr(bench, "command", make_command(build_effect, spy))
    return spy


def bench_args(tmp_path, output_name="report.json", retain=True):
    args = ["--mumei-bin", "/bin/true", "--output", str(tmp_path / output_name), "--jobs", "1", "--timeout", "10"]
    if retain:
        args += ["--retain-bundles", str(tmp_path / "retained")]
    return args


def legacy_write_text_oracle(path: Path, text: str) -> None:
    """Pre-migration write pattern as a proof-of-hole oracle.

    The pre-migration implementations wrote their regenerable outputs with
    `Path.write_text(...)` directly on the final output path
    (run_machine_tv_bench.py: `output.write_text(json.dumps(doc, indent=2) + "\n")`;
    compare_machine_tv_runs.py: `args.output.write_text(json.dumps(diff, ...) + "\n")`;
    generate_machine_tv_instruction_stream_pilot.py: `args.output.write_text(encoded)`),
    which silently follows symlinks and truncates/rewrites the victim even
    when the payload bytes are identical. This oracle reproduces exactly that
    write operation — same primitive, same final path, same payload — so the
    pre/post contrast is about the write path, not the bytes."""
    path.write_text(text, encoding="utf-8")


# ---------------------------------------------------------------------------
# replace_tree_with_staging canonical helper
# ---------------------------------------------------------------------------


def build_staging(output_root, files=None):
    staging = ec.make_staging_dir(output_root)
    for name, data in (files or {"file.txt": b"new-bytes"}).items():
        target = staging / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return staging


def test_replace_tree_absent_root_publishes(tmp_path):
    root = tmp_path / "out"
    staging = build_staging(root)
    ec.replace_tree_with_staging(staging, root)
    assert (root / "file.txt").read_bytes() == b"new-bytes"
    assert not staging.exists()


def test_replace_tree_replaces_existing_directory(tmp_path):
    root = tmp_path / "out"
    root.mkdir()
    (root / "old.txt").write_bytes(b"old-bytes")
    staging = build_staging(root)
    ec.replace_tree_with_staging(staging, root)
    assert not (root / "old.txt").exists()
    assert (root / "file.txt").read_bytes() == b"new-bytes"
    leftovers = [p for p in tmp_path.iterdir() if "moved-aside" in p.name]
    assert leftovers == []


def test_replace_tree_symlink_root_refused_victim_untouched(tmp_path):
    victim = tmp_path / "victim"
    victim.mkdir()
    (victim / "keep.txt").write_bytes(b"keep")
    root = tmp_path / "out"
    os.symlink(victim, root)
    staging = build_staging(tmp_path / "other")
    with pytest.raises(ec.SymlinkTargetRefused):
        ec.replace_tree_with_staging(staging, root)
    assert digest_tree(victim) == {"keep.txt": pin_of(victim / "keep.txt")}


def test_replace_tree_dangling_symlink_root_refused(tmp_path):
    root = tmp_path / "out"
    os.symlink(tmp_path / "nonexistent-target", root)
    staging = build_staging(tmp_path / "other")
    with pytest.raises(ec.SymlinkTargetRefused):
        ec.replace_tree_with_staging(staging, root)


def test_replace_tree_parent_symlink_refused(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    os.symlink(real, link)
    staging = build_staging(tmp_path / "other")
    with pytest.raises(ec.SymlinkTargetRefused):
        ec.replace_tree_with_staging(staging, link / "out")


def test_replace_tree_regular_file_root_refused(tmp_path):
    root = tmp_path / "out"
    root.write_bytes(b"i-am-a-file")
    staging = build_staging(tmp_path / "other")
    with pytest.raises(ec.OverwriteConflict):
        ec.replace_tree_with_staging(staging, root)
    assert root.read_bytes() == b"i-am-a-file"


def test_replace_tree_fifo_root_refused_no_hang(tmp_path):
    root = tmp_path / "out"
    os.mkfifo(root)
    staging = build_staging(tmp_path / "other")
    with pytest.raises(ec.OverwriteConflict):
        ec.replace_tree_with_staging(staging, root)


def test_replace_tree_parent_nondirectory_refused(tmp_path):
    blocker = tmp_path / "blocker"
    blocker.write_bytes(b"file")
    staging = build_staging(tmp_path / "other")
    with pytest.raises(ec.OverwriteConflict):
        ec.replace_tree_with_staging(staging, blocker / "out")


def test_replace_tree_failed_second_rename_rolls_back(tmp_path, monkeypatch):
    root = tmp_path / "out"
    root.mkdir()
    (root / "old.txt").write_bytes(b"old-bytes")
    staging = build_staging(root)
    real_rename = os.rename
    calls = []

    failed_once = []

    def failing_rename(src, dst):
        calls.append((str(src), str(dst)))
        if str(dst) == str(root) and len(calls) > 1 and not failed_once:
            failed_once.append(True)
            raise OSError("injected publication failure")
        return real_rename(src, dst)

    monkeypatch.setattr(os, "rename", failing_rename)
    with pytest.raises(OSError, match="injected"):
        ec.replace_tree_with_staging(staging, root)
    assert (root / "old.txt").read_bytes() == b"old-bytes"


def test_replace_tree_sibling_isolation(tmp_path):
    sibling = tmp_path / "sibling.txt"
    sibling.write_bytes(b"sibling")
    root = tmp_path / "out"
    root.mkdir()
    staging = build_staging(root)
    ec.replace_tree_with_staging(staging, root)
    assert sibling.read_bytes() == b"sibling"


# ---------------------------------------------------------------------------
# retention: run_native leaf-level attacks
# ---------------------------------------------------------------------------


def run_native_retained(tmp_path, monkeypatch, build_effect=None):
    monkeypatch.setattr(bench, "command", make_command(build_effect))
    retain = tmp_path / "staging" / "c" / "buggy"
    return bench.run_native("/bin/true", PORT, "target", "proven", 10, retain=retain), retain


def test_retained_case_mm_is_parent_side_bytes_despite_child_mutation(tmp_path, monkeypatch):
    mutated = []

    def effect(cwd, bundle):
        (cwd / "case.mm").write_bytes(b"MUTATED-BY-CHILD")
        mutated.append(True)

    measured, retain = run_native_retained(tmp_path, monkeypatch, effect)
    assert measured["outcome"] == "accepted"
    # nonvacuity witness: the child genuinely mutated scratch, so a
    # copy-back implementation (pre-migration shutil.copyfile) would retain
    # the mutated bytes; the migrated writer retains the parent-side input.
    assert mutated == [True]
    assert (retain / "case.mm").read_bytes() == (PORT + bench.ENTRY).encode("utf-8")


def test_retained_bundle_clean_copy_is_byte_exact_nonvacuous(tmp_path, monkeypatch):
    measured, retain = run_native_retained(tmp_path, monkeypatch)
    assert measured["outcome"] == "accepted"
    assert (retain / "bundle" / "native-bundle.json").read_bytes() == MANIFEST
    assert (retain / "bundle" / "extra.bin").read_bytes() == b"extra-bundle-bytes\n"
    assert (retain / "bundle" / "sub" / "nested.txt").read_bytes() == b"nested-bytes\n"


def test_retained_bundle_child_symlink_victim_hard_stop(tmp_path, monkeypatch):
    victim = tmp_path / "victim-secret.txt"
    victim.write_bytes(b"VICTIM-BYTES-OUTSIDE")
    victim_mtime = victim.stat().st_mtime_ns

    def effect(cwd, bundle):
        os.symlink(victim, bundle / "leak.txt")

    with pytest.raises(ec.UntrustedSourceRefused):
        run_native_retained(tmp_path, monkeypatch, effect)
    assert victim.read_bytes() == b"VICTIM-BYTES-OUTSIDE"
    assert victim.stat().st_mtime_ns == victim_mtime
    assert not (tmp_path / "staging" / "c" / "buggy" / "bundle" / "leak.txt").exists()


def test_retained_bundle_byte_identical_victim_behind_symlink_refused(tmp_path, monkeypatch):
    victim = tmp_path / "victim-identical.txt"
    victim.write_bytes(MANIFEST)

    def effect(cwd, bundle):
        os.symlink(victim, bundle / "native-bundle-copy.json")

    with pytest.raises(ec.UntrustedSourceRefused):
        run_native_retained(tmp_path, monkeypatch, effect)


def test_retained_bundle_fifo_no_hang(tmp_path, monkeypatch):
    def effect(cwd, bundle):
        os.mkfifo(bundle / "fifo-entry")

    outcome, value = assert_completes_within(lambda: run_native_retained(tmp_path, monkeypatch, effect))
    assert outcome == "raised"
    assert isinstance(value, ec.UntrustedSourceRefused)


def test_retained_bundle_nested_symlinked_directory_refused(tmp_path, monkeypatch):
    outside = tmp_path / "outside"
    outside.mkdir()

    def effect(cwd, bundle):
        os.symlink(outside, bundle / "linked-dir")

    with pytest.raises(ec.UntrustedSourceRefused):
        run_native_retained(tmp_path, monkeypatch, effect)


def test_retained_bundle_dangling_symlink_refused(tmp_path, monkeypatch):
    def effect(cwd, bundle):
        os.symlink(bundle / "nonexistent-target", bundle / "dangling")

    with pytest.raises(ec.UntrustedSourceRefused):
        run_native_retained(tmp_path, monkeypatch, effect)


# ---------------------------------------------------------------------------
# retention: main()-level root closure and terminal publication
# ---------------------------------------------------------------------------


def test_main_clean_run_byte_exact_pins(tmp_path, monkeypatch):
    freeze_bench(monkeypatch)
    rc = bench.main(bench_args(tmp_path))
    assert rc == 0
    assert pin_of(tmp_path / "report.json") == REPORT_PIN
    tree = digest_tree(tmp_path / "retained")
    assert tree == RETENTION_PINS
    assert len(tree) == 8  # nonvacuity: real files copied, not an empty pass


def test_main_retention_root_symlink_refused_before_measurement(tmp_path, monkeypatch):
    spy = freeze_bench(monkeypatch)
    victim = tmp_path / "victim-root"
    victim.mkdir()
    (victim / "keep.txt").write_bytes(b"keep")
    link = tmp_path / "retained"
    os.symlink(victim, link)
    rc = bench.main(bench_args(tmp_path))
    assert rc == 1
    builds = [args for args in spy if args[2] == "build"]
    assert builds == []
    assert digest_tree(victim) == {"keep.txt": pin_of(victim / "keep.txt")}
    assert not (tmp_path / "report.json").exists()


def test_main_retention_root_nonempty_conflict_before_measurement(tmp_path, monkeypatch):
    spy = freeze_bench(monkeypatch)
    root = tmp_path / "retained"
    root.mkdir()
    (root / "existing.txt").write_bytes(b"existing")
    rc = bench.main(bench_args(tmp_path))
    assert rc == 1
    assert [args for args in spy if args[2] == "build"] == []
    assert (root / "existing.txt").read_bytes() == b"existing"


def test_main_retention_root_existing_empty_directory_accepted(tmp_path, monkeypatch):
    freeze_bench(monkeypatch)
    (tmp_path / "retained").mkdir()
    rc = bench.main(bench_args(tmp_path))
    assert rc == 0
    assert digest_tree(tmp_path / "retained") == RETENTION_PINS


def test_main_retention_root_parent_symlink_refused(tmp_path, monkeypatch):
    spy = freeze_bench(monkeypatch)
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "linkparent"
    os.symlink(real, link)
    args = ["--mumei-bin", "/bin/true", "--output", str(tmp_path / "report.json"), "--jobs", "1",
            "--timeout", "10", "--retain-bundles", str(link / "retained")]
    rc = bench.main(args)
    assert rc == 1
    assert [a for a in spy if a[2] == "build"] == []


def test_main_retention_root_regular_file_refused(tmp_path, monkeypatch):
    spy = freeze_bench(monkeypatch)
    (tmp_path / "retained").write_bytes(b"a-file")
    rc = bench.main(bench_args(tmp_path))
    assert rc == 1
    assert [a for a in spy if a[2] == "build"] == []
    assert (tmp_path / "retained").read_bytes() == b"a-file"


def test_main_malformed_case_id_refused_before_measurement(tmp_path, monkeypatch):
    spy = freeze_bench(monkeypatch)
    bad = dict(CASE, id="../escape", ports=dict(CASE["ports"]))
    monkeypatch.setattr(bench.cb, "load_cases", lambda: ([bad], []))
    rc = bench.main(bench_args(tmp_path))
    assert rc == 1
    assert [a for a in spy if a[2] == "build"] == []
    assert not (tmp_path / "retained").exists()


def test_main_retention_failure_publishes_nothing(tmp_path, monkeypatch):
    victim = tmp_path / "victim.txt"
    victim.write_bytes(b"victim")

    def effect(cwd, bundle):
        os.symlink(victim, bundle / "leak.txt")

    freeze_bench(monkeypatch, effect)
    rc = bench.main(bench_args(tmp_path))
    assert rc == 1
    assert not (tmp_path / "retained").exists()
    assert not (tmp_path / "report.json").exists()
    assert victim.read_bytes() == b"victim"
    leftovers = [p for p in tmp_path.iterdir() if "staging-" in p.name]
    assert leftovers == []


def test_main_retention_sibling_isolation(tmp_path, monkeypatch):
    freeze_bench(monkeypatch)
    sibling = tmp_path / "sibling.txt"
    sibling.write_bytes(b"sibling")
    rc = bench.main(bench_args(tmp_path))
    assert rc == 0
    assert sibling.read_bytes() == b"sibling"


# ---------------------------------------------------------------------------
# benchmark report output closure
# ---------------------------------------------------------------------------


def test_report_output_symlink_victim_refused(tmp_path, monkeypatch):
    freeze_bench(monkeypatch)
    victim = tmp_path / "victim-report.json"
    victim.write_bytes(b"ORIGINAL-VICTIM")
    victim_mtime = victim.stat().st_mtime_ns
    report = tmp_path / "report.json"
    os.symlink(victim, report)
    rc = bench.main(bench_args(tmp_path))
    assert rc == 1
    assert victim.read_bytes() == b"ORIGINAL-VICTIM"
    assert victim.stat().st_mtime_ns == victim_mtime


def test_report_output_byte_identical_victim_behind_symlink_refused(tmp_path, monkeypatch):
    """Byte-identical victim: the victim holds exactly the bytes the writer
    intends to emit (produced by a real frozen run, pinned). Pre-migration
    oracle witness: the legacy write_text pattern follows the symlink and
    rewrites the victim even when the bytes are identical (mtime/ctime move
    while content is unchanged — proving write-through actually happened,
    not just byte equality). Post-migration: refusal precedes any open, so
    the victim's bytes *and* nanosecond timestamps are untouched."""
    freeze_bench(monkeypatch)
    # intended bytes: exactly what the writer emits, pinned
    assert bench.main(bench_args(tmp_path, output_name="scratch-report.json", retain=False)) == 0
    intended = (tmp_path / "scratch-report.json").read_bytes()
    assert (hashlib.sha256(intended).hexdigest(), len(intended)) == REPORT_PIN

    # pre-migration oracle witness: legacy pattern follows the symlink and
    # rewrites the byte-identical victim — content unchanged, yet the write
    # really happened, witnessed by mtime/ctime moving
    oracle_victim = tmp_path / "oracle-victim.json"
    oracle_victim.write_bytes(intended)
    oracle_link = tmp_path / "oracle-report.json"
    os.symlink(oracle_victim, oracle_link)
    oracle_before = oracle_victim.stat()
    time.sleep(0.02)  # beyond coarse inode-timestamp granularity: the rewrite witness must move mtime/ctime
    legacy_write_text_oracle(oracle_link, intended.decode("utf-8"))
    oracle_after = oracle_victim.stat()
    assert oracle_victim.read_bytes() == intended
    assert (oracle_after.st_mtime_ns, oracle_after.st_ctime_ns) != (oracle_before.st_mtime_ns, oracle_before.st_ctime_ns)

    # migrated writer: refused before any open — bytes and timestamps untouched
    victim = tmp_path / "victim-identical.json"
    victim.write_bytes(intended)
    report = tmp_path / "report.json"
    os.symlink(victim, report)
    before = victim.stat()
    assert bench.main(bench_args(tmp_path, retain=False)) == 1
    after = victim.stat()
    assert victim.read_bytes() == intended
    assert (after.st_mtime_ns, after.st_ctime_ns) == (before.st_mtime_ns, before.st_ctime_ns)


def test_report_output_fifo_no_hang(tmp_path, monkeypatch):
    freeze_bench(monkeypatch)
    os.mkfifo(tmp_path / "report.json")
    outcome, value = assert_completes_within(lambda: bench.main(bench_args(tmp_path)))
    assert (outcome, value) == ("returned", 1)


def test_report_output_existing_directory_refused(tmp_path, monkeypatch):
    freeze_bench(monkeypatch)
    (tmp_path / "report.json").mkdir()
    assert bench.main(bench_args(tmp_path)) == 1
    assert list((tmp_path / "report.json").iterdir()) == []


def test_report_output_parent_symlink_refused(tmp_path, monkeypatch):
    freeze_bench(monkeypatch)
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "linkparent"
    os.symlink(real, link)
    args = ["--mumei-bin", "/bin/true", "--output", str(link / "report.json"), "--jobs", "1", "--timeout", "10"]
    assert bench.main(args) == 1
    assert not (real / "report.json").exists()


def test_report_output_existing_regular_replaced_regenerable(tmp_path, monkeypatch):
    freeze_bench(monkeypatch)
    (tmp_path / "report.json").write_bytes(b"stale-previous-report")
    rc = bench.main(bench_args(tmp_path))
    assert rc == 0
    assert pin_of(tmp_path / "report.json") == REPORT_PIN


def test_report_output_partial_write_injection_leaves_no_partial(tmp_path, monkeypatch):
    freeze_bench(monkeypatch)
    def failing_replace(src, dst):
        raise OSError("injected replace failure")

    monkeypatch.setattr(os, "replace", failing_replace)
    rc = bench.main(bench_args(tmp_path))
    assert rc == 1
    assert not (tmp_path / "report.json").exists()


# ---------------------------------------------------------------------------
# stability tree coherence
# ---------------------------------------------------------------------------


def stability_report_doc():
    def slot(z3o, no):
        return {"z3": {"outcome": z3o}, "native": {"outcome": no, "reason": "frozen", "stages": {}}}

    case_doc = {
        "id": "SOL01-D01", "atom": "target", "language": "solidity",
        "case_hash": "ch", "source_hash": "sh",
        "port_hashes": {"buggy": "bh", "fixed": "fh"},
        "buggy": slot("refuted", "source_refuted"),
        "fixed": slot("proven", "accepted"),
    }
    return {
        "schema_version": "mumei-demo.machine-tv-bench/v1",
        "recorded_at": "frozen",
        "cases": [case_doc],
        "summary": {"native": {
            "buggy": {"outcomes": {"source_refuted": 1}},
            "fixed": {"outcomes": {"accepted": 1}},
        }},
    }


def freeze_stability(monkeypatch, leg_effects=None):
    fake_dt = types.SimpleNamespace(
        datetime=types.SimpleNamespace(now=lambda tz=None: FIXED_NOW), timezone=dt.timezone
    )
    monkeypatch.setattr(compare, "dt", fake_dt)
    monkeypatch.setattr(stability, "load_pins", lambda path=None: {"cases": {}, "unpinned_cases": {}, "aggregate": {}})
    calls = []

    def fake_run_benchmark(mumei_bin, output, jobs, timeout):
        calls.append(str(output))
        effect = (leg_effects or {}).get(len(calls))
        if effect == "raise":
            raise RuntimeError("injected benchmark failure")
        output.write_bytes((json.dumps(stability_report_doc(), indent=2) + "\n").encode("utf-8"))

    monkeypatch.setattr(stability, "run_benchmark", fake_run_benchmark)
    return calls


def stability_args(out_dir):
    return ["--mumei-bin", "/bin/true", "--output-dir", str(out_dir), "--jobs", "1", "--timeout", "10"]


def test_stability_clean_replacement_byte_exact_pins(tmp_path, monkeypatch):
    freeze_stability(monkeypatch)
    out = tmp_path / "stab"
    rc = stability.main(stability_args(out))
    # fixture reports pin no cases: pins are empty but the frozen reports have
    # no toolchain metadata, so the toolchain-identity diagnostic makes this a
    # completed-with-failures invocation — which must still publish the
    # complete tree (diagnostic visibility semantics preserved).
    assert rc == 1
    assert digest_tree(out) == STABILITY_PINS
    assert len(digest_tree(out)) == 4


def test_stability_failure_after_first_leg_leaves_old_tree_untouched(tmp_path, monkeypatch):
    out = tmp_path / "stab"
    out.mkdir()
    for name, data in {"machine_tv_base.json": b"old-base", "machine_tv_repeat.json": b"old-repeat",
                       "machine_tv_diff.json": b"old-diff", "summary.md": b"old-summary"}.items():
        (out / name).write_bytes(data)
    before = digest_tree(out)
    freeze_stability(monkeypatch, {2: "raise"})
    rc = stability.main(stability_args(out))
    assert rc == 1
    assert digest_tree(out) == before
    leftovers = [p for p in tmp_path.iterdir() if "staging-" in p.name or "moved-aside" in p.name]
    assert leftovers == []


def test_stability_output_root_symlink_refused_before_benchmarks(tmp_path, monkeypatch):
    calls = freeze_stability(monkeypatch)
    victim = tmp_path / "victim-dir"
    victim.mkdir()
    (victim / "keep.txt").write_bytes(b"keep")
    out = tmp_path / "stab"
    os.symlink(victim, out)
    rc = stability.main(stability_args(out))
    assert rc == 1
    assert calls == []
    assert digest_tree(victim) == {"keep.txt": pin_of(victim / "keep.txt")}


def test_stability_output_root_dangling_symlink_refused(tmp_path, monkeypatch):
    calls = freeze_stability(monkeypatch)
    out = tmp_path / "stab"
    os.symlink(tmp_path / "nonexistent", out)
    assert stability.main(stability_args(out)) == 1
    assert calls == []


def test_stability_output_root_regular_file_refused(tmp_path, monkeypatch):
    calls = freeze_stability(monkeypatch)
    out = tmp_path / "stab"
    out.write_bytes(b"a-file")
    assert stability.main(stability_args(out)) == 1
    assert calls == []
    assert out.read_bytes() == b"a-file"


def test_stability_output_root_fifo_refused_no_hang(tmp_path, monkeypatch):
    calls = freeze_stability(monkeypatch)
    out = tmp_path / "stab"
    os.mkfifo(out)
    outcome, value = assert_completes_within(lambda: stability.main(stability_args(out)))
    assert (outcome, value) == ("returned", 1)
    assert calls == []


def test_stability_output_parent_symlink_refused(tmp_path, monkeypatch):
    calls = freeze_stability(monkeypatch)
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "linkparent"
    os.symlink(real, link)
    assert stability.main(stability_args(link / "stab")) == 1
    assert calls == []


def test_stability_diff_write_fault_leaves_old_tree_untouched(tmp_path, monkeypatch):
    out = tmp_path / "stab"
    out.mkdir()
    (out / "summary.md").write_bytes(b"old-summary")
    before = digest_tree(out)
    freeze_stability(monkeypatch)
    real_write = ec.atomic_write_bytes
    writes = []

    def failing_write(path, data, private=False):
        writes.append(str(path))
        if "machine_tv_diff" in str(path):
            raise OSError("injected diff write failure")
        return real_write(path, data, private=private)

    monkeypatch.setattr(stability.ec, "atomic_write_bytes", failing_write)
    rc = stability.main(stability_args(out))
    assert rc == 1
    assert digest_tree(out) == before


def test_stability_replacement_is_complete_not_mixed(tmp_path, monkeypatch):
    freeze_stability(monkeypatch)
    out = tmp_path / "stab"
    out.mkdir()
    (out / "stale-extra.txt").write_bytes(b"stale")
    rc = stability.main(stability_args(out))
    assert rc == 1
    assert not (out / "stale-extra.txt").exists()
    assert digest_tree(out) == STABILITY_PINS


# ---------------------------------------------------------------------------
# compare diff output closure
# ---------------------------------------------------------------------------


def compare_inputs(tmp_path):
    base = tmp_path / "base.json"
    repeat = tmp_path / "repeat.json"
    data = (json.dumps(stability_report_doc(), indent=2) + "\n").encode("utf-8")
    base.write_bytes(data)
    repeat.write_bytes(data)
    return base, repeat


def freeze_compare(monkeypatch):
    fake_dt = types.SimpleNamespace(
        datetime=types.SimpleNamespace(now=lambda tz=None: FIXED_NOW), timezone=dt.timezone
    )
    monkeypatch.setattr(compare, "dt", fake_dt)


def test_compare_output_byte_exact_pin(tmp_path, monkeypatch):
    freeze_compare(monkeypatch)
    base, repeat = compare_inputs(tmp_path)
    out = tmp_path / "diff.json"
    rc = compare.main([str(base), str(repeat), "--output", str(out)])
    assert rc == 0
    assert pin_of(out) == COMPARE_DIFF_PIN


def test_compare_output_symlink_victim_refused(tmp_path, monkeypatch):
    freeze_compare(monkeypatch)
    base, repeat = compare_inputs(tmp_path)
    victim = tmp_path / "victim.json"
    victim.write_bytes(b"ORIGINAL")
    victim_mtime = victim.stat().st_mtime_ns
    out = tmp_path / "diff.json"
    os.symlink(victim, out)
    rc = compare.main([str(base), str(repeat), "--output", str(out)])
    assert rc == 1
    assert victim.read_bytes() == b"ORIGINAL"
    assert victim.stat().st_mtime_ns == victim_mtime


def test_compare_output_byte_identical_victim_behind_symlink_refused(tmp_path, monkeypatch):
    """Byte-identical victim holding exactly the intended compare-diff bytes
    (produced by a real frozen run, pinned). Pre-migration oracle witness:
    the legacy write_text pattern follows the symlink and rewrites the victim
    even when bytes are identical — content unchanged, mtime/ctime move.
    Post-migration: refusal precedes any open, victim bytes and nanosecond
    timestamps untouched."""
    freeze_compare(monkeypatch)
    base, repeat = compare_inputs(tmp_path)
    # intended bytes: exactly what the writer emits, pinned
    scratch = tmp_path / "scratch-diff.json"
    assert compare.main([str(base), str(repeat), "--output", str(scratch)]) == 0
    intended = scratch.read_bytes()
    assert (hashlib.sha256(intended).hexdigest(), len(intended)) == COMPARE_DIFF_PIN

    # pre-migration oracle witness: write-through really happens
    oracle_victim = tmp_path / "oracle-victim.json"
    oracle_victim.write_bytes(intended)
    oracle_link = tmp_path / "oracle-diff.json"
    os.symlink(oracle_victim, oracle_link)
    oracle_before = oracle_victim.stat()
    time.sleep(0.02)  # beyond coarse inode-timestamp granularity: the rewrite witness must move mtime/ctime
    legacy_write_text_oracle(oracle_link, intended.decode("utf-8"))
    oracle_after = oracle_victim.stat()
    assert oracle_victim.read_bytes() == intended
    assert (oracle_after.st_mtime_ns, oracle_after.st_ctime_ns) != (oracle_before.st_mtime_ns, oracle_before.st_ctime_ns)

    # migrated writer: refused before any open
    victim = tmp_path / "victim.json"
    victim.write_bytes(intended)
    out = tmp_path / "diff.json"
    os.symlink(victim, out)
    before = victim.stat()
    assert compare.main([str(base), str(repeat), "--output", str(out)]) == 1
    after = victim.stat()
    assert victim.read_bytes() == intended
    assert (after.st_mtime_ns, after.st_ctime_ns) == (before.st_mtime_ns, before.st_ctime_ns)


def test_compare_output_fifo_no_hang(tmp_path, monkeypatch):
    freeze_compare(monkeypatch)
    base, repeat = compare_inputs(tmp_path)
    out = tmp_path / "diff.json"
    os.mkfifo(out)
    outcome, value = assert_completes_within(lambda: compare.main([str(base), str(repeat), "--output", str(out)]))
    assert (outcome, value) == ("returned", 1)


def test_compare_output_parent_symlink_refused(tmp_path, monkeypatch):
    freeze_compare(monkeypatch)
    base, repeat = compare_inputs(tmp_path)
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "linkparent"
    os.symlink(real, link)
    assert compare.main([str(base), str(repeat), "--output", str(link / "diff.json")]) == 1
    assert not (real / "diff.json").exists()


def test_compare_output_existing_directory_refused(tmp_path, monkeypatch):
    freeze_compare(monkeypatch)
    base, repeat = compare_inputs(tmp_path)
    out = tmp_path / "diff.json"
    out.mkdir()
    assert compare.main([str(base), str(repeat), "--output", str(out)]) == 1
    assert list(out.iterdir()) == []


def test_compare_output_existing_regular_replaced_regenerable(tmp_path, monkeypatch):
    freeze_compare(monkeypatch)
    base, repeat = compare_inputs(tmp_path)
    out = tmp_path / "diff.json"
    out.write_bytes(b"stale-diff")
    assert compare.main([str(base), str(repeat), "--output", str(out)]) == 0
    assert pin_of(out) == COMPARE_DIFF_PIN


def test_compare_output_overwrite_input_guard_preserved(tmp_path, monkeypatch):
    freeze_compare(monkeypatch)
    base, repeat = compare_inputs(tmp_path)
    assert compare.main([str(base), str(repeat), "--output", str(base)]) == 1
    assert base.read_bytes() == (json.dumps(stability_report_doc(), indent=2) + "\n").encode("utf-8")


# ---------------------------------------------------------------------------
# instruction-stream pilot object/artifact closure
# ---------------------------------------------------------------------------


def freeze_pilot(monkeypatch):
    def fake_run(cmd, **kw):
        cwd = Path(kw.get("cwd") or ".")
        if "build" in cmd:
            (cwd / "pilot.ll").write_text("; fake ir\n")
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")
        if "llc" in cmd[0]:
            Path(cmd[-1]).write_bytes(PILOT_OBJECT_BYTES)
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")
        if cmd[0] == "objdump":
            text = (
                "\nDisassembly of section .text:\n\n"
                "0000000000000000 <pilot>:\n"
                "   0:\t48 31 c0              \txor    %rax,%rax\n"
                "   3:\tc3                    \tret\n"
            )
            return types.SimpleNamespace(returncode=0, stdout=text, stderr="")
        raise AssertionError(cmd)

    monkeypatch.setattr(pilot, "run", fake_run)


def run_pilot(tmp_path, monkeypatch, output):
    freeze_pilot(monkeypatch)
    src = tmp_path / "pilot.mm"
    src.write_text("atom pilot() -> i64\n    requires: true;\n    ensures: result == 0;\n    body: { 0 };\n")
    monkeypatch.setattr(
        sys, "argv",
        ["pilot", "--source", str(src), "--mumei-bin", "/bin/true", "--output", str(output)],
    )
    return pilot.main()



def test_pilot_clean_run_byte_exact_pins(tmp_path, monkeypatch):
    out = tmp_path / "stream" / "pilot-stream.json"
    assert run_pilot(tmp_path, monkeypatch, out) == 0
    assert pin_of(out) == PILOT_ARTIFACT_PIN
    obj = out.parent / "objects" / f"{PILOT_OBJECT_DIGEST}.o"
    assert obj.read_bytes() == PILOT_OBJECT_BYTES


def test_pilot_object_symlink_victim_refused(tmp_path, monkeypatch):
    out = tmp_path / "stream" / "pilot-stream.json"
    objects = out.parent / "objects"
    objects.mkdir(parents=True)
    victim = tmp_path / "victim.o"
    victim.write_bytes(b"ORIGINAL-OBJ")
    victim_mtime = victim.stat().st_mtime_ns
    os.symlink(victim, objects / f"{PILOT_OBJECT_DIGEST}.o")
    with pytest.raises(ec.SymlinkTargetRefused):
        run_pilot(tmp_path, monkeypatch, out)
    assert victim.read_bytes() == b"ORIGINAL-OBJ"
    assert victim.stat().st_mtime_ns == victim_mtime


def test_pilot_object_byte_identical_victim_behind_symlink_refused(tmp_path, monkeypatch):
    out = tmp_path / "stream" / "pilot-stream.json"
    objects = out.parent / "objects"
    objects.mkdir(parents=True)
    victim = tmp_path / "victim.o"
    victim.write_bytes(PILOT_OBJECT_BYTES)  # identical bytes: still refused, never followed
    os.symlink(victim, objects / f"{PILOT_OBJECT_DIGEST}.o")
    with pytest.raises(ec.SymlinkTargetRefused):
        run_pilot(tmp_path, monkeypatch, out)


def test_pilot_object_identical_regeneration_accepted(tmp_path, monkeypatch):
    out = tmp_path / "stream" / "pilot-stream.json"
    assert run_pilot(tmp_path, monkeypatch, out) == 0
    # second run against the same output tree: identical object bytes at the
    # content-addressed path are accepted as identical regeneration
    assert run_pilot(tmp_path, monkeypatch, out) == 0
    assert pin_of(out) == PILOT_ARTIFACT_PIN


def test_pilot_object_differing_bytes_conflict(tmp_path, monkeypatch):
    out = tmp_path / "stream" / "pilot-stream.json"
    objects = out.parent / "objects"
    objects.mkdir(parents=True)
    (objects / f"{PILOT_OBJECT_DIGEST}.o").write_bytes(b"differing-bytes-at-same-path")
    with pytest.raises(ec.OverwriteConflict):
        run_pilot(tmp_path, monkeypatch, out)
    assert (objects / f"{PILOT_OBJECT_DIGEST}.o").read_bytes() == b"differing-bytes-at-same-path"


def test_pilot_object_fifo_no_hang(tmp_path, monkeypatch):
    out = tmp_path / "stream" / "pilot-stream.json"
    objects = out.parent / "objects"
    objects.mkdir(parents=True)
    os.mkfifo(objects / f"{PILOT_OBJECT_DIGEST}.o")
    outcome, value = assert_completes_within(lambda: run_pilot(tmp_path, monkeypatch, out))
    assert outcome == "raised"
    assert isinstance(value, (ec.OverwriteConflict, ec.SymlinkTargetRefused))


def test_pilot_artifact_symlink_victim_refused(tmp_path, monkeypatch):
    out = tmp_path / "stream" / "pilot-stream.json"
    out.parent.mkdir(parents=True)
    victim = tmp_path / "victim-artifact.json"
    victim.write_bytes(b"ORIGINAL-ARTIFACT")
    victim_mtime = victim.stat().st_mtime_ns
    os.symlink(victim, out)
    with pytest.raises(ec.SymlinkTargetRefused):
        run_pilot(tmp_path, monkeypatch, out)
    assert victim.read_bytes() == b"ORIGINAL-ARTIFACT"
    assert victim.stat().st_mtime_ns == victim_mtime


def test_pilot_artifact_byte_identical_victim_behind_symlink_refused(tmp_path, monkeypatch):
    """Byte-identical victim holding exactly the intended artifact bytes
    (produced by a real frozen run, pinned). Pre-migration oracle witness:
    the legacy write_text pattern follows the symlink and rewrites the victim
    even when bytes are identical — content unchanged, mtime/ctime move.
    Post-migration: refusal precedes any open, victim bytes and nanosecond
    timestamps untouched."""
    # intended bytes: exactly what the writer emits, pinned
    scratch = tmp_path / "scratch" / "pilot-stream.json"
    assert run_pilot(tmp_path, monkeypatch, scratch) == 0
    intended = scratch.read_bytes()
    assert (hashlib.sha256(intended).hexdigest(), len(intended)) == PILOT_ARTIFACT_PIN

    # pre-migration oracle witness: write-through really happens
    oracle_victim = tmp_path / "oracle-victim.json"
    oracle_victim.write_bytes(intended)
    oracle_link = tmp_path / "oracle-stream.json"
    os.symlink(oracle_victim, oracle_link)
    oracle_before = oracle_victim.stat()
    time.sleep(0.02)  # beyond coarse inode-timestamp granularity: the rewrite witness must move mtime/ctime
    legacy_write_text_oracle(oracle_link, intended.decode("utf-8"))
    oracle_after = oracle_victim.stat()
    assert oracle_victim.read_bytes() == intended
    assert (oracle_after.st_mtime_ns, oracle_after.st_ctime_ns) != (oracle_before.st_mtime_ns, oracle_before.st_ctime_ns)

    # migrated writer: refused before any open
    out = tmp_path / "stream" / "pilot-stream.json"
    out.parent.mkdir(parents=True)
    victim = tmp_path / "victim-artifact-identical.json"
    victim.write_bytes(intended)
    os.symlink(victim, out)
    before = victim.stat()
    with pytest.raises(ec.SymlinkTargetRefused):
        run_pilot(tmp_path, monkeypatch, out)
    after = victim.stat()
    assert victim.read_bytes() == intended
    assert (after.st_mtime_ns, after.st_ctime_ns) == (before.st_mtime_ns, before.st_ctime_ns)


def test_pilot_artifact_parent_symlink_refused(tmp_path, monkeypatch):
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "linkparent"
    os.symlink(real, link)
    out = link / "pilot-stream.json"
    with pytest.raises(ec.SymlinkTargetRefused):
        run_pilot(tmp_path, monkeypatch, out)
    assert not (real / "pilot-stream.json").exists()


def test_pilot_artifact_fifo_no_hang(tmp_path, monkeypatch):
    out = tmp_path / "stream" / "pilot-stream.json"
    out.parent.mkdir(parents=True)
    os.mkfifo(out)
    outcome, value = assert_completes_within(lambda: run_pilot(tmp_path, monkeypatch, out))
    assert outcome == "raised"
    assert isinstance(value, (ec.OverwriteConflict, ec.SymlinkTargetRefused))


def test_pilot_artifact_existing_regular_replaced_regenerable(tmp_path, monkeypatch):
    out = tmp_path / "stream" / "pilot-stream.json"
    out.parent.mkdir(parents=True)
    out.write_bytes(b"stale-artifact")
    assert run_pilot(tmp_path, monkeypatch, out) == 0
    assert pin_of(out) == PILOT_ARTIFACT_PIN


def test_pilot_artifact_partial_write_injection_leaves_no_partial(tmp_path, monkeypatch):
    out = tmp_path / "stream" / "pilot-stream.json"

    def failing_replace(src, dst):
        if str(dst) == str(out):
            raise OSError("injected replace failure")
        return os.rename(src, dst)

    monkeypatch.setattr(os, "replace", failing_replace)
    with pytest.raises(OSError, match="injected"):
        run_pilot(tmp_path, monkeypatch, out)
    assert not out.exists()
