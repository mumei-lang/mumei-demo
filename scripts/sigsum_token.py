"""Offline sigsum submit-token (rate-limit) machinery.

Implements the sigsum.org/v1/submit-token construction used by public sigsum
logs for per-domain rate limiting (sigsum-go ``pkg/submit-token`` and log-go
``doc/rate-limit.md``):

- the token is an Ed25519 signature by the rate-limit private key over
  ``b"sigsum.org/v1/submit-token\\x00" + <log public key raw bytes>``
- the add-leaf request carries it as ``Sigsum-Token: <domain> <signature hex>``
- the log verifies the signature against a key looked up from the DNS TXT
  record ``_sigsum_v1.<domain>``; the operator publishes it with the
  zone-relative owner line ``_sigsum_v1 IN TXT "<hex>"`` exactly as upstream
  ``sigsum-token record`` emits it

Boundary: this is offline machinery only. Live witnessing remains dormant
until the operator registers a domain and publishes the DNS record
(mumei-demo#468). Nothing here verifies against a live log, claims DNS
prerequisites are complete, or runs any network access. The rate-limit key
must be separate from the leaf-signing key (upstream recommendation). The
token is a static non-secret string by design — it is safe to embed in
workflow configuration, unlike the rate-limit private key, which is sensitive
and never printed.
"""

from __future__ import annotations

import argparse
import json
import re
import sys

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

SUBMIT_TOKEN_NAMESPACE = b"sigsum.org/v1/submit-token\x00"
DNS_LABEL = "_sigsum_v1"
HEADER_NAME = "Sigsum-Token"

DOMAIN_RE = re.compile(r"^(?=.{1,253}$)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$")
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
HEX128_RE = re.compile(r"^[0-9a-f]{128}$")


class SigsumTokenError(Exception):
    """A submit-token input or construction is invalid."""


def _decode_hex(value: str, expected_len: int, label: str) -> bytes:
    try:
        raw = bytes.fromhex(value)
    except ValueError:
        raise SigsumTokenError(f"{label} is not valid hex") from None
    if len(raw) != expected_len:
        raise SigsumTokenError(f"{label} must be {expected_len} bytes, got {len(raw)}")
    return raw


def validate_domain(domain: str) -> str:
    """Validate a DNS domain in standard dotted notation; returns it lowercased.

    Internationalized names must be passed in utf-8 per the log-go spec, but
    this offline machinery restricts to ASCII lowercase because the operator
    flow registers simple ASCII domains; anything else is rejected fail-closed.
    """
    if not isinstance(domain, str) or not DOMAIN_RE.match(domain):
        raise SigsumTokenError(f"invalid domain: {domain!r}")
    return domain


def submit_token_signed_data(log_public_key: bytes) -> bytes:
    """Exact namespaced message the token signs, mirroring crypto.AttachNamespace."""
    if len(log_public_key) != 32:
        raise SigsumTokenError("log public key must be 32 raw bytes")
    return SUBMIT_TOKEN_NAMESPACE + log_public_key


def make_submit_token(rate_limit_private_key: Ed25519PrivateKey, log_public_key: bytes) -> bytes:
    """Ed25519-sign the log public key under the submit-token namespace."""
    return rate_limit_private_key.sign(submit_token_signed_data(log_public_key))


def verify_submit_token(rate_limit_public_key: bytes, log_public_key: bytes, signature: bytes) -> bool:
    """Offline verification of a token against the rate-limit public key. Never DNS."""
    if len(rate_limit_public_key) != 32:
        raise SigsumTokenError("rate-limit public key must be 32 raw bytes")
    if len(signature) != 64:
        return False
    try:
        key = Ed25519PublicKey.from_public_bytes(rate_limit_public_key)
        key.verify(signature, submit_token_signed_data(log_public_key))
    except Exception:
        return False
    return True


def format_token_header(domain: str, signature: bytes) -> str:
    """Header value ``<domain> <signature hex>`` for the Sigsum-Token header."""
    domain = validate_domain(domain)
    if len(signature) != 64:
        raise SigsumTokenError("signature must be 64 bytes")
    return f"{domain} {signature.hex()}"


def parse_token_header(value: str) -> tuple[str, bytes]:
    """Parse and validate a ``<domain> <signature hex>`` header value, fail-closed."""
    if not isinstance(value, str):
        raise SigsumTokenError("token header value must be a string")
    parts = value.strip().split(" ")
    parts = [part for part in parts if part]
    if len(parts) != 2:
        raise SigsumTokenError("token header value must be exactly '<domain> <signature hex>'")
    domain = validate_domain(parts[0])
    if not HEX128_RE.match(parts[1]):
        raise SigsumTokenError("token signature must be 64 bytes hex-encoded lowercase")
    return domain, bytes.fromhex(parts[1])


def dns_txt_record(rate_limit_public_key: bytes) -> str:
    """The DNS TXT record line exactly as upstream `sigsum-token record` emits it:
    `_sigsum_v1 IN TXT "<hex>"` — a zone-relative owner name meant for the domain's
    own zone file. The log looks up `_sigsum_v1.<domain>` at verification time; the
    owner is deliberately NOT the FQDN form, matching upstream byte-for-byte.
    """
    if len(rate_limit_public_key) != 32:
        raise SigsumTokenError("rate-limit public key must be 32 raw bytes")
    return f'{DNS_LABEL} IN TXT "{rate_limit_public_key.hex()}"'


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    create = sub.add_parser("create", help="create a token header value offline from the rate-limit private key")
    create.add_argument("--rate-limit-key-hex", required=True, help="hex-encoded 32-byte Ed25519 seed; sensitive, never printed")
    create.add_argument("--log-key-hex", required=True, help="hex-encoded 32-byte log public key")
    create.add_argument("--domain", required=True)

    record = sub.add_parser("record", help="print the zone-relative DNS TXT record line exactly as upstream sigsum-token record")
    record.add_argument("--rate-limit-public-key-hex", required=True)

    verify = sub.add_parser("verify", help="offline-verify a token against the rate-limit public key")
    verify.add_argument("--rate-limit-public-key-hex", required=True)
    verify.add_argument("--log-key-hex", required=True)
    verify.add_argument("--token-header", required=True, help="full '<domain> <signature hex>' header value")

    derive = sub.add_parser("derive-public-key", help="print the rate-limit public key hex for a private seed")
    derive.add_argument("--rate-limit-key-hex", required=True, help="sensitive, never printed")

    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "create":
            seed = _decode_hex(args.rate_limit_key_hex, 32, "rate-limit private key")
            log_key = _decode_hex(args.log_key_hex, 32, "log public key")
            private_key = Ed25519PrivateKey.from_private_bytes(seed)
            signature = make_submit_token(private_key, log_key)
            print(format_token_header(args.domain, signature))
            return 0
        if args.command == "record":
            public_key = _decode_hex(args.rate_limit_public_key_hex, 32, "rate-limit public key")
            print(dns_txt_record(public_key))
            return 0
        if args.command == "verify":
            public_key = _decode_hex(args.rate_limit_public_key_hex, 32, "rate-limit public key")
            log_key = _decode_hex(args.log_key_hex, 32, "log public key")
            domain, signature = parse_token_header(args.token_header)
            ok = verify_submit_token(public_key, log_key, signature)
            print(json.dumps({"valid": True, "domain": domain} if ok else {"valid": False}, sort_keys=True))
            return 0 if ok else 1
        if args.command == "derive-public-key":
            seed = _decode_hex(args.rate_limit_key_hex, 32, "rate-limit private key")
            private_key = Ed25519PrivateKey.from_private_bytes(seed)
            print(private_key.public_key().public_bytes_raw().hex())
            return 0
    except SigsumTokenError as exc:
        print(f"sigsum-token error: {exc}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    sys.exit(main())
