"""Sigsum log monitor: scan for unexpected key usage (witnessing sigsum upgrade, S3).

A sigsum leaf binds a logged message to the submitter's key. Because the
log verifies the leaf signature at add-leaf time, any leaf carrying *our*
key hash was necessarily signed by whoever holds our private key — so a
leaf whose message digest we never submitted is cryptographic evidence
of key misuse (theft, accidental reuse, or a confused deputy).

The monitor is intentionally parameterised: key identity, log URL and
the expected-digest registry are inputs, so the whole lane is testable
against a mock log today and goes live by filling parameters once the
S0 operator decisions (key custody, DNS identity) land.

Wire shape relied on here (sigsum v1, sigsum-go pkg/requests):

- ``GET /get-tree-head`` -> ``size=``/``root_hash=``/``signature=`` lines
- ``GET /get-leaves/<start>/<end>`` -> one ``leaf=<checksum> <sig> <key_hash>``
  hex triple per line, indices are zero-based and the range is *half-open*
  ``[start, end)`` per the sigsum v1 API

Honest limits: detection covers only the configured log; an attacker
submitting to a *different* log is invisible to this monitor (and harmless
to our claims, since our verifier policy names this log). The scan window
is persistent state — losing it only costs a rescan, never correctness.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from scripts.sigsum_verify import key_hash

MONITOR_SCHEMA = "mumei-demo.sigsum-monitor/v1"
DEFAULT_BATCH_SIZE = 256


class SigsumMonitorError(Exception):
    """The monitor could not complete its scan (operational failure)."""


def _get(url: str, timeout: float = 20.0) -> str:
    request = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read().decode()
    except (urllib.error.URLError, OSError) as exc:
        raise SigsumMonitorError(f"GET {url} failed: {exc}") from exc


def fetch_tree_size(log_url: str) -> int:
    body = _get(f"{log_url.rstrip('/')}/get-tree-head")
    for line in body.splitlines():
        if line.startswith("size="):
            return int(line.split("=", 1)[1])
    raise SigsumMonitorError("get-tree-head response missing size line")


def parse_leaf_line(line: str) -> tuple[str, str, str]:
    """Parse one ``leaf=<checksum> <signature> <key_hash>`` line."""
    text = line.strip()
    if not text.startswith("leaf="):
        raise SigsumMonitorError(f"malformed leaf line: {text[:40]!r}")
    parts = text[len("leaf="):].split()
    if len(parts) != 3:
        raise SigsumMonitorError(f"malformed leaf fields: {text[:40]!r}")
    return parts[0], parts[1], parts[2]


def fetch_leaves(log_url: str, start: int, end: int) -> list[tuple[str, str, str]]:
    """Fetch leaves in the half-open range [start, end)."""
    body = _get(f"{log_url.rstrip('/')}/get-leaves/{start}/{end}")
    return [parse_leaf_line(line) for line in body.splitlines() if line.strip()]


def scan_for_key_usage(
    log_url: str,
    public_key: bytes,
    expected_digests: set[str],
    *,
    start_index: int = 0,
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> dict:
    """Scan the log for leaves carrying ``public_key``'s key hash.

    Returns the report dict; ``unexpected`` entries are misuse evidence.
    """
    our_keyhash = key_hash(public_key).hex()
    tree_size = fetch_tree_size(log_url)
    report = {
        "schema": MONITOR_SCHEMA,
        "log_url": log_url,
        "key_hash": our_keyhash,
        "scan": {"start_index": start_index, "tree_size": tree_size},
        "leaves_scanned": 0,
        "our_leaves": [],
        "matched_expected": [],
        "unexpected": [],
        "status": "ok",
    }
    if tree_size <= start_index:
        return report

    index = start_index
    while index < tree_size:
        end = min(index + batch_size, tree_size)
        leaves = fetch_leaves(log_url, index, end)
        for offset, (checksum, _signature, leaf_keyhash) in enumerate(leaves):
            report["leaves_scanned"] += 1
            if leaf_keyhash != our_keyhash:
                continue
            entry = {"checksum": checksum, "leaf_index": index + offset}
            report["our_leaves"].append(checksum)
            if checksum in expected_digests:
                report["matched_expected"].append(checksum)
            else:
                report["unexpected"].append(entry)
        index = end

    if report["unexpected"]:
        report["status"] = "alert"
    return report


def load_expected_digests(path: Path) -> set[str]:
    """Load the registry of digests we legitimately submitted (hex, one per line)."""
    digests = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            digests.add(stripped.lower())
    return digests


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--log-url", required=True)
    parser.add_argument("--public-key-hex", required=True, help="raw Ed25519 public key, hex")
    parser.add_argument(
        "--expected-digests",
        type=Path,
        required=True,
        help="registry file of legitimately submitted digests (hex per line)",
    )
    parser.add_argument("--start-index", type=int, default=0)
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)
    parser.add_argument("--state-file", type=Path, help="persist the scanned tree size here")
    parser.add_argument("--output", type=Path, help="write the JSON report here")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    try:
        public_key = bytes.fromhex(args.public_key_hex)
        if len(public_key) != 32:
            raise SigsumMonitorError("public key must be 32 bytes")
        expected = load_expected_digests(args.expected_digests)
        report = scan_for_key_usage(
            args.log_url,
            public_key,
            expected,
            start_index=args.start_index,
            batch_size=args.batch_size,
        )
    except SigsumMonitorError as exc:
        print(f"sigsum monitor operational error: {exc}", file=sys.stderr)
        return 2

    report["scanned_at"] = int(time.time())
    payload = json.dumps(report, indent=2, sort_keys=True)
    if args.output:
        args.output.write_text(payload + "\n", encoding="utf-8")
    if args.state_file:
        args.state_file.write_text(str(report["scan"]["tree_size"]) + "\n", encoding="utf-8")

    if report["status"] == "alert":
        print(
            f"SIGSUM KEY MISUSE ALERT: {len(report['unexpected'])} unexpected leaf/leaves "
            f"signed by our key on {args.log_url}",
            file=sys.stderr,
        )
        return 1
    print(
        f"sigsum monitor ok: scanned {report['leaves_scanned']} leaves "
        f"[{report['scan']['start_index']}..{report['scan']['tree_size']}), "
        f"{len(report['our_leaves'])} ours, all expected",
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
