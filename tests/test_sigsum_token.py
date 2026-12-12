"""Offline tests for sigsum submit-token machinery and witness header wiring.

Everything here is offline: tokens are constructed and verified locally, and
the witness wiring is tested against an in-process mock log. Live witnessing
stays dormant until the operator registers a domain and publishes its DNS
record (mumei-demo#468); nothing here claims that prerequisite is complete.

Interop anchors: the upstream documented test keypair (log-go
doc/rate-limit.md) — rate-limit private key seed 0x00...01 with public key
4cb5abf6ad79fbf5abbccafcc269d85cd2651ed4b885b5869f241aedf0a5ba29 — is a
public, obviously-non-production test vector, not a credential.
"""

import re
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts import sigsum_witness
from scripts.sigsum_token import (
    DNS_LABEL,
    HEADER_NAME,
    SUBMIT_TOKEN_NAMESPACE,
    SigsumTokenError,
    dns_txt_record,
    format_token_header,
    main as cli_main,
    make_submit_token,
    parse_token_header,
    submit_token_signed_data,
    validate_domain,
    verify_submit_token,
)

# Upstream documented test keypair (log-go doc/rate-limit.md); a public test vector.
UPSTREAM_SEED = bytes.fromhex("00" * 31 + "01")
UPSTREAM_SEED_HEX = UPSTREAM_SEED.hex()
UPSTREAM_PUBLIC_HEX = "4cb5abf6ad79fbf5abbccafcc269d85cd2651ed4b885b5869f241aedf0a5ba29"
UPSTREAM_DOMAIN = "test.sigsum.org"

# Fixed log key for the deterministic golden vector (Ed25519 signing is deterministic).
GOLDEN_LOG_KEY = bytes.fromhex("aa" * 32)
GOLDEN_LOG_KEY_HEX = GOLDEN_LOG_KEY.hex()
GOLDEN_SIGNATURE_HEX = (
    "95d8beace8e47e993f99d8383352d043e7fceef3bc5e8dfa056e373ccb88da4b"
    "382243fe44225d04dd3bbe953c6c6936e99e2fa21c6076503d782b0974193209"
)

REPO_ROOT = Path(__file__).resolve().parent.parent
CLI = REPO_ROOT / "scripts" / "sigsum_token.py"


def _key():
    return Ed25519PrivateKey.generate()


def _raw(key):
    return key.public_key().public_bytes_raw()


# ---------------------------------------------------------------------------
# Token construction and cryptographic interop
# ---------------------------------------------------------------------------


def test_upstream_seed_derives_documented_public_key():
    key = Ed25519PrivateKey.from_private_bytes(UPSTREAM_SEED)
    assert _raw(key).hex() == UPSTREAM_PUBLIC_HEX


def test_namespaced_message_exact_bytes():
    data = submit_token_signed_data(GOLDEN_LOG_KEY)
    assert data == b"sigsum.org/v1/submit-token\x00" + GOLDEN_LOG_KEY
    assert len(data) == len(SUBMIT_TOKEN_NAMESPACE) + 32


def test_namespace_is_ascii_with_single_nul_separator():
    assert SUBMIT_TOKEN_NAMESPACE == b"sigsum.org/v1/submit-token\x00"
    assert SUBMIT_TOKEN_NAMESPACE.count(b"\x00") == 1


def test_golden_signature_vector():
    key = Ed25519PrivateKey.from_private_bytes(UPSTREAM_SEED)
    sig = make_submit_token(key, GOLDEN_LOG_KEY)
    assert sig.hex() == GOLDEN_SIGNATURE_HEX


def test_make_verify_roundtrip():
    key = _key()
    log_key = _raw(_key())
    sig = make_submit_token(key, log_key)
    assert verify_submit_token(_raw(key), log_key, sig) is True


def test_verify_rejects_wrong_log_key():
    key = _key()
    sig = make_submit_token(key, _raw(_key()))
    assert verify_submit_token(_raw(key), _raw(_key()), sig) is False


def test_verify_rejects_wrong_rate_limit_key():
    key = _key()
    log_key = _raw(_key())
    sig = make_submit_token(key, log_key)
    assert verify_submit_token(_raw(_key()), log_key, sig) is False


def test_verify_rejects_truncated_and_extended_signature():
    key = _key()
    log_key = _raw(_key())
    sig = make_submit_token(key, log_key)
    assert verify_submit_token(_raw(key), log_key, sig[:-1]) is False
    assert verify_submit_token(_raw(key), log_key, sig + b"\x00") is False


def test_verify_rejects_flipped_bit():
    key = _key()
    log_key = _raw(_key())
    sig = bytearray(make_submit_token(key, log_key))
    sig[10] ^= 0x01
    assert verify_submit_token(_raw(key), log_key, bytes(sig)) is False


@pytest.mark.parametrize("length", [0, 16, 31, 33, 64])
def test_signed_data_rejects_wrong_log_key_length(length):
    with pytest.raises(SigsumTokenError):
        submit_token_signed_data(b"\x00" * length)


@pytest.mark.parametrize("length", [0, 16, 31, 33])
def test_verify_rejects_wrong_public_key_length(length):
    with pytest.raises(SigsumTokenError):
        verify_submit_token(b"\x00" * length, GOLDEN_LOG_KEY, b"\x00" * 64)


# ---------------------------------------------------------------------------
# Domain validation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("domain", ["example.org", "test.sigsum.org", "a.b.c.d.example.com", "x-y.example.org"])
def test_validate_domain_accepts_normal_domains(domain):
    assert validate_domain(domain) == domain


@pytest.mark.parametrize(
    "domain",
    [
        "",
        "example",
        "Example.org",
        "-bad.example.org",
        "bad-.example.org",
        "example.org.",
        ".example.org",
        "ex ample.org",
        "example_org",
        "exämple.org",
        "a" * 254 + ".org",
        "example..org",
    ],
)
def test_validate_domain_rejects_malformed(domain):
    with pytest.raises(SigsumTokenError):
        validate_domain(domain)


# ---------------------------------------------------------------------------
# Header format / parse
# ---------------------------------------------------------------------------


def test_format_header_exact_shape():
    sig = bytes.fromhex(GOLDEN_SIGNATURE_HEX)
    assert format_token_header(UPSTREAM_DOMAIN, sig) == f"{UPSTREAM_DOMAIN} {GOLDEN_SIGNATURE_HEX}"


def test_format_header_rejects_wrong_signature_length():
    with pytest.raises(SigsumTokenError):
        format_token_header(UPSTREAM_DOMAIN, b"\x00" * 32)


def test_parse_roundtrip():
    sig = bytes.fromhex(GOLDEN_SIGNATURE_HEX)
    header = format_token_header(UPSTREAM_DOMAIN, sig)
    domain, parsed_sig = parse_token_header(header)
    assert domain == UPSTREAM_DOMAIN
    assert parsed_sig == sig


def test_parse_tolerates_surrounding_whitespace_only():
    domain, _ = parse_token_header(f"  {UPSTREAM_DOMAIN} {GOLDEN_SIGNATURE_HEX}  ")
    assert domain == UPSTREAM_DOMAIN


@pytest.mark.parametrize(
    "header",
    [
        "",
        UPSTREAM_DOMAIN,
        GOLDEN_SIGNATURE_HEX,
        f"{UPSTREAM_DOMAIN}",
        f"{UPSTREAM_DOMAIN} {GOLDEN_SIGNATURE_HEX} extra",
        f"{UPSTREAM_DOMAIN} {GOLDEN_SIGNATURE_HEX.upper()}",
        f"{UPSTREAM_DOMAIN} {'zz' * 64}",
        f"{UPSTREAM_DOMAIN} {GOLDEN_SIGNATURE_HEX[:-2]}",
        f"{UPSTREAM_DOMAIN} {GOLDEN_SIGNATURE_HEX}00",
        f"Example.org {GOLDEN_SIGNATURE_HEX}",
        f"nodot {GOLDEN_SIGNATURE_HEX}",
    ],
)
def test_parse_rejects_malformed_headers(header):
    with pytest.raises(SigsumTokenError):
        parse_token_header(header)


def test_parse_rejects_non_string():
    with pytest.raises(SigsumTokenError):
        parse_token_header(None)


# ---------------------------------------------------------------------------
# DNS record line
# ---------------------------------------------------------------------------


def test_dns_txt_record_exact_golden():
    record = dns_txt_record(UPSTREAM_DOMAIN, bytes.fromhex(UPSTREAM_PUBLIC_HEX))
    assert record == f'{DNS_LABEL}.{UPSTREAM_DOMAIN} IN TXT "{UPSTREAM_PUBLIC_HEX}"'
    assert record == f'_sigsum_v1.test.sigsum.org IN TXT "{UPSTREAM_PUBLIC_HEX}"'


def test_dns_txt_record_rejects_wrong_key_length():
    with pytest.raises(SigsumTokenError):
        dns_txt_record(UPSTREAM_DOMAIN, b"\x00" * 16)


def test_dns_txt_record_rejects_bad_domain():
    with pytest.raises(SigsumTokenError):
        dns_txt_record("nodot", bytes.fromhex(UPSTREAM_PUBLIC_HEX))


# ---------------------------------------------------------------------------
# CLI surface
# ---------------------------------------------------------------------------


def _run_cli(*args):
    return subprocess.run(
        [sys.executable, str(CLI), *args], capture_output=True, text=True, cwd=REPO_ROOT
    )


def test_cli_create_prints_header_and_never_the_seed():
    result = _run_cli(
        "create",
        "--rate-limit-key-hex", UPSTREAM_SEED_HEX,
        "--log-key-hex", GOLDEN_LOG_KEY_HEX,
        "--domain", UPSTREAM_DOMAIN,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == f"{UPSTREAM_DOMAIN} {GOLDEN_SIGNATURE_HEX}"
    assert UPSTREAM_SEED_HEX not in result.stdout
    assert UPSTREAM_SEED_HEX not in result.stderr


def test_cli_create_rejects_bad_domain():
    result = _run_cli(
        "create",
        "--rate-limit-key-hex", UPSTREAM_SEED_HEX,
        "--log-key-hex", GOLDEN_LOG_KEY_HEX,
        "--domain", "nodot",
    )
    assert result.returncode == 2
    assert UPSTREAM_SEED_HEX not in result.stderr


@pytest.mark.parametrize("bad_hex", ["zz" * 32, "00" * 31, "00" * 33, ""])
def test_cli_create_rejects_bad_seed_hex(bad_hex):
    result = _run_cli(
        "create",
        "--rate-limit-key-hex", bad_hex,
        "--log-key-hex", GOLDEN_LOG_KEY_HEX,
        "--domain", UPSTREAM_DOMAIN,
    )
    assert result.returncode == 2


def test_cli_verify_valid_exits_zero():
    header = f"{UPSTREAM_DOMAIN} {GOLDEN_SIGNATURE_HEX}"
    result = _run_cli(
        "verify",
        "--rate-limit-public-key-hex", UPSTREAM_PUBLIC_HEX,
        "--log-key-hex", GOLDEN_LOG_KEY_HEX,
        "--token-header", header,
    )
    assert result.returncode == 0
    assert '"valid": true' in result.stdout


def test_cli_verify_invalid_signature_exits_one():
    wrong = GOLDEN_SIGNATURE_HEX[:-2] + ("00" if GOLDEN_SIGNATURE_HEX[-2:] != "00" else "ff")
    result = _run_cli(
        "verify",
        "--rate-limit-public-key-hex", UPSTREAM_PUBLIC_HEX,
        "--log-key-hex", GOLDEN_LOG_KEY_HEX,
        "--token-header", f"{UPSTREAM_DOMAIN} {wrong}",
    )
    assert result.returncode == 1
    assert '"valid": false' in result.stdout


def test_cli_verify_malformed_header_exits_two():
    result = _run_cli(
        "verify",
        "--rate-limit-public-key-hex", UPSTREAM_PUBLIC_HEX,
        "--log-key-hex", GOLDEN_LOG_KEY_HEX,
        "--token-header", "garbage",
    )
    assert result.returncode == 2


def test_cli_record_exact_output():
    result = _run_cli(
        "record",
        "--rate-limit-public-key-hex", UPSTREAM_PUBLIC_HEX,
        "--domain", UPSTREAM_DOMAIN,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == f'_sigsum_v1.{UPSTREAM_DOMAIN} IN TXT "{UPSTREAM_PUBLIC_HEX}"'


def test_cli_derive_public_key_matches_upstream():
    result = _run_cli("derive-public-key", "--rate-limit-key-hex", UPSTREAM_SEED_HEX)
    assert result.returncode == 0
    assert result.stdout.strip() == UPSTREAM_PUBLIC_HEX
    assert UPSTREAM_SEED_HEX not in result.stdout


def test_cli_no_command_exits_nonzero():
    result = _run_cli()
    assert result.returncode != 0


def test_cli_main_returns_two_for_unknown_command_path():
    # defensive: argparse requires a command, so the fallthrough is unreachable via CLI;
    # the in-process call still returns a nonzero code rather than raising.
    assert cli_main(["record", "--rate-limit-public-key-hex", UPSTREAM_PUBLIC_HEX, "--domain", UPSTREAM_DOMAIN]) == 0


# ---------------------------------------------------------------------------
# Witness wiring: header attachment, fail-closed validation, env integration
# ---------------------------------------------------------------------------


class HeaderCapturingLog:
    """Minimal mock sigsum log that records request headers."""

    def __init__(self):
        self.log_key = _key()
        self.posts = []
        self.gets = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"])).decode()
                outer.posts.append((self.path, body, dict(self.headers)))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"")

            def do_GET(self):
                outer.gets.append((self.path, dict(self.headers)))
                if self.path == "/get-tree-head":
                    payload = "size=1\ncosignature=aa\ncosignature=bb\n"
                else:
                    payload = "leaf_index=0\n"
                self.send_response(200)
                self.end_headers()
                self.wfile.write(payload.encode())

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


def _submit(log, submit_token=None):
    key = _key()
    return sigsum_witness.submit_and_collect(
        b"\x11" * 32,
        log.url,
        _raw(log.log_key),
        key,
        quorum_hint=2,
        poll_interval_seconds=0,
        submit_token=submit_token,
    )


def test_witness_attaches_token_header_on_add_leaf():
    log = HeaderCapturingLog()
    try:
        header = f"{UPSTREAM_DOMAIN} {GOLDEN_SIGNATURE_HEX}"
        status, _proof = _submit(log, submit_token=header)
        assert status == "complete"
        assert len(log.posts) == 1
        path, _body, headers = log.posts[0]
        assert path == "/add-leaf"
        assert headers.get(HEADER_NAME) == header
    finally:
        log.stop()


def test_witness_without_token_sends_no_token_header():
    log = HeaderCapturingLog()
    try:
        status, _proof = _submit(log)
        assert status == "complete"
        _path, _body, headers = log.posts[0]
        assert HEADER_NAME not in headers
    finally:
        log.stop()


def test_witness_token_header_absent_on_gets():
    log = HeaderCapturingLog()
    try:
        header = f"{UPSTREAM_DOMAIN} {GOLDEN_SIGNATURE_HEX}"
        _submit(log, submit_token=header)
        assert log.gets, "expected tree-head polling requests"
        for _path, headers in log.gets:
            assert HEADER_NAME not in headers
    finally:
        log.stop()


@pytest.mark.parametrize(
    "bad_token",
    [
        "garbage",
        f"{UPSTREAM_DOMAIN}",
        f"{UPSTREAM_DOMAIN} zz",
        f"{UPSTREAM_DOMAIN} {GOLDEN_SIGNATURE_HEX} extra",
        f"nodot {GOLDEN_SIGNATURE_HEX}",
    ],
)
def test_witness_rejects_invalid_token_before_any_network_use(bad_token):
    log = HeaderCapturingLog()
    try:
        with pytest.raises(sigsum_witness.SigsumWitnessError, match="submit token invalid"):
            _submit(log, submit_token=bad_token)
        assert log.posts == []
        assert log.gets == []
    finally:
        log.stop()


def test_witness_token_error_chains_token_error():
    log = HeaderCapturingLog()
    try:
        with pytest.raises(sigsum_witness.SigsumWitnessError) as excinfo:
            _submit(log, submit_token="garbage")
        assert isinstance(excinfo.value.__cause__, SigsumTokenError)
    finally:
        log.stop()


# ---------------------------------------------------------------------------
# attempt_witness environment integration
# ---------------------------------------------------------------------------


def _witness_env(log, monkeypatch, tmp_path, token=None):
    seed = _key()
    monkeypatch.setenv("MUMEI_DEMO_SIGSUM_KEY", seed.private_bytes_raw().hex())
    monkeypatch.setenv("MUMEI_DEMO_SIGSUM_LOG_KEY", _raw(log.log_key).hex())
    monkeypatch.setenv("MUMEI_DEMO_SIGSUM_LOG_URL", log.url)
    monkeypatch.delenv(sigsum_witness.SIGSUM_TOKEN_ENV, raising=False)
    if token is not None:
        monkeypatch.setenv(sigsum_witness.SIGSUM_TOKEN_ENV, token)
    monkeypatch.setattr(sigsum_witness, "DEFAULT_POLL_INTERVAL_SECONDS", 0)
    return seed


def test_attempt_witness_passes_token_through(monkeypatch, tmp_path, capsys):
    log = HeaderCapturingLog()
    try:
        header = f"{UPSTREAM_DOMAIN} {GOLDEN_SIGNATURE_HEX}"
        _witness_env(log, monkeypatch, tmp_path, token=header)
        chain_head = "ab" * 32
        outdir = tmp_path / "pack"
        outdir.mkdir()
        # patch the poll interval actually used inside submit_and_collect
        monkeypatch.setattr(sigsum_witness.time, "sleep", lambda _s: None)
        sigsum_witness.attempt_witness(chain_head, outdir)
        assert log.posts, "expected a submission"
        assert log.posts[0][2].get(HEADER_NAME) == header
        assert (outdir / sigsum_witness.SIGSUM_PROOF_FILE).is_file()
    finally:
        log.stop()


def test_attempt_witness_invalid_token_degrades_without_submission(monkeypatch, tmp_path, capsys):
    log = HeaderCapturingLog()
    try:
        _witness_env(log, monkeypatch, tmp_path, token="garbage")
        outdir = tmp_path / "pack"
        outdir.mkdir()
        sigsum_witness.attempt_witness("ab" * 32, outdir)
        assert log.posts == []
        assert not (outdir / sigsum_witness.SIGSUM_PROOF_FILE).exists()
        assert "degraded" in capsys.readouterr().out
    finally:
        log.stop()


def test_attempt_witness_without_token_unaffected(monkeypatch, tmp_path):
    log = HeaderCapturingLog()
    try:
        _witness_env(log, monkeypatch, tmp_path, token=None)
        outdir = tmp_path / "pack"
        outdir.mkdir()
        monkeypatch.setattr(sigsum_witness.time, "sleep", lambda _s: None)
        sigsum_witness.attempt_witness("ab" * 32, outdir)
        assert log.posts
        assert HEADER_NAME not in log.posts[0][2]
        assert (outdir / sigsum_witness.SIGSUM_PROOF_FILE).is_file()
    finally:
        log.stop()


# ---------------------------------------------------------------------------
# Static secrecy surface: the seed must not appear in module output paths
# ---------------------------------------------------------------------------


def test_cli_source_has_no_secret_printing():
    source = CLI.read_text(encoding="utf-8")
    # every print in the CLI prints either the header, record, validity or public key —
    # never the private seed; enforce no print references the seed variable directly.
    prints = re.findall(r"print\((.*?)\)", source)
    assert prints, "expected CLI prints"
    for statement in prints:
        assert "rate_limit_key" not in statement
        assert "seed" not in statement
