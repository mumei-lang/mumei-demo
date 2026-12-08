"""Tests for scripts/sigsum_monitor.py against an in-process mock log."""
from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts import sigsum_monitor
from scripts.sigsum_verify import key_hash, sha256

REPO_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "sigsum-monitor.yml"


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


def _clean_python_env() -> dict[str, str]:
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    return env


def test_direct_script_invocation_without_pythonpath_succeeds(our_key, our_message, tmp_path):
    """CI invokes ``python3 scripts/sigsum_monitor.py`` without PYTHONPATH.

    Direct execution must resolve ``scripts.sigsum_verify`` cleanly from both
    the repository root and an arbitrary working directory.
    """
    line = _leaf_line(our_message, our_key)
    mock = MockMonitorLog([line])
    registry = tmp_path / "expected.txt"
    registry.write_text(sha256(our_message).hex() + "\n", encoding="utf-8")
    out_repo = tmp_path / "report-repo.json"
    out_other = tmp_path / "report-other.json"
    try:
        for cwd, out_path, script_arg in (
            (REPO_ROOT, out_repo, "scripts/sigsum_monitor.py"),
            (tmp_path, out_other, str(REPO_ROOT / "scripts" / "sigsum_monitor.py")),
        ):
            proc = subprocess.run(
                [
                    sys.executable,
                    script_arg,
                    "--log-url", mock.url,
                    "--public-key-hex", _raw(our_key).hex(),
                    "--expected-digests", str(registry),
                    "--log-public-key-hex", _raw(mock.log_key).hex(),
                    "--start-index", "0",
                    "--output", str(out_path),
                ],
                cwd=cwd,
                env=_clean_python_env(),
                capture_output=True,
                text=True,
                check=False,
            )
            assert proc.returncode == 0, proc.stderr
            report = json.loads(out_path.read_text(encoding="utf-8"))
            assert report["schema"] == sigsum_monitor.MONITOR_SCHEMA
            assert report["status"] == "ok"
            assert report["tree_head_verified"] == "verified"
    finally:
        mock.stop()


def test_direct_script_invocation_alert_writes_report_and_exits_1(our_key, our_message, tmp_path):
    line = _leaf_line(our_message, our_key)
    mock = MockMonitorLog([line])
    registry = tmp_path / "expected.txt"
    registry.write_text("# empty registry\n", encoding="utf-8")
    out = tmp_path / "report.json"
    try:
        proc = subprocess.run(
            [
                sys.executable,
                "scripts/sigsum_monitor.py",
                "--log-url", mock.url,
                "--public-key-hex", _raw(our_key).hex(),
                "--expected-digests", str(registry),
                "--log-public-key-hex", _raw(mock.log_key).hex(),
                "--output", str(out),
            ],
            cwd=REPO_ROOT,
            env=_clean_python_env(),
            capture_output=True,
            text=True,
            check=False,
        )
    finally:
        mock.stop()
    assert proc.returncode == 1
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["status"] == "alert"
    assert len(report["unexpected"]) == 1


@pytest.mark.parametrize(
    "extra_args",
    [
        ["--public-key-hex", "not-hex", "--expected-digests", "{registry}"],
        ["--public-key-hex", "aa" * 16, "--expected-digests", "{registry}"],
        ["--public-key-hex", "aa" * 32, "--expected-digests", "{missing}"],
        ["--public-key-hex", "aa" * 32, "--expected-digests", "{registry}", "--log-public-key-hex", "not-hex"],
        ["--public-key-hex", "aa" * 32, "--expected-digests", "{registry}", "--start-index", "-1"],
        ["--public-key-hex", "aa" * 32, "--expected-digests", "{registry}", "--batch-size", "0"],
    ],
)
def test_cli_config_errors_exit_3_without_report(tmp_path, extra_args):
    registry = tmp_path / "expected.txt"
    registry.write_text("# empty\n", encoding="utf-8")
    out = tmp_path / "report.json"
    formatted = [
        arg.format(registry=str(registry), missing=str(tmp_path / "missing.txt"))
        for arg in extra_args
    ]
    rc = sigsum_monitor.main(
        ["--log-url", "http://127.0.0.1:1", "--output", str(out), *formatted]
    )
    assert rc == 3
    assert not out.exists()


def test_workflow_misconfigured_public_key_fails_ci_without_filing_alert(tmp_path):
    proc, gh_calls = _run_workflow_scan_step(
        tmp_path,
        public_key_hex="not-hex",
    )
    assert proc.returncode == 3
    assert "::error::" in proc.stdout
    assert gh_calls == []


@pytest.mark.parametrize(
    "tree_head_body",
    [
        "size=notanint\nroot_hash=" + ("00" * 32) + "\nsignature=" + ("00" * 64) + "\n",
        "size=1\nroot_hash=zzzz\nsignature=" + ("00" * 64) + "\n",
        "size=1\nroot_hash=" + ("00" * 32) + "\nsignature=zzzz\n",
    ],
)
def test_malformed_tree_head_fields_raise_operational_error(our_key, monkeypatch, tree_head_body):
    monkeypatch.setattr(sigsum_monitor, "_get", lambda url, timeout=20.0: tree_head_body)
    with pytest.raises(sigsum_monitor.SigsumMonitorError):
        sigsum_monitor.scan_for_key_usage("http://example.invalid", _raw(our_key), set())


@pytest.mark.parametrize(
    "proof_body",
    [
        "leaf_index=notanint\n",
        "leaf_index=0\nnode_hash=zzzz\n",
    ],
)
def test_malformed_inclusion_proof_fields_raise_operational_error(monkeypatch, proof_body):
    monkeypatch.setattr(sigsum_monitor, "_get", lambda url, timeout=20.0: proof_body)
    with pytest.raises(sigsum_monitor.SigsumMonitorError):
        sigsum_monitor.fetch_inclusion_proof("http://example.invalid", 1, "00" * 32)


def _extract_workflow_scan_script() -> str:
    """Extract the exact bash script of the 'Scan log for unexpected key usage' step."""
    lines = WORKFLOW_PATH.read_text(encoding="utf-8").splitlines()
    step_idx = next(
        i for i, line in enumerate(lines)
        if line.strip() == "- name: Scan log for unexpected key usage"
    )
    run_idx = next(
        i for i in range(step_idx + 1, len(lines))
        if lines[i].lstrip().startswith("run: |")
    )
    run_indent = len(lines[run_idx]) - len(lines[run_idx].lstrip())
    body: list[str] = []
    content_indent: int | None = None
    for line in lines[run_idx + 1:]:
        if not line.strip():
            body.append("")
            continue
        indent = len(line) - len(line.lstrip())
        if indent <= run_indent:
            break
        if content_indent is None:
            content_indent = indent
        body.append(line[content_indent:])
    return "\n".join(body) + "\n"


def _run_workflow_scan_step(
    tmp_path: Path,
    *,
    monitor_script_text: str | None = None,
    log_url: str = "http://127.0.0.1:1",
    public_key_hex: str = "aa" * 32,
    log_key_hex: str = "",
    existing_issue_number: str = "",
    registry_text: str | None = None,
    stale_report_text: str | None = None,
) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    """Run the exact workflow step script in an isolated workspace with stubbed ``gh``."""
    work = tmp_path / "workspace"
    (work / "scripts").mkdir(parents=True)
    if monitor_script_text is None:
        (work / "scripts" / "sigsum_monitor.py").symlink_to(REPO_ROOT / "scripts" / "sigsum_monitor.py")
        (work / "scripts" / "sigsum_verify.py").symlink_to(REPO_ROOT / "scripts" / "sigsum_verify.py")
        init_src = REPO_ROOT / "scripts" / "__init__.py"
        if init_src.exists():
            (work / "scripts" / "__init__.py").symlink_to(init_src)
    else:
        (work / "scripts" / "sigsum_monitor.py").write_text(monitor_script_text, encoding="utf-8")

    if registry_text is not None:
        (work / "sigsum-expected-digests.txt").write_text(registry_text, encoding="utf-8")
    if stale_report_text is not None:
        (work / "sigsum-monitor-report.json").write_text(stale_report_text, encoding="utf-8")

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    gh_log = tmp_path / "gh.log"
    gh_stub = bin_dir / "gh"
    gh_stub.write_text(
        f"""#!/usr/bin/env bash
printf '%s\\n' "$*" >> {str(gh_log)!r}
if [ "$1" = "issue" ] && [ "$2" = "list" ]; then
  printf '%s' {existing_issue_number!r}
fi
exit 0
""",
        encoding="utf-8",
    )
    gh_stub.chmod(gh_stub.stat().st_mode | stat.S_IXUSR)

    # Ensure python3 on PATH resolves to the active test interpreter (which has cryptography).
    py_stub = bin_dir / "python3"
    py_stub.symlink_to(sys.executable)

    env = _clean_python_env()
    env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
    env["GH_TOKEN"] = "dummy-token"
    env["GITHUB_REPOSITORY"] = "mumei-lang/mumei-demo"
    env["GITHUB_SERVER_URL"] = "https://github.com"
    env["GITHUB_RUN_ID"] = "123456789"
    env["SIGSUM_LOG_URL"] = log_url
    env["SIGSUM_PUBLIC_KEY"] = public_key_hex
    env["SIGSUM_LOG_KEY"] = log_key_hex

    script = _extract_workflow_scan_script()
    proc = subprocess.run(
        ["bash", "-e", "-c", script],
        cwd=work,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    gh_calls = gh_log.read_text(encoding="utf-8").splitlines() if gh_log.exists() else []
    return proc, gh_calls


def test_workflow_startup_module_not_found_does_not_file_alert_issue(tmp_path):
    """Reproduce run 47791658616: ModuleNotFoundError exits 1 without a report
    and must fail the job without filing a key-misuse issue."""
    proc, gh_calls = _run_workflow_scan_step(
        tmp_path,
        monitor_script_text="import nonexistent_module_for_regression_test\n",
    )
    assert proc.returncode == 1
    assert "ModuleNotFoundError" in proc.stderr
    assert "::error::" in proc.stdout
    assert gh_calls == []


def test_workflow_stale_alert_report_is_cleared_before_startup_crash(tmp_path):
    stale = json.dumps(
        {
            "schema": sigsum_monitor.MONITOR_SCHEMA,
            "status": "alert",
            "unexpected": [{"checksum": "00" * 32, "leaf_index": 0}],
            "integrity_problems": [],
        }
    )
    proc, gh_calls = _run_workflow_scan_step(
        tmp_path,
        monitor_script_text="raise RuntimeError('startup boom')\n",
        stale_report_text=stale,
    )
    assert proc.returncode == 1
    assert "::error::" in proc.stdout
    assert gh_calls == []


@pytest.mark.parametrize(
    "fake_report",
    [
        "{not valid json",
        json.dumps({"schema": "wrong/v0", "status": "alert", "unexpected": [{"x": 1}], "integrity_problems": []}),
        json.dumps({"schema": sigsum_monitor.MONITOR_SCHEMA, "status": "ok", "unexpected": [], "integrity_problems": []}),
        json.dumps({"schema": sigsum_monitor.MONITOR_SCHEMA, "status": "alert", "unexpected": [], "integrity_problems": []}),
    ],
)
def test_workflow_exit_1_with_non_alert_or_corrupt_report_does_not_file_issue(tmp_path, fake_report):
    script = (
        "import sys\n"
        "from pathlib import Path\n"
        f"Path('sigsum-monitor-report.json').write_text({fake_report!r}, encoding='utf-8')\n"
        "sys.exit(1)\n"
    )
    proc, gh_calls = _run_workflow_scan_step(tmp_path, monitor_script_text=script)
    assert proc.returncode == 1
    assert "::error::" in proc.stdout
    assert gh_calls == []


def test_workflow_unexpected_nonzero_exit_code_fails_without_filing_issue(tmp_path):
    proc, gh_calls = _run_workflow_scan_step(
        tmp_path,
        monitor_script_text="import sys\nsys.exit(3)\n",
    )
    assert proc.returncode == 3
    assert "::error::" in proc.stdout
    assert gh_calls == []


def test_workflow_operational_failure_exit_2_warns_and_skips(tmp_path):
    proc, gh_calls = _run_workflow_scan_step(
        tmp_path,
        log_url="http://127.0.0.1:1",
    )
    assert proc.returncode == 0
    assert "::warning::" in proc.stdout
    assert gh_calls == []


def test_workflow_clean_scan_succeeds_without_filing_issue(our_key, our_message, tmp_path):
    line = _leaf_line(our_message, our_key)
    mock = MockMonitorLog([line])
    try:
        proc, gh_calls = _run_workflow_scan_step(
            tmp_path,
            log_url=mock.url,
            public_key_hex=_raw(our_key).hex(),
            log_key_hex=_raw(mock.log_key).hex(),
            registry_text=sha256(our_message).hex() + "\n",
        )
    finally:
        mock.stop()
    assert proc.returncode == 0, proc.stderr
    assert gh_calls == []


def test_workflow_genuine_unexpected_leaf_files_issue(our_key, our_message, tmp_path):
    line = _leaf_line(our_message, our_key)
    mock = MockMonitorLog([line])
    try:
        proc, gh_calls = _run_workflow_scan_step(
            tmp_path,
            log_url=mock.url,
            public_key_hex=_raw(our_key).hex(),
            log_key_hex=_raw(mock.log_key).hex(),
        )
    finally:
        mock.stop()
    assert proc.returncode == 1
    assert any(call.startswith("issue create ") for call in gh_calls), gh_calls
    assert not any(call.startswith("issue comment ") for call in gh_calls), gh_calls


def test_workflow_genuine_alert_comments_on_existing_issue(our_key, our_message, tmp_path):
    line = _leaf_line(our_message, our_key)
    mock = MockMonitorLog([line])
    try:
        proc, gh_calls = _run_workflow_scan_step(
            tmp_path,
            log_url=mock.url,
            public_key_hex=_raw(our_key).hex(),
            log_key_hex=_raw(mock.log_key).hex(),
            existing_issue_number="795",
        )
    finally:
        mock.stop()
    assert proc.returncode == 1
    assert any(call.startswith("issue comment 795 ") for call in gh_calls), gh_calls
    assert not any(call.startswith("issue create ") for call in gh_calls), gh_calls


def test_workflow_integrity_problem_alert_files_issue(our_key, our_message, tmp_path):
    line = _leaf_line(our_message, our_key)
    mock = MockMonitorLog([line], sign_tree_head=False)
    try:
        proc, gh_calls = _run_workflow_scan_step(
            tmp_path,
            log_url=mock.url,
            public_key_hex=_raw(our_key).hex(),
            log_key_hex=_raw(mock.log_key).hex(),
            registry_text=sha256(our_message).hex() + "\n",
        )
    finally:
        mock.stop()
    assert proc.returncode == 1
    assert any(call.startswith("issue create ") for call in gh_calls), gh_calls


def test_malformed_hex_leaf_for_our_key_stays_integrity_alert(our_key, monkeypatch):
    our_kh = key_hash(_raw(our_key)).hex()
    responses = {
        "/get-tree-head": f"size=1\nroot_hash={'00' * 32}\nsignature={'00' * 64}\n",
        "/get-leaves/0/1": f"leaf=nothex nothex {our_kh}\n",
    }

    def fake_get(url: str, timeout: float = 20.0) -> str:
        for suffix, body in responses.items():
            if url.endswith(suffix):
                return body
        raise AssertionError(f"unexpected URL {url}")

    monkeypatch.setattr(sigsum_monitor, "_get", fake_get)
    report = sigsum_monitor.scan_for_key_usage("http://example.invalid", _raw(our_key), set())
    assert report["status"] == "alert"
    assert any("malformed hex" in p for p in report["integrity_problems"])


def test_malformed_inclusion_proof_does_not_suppress_unexpected_leaf_alert(our_key, our_message, monkeypatch):
    line = _leaf_line(our_message, our_key)
    responses = {
        "/get-tree-head": f"size=1\nroot_hash={'00' * 32}\nsignature={'00' * 64}\n",
        "/get-leaves/0/1": line + "\n",
    }

    def fake_get(url: str, timeout: float = 20.0) -> str:
        for suffix, body in responses.items():
            if url.endswith(suffix):
                return body
        if "/get-inclusion-proof/" in url:
            return "leaf_index=0\nnode_hash=zzzz\n"
        raise AssertionError(f"unexpected URL {url}")

    monkeypatch.setattr(sigsum_monitor, "_get", fake_get)
    report = sigsum_monitor.scan_for_key_usage("http://example.invalid", _raw(our_key), set())
    assert report["status"] == "alert"
    assert len(report["unexpected"]) == 1
    assert any("inclusion proof" in p for p in report["integrity_problems"])


def test_transient_inclusion_proof_error_with_only_expected_leaves_raises_operational_error(
    our_key, our_message, monkeypatch
):
    line = _leaf_line(our_message, our_key)
    expected = {sha256(our_message).hex()}
    responses = {
        "/get-tree-head": f"size=1\nroot_hash={'00' * 32}\nsignature={'00' * 64}\n",
        "/get-leaves/0/1": line + "\n",
    }

    def fake_get(url: str, timeout: float = 20.0) -> str:
        for suffix, body in responses.items():
            if url.endswith(suffix):
                return body
        if "/get-inclusion-proof/" in url:
            raise sigsum_monitor.SigsumTransportError("HTTP 503 Service Unavailable")
        raise AssertionError(f"unexpected URL {url}")

    monkeypatch.setattr(sigsum_monitor, "_get", fake_get)
    with pytest.raises(sigsum_monitor.SigsumMonitorError, match="503"):
        sigsum_monitor.scan_for_key_usage("http://example.invalid", _raw(our_key), expected)


def test_transient_inclusion_proof_error_does_not_suppress_unexpected_leaf_alert(
    our_key, our_message, monkeypatch
):
    line = _leaf_line(our_message, our_key)
    responses = {
        "/get-tree-head": f"size=1\nroot_hash={'00' * 32}\nsignature={'00' * 64}\n",
        "/get-leaves/0/1": line + "\n",
    }

    def fake_get(url: str, timeout: float = 20.0) -> str:
        for suffix, body in responses.items():
            if url.endswith(suffix):
                return body
        if "/get-inclusion-proof/" in url:
            raise sigsum_monitor.SigsumTransportError("HTTP 503 Service Unavailable")
        raise AssertionError(f"unexpected URL {url}")

    monkeypatch.setattr(sigsum_monitor, "_get", fake_get)
    report = sigsum_monitor.scan_for_key_usage("http://example.invalid", _raw(our_key), set())
    assert report["status"] == "alert"
    assert len(report["unexpected"]) == 1
    assert any("503" in p for p in report["integrity_problems"])
