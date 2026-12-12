"""I3b GitHub issue-comment retrieval adapter tests.

All adapter subprocesses are local fake-gh fixtures or monkeypatched transport
fakes: no network, live GitHub API, LLM, measurement, target execution, or
semantic verdict parsing. Adapter production behavior performs no ingestion,
capture, materialization, attestation, or sealing; the only I3a ingest call is
the explicit offline compatibility fixture required by the I3b specification.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import stat
import subprocess
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "human_intake_github_adapter.py"
I1_SCRIPT = ROOT / "scripts" / "human_intake.py"
I3A_SCRIPT = ROOT / "scripts" / "human_intake_channel.py"

sys.path.insert(0, str(ROOT / "scripts"))
import human_intake_github_adapter as hga  # noqa: E402

SENTINEL = "GH-ADAPTER-SECRET-SENTINEL-do-not-leak"
COHORT = "a" * 64


@pytest.fixture(autouse=True)
def sibling_guard(tmp_path):
    sibling = tmp_path / "sibling-guard"
    sibling.write_bytes(b"sibling unchanged")
    yield sibling
    assert sibling.read_bytes() == b"sibling unchanged"


def run_cli(args, *, timeout=5, env=None):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        timeout=timeout,
        check=False,
        env=env,
    )


def payload(proc):
    assert proc.stdout, proc.stderr.decode("utf-8", "replace")
    return json.loads(proc.stdout.decode("utf-8"))


def make_fake_gh(tmp_path, stdout=b"{}", *, stderr=b"", rc=0, record_name="argv.json", echo_token=False) -> Path:
    record = tmp_path / record_name
    script = tmp_path / "fake-gh"
    token_line = "sys.stderr.buffer.write(os.environ.get('GH_TOKEN','').encode())\n" if echo_token else ""
    script.write_text(
        f"#!{sys.executable}\n"
        "import json, os, sys\n"
        f"sys.stdout.buffer.write({stdout!r})\n"
        f"sys.stderr.buffer.write({stderr!r})\n"
        f"{token_line}"
        f"open({str(record)!r}, 'w').write(json.dumps(sys.argv[1:]))\n"
        f"sys.exit({rc})\n"
    )
    script.chmod(0o700)
    return script


def success_args(fake_gh, transcript_out, *, repo="owner/repo", comment_id="42"):
    return [
        "fetch-issue-comment", "--repo", repo, "--comment-id", str(comment_id),
        "--transcript-out", str(transcript_out), "--gh-bin", str(fake_gh),
    ]


def expected_success(transcript: bytes) -> bytes:
    return (json.dumps({
        "byte_count": len(transcript),
        "status": "transcript_fetched",
        "transcript_sha256": hashlib.sha256(transcript).hexdigest(),
    }, sort_keys=True, separators=(",", ":")) + "\n").encode()


def init_i1_session(tmp_path) -> Path:
    session = tmp_path / "session"
    session.mkdir()
    proc = subprocess.run([
        sys.executable, str(I1_SCRIPT), "init", "--session-dir", str(session),
        "--workflow", "t7c2", "--sheet-kind", "reviewer-verdicts",
        "--review-stage", "single-stage", "--reviewer-pseudonym", "reviewer-one",
        "--cohort-binding-sha256", COHORT,
    ], capture_output=True, timeout=5, check=False)
    assert proc.returncode == 0, proc.stdout.decode() + proc.stderr.decode()
    return session


def test_success_exact_argv_stdout_bytes_mode_and_private_write_once(tmp_path):
    transcript = b'{"body":"exact bytes\\nnot reformatted","id":42}\n'
    fake = make_fake_gh(tmp_path, transcript)
    out = tmp_path / "transcript.json"
    proc = run_cli(success_args(fake, out, repo="octo_owner/re.po-1"))
    assert proc.returncode == 0, proc.stderr.decode()
    assert proc.stdout == expected_success(transcript)
    assert proc.stderr == b""
    assert out.read_bytes() == transcript
    assert stat.S_IMODE(out.stat().st_mode) == 0o600
    argv = json.loads((tmp_path / "argv.json").read_text())
    assert argv == ["api", "repos/octo_owner/re.po-1/issues/comments/42"]
    assert "pulls/comments" not in argv[1]


def test_success_writes_exactly_one_private_transcript_in_output_directory(tmp_path):
    transcript = b'{"body":"one object","id":7}'
    fake = make_fake_gh(tmp_path, transcript)
    output_dir = tmp_path / "output"
    output_dir.mkdir()
    out = output_dir / "transcript.json"
    proc = run_cli(success_args(fake, out, comment_id="7"))
    assert proc.returncode == 0
    assert [path.name for path in output_dir.iterdir()] == ["transcript.json"]
    assert out.read_bytes() == transcript
    assert stat.S_IMODE(out.stat().st_mode) == 0o600


def test_transport_stdout_is_never_semantically_reformatted(tmp_path):
    transcript = b"not-json\x00\xff\xd0 binary bytes"
    fake = make_fake_gh(tmp_path, transcript)
    out = tmp_path / "transcript.bin"
    proc = run_cli(success_args(fake, out))
    assert proc.returncode == 0
    assert out.read_bytes() == transcript
    assert proc.stdout == expected_success(transcript)


@pytest.mark.parametrize("repo", [
    "", "owner", "owner/", "/repo", "owner//repo", "owner/re.po/extra",
    "ow ner/repo", "owner/re po", "owner\n/repo", "owner/re\\po",
    ". /repo", "./repo", "../repo", "owner/.", "owner/..", "owner/...",
    "öwner/repo", "owner/reポ",
])
def test_repo_validation_rejects_bad_components_before_invocation(tmp_path, repo):
    fake = make_fake_gh(tmp_path, b"{}")
    out = tmp_path / "transcript.json"
    proc = run_cli(success_args(fake, out, repo=repo))
    assert proc.returncode != 0
    assert payload(proc)["status"] == "error"
    assert not out.exists()
    assert not (tmp_path / "argv.json").exists()


def test_repo_validation_rejects_nul_unit_level():
    owner, repo, problem = hga.validate_repo_name("owner\x00/repo")
    assert (owner, repo) == (None, None)
    assert problem


@pytest.mark.parametrize("comment_id", ["0", "-1", "+5", " 5", "1_0", "05", "", "５", "１２", "1 "])
def test_non_strict_lexical_comment_id_rejected_before_invocation(tmp_path, comment_id):
    fake = make_fake_gh(tmp_path, b"{}")
    out = tmp_path / "transcript.json"
    proc = run_cli(success_args(fake, out, comment_id=comment_id))
    assert proc.returncode != 0
    assert payload(proc)["status"] == "error"
    assert not out.exists()
    assert not (tmp_path / "argv.json").exists()


@pytest.mark.parametrize("value,ok", [
    ("1", True), ("922337203685477580799", True), ("9" * 5000, True), (1, False), (True, False),
    ("0", False), ("+1", False), ("01", False), ("1_0", False), ("５", False), ("", False),
])
def test_comment_id_unit_validation(value, ok):
    assert (hga.validate_comment_id(value) is None) is ok


def test_nonzero_gh_writes_no_transcript_and_never_leaks_stderr_stdout_or_token(tmp_path):
    secret_env = {"PATH": os.environ.get("PATH", ""), "GH_TOKEN": SENTINEL}
    fake = make_fake_gh(
        tmp_path,
        stdout=b"gh partial stdout must not leak",
        stderr=b"gh raw stderr must not leak",
        rc=7,
        echo_token=True,
    )
    out = tmp_path / "transcript.json"
    proc = run_cli(success_args(fake, out), env=secret_env)
    assert proc.returncode != 0
    assert proc.stdout == b'{"reason":"gh api exited nonzero (7)","status":"error"}\n'
    assert proc.stderr == b""
    combined = proc.stdout + proc.stderr
    assert SENTINEL.encode() not in combined
    assert b"raw stderr" not in combined
    assert b"partial stdout" not in combined
    assert not out.exists()


def test_empty_zero_exit_stdout_is_error_and_writes_no_transcript(tmp_path):
    fake = make_fake_gh(tmp_path, b"")
    out = tmp_path / "transcript.json"
    proc = run_cli(success_args(fake, out))
    assert proc.returncode != 0
    assert proc.stdout == b'{"reason":"gh api returned empty stdout","status":"error"}\n'
    assert proc.stderr == b""
    assert not out.exists()


@pytest.mark.parametrize("size,accepted", [(hga.MAX_TRANSCRIPT_BYTES, True), (hga.MAX_TRANSCRIPT_BYTES + 1, False)])
def test_transcript_size_cap_boundary_fail_closed_without_write_occupancy(tmp_path, monkeypatch, capsys, size, accepted):
    transcript = b"x" * size
    monkeypatch.setattr(hga, "run_gh_api", lambda argv: (transcript, None))
    out = tmp_path / "transcript.json"
    args = types.SimpleNamespace(repo="owner/repo", comment_id="1", transcript_out=str(out), gh_bin="gh")
    rc = hga.cmd_fetch_issue_comment(args)
    stdout = capsys.readouterr().out.encode()
    if accepted:
        assert rc == 0
        assert stdout == expected_success(transcript)
        assert out.read_bytes() == transcript
        assert stat.S_IMODE(out.stat().st_mode) == 0o600
    else:
        assert rc != 0
        assert stdout == b'{"reason":"gh api stdout exceeds transcript size cap","status":"error"}\n'
        assert not out.exists()
        assert list(tmp_path.glob("*.tmp-containment")) == []


def test_timeout_is_controlled_failure_without_transcript(tmp_path, monkeypatch, capsys):
    def timeout_run(argv, **kwargs):
        raise subprocess.TimeoutExpired(argv, hga.GH_TIMEOUT_SECONDS)

    monkeypatch.setattr(hga.subprocess, "run", timeout_run)
    out = tmp_path / "transcript.json"
    args = types.SimpleNamespace(repo="owner/repo", comment_id="1", transcript_out=str(out), gh_bin="gh")
    assert hga.cmd_fetch_issue_comment(args) != 0
    result = json.loads(capsys.readouterr().out)
    assert result == {"status": "error", "reason": "gh api timed out"}
    assert not out.exists()


def test_missing_or_nonexecutable_gh_is_controlled_failure(tmp_path):
    out = tmp_path / "transcript.json"
    missing = tmp_path / "missing-gh"
    proc = run_cli(success_args(missing, out))
    assert proc.returncode != 0
    assert payload(proc)["status"] == "error"
    assert not out.exists()


def test_edited_refetch_conflicts_and_original_write_once_bytes_survive(tmp_path):
    out = tmp_path / "transcript.json"
    first = make_fake_gh(tmp_path, b'{"body":"first","id":1}')
    assert run_cli(success_args(first, out)).returncode == 0
    before = out.read_bytes()
    second = make_fake_gh(tmp_path, b'{"body":"edited","id":1}', record_name="argv2.json")
    proc = run_cli(success_args(second, out))
    assert proc.returncode != 0
    assert payload(proc) == {"status": "error", "reason": "transcript write failed fail-closed"}
    assert out.read_bytes() == before


def test_identical_refetch_is_idempotent_success_without_content_change(tmp_path):
    transcript = b'{"body":"same","id":1}'
    fake = make_fake_gh(tmp_path, transcript)
    out = tmp_path / "transcript.json"
    assert run_cli(success_args(fake, out)).returncode == 0
    before = out.stat()
    proc = run_cli(success_args(fake, out))
    assert proc.returncode == 0
    assert proc.stdout == expected_success(transcript)
    after = out.stat()
    assert out.read_bytes() == transcript
    assert before.st_mtime_ns == after.st_mtime_ns
    assert before.st_ctime_ns == after.st_ctime_ns
    assert stat.S_IMODE(after.st_mode) == 0o600


def test_output_symlink_write_through_victim_refused_bytes_and_timestamps_unchanged(tmp_path):
    victim = tmp_path / "victim"
    victim.write_bytes(b"victim bytes")
    out = tmp_path / "transcript.json"
    out.symlink_to(victim)
    before = victim.stat()
    fake = make_fake_gh(tmp_path, b"attacker controlled replacement")
    proc = run_cli(success_args(fake, out))
    assert proc.returncode != 0
    after = victim.stat()
    assert victim.read_bytes() == b"victim bytes"
    assert (before.st_mtime_ns, before.st_ctime_ns) == (after.st_mtime_ns, after.st_ctime_ns)


def test_byte_identical_symlink_victim_still_refused_without_write_through(tmp_path):
    transcript = b"byte-identical victim bytes"
    victim = tmp_path / "victim"
    victim.write_bytes(transcript)
    out = tmp_path / "transcript.json"
    out.symlink_to(victim)
    before = victim.stat()
    fake = make_fake_gh(tmp_path, transcript)
    proc = run_cli(success_args(fake, out))
    assert proc.returncode != 0
    after = victim.stat()
    assert victim.read_bytes() == transcript
    assert (before.st_mtime_ns, before.st_ctime_ns) == (after.st_mtime_ns, after.st_ctime_ns)


def test_dangling_symlink_output_is_refused_without_creating_target(tmp_path):
    missing_victim = tmp_path / "absent-victim"
    out = tmp_path / "transcript.json"
    out.symlink_to(missing_victim)
    fake = make_fake_gh(tmp_path, b"replacement")
    proc = run_cli(success_args(fake, out))
    assert proc.returncode != 0
    assert not missing_victim.exists()
    assert out.is_symlink()


def test_fifo_output_is_refused_without_open_or_hang(tmp_path):
    out = tmp_path / "transcript.fifo"
    os.mkfifo(out)
    fake = make_fake_gh(tmp_path, b"{}")
    proc = run_cli(success_args(fake, out), timeout=2)
    assert proc.returncode != 0
    assert payload(proc)["status"] == "error"


def test_directory_and_conflicting_regular_output_are_refused(tmp_path):
    directory = tmp_path / "as-directory"
    directory.mkdir()
    fake = make_fake_gh(tmp_path, b"new bytes")
    proc = run_cli(success_args(fake, directory))
    assert proc.returncode != 0

    regular = tmp_path / "regular"
    regular.write_bytes(b"old bytes")
    proc = run_cli(success_args(fake, regular))
    assert proc.returncode != 0
    assert regular.read_bytes() == b"old bytes"


def test_symlinked_output_parent_is_refused(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    alias = tmp_path / "alias"
    alias.symlink_to(real, target_is_directory=True)
    out = alias / "transcript.json"
    fake = make_fake_gh(tmp_path, b"{}")
    proc = run_cli(success_args(fake, out))
    assert proc.returncode != 0
    assert not (real / "transcript.json").exists()


def test_write_fault_after_temp_write_has_no_success_or_partial_target_or_sibling_damage(tmp_path, monkeypatch, capsys):
    sibling = tmp_path / "sibling"
    sibling.write_bytes(b"sibling unchanged")
    link_calls = []

    def failing_link(src, dst):
        link_calls.append((src, dst))
        raise OSError("injected final-link failure")

    # The fault is after the real containment helper has written bytes into its
    # randomized temporary sibling, so target absence is a meaningful oracle.
    monkeypatch.setattr(hga.ec.os, "link", failing_link)
    monkeypatch.setattr(hga, "run_gh_api", lambda argv: (b"fetched bytes", None))
    out = tmp_path / "transcript.json"
    args = types.SimpleNamespace(repo="owner/repo", comment_id="1", transcript_out=str(out), gh_bin="gh")
    assert hga.cmd_fetch_issue_comment(args) != 0
    result = json.loads(capsys.readouterr().out)
    assert result == {"status": "error", "reason": "transcript write failed fail-closed"}
    assert link_calls
    assert not out.exists()
    assert list(tmp_path.glob("*.tmp-containment")) == []
    assert sibling.read_bytes() == b"sibling unchanged"


def test_subprocess_invocation_never_uses_shell_and_exact_endpoint(monkeypatch):
    calls = []

    def fake_run(argv, **kwargs):
        calls.append((argv, kwargs))
        return types.SimpleNamespace(returncode=1, stdout=b"", stderr=b"hidden")

    monkeypatch.setattr(hga.subprocess, "run", fake_run)
    transcript, error = hga.run_gh_api(hga.build_gh_api_argv("fake-gh", "owner", "repo", "123"))
    assert transcript is None
    assert error == "gh api exited nonzero (1)"
    argv, kwargs = calls[0]
    assert argv == ["fake-gh", "api", "repos/owner/repo/issues/comments/123"]
    assert kwargs.get("shell") is not True
    assert kwargs["timeout"] == 30
    assert kwargs["check"] is False


def test_adapter_source_has_no_i3a_ingestion_or_semantic_mapper_dependency():
    source = (ROOT / "scripts" / "human_intake_github_adapter.py").read_text()
    assert "human_intake_channel" not in source
    assert "ingest-file" not in source
    assert "capture-evidence" not in source
    assert "cmd_materialize" not in source
    assert "auto_provisional" not in source
    assert "pulls/comments" not in source


def test_offline_i3a_ingests_adapter_generated_transcript_byte_exactly(tmp_path):
    body = '{"sheet":"日本語 😀","rows":["exact"]}\r\n'
    transcript = json.dumps({"body": body, "id": 99}, ensure_ascii=False).encode("utf-8")
    fake = make_fake_gh(tmp_path, transcript)
    transcript_out = tmp_path / "github-transcript.json"
    proc = run_cli(success_args(fake, transcript_out, comment_id="99"))
    assert proc.returncode == 0

    session = init_i1_session(tmp_path)
    ingest = subprocess.run([
        sys.executable, str(I3A_SCRIPT), "ingest-file", "--session-dir", str(session),
        "--purpose", "judgment-answer", "--channel", "github-issue-comment",
        "--capture-method", "platform-export", "--retrieval-method", "github-api",
        "--derive-content", "--transport-transcript-file", str(transcript_out),
        "--extraction-rule", "github-comment-body-json-string-v0",
    ], capture_output=True, timeout=5, check=False)
    assert ingest.returncode == 0, ingest.stdout.decode() + ingest.stderr.decode()
    evidence = json.loads((session / "channel-evidence-000001.json").read_text())
    assert base64.b64decode(evidence["content_base64"], validate=True) == body.encode("utf-8")
    assert base64.b64decode(evidence["transport_transcript"]["transcript_base64"], validate=True) == transcript
    assert evidence["transport_transcript"]["transcript_sha256"] == hashlib.sha256(transcript).hexdigest()
    assert evidence["source"]["platform_object_id"] == "99"
