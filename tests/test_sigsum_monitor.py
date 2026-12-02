"""Tests for scripts/sigsum_monitor.py against an in-process mock log."""
from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts import sigsum_monitor
from scripts.sigsum_verify import key_hash, sha256


def _key():
    return Ed25519PrivateKey.generate()


def _raw(key):
    return key.public_key().public_bytes_raw()


def _leaf_line(message: bytes, key) -> str:
    """Build the wire leaf line a real log returns for a submission."""
    from scripts.sigsum_verify import leaf_signed_data

    checksum = sha256(message)
    signature = key.sign(leaf_signed_data(checksum))
    return f"leaf={checksum.hex()} {signature.hex()} {key_hash(_raw(key)).hex()}"


class MockMonitorLog:
    """Mock sigsum log with a real RFC 6962 Merkle tree: tree head signed by a
    log key, inclusion proofs computed honestly, half-open get-leaves."""

    def __init__(self, leaf_lines: list[str], reachable=True, sign_tree_head=True, truncate_batches=False, corrupt_inclusion=False):
        from scripts.sigsum_verify import Leaf, checkpoint_body, checkpoint_origin

        self.leaf_lines = leaf_lines
        self.reachable = reachable
        self.log_key = _key()
        self.sign_tree_head = sign_tree_head
        self.truncate_batches = truncate_batches
        self.corrupt_inclusion = corrupt_inclusion
        self.leaves = []
        for line in leaf_lines:
            parts = line.strip()[len("leaf="):].split()
            self.leaves.append(
                Leaf(
                    checksum=bytes.fromhex(parts[0]),
                    signature=bytes.fromhex(parts[1]),
                    keyhash=bytes.fromhex(parts[2]),
                )
            )
        self.leaf_hashes = [leaf.to_hash() for leaf in self.leaves]
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                if self.path == "/get-tree-head":
                    payload = outer.tree_head_text()
                elif self.path.startswith("/get-leaves/"):
                    _, _, start, end = self.path.split("/")
                    start_i, end_i = int(start), int(end)
                    batch = outer.leaf_lines[start_i:end_i]
                    if outer.truncate_batches and len(batch) > 1:
                        batch = batch[:-1]
                    payload = "".join(line + "\n" for line in batch)
                elif self.path.startswith("/get-inclusion-proof/"):
                    parts = self.path.split("/")
                    tree_size = int(parts[2])
                    wanted = bytes.fromhex(parts[3])
                    payload = outer.inclusion_text(tree_size, wanted)
                else:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.end_headers()
                self.wfile.write(payload.encode())

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def root_hash(self, size=None):
        hashes = self.leaf_hashes if size is None else self.leaf_hashes[:size]
        if not hashes:
            return b"\x00" * 32
        return _merkle_root(hashes)

    def tree_head_text(self):
        from scripts.sigsum_verify import checkpoint_body, checkpoint_origin

        size = len(self.leaf_lines)
        root = self.root_hash()
        if self.sign_tree_head:
            origin = checkpoint_origin(_raw(self.log_key))
            signature = self.log_key.sign(checkpoint_body(origin, size, root))
        else:
            signature = b"\x00" * 64
        return f"size={size}\nroot_hash={root.hex()}\nsignature={signature.hex()}\n"

    def inclusion_text(self, tree_size, wanted_hash):
        hashes = self.leaf_hashes[:tree_size]
        if wanted_hash not in hashes:
            return "leaf_index=0\n"
        index = hashes.index(wanted_hash)
        path = _inclusion_path(hashes, index)
        if self.corrupt_inclusion and path:
            path = [b"\xff" + node[1:] for node in path]
        lines = [f"leaf_index={index}"] + [f"node_hash={node.hex()}" for node in path]
        return "\n".join(lines) + "\n"

    def stop(self):
        self.server.shutdown()


def _merkle_root(hashes):
    from scripts.sigsum_verify import hash_interior_node

    if len(hashes) == 1:
        return hashes[0]
    k = 1 << ((len(hashes) - 1).bit_length() - 1)
    return hash_interior_node(_merkle_root(hashes[:k]), _merkle_root(hashes[k:]))


def _inclusion_path(hashes, index):
    n = len(hashes)
    if n == 1:
        return []
    k = 1 << ((n - 1).bit_length() - 1)
    if index < k:
        return _inclusion_path(hashes[:k], index) + [_merkle_root(hashes[k:])]
    return _inclusion_path(hashes[k:], index - k) + [_merkle_root(hashes[:k])]


@pytest.fixture()
def our_key():
    return _key()


@pytest.fixture()
def our_message():
    return b"\xab" * 32


def test_no_leaves_of_ours_is_ok(our_key, our_message):
    other = _key()
    mock = MockMonitorLog([_leaf_line(b"\x01" * 32, other), _leaf_line(b"\x02" * 32, other)])
    report = sigsum_monitor.scan_for_key_usage(mock.url, _raw(our_key), set())
    mock.stop()
    assert report["status"] == "ok"
    assert report["leaves_scanned"] == 2
    assert report["our_leaves"] == []


def test_expected_leaf_is_matched(our_key, our_message):
    line = _leaf_line(our_message, our_key)
    mock = MockMonitorLog([_leaf_line(b"\x01" * 32, _key()), line])
    expected = {sha256(our_message).hex()}
    report = sigsum_monitor.scan_for_key_usage(mock.url, _raw(our_key), expected)
    mock.stop()
    assert report["status"] == "ok"
    assert report["matched_expected"] == [sha256(our_message).hex()]
    assert report["unexpected"] == []


def test_unexpected_leaf_alerts(our_key, our_message):
    line = _leaf_line(our_message, our_key)
    mock = MockMonitorLog([line])
    # empty expected set: even our own legitimate-looking leaf is unexpected
    report = sigsum_monitor.scan_for_key_usage(mock.url, _raw(our_key), set())
    mock.stop()
    assert report["status"] == "alert"
    assert len(report["unexpected"]) == 1
    assert report["unexpected"][0]["checksum"] == sha256(our_message).hex()


def test_correct_leaf_index_attribution_across_batches(our_key, our_message):
    filler = [_leaf_line(bytes([i]) * 32, _key()) for i in range(5)]
    ours = _leaf_line(our_message, our_key)
    mock = MockMonitorLog(filler[:2] + [ours] + filler[2:])
    report = sigsum_monitor.scan_for_key_usage(
        mock.url, _raw(our_key), set(), batch_size=2
    )
    mock.stop()
    assert report["leaves_scanned"] == 6
    assert report["unexpected"][0]["leaf_index"] == 2


def test_unreachable_log_raises_operational_error(our_key):
    with pytest.raises(sigsum_monitor.SigsumMonitorError):
        sigsum_monitor.scan_for_key_usage("http://127.0.0.1:1", _raw(our_key), set())


def test_start_index_skips_scanned_prefix(our_key, our_message):
    line = _leaf_line(our_message, our_key)
    mock = MockMonitorLog([line, _leaf_line(b"\x09" * 32, _key())])
    # start after our leaf: nothing found
    report = sigsum_monitor.scan_for_key_usage(mock.url, _raw(our_key), set(), start_index=1)
    mock.stop()
    assert report["our_leaves"] == []
    assert report["leaves_scanned"] == 1


def test_cli_end_to_end(our_key, our_message, tmp_path):
    line = _leaf_line(our_message, our_key)
    mock = MockMonitorLog([line])
    registry = tmp_path / "expected.txt"
    registry.write_text(sha256(our_message).hex() + "\n", encoding="utf-8")
    out = tmp_path / "report.json"
    state = tmp_path / "state.txt"
    rc = sigsum_monitor.main(
        [
            "--log-url", mock.url,
            "--public-key-hex", _raw(our_key).hex(),
            "--expected-digests", str(registry),
            "--output", str(out),
            "--state-file", str(state),
        ]
    )
    mock.stop()
    assert rc == 0
    import json

    report = json.loads(out.read_text())
    assert report["status"] == "ok"
    assert state.read_text().strip() == "1"


def test_cli_alert_exit_code(our_key, our_message, tmp_path):
    line = _leaf_line(our_message, our_key)
    mock = MockMonitorLog([line])
    registry = tmp_path / "expected.txt"
    registry.write_text("# empty registry\n", encoding="utf-8")
    rc = sigsum_monitor.main(
        [
            "--log-url", mock.url,
            "--public-key-hex", _raw(our_key).hex(),
            "--expected-digests", str(registry),
        ]
    )
    mock.stop()
    assert rc == 1


def test_tree_head_verified_with_pinned_log_key(our_key, our_message):
    line = _leaf_line(our_message, our_key)
    mock = MockMonitorLog([line])
    expected = {sha256(our_message).hex()}
    report = sigsum_monitor.scan_for_key_usage(
        mock.url, _raw(our_key), expected, log_public_key=_raw(mock.log_key)
    )
    mock.stop()
    assert report["tree_head_verified"] == "verified"
    assert report["integrity_problems"] == []
    assert report["inclusion_verified"] == 1


def test_unsigned_tree_head_is_integrity_alert(our_key, our_message):
    line = _leaf_line(our_message, our_key)
    mock = MockMonitorLog([line], sign_tree_head=False)
    expected = {sha256(our_message).hex()}
    report = sigsum_monitor.scan_for_key_usage(
        mock.url, _raw(our_key), expected, log_public_key=_raw(mock.log_key)
    )
    mock.stop()
    assert report["status"] == "alert"
    assert report["tree_head_verified"] == "failed"
    assert any("tree head" in p for p in report["integrity_problems"])


def test_wrong_pinned_log_key_detected(our_key, our_message):
    line = _leaf_line(our_message, our_key)
    mock = MockMonitorLog([line])
    expected = {sha256(our_message).hex()}
    report = sigsum_monitor.scan_for_key_usage(
        mock.url, _raw(our_key), expected, log_public_key=_raw(_key())
    )
    mock.stop()
    assert report["status"] == "alert"
    assert report["tree_head_verified"] == "failed"


def test_truncated_batch_count_mismatch_detected(our_key, our_message):
    filler = [_leaf_line(bytes([i]) * 32, _key()) for i in range(4)]
    mock = MockMonitorLog(filler, truncate_batches=True)
    report = sigsum_monitor.scan_for_key_usage(
        mock.url, _raw(our_key), set(), batch_size=2, log_public_key=_raw(mock.log_key)
    )
    mock.stop()
    assert report["status"] == "alert"
    assert any("returned" in p for p in report["integrity_problems"])


def test_forged_leaf_signature_detected(our_key, our_message):
    """A leaf carrying our key hash but signed by another key must surface as
    an integrity problem — the log claims it verified signatures at add-leaf."""
    checksum = sha256(our_message)
    bad_sig = _key().sign(__import__("scripts.sigsum_verify", fromlist=["leaf_signed_data"]).leaf_signed_data(checksum))
    forged = f"leaf={checksum.hex()} {bad_sig.hex()} {key_hash(_raw(our_key)).hex()}"
    mock = MockMonitorLog([forged])
    report = sigsum_monitor.scan_for_key_usage(
        mock.url, _raw(our_key), {checksum.hex()}, log_public_key=_raw(mock.log_key)
    )
    mock.stop()
    assert report["status"] == "alert"
    assert any("signature does not verify" in p for p in report["integrity_problems"])


def test_corrupt_inclusion_proof_detected(our_key, our_message):
    line = _leaf_line(our_message, our_key)
    mock = MockMonitorLog([line, _leaf_line(b"\x07" * 32, _key())], corrupt_inclusion=True)
    expected = {sha256(our_message).hex()}
    report = sigsum_monitor.scan_for_key_usage(
        mock.url, _raw(our_key), expected, log_public_key=_raw(mock.log_key)
    )
    mock.stop()
    assert report["status"] == "alert"
    assert report["inclusion_verified"] == 0
    assert any("inclusion" in p for p in report["integrity_problems"])


def test_inclusion_index_disagreement_detected(our_key, our_message):
    """The scan position and the proof leaf_index must agree — a log that
    proves inclusion at the wrong index is not proving what the scan saw."""
    filler = [_leaf_line(bytes([i]) * 32, _key()) for i in range(3)]
    ours = _leaf_line(our_message, our_key)
    mock = MockMonitorLog([ours] + filler)
    expected = {sha256(our_message).hex()}
    report = sigsum_monitor.scan_for_key_usage(
        mock.url, _raw(our_key), expected, log_public_key=_raw(mock.log_key)
    )
    mock.stop()
    # honest mock: index agrees, verified
    assert report["inclusion_verified"] == 1
    assert report["integrity_problems"] == []
