"""W3a immutable witness writer containment tests.

sigsum/tsa witness artifacts (proof, token, metadata) are immutable externally
anchored witness evidence written via write_bytes_once_or_identical: identical
regeneration tolerated, differing pre-existing bytes conflict, pre-planted
symlink/nonregular contamination refused before any byte is written. The
sigsum degraded-never-fails API converts containment refusals into acquisition
degradation notes. Byte-exact migration proof uses fixed in-memory payloads,
frozen time and deterministic keys — never live acquisition.
"""
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts import sigsum_witness, tsa_witness

CHAIN_HEAD = "ab" * 32
SEED = "cd" * 32
LOGKEY = "ef" * 32
SIG_URL = "http://127.0.0.1:9999"
TSA_URL = "http://tsa.example.invalid"
FIXED_PROOF = (
    "version=2\nlog=" + "11" * 32 + "\nleaf=" + "22" * 32 + " " + "33" * 64
    + "\n\nsize=1\nroot_hash=" + "44" * 32 + "\nsignature=" + "55" * 64
    + "\n\ncosignature=" + "66" * 32 + " 1796160000 " + "77" * 64 + "\n\nleaf_index=0\n"
)
FIXED_TOKEN = bytes(range(256)) * 2
SENTINEL = "w3a-test-sentinel-not-a-real-credential"

# Golden digests captured from the pre-migration legacy writers with the same
# fixed payload/time/key inputs (byte-exact migration proof).
GOLDEN = {
    "sigsum-proof.txt": ("52b28f1961dce1f9a28ceb098baeb307d44091e9139b75446a96e79e7c27378e", 732),
    "sigsum-witness.json": ("d71ea4881199c34a77fb5c77d87e6d25703d2b7dacb51732c7863d7029a9fcbe", 552),
    "tsa-witness.json": ("cddcd1c3604eb7f119538ce06b06932a8ccbbd867f474fccc56d53d233b1e78e", 352),
    "tsa-witness.tsr": ("110009dcee21620b166f3abfecb5eff7a873be729d1c2d53822e7acc5f34eb9b", 512),
}


def freeze_gmtime(monkeypatch):
    st = time.struct_time((2026, 1, 2, 3, 4, 5, 0, 0, 0))
    monkeypatch.setattr(time, "gmtime", lambda *a: st)


@pytest.fixture
def sigsum_env(monkeypatch):
    monkeypatch.setenv("MUMEI_DEMO_SIGSUM_KEY", SEED)
    monkeypatch.setenv("MUMEI_DEMO_SIGSUM_LOG_KEY", LOGKEY)
    monkeypatch.setenv("MUMEI_DEMO_SIGSUM_LOG_URL", SIG_URL)
    monkeypatch.setattr(sigsum_witness, "submit_and_collect", lambda *a, **k: ("complete", FIXED_PROOF))
    freeze_gmtime(monkeypatch)
    # redirect the shared registry away from any operator file
    monkeypatch.delenv("MUMEI_DEMO_SIGSUM_REGISTRY", raising=False)


@pytest.fixture
def tsa_env(monkeypatch):
    monkeypatch.setenv("MUMEI_DEMO_TSA_URL", TSA_URL)
    monkeypatch.setattr(tsa_witness, "request_token", lambda chain_head, url: FIXED_TOKEN)
    freeze_gmtime(monkeypatch)


# ---------------------------------------------------------------- clean writes

def test_sigsum_clean_write_exact_bytes(tmp_path, sigsum_env):
    sigsum_witness.attempt_witness(CHAIN_HEAD, tmp_path)
    proof = tmp_path / "sigsum-proof.txt"
    meta = tmp_path / "sigsum-witness.json"
    assert proof.read_bytes() == FIXED_PROOF.encode()
    sha, size = GOLDEN["sigsum-proof.txt"]
    assert hashlib.sha256(proof.read_bytes()).hexdigest() == sha and len(proof.read_bytes()) == size
    sha, size = GOLDEN["sigsum-witness.json"]
    assert hashlib.sha256(meta.read_bytes()).hexdigest() == sha and len(meta.read_bytes()) == size


def test_tsa_clean_write_exact_bytes(tmp_path, tsa_env):
    assert tsa_witness.attempt_witness(CHAIN_HEAD, tmp_path) is True
    token = tmp_path / "tsa-witness.tsr"
    meta = tmp_path / "tsa-witness.json"
    assert token.read_bytes() == FIXED_TOKEN
    for name in ("tsa-witness.tsr", "tsa-witness.json"):
        sha, size = GOLDEN[name]
        data = (tmp_path / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == sha and len(data) == size


# ------------------------------------------------------- identical / differing

def test_sigsum_identical_rerun_tolerated(tmp_path, sigsum_env):
    sigsum_witness.attempt_witness(CHAIN_HEAD, tmp_path)
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    sigsum_witness.attempt_witness(CHAIN_HEAD, tmp_path)  # must not raise/print conflict
    after = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    assert before == after


def test_tsa_identical_rerun_tolerated(tmp_path, tsa_env):
    assert tsa_witness.attempt_witness(CHAIN_HEAD, tmp_path) is True
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    assert tsa_witness.attempt_witness(CHAIN_HEAD, tmp_path) is True
    assert before == {p.name: p.read_bytes() for p in tmp_path.iterdir()}


def test_sigsum_differing_preexisting_conflict_unchanged(tmp_path, sigsum_env, capsys):
    proof = tmp_path / "sigsum-proof.txt"
    proof.write_text("different witness content\n")
    before = proof.read_bytes()
    sigsum_witness.attempt_witness(CHAIN_HEAD, tmp_path)
    assert proof.read_bytes() == before
    assert "degraded" in capsys.readouterr().out


def test_tsa_differing_preexisting_conflict_unchanged(tmp_path, tsa_env):
    token = tmp_path / "tsa-witness.tsr"
    token.write_bytes(b"different token bytes")
    before = token.read_bytes()
    result = tsa_witness.attempt_witness(CHAIN_HEAD, tmp_path)
    assert result is False
    assert token.read_bytes() == before


# ------------------------------------------------------------- victim symlinks

@pytest.mark.parametrize("writer", ["sigsum", "tsa"])
@pytest.mark.parametrize("identical", [True, False], ids=["byte-identical", "differing"])
def test_outside_victim_symlink_refused_unchanged(tmp_path, monkeypatch, writer, identical, sigsum_env, tsa_env):
    victim = tmp_path / "victim.bin"
    out = tmp_path / "out"
    out.mkdir()
    if writer == "sigsum":
        target_name = "sigsum-proof.txt"
        payload = FIXED_PROOF.encode()
    else:
        target_name = "tsa-witness.tsr"
        payload = FIXED_TOKEN
    if identical:
        victim.write_bytes(payload)
    else:
        victim.write_bytes(b"victim content " * 4)
    before = victim.read_bytes()
    (out / target_name).symlink_to(victim)
    if writer == "sigsum":
        sigsum_witness.attempt_witness(CHAIN_HEAD, out)
    else:
        tsa_witness.attempt_witness(CHAIN_HEAD, out)
    assert victim.read_bytes() == before
    assert (out / target_name).is_symlink()  # never followed, never replaced


# -------------------------------------------------------------- parent symlink

def test_sigsum_metadata_parent_symlink_refused(tmp_path, sigsum_env):
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real)
    sigsum_witness.attempt_witness(CHAIN_HEAD, link)
    assert list(real.iterdir()) == []


def test_tsa_parent_symlink_refused(tmp_path, tsa_env):
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real)
    result = tsa_witness.attempt_witness(CHAIN_HEAD, link)
    assert result is False
    assert list(real.iterdir()) == []


# ------------------------------------------------------------ FIFO / directory

def test_tsa_token_fifo_refused_no_hang(tmp_path, tsa_env):
    os.mkfifo(tmp_path / "tsa-witness.tsr")
    result = tsa_witness.attempt_witness(CHAIN_HEAD, tmp_path)  # must return promptly
    assert result is False
    assert not (tmp_path / "tsa-witness.tsr").is_file()


def test_sigsum_proof_fifo_refused_no_hang(tmp_path, sigsum_env, capsys):
    os.mkfifo(tmp_path / "sigsum-proof.txt")
    sigsum_witness.attempt_witness(CHAIN_HEAD, tmp_path)
    assert "degraded" in capsys.readouterr().out
    assert not (tmp_path / "sigsum-proof.txt").is_file()


def test_tsa_token_directory_refused(tmp_path, tsa_env):
    (tmp_path / "tsa-witness.tsr").mkdir()
    result = tsa_witness.attempt_witness(CHAIN_HEAD, tmp_path)
    assert result is False
    assert list((tmp_path / "tsa-witness.tsr").iterdir()) == []


def test_sigsum_proof_directory_refused(tmp_path, sigsum_env):
    (tmp_path / "sigsum-proof.txt").mkdir()
    sigsum_witness.attempt_witness(CHAIN_HEAD, tmp_path)
    assert list((tmp_path / "sigsum-proof.txt").iterdir()) == []


# --------------------------------------------------------------- degraded API

def test_sigsum_degraded_never_fails_on_containment_refusal(tmp_path, sigsum_env, capsys):
    """The never-fails acquisition API is preserved: a containment refusal
    surfaces as a degradation note, never as an escaping exception."""
    victim = tmp_path / "victim.bin"
    victim.write_bytes(b"do not touch")
    (tmp_path / "sigsum-proof.txt").symlink_to(victim)
    sigsum_witness.attempt_witness(CHAIN_HEAD, tmp_path)  # no raise
    assert victim.read_bytes() == b"do not touch"
    assert "degraded" in capsys.readouterr().out


def test_sigsum_no_exception_escape_on_differing_conflict(tmp_path, sigsum_env):
    (tmp_path / "sigsum-witness.json").write_text('{"different": true}\n')
    before = (tmp_path / "sigsum-witness.json").read_bytes()
    sigsum_witness.attempt_witness(CHAIN_HEAD, tmp_path)  # no raise
    assert (tmp_path / "sigsum-witness.json").read_bytes() == before


# ----------------------------------------------------------------- no residue

def test_no_tmp_containment_residue_on_refusal(tmp_path, sigsum_env):
    victim = tmp_path / "victim.bin"
    victim.write_bytes(b"do not touch")
    (tmp_path / "sigsum-proof.txt").symlink_to(victim)
    sigsum_witness.attempt_witness(CHAIN_HEAD, tmp_path)
    residue = [p for p in tmp_path.iterdir() if ".tmp-containment" in p.name]
    assert residue == []


# -------------------------------------------------------------- URL hardening

@pytest.mark.parametrize("bad_url", [
    f"http://user:{SENTINEL}@127.0.0.1:9999",
    f"http://127.0.0.1:9999?token={SENTINEL}",
    f"http://127.0.0.1:9999#{SENTINEL}",
], ids=["userinfo", "query", "fragment"])
def test_sigsum_url_credential_parts_degraded_before_network(tmp_path, monkeypatch, capsys, bad_url):
    monkeypatch.setenv("MUMEI_DEMO_SIGSUM_KEY", SEED)
    monkeypatch.setenv("MUMEI_DEMO_SIGSUM_LOG_KEY", LOGKEY)
    monkeypatch.setenv("MUMEI_DEMO_SIGSUM_LOG_URL", bad_url)
    monkeypatch.delenv("MUMEI_DEMO_SIGSUM_REGISTRY", raising=False)
    calls = []
    monkeypatch.setattr(sigsum_witness, "_post", lambda *a, **k: calls.append(1) or (200, ""))
    monkeypatch.setattr(sigsum_witness, "_get", lambda *a, **k: calls.append(1) or "")
    sigsum_witness.attempt_witness(CHAIN_HEAD, tmp_path)
    captured = capsys.readouterr()
    assert "degraded" in captured.out
    assert calls == []  # zero network use
    assert SENTINEL not in captured.out and SENTINEL not in captured.err
    for p in tmp_path.iterdir():
        assert SENTINEL not in p.read_bytes().decode("utf-8", errors="replace")


@pytest.mark.parametrize("bad_url", [
    f"http://user:{SENTINEL}@tsa.example.invalid",
    f"http://tsa.example.invalid?key={SENTINEL}",
    f"http://tsa.example.invalid#{SENTINEL}",
], ids=["userinfo", "query", "fragment"])
def test_tsa_url_credential_parts_degraded_before_network(tmp_path, monkeypatch, capsys, bad_url):
    monkeypatch.setenv("MUMEI_DEMO_TSA_URL", bad_url)
    result = tsa_witness.attempt_witness(CHAIN_HEAD, tmp_path)
    assert result is False
    captured = capsys.readouterr()
    assert SENTINEL not in captured.out and SENTINEL not in captured.err
    assert list(tmp_path.iterdir()) == []


def test_url_hardening_unit():
    assert sigsum_witness.url_has_credential_parts("http://user:pw@host")
    assert sigsum_witness.url_has_credential_parts("http://host?q=1")
    assert sigsum_witness.url_has_credential_parts("http://host#f")
    assert not sigsum_witness.url_has_credential_parts("http://host:8080/path")
    assert tsa_witness.url_has_credential_parts("http://user@host")
    assert not tsa_witness.url_has_credential_parts("http://timestamp.digicert.com")


# ------------------------------------------------------------- nonvacuity

def test_nonvacuity_naive_write_would_clobber_victim(tmp_path):
    victim = tmp_path / "victim.bin"
    victim.write_bytes(b"original victim bytes")
    link = tmp_path / "sigsum-proof.txt"
    link.symlink_to(victim)
    # naive write_text follows the symlink and clobbers the victim — the
    # strict containment is what refuses, not some incidental test property
    link.write_text("clobbered\n")
    assert victim.read_bytes() == b"clobbered\n"
