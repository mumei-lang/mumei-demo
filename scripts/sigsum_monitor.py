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
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import sigsum_verify  # noqa: E402
from scripts.evidence_containment import (  # noqa: E402
    OverwriteConflict,
    SymlinkTargetRefused,
    atomic_replace_bytes,
)
from scripts.sigsum_verify import key_hash  # noqa: E402

MONITOR_SCHEMA = "mumei-demo.sigsum-monitor/v1"
DEFAULT_BATCH_SIZE = 256


class SigsumMonitorError(Exception):
    """The monitor could not complete its scan (operational failure)."""


class SigsumTransportError(SigsumMonitorError):
    """Transient HTTP/network failure talking to the Sigsum log."""


class SigsumConfigError(Exception):
    """Invalid monitor CLI configuration (must fail CI, not skip)."""


def _get(url: str, timeout: float = 20.0) -> str:
    request = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read().decode("utf-8")
    except (urllib.error.URLError, OSError, UnicodeDecodeError) as exc:
        raise SigsumTransportError(f"GET {url} failed: {exc}") from exc


def fetch_tree_size(log_url: str) -> int:
    body = _get(f"{log_url.rstrip('/')}/get-tree-head")
    for line in body.splitlines():
        if line.startswith("size="):
            try:
                return int(line.split("=", 1)[1])
            except ValueError as exc:
                raise SigsumMonitorError(f"get-tree-head invalid size line: {line!r}") from exc
    raise SigsumMonitorError("get-tree-head response missing size line")


def fetch_tree_head(log_url: str) -> dict:
    """Fetch and parse the full tree head: size, root_hash and log signature.

    Returns hex strings for root_hash/signature to stay JSON-friendly; the
    caller verifies the log signature when a pinned log public key is
    supplied (#464 completeness).
    """
    body = _get(f"{log_url.rstrip('/')}/get-tree-head")
    head: dict[str, str | int] = {}
    for line in body.splitlines():
        if line.startswith("size="):
            try:
                head["size"] = int(line.split("=", 1)[1])
            except ValueError as exc:
                raise SigsumMonitorError(f"get-tree-head invalid size line: {line!r}") from exc
        elif line.startswith("root_hash="):
            head["root_hash"] = line.split("=", 1)[1]
        elif line.startswith("signature="):
            head["signature"] = line.split("=", 1)[1]
    if "size" not in head or "root_hash" not in head or "signature" not in head:
        raise SigsumMonitorError("get-tree-head response missing size/root_hash/signature lines")
    return head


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


def fetch_inclusion_proof(log_url: str, tree_size: int, leaf_hash_hex: str) -> tuple[int, list[bytes]]:
    """Fetch ``get-inclusion-proof/<tree_size>/<leaf_hash>``; returns (leaf_index, node hashes)."""
    body = _get(f"{log_url.rstrip('/')}/get-inclusion-proof/{tree_size}/{leaf_hash_hex}")
    leaf_index: int | None = None
    node_hashes: list[bytes] = []
    for line in body.splitlines():
        if line.startswith("leaf_index="):
            try:
                leaf_index = int(line.split("=", 1)[1])
            except ValueError as exc:
                raise SigsumMonitorError(f"inclusion proof invalid leaf_index line: {line!r}") from exc
        elif line.startswith("node_hash="):
            try:
                node_hashes.append(bytes.fromhex(line.split("=", 1)[1]))
            except ValueError as exc:
                raise SigsumMonitorError(f"inclusion proof invalid node_hash line: {line!r}") from exc
    if leaf_index is None:
        raise SigsumMonitorError("inclusion proof response missing leaf_index line")
    return leaf_index, node_hashes


def scan_for_key_usage(
    log_url: str,
    public_key: bytes,
    expected_digests: set[str],
    *,
    start_index: int = 0,
    batch_size: int = DEFAULT_BATCH_SIZE,
    log_public_key: bytes | None = None,
) -> dict:
    """Scan the log for leaves carrying ``public_key``'s key hash.

    Returns the report dict; ``unexpected`` entries are misuse evidence.

    Completeness (#464): beyond key-usage matching the scan verifies, when
    possible, everything the monitor's verdicts rest on —

    - tree head signature: when ``log_public_key`` is pinned, the log's
      signature over the checkpoint body must verify (a forged or corrupted
      tree head would otherwise silently invalidate the whole scan)
    - batch count consistency: the log must return exactly the requested
      half-open range count per batch
    - leaf signatures on *our* leaves: the leaf line carries only the key
      hash, so only leaves matching our key can be signature-checked — but
      those are exactly the security-relevant ones: the log claims it
      verified them at add-leaf time, so a mismatch is log/wire misbehavior
    - inclusion proofs: every leaf of ours is re-proven against the scanned
      tree head's root hash, so a leaf phantom-injected into the get-leaves
      stream (but absent from the committed tree) cannot suppress or
      fabricate a misuse verdict

    Integrity failures land in ``integrity_problems`` and alert like misuse:
    they mean the evidence substrate itself is untrustworthy, which an
    operator must investigate — never a silent skip.
    """
    if start_index < 0:
        raise SigsumMonitorError("start_index must be >= 0")
    if batch_size < 1:
        raise SigsumMonitorError("batch_size must be >= 1")
    our_keyhash = key_hash(public_key).hex()
    head = fetch_tree_head(log_url)
    tree_size = int(head["size"])
    try:
        root_hash = bytes.fromhex(str(head["root_hash"]))
        tree_signature = bytes.fromhex(str(head["signature"]))
    except ValueError as exc:
        raise SigsumMonitorError(f"get-tree-head response has invalid hex fields: {exc}") from exc
    report = {
        "schema": MONITOR_SCHEMA,
        "log_url": log_url,
        "key_hash": our_keyhash,
        "scan": {"start_index": start_index, "tree_size": tree_size},
        "leaves_scanned": 0,
        "our_leaves": [],
        "matched_expected": [],
        "unexpected": [],
        "integrity_problems": [],
        "tree_head_verified": "skipped-no-log-key",
        "inclusion_verified": 0,
        "status": "ok",
    }

    if log_public_key is not None:
        origin = sigsum_verify.checkpoint_origin(log_public_key)
        try:
            sigsum_verify._verify_ed25519(
                log_public_key,
                sigsum_verify.checkpoint_body(origin, tree_size, root_hash),
                tree_signature,
                "tree head",
            )
            report["tree_head_verified"] = "verified"
        except sigsum_verify.SigsumVerifyError:
            report["integrity_problems"].append("tree head signature does not verify against the pinned log key")
            report["tree_head_verified"] = "failed"
    if tree_size <= start_index:
        if report["integrity_problems"]:
            report["status"] = "alert"
        return report

    our_leaf_entries: list[dict] = []
    index = start_index
    while index < tree_size:
        end = min(index + batch_size, tree_size)
        leaves = fetch_leaves(log_url, index, end)
        if len(leaves) != end - index:
            report["integrity_problems"].append(
                f"batch [{index},{end}) returned {len(leaves)} leaves, expected {end - index}"
            )
        for offset, (checksum, signature_hex, leaf_keyhash) in enumerate(leaves):
            report["leaves_scanned"] += 1
            if leaf_keyhash != our_keyhash:
                continue
            entry = {
                "checksum": checksum,
                "leaf_index": index + offset,
                "signature": signature_hex,
                "keyhash": leaf_keyhash,
            }
            report["our_leaves"].append(checksum)
            our_leaf_entries.append(entry)
            try:
                sigsum_verify._verify_ed25519(
                    public_key,
                    sigsum_verify.leaf_signed_data(bytes.fromhex(checksum)),
                    bytes.fromhex(signature_hex),
                    "leaf",
                )
            except sigsum_verify.SigsumVerifyError:
                report["integrity_problems"].append(
                    f"leaf at index {index + offset} carries our key hash but its signature does not verify"
                )
            except ValueError:
                report["integrity_problems"].append(f"leaf at index {index + offset} has malformed hex fields")
            if checksum in expected_digests:
                report["matched_expected"].append(checksum)
            else:
                report["unexpected"].append({"checksum": checksum, "leaf_index": index + offset})
        index = end

    for entry in our_leaf_entries:
        try:
            leaf = sigsum_verify.Leaf(
                checksum=bytes.fromhex(entry["checksum"]),
                signature=bytes.fromhex(entry["signature"]),
                keyhash=bytes.fromhex(entry["keyhash"]),
            )
            leaf_index, node_hashes = fetch_inclusion_proof(log_url, tree_size, leaf.to_hash().hex())
            sigsum_verify.verify_inclusion(leaf.to_hash(), leaf_index, tree_size, root_hash, node_hashes)
            if leaf_index != entry["leaf_index"]:
                report["integrity_problems"].append(
                    f"inclusion proof index {leaf_index} disagrees with scan position {entry['leaf_index']}"
                )
            else:
                report["inclusion_verified"] += 1
        except SigsumTransportError as exc:
            if not report["unexpected"]:
                raise
            report["integrity_problems"].append(f"inclusion proof for leaf {entry['checksum'][:16]}… failed: {exc}")
        except (sigsum_verify.SigsumVerifyError, SigsumMonitorError) as exc:
            report["integrity_problems"].append(f"inclusion proof for leaf {entry['checksum'][:16]}… failed: {exc}")
        except ValueError:
            report["integrity_problems"].append(
                f"inclusion proof skipped for leaf at index {entry['leaf_index']} due to malformed hex fields"
            )

    if report["unexpected"] or report["integrity_problems"]:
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
    parser.add_argument(
        "--log-public-key-hex",
        help="pinned raw Ed25519 public key of the log, hex — enables tree head signature verification",
    )
    parser.add_argument("--start-index", type=int, default=0)
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)
    parser.add_argument("--state-file", type=Path, help="persist the scanned tree size here")
    parser.add_argument("--output", type=Path, help="write the JSON report here")
    return parser


def url_has_credential_parts(url: str) -> bool:
    """userinfo/query/fragment can carry credentials — never written, never sent."""
    parts = urlsplit(url)
    return bool(parts.username or parts.password or parts.query or parts.fragment)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if url_has_credential_parts(args.log_url):
        print(
            "sigsum monitor configuration error: --log-url carries userinfo/query/fragment — "
            "credential-shaped URL parts are rejected before any network access or output write",
            file=sys.stderr,
        )
        return 3

    try:
        try:
            public_key = bytes.fromhex(args.public_key_hex)
        except ValueError as exc:
            raise SigsumConfigError(f"invalid --public-key-hex: {exc}") from exc
        if len(public_key) != 32:
            raise SigsumConfigError("public key must be 32 bytes")
        try:
            expected = load_expected_digests(args.expected_digests)
        except OSError as exc:
            raise SigsumConfigError(f"could not read --expected-digests: {exc}") from exc
        log_public_key = None
        if args.log_public_key_hex:
            try:
                log_public_key = bytes.fromhex(args.log_public_key_hex)
            except ValueError as exc:
                raise SigsumConfigError(f"invalid --log-public-key-hex: {exc}") from exc
            if len(log_public_key) != 32:
                raise SigsumConfigError("log public key must be 32 bytes")
        if args.start_index < 0:
            raise SigsumConfigError("--start-index must be >= 0")
        if args.batch_size < 1:
            raise SigsumConfigError("--batch-size must be >= 1")
    except SigsumConfigError as exc:
        print(f"sigsum monitor configuration error: {exc}", file=sys.stderr)
        return 3

    try:
        report = scan_for_key_usage(
            args.log_url,
            public_key,
            expected,
            start_index=args.start_index,
            batch_size=args.batch_size,
            log_public_key=log_public_key,
        )
    except SigsumMonitorError as exc:
        print(f"sigsum monitor operational error: {exc}", file=sys.stderr)
        return 2

    report["scanned_at"] = int(time.time())
    payload = json.dumps(report, indent=2, sort_keys=True)
    # Report/state are regenerable mutable operational output — atomic
    # replacement is the correct semantic (never write-once). Write ordering:
    # the report is written BEFORE the state checkpoint so a state advance can
    # never precede the report evidence it summarizes; a crash between the two
    # costs only a rescan, never correctness. A write refusal (symlink,
    # nonregular target, filesystem failure) is an operational failure — never
    # a successful scan — and exits nonzero.
    try:
        if args.output:
            atomic_replace_bytes(Path(os.path.abspath(args.output)), (payload + "\n").encode("utf-8"))
        if args.state_file:
            atomic_replace_bytes(Path(os.path.abspath(args.state_file)), (str(report["scan"]["tree_size"]) + "\n").encode("utf-8"))
    except (OSError, OverwriteConflict, SymlinkTargetRefused) as exc:
        print(f"sigsum monitor operational error: refusing or failing to write output: {type(exc).__name__}", file=sys.stderr)
        return 2

    if report["status"] == "alert":
        print(
            f"SIGSUM MONITOR ALERT: {len(report['unexpected'])} unexpected leaf/leaves "
            f"signed by our key, {len(report['integrity_problems'])} integrity problem(s) on {args.log_url}",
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
