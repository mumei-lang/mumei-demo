"""I3a offline channel-evidence intake tests.

Fixture-only tests. No network, LLM, measurement, target execution, validator,
materialization, attestation presentation, sealing, or scoring path.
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
SCRIPT = ROOT / "scripts" / "human_intake_channel.py"
I1_SCRIPT = ROOT / "scripts" / "human_intake.py"

sys.path.insert(0, str(ROOT / "scripts"))
import human_intake as hi  # noqa: E402
import human_intake_channel as hic  # noqa: E402

COHORT = "a" * 64
SENTINEL = "RAW-SHEET-SENTINEL-do-not-leak"


def run_cli(args, *, input_bytes=None, timeout=5):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        input=input_bytes,
        capture_output=True,
        timeout=timeout,
        check=False,
    )


def run_i1(args, *, input_bytes=None):
    return subprocess.run(
        [sys.executable, str(I1_SCRIPT), *args],
        input=input_bytes,
        capture_output=True,
        timeout=5,
        check=False,
    )


def payload(proc):
    assert proc.stdout, proc.stderr.decode("utf-8", "replace")
    return json.loads(proc.stdout.decode("utf-8"))


def init_session(tmp_path) -> Path:
    session = tmp_path / "session"
    session.mkdir()
    proc = run_i1([
        "init", "--session-dir", str(session), "--workflow", "t7c2",
        "--sheet-kind", "reviewer-verdicts", "--review-stage", "single-stage",
        "--reviewer-pseudonym", "reviewer-one", "--cohort-binding-sha256", COHORT,
    ])
    assert proc.returncode == 0, proc.stdout.decode() + proc.stderr.decode()
    return session


def write_sheet(tmp_path, data: bytes = b'{"schema":"sheet","rows":[]}\n') -> Path:
    path = tmp_path / "sheet.json"
    path.write_bytes(data)
    return path


def base_ingest_args(session, content_path):
    return [
        "ingest-file", "--session-dir", str(session),
        "--purpose", "judgment-answer", "--channel", "manual-terminal",
        "--capture-method", "direct-entry", "--retrieval-method", "operator-file",
        "--content-file", str(content_path),
    ]


def ingest_file(session, content_path, extra=()):
    proc = run_cli(base_ingest_args(session, content_path) + list(extra))
    assert proc.returncode == 0, proc.stdout.decode() + proc.stderr.decode()
    return payload(proc)


def capture_evidence(session, index=1):
    return run_cli(["capture-evidence", "--session-dir", str(session), "--evidence-index", str(index)])


def read_json(path):
    return json.loads(path.read_text())


SESSION_ID = "2" * 32
NONCE = "3" * 32
ISSUED = "2026-01-01T00:00:00Z"
ACQUIRED = "2026-01-01T00:00:01Z"
CAPTURED = "2026-01-01T00:00:02Z"
LINKED = "2026-01-01T00:00:03Z"


def fixed_challenge():
    return {
        "schema": hi.CHALLENGE_SCHEMA,
        "intake_session_id": SESSION_ID,
        "workflow": "t7c2",
        "sheet_kind": "reviewer-verdicts",
        "review_stage": "single-stage",
        "reviewer_pseudonym": "reviewer-one",
        "cohort_binding_sha256": COHORT,
        "challenge_nonce": NONCE,
        "prior_stage_provenance_sha256": None,
        "issued_at_utc": ISSUED,
        "privacy_class": "private",
        "boundary": hi.BOUNDARY,
    }


def fixed_session(tmp_path) -> Path:
    session = tmp_path / "session"
    session.mkdir()
    target = session / "challenge.json"
    target.write_bytes(hi.canonical_bytes(fixed_challenge()))
    target.chmod(0o600)
    return session


def ingest_args(session, content_path, **overrides):
    values = {
        "session_dir": str(session),
        "purpose": "judgment-answer",
        "channel": "manual-terminal",
        "capture_method": "direct-entry",
        "retrieval_method": "operator-file",
        "content_file": str(content_path) if content_path is not None else None,
        "derive_content": False,
        "transport_transcript_file": None,
        "extraction_rule": None,
        "channel_locator": None,
        "platform_object_id": None,
        "platform_actor": None,
        "evidence_strength": "direct-human-terminal",
        "notes": None,
        "mediated": False,
        "mediator_type": None,
        "mediator_identity": None,
        "mediation_description": None,
    }
    values.update(overrides)
    return types.SimpleNamespace(**values)


def json_stdout(capsys):
    return json.loads(capsys.readouterr().out)


def write_fixed_capture(session, evidence, content: bytes, index=1):
    capture = {
        "schema": hi.CAPTURE_SCHEMA,
        "intake_session_id": SESSION_ID,
        "capture_index": index,
        "purpose": evidence["purpose"],
        "channel": evidence["channel"],
        "raw_content_base64": base64.b64encode(content).decode(),
        "raw_content_sha256": hashlib.sha256(content).hexdigest(),
        "raw_content_byte_count": len(content),
        "captured_at_utc": CAPTURED,
        "capture_method": evidence["capture_method"],
        "channel_actor": evidence["channel_actor"],
        "challenge_nonce": NONCE,
        "mediation": evidence["mediation"],
        "privacy_class": "private",
        "boundary": hi.BOUNDARY,
    }
    target = session / f"capture-{index:06d}.json"
    target.write_bytes(hi.canonical_bytes(capture))
    target.chmod(0o600)
    return capture


def test_end_to_end_offline_ingest_capture_link_unicode_exact(tmp_path):
    session = init_session(tmp_path)
    sheet_bytes = '{"row":"日本語","crlf":"a\\r\\nb"}\n'.encode()
    sheet = write_sheet(tmp_path, sheet_bytes)
    ingested = ingest_file(session, sheet)
    assert ingested["status"] == "channel_evidence_recorded"
    evidence_path = session / "channel-evidence-000001.json"
    link_path = session / "channel-capture-link-000001.json"
    assert stat.S_IMODE(evidence_path.stat().st_mode) == 0o600
    evidence = read_json(evidence_path)
    assert list(evidence) == [
        "schema", "intake_session_id", "channel_evidence_index", "purpose", "channel",
        "capture_method", "challenge_nonce", "content_base64", "content_sha256",
        "content_byte_count", "acquired_at_utc", "source", "channel_actor", "mediation",
        "transport_transcript", "privacy_class", "boundary",
    ]
    assert base64.b64decode(evidence["content_base64"], validate=True) == sheet_bytes
    assert evidence["content_sha256"] == hashlib.sha256(sheet_bytes).hexdigest()
    assert evidence["boundary"] == hic.CHANNEL_BOUNDARY

    proc = capture_evidence(session)
    assert proc.returncode == 0, proc.stdout.decode()
    out = payload(proc)
    assert out["status"] == "channel_capture_linked"
    capture = read_json(session / "capture-000001.json")
    assert base64.b64decode(capture["raw_content_base64"], validate=True) == sheet_bytes
    assert capture["channel_actor"] == evidence["channel_actor"]
    assert capture["mediation"] == evidence["mediation"]
    assert stat.S_IMODE(link_path.stat().st_mode) == 0o600
    link = read_json(link_path)
    assert link["channel_evidence_sha256"] == hashlib.sha256(evidence_path.read_bytes()).hexdigest()
    assert link["capture_artifact_sha256"] == hashlib.sha256((session / "capture-000001.json").read_bytes()).hexdigest()
    assert link["content_sha256"] == evidence["content_sha256"]

    status = payload(run_cli(["status", "--session-dir", str(session)]))
    assert status["evidence"] == [{
        "channel_evidence_index": 1,
        "state": "LINKED",
        "purpose": "judgment-answer",
        "channel": "manual-terminal",
        "content_sha256": evidence["content_sha256"],
    }]
    assert status["inconsistencies"] == []
    assert status["session_state"] == "open"


def test_capture_evidence_idempotent_existing_link_does_not_reinvoke_i1(tmp_path, monkeypatch, capsys):
    session = init_session(tmp_path)
    sheet = write_sheet(tmp_path)
    ingest_file(session, sheet)
    assert capture_evidence(session).returncode == 0

    def forbidden(*args, **kwargs):
        raise AssertionError("I1 capture must not be reinvoked for an existing valid link")

    monkeypatch.setattr(hic, "run_i1_capture", forbidden)
    args = types.SimpleNamespace(session_dir=str(session), evidence_index=1)
    assert hic.cmd_capture_evidence(args) == 0
    assert json_stdout(capsys)["status"] == "channel_capture_linked"


def test_fake_i1_subprocess_monkeypatch_shape_and_exact_binding(tmp_path, monkeypatch, capsys):
    session = init_session(tmp_path)
    sheet = write_sheet(tmp_path, b"fake-i1-fixture\n")
    ingest_file(session, sheet)

    def fake_run(script_path, session_dir, evidence, content):
        assert Path(script_path).name == "human_intake.py"
        assert content == b"fake-i1-fixture\n"
        assert evidence["content_sha256"] == hashlib.sha256(content).hexdigest()
        proc = run_i1([
            "capture", "--session-dir", str(session_dir), "--purpose", evidence["purpose"],
            "--channel", evidence["channel"], "--capture-method", evidence["capture_method"],
            "--raw-file", "-", "--evidence-strength", evidence["channel_actor"]["evidence_strength"],
        ], input_bytes=content)
        assert proc.returncode == 0
        return payload(proc), []

    monkeypatch.setattr(hic, "run_i1_capture", fake_run)
    args = types.SimpleNamespace(session_dir=str(session), evidence_index=1)
    assert hic.cmd_capture_evidence(args) == 0
    assert json_stdout(capsys)["capture_index"] == 1


def test_github_json_string_extraction_unicode_crlf_and_object_id(tmp_path):
    session = init_session(tmp_path)
    body = '{"sheet":"日本語","line":"a\\r\\nb"}\n'
    transcript = json.dumps({
        "body": body,
        "id": 123,
        "user": {"login": "reviewer-platform"},
        "html_url": "https://github.com/mumei-lang/mumei-demo/issues/1#issuecomment-123",
    }, ensure_ascii=False).encode()
    transcript_path = tmp_path / "github.json"
    transcript_path.write_bytes(transcript)
    proc = run_cli([
        "ingest-file", "--session-dir", str(session), "--purpose", "judgment-answer",
        "--channel", "github-issue-comment", "--capture-method", "platform-export",
        "--retrieval-method", "github-api", "--derive-content",
        "--transport-transcript-file", str(transcript_path),
        "--extraction-rule", "github-comment-body-json-string-v0",
        "--evidence-strength", "platform-account-observed",
    ])
    assert proc.returncode == 0, proc.stdout.decode()
    evidence = read_json(session / "channel-evidence-000001.json")
    assert base64.b64decode(evidence["content_base64"], validate=True) == body.encode()
    assert evidence["source"]["platform_object_id"] == "123"
    assert evidence["source"]["channel_locator"] == "https://github.com/mumei-lang/mumei-demo/issues/1#issuecomment-123"
    assert evidence["channel_actor"]["platform_actor"] == "reviewer-platform"
    assert base64.b64decode(evidence["transport_transcript"]["transcript_base64"], validate=True) == transcript


@pytest.mark.parametrize("escape", [
    "\\ud800",
    "\\udc00",
    "\\ud800\\ud800",
    "a\\ud800b",
])
def test_github_lone_surrogate_extraction_fail_closed(escape):
    transcript = ('{"body":"' + escape + '","id":5}').encode("ascii")
    content, metadata, problems = hic.extract_transcript_content("github-comment-body-json-string-v0", transcript)
    assert content is None
    assert metadata == {}
    assert any("no exact UTF-8 encoding" in problem for problem in problems)


def test_github_escaped_unicode_pairs_and_astral_roundtrip_exact():
    transcript = b'{"body":"ascii caf\\u00e9 \\ud83d\\ude00 end","id":5}'
    content, metadata, problems = hic.extract_transcript_content("github-comment-body-json-string-v0", transcript)
    assert problems == []
    assert content == "ascii café 😀 end".encode("utf-8")
    assert metadata["platform_object_id"] == "5"


def lone_surrogate_evidence_bytes():
    content = b"x"
    transcript = b'{"body":"\\ud800","id":5}'
    evidence = {
        "schema": hic.CHANNEL_EVIDENCE_SCHEMA,
        "intake_session_id": SESSION_ID,
        "channel_evidence_index": 1,
        "purpose": "judgment-answer",
        "channel": "github-issue-comment",
        "capture_method": "platform-export",
        "challenge_nonce": NONCE,
        "content_base64": base64.b64encode(content).decode(),
        "content_sha256": hashlib.sha256(content).hexdigest(),
        "content_byte_count": len(content),
        "acquired_at_utc": ACQUIRED,
        "source": {"retrieval_method": "manual-export", "channel_locator": "", "platform_object_id": "5"},
        "channel_actor": {
            "claimed_reviewer_pseudonym": "reviewer-one", "platform_actor": None,
            "evidence_strength": "unknown", "notes": "",
        },
        "mediation": {"mediated": False, "mediator_type": "none", "mediator_identity": "", "mediation_description": ""},
        "transport_transcript": {
            "transcript_base64": base64.b64encode(transcript).decode(),
            "transcript_sha256": hashlib.sha256(transcript).hexdigest(),
            "transcript_byte_count": len(transcript),
            "extraction_rule": "github-comment-body-json-string-v0",
        },
        "privacy_class": "private",
        "boundary": hic.CHANNEL_BOUNDARY,
    }
    return hi.canonical_bytes(evidence)


def test_validate_artifact_lone_surrogate_invalid_exact_stdout_no_traceback(tmp_path):
    artifact = tmp_path / "artifact.json"
    artifact.write_bytes(lone_surrogate_evidence_bytes())
    proc = run_cli(["validate-artifact", str(artifact)])
    assert proc.returncode == 0
    assert b"Traceback" not in proc.stderr
    out = payload(proc)
    assert set(out) == {"status", "problems"}
    assert out["status"] == "invalid"
    assert any("github extraction transcript invalid" in problem for problem in out["problems"])


def test_scan_status_and_mutation_lone_surrogate_artifact_controlled_refusal(tmp_path):
    session = fixed_session(tmp_path)
    target = session / "channel-evidence-000001.json"
    target.write_bytes(lone_surrogate_evidence_bytes())
    target.chmod(0o600)
    proc = run_cli(["status", "--session-dir", str(session)])
    assert proc.returncode == 0
    assert b"Traceback" not in proc.stderr
    status = payload(proc)
    assert status["session_state"] == "conflict"
    assert any("github extraction transcript invalid" in problem for problem in status["inconsistencies"])

    proc = run_cli(["link", "--session-dir", str(session), "--evidence-index", "1"])
    assert proc.returncode != 0
    assert b"Traceback" not in proc.stderr
    assert payload(proc)["status"] == "error"
    assert b"channel artifact contamination" in proc.stdout


def test_ingest_derive_lone_surrogate_transcript_controlled_refusal(tmp_path):
    session = init_session(tmp_path)
    transcript = tmp_path / "github-lone-surrogate.json"
    transcript.write_bytes(b'{"body":"before \\udc00 after","id":5}')
    proc = run_cli([
        "ingest-file", "--session-dir", str(session), "--purpose", "judgment-answer",
        "--channel", "github-issue-comment", "--capture-method", "platform-export",
        "--retrieval-method", "manual-export", "--derive-content",
        "--transport-transcript-file", str(transcript),
        "--extraction-rule", "github-comment-body-json-string-v0",
    ])
    assert proc.returncode != 0
    assert b"Traceback" not in proc.stderr
    assert payload(proc)["status"] == "error"
    assert not (session / "channel-evidence-000001.json").exists()


def test_github_extra_transport_metadata_preserved_but_verdict_never_interpreted(tmp_path):
    session = init_session(tmp_path)
    transcript_path = tmp_path / "github.json"
    transcript_path.write_text(json.dumps({"body": "approve", "id": 1, "user": {"login": "x"}, "extra": "ignored-transport-metadata"}))
    proc = run_cli([
        "ingest-file", "--session-dir", str(session), "--purpose", "judgment-answer",
        "--channel", "github-issue-comment", "--capture-method", "platform-export",
        "--retrieval-method", "github-api", "--derive-content",
        "--transport-transcript-file", str(transcript_path),
        "--extraction-rule", "github-comment-body-json-string-v0",
    ])
    assert proc.returncode == 0, proc.stdout.decode()
    evidence = read_json(session / "channel-evidence-000001.json")
    assert base64.b64decode(evidence["content_base64"], validate=True) == b"approve"
    assert evidence["channel_actor"]["platform_actor"] == "x"
    assert "approval" not in evidence
    assert "verdict" not in evidence


@pytest.mark.parametrize("bad", [
    '{"id":1,"id":2,"body":"x"}',
    '{"id":1,"body":NaN}',
    '{"id":1,"body":1e999}',
])
def test_github_transcript_strict_json_duplicate_nonfinite_overflow_rejected(tmp_path, bad):
    session = init_session(tmp_path)
    transcript_path = tmp_path / "github.json"
    transcript_path.write_text(bad)
    proc = run_cli([
        "ingest-file", "--session-dir", str(session), "--purpose", "judgment-answer",
        "--channel", "github-issue-comment", "--capture-method", "platform-export",
        "--retrieval-method", "manual-export", "--derive-content",
        "--transport-transcript-file", str(transcript_path),
        "--extraction-rule", "github-comment-body-json-string-v0",
    ])
    assert proc.returncode != 0
    assert not (session / "channel-evidence-000001.json").exists()


def test_empty_or_partial_input_never_becomes_evidence(tmp_path):
    session = init_session(tmp_path)
    empty = write_sheet(tmp_path, b"")
    proc = run_cli(base_ingest_args(session, empty))
    assert proc.returncode != 0
    assert payload(proc)["status"] == "error"
    assert not (session / "channel-evidence-000001.json").exists()


def test_fifo_content_input_zero_read_no_hang(tmp_path):
    session = init_session(tmp_path)
    fifo = tmp_path / "input.fifo"
    os.mkfifo(fifo)
    proc = run_cli(base_ingest_args(session, fifo), timeout=2)
    assert proc.returncode != 0
    assert payload(proc)["status"] == "error"
    assert not (session / "channel-evidence-000001.json").exists()


def test_fifo_validate_artifact_zero_read_no_hang(tmp_path):
    fifo = tmp_path / "artifact.fifo"
    os.mkfifo(fifo)
    proc = run_cli(["validate-artifact", str(fifo)], timeout=2)
    assert proc.returncode != 0
    assert payload(proc)["status"] == "error"


def test_symlink_input_never_followed_and_victim_bytes_unchanged(tmp_path):
    session = init_session(tmp_path)
    victim = tmp_path / "victim.json"
    victim.write_bytes(b"victim-original")
    link = tmp_path / "input-link"
    link.symlink_to(victim)
    before = victim.stat()
    proc = run_cli(base_ingest_args(session, link))
    after = victim.stat()
    assert proc.returncode != 0
    assert victim.read_bytes() == b"victim-original"
    assert (before.st_mtime_ns, before.st_ctime_ns) == (after.st_mtime_ns, after.st_ctime_ns)


def test_symlink_output_occupant_byte_identical_victim_not_rewritten(tmp_path):
    session = init_session(tmp_path)
    sheet = write_sheet(tmp_path)
    victim = tmp_path / "victim"
    victim.write_bytes(b"original")
    occupant = session / "channel-evidence-000001.json"
    occupant.symlink_to(victim)
    before = victim.stat()
    proc = run_cli(base_ingest_args(session, sheet))
    after = victim.stat()
    assert proc.returncode != 0
    assert victim.read_bytes() == b"original"
    assert (before.st_mtime_ns, before.st_ctime_ns) == (after.st_mtime_ns, after.st_ctime_ns)


def test_conflicting_regular_occupant_never_overwritten(tmp_path):
    session = init_session(tmp_path)
    sheet = write_sheet(tmp_path)
    occupant = session / "channel-evidence-000001.json"
    occupant.write_bytes(b"conflicting occupant")
    proc = run_cli(base_ingest_args(session, sheet))
    assert proc.returncode != 0
    assert occupant.read_bytes() == b"conflicting occupant"


def test_parent_symlink_output_closure_refused(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    real_session = init_session(tmp_path)
    aliased = tmp_path / "aliased"
    aliased.symlink_to(real_session, target_is_directory=True)
    sheet = write_sheet(tmp_path)
    args = base_ingest_args(aliased, sheet)
    proc = run_cli(args)
    assert proc.returncode != 0
    assert not (outside / "channel-evidence-000001.json").exists()


def test_provenance_occupant_even_malformed_refuses_ingestion(tmp_path):
    session = init_session(tmp_path)
    sheet = write_sheet(tmp_path)
    (session / "provenance.json").write_bytes(b"not-json")
    proc = run_cli(base_ingest_args(session, sheet))
    assert proc.returncode != 0
    assert b"provenance occupant" in proc.stdout
    assert not (session / "channel-evidence-000001.json").exists()


def test_second_attestation_purpose_evidence_rejected(tmp_path):
    session = init_session(tmp_path)
    sheet = write_sheet(tmp_path)
    args = base_ingest_args(session, sheet)
    args[args.index("judgment-answer")] = "attestation"
    first = run_cli(args)
    assert first.returncode == 0
    second = run_cli(args)
    assert second.returncode != 0
    assert len(list(session.glob("channel-evidence-*.json"))) == 1


def test_integrity_violation_fail_closed_no_channel_write(tmp_path):
    session = init_session(tmp_path)
    foreign = tmp_path / "foreign"
    foreign.mkdir()
    proc = run_i1([
        "init", "--session-dir", str(foreign), "--workflow", "t7c2",
        "--sheet-kind", "reviewer-verdicts", "--review-stage", "single-stage",
        "--reviewer-pseudonym", "reviewer-one", "--cohort-binding-sha256", COHORT,
    ])
    assert proc.returncode == 0
    foreign_capture = run_i1([
        "capture", "--session-dir", str(foreign), "--purpose", "judgment-answer",
        "--channel", "manual-terminal", "--capture-method", "direct-entry", "--raw-file", "-",
    ], input_bytes=b"foreign")
    assert foreign_capture.returncode == 0
    (session / "capture-000001.json").write_bytes((foreign / "capture-000001.json").read_bytes())
    sheet = write_sheet(tmp_path)
    proc = run_cli(base_ingest_args(session, sheet))
    assert proc.returncode != 0
    assert b"session integrity violation" in proc.stdout
    assert not (session / "channel-evidence-000001.json").exists()


def test_link_recovery_after_capture_success_link_failure_window(tmp_path):
    session = init_session(tmp_path)
    sheet = write_sheet(tmp_path, b"recovery-window\n")
    ingest_file(session, sheet)
    raw = (session / "channel-evidence-000001.json").read_bytes()
    evidence = json.loads(raw)
    # Simulate the explicit recoverable window: I1 capture exists, no link exists.
    proc = run_i1([
        "capture", "--session-dir", str(session), "--purpose", "judgment-answer",
        "--channel", "manual-terminal", "--capture-method", "direct-entry", "--raw-file", "-",
    ], input_bytes=base64.b64decode(evidence["content_base64"]))
    assert proc.returncode == 0
    assert not (session / "channel-capture-link-000001.json").exists()
    status = payload(run_cli(["status", "--session-dir", str(session)]))
    assert status["evidence"][0]["state"] == "CAPTURE_RECORDED"
    proc = run_cli(["link", "--session-dir", str(session), "--evidence-index", "1"])
    assert proc.returncode == 0, proc.stdout.decode()
    assert (session / "channel-capture-link-000001.json").exists()


def test_duplicate_matching_unlinked_causes_conflict_not_selection(tmp_path):
    session = init_session(tmp_path)
    sheet = write_sheet(tmp_path, b"duplicate-capture\n")
    ingest_file(session, sheet)
    evidence = read_json(session / "channel-evidence-000001.json")
    raw = base64.b64decode(evidence["content_base64"])
    for _ in range(2):
        proc = run_i1([
            "capture", "--session-dir", str(session), "--purpose", "judgment-answer",
            "--channel", "manual-terminal", "--capture-method", "direct-entry", "--raw-file", "-",
        ], input_bytes=raw)
        assert proc.returncode == 0
    proc = capture_evidence(session)
    assert proc.returncode != 0
    assert b"multiple matching captures" in proc.stdout
    assert not (session / "channel-capture-link-000001.json").exists()


def test_conflicting_duplicate_link_is_fail_closed(tmp_path):
    session = init_session(tmp_path)
    sheet = write_sheet(tmp_path)
    ingest_file(session, sheet)
    assert capture_evidence(session).returncode == 0
    first = session / "channel-capture-link-000001.json"
    duplicate = json.loads(first.read_text())
    duplicate["link_index"] = 2
    duplicate["capture_artifact_sha256"] = "0" * 64
    (session / "channel-capture-link-000002.json").write_text(json.dumps(duplicate, indent=2) + "\n")
    status = payload(run_cli(["status", "--session-dir", str(session)]))
    assert status["session_state"] == "conflict"
    assert any("absent or invalid" in p for p in status["inconsistencies"])


def test_schema_invalid_channel_debris_blocks_mutation_and_is_reported(tmp_path):
    session = init_session(tmp_path)
    sheet = write_sheet(tmp_path)
    debris = session / "channel-evidence-000001.json"
    debris.write_text('{"schema":"mumei-demo.human-intake-channel-evidence/v0"}\n')
    proc = run_cli(base_ingest_args(session, sheet))
    assert proc.returncode != 0
    assert b"channel artifact contamination" in proc.stdout
    status = payload(run_cli(["status", "--session-dir", str(session)]))
    assert status["session_state"] == "conflict"
    assert status["inconsistencies"]


def test_validate_artifact_strict_duplicate_key_invalid(tmp_path):
    artifact = tmp_path / "artifact.json"
    artifact.write_text('{"schema":"mumei-demo.human-intake-channel-evidence/v0","schema":"mumei-demo.human-intake-channel-evidence/v0"}')
    proc = run_cli(["validate-artifact", str(artifact)])
    assert proc.returncode == 0
    out = payload(proc)
    assert out["status"] == "invalid"
    assert any("duplicate" in p for p in out["problems"])


def test_ai_agent_relay_requires_mediated_agent_and_honest_evidence_strength(tmp_path):
    session = init_session(tmp_path)
    sheet = write_sheet(tmp_path)
    args = base_ingest_args(session, sheet)
    args[args.index("manual-terminal")] = "ai-agent-relay"
    args[args.index("direct-entry")] = "agent-transcription"
    proc = run_cli(args)
    assert proc.returncode != 0
    assert b"ai-agent-relay" in proc.stdout
    proc = run_cli(args + [
        "--mediated", "--mediator-type", "ai-agent", "--mediator-identity", "agent-x",
        "--mediation-description", "verbatim relay declared", "--evidence-strength", "agent-relayed-assertion",
    ])
    assert proc.returncode == 0, proc.stdout.decode()
    evidence = read_json(session / "channel-evidence-000001.json")
    assert evidence["channel_actor"]["evidence_strength"] == "agent-relayed-assertion"
    assert evidence["mediation"]["mediator_type"] == "ai-agent"


def test_other_documented_requires_documentation(tmp_path):
    session = init_session(tmp_path)
    sheet = write_sheet(tmp_path)
    args = base_ingest_args(session, sheet)
    args[args.index("manual-terminal")] = "other-documented"
    proc = run_cli(args)
    assert proc.returncode != 0
    assert b"other-documented" in proc.stdout


def test_identity_transcript_byte_mismatch_rejected(tmp_path):
    session = init_session(tmp_path)
    sheet = write_sheet(tmp_path, b"content")
    transcript = tmp_path / "transcript"
    transcript.write_bytes(b"different")
    proc = run_cli(base_ingest_args(session, sheet) + ["--transport-transcript-file", str(transcript)])
    assert proc.returncode != 0
    assert b"identity transcript" in proc.stdout


def test_extraction_rule_mismatch_rejected(tmp_path):
    session = init_session(tmp_path)
    sheet = write_sheet(tmp_path, b"content")
    transcript = tmp_path / "transcript"
    transcript.write_bytes(b"content")
    proc = run_cli(base_ingest_args(session, sheet) + [
        "--transport-transcript-file", str(transcript), "--extraction-rule", "github-comment-body-json-string-v0",
    ])
    assert proc.returncode != 0


def test_stdout_never_leaks_raw_content_transcript_or_base64(tmp_path):
    session = init_session(tmp_path)
    raw = (SENTINEL + "\n").encode()
    sheet = write_sheet(tmp_path, raw)
    transcript = tmp_path / "transcript"
    transcript.write_bytes(raw)
    proc = run_cli(base_ingest_args(session, sheet) + ["--transport-transcript-file", str(transcript)])
    assert proc.returncode == 0
    encoded = base64.b64encode(raw).decode()
    assert SENTINEL.encode() not in proc.stdout
    assert encoded.encode() not in proc.stdout
    proc = capture_evidence(session)
    assert proc.returncode == 0
    assert SENTINEL.encode() not in proc.stdout
    assert encoded.encode() not in proc.stdout


def test_error_stdout_strict_json_and_subprocess_stderr_not_forwarded(tmp_path, monkeypatch, capsys):
    session = init_session(tmp_path)
    sheet = write_sheet(tmp_path, b"subprocess-failure\n")
    ingest_file(session, sheet)

    def bad_run(script_path, session_dir, evidence, content):
        return None, ["I1 capture subprocess exited nonzero (2)"]

    monkeypatch.setattr(hic, "run_i1_capture", bad_run)
    args = type("Args", (), {"session_dir": str(session), "evidence_index": 1})()
    rc = hic.cmd_capture_evidence(args)
    assert rc != 0
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "error"
    assert SENTINEL not in json.dumps(out)
    assert "stderr" not in out


def test_canonical_schema_objects_validate_and_unknown_schema_rejected(tmp_path):
    now = hic._strict_now(None)
    evidence = {
        "schema": hic.CHANNEL_EVIDENCE_SCHEMA,
        "intake_session_id": "0" * 32,
        "channel_evidence_index": 1,
        "purpose": "judgment-answer",
        "channel": "manual-terminal",
        "capture_method": "direct-entry",
        "challenge_nonce": "1" * 32,
        "content_base64": base64.b64encode(b"x").decode(),
        "content_sha256": hashlib.sha256(b"x").hexdigest(),
        "content_byte_count": 1,
        "acquired_at_utc": "2026-01-01T00:00:00Z",
        "source": {"retrieval_method": "operator-file", "channel_locator": "", "platform_object_id": None},
        "channel_actor": {
            "claimed_reviewer_pseudonym": "reviewer-one",
            "platform_actor": None,
            "evidence_strength": "direct-human-terminal",
            "notes": "",
        },
        "mediation": {"mediated": False, "mediator_type": "none", "mediator_identity": "", "mediation_description": ""},
        "transport_transcript": {
            "transcript_base64": None,
            "transcript_sha256": None,
            "transcript_byte_count": None,
            "extraction_rule": "operator-verbatim",
        },
        "privacy_class": "private",
        "boundary": hic.CHANNEL_BOUNDARY,
    }
    assert hic.validate_channel_evidence(evidence, now=now) == []
    unknown = dict(evidence)
    unknown["schema"] = "mumei-demo.unknown/v0"
    artifact = tmp_path / "unknown.json"
    artifact.write_text(json.dumps(unknown))
    proc = run_cli(["validate-artifact", str(artifact)])
    assert payload(proc)["status"] == "invalid"


def test_no_machine_output_promotion_or_semantic_mapper_surface():
    text = (ROOT / "scripts" / "human_intake_channel.py").read_text()
    forbidden_commands = ("materialize", "record-validation", "present", "seal", "quarantine")
    for command in forbidden_commands:
        assert f'sub.add_parser("{command}")' not in text
    for token in ("auto_provisional", "import requests", "import urllib", "github.com/api"):
        assert token not in text


# ---------------------------------------------------------------------------
# Golden bytes, exact stdout, and non-promotion boundary
# ---------------------------------------------------------------------------


def test_golden_manual_evidence_and_link_bytes_sha_size_pins(tmp_path, monkeypatch, capsys):
    session = fixed_session(tmp_path)
    content = b'{"golden":true}\n'
    sheet = write_sheet(tmp_path, content)
    monkeypatch.setattr(hic, "strict_utc_now", lambda: ACQUIRED)
    rc = hic.cmd_ingest_file(ingest_args(session, sheet))
    out = json_stdout(capsys)
    assert rc == 0
    assert out == {
        "status": "channel_evidence_recorded",
        "channel_evidence_index": 1,
        "channel_evidence_sha256": "33bdadc0fefc3b161b1856a989f6e893a9bafe2a8db565ff74c3d1569f770971",
        "content_sha256": hashlib.sha256(content).hexdigest(),
    }
    evidence_path = session / "channel-evidence-000001.json"
    evidence_bytes = evidence_path.read_bytes()
    assert (hashlib.sha256(evidence_bytes).hexdigest(), len(evidence_bytes)) == (
        "33bdadc0fefc3b161b1856a989f6e893a9bafe2a8db565ff74c3d1569f770971", 1348,
    )
    assert stat.S_IMODE(evidence_path.stat().st_mode) == 0o600
    evidence = json.loads(evidence_bytes)
    write_fixed_capture(session, evidence, content)

    monkeypatch.setattr(hic, "strict_utc_now", lambda: LINKED)
    args = types.SimpleNamespace(session_dir=str(session), evidence_index=1, capture_index=None)
    rc = hic.cmd_link(args)
    out = json_stdout(capsys)
    assert rc == 0
    assert out == {
        "status": "channel_capture_linked",
        "capture_index": 1,
        "capture_sha256": "a84f7b6f6c1805adf609543f74022eb3674c8872572d94407b36d5194d1fbfc5",
        "channel_evidence_index": 1,
        "link_index": 1,
        "link_sha256": "f159095393ecde96ed82db5f726ba865913521c5e89ad94c9391498f84ae5cbb",
    }
    link_bytes = (session / "channel-capture-link-000001.json").read_bytes()
    assert (hashlib.sha256(link_bytes).hexdigest(), len(link_bytes)) == (
        "f159095393ecde96ed82db5f726ba865913521c5e89ad94c9391498f84ae5cbb", 795,
    )
    assert stat.S_IMODE((session / "channel-capture-link-000001.json").stat().st_mode) == 0o600


def test_channel_independence_identical_content_digest_and_capture_raw_digest(tmp_path):
    content = b'{"same":"bytes"}\n'
    outcomes = []
    for marker, channel, extra in [
        ("manual", "manual-terminal", []),
        ("devin", "devin-chat", ["--evidence-strength", "platform-account-observed"]),
    ]:
        root = tmp_path / marker
        root.mkdir()
        session = init_session(root)
        sheet = write_sheet(root, content)
        args = base_ingest_args(session, sheet)
        args[args.index("manual-terminal")] = channel
        proc = run_cli(args + extra)
        assert proc.returncode == 0, proc.stdout.decode()
        evidence = read_json(session / "channel-evidence-000001.json")
        assert capture_evidence(session).returncode == 0
        capture = read_json(session / "capture-000001.json")
        outcomes.append((evidence["content_sha256"], capture["raw_content_sha256"], evidence["content_byte_count"]))

    root = tmp_path / "github"
    root.mkdir()
    session = init_session(root)
    transcript = json.dumps({"body": content.decode(), "id": 99, "user": {"login": "reviewer"}}).encode()
    transcript_path = root / "github.json"
    transcript_path.write_bytes(transcript)
    proc = run_cli([
        "ingest-file", "--session-dir", str(session), "--purpose", "judgment-answer",
        "--channel", "github-issue-comment", "--capture-method", "platform-export",
        "--retrieval-method", "manual-export", "--derive-content",
        "--transport-transcript-file", str(transcript_path),
        "--extraction-rule", "github-comment-body-json-string-v0",
    ])
    assert proc.returncode == 0, proc.stdout.decode()
    evidence = read_json(session / "channel-evidence-000001.json")
    assert capture_evidence(session).returncode == 0
    capture = read_json(session / "capture-000001.json")
    outcomes.append((evidence["content_sha256"], capture["raw_content_sha256"], evidence["content_byte_count"]))
    assert len(set(outcomes)) == 1


def test_linked_capture_does_not_materialize_validate_attest_or_seal(tmp_path):
    session = init_session(tmp_path)
    sheet = write_sheet(tmp_path)
    ingest_file(session, sheet)
    assert capture_evidence(session).returncode == 0
    assert not (session / "provenance.json").exists()
    assert list(session.glob("validation-*.json")) == []
    assert list(session.glob("sheet-*.json")) == []
    assert list(session.glob("attestation-*.json")) == []


def test_multiple_judgment_evidence_correction_artifacts_allowed_but_explicit(tmp_path):
    session = init_session(tmp_path)
    first = write_sheet(tmp_path, b"first")
    second = tmp_path / "second.json"
    second.write_bytes(b"second")
    assert run_cli(base_ingest_args(session, first)).returncode == 0
    assert run_cli(base_ingest_args(session, second)).returncode == 0
    status = payload(run_cli(["status", "--session-dir", str(session)]))
    assert [row["channel_evidence_index"] for row in status["evidence"]] == [1, 2]


# ---------------------------------------------------------------------------
# Exact validation negative space
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("mutation,needle", [
    ({"content_base64": "!!!"}, "base64"),
    ({"content_base64": ""}, "base64"),
    ({"content_byte_count": 2}, "byte"),
    ({"content_sha256": "0" * 64}, "digest"),
])
def test_validate_channel_evidence_base64_digest_count_mismatch_rejected(mutation, needle):
    evidence = {
        "schema": hic.CHANNEL_EVIDENCE_SCHEMA,
        "intake_session_id": "0" * 32,
        "channel_evidence_index": 1,
        "purpose": "judgment-answer",
        "channel": "manual-terminal",
        "capture_method": "direct-entry",
        "challenge_nonce": "1" * 32,
        "content_base64": base64.b64encode(b"x").decode(),
        "content_sha256": hashlib.sha256(b"x").hexdigest(),
        "content_byte_count": 1,
        "acquired_at_utc": "2026-01-01T00:00:00Z",
        "source": {"retrieval_method": "operator-file", "channel_locator": "", "platform_object_id": None},
        "channel_actor": {
            "claimed_reviewer_pseudonym": "reviewer-one", "platform_actor": None,
            "evidence_strength": "direct-human-terminal", "notes": "",
        },
        "mediation": {"mediated": False, "mediator_type": "none", "mediator_identity": "", "mediation_description": ""},
        "transport_transcript": {
            "transcript_base64": None, "transcript_sha256": None,
            "transcript_byte_count": None, "extraction_rule": "operator-verbatim",
        },
        "privacy_class": "private",
        "boundary": hic.CHANNEL_BOUNDARY,
    }
    evidence.update(mutation)
    problems = hic.validate_channel_evidence(evidence)
    assert any(needle in problem for problem in problems)


def test_validate_channel_evidence_exact_keys_and_mixed_transcript_nullness_rejected():
    evidence = {
        "schema": hic.CHANNEL_EVIDENCE_SCHEMA,
        "intake_session_id": "0" * 32,
        "channel_evidence_index": 1,
        "purpose": "judgment-answer",
        "channel": "manual-terminal",
        "capture_method": "direct-entry",
        "challenge_nonce": "1" * 32,
        "content_base64": base64.b64encode(b"x").decode(),
        "content_sha256": hashlib.sha256(b"x").hexdigest(),
        "content_byte_count": 1,
        "acquired_at_utc": "2026-01-01T00:00:00Z",
        "source": {"retrieval_method": "operator-file", "channel_locator": "", "platform_object_id": None},
        "channel_actor": {
            "claimed_reviewer_pseudonym": "reviewer-one", "platform_actor": None,
            "evidence_strength": "direct-human-terminal", "notes": "",
        },
        "mediation": {"mediated": False, "mediator_type": "none", "mediator_identity": "", "mediation_description": ""},
        "transport_transcript": {
            "transcript_base64": base64.b64encode(b"x").decode(), "transcript_sha256": None,
            "transcript_byte_count": 1, "extraction_rule": "identity",
        },
        "privacy_class": "private",
        "boundary": hic.CHANNEL_BOUNDARY,
    }
    assert any("all null or all non-null" in p for p in hic.validate_channel_evidence(evidence))
    evidence["transport_transcript"] = {
        "transcript_base64": base64.b64encode(b"x").decode(),
        "transcript_sha256": hashlib.sha256(b"x").hexdigest(),
        "transcript_byte_count": True,
        "extraction_rule": "identity",
    }
    assert any("transcript_byte_count: integer required" in p for p in hic.validate_channel_evidence(evidence))
    evidence["transport_transcript"] = {
        "transcript_base64": None, "transcript_sha256": None,
        "transcript_byte_count": None, "extraction_rule": "operator-verbatim",
    }
    evidence["extra"] = True
    assert any("exact keys" in p or "unexpected" in p or "unknown keys" in p for p in hic.validate_channel_evidence(evidence))


def test_validate_link_pair_timestamp_ordering_and_capture_binding(tmp_path, monkeypatch, capsys):
    session = fixed_session(tmp_path)
    content = b"ordered\n"
    sheet = write_sheet(tmp_path, content)
    monkeypatch.setattr(hic, "strict_utc_now", lambda: ACQUIRED)
    assert hic.cmd_ingest_file(ingest_args(session, sheet)) == 0
    json_stdout(capsys)
    evidence_entry = hic.scan_channel_evidence(session)[0]
    evidence = evidence_entry["obj"]
    capture = write_fixed_capture(session, evidence, content)
    capture_entry = {"obj": capture, "sha256": hashlib.sha256((session / "capture-000001.json").read_bytes()).hexdigest()}
    link, problems = hic.build_link_object(fixed_challenge(), evidence_entry, capture_entry, 1, CAPTURED)
    assert problems == []
    early_capture = dict(capture, captured_at_utc="2025-12-31T23:59:59Z")
    problems = hic.validate_link_pair(fixed_challenge(), evidence, early_capture, link)
    assert any("predates challenge issuance" in p or "after capture" in p for p in problems)


def test_github_supplied_object_actor_locator_mismatch_rejected(tmp_path):
    session = init_session(tmp_path)
    body = "exact body"
    transcript = json.dumps({
        "body": body, "id": 123, "user": {"login": "actual"},
        "html_url": "https://example.invalid/comment/123",
    }).encode()
    transcript_path = tmp_path / "github.json"
    transcript_path.write_bytes(transcript)
    base = [
        "ingest-file", "--session-dir", str(session), "--purpose", "judgment-answer",
        "--channel", "github-issue-comment", "--capture-method", "platform-export",
        "--retrieval-method", "manual-export", "--derive-content",
        "--transport-transcript-file", str(transcript_path),
        "--extraction-rule", "github-comment-body-json-string-v0",
    ]
    for extra in (["--platform-object-id", "124"], ["--platform-actor", "other"], ["--channel-locator", "https://wrong"]):
        proc = run_cli(base + extra)
        assert proc.returncode != 0
    assert not (session / "channel-evidence-000001.json").exists()


# ---------------------------------------------------------------------------
# Capture delegation failure/recovery containment
# ---------------------------------------------------------------------------


def test_i1_capture_nonzero_timeout_and_malformed_stdout_fail_closed_then_recover(tmp_path, monkeypatch, capsys):
    real_subprocess_run = hic.subprocess.run
    session = fixed_session(tmp_path)
    content = b"failure-recovery\n"
    sheet = write_sheet(tmp_path, content)
    monkeypatch.setattr(hic, "strict_utc_now", lambda: ACQUIRED)
    assert hic.cmd_ingest_file(ingest_args(session, sheet)) == 0
    json_stdout(capsys)

    def nonzero(*args, **kwargs):
        return types.SimpleNamespace(returncode=2, stdout=b'{"status":"error"}', stderr=b"SECRET-STDERR")

    monkeypatch.setattr(hic.subprocess, "run", nonzero)
    args = types.SimpleNamespace(session_dir=str(session), evidence_index=1)
    assert hic.cmd_capture_evidence(args) != 0
    out = json_stdout(capsys)
    assert out["status"] == "error"
    assert "SECRET-STDERR" not in json.dumps(out)
    assert not (session / "channel-capture-link-000001.json").exists()

    def timeout(*args, **kwargs):
        raise hic.subprocess.TimeoutExpired(cmd="fake", timeout=30)

    monkeypatch.setattr(hic.subprocess, "run", timeout)
    assert hic.cmd_capture_evidence(args) != 0
    assert "timeout" in json_stdout(capsys)["reason"]
    assert list(session.glob("capture-*.json")) == []

    # Simulate malformed I1 stdout after the real subprocess successfully wrote
    # the capture: no success is reported and no link is written, but explicit
    # link recovery can use the immutable capture later.
    real_run = real_subprocess_run

    def malformed_stdout(cmd, **kwargs):
        proc = real_run(cmd, **kwargs)
        return types.SimpleNamespace(returncode=proc.returncode, stdout=b"not-json", stderr=proc.stderr)

    monkeypatch.setattr(hic.subprocess, "run", malformed_stdout)
    assert hic.cmd_capture_evidence(args) != 0
    assert "strict JSON" in json_stdout(capsys)["reason"]
    assert len(list(session.glob("capture-*.json"))) == 1
    assert not (session / "channel-capture-link-000001.json").exists()

    monkeypatch.setattr(hic, "strict_utc_now", lambda: hi.now_utc())
    link_args = types.SimpleNamespace(session_dir=str(session), evidence_index=1, capture_index=None)
    assert hic.cmd_link(link_args) == 0
    out = json_stdout(capsys)
    assert out["status"] == "channel_capture_linked"
    assert (session / "channel-capture-link-000001.json").exists()


def test_capture_evidence_success_link_write_fault_is_visible_recoverable_window(tmp_path, monkeypatch, capsys):
    session = fixed_session(tmp_path)
    content = b"link-window\n"
    sheet = write_sheet(tmp_path, content)
    monkeypatch.setattr(hic, "strict_utc_now", lambda: ACQUIRED)
    assert hic.cmd_ingest_file(ingest_args(session, sheet)) == 0
    json_stdout(capsys)
    evidence = read_json(session / "channel-evidence-000001.json")
    write_fixed_capture(session, evidence, content)

    def failing_write(session_dir, link):
        raise hic.ec.OverwriteConflict("injected link write conflict")

    monkeypatch.setattr(hic, "write_channel_link", failing_write)
    args = types.SimpleNamespace(session_dir=str(session), evidence_index=1, capture_index=None)
    assert hic.cmd_link(args) != 0
    json_stdout(capsys)
    assert not (session / "channel-capture-link-000001.json").exists()
    monkeypatch.undo()
    monkeypatch.setattr(hic, "strict_utc_now", lambda: LINKED)
    assert hic.cmd_link(args) == 0
    assert json_stdout(capsys)["status"] == "channel_capture_linked"


def test_evidence_write_fault_injection_leaves_no_partial_target(tmp_path, monkeypatch, capsys):
    session = fixed_session(tmp_path)
    sheet = write_sheet(tmp_path)
    monkeypatch.setattr(hic, "strict_utc_now", lambda: ACQUIRED)

    def failing_write(session_dir, evidence):
        raise OSError("injected evidence write failure")

    monkeypatch.setattr(hic, "write_channel_evidence", failing_write)
    assert hic.cmd_ingest_file(ingest_args(session, sheet)) != 0
    json_stdout(capsys)
    assert not (session / "channel-evidence-000001.json").exists()
    assert list(session.glob("channel-evidence-*.tmp-containment")) == []


# ---------------------------------------------------------------------------
# Input/write closure and sibling isolation
# ---------------------------------------------------------------------------


def test_transcript_symlink_victim_zero_read_and_metadata_unchanged(tmp_path):
    session = init_session(tmp_path)
    victim = tmp_path / "victim-transcript"
    victim.write_bytes(b"victim-transcript-original")
    link = tmp_path / "transcript-link"
    link.symlink_to(victim)
    sheet = write_sheet(tmp_path, b"content")
    before = victim.stat()
    proc = run_cli(base_ingest_args(session, sheet) + ["--transport-transcript-file", str(link)])
    after = victim.stat()
    assert proc.returncode != 0
    assert victim.read_bytes() == b"victim-transcript-original"
    assert (before.st_mtime_ns, before.st_ctime_ns) == (after.st_mtime_ns, after.st_ctime_ns)


def test_evidence_output_existing_directory_and_fifo_refused_no_hang(tmp_path):
    for kind in ("directory", "fifo"):
        root = tmp_path / kind
        root.mkdir()
        session = init_session(root)
        sheet = write_sheet(root)
        occupant = session / "channel-evidence-000001.json"
        if kind == "directory":
            occupant.mkdir()
        else:
            os.mkfifo(occupant)
        proc = run_cli(base_ingest_args(session, sheet), timeout=2)
        assert proc.returncode != 0
        assert payload(proc)["status"] == "error"


def test_operator_verbatim_with_transcript_and_empty_input_rejected(tmp_path):
    session = init_session(tmp_path)
    sheet = write_sheet(tmp_path, b"content")
    transcript = tmp_path / "transcript"
    transcript.write_bytes(b"content")
    proc = run_cli(base_ingest_args(session, sheet) + [
        "--transport-transcript-file", str(transcript), "--extraction-rule", "operator-verbatim",
    ])
    assert proc.returncode != 0
    empty = tmp_path / "empty"
    empty.write_bytes(b"")
    proc = run_cli(base_ingest_args(session, empty))
    assert proc.returncode != 0
    assert not (session / "channel-evidence-000001.json").exists()


def test_sibling_files_unchanged_across_failed_and_successful_intake(tmp_path):
    session = init_session(tmp_path)
    sibling = tmp_path / "sibling.bin"
    sibling.write_bytes(b"sibling-original")
    fifo = tmp_path / "fifo-input"
    os.mkfifo(fifo)
    assert run_cli(base_ingest_args(session, fifo), timeout=2).returncode != 0
    sheet = write_sheet(tmp_path)
    assert run_cli(base_ingest_args(session, sheet)).returncode == 0
    assert sibling.read_bytes() == b"sibling-original"


def test_capture_and_link_after_provenance_occupant_refused(tmp_path):
    session = init_session(tmp_path)
    sheet = write_sheet(tmp_path)
    ingest_file(session, sheet)
    (session / "provenance.json").write_bytes(b"malformed-terminal-debris")
    assert capture_evidence(session).returncode != 0
    proc = run_cli(["link", "--session-dir", str(session), "--evidence-index", "1"])
    assert proc.returncode != 0
    assert b"provenance occupant" in proc.stdout


def test_link_explicit_capture_index_mismatch_with_existing_link_refused(tmp_path):
    session = init_session(tmp_path)
    sheet = write_sheet(tmp_path)
    ingest_file(session, sheet)
    assert capture_evidence(session).returncode == 0
    proc = run_cli(["link", "--session-dir", str(session), "--evidence-index", "1", "--capture-index", "999"])
    assert proc.returncode != 0
    assert payload(proc)["status"] == "error"
    assert "existing link" in payload(proc)["reason"]


def test_golden_github_evidence_and_link_bytes_sha_size_pins(tmp_path, monkeypatch, capsys):
    session = fixed_session(tmp_path)
    content = b'{"golden":true}\n'
    transcript = b'{"id":99,"body":"{\\"golden\\":true}\\n","user":{"login":"reviewer"},"html_url":"https://example.invalid/comment/99"}\n'
    transcript_path = tmp_path / "github-transcript.json"
    transcript_path.write_bytes(transcript)
    assert (hashlib.sha256(transcript).hexdigest(), len(transcript)) == (
        "e404efff392878bdbac477151338df4667bbf06a54efe6037762008dfb795600", 115,
    )
    monkeypatch.setattr(hic, "strict_utc_now", lambda: ACQUIRED)
    args = ingest_args(
        session,
        None,
        derive_content=True,
        transport_transcript_file=str(transcript_path),
        extraction_rule="github-comment-body-json-string-v0",
        channel="github-issue-comment",
        capture_method="platform-export",
        retrieval_method="manual-export",
        evidence_strength="platform-account-observed",
    )
    assert hic.cmd_ingest_file(args) == 0
    out = json_stdout(capsys)
    assert out == {
        "status": "channel_evidence_recorded",
        "channel_evidence_index": 1,
        "channel_evidence_sha256": "b41af278274e65d1449e6458c9813cf8eeda7770cb585fe938bec502097f72bb",
        "content_sha256": hashlib.sha256(content).hexdigest(),
    }
    evidence_bytes = (session / "channel-evidence-000001.json").read_bytes()
    assert (hashlib.sha256(evidence_bytes).hexdigest(), len(evidence_bytes)) == (
        "b41af278274e65d1449e6458c9813cf8eeda7770cb585fe938bec502097f72bb", 1632,
    )
    evidence = json.loads(evidence_bytes)
    assert evidence["source"] == {
        "retrieval_method": "manual-export",
        "channel_locator": "https://example.invalid/comment/99",
        "platform_object_id": "99",
    }
    assert evidence["channel_actor"]["platform_actor"] == "reviewer"
    write_fixed_capture(session, evidence, content)

    monkeypatch.setattr(hic, "strict_utc_now", lambda: LINKED)
    capture_args = types.SimpleNamespace(session_dir=str(session), evidence_index=1)
    assert hic.cmd_capture_evidence(capture_args) == 0
    assert json_stdout(capsys) == {
        "status": "channel_capture_linked",
        "capture_index": 1,
        "capture_sha256": "6f17df179479f6b4524f713381d0bf5f6670759c560763f62bb64297efda0e0c",
        "channel_evidence_index": 1,
        "link_index": 1,
        "link_sha256": "2f1aeb37b75ca94bd58e106d88b23a22f123993714dfdf791cc07bf5b1a00ee0",
    }
    link_bytes = (session / "channel-capture-link-000001.json").read_bytes()
    assert (hashlib.sha256(link_bytes).hexdigest(), len(link_bytes)) == (
        "2f1aeb37b75ca94bd58e106d88b23a22f123993714dfdf791cc07bf5b1a00ee0", 800,
    )


def test_validate_and_status_success_stdout_exact_shape(tmp_path, capsys):
    session = fixed_session(tmp_path)
    content = b"shape\n"
    sheet = write_sheet(tmp_path, content)
    monkeypatch = pytest.MonkeyPatch()
    try:
        monkeypatch.setattr(hic, "strict_utc_now", lambda: ACQUIRED)
        assert hic.cmd_ingest_file(ingest_args(session, sheet)) == 0
        json_stdout(capsys)
        monkeypatch.undo()
    finally:
        monkeypatch.undo()

    proc = run_cli(["validate-artifact", str(session / "channel-evidence-000001.json")])
    assert payload(proc) == {"status": "valid", "problems": []}
    proc = run_cli(["status", "--session-dir", str(session)])
    out = payload(proc)
    assert set(out) == {"status", "session_state", "inconsistencies", "evidence", "links"}
    assert out["status"] == "ok"
    assert out["session_state"] == "open"
    assert out["inconsistencies"] == []
    assert out["links"] == []
    assert len(out["evidence"]) == 1
    assert set(out["evidence"][0]) == {"channel_evidence_index", "state", "purpose", "channel", "content_sha256"}
    assert out["evidence"][0]["state"] == "RECORDED"


def test_attestation_bytes_transport_across_channels_without_terminal_promotion(tmp_path):
    attestation_bytes = b'{"attestation":"exact-human-bytes"}\n'
    outcomes = []
    for marker, channel, extra in [
        ("manual", "manual-terminal", []),
        ("devin", "devin-chat", ["--evidence-strength", "platform-account-observed"]),
    ]:
        root = tmp_path / marker
        root.mkdir()
        session = init_session(root)
        blob = write_sheet(root, attestation_bytes)
        args = base_ingest_args(session, blob)
        args[args.index("judgment-answer")] = "attestation"
        args[args.index("manual-terminal")] = channel
        proc = run_cli(args + extra)
        assert proc.returncode == 0, proc.stdout.decode()
        assert capture_evidence(session).returncode == 0
        evidence = read_json(session / "channel-evidence-000001.json")
        capture = read_json(session / "capture-000001.json")
        outcomes.append((evidence["content_sha256"], capture["raw_content_sha256"], capture["purpose"]))
        assert capture["purpose"] == "attestation"
        assert not (session / "provenance.json").exists()
        assert list(session.glob("validation-*.json")) == []
    assert len({row[0] for row in outcomes}) == 1
    assert all(row[0] == row[1] and row[2] == "attestation" for row in outcomes)


def test_write_channel_evidence_byte_identical_symlink_victim_refused_directly(tmp_path, monkeypatch):
    session = fixed_session(tmp_path)
    content = b"direct-write-victim\n"
    sheet = write_sheet(tmp_path, content)
    monkeypatch.setattr(hic, "strict_utc_now", lambda: ACQUIRED)
    evidence, problems = hic.build_channel_evidence(
        ingest_args(session, sheet), fixed_challenge(), 1, content, None,
        {"rule": "operator-verbatim"}, ACQUIRED,
    )
    assert problems == []
    intended = hi.canonical_bytes(evidence)
    victim = tmp_path / "byte-identical-victim"
    victim.write_bytes(intended)
    target = session / "channel-evidence-000001.json"
    target.symlink_to(victim)
    before = victim.stat()
    with pytest.raises(hic.ec.SymlinkTargetRefused):
        hic.write_channel_evidence(session, evidence)
    after = victim.stat()
    assert victim.read_bytes() == intended
    assert (before.st_mtime_ns, before.st_ctime_ns) == (after.st_mtime_ns, after.st_ctime_ns)


def test_validate_artifact_duplicate_key_sentinel_not_echoed(tmp_path):
    artifact = tmp_path / "artifact.json"
    artifact.write_text('{"' + SENTINEL + '":1,"' + SENTINEL + '":2}')
    proc = run_cli(["validate-artifact", str(artifact)])
    assert proc.returncode == 0
    assert payload(proc)["status"] == "invalid"
    assert SENTINEL.encode() not in proc.stdout
    assert any("duplicate" in problem for problem in payload(proc)["problems"])


def test_fifo_transcript_input_zero_read_no_hang(tmp_path):
    session = init_session(tmp_path)
    sheet = write_sheet(tmp_path)
    fifo = tmp_path / "transcript-fifo"
    os.mkfifo(fifo)
    proc = run_cli(base_ingest_args(session, sheet) + ["--transport-transcript-file", str(fifo)], timeout=2)
    assert proc.returncode != 0
    assert payload(proc)["status"] == "error"


def test_stdin_content_file_exact_bytes(tmp_path):
    session = init_session(tmp_path)
    content = b"stdin-exact-bytes\n"
    args = base_ingest_args(session, "-")
    idx = args.index("--retrieval-method") + 1
    args[idx] = "operator-stdin"
    proc = run_cli(args, input_bytes=content)
    assert proc.returncode == 0, proc.stdout.decode()
    evidence = read_json(session / "channel-evidence-000001.json")
    assert evidence["content_sha256"] == hashlib.sha256(content).hexdigest()
    assert evidence["source"]["retrieval_method"] == "operator-stdin"


def test_validate_channel_evidence_future_timestamp_rejected(tmp_path):
    session = fixed_session(tmp_path)
    sheet = write_sheet(tmp_path)
    monkeypatch = pytest.MonkeyPatch()
    try:
        monkeypatch.setattr(hic, "strict_utc_now", lambda: ACQUIRED)
        assert hic.cmd_ingest_file(ingest_args(session, sheet)) == 0
    finally:
        monkeypatch.undo()
    evidence = read_json(session / "channel-evidence-000001.json")
    evidence["acquired_at_utc"] = "2999-01-01T00:00:00Z"
    artifact = tmp_path / "mutated.json"
    artifact.write_bytes(hi.canonical_bytes(evidence))
    proc = run_cli(["validate-artifact", str(artifact)])
    assert payload(proc)["status"] == "invalid"


@pytest.mark.parametrize("field", ["intake_session_id", "challenge_nonce"])
def test_wrong_session_or_nonce_channel_evidence_is_session_contamination(tmp_path, field):
    session = fixed_session(tmp_path)
    sheet = write_sheet(tmp_path)
    monkeypatch = pytest.MonkeyPatch()
    try:
        monkeypatch.setattr(hic, "strict_utc_now", lambda: ACQUIRED)
        assert hic.cmd_ingest_file(ingest_args(session, sheet)) == 0
    finally:
        monkeypatch.undo()
    evidence = read_json(session / "channel-evidence-000001.json")
    evidence[field] = "0" * 32
    (session / "channel-evidence-000001.json").write_bytes(hi.canonical_bytes(evidence))
    status = payload(run_cli(["status", "--session-dir", str(session)]))
    assert status["session_state"] == "conflict"
    proc = run_cli(["link", "--session-dir", str(session), "--evidence-index", "1"])
    assert proc.returncode != 0
    assert b"channel artifact contamination" in proc.stdout


@pytest.mark.parametrize("mutation", ["platform_actor", "mediation"])
def test_link_never_accepts_actor_or_mediation_mismatched_capture(tmp_path, mutation, monkeypatch, capsys):
    session = fixed_session(tmp_path)
    content = b"exact-binding\n"
    sheet = write_sheet(tmp_path, content)
    monkeypatch.setattr(hic, "strict_utc_now", lambda: ACQUIRED)
    assert hic.cmd_ingest_file(ingest_args(session, sheet)) == 0
    json_stdout(capsys)
    evidence = read_json(session / "channel-evidence-000001.json")
    capture = write_fixed_capture(session, evidence, content)
    if mutation == "platform_actor":
        capture["channel_actor"] = dict(capture["channel_actor"], platform_actor="wrong-platform-actor")
    else:
        capture["mediation"] = dict(capture["mediation"], mediated=True, mediator_type="ai-agent", mediator_identity="agent", mediation_description="relay")
    (session / "capture-000001.json").write_bytes(hi.canonical_bytes(capture))
    monkeypatch.setattr(hic, "strict_utc_now", lambda: LINKED)
    args = types.SimpleNamespace(session_dir=str(session), evidence_index=1, capture_index=1)
    assert hic.cmd_link(args) != 0
    json_stdout(capsys)
    assert not (session / "channel-capture-link-000001.json").exists()


def test_validate_artifact_unknown_schema_sentinel_not_echoed(tmp_path):
    artifact = tmp_path / "artifact.json"
    artifact.write_text(json.dumps({"schema": SENTINEL}))
    proc = run_cli(["validate-artifact", str(artifact)])
    assert payload(proc)["status"] == "invalid"
    assert SENTINEL.encode() not in proc.stdout


def test_validate_artifact_extra_key_sentinel_not_echoed(tmp_path):
    artifact = tmp_path / "artifact.json"
    artifact.write_text(json.dumps({"schema": hic.CHANNEL_EVIDENCE_SCHEMA, SENTINEL: "x"}))
    proc = run_cli(["validate-artifact", str(artifact)])
    out = payload(proc)
    assert out["status"] == "invalid"
    assert SENTINEL.encode() not in proc.stdout
    assert any("exact-keys violation" in problem for problem in out["problems"])
