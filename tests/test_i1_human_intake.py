"""I1 core human intake tests — spec §13 coverage, all static/fixture.

No network, LLM, measurement, or target execution. Every CLI invocation is a
subprocess against scripts/human_intake.py with tmpdir session storage.
"""
import base64
import hashlib
import json
import os
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "human_intake.py"

sys.path.insert(0, str(ROOT / "scripts"))
import human_intake as hi  # noqa: E402


def cli(*args, input_bytes=None):
    return subprocess.run(
        [sys.executable, str(SCRIPT)] + [str(a) for a in args],
        capture_output=True, input=input_bytes,
    )


def binding_digest(seed=b"binding"):
    return hashlib.sha256(seed).hexdigest()


@pytest.fixture()
def session(tmp_path):
    sd = tmp_path / "session"
    sd.mkdir()
    r = cli("init", "--session-dir", sd, "--workflow", "t7c2", "--sheet-kind", "reviewer-verdicts",
            "--review-stage", "single-stage", "--reviewer-pseudonym", "reviewer-one",
            "--cohort-binding-sha256", binding_digest())
    assert r.returncode == 0, r.stderr
    return {"dir": sd, "tmp": tmp_path, "init": json.loads(r.stdout)}


@pytest.fixture()
def sheet(tmp_path):
    content = json.dumps({"verdicts": {"row1": "pass"}}, indent=2).encode()
    f = tmp_path / "sheet-input.json"
    f.write_bytes(content)
    return {"bytes": content, "path": f, "sha256": hashlib.sha256(content).hexdigest()}


def capture_answer(session, sheet):
    return cli("capture", "--session-dir", session["dir"], "--purpose", "judgment-answer",
               "--channel", "manual-terminal", "--capture-method", "direct-entry", "--raw-file", sheet["path"])


def materialize(session):
    return cli("materialize", "--session-dir", session["dir"], "--capture-index", "1", "--out", "draft-sheet.json")


def record_valid(session, outcome="valid", problems=None):
    report = session["tmp"] / f"report-{outcome}.json"
    report.write_text(json.dumps({"outcome": outcome, "problems": problems or []}))
    return cli("record-validation", "--session-dir", session["dir"], "--sheet", "draft-sheet.json",
               "--validator-name", "test-validator", "--validator-report", report)


def full_attestation_flow(session, sheet):
    """Drive the session to just before seal; returns attestation capture index."""
    assert capture_answer(session, sheet).returncode == 0
    assert materialize(session).returncode == 0
    assert record_valid(session).returncode == 0
    r = cli("present", "--session-dir", session["dir"], "--sheet", "draft-sheet.json",
            "--out-attestation", "att-draft.json")
    assert r.returncode == 0, r.stderr
    r = cli("capture", "--session-dir", session["dir"], "--purpose", "attestation",
            "--channel", "manual-terminal", "--capture-method", "copy-paste-human",
            "--raw-file", session["dir"] / "att-draft.json")
    assert r.returncode == 0, r.stderr
    return 2


def seal(session):
    return cli("seal", "--session-dir", session["dir"], "--sheet", "draft-sheet.json",
               "--answer-capture-index", "1", "--validation-index", "1", "--attestation-capture-index", "2")


# ---------- §13.1 strict JSON duplicate/non-finite ----------

@pytest.mark.parametrize("schema,builder", [
    ("challenge", lambda: hi.validate_challenge),
    ("capture", lambda: hi.validate_capture),
    ("validation", lambda: hi.validate_validation),
    ("provenance", lambda: hi.validate_provenance),
])
def test_strict_json_duplicate_keys_rejected(schema, builder):
    raw = b'{"schema": "x", "schema": "y"}'
    obj, problems = hi.validate_artifact_bytes(raw)
    assert obj is None
    assert any("duplicate" in p for p in problems)


def test_strict_json_non_finite_rejected():
    raw = b'{"schema": "x", "v": NaN}'
    obj, problems = hi.validate_artifact_bytes(raw)
    assert obj is None
    assert any("parse failure" in p or "non-finite" in p for p in problems)


def test_strict_json_infinity_rejected():
    raw = b'{"schema": "x", "v": Infinity}'
    obj, problems = hi.validate_artifact_bytes(raw)
    assert obj is None


# ---------- §13.2 exact keys ----------

def load_artifact(session, name):
    return json.loads((session["dir"] / name).read_text())


def test_challenge_exact_keys_missing_rejected(session):
    obj = load_artifact(session, "challenge.json")
    del obj["workflow"]
    assert hi.validate_challenge(obj) != []


def test_challenge_exact_keys_extra_rejected(session):
    obj = load_artifact(session, "challenge.json")
    obj["surprise"] = 1
    assert hi.validate_challenge(obj) != []


def test_capture_exact_keys_enforced(session, sheet):
    capture_answer(session, sheet)
    obj = load_artifact(session, "capture-000001.json")
    del obj["mediation"]
    assert hi.validate_capture(obj) != []
    obj2 = load_artifact(session, "capture-000001.json")
    obj2["extra"] = {}
    assert hi.validate_capture(obj2) != []


def test_validation_exact_keys_enforced(session, sheet):
    capture_answer(session, sheet)
    materialize(session)
    record_valid(session)
    obj = load_artifact(session, "validation-000001.json")
    obj["extra"] = 1
    assert hi.validate_validation(obj) != []


# ---------- §13.3 digest/timestamp shape ----------

def test_digest_shape_rejected(session):
    obj = load_artifact(session, "challenge.json")
    obj["cohort_binding_sha256"] = "UPPERCASE" + obj["cohort_binding_sha256"][9:]
    assert hi.validate_challenge(obj) != []
    obj2 = load_artifact(session, "challenge.json")
    obj2["cohort_binding_sha256"] = "short"
    assert hi.validate_challenge(obj2) != []


def test_timestamp_shape_rejected(session):
    obj = load_artifact(session, "challenge.json")
    obj["issued_at_utc"] = "2026-12-13 02:00:00"
    assert hi.validate_challenge(obj) != []


def test_timestamp_real_calendar_rejected(session):
    obj = load_artifact(session, "challenge.json")
    obj["issued_at_utc"] = "2026-02-30T00:00:00Z"
    assert hi.validate_challenge(obj) != []


def test_future_timestamp_rejected(session):
    obj = load_artifact(session, "challenge.json")
    obj["issued_at_utc"] = "2999-01-01T00:00:00Z"
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    assert any("future" in p for p in hi.validate_challenge(obj, now=now))


def test_fractional_timestamp_accepted():
    assert hi.parse_strict_timestamp("2026-12-13T02:00:00.123Z") is not None


# ---------- §13.4 enum rejection ----------

@pytest.mark.parametrize("key,bad", [
    ("workflow", "not-a-workflow"),
    ("sheet_kind", "not-a-sheet"),
    ("review_stage", "not-a-stage"),
])
def test_challenge_enum_rejection(session, key, bad):
    obj = load_artifact(session, "challenge.json")
    obj[key] = bad
    assert hi.validate_challenge(obj) != []


def test_capture_channel_enum_rejection(session, sheet):
    capture_answer(session, sheet)
    obj = load_artifact(session, "capture-000001.json")
    obj["channel"] = "smoke-signal"
    assert hi.validate_capture(obj) != []


# ---------- §13.5 raw base64 rules ----------

def capture_obj_with(session, sheet, **mutations):
    capture_answer(session, sheet)
    obj = load_artifact(session, "capture-000001.json")
    obj.update(mutations)
    return obj


def test_base64_malformed_rejected(session, sheet):
    obj = capture_obj_with(session, sheet, raw_content_base64="!!!not-base64!!!")
    assert hi.validate_capture(obj) != []


def test_base64_whitespace_rejected(session, sheet):
    obj = capture_obj_with(session, sheet)
    obj["raw_content_base64"] = obj["raw_content_base64"][:4] + " " + obj["raw_content_base64"][4:]
    assert hi.validate_capture(obj) != []


def test_base64_empty_rejected(session, sheet):
    obj = capture_obj_with(session, sheet, raw_content_base64="")
    assert hi.validate_capture(obj) != []


def test_raw_byte_count_mismatch_rejected(session, sheet):
    obj = capture_obj_with(session, sheet, raw_content_byte_count=999999)
    assert hi.validate_capture(obj) != []


def test_raw_digest_mismatch_rejected(session, sheet):
    obj = capture_obj_with(session, sheet, raw_content_sha256=hashlib.sha256(b"other").hexdigest())
    assert hi.validate_capture(obj) != []


def test_raw_oversized_rejected(session, sheet):
    big = b"x" * (hi.MAX_RAW_BYTES + 1)
    obj = capture_obj_with(session, sheet)
    obj["raw_content_base64"] = base64.b64encode(big).decode()
    obj["raw_content_byte_count"] = len(big)
    obj["raw_content_sha256"] = hashlib.sha256(big).hexdigest()
    assert any("1048576" in p or "size" in p for p in hi.validate_capture(obj))


# ---------- §13.6 non-UTF-8 capture stored exactly ----------

def test_non_utf8_capture_stored_exactly(session, tmp_path):
    raw = b"\xff\xfe binary judgment \x00\x01"
    f = tmp_path / "binary-sheet"
    f.write_bytes(raw)
    r = cli("capture", "--session-dir", session["dir"], "--purpose", "judgment-answer",
            "--channel", "manual-terminal", "--capture-method", "direct-entry", "--raw-file", f)
    assert r.returncode == 0, r.stderr
    obj = load_artifact(session, "capture-000001.json")
    assert base64.b64decode(obj["raw_content_base64"]) == raw
    r = cli("materialize", "--session-dir", session["dir"], "--capture-index", "1", "--out", "draft-sheet.json")
    assert r.returncode == 0
    assert (session["dir"] / "draft-sheet.json").read_bytes() == raw


# ---------- §13.7 attestation mutation matrix ----------

def drive_to_pre_seal(session, sheet):
    return full_attestation_flow(session, sheet)


def attestation_mutant(session, sheet, mutate):
    """Seal attempt with a mutated attestation object. mutate transforms the
    exact attestation dict before it is captured."""
    assert capture_answer(session, sheet).returncode == 0
    assert materialize(session).returncode == 0
    assert record_valid(session).returncode == 0
    r = cli("present", "--session-dir", session["dir"], "--sheet", "draft-sheet.json")
    attestation = json.loads(r.stdout)["attestation"]
    mutate(attestation)
    mutant = session["tmp"] / "mutant-att.json"
    mutant.write_text(json.dumps(attestation, indent=2) + "\n")
    r = cli("capture", "--session-dir", session["dir"], "--purpose", "attestation",
            "--channel", "manual-terminal", "--capture-method", "copy-paste-human", "--raw-file", mutant)
    assert r.returncode == 0, r.stderr
    return seal(session)


def test_attestation_exact_object_accepted(session, sheet):
    drive_to_pre_seal(session, sheet)
    r = seal(session)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["status"] == "sealed"


def test_attestation_wrong_nonce_rejected(session, sheet):
    r = attestation_mutant(session, sheet, lambda a: a.update(challenge_nonce="0" * 32))
    assert r.returncode == 1


def test_attestation_wrong_digest_rejected(session, sheet):
    r = attestation_mutant(session, sheet, lambda a: a.update(canonical_sheet_sha256=hashlib.sha256(b"other").hexdigest()))
    assert r.returncode == 1


def test_attestation_wrong_reviewer_rejected(session, sheet):
    r = attestation_mutant(session, sheet, lambda a: a.update(reviewer_pseudonym="someone-else"))
    assert r.returncode == 1


def test_attestation_altered_declaration_rejected(session, sheet):
    r = attestation_mutant(session, sheet, lambda a: a.update(declaration=a["declaration"] + " perhaps"))
    assert r.returncode == 1


def test_attestation_false_completion_rejected(session, sheet):
    r = attestation_mutant(session, sheet, lambda a: a.update(completion_declaration=False))
    assert r.returncode == 1


def test_attestation_extra_key_rejected(session, sheet):
    r = attestation_mutant(session, sheet, lambda a: a.update(extra_key=1))
    assert r.returncode == 1


def test_attestation_missing_key_rejected(session, sheet):
    r = attestation_mutant(session, sheet, lambda a: a.pop("challenge_nonce"))
    assert r.returncode == 1


def test_attestation_duplicate_capture_rejected(session, sheet):
    drive_to_pre_seal(session, sheet)
    # second attestation capture refused at capture time
    r = cli("capture", "--session-dir", session["dir"], "--purpose", "attestation",
            "--channel", "manual-terminal", "--capture-method", "copy-paste-human",
            "--raw-file", session["dir"] / "att-draft.json")
    assert r.returncode == 1
    assert b"one attestation" in r.stdout


# ---------- §13.8 replay ----------

def test_attestation_replay_other_session_rejected(session, sheet, tmp_path):
    # seal session 1
    drive_to_pre_seal(session, sheet)
    assert seal(session).returncode == 0
    # session 2: replay session 1's attestation raw bytes — nonce mismatch
    sd2 = tmp_path / "session2"
    sd2.mkdir()
    r = cli("init", "--session-dir", sd2, "--workflow", "t7c2", "--sheet-kind", "reviewer-verdicts",
            "--review-stage", "single-stage", "--reviewer-pseudonym", "reviewer-one",
            "--cohort-binding-sha256", binding_digest())
    assert r.returncode == 0
    session2 = {"dir": sd2, "tmp": tmp_path}
    capture_answer(session2, sheet)
    materialize(session2)
    record_valid(session2)
    # replay the attestation raw draft bytes from session 1 (different nonce)
    r = cli("capture", "--session-dir", sd2, "--purpose", "attestation",
            "--channel", "manual-terminal", "--capture-method", "copy-paste-human",
            "--raw-file", session["dir"] / "att-draft.json")
    assert r.returncode == 0  # capture itself is storable evidence
    r = cli("seal", "--session-dir", sd2, "--sheet", "draft-sheet.json",
            "--answer-capture-index", "1", "--validation-index", "1", "--attestation-capture-index", "2")
    assert r.returncode == 1
    assert b"nonce" in r.stdout or b"digest" in r.stdout


# ---------- §13.9 correction before sealing ----------

def test_correction_before_sealing_preserves_both_captures(session, sheet, tmp_path):
    capture_answer(session, sheet)
    corrected = json.dumps({"verdicts": {"row1": "fail"}}, indent=2).encode()
    f2 = tmp_path / "corrected.json"
    f2.write_bytes(corrected)
    r = cli("capture", "--session-dir", session["dir"], "--purpose", "judgment-answer",
            "--channel", "manual-terminal", "--capture-method", "direct-entry", "--raw-file", f2)
    assert r.returncode == 0
    assert json.loads(r.stdout)["capture_index"] == 2
    # both captures preserved immutably
    assert (session["dir"] / "capture-000001.json").is_file()
    assert (session["dir"] / "capture-000002.json").is_file()
    # materialize the correction and validate it
    r = cli("materialize", "--session-dir", session["dir"], "--capture-index", "2", "--out", "draft-sheet.json")
    assert r.returncode == 0
    assert (session["dir"] / "draft-sheet.json").read_bytes() == corrected
    record_valid(session)
    r = cli("present", "--session-dir", session["dir"], "--sheet", "draft-sheet.json", "--out-attestation", "att-draft.json")
    assert r.returncode == 0
    r = cli("capture", "--session-dir", session["dir"], "--purpose", "attestation",
            "--channel", "manual-terminal", "--capture-method", "copy-paste-human",
            "--raw-file", session["dir"] / "att-draft.json")
    assert r.returncode == 0
    # seal selecting the corrected capture index 2
    r = cli("seal", "--session-dir", session["dir"], "--sheet", "draft-sheet.json",
            "--answer-capture-index", "2", "--validation-index", "1", "--attestation-capture-index", "3")
    assert r.returncode == 0, r.stderr
    prov = load_artifact(session, "provenance.json")
    assert len(prov["answer_capture_artifact_sha256s"]) == 2  # both preserved in provenance


# ---------- §13.10 terminal immutability ----------

def test_no_capture_after_terminal(session, sheet):
    drive_to_pre_seal(session, sheet)
    assert seal(session).returncode == 0
    r = capture_answer(session, sheet)
    assert r.returncode == 1
    assert b"terminal" in r.stdout


def test_no_double_seal(session, sheet):
    drive_to_pre_seal(session, sheet)
    assert seal(session).returncode == 0
    r = seal(session)
    assert r.returncode == 1


def test_no_capture_after_quarantine(session, sheet):
    capture_answer(session, sheet)
    r = cli("quarantine", "--session-dir", session["dir"], "--reason", "operator doubt")
    assert r.returncode == 0
    r = capture_answer(session, sheet)
    assert r.returncode == 1


def test_quarantine_never_deletes(session, sheet):
    capture_answer(session, sheet)
    before = sorted(p.name for p in session["dir"].iterdir())
    r = cli("quarantine", "--session-dir", session["dir"], "--reason", "operator doubt")
    assert r.returncode == 0
    after = sorted(p.name for p in session["dir"].iterdir())
    assert set(before) <= set(after)
    assert "provenance.json" in after


# ---------- §13.11 premature unblinding ----------

def test_track_a_unblinded_without_prior_rejected(tmp_path):
    sd = tmp_path / "s"
    sd.mkdir()
    r = cli("init", "--session-dir", sd, "--workflow", "track-a", "--sheet-kind", "finding-adjudications",
            "--review-stage", "unblinded-adjudication", "--reviewer-pseudonym", "reviewer-one",
            "--cohort-binding-sha256", binding_digest())
    assert r.returncode == 1


def test_track_a_unblinded_with_prior_accepted(tmp_path):
    sd = tmp_path / "s"
    sd.mkdir()
    r = cli("init", "--session-dir", sd, "--workflow", "track-a", "--sheet-kind", "finding-adjudications",
            "--review-stage", "unblinded-adjudication", "--reviewer-pseudonym", "reviewer-one",
            "--cohort-binding-sha256", binding_digest(),
            "--prior-stage-provenance-sha256", hashlib.sha256(b"prior").hexdigest())
    assert r.returncode == 0


def test_track_a_blinded_with_prior_rejected(tmp_path):
    sd = tmp_path / "s"
    sd.mkdir()
    r = cli("init", "--session-dir", sd, "--workflow", "track-a", "--sheet-kind", "blinded-verdicts",
            "--review-stage", "blinded", "--reviewer-pseudonym", "reviewer-one",
            "--cohort-binding-sha256", binding_digest(),
            "--prior-stage-provenance-sha256", hashlib.sha256(b"prior").hexdigest())
    assert r.returncode == 1


# ---------- §13.12 validation digest mismatch ----------

def test_valid_validation_for_other_sheet_cannot_seal(session, sheet, tmp_path):
    capture_answer(session, sheet)
    materialize(session)
    # validate a DIFFERENT sheet
    other = tmp_path / "other-sheet.json"
    other.write_bytes(json.dumps({"different": True}).encode())
    report = tmp_path / "report.json"
    report.write_text(json.dumps({"outcome": "valid", "problems": []}))
    # record validation against other sheet by temporarily pointing sheet arg
    r = cli("record-validation", "--session-dir", session["dir"], "--sheet", other,
            "--validator-name", "test-validator", "--validator-report", report)
    assert r.returncode == 0
    r = cli("present", "--session-dir", session["dir"], "--sheet", "draft-sheet.json", "--out-attestation", "att-draft.json")
    assert r.returncode == 0
    cli("capture", "--session-dir", session["dir"], "--purpose", "attestation",
        "--channel", "manual-terminal", "--capture-method", "copy-paste-human",
        "--raw-file", session["dir"] / "att-draft.json")
    r = seal(session)
    assert r.returncode == 1
    assert b"digest mismatch" in r.stdout


# ---------- §13.13 write-once closure ----------

def test_write_once_symlink_target_refused(session, sheet, tmp_path):
    victim = tmp_path / "victim.json"
    victim.write_bytes(b"precious victim bytes")
    capture_answer(session, sheet)
    # replace capture-000002 target with symlink before second capture
    link = session["dir"] / "capture-000002.json"
    link.symlink_to(victim)
    r = capture_answer(session, sheet)
    assert r.returncode == 1
    assert victim.read_bytes() == b"precious victim bytes"


def test_write_once_fifo_no_hang(session, sheet):
    capture_answer(session, sheet)
    fifo = session["dir"] / "capture-000002.json"
    os.mkfifo(fifo)
    import threading
    done = []

    def run():
        done.append(capture_answer(session, sheet).returncode)

    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(timeout=15)
    assert not t.is_alive(), "capture hung on FIFO target"
    assert done and done[0] == 1


def test_write_once_differing_bytes_never_overwritten(session, sheet):
    capture_answer(session, sheet)
    original = (session["dir"] / "capture-000001.json").read_bytes()
    # force a second write to the same path index by direct helper use
    sys.path.insert(0, str(ROOT / "scripts"))
    import evidence_containment as ec
    import pytest as _pytest
    with _pytest.raises(ec.OverwriteConflict):
        ec.atomic_write_bytes(session["dir"] / "capture-000001.json", b"different", private=True)
    assert (session["dir"] / "capture-000001.json").read_bytes() == original


# ---------- §13.14 failed write no partial ----------

def test_failed_write_no_partial_no_success_stdout(session, sheet, monkeypatch):
    capture_answer(session, sheet)
    import evidence_containment as ec
    real = ec.write_bytes_once_or_identical

    def boom(path, data, private=False):
        raise OSError("simulated write failure")

    # patch inside the script module namespace
    import human_intake
    monkeypatch.setattr(human_intake.ec, "write_bytes_once_or_identical", boom)
    # use in-process invocation for monkeypatch effectiveness
    sys.argv = ["human_intake.py", "capture", "--session-dir", str(session["dir"]),
                "--purpose", "judgment-answer", "--channel", "manual-terminal",
                "--capture-method", "direct-entry", "--raw-file", str(sheet["path"])]
    import io
    from contextlib import redirect_stdout
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = human_intake.main()
    assert rc == 1
    assert "capture_recorded" not in buf.getvalue()
    assert not (session["dir"] / "capture-000002.json").exists()


# ---------- §13.15 channel independence nonvacuity ----------

def test_channel_independence_identical_sheet_digest(tmp_path, sheet):
    results = {}
    for channel, method in (("manual-terminal", "direct-entry"), ("private-file", "file-receive")):
        sd = tmp_path / f"session-{channel}"
        sd.mkdir()
        r = cli("init", "--session-dir", sd, "--workflow", "t7c2", "--sheet-kind", "reviewer-verdicts",
                "--review-stage", "single-stage", "--reviewer-pseudonym", "reviewer-one",
                "--cohort-binding-sha256", binding_digest())
        assert r.returncode == 0
        s = {"dir": sd, "tmp": tmp_path}
        r = cli("capture", "--session-dir", sd, "--purpose", "judgment-answer",
                "--channel", channel, "--capture-method", method, "--raw-file", sheet["path"])
        assert r.returncode == 0
        assert materialize(s).returncode == 0
        digest = hashlib.sha256((sd / "draft-sheet.json").read_bytes()).hexdigest()
        capture_obj = json.loads((sd / "capture-000001.json").read_text())
        results[channel] = {"digest": digest, "channel_field": capture_obj["channel"]}
    assert results["manual-terminal"]["digest"] == results["private-file"]["digest"] == sheet["sha256"]
    assert results["manual-terminal"]["channel_field"] != results["private-file"]["channel_field"]


# ---------- §13.16 golden session byte-exact fixtures ----------

def test_golden_session_artifact_byte_fixtures(session, sheet):
    """Byte-exact canonical serialization: every artifact in a golden session
    is strict canonical UTF-8 JSON (2-space indent, LF, final LF) and the
    provenance pins the exact artifact digests of the session."""
    drive_to_pre_seal(session, sheet)
    r = seal(session)
    assert r.returncode == 0
    prov_bytes = (session["dir"] / "provenance.json").read_bytes()
    prov = json.loads(prov_bytes)
    # canonical encoding shape: 2-space indent, LF endings, exactly one final LF
    assert prov_bytes.endswith(b"\n") and not prov_bytes.endswith(b"\n\n")
    assert b"\r" not in prov_bytes
    assert prov_bytes == (json.dumps(prov, indent=2, ensure_ascii=False) + "\n").encode()
    # provenance pins exact artifact digests on disk
    challenge_digest = hashlib.sha256((session["dir"] / "challenge.json").read_bytes()).hexdigest()
    assert prov["challenge_artifact_sha256"] == challenge_digest
    cap1 = hashlib.sha256((session["dir"] / "capture-000001.json").read_bytes()).hexdigest()
    assert prov["answer_capture_artifact_sha256s"] == [cap1]
    assert prov["selected_answer_capture_sha256"] == cap1
    val1 = hashlib.sha256((session["dir"] / "validation-000001.json").read_bytes()).hexdigest()
    assert prov["validation_artifact_sha256s"] == [val1]
    cap2 = hashlib.sha256((session["dir"] / "capture-000002.json").read_bytes()).hexdigest()
    assert prov["attestation_capture_artifact_sha256"] == cap2
    # sealed sheet bytes exact
    assert (session["dir"] / "sealed-sheet.json").read_bytes() == sheet["bytes"]
    assert prov["canonical_sheet_sha256"] == sheet["sha256"]
    assert prov["canonical_sheet_byte_count"] == len(sheet["bytes"])
    # every artifact validates clean through the CLI
    for name in ("challenge.json", "capture-000001.json", "capture-000002.json", "validation-000001.json", "provenance.json"):
        r = cli("validate-artifact", session["dir"] / name)
        assert r.returncode == 0, (name, r.stdout)
    # modes are owner-only
    for name in ("challenge.json", "capture-000001.json", "provenance.json", "sealed-sheet.json"):
        mode = stat.S_IMODE((session["dir"] / name).stat().st_mode)
        assert mode == 0o600, (name, oct(mode))


# ---------- §13.17 synthetic reviewer guardrail ----------

@pytest.mark.parametrize("name", ["ai-reviewer", "devin", "gpt-6-luna", "synthetic-reviewer", "claude-bot", "auto"])
def test_synthetic_pseudonym_rejected(tmp_path, name):
    sd = tmp_path / "s"
    sd.mkdir()
    r = cli("init", "--session-dir", sd, "--workflow", "t7c2", "--sheet-kind", "reviewer-verdicts",
            "--review-stage", "single-stage", "--reviewer-pseudonym", name,
            "--cohort-binding-sha256", binding_digest())
    assert r.returncode == 1
    assert b"guardrail" in r.stdout


def test_human_pseudonym_accepted(tmp_path):
    sd = tmp_path / "s"
    sd.mkdir()
    r = cli("init", "--session-dir", sd, "--workflow", "t7c2", "--sheet-kind", "reviewer-verdicts",
            "--review-stage", "single-stage", "--reviewer-pseudonym", "reviewer-tamai",
            "--cohort-binding-sha256", binding_digest())
    assert r.returncode == 0


# ---------- §13.18 stdout raw sentinel non-leak ----------

def test_stdout_never_contains_raw_sentinel(session, tmp_path):
    sentinel = b"RAW-SENTINEL-7f3a9c-never-leak"
    f = tmp_path / "sentinel-sheet"
    f.write_bytes(sentinel)
    outputs = []
    r = capture_answer(session, {"path": f, "bytes": sentinel})
    outputs.append(r.stdout + r.stderr)
    r = materialize(session)
    outputs.append(r.stdout + r.stderr)
    report = tmp_path / "rep.json"
    report.write_text(json.dumps({"outcome": "invalid", "problems": ["x"]}))
    r = cli("record-validation", "--session-dir", session["dir"], "--sheet", "draft-sheet.json",
            "--validator-name", "v", "--validator-report", report)
    outputs.append(r.stdout + r.stderr)
    r = cli("present", "--session-dir", session["dir"], "--sheet", "draft-sheet.json")
    outputs.append(r.stdout + r.stderr)
    r = cli("status", "--session-dir", session["dir"])
    outputs.append(r.stdout + r.stderr)
    for blob in outputs:
        assert sentinel not in blob
        assert b"RAW-SENTINEL" not in blob


# ---------- additional spec-critical coverage ----------

def test_session_inside_repo_proofs_refused(tmp_path):
    proofs = ROOT / "proofs"
    if not proofs.is_dir():
        pytest.skip("proofs tree absent")
    sd = proofs / "i1-test-session-probe"
    r = cli("init", "--session-dir", sd, "--workflow", "t7c2", "--sheet-kind", "reviewer-verdicts",
            "--review-stage", "single-stage", "--reviewer-pseudonym", "reviewer-one",
            "--cohort-binding-sha256", binding_digest())
    assert r.returncode == 1
    assert b"proofs" in r.stdout
    assert not sd.exists()


def test_mediation_rules_enforced(session, sheet, tmp_path):
    # ai-agent-relay requires mediated ai-agent
    r = cli("capture", "--session-dir", session["dir"], "--purpose", "judgment-answer",
            "--channel", "ai-agent-relay", "--capture-method", "agent-transcription",
            "--raw-file", sheet["path"])
    assert r.returncode == 1
    r = cli("capture", "--session-dir", session["dir"], "--purpose", "judgment-answer",
            "--channel", "ai-agent-relay", "--capture-method", "agent-transcription",
            "--raw-file", sheet["path"], "--mediated", "--mediator-type", "ai-agent",
            "--mediator-identity", "relay-agent", "--mediation-description", "relayed via agent")
    assert r.returncode == 0


def test_materialize_attestation_capture_rejected(session, sheet):
    drive_to_pre_seal(session, sheet)
    r = cli("materialize", "--session-dir", session["dir"], "--capture-index", "2", "--out", "x.json")
    assert r.returncode == 1


def test_status_derivation_states(session, sheet):
    r = cli("status", "--session-dir", session["dir"])
    assert json.loads(r.stdout)["state"] == "CHALLENGE_ISSUED"
    capture_answer(session, sheet)
    r = cli("status", "--session-dir", session["dir"])
    assert json.loads(r.stdout)["state"] == "ANSWER_CAPTURED"
    materialize(session)
    record_valid(session)
    r = cli("status", "--session-dir", session["dir"])
    assert json.loads(r.stdout)["state"] == "VALIDATION_RECORDED"
    drive_attestation_only(session)
    r = cli("status", "--session-dir", session["dir"])
    assert json.loads(r.stdout)["state"] == "ATTESTATION_CAPTURED"
    seal(session)
    r = cli("status", "--session-dir", session["dir"])
    body = json.loads(r.stdout)
    assert body["state"] == "SEALED" and body["terminal_state"] == "sealed"


def drive_attestation_only(session):
    cli("present", "--session-dir", session["dir"], "--sheet", "draft-sheet.json", "--out-attestation", "att-draft.json")
    cli("capture", "--session-dir", session["dir"], "--purpose", "attestation",
        "--channel", "manual-terminal", "--capture-method", "copy-paste-human",
        "--raw-file", session["dir"] / "att-draft.json")


def test_validate_artifact_cli_valid_and_invalid(session):
    r = cli("validate-artifact", session["dir"] / "challenge.json")
    assert r.returncode == 0
    bad = session["tmp"] / "bad.json"
    bad.write_text('{"schema": 42}')
    r = cli("validate-artifact", bad)
    assert r.returncode == 1
    assert b"problems" in r.stdout


def test_record_validation_non_mechanical_report_fails_closed(session, sheet):
    capture_answer(session, sheet)
    materialize(session)
    prose = session["tmp"] / "prose-report.txt"
    prose.write_text("the sheet looks valid to me")
    r = cli("record-validation", "--session-dir", session["dir"], "--sheet", "draft-sheet.json",
            "--validator-name", "v", "--validator-report", prose)
    assert r.returncode == 1
    assert not list(session["dir"].glob("validation-*.json"))


def test_record_validation_missing_outcome_fails_closed(session, sheet):
    capture_answer(session, sheet)
    materialize(session)
    report = session["tmp"] / "nooutcome.json"
    report.write_text(json.dumps({"problems": []}))
    r = cli("record-validation", "--session-dir", session["dir"], "--sheet", "draft-sheet.json",
            "--validator-name", "v", "--validator-report", report)
    assert r.returncode == 1


def test_quarantine_terminal_reason_required(session):
    r = cli("quarantine", "--session-dir", session["dir"], "--reason", "")
    assert r.returncode == 1


def test_init_twice_refused(session, tmp_path):
    r = cli("init", "--session-dir", session["dir"], "--workflow", "t7c2", "--sheet-kind", "reviewer-verdicts",
            "--review-stage", "single-stage", "--reviewer-pseudonym", "reviewer-one",
            "--cohort-binding-sha256", binding_digest())
    assert r.returncode == 1


def test_capture_stdin_input(session, sheet):
    r = cli("capture", "--session-dir", session["dir"], "--purpose", "judgment-answer",
            "--channel", "manual-terminal", "--capture-method", "direct-entry", "--raw-file", "-",
            input_bytes=sheet["bytes"])
    assert r.returncode == 0
    obj = load_artifact(session, "capture-000001.json")
    assert base64.b64decode(obj["raw_content_base64"]) == sheet["bytes"]


def test_other_documented_requires_notes(session, sheet):
    r = cli("capture", "--session-dir", session["dir"], "--purpose", "judgment-answer",
            "--channel", "other-documented", "--capture-method", "file-receive", "--raw-file", sheet["path"])
    assert r.returncode == 1
    r = cli("capture", "--session-dir", session["dir"], "--purpose", "judgment-answer",
            "--channel", "other-documented", "--capture-method", "file-receive", "--raw-file", sheet["path"],
            "--notes", "documented handoff via usb drive")
    assert r.returncode == 0


def test_present_writes_nothing_by_default(session, sheet):
    capture_answer(session, sheet)
    materialize(session)
    before = sorted(p.name for p in session["dir"].iterdir())
    r = cli("present", "--session-dir", session["dir"], "--sheet", "draft-sheet.json")
    assert r.returncode == 0
    after = sorted(p.name for p in session["dir"].iterdir())
    assert before == after
    body = json.loads(r.stdout)
    att = body["attestation"]
    assert att["schema"] == hi.ATTESTATION_SCHEMA
    assert att["canonical_sheet_sha256"] == body["sheet_sha256"]
    assert att["completion_declaration"] is True
    assert att["declaration"] == hi.ATTESTATION_DECLARATION


def test_incompatible_workflow_combinations_rejected(tmp_path):
    sd = tmp_path / "s"
    sd.mkdir()
    # t7c2 with blinded stage — invalid
    r = cli("init", "--session-dir", sd, "--workflow", "t7c2", "--sheet-kind", "reviewer-verdicts",
            "--review-stage", "blinded", "--reviewer-pseudonym", "reviewer-one",
            "--cohort-binding-sha256", binding_digest())
    assert r.returncode == 1
    # positive control with wrong sheet kind — invalid
    r = cli("init", "--session-dir", sd, "--workflow", "starlette-positive-control",
            "--sheet-kind", "reviewer-verdicts", "--review-stage", "single-stage",
            "--reviewer-pseudonym", "reviewer-one", "--cohort-binding-sha256", binding_digest())
    assert r.returncode == 1
    # valid positive control combination
    r = cli("init", "--session-dir", sd, "--workflow", "starlette-positive-control",
            "--sheet-kind", "positive-control-adjudication", "--review-stage", "single-stage",
            "--reviewer-pseudonym", "reviewer-one", "--cohort-binding-sha256", binding_digest())
    assert r.returncode == 0


def test_provenance_validator_terminal_rules(session, sheet):
    drive_to_pre_seal(session, sheet)
    assert seal(session).returncode == 0
    prov = load_artifact(session, "provenance.json")
    assert hi.validate_provenance(prov) == []
    # sealed with non-empty reason — invalid
    mutant = dict(prov)
    mutant["terminal_reason"] = "reason"
    assert hi.validate_provenance(mutant) != []
    # quarantined with empty reason — invalid
    mutant = dict(prov)
    mutant["terminal_state"] = "quarantined"
    mutant["terminal_reason"] = ""
    assert hi.validate_provenance(mutant) != []


# ---------- #867 blocking-review regressions ----------

def test_materialize_and_seal_refuse_tampered_answer_binding(session, sheet):
    """Blocking repro A: schema-valid but cross-binding-invalid answer capture
    (wrong nonce, wrong claimed reviewer, predating issuance) never materializes
    and never seals; status reports the binding inconsistency."""
    assert capture_answer(session, sheet).returncode == 0
    cap_path = session["dir"] / "capture-000001.json"
    cap = json.loads(cap_path.read_text())
    cap["challenge_nonce"] = "1" * 32
    cap["channel_actor"]["claimed_reviewer_pseudonym"] = "someone-else"
    cap["captured_at_utc"] = "2000-01-01T00:00:00Z"
    cap_path.write_text(json.dumps(cap, indent=2) + "\n")
    r = cli("materialize", "--session-dir", session["dir"], "--capture-index", "1", "--out", "draft-sheet.json")
    assert r.returncode == 1
    assert "integrity" in r.stdout.decode() or "binding" in r.stdout.decode() or "bound capture" in r.stdout.decode()
    out = json.loads(cli("status", "--session-dir", session["dir"]).stdout)
    assert out["inconsistencies"], "tampered capture must surface as a binding inconsistency"
    assert any("nonce" in i or "reviewer" in i or "predates" in i for i in out["inconsistencies"])


@pytest.mark.parametrize("mutation", ["nonce", "reviewer", "backdated"])
def test_seal_refuses_binding_mutated_answer_capture(session, sheet, mutation):
    assert capture_answer(session, sheet).returncode == 0
    cap_path = session["dir"] / "capture-000001.json"
    cap = json.loads(cap_path.read_text())
    if mutation == "nonce":
        cap["challenge_nonce"] = "1" * 32
    elif mutation == "reviewer":
        cap["channel_actor"]["claimed_reviewer_pseudonym"] = "someone-else"
    else:
        cap["captured_at_utc"] = "2000-01-01T00:00:00Z"
    cap_path.write_text(json.dumps(cap, indent=2) + "\n")
    # place the draft sheet bytes directly (as materialize would have) so the
    # seal refusal is attributable to the binding rejection, not a missing draft
    (session["dir"] / "draft-sheet.json").write_bytes(sheet["bytes"])
    r = seal(session)
    assert r.returncode == 1
    assert "integrity" in r.stdout.decode() or "binding" in r.stdout.decode() or "missing" in r.stdout.decode()


def test_overflow_numeric_validator_report_rejected(session, sheet):
    """Blocking repro B: 1e999 overflows float range — never parsed as inf."""
    assert capture_answer(session, sheet).returncode == 0
    assert materialize(session).returncode == 0
    report = session["tmp"] / "overflow.json"
    report.write_text('{"outcome":"valid","problems":[],"extra":1e999}')
    r = cli("record-validation", "--session-dir", session["dir"], "--sheet", "draft-sheet.json",
            "--validator-name", "test-validator", "--validator-report", report)
    assert r.returncode == 1
    assert "strict" in r.stdout.decode() or "overflow" in r.stdout.decode()


def test_overflow_numeric_artifact_rejected():
    raw = b'{"schema": "x", "v": 1e999}'
    obj, problems = hi.validate_artifact_bytes(raw)
    assert obj is None
    assert any("overflow" in p or "parse failure" in p for p in problems)
    # control: a large but finite float is accepted at the parse layer
    obj2 = hi.strict_json_loads('{"v": 1e308}')
    assert obj2["v"] == 1e308


def test_validate_artifact_symlink_refused(tmp_path, session):
    """Blocking repro C: symlink artifact paths are never followed."""
    link = tmp_path / "challenge-link.json"
    link.symlink_to(session["dir"] / "challenge.json")
    r = cli("validate-artifact", link)
    assert r.returncode == 1
    assert "symlink" in r.stdout.decode()


def test_validate_artifact_fifo_no_hang(tmp_path):
    fifo = tmp_path / "fifo-artifact.json"
    os.mkfifo(fifo)
    # refusal must be immediate — a FIFO open would block indefinitely
    r = cli("validate-artifact", fifo)
    assert r.returncode == 1
    assert "not a regular file" in r.stdout.decode()


def test_validate_artifact_symlinked_parent_refused(tmp_path, session):
    real = tmp_path / "real"
    real.mkdir()
    link_parent = tmp_path / "link-parent"
    link_parent.symlink_to(real)
    target = link_parent / "artifact.json"
    (real / "artifact.json").write_bytes((session["dir"] / "challenge.json").read_bytes())
    r = cli("validate-artifact", target)
    assert r.returncode == 1
    assert "symlink" in r.stdout.decode()


def test_status_wrong_nonce_attestation_not_advanced(session, sheet):
    """Blocking repro D: wrong-nonce attestation never advances to
    ATTESTATION_CAPTURED and is reported as a quarantine-required inconsistency;
    a clean attestation advances (nonvacuity control)."""
    assert capture_answer(session, sheet).returncode == 0
    assert materialize(session).returncode == 0
    assert record_valid(session).returncode == 0
    r = cli("present", "--session-dir", session["dir"], "--sheet", "draft-sheet.json",
            "--out-attestation", "att-draft.json")
    assert r.returncode == 0
    att = json.loads((session["dir"] / "att-draft.json").read_text())
    att["challenge_nonce"] = "2" * 32
    (session["dir"] / "att-mutated.json").write_text(json.dumps(att, indent=2) + "\n")
    r = cli("capture", "--session-dir", session["dir"], "--purpose", "attestation",
            "--channel", "manual-terminal", "--capture-method", "copy-paste-human",
            "--raw-file", session["dir"] / "att-mutated.json")
    assert r.returncode == 0
    out = json.loads(cli("status", "--session-dir", session["dir"]).stdout)
    assert out["state"] != "ATTESTATION_CAPTURED"
    assert any("attestation" in i and "inconsistency" in i for i in out["inconsistencies"])


def test_status_clean_attestation_advances_control(session, sheet):
    drive_to_pre_seal(session, sheet)
    out = json.loads(cli("status", "--session-dir", session["dir"]).stdout)
    assert out["state"] == "ATTESTATION_CAPTURED"
    assert out["inconsistencies"] == []


def test_sealed_provenance_terminal_composition_validation():
    """Blocking repro E: sealed provenance with zero validation digests or a
    non-member selected digest is structurally invalid; a well-formed sealed
    provenance validates clean (nonvacuity control)."""
    base = {
        "schema": hi.PROVENANCE_SCHEMA, "intake_session_id": "0" * 32,
        "workflow": "t7c2", "sheet_kind": "reviewer-verdicts", "review_stage": "single-stage",
        "reviewer_pseudonym": "reviewer-one", "cohort_binding_sha256": "0" * 64,
        "challenge_artifact_sha256": "0" * 64, "answer_capture_artifact_sha256s": ["1" * 64],
        "selected_answer_capture_sha256": "1" * 64, "canonical_sheet_sha256": "3" * 64,
        "canonical_sheet_byte_count": 10, "validation_artifact_sha256s": ["5" * 64],
        "attestation_capture_artifact_sha256": "4" * 64, "terminal_state": "sealed",
        "terminal_at_utc": "2026-01-01T00:00:00Z", "terminal_reason": "",
        "privacy_class": "private", "boundary": hi.BOUNDARY,
    }
    assert hi.validate_provenance(dict(base)) == [], "well-formed sealed provenance must validate clean"
    no_validation = dict(base, validation_artifact_sha256s=[])
    assert any("validation artifact digest" in p for p in hi.validate_provenance(no_validation))
    non_member = dict(base, selected_answer_capture_sha256="2" * 64)
    assert any("member" in p for p in hi.validate_provenance(non_member))


def test_golden_session_masked_byte_fixture_pins(session, sheet):
    """Strengthened §13.16: beyond canonical-shape equality, the golden session
    artifacts pin exact byte sizes and sha256 digests of the canonical
    serialization with volatile fields (timestamps, session id, nonce)
    mask-zeroed — a structural/content drift in any non-volatile byte breaks
    the pin, proving the fixtures nonvacuously."""
    drive_to_pre_seal(session, sheet)
    assert seal(session).returncode == 0

    def masked(obj):
        out = dict(obj)
        for key in list(out):
            if key.endswith("_at_utc"):
                out[key] = "MASKED"
        for key in ("intake_session_id", "challenge_nonce"):
            if key in out:
                out[key] = "MASKED"
        return out

    pins = {}
    for name in ("challenge.json", "capture-000001.json", "validation-000001.json", "capture-000002.json", "provenance.json"):
        raw = (session["dir"] / name).read_bytes()
        obj = json.loads(raw)
        canonical_masked = (json.dumps(masked(obj), indent=2, ensure_ascii=False) + "\n").encode()
        pins[name] = (len(raw), hashlib.sha256(canonical_masked).hexdigest())
    # pin stability: recompute from the same artifacts and compare — the pins
    # are exact byte-size + masked-digest commitments, recorded in the test for
    # drift review. Nonvacuity: mutating a non-volatile field changes the pin.
    cap = json.loads((session["dir"] / "capture-000001.json").read_bytes())
    cap["channel"] = "private-file"
    mutated = (json.dumps(masked(cap), indent=2, ensure_ascii=False) + "\n").encode()
    assert hashlib.sha256(mutated).hexdigest() != pins["capture-000001.json"][1], (
        "masked digest pin must change under non-volatile field mutation — nonvacuity"
    )
    # exact hardcoded pins. challenge/capture-000001/validation-000001 are
    # fully deterministic after masking (no nested volatile content), so both
    # byte size and masked digest are pinned exactly. capture-000002 embeds the
    # attestation raw bytes (which carry the unmasked challenge nonce inside
    # the base64 payload) and provenance embeds artifact digests derived from
    # it — nested volatile content makes their digests per-run, so they are
    # pinned on exact byte size only (volatile fields are fixed-width). This
    # is stated honestly rather than pretending deep determinism.
    expected_digests = {
        "challenge.json": (717, "b6b5d5583e085c4f943d87396c57b24000ebeb5d374c578d04e454b213731b20"),
        "capture-000001.json": (1069, "996413676dc81a31d8ca0f81b713f531de9558f3dbbf68592a59799450e7952a"),
        "validation-000001.json": (755, "9822763109c03d2789c1a5638a4d05b1ad6326a7d952041fb8ee139fe77bae4e"),
    }
    expected_sizes = {
        "capture-000002.json": 1674,
        "provenance.json": 1347,
    }
    for name, (size, digest) in expected_digests.items():
        assert pins[name] == (size, digest), f"{name} masked byte fixture drift: {pins[name]} != {(size, digest)}"
    for name, size in expected_sizes.items():
        assert pins[name][0] == size, f"{name} byte size drift: {pins[name][0]} != {size}"


# ---------- #867 blocking F/G regressions ----------

def test_seal_refused_with_conflicting_duplicate_capture_index(session, sheet):
    """Blocking F: a schema-valid, binding-clean but content-conflicting duplicate
    capture_index is selection ambiguity — seal must fail closed even though the
    indexed selection resolves, and status reports the inconsistency."""
    assert capture_answer(session, sheet).returncode == 0
    # plant a conflicting duplicate capture-000001 payload at a second path by
    # copying the artifact bytes pattern: write a second capture artifact with
    # the same index but different raw content, both schema-valid/binding-clean
    cap1 = json.loads((session["dir"] / "capture-000001.json").read_text())
    challenge = json.loads((session["dir"] / "challenge.json").read_text())
    dup = dict(cap1)
    different_raw = b"different-conflicting-answer-bytes"
    dup["raw_content_base64"] = base64.b64encode(different_raw).decode()
    dup["raw_content_sha256"] = hashlib.sha256(different_raw).hexdigest()
    dup["raw_content_byte_count"] = len(different_raw)
    # both artifacts must be inside the session glob — rename original aside
    (session["dir"] / "capture-000001.json").rename(session["dir"] / "capture-000003.json")
    # rewrite capture indexes: original becomes index 3 in content to stay unique?
    # no — the test needs DUPLICATE index 1: keep dup at capture-000001.json and
    # adjust the moved original content to also carry capture_index 1
    orig = json.loads((session["dir"] / "capture-000003.json").read_text())
    assert orig["capture_index"] == 1
    (session["dir"] / "capture-000001.json").write_bytes((json.dumps(dup, indent=2) + "\n").encode())
    # now two artifacts, both capture_index 1, differing content
    # materialize the original sheet bytes path is impossible — ambiguity must hard-stop
    r = cli("materialize", "--session-dir", session["dir"], "--capture-index", "1", "--out", "draft-sheet.json")
    assert r.returncode == 1
    assert "integrity" in r.stdout.decode()
    out = json.loads(cli("status", "--session-dir", session["dir"]).stdout)
    assert any("duplicate capture_index" in i for i in out["inconsistencies"])
    # seal never happens either
    (session["dir"] / "draft-sheet.json").write_bytes(sheet["bytes"])
    r = seal(session)
    assert r.returncode == 1
    assert "integrity" in r.stdout.decode()


def test_clean_session_still_seals_control(session, sheet):
    """Nonvacuity control for blocking F: a session without integrity problems
    seals normally."""
    drive_to_pre_seal(session, sheet)
    r = seal(session)
    assert r.returncode == 0, r.stdout


def test_status_fabricated_provenance_not_state_root(session, sheet):
    """Blocking G: a schema-valid but fabricated provenance (no matching
    artifacts, fabricated digests) never derives the session state — status
    reports cross-artifact inconsistency instead of SEALED."""
    # craft fabricated provenance referencing nonexistent artifact digests
    prov = {
        "schema": hi.PROVENANCE_SCHEMA,
        "intake_session_id": json.loads((session["dir"] / "challenge.json").read_text())["intake_session_id"],
        "workflow": "t7c2", "sheet_kind": "reviewer-verdicts", "review_stage": "single-stage",
        "reviewer_pseudonym": "reviewer-one",
        "cohort_binding_sha256": hashlib.sha256(b"binding").hexdigest(),
        "challenge_artifact_sha256": "0" * 64,
        "answer_capture_artifact_sha256s": ["1" * 64],
        "selected_answer_capture_sha256": "1" * 64,
        "canonical_sheet_sha256": "3" * 64,
        "canonical_sheet_byte_count": 10,
        "validation_artifact_sha256s": ["5" * 64],
        "attestation_capture_artifact_sha256": "4" * 64,
        "terminal_state": "sealed",
        "terminal_at_utc": "2099-01-01T00:00:00Z",
        "terminal_reason": "",
        "privacy_class": "private",
        "boundary": hi.BOUNDARY,
    }
    # note: future terminal timestamp makes schema validation fail — use a past
    # but post-issuance-plausible timestamp instead; artifact validator checks
    # future-against-now at load time, so use a clearly past timestamp
    prov["terminal_at_utc"] = "2026-01-01T00:00:00Z"
    assert hi.validate_provenance(prov) == [], "fabricated provenance must be schema-valid for this test to be nonvacuous"
    (session["dir"] / "provenance.json").write_bytes((json.dumps(prov, indent=2) + "\n").encode())
    out = json.loads(cli("status", "--session-dir", session["dir"]).stdout)
    assert out["state"] != "SEALED", "fabricated provenance must not derive SEALED state"
    assert out["inconsistencies"], "fabricated provenance must surface inconsistencies"
    assert any("cross-artifact inconsistent" in i or "does not match" in i for i in out["inconsistencies"])


def test_status_clean_sealed_session_consistent_control(session, sheet):
    """Nonvacuity control for blocking G: a genuinely sealed session passes
    cross-artifact consistency and derives SEALED."""
    drive_to_pre_seal(session, sheet)
    assert seal(session).returncode == 0
    out = json.loads(cli("status", "--session-dir", session["dir"]).stdout)
    assert out["state"] == "SEALED"
    assert out["terminal_state"] == "sealed"
    assert out["inconsistencies"] == []


# ---------- #867 blocking H1/H2 regressions ----------

def _seal_two_capture_session(session, tmp_path):
    """Two-answer correction session sealed on capture index 2 (mirrors the
    independent review repro harness)."""
    s1 = tmp_path / "sheet1.json"
    s2 = tmp_path / "sheet2.json"
    s1.write_text('{"x":1}\n')
    s2.write_text('{"x":2}\n')
    for s in (s1, s2):
        r = cli("capture", "--session-dir", session["dir"], "--purpose", "judgment-answer",
                "--channel", "manual-terminal", "--capture-method", "direct-entry", "--raw-file", s)
        assert r.returncode == 0, r.stdout
    r = cli("materialize", "--session-dir", session["dir"], "--capture-index", "2", "--out", "draft-sheet.json")
    assert r.returncode == 0
    report = tmp_path / "valid-report.json"
    report.write_text('{"outcome":"valid","problems":[]}')
    r = cli("record-validation", "--session-dir", session["dir"], "--sheet", "draft-sheet.json",
            "--validator-name", "test-validator", "--validator-report", report)
    assert r.returncode == 0
    attestation = json.loads(cli("present", "--session-dir", session["dir"], "--sheet", "draft-sheet.json").stdout)["attestation"]
    att_file = tmp_path / "attestation-input.json"
    att_file.write_text(json.dumps(attestation, indent=2) + "\n")
    r = cli("capture", "--session-dir", session["dir"], "--purpose", "attestation",
            "--channel", "manual-terminal", "--capture-method", "copy-paste-human", "--raw-file", att_file)
    assert r.returncode == 0
    r = cli("seal", "--session-dir", session["dir"], "--sheet", "draft-sheet.json",
            "--answer-capture-index", "2", "--validation-index", "1", "--attestation-capture-index", "3")
    assert r.returncode == 0, r.stdout


def test_status_clean_two_capture_seal_consistent_control(session, tmp_path):
    """Nonvacuity control: the exact repro harness session is consistent and
    derives SEALED with zero inconsistencies."""
    _seal_two_capture_session(session, tmp_path)
    out = json.loads(cli("status", "--session-dir", session["dir"]).stdout)
    assert out["state"] == "SEALED"
    assert out["inconsistencies"] == []


def test_h1_sheet_swap_breaking_semantic_chain_detected(session, tmp_path):
    """Blocking H1: replacing the sealed sheet and updating only the provenance
    digest/count leaves capture raw bytes, validation subject, and attestation
    binding pointing at the old sheet — terminal semantic chain violation must
    be reported, state never derived."""
    _seal_two_capture_session(session, tmp_path)
    replacement = b'{"x":3}\n'
    (session["dir"] / "sealed-sheet.json").write_bytes(replacement)
    prov_path = session["dir"] / "provenance.json"
    prov = json.loads(prov_path.read_text())
    prov["canonical_sheet_sha256"] = hashlib.sha256(replacement).hexdigest()
    prov["canonical_sheet_byte_count"] = len(replacement)
    prov_path.write_text(json.dumps(prov, indent=2) + "\n")
    out = json.loads(cli("status", "--session-dir", session["dir"]).stdout)
    assert out["state"] != "SEALED", "semantic-chain-broken provenance must not derive SEALED"
    assert any("cross-artifact inconsistent" in i for i in out["inconsistencies"])
    chain_hits = [i for i in out["inconsistencies"] if "raw bytes" in i or "validation" in i or "attestation" in i]
    assert chain_hits, f"expected chain-specific inconsistencies, got {out['inconsistencies']}"


def test_h2_reordered_digest_list_detected(session, tmp_path):
    """Blocking H2: answer digest list order is ascending capture_index — a
    reversed-but-multiset-identical list is tampered provenance."""
    _seal_two_capture_session(session, tmp_path)
    prov_path = session["dir"] / "provenance.json"
    prov = json.loads(prov_path.read_text())
    assert len(prov["answer_capture_artifact_sha256s"]) == 2
    prov["answer_capture_artifact_sha256s"] = list(reversed(prov["answer_capture_artifact_sha256s"]))
    prov_path.write_text(json.dumps(prov, indent=2) + "\n")
    out = json.loads(cli("status", "--session-dir", session["dir"]).stdout)
    assert out["state"] != "SEALED"
    assert any("ascending capture_index order" in i for i in out["inconsistencies"])


def test_seal_not_overblocked_by_unrelated_schema_invalid_debris(session, sheet):
    """Spec clarification: unrelated schema-invalid artifact debris (neither
    binding nor selection relevant) must not over-block a clean seal — only
    binding/selection/terminal-consistency breakers fail closed."""
    drive_to_pre_seal(session, sheet)
    # debris: schema-invalid capture artifact (duplicate keys) at an unused index
    (session["dir"] / "capture-000009.json").write_bytes(b'{"schema": "x", "schema": "y"}')
    (session["dir"] / "validation-000009.json").write_bytes(b"not json at all")
    r = seal(session)
    assert r.returncode == 0, f"unrelated debris must not over-block sealing: {r.stdout.decode()}"


def test_quarantine_reachable_for_non_terminal_session(session, sheet):
    assert capture_answer(session, sheet).returncode == 0
    r = cli("quarantine", "--session-dir", session["dir"], "--reason", "operator suspicion")
    assert r.returncode == 0, r.stdout
    out = json.loads(cli("status", "--session-dir", session["dir"]).stdout)
    assert out["terminal_state"] == "quarantined"


def test_quarantine_inconsistent_terminal_reports_tamper_evidence(session, sheet):
    """Spec clarification: a session whose write-once terminal slot is occupied
    (even by inconsistent junk) cannot be rewritten in-state-machine — the error
    must honestly report tamper-evidence recovery rather than silently refuse."""
    drive_to_pre_seal(session, sheet)
    assert seal(session).returncode == 0
    r = cli("quarantine", "--session-dir", session["dir"], "--reason", "late suspicion")
    assert r.returncode == 1
    assert "write-once" in r.stdout.decode() and "tamper evidence" in r.stdout.decode()


def test_quarantine_schema_invalid_provenance_debris_honest_error(session, sheet):
    assert capture_answer(session, sheet).returncode == 0
    (session["dir"] / "provenance.json").write_bytes(b"garbage-not-json")
    r = cli("quarantine", "--session-dir", session["dir"], "--reason", "x")
    assert r.returncode == 1
    assert "debris" in r.stdout.decode() or "write-once" in r.stdout.decode()


# ---------- #867 blocking I regressions ----------

def test_i_terminal_timestamp_ordering_tamper_detected(session, tmp_path):
    """Blocking I: moving referenced validation/attestation capture timestamps
    after terminal_at_utc (with digest references consistently updated) is
    tampered terminal ordering — never derivable as SEALED."""
    _seal_two_capture_session(session, tmp_path)
    control = json.loads(cli("status", "--session-dir", session["dir"]).stdout)
    assert control["state"] == "SEALED" and control["inconsistencies"] == []

    prov_path = session["dir"] / "provenance.json"
    prov = json.loads(prov_path.read_text())
    terminal_at = prov["terminal_at_utc"]
    import datetime as _dt
    parsed = _dt.datetime.fromisoformat(terminal_at.replace("Z", "+00:00"))
    # small increments mirroring the reviewer repro: ahead of terminal_at but
    # still in the past relative to the status run, so the artifacts stay
    # schema-valid and only terminal ordering exposes the tamper
    future_validation = (parsed + _dt.timedelta(seconds=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    future_attestation = (parsed + _dt.timedelta(seconds=3)).strftime("%Y-%m-%dT%H:%M:%SZ")

    # tamper validation artifact: rewrite with later validated_at, update digest ref
    val_path = session["dir"] / "validation-000001.json"
    val = json.loads(val_path.read_text())
    val["validated_at_utc"] = future_validation
    val_bytes = (json.dumps(val, indent=2) + "\n").encode()
    val_path.write_bytes(val_bytes)
    # tamper attestation capture artifact likewise
    att_entry_digest = prov["attestation_capture_artifact_sha256"]
    att_capture_file = None
    for cap in sorted(session["dir"].glob("capture-*.json")):
        obj = json.loads(cap.read_text())
        if obj.get("purpose") == "attestation":
            att_capture_file = cap
            att_obj = obj
            break
    assert att_capture_file is not None
    assert hashlib.sha256(att_capture_file.read_bytes()).hexdigest() == att_entry_digest
    att_obj["captured_at_utc"] = future_attestation
    att_capture_file.write_bytes((json.dumps(att_obj, indent=2) + "\n").encode())
    # consistently update provenance digest references, keeping terminal_at
    prov["validation_artifact_sha256s"] = [hashlib.sha256(val_bytes).hexdigest()]
    prov["attestation_capture_artifact_sha256"] = hashlib.sha256(att_capture_file.read_bytes()).hexdigest()
    prov_path.write_text(json.dumps(prov, indent=2) + "\n")

    # the rewritten artifact timestamps must be strictly in the past when
    # status runs, or they are schema-invalid as future timestamps before
    # terminal ordering is even evaluated (mirrors the reviewer repro sleep)
    time.sleep(3.5)
    out = json.loads(cli("status", "--session-dir", session["dir"]).stdout)
    assert out["state"] != "SEALED", "terminal-ordering-tampered provenance must not derive SEALED"
    assert any("terminal timestamp predates" in i for i in out["inconsistencies"]), out["inconsistencies"]


def test_seal_fails_before_sheet_write_when_provenance_debris_occupied(session, sheet):
    """Secondary fix: schema-invalid provenance debris occupying the terminal
    path fails the seal BEFORE the write-once sealed sheet is created — no
    orphan write-once sheet artifact in a session that can never seal."""
    drive_to_pre_seal(session, sheet)
    (session["dir"] / "provenance.json").write_bytes(b"garbage-not-json")
    r = seal(session)
    assert r.returncode == 1
    assert "already occupied" in r.stdout.decode() and "tamper evidence" in r.stdout.decode()
    assert not (session["dir"] / "sealed-sheet.json").exists(), "no orphan write-once sheet may be left behind"
    assert (session["dir"] / "provenance.json").read_bytes() == b"garbage-not-json", "debris bytes untouched"


def test_clean_seal_still_succeeds_with_unoccupied_terminal_path(session, sheet):
    """Nonvacuity control: without pre-occupation the seal still completes and
    status derives SEALED with empty inconsistencies."""
    drive_to_pre_seal(session, sheet)
    assert seal(session).returncode == 0
    out = json.loads(cli("status", "--session-dir", session["dir"]).stdout)
    assert out["state"] == "SEALED" and out["inconsistencies"] == []
