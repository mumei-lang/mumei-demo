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
    """Mock sigsum log serving get-tree-head and half-open get-leaves."""

    def __init__(self, leaf_lines: list[str], reachable=True):
        self.leaf_lines = leaf_lines
        self.reachable = reachable
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                if self.path == "/get-tree-head":
                    payload = f"size={len(outer.leaf_lines)}\nroot_hash={'00' * 32}\nsignature={'00' * 64}\n"
                elif self.path.startswith("/get-leaves/"):
                    _, _, start, end = self.path.split("/")
                    start_i, end_i = int(start), int(end)
                    payload = "".join(
                        line + "\n" for line in outer.leaf_lines[start_i:end_i]
                    )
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

    def stop(self):
        self.server.shutdown()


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
