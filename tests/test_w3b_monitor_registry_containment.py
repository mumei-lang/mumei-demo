"""W3b containment tests — sigsum monitor report/state atomic replacement and
expected-digest registry contained append-dedup.

Monitor report/state are regenerable mutable operational output; the registry
is mutable append-only state. Fixtures use the in-process mock log — never a
live network acquisition.
"""
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))
import sigsum_monitor as sm  # noqa: E402
import sigsum_witness as sw  # noqa: E402
import test_sigsum_monitor as tm  # noqa: E402

SENTINEL = b"fake-test-sentinel-not-a-real-secret"
DIGEST_A = "ab" * 32
DIGEST_B = "cd" * 32


@pytest.fixture()
def scan_env(tmp_path):
    from scripts.sigsum_verify import sha256
    key = tm._key()
    leaf = tm._leaf_line(b"w3b-test-message", key)
    log = tm.MockMonitorLog([leaf])
    registry = tmp_path / "expected.txt"
    # the registry must list the leaf checksum we legitimately submitted,
    # otherwise the monitor correctly alerts on unexpected key usage
    registry.write_text(sha256(b"w3b-test-message").hex() + "\n")
    yield key, leaf, log, registry
    log.server.shutdown()


def run_monitor(log, key, registry, out, state, extra=()):
    argv = [
        "--log-url", log.url,
        "--public-key-hex", tm._raw(key).hex(),
        "--expected-digests", str(registry),
        "--output", str(out),
        "--state-file", str(state),
    ] + list(extra)
    return sm.main(argv)


# ---------- monitor clean writes ----------

def test_monitor_clean_report_and_state_exact(scan_env, tmp_path):
    key, leaf, log, registry = scan_env
    out, state = tmp_path / "report.json", tmp_path / "state.txt"
    rc = run_monitor(log, key, registry, out, state)
    assert rc == 0
    report = json.loads(out.read_text())
    assert report["schema"] == sm.MONITOR_SCHEMA
    assert report["scan"]["tree_size"] == 1
    assert state.read_text() == "1\n"


def test_monitor_rerun_atomic_replacement_intended(scan_env, tmp_path):
    key, leaf, log, registry = scan_env
    out, state = tmp_path / "report.json", tmp_path / "state.txt"
    assert run_monitor(log, key, registry, out, state) == 0
    first = out.read_bytes()
    # identical rerun: replaced atomically with same-shape bytes (scanned_at may differ)
    assert run_monitor(log, key, registry, out, state) == 0
    r1, r2 = json.loads(first), json.loads(out.read_bytes())
    r1.pop("scanned_at"); r2.pop("scanned_at")
    assert r1 == r2
    # differing rerun: stale differing content is replaced — intended mutable semantics
    out.write_bytes(b"stale-differing-content")
    assert run_monitor(log, key, registry, out, state) == 0
    assert json.loads(out.read_bytes())["schema"] == sm.MONITOR_SCHEMA


# ---------- monitor closure ----------

def test_monitor_report_symlink_victim_unchanged(scan_env, tmp_path):
    key, leaf, log, registry = scan_env
    victim = tmp_path / "victim.json"
    victim.write_bytes(SENTINEL)
    link = tmp_path / "report-link.json"
    link.symlink_to(victim)
    rc = run_monitor(log, key, registry, link, tmp_path / "state.txt")
    assert rc == 2, "write refusal must be operational failure, never success"
    assert victim.read_bytes() == SENTINEL


def test_monitor_report_differing_symlink_victim_unchanged(scan_env, tmp_path):
    key, leaf, log, registry = scan_env
    victim = tmp_path / "victim2.json"
    victim.write_bytes(b"different-bytes")
    link = tmp_path / "report-link2.json"
    link.symlink_to(victim)
    rc = run_monitor(log, key, registry, link, tmp_path / "state.txt")
    assert rc == 2
    assert victim.read_bytes() == b"different-bytes"


def test_monitor_report_parent_symlink_refused(scan_env, tmp_path):
    key, leaf, log, registry = scan_env
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "parent-link"
    link.symlink_to(real)
    rc = run_monitor(log, key, registry, link / "report.json", tmp_path / "state.txt")
    assert rc == 2
    assert not (real / "report.json").exists()


def test_monitor_report_fifo_no_open_no_hang(scan_env, tmp_path):
    key, leaf, log, registry = scan_env
    fifo = tmp_path / "report-fifo"
    os.mkfifo(fifo)
    rc = run_monitor(log, key, registry, fifo, tmp_path / "state.txt")
    assert rc == 2, "FIFO must never be opened — no hang, nonzero"


def test_monitor_state_symlink_victim_unchanged(scan_env, tmp_path):
    key, leaf, log, registry = scan_env
    victim = tmp_path / "state-victim.txt"
    victim.write_bytes(SENTINEL)
    link = tmp_path / "state-link.txt"
    link.symlink_to(victim)
    rc = run_monitor(log, key, registry, tmp_path / "report.json", link)
    assert rc == 2
    assert victim.read_bytes() == SENTINEL


def test_monitor_write_ordering_report_before_state(scan_env, tmp_path, monkeypatch):
    key, leaf, log, registry = scan_env
    out, state = tmp_path / "report.json", tmp_path / "state.txt"
    order = []
    real_replace = sm.atomic_replace_bytes

    def spy(path, data):
        order.append(Path(path).name)
        return real_replace(path, data)

    monkeypatch.setattr(sm, "atomic_replace_bytes", spy)
    assert run_monitor(log, key, registry, out, state) == 0
    assert order == ["report.json", "state.txt"], "report must be written before the state checkpoint"


def test_monitor_state_failure_after_report_is_nonzero(scan_env, tmp_path):
    """Report succeeds but state write refused: scan must still be nonzero —
    partial output success is never reported as success."""
    key, leaf, log, registry = scan_env
    victim = tmp_path / "state-victim2.txt"
    victim.write_bytes(SENTINEL)
    link = tmp_path / "state-link2.txt"
    link.symlink_to(victim)
    rc = run_monitor(log, key, registry, tmp_path / "report.json", link)
    assert rc == 2
    assert (tmp_path / "report.json").exists(), "report write already happened — ordering evidence"


def test_monitor_write_refusal_leaves_no_temp_residue(scan_env, tmp_path):
    key, leaf, log, registry = scan_env
    victim = tmp_path / "victim3.json"
    victim.write_bytes(SENTINEL)
    link = tmp_path / "report-link3.json"
    link.symlink_to(victim)
    run_monitor(log, key, registry, link, tmp_path / "state.txt")
    residue = [n for n in (p.name for p in tmp_path.iterdir()) if "tmp-containment" in n]
    assert residue == [], residue


# ---------- URL hardening ----------

@pytest.mark.parametrize("evil", [
    "http://user:pw@127.0.0.1:9/x",
    "http://127.0.0.1:9/x?token=abc",
    "http://127.0.0.1:9/x#frag",
])
def test_monitor_url_credential_parts_rejected(scan_env, tmp_path, capsys, evil):
    key, leaf, log, registry = scan_env
    argv = [
        "--log-url", evil,
        "--public-key-hex", tm._raw(key).hex(),
        "--expected-digests", str(registry),
        "--output", str(tmp_path / "report.json"),
    ]
    rc = sm.main(argv)
    assert rc == 3, "credential-shaped URL rejected before network/write"
    captured = capsys.readouterr()
    assert "user:pw" not in captured.err and "token=abc" not in captured.err
    assert not (tmp_path / "report.json").exists()


def test_monitor_url_sentinel_nonexposure(scan_env, tmp_path, capsys):
    key, leaf, log, registry = scan_env
    evil = "http://user:SECRET-SENTINEL@127.0.0.1:9/x"
    argv = ["--log-url", evil, "--public-key-hex", tm._raw(key).hex(), "--expected-digests", str(registry)]
    sm.main(argv)
    captured = capsys.readouterr()
    assert "SECRET-SENTINEL" not in captured.out + captured.err


# ---------- registry append-dedup ----------

HEADER = (
    "# sigsum expected-digest registry: checksums of leaves this operator\n"
    "# legitimately submitted. The key-usage monitor alerts on any leaf\n"
    "# carrying our key hash that is not listed here.\n"
)


def test_registry_new_file_header_exact(tmp_path):
    reg = tmp_path / "reg.txt"
    sw.register_expected_digest(reg, DIGEST_A)
    assert reg.read_text() == HEADER + DIGEST_A + "\n"


def test_registry_first_append_then_second_distinct(tmp_path):
    reg = tmp_path / "reg.txt"
    sw.register_expected_digest(reg, DIGEST_A)
    sw.register_expected_digest(reg, DIGEST_B)
    assert reg.read_text() == HEADER + DIGEST_A + "\n" + DIGEST_B + "\n"


def test_registry_duplicate_noop_exact_bytes(tmp_path):
    reg = tmp_path / "reg.txt"
    sw.register_expected_digest(reg, DIGEST_A)
    sw.register_expected_digest(reg, DIGEST_B)
    before = reg.read_bytes()
    sw.register_expected_digest(reg, DIGEST_A)
    sw.register_expected_digest(reg, DIGEST_A.upper())
    assert reg.read_bytes() == before, "duplicate (even case-varied) must be a no-op"


def test_registry_case_normalization_lowercase(tmp_path):
    reg = tmp_path / "reg.txt"
    sw.register_expected_digest(reg, DIGEST_A.upper())
    assert DIGEST_A + "\n" in reg.read_text()


def test_registry_symlink_target_zero_write(tmp_path):
    victim = tmp_path / "victim.txt"
    victim.write_bytes(SENTINEL)
    link = tmp_path / "reg-link.txt"
    link.symlink_to(victim)
    with pytest.raises(Exception):
        sw.register_expected_digest(link, DIGEST_A)
    assert victim.read_bytes() == SENTINEL


def test_registry_parent_symlink_refused(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "parent-link"
    link.symlink_to(real)
    with pytest.raises(Exception):
        sw.register_expected_digest(link / "reg.txt", DIGEST_A)
    assert not (real / "reg.txt").exists()


def test_registry_fifo_no_open_no_hang(tmp_path):
    fifo = tmp_path / "reg-fifo"
    os.mkfifo(fifo)
    with pytest.raises(Exception):
        sw.register_expected_digest(fifo, DIGEST_A)
    assert fifo.exists() and not fifo.is_file()


def test_registry_no_temp_residue(tmp_path):
    reg = tmp_path / "reg.txt"
    sw.register_expected_digest(reg, DIGEST_A)
    residue = [n for n in (p.name for p in tmp_path.iterdir()) if "tmp-containment" in n]
    assert residue == []


def test_registry_append_dedup_helper_direct(tmp_path):
    import evidence_containment as ec
    reg = tmp_path / "reg.txt"
    assert ec.append_line_dedup(reg, DIGEST_A, header_lines=["# h"]) == "created"
    assert ec.append_line_dedup(reg, DIGEST_B) == "appended"
    assert ec.append_line_dedup(reg, DIGEST_A) == "duplicate"
    assert reg.read_text() == "# h\n" + DIGEST_A + "\n" + DIGEST_B + "\n"


# ---------- registry short-write + empty-file semantics (#863 review) ----------

def test_registry_short_write_never_reported_as_success(tmp_path):
    """RLIMIT_FSIZE caps the append mid-line: the helper must raise — never
    return success with a truncated partial line silently landing. Resource
    limits are restored in all paths."""
    import resource
    import evidence_containment as ec
    reg = tmp_path / "reg.txt"
    soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
    resource.setrlimit(resource.RLIMIT_FSIZE, (7, hard))
    try:
        with pytest.raises(OSError):
            ec.append_line_dedup(reg, DIGEST_A)
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, (soft, hard))
    assert reg.stat().st_size <= 7, "only partial bytes may physically land — but success was never claimed"


def test_registry_preexisting_empty_file_no_header_legacy_exact(tmp_path):
    """legacy semantics: header only for an ABSENT file. A pre-existing empty
    file receives the digest line only — byte-exact with the legacy writer."""
    import evidence_containment as ec
    reg = tmp_path / "empty.txt"
    reg.write_bytes(b"")
    result = ec.append_line_dedup(reg, DIGEST_A, header_lines=["# h1", "# h2"])
    assert result == "appended"
    assert reg.read_bytes() == (DIGEST_A + "\n").encode(), "65 bytes, no retroactive header — legacy exact"


def test_registry_absent_file_gets_header(tmp_path):
    import evidence_containment as ec
    reg = tmp_path / "fresh.txt"
    result = ec.append_line_dedup(reg, DIGEST_A, header_lines=["# h1", "# h2"])
    assert result == "created"
    assert reg.read_text().startswith("# h1\n# h2\n")


def test_registry_witness_register_empty_existing_byte_exact(tmp_path):
    """end-to-end through register_expected_digest: pre-existing empty registry
    file receives exactly digest+newline — matching the legacy writer."""
    reg = tmp_path / "reg.txt"
    reg.write_bytes(b"")
    sw.register_expected_digest(reg, DIGEST_A)
    assert reg.read_bytes() == (DIGEST_A + "\n").encode()


def test_registry_write_loop_completes_multiwrite_payload(tmp_path):
    """the payload is fully written even when os.write returns short counts —
    simulated by a small RLIMIT_FSIZE retry loop is impractical; instead assert
    a large multi-line payload lands completely."""
    import evidence_containment as ec
    reg = tmp_path / "reg.txt"
    for digest in [f"{i:064x}" for i in range(40)]:
        assert ec.append_line_dedup(reg, digest) in ("created", "appended")
    lines = [l for l in reg.read_text().splitlines() if l.strip()]
    assert len(lines) == 40
    assert all(len(l) == 64 for l in lines)
