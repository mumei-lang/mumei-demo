"""Sigsum transparency-log witness acquisition for chain heads (witnessing sigsum upgrade, S2).

Best-effort, mirroring the RFC 3161 TSA witness shape: acquisition is
online, verification is fully offline (scripts/sigsum_verify.py), and any
failure to acquire degrades the fork-resistance grade — it never fails
the pipeline.

Wire shape (sigsum v1, sigsum-go pkg/requests + pkg/submit):

- the logged message is the 32-byte chain head digest directly
- the leaf signature is Ed25519 over
  ``b"sigsum.org/v1/tree-leaf\\x00" + sha256(message)``
- add-leaf is an ASCII POST body of ``message``/``signature``/``public_key``
  hex lines
- after inclusion the producer polls ``get-tree-head`` until enough
  witness cosignatures appear, then fetches
  ``get-inclusion-proof/<tree_size>/<leaf_hash_hex>`` and assembles the
  distributable proof document (version=2 ascii format)

Honest limits: the submit path depends on network availability and the
log's merge latency (up to several minutes); a poll budget expiry yields
a ``submission-only`` collection status with no fork-resistance claim.
Rate limiting / token requirements of individual logs are operator policy:
the optional ``MUMEI_DEMO_SIGSUM_TOKEN`` value (created offline with
``scripts/sigsum_token.py``) is attached as the ``Sigsum-Token`` header.
When configured, ``MUMEI_DEMO_SIGSUM_TOKEN_PUBLIC_KEY`` (the rate-limit
*public* key) is mandatory and the token is cryptographically verified
against it and the pinned log key before any network use — malformed,
noncanonical, wrong-key and wrong-log-key tokens emit zero requests.
Live witnessing remains dormant until the operator registers a domain and
publishes its DNS record (mumei-demo#468); nothing here claims that
prerequisite is complete.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import scripts.evidence_containment as ec
from scripts.evidence_containment import (
    OverwriteConflict,
    SymlinkTargetRefused,
    write_bytes_once_or_identical,
)
from scripts.sigsum_verify import leaf_signed_data, sha256
from scripts.sigsum_token import (
    HEADER_NAME as SIGSUM_TOKEN_HEADER,
    SigsumTokenError,
    parse_token_header,
    verify_submit_token,
)

SIGSUM_WITNESS_SCHEMA = "mumei-demo.sigsum-witness/v1"
SIGSUM_METADATA_FILE = "sigsum-witness.json"
SIGSUM_PROOF_FILE = "sigsum-proof.txt"

DEFAULT_LOG_URL = "https://seasalp.glasklar.is"
DEFAULT_POLL_BUDGET_SECONDS = 300
DEFAULT_POLL_INTERVAL_SECONDS = 20


class SigsumWitnessError(Exception):
    """A sigsum witness acquisition step failed."""


def sign_leaf_message(private_key: Ed25519PrivateKey, message: bytes) -> bytes:
    """Ed25519-sign the leaf for a message, per the sigsum v1 construction."""
    checksum = sha256(message)
    return private_key.sign(leaf_signed_data(checksum))


def leaf_hash_for(message: bytes, signature: bytes, public_key: bytes) -> bytes:
    """RFC 6962 leaf hash of the wire leaf built from these parts."""
    checksum = sha256(message)
    keyhash = sha256(public_key)
    leaf_bin = checksum + signature + keyhash
    return hashlib.sha256(b"\x00" + leaf_bin).digest()


def build_add_leaf_body(message: bytes, signature: bytes, public_key: bytes) -> bytes:
    return (
        f"message={message.hex()}\nsignature={signature.hex()}\npublic_key={public_key.hex()}\n"
    ).encode()


def url_has_credential_parts(url: str) -> bool:
    """True when the URL carries userinfo, query or fragment components.

    Those components can carry credentials, and the URL is written verbatim
    into witness metadata — repository secret rules forbid that output
    surface. Such URLs are rejected/degraded before any network use or write
    (never redacted into a partial value).
    """
    from urllib.parse import urlsplit
    try:
        parts = urlsplit(url)
    except ValueError:
        return True
    return bool(parts.username or parts.password or parts.query or parts.fragment)


def _post(url: str, body: bytes, timeout: float = 15.0, extra_headers: dict | None = None) -> tuple[int, str]:
    headers = {"Content-Type": "text/plain; charset=utf-8"}
    if extra_headers:
        headers.update(extra_headers)
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode(errors="replace")
    except (urllib.error.URLError, OSError) as exc:
        raise SigsumWitnessError(f"add-leaf request failed: {exc}") from exc


def _get(url: str, timeout: float = 15.0) -> str:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return response.read().decode()
    except (urllib.error.URLError, OSError) as exc:
        raise SigsumWitnessError(f"request failed for {url}: {exc}") from exc


def _parse_tree_head_text(text: str) -> tuple[int, int]:
    """Return (tree size, cosignature count) from a get-tree-head response."""
    size = 0
    cosigs = 0
    for line in text.splitlines():
        if line.startswith("size="):
            size = int(line[len("size="):])
        elif line.startswith("cosignature="):
            cosigs += 1
    return size, cosigs


def assemble_proof_document(
    log_keyhash: bytes,
    leaf_keyhash: bytes,
    leaf_signature: bytes,
    tree_head_text: str,
    inclusion_text: str,
) -> str:
    """Assemble the version=2 sigsum proof document from wire parts."""
    header = f"version=2\nlog={log_keyhash.hex()}\nleaf={leaf_keyhash.hex()} {leaf_signature.hex()}\n"
    return header + "\n" + tree_head_text.strip() + "\n\n" + inclusion_text.strip() + "\n"


def submit_and_collect(
    chain_head_digest: bytes,
    log_url: str,
    log_public_key: bytes,
    private_key: Ed25519PrivateKey,
    quorum_hint: int,
    poll_budget_seconds: int = DEFAULT_POLL_BUDGET_SECONDS,
    poll_interval_seconds: int = DEFAULT_POLL_INTERVAL_SECONDS,
    clock=time.time,
    sleeper=time.sleep,
    on_submitted=None,
    submit_token: str | None = None,
    rate_limit_public_key: bytes | None = None,
) -> tuple[str, str]:
    """Submit a chain head and collect a cosigned proof of public logging.

    Returns (status, note) where status is "complete" or raises
    SigsumWitnessError on failure — the caller decides how to degrade.
    ``quorum_hint`` is the producer-side cosignature count to wait for; the
    verifier independently applies its own policy.

    ``on_submitted`` is an optional hook invoked with the leaf checksum hex
    the moment add-leaf is accepted: the leaf *will* appear in the log even
    if cosignature collection later times out, so expected-digest registry
    custody must anchor at acceptance, not at proof completion.

    ``submit_token`` is an optional ``<domain> <signature hex>`` value sent as
    the ``Sigsum-Token`` header on the add-leaf POST (sigsum.org/v1/submit-token
    rate limiting). When a token is supplied, ``rate_limit_public_key`` is
    mandatory: the token is verified cryptographically against the log public
    key and that rate-limit public key *before any network use*, so malformed,
    noncanonical, wrong-key and wrong-log-key tokens all fail closed with zero
    requests emitted. Create tokens offline with ``scripts/sigsum_token.py``.
    """
    if url_has_credential_parts(log_url):
        raise SigsumWitnessError("log URL carries userinfo/query/fragment — rejected before any network use or write")
    if len(chain_head_digest) != 32:
        raise SigsumWitnessError("chain head digest must be 32 bytes")
    if len(log_public_key) != 32:
        raise SigsumWitnessError("log public key must be 32 raw bytes — pin it explicitly, never discover it online")
    public_key = private_key.public_key().public_bytes_raw()
    signature = sign_leaf_message(private_key, chain_head_digest)
    body = build_add_leaf_body(chain_head_digest, signature, public_key)

    extra_headers = None
    if submit_token is not None:
        try:
            token_domain, token_signature = parse_token_header(submit_token)
        except SigsumTokenError as exc:
            raise SigsumWitnessError(f"submit token invalid: {exc}") from exc
        if rate_limit_public_key is None:
            raise SigsumWitnessError(
                "submit token configured without the rate-limit public key; "
                "refusing to submit an unverifiable token"
            )
        try:
            if not verify_submit_token(rate_limit_public_key, log_public_key, token_signature):
                raise SigsumWitnessError(
                    "submit token signature does not verify against the configured "
                    "rate-limit public key and log public key"
                )
        except SigsumTokenError as exc:
            raise SigsumWitnessError(f"submit token invalid: {exc}") from exc
        canonical = f"{token_domain} {token_signature.hex()}"
        extra_headers = {SIGSUM_TOKEN_HEADER: canonical}

    status, response = _post(log_url.rstrip("/") + "/add-leaf", body, extra_headers=extra_headers)
    if status not in (200, 202):
        raise SigsumWitnessError(f"add-leaf rejected with status {status}: {response[:120]}")
    if on_submitted is not None:
        on_submitted(sha256(chain_head_digest).hex())

    leaf_hash = leaf_hash_for(chain_head_digest, signature, public_key)
    deadline = clock() + poll_budget_seconds
    tree_head_text = ""
    tree_size = 0
    while True:
        tree_head_text = _get(log_url.rstrip("/") + "/get-tree-head")
        tree_size, cosigs = _parse_tree_head_text(tree_head_text)
        if cosigs >= quorum_hint and tree_size > 0:
            break
        if clock() >= deadline:
            raise SigsumWitnessError(
                f"cosignature collection timed out after {poll_budget_seconds}s "
                f"(got {cosigs}, want {quorum_hint})"
            )
        sleeper(poll_interval_seconds)

    inclusion_text = _get(
        log_url.rstrip("/") + f"/get-inclusion-proof/{tree_size}/{leaf_hash.hex()}"
    )
    if "leaf_index" not in inclusion_text:
        raise SigsumWitnessError(f"inclusion proof malformed: {inclusion_text[:120]}")

    log_keyhash = sha256(log_public_key)
    proof_text = assemble_proof_document(
        log_keyhash=log_keyhash,
        leaf_keyhash=sha256(public_key),
        leaf_signature=signature,
        tree_head_text=tree_head_text,
        inclusion_text=inclusion_text,
    )
    return "complete", proof_text


def write_metadata(
    output_path: Path,
    *,
    chain_head: str,
    log_url: str,
    log_keyhash: str,
    submitter_keyhash: str,
    submitter_public_key: str,
    collection_status: str,
) -> None:
    metadata = {
        "schema": SIGSUM_WITNESS_SCHEMA,
        "chain_head": chain_head,
        "log_url": log_url,
        "log_keyhash": log_keyhash,
        "submitter_keyhash": submitter_keyhash,
        "submitter_public_key": submitter_public_key,
        "proof_file": SIGSUM_PROOF_FILE if collection_status == "complete" else None,
        "collection_status": collection_status,
        "submitted_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    write_bytes_once_or_identical(
        output_path / SIGSUM_METADATA_FILE, (json.dumps(metadata, indent=2) + "\n").encode("utf-8")
    )


SIGSUM_KEY_ENV = "MUMEI_DEMO_SIGSUM_KEY"
SIGSUM_LOG_URL_ENV = "MUMEI_DEMO_SIGSUM_LOG_URL"
SIGSUM_LOG_KEY_ENV = "MUMEI_DEMO_SIGSUM_LOG_KEY"
SIGSUM_REGISTRY_ENV = "MUMEI_DEMO_SIGSUM_REGISTRY"
SIGSUM_TOKEN_ENV = "MUMEI_DEMO_SIGSUM_TOKEN"
SIGSUM_TOKEN_PUBLIC_KEY_ENV = "MUMEI_DEMO_SIGSUM_TOKEN_PUBLIC_KEY"
SIGSUM_REGISTRY_ARTIFACT = "sigsum-expected-digest.txt"


def register_expected_digest(registry_path: Path, checksum_hex: str) -> None:
    """Append a submitted leaf checksum to the expected-digest registry.

    Idempotent: a checksum already present is not duplicated (retried or
    re-run submissions of the same chain head must not grow the file).
    The registry is line-based text (hex per line, ``#`` comments) exactly
    as the monitor's ``--expected-digests`` input consumes it.
    """
    # Mutable registry state: write-once helpers are wrong here by
    # construction (a second legitimate distinct digest must be accepted),
    # while a whole-file rewrite risks losing a concurrent legitimate
    # append. The contained append-dedup helper opens once with
    # O_APPEND|O_NOFOLLOW behind symlink/nonregular closure, never opening a
    # FIFO/socket/device, and never following a re-pointed symlink for the
    # dedup read.
    registry_path = Path(os.path.abspath(registry_path))
    ec.append_line_dedup(
        registry_path,
        checksum_hex,
        header_lines=[
            "# sigsum expected-digest registry: checksums of leaves this operator",
            "# legitimately submitted. The key-usage monitor alerts on any leaf",
            "# carrying our key hash that is not listed here.",
        ],
    )


def attempt_witness(chain_head: str, output_path: Path) -> None:
    """Best-effort sigsum witness acquisition, mirroring tsa_witness.attempt_witness.

    Configuration is environment-gated: without an explicitly configured
    signing key (S0 operator decision) the witness is simply not produced.
    Any acquisition failure degrades the grade — never raises.

    Registry custody (#463): the moment add-leaf is accepted the leaf will
    appear in the log, so the submission is registered immediately — into
    the per-pack artifact ``sigsum-expected-digest.txt`` always, and into
    the shared registry file ``MUMEI_DEMO_SIGSUM_REGISTRY`` points at when
    set. The shared registry is what the monitor lane consumes; merging
    per-pack artifacts into it is an operator/CI step documented in the
    monitor workflow. A cosignature-collection timeout still leaves a
    registered leaf, so the monitor never false-alarms on our own
    legitimate submissions.
    """
    seed_hex = os.environ.get("MUMEI_DEMO_SIGSUM_KEY")
    log_key_hex = os.environ.get("MUMEI_DEMO_SIGSUM_LOG_KEY")
    if not seed_hex or not log_key_hex:
        return
    log_url = os.environ.get("MUMEI_DEMO_SIGSUM_LOG_URL", DEFAULT_LOG_URL)
    try:
        seed = bytes.fromhex(seed_hex)
        log_public_key = bytes.fromhex(log_key_hex)
        if len(seed) != 32 or len(log_public_key) != 32:
            print("sigsum witness note: misconfigured key lengths; witness not acquired")
            return
        private_key = Ed25519PrivateKey.from_private_bytes(seed)
        digest = bytes.fromhex(chain_head)
        shared_registry = os.environ.get("MUMEI_DEMO_SIGSUM_REGISTRY")

        def _register(checksum_hex: str) -> None:
            register_expected_digest(output_path / SIGSUM_REGISTRY_ARTIFACT, checksum_hex)
            if shared_registry:
                register_expected_digest(Path(shared_registry), checksum_hex)

        # Optional rate-limit token (static non-secret string by upstream design).
        # When set, the hex-encoded rate-limit *public* key must also be set so the
        # token is cryptographically verified before any network use; any invalid
        # token or missing key is misconfiguration and degrades like any acquisition
        # failure rather than submitting without the operator's intended bucket.
        submit_token = os.environ.get("MUMEI_DEMO_SIGSUM_TOKEN") or None
        token_key_hex = os.environ.get("MUMEI_DEMO_SIGSUM_TOKEN_PUBLIC_KEY") or None
        rate_limit_public_key = bytes.fromhex(token_key_hex) if token_key_hex else None
        if rate_limit_public_key is not None and len(rate_limit_public_key) != 32:
            print("sigsum witness note: misconfigured token public key length; witness not acquired")
            return

        status, proof_text = submit_and_collect(
            digest, log_url, log_public_key, private_key, quorum_hint=2, on_submitted=_register,
            submit_token=submit_token,
            rate_limit_public_key=rate_limit_public_key,
        )
        write_bytes_once_or_identical(output_path / SIGSUM_PROOF_FILE, proof_text.encode("utf-8"))
        public_key = private_key.public_key().public_bytes_raw()
        write_metadata(
            output_path,
            chain_head=chain_head,
            log_url=log_url,
            log_keyhash=sha256(log_public_key).hex(),
            submitter_keyhash=sha256(public_key).hex(),
            submitter_public_key=public_key.hex(),
            collection_status=status,
        )
    except (ValueError, SigsumWitnessError, OSError, OverwriteConflict, SymlinkTargetRefused) as exc:
        # containment refusals (pre-planted symlink/nonregular output
        # contamination) are acquisition degradations like any other: the
        # never-fails API is preserved, and no bytes are written or followed.
        print(f"sigsum witness note: acquisition degraded ({type(exc).__name__}); grade degrades, never fails")
