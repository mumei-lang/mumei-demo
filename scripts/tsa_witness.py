"""RFC 3161 trusted-timestamp witness helpers (witnessing W3).

A TSA witness binds the chain head digest to a time claimed by an external
timestamping authority: the token proves the chain head existed no later
than the token's ``genTime``, assuming the named TSA's signing key and clock
(T2 named trust, documented in ``docs/CLOCK_AUTHENTICITY_POLICY.md``).
Honest limit: no fork resistance — the token says nothing about whether a
different history was published elsewhere. Acquisition is online; tokens are
self-contained and verified offline by the checker. Absence degrades the
time-authenticity grade, never fails.
"""

import os
import re
import subprocess
import tempfile
import urllib.request
from pathlib import Path

try:
    from scripts.evidence_containment import write_bytes_once_or_identical
except ImportError:  # direct script execution
    import sys as _sys
    _sys.path.insert(0, str(Path(__file__).resolve().parent))
    from evidence_containment import write_bytes_once_or_identical

TSA_WITNESS_SCHEMA = "mumei-demo.tsa-witness/v1"
TSA_METADATA_FILE = "tsa-witness.json"
TSA_TOKEN_FILE = "tsa-witness.tsr"
DEFAULT_TSA_URL = "http://timestamp.digicert.com"
# Verified against the host CA bundle by default; tests pass a test-CA bundle
# through the checker's --tsa-ca-bundle flag.
DEFAULT_CA_BUNDLE = "/etc/ssl/certs/ca-certificates.crt"
_REQUEST_TIMEOUT = 15

_GENTIME_PATTERN = re.compile(rb"\x18\x0f(\d{14}Z)")


def _openssl(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["openssl", *args],
        capture_output=True,
        timeout=30,
        check=False,
    )


def build_query(chain_head: str, directory: Path) -> Path:
    """Build an RFC 3161 timestamp query embedding the chain head digest."""
    query_path = directory / "tsa-query.tsq"
    result = _openssl(
        "ts", "-query", "-digest", chain_head, "-sha256", "-cert",
        "-out", str(query_path),
    )
    if result.returncode != 0 or not query_path.is_file():
        raise RuntimeError("openssl ts -query failed")
    return query_path


def url_has_credential_parts(url: str) -> bool:
    """True when the URL carries userinfo, query or fragment components —
    rejected before network use or verbatim metadata writes because those
    parts can carry credentials."""
    from urllib.parse import urlsplit
    try:
        parts = urlsplit(url)
    except ValueError:
        return True
    return bool(parts.username or parts.password or parts.query or parts.fragment)


def request_token(chain_head: str, tsa_url: str) -> bytes:
    """Request a timestamp token for the chain head digest from the TSA."""
    if url_has_credential_parts(tsa_url):
        raise ValueError("TSA URL carries userinfo/query/fragment — rejected before any network use or write")
    with tempfile.TemporaryDirectory() as tmp:
        query_path = build_query(chain_head, Path(tmp))
        request = urllib.request.Request(
            tsa_url,
            data=query_path.read_bytes(),
            headers={"Content-Type": "application/timestamp-query"},
        )
        with urllib.request.urlopen(request, timeout=_REQUEST_TIMEOUT) as response:
            token = response.read()
    if not token:
        raise RuntimeError("empty TSA response")
    return token


def extract_gentime(token: bytes) -> str | None:
    """Best-effort genTime extraction from the signed TSTInfo.

    Certificate validity windows use UTCTime; the TSTInfo genTime is a
    GeneralizedTime (tag 0x18, length 15, ``YYYYMMDDHHMMSSZ``). Scanning the
    DER bytes for that exact shape is robust for RFC 3161 tokens. The value
    is informational: the cryptographic verification is what validates the
    token, and the signature covers genTime.
    """
    match = _GENTIME_PATTERN.search(token)
    if match is None:
        return None
    text = match.group(1).decode("ascii")
    return f"{text[0:4]}-{text[4:6]}-{text[6:8]}T{text[8:10]}:{text[10:12]}:{text[12:14]}Z"


def verify_token(chain_head: str, token_path: Path, ca_bundle: Path) -> tuple[bool, str]:
    """Offline verification of a timestamp token against the chain head."""
    if not ca_bundle.is_file():
        return False, f"CA bundle not found: {ca_bundle}"
    result = _openssl(
        "ts", "-verify", "-digest", chain_head, "-in", str(token_path),
        "-CAfile", str(ca_bundle),
    )
    output = (result.stdout + result.stderr).decode("utf-8", errors="replace")
    if result.returncode == 0 and "Verification: OK" in output:
        return True, "openssl verification OK"
    detail = output.strip().splitlines()[-1] if output.strip() else "no openssl output"
    return False, f"openssl verification failed: {detail[:200]}"


def attempt_witness(chain_head: str, output_path: Path) -> bool:
    """Best-effort TSA witness acquisition. Never raises, never fails the pipeline.

    Writes ``tsa-witness.json`` + ``tsa-witness.tsr`` when the TSA responds.
    Any failure (no network, TSA down, openssl missing) means no witness —
    the grade degrades exactly as when the CI witness is absent.
    """
    tsa_url = os.environ.get("MUMEI_DEMO_TSA_URL", DEFAULT_TSA_URL)
    try:
        token = request_token(chain_head, tsa_url)
        token_path = output_path / TSA_TOKEN_FILE
        write_bytes_once_or_identical(token_path, token)
        import json
        import time

        metadata = {
            "schema": TSA_WITNESS_SCHEMA,
            "chain_head": chain_head,
            "tsa_url": tsa_url,
            "token_file": TSA_TOKEN_FILE,
            "produced_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "gentime": extract_gentime(token),
            "token_sha256": __import__("hashlib").sha256(token).hexdigest(),
        }
        write_bytes_once_or_identical(
            output_path / TSA_METADATA_FILE,
            (json.dumps(metadata, indent=2) + "\n").encode("utf-8"),
        )
        return True
    except Exception as exc:  # noqa: BLE001 — acquisition must never fail the pipeline
        print(f"  note: TSA witness acquisition failed (grade degrades, pipeline unaffected): {exc}")
        return False


def write_test_token(chain_head: str, directory: Path, ca_pem: Path, tsa_pem: Path, tsa_key: Path) -> Path:
    """Create a self-signed test token. Test helper, never used in production."""
    query_path = build_query(chain_head, directory)
    token_path = directory / TSA_TOKEN_FILE
    result = _openssl(
        "ts", "-reply", "-queryfile", str(query_path),
        "-signer", str(tsa_pem), "-inkey", str(tsa_key),
        "-chain", str(ca_pem), "-sha256", "-out", str(token_path),
    )
    if result.returncode != 0 or not token_path.is_file():
        raise RuntimeError("openssl ts -reply failed")
    return token_path
