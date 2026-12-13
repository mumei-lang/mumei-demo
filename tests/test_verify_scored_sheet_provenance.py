"""Scored-sheet provenance verifier tests (PR-1 core).

All fixtures are synthetic local sessions driven through the I1 CLI; no
network, LLM, measurement, target execution, or live witness acquisition.
The byte-exactness crux: a sheet differing by even formatting whitespace
from the attested bytes must never bind, even when the parsed object is
identical."""
from __future__ import annotations

import hashlib
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "verify_scored_sheet_provenance.py"
I1_SCRIPT = ROOT / "scripts" / "human_intake.py"
I3A_SCRIPT = ROOT / "scripts" / "human_intake_channel.py"

sys.path.insert(0, str(ROOT / "scripts"))
import verify_scored_sheet_provenance as vsp  # noqa: E402
import human_intake as hi  # noqa: E402

CANONICAL_SHEET_BYTES = json.dumps({"verdicts": {"row1": "pass"}}, indent=2).encode()
CANONICAL_SHEET_SHA256 = hashlib.sha256(CANONICAL_SHEET_BYTES).hexdigest()
BOUNDARY = vsp.VERDICT_BOUNDARY


def i1(*args):
    return subprocess.run([sys.executable, str(I1_SCRIPT)] + [str(a) for a in args], capture_output=True)


def cli(*args, timeout=30):
    return subprocess.run([sys.executable, str(SCRIPT)] + [str(a) for a in args], capture_output=True, timeout=timeout)


def binding_digest(seed=b"binding"):
    return hashlib.sha256(seed).hexdigest()


def make_sheet_file(tmp_path, content=CANONICAL_SHEET_BYTES, name="sheet-input.json"):
    path = tmp_path / name
    path.write_bytes(content)
    return path


@pytest.fixture()
def sealed(tmp_path):
    """A fully sealed synthetic t7c2 session; returns paths and digests."""
    sd = tmp_path / "session"
    sd.mkdir()
    r = i1("init", "--session-dir", sd, "--workflow", "t7c2", "--sheet-kind", "reviewer-verdicts",
           "--review-stage", "single-stage", "--reviewer-pseudonym", "reviewer-one",
           "--cohort-binding-sha256", binding_digest())
    assert r.returncode == 0, r.stderr
    sheet_input = make_sheet_file(tmp_path)
    r = i1("capture", "--session-dir", sd, "--purpose", "judgment-answer",
           "--channel", "manual-terminal", "--capture-method", "direct-entry", "--raw-file", sheet_input)
    assert r.returncode == 0, r.stderr
    r = i1("materialize", "--session-dir", sd, "--capture-index", "1", "--out", "draft-sheet.json")
    assert r.returncode == 0, r.stderr
    report = tmp_path / "report.json"
    report.write_text(json.dumps({"outcome": "valid", "problems": []}))
    r = i1("record-validation", "--session-dir", sd, "--sheet", "draft-sheet.json",
           "--validator-name", "test-validator", "--validator-report", report)
    assert r.returncode == 0, r.stderr
    r = i1("present", "--session-dir", sd, "--sheet", "draft-sheet.json", "--out-attestation", "att-draft.json")
    assert r.returncode == 0, r.stderr
    r = i1("capture", "--session-dir", sd, "--purpose", "attestation",
           "--channel", "manual-terminal", "--capture-method", "copy-paste-human",
           "--raw-file", sd / "att-draft.json")
    assert r.returncode == 0, r.stderr
    r = i1("seal", "--session-dir", sd, "--sheet", "draft-sheet.json",
           "--answer-capture-index", "1", "--validation-index", "1", "--attestation-capture-index", "2")
    assert r.returncode == 0, r.stderr
    return {
        "dir": sd, "tmp": tmp_path, "sheet_path": sheet_input,
        "sealed_sheet": sd / "sealed-sheet.json",
    }


def verdict_of(proc):
    assert proc.stdout, proc.stderr.decode("utf-8", "replace")
    return json.loads(proc.stdout.decode("utf-8"))


def run_verify(sealed, sheet_path=None, extra=()):
    sheet = sheet_path or sealed["sealed_sheet"]
    return cli("verify", "--sheet-file", sheet, "--session-dir", sealed["dir"], *extra)


# ---------- golden bound chain ----------

def test_sealed_session_binds_exact_sheet_bytes(sealed):
    proc = run_verify(sealed)
    assert proc.returncode == 0, proc.stdout.decode() + proc.stderr.decode()
    verdict = verdict_of(proc)
    assert verdict["verdict"] == "bound"
    assert verdict["failure_reason"] == ""
    assert verdict["sheet_sha256"] == hashlib.sha256(sealed["sealed_sheet"].read_bytes()).hexdigest()
    assert verdict["sheet_byte_count"] == len(sealed["sealed_sheet"].read_bytes())
    assert verdict["boundary"] == BOUNDARY
    assert verdict["schema"] == vsp.VERDICT_SCHEMA


def test_bound_verdict_exact_key_set_pinned(sealed):
    proc = run_verify(sealed)
    verdict = verdict_of(proc)
    assert set(verdict) == {
        "schema", "verdict", "failure_reason", "sheet_sha256", "sheet_byte_count",
        "session_dir_sha256_closure", "intake_session_id", "workflow", "sheet_kind",
        "review_stage", "reviewer_pseudonym", "terminal_at_utc", "channel_closure", "boundary",
    }
    assert set(verdict["session_dir_sha256_closure"]) == {
        "challenge_artifact_sha256", "provenance_artifact_sha256",
        "selected_answer_capture_sha256", "attestation_capture_artifact_sha256",
        "validation_artifact_sha256s",
    }


def test_bound_closure_digests_match_session_artifact_bytes(sealed):
    proc = run_verify(sealed)
    verdict = verdict_of(proc)
    closure = verdict["session_dir_sha256_closure"]
    sd = sealed["dir"]
    assert closure["challenge_artifact_sha256"] == hashlib.sha256((sd / "challenge.json").read_bytes()).hexdigest()
    assert closure["provenance_artifact_sha256"] == hashlib.sha256((sd / "provenance.json").read_bytes()).hexdigest()
    assert closure["selected_answer_capture_sha256"] == hashlib.sha256((sd / "capture-000001.json").read_bytes()).hexdigest()
    assert closure["attestation_capture_artifact_sha256"] == hashlib.sha256((sd / "capture-000002.json").read_bytes()).hexdigest()
    assert closure["validation_artifact_sha256s"] == [
        hashlib.sha256((sd / "validation-000001.json").read_bytes()).hexdigest()
    ]
    assert verdict["intake_session_id"]
    assert verdict["workflow"] == "t7c2"
    assert verdict["reviewer_pseudonym"] == "reviewer-one"
    assert verdict["channel_closure"] is None


def test_verdict_artifact_canonical_encoding_pinned(sealed):
    proc = run_verify(sealed)
    raw = proc.stdout
    assert raw.endswith(b"\n") and not raw.endswith(b"\n\n")
    assert b"\r" not in raw
    obj = json.loads(raw)
    assert vsp.verdict_canonical_bytes(obj) == raw


def test_byte_fixture_sha256_and_size_pins(sealed):
    assert hashlib.sha256(CANONICAL_SHEET_BYTES).hexdigest() == CANONICAL_SHEET_SHA256
    assert len(CANONICAL_SHEET_BYTES) == 42


# ---------- byte-exactness crux ----------

def test_trailing_whitespace_mutation_never_binds_even_when_object_identical(sealed):
    mutated = sealed["tmp"] / "mutated-sheet.json"
    mutated.write_bytes(CANONICAL_SHEET_BYTES + b"\n")
    assert json.loads(mutated.read_bytes()) == json.loads(CANONICAL_SHEET_BYTES)
    proc = run_verify(sealed, sheet_path=mutated)
    assert proc.returncode == 1
    verdict = verdict_of(proc)
    assert verdict["verdict"] == "unbound"
    assert verdict["failure_reason"] == "sheet-bytes-mismatch"


def test_canonical_reencoding_of_same_object_never_binds(sealed):
    reencoded = sealed["tmp"] / "reencoded-sheet.json"
    obj = json.loads(CANONICAL_SHEET_BYTES)
    reencoded.write_bytes((json.dumps(obj, sort_keys=True) + "\n").encode())
    assert json.loads(reencoded.read_bytes()) == obj
    proc = run_verify(sealed, sheet_path=reencoded)
    assert proc.returncode == 1
    assert verdict_of(proc)["failure_reason"] == "sheet-bytes-mismatch"


def test_one_byte_content_mutation_never_binds(sealed):
    mutated = sealed["tmp"] / "onebyte-sheet.json"
    data = bytearray(CANONICAL_SHEET_BYTES)
    data[3] ^= 1
    mutated.write_bytes(bytes(data))
    proc = run_verify(sealed, sheet_path=mutated)
    assert proc.returncode == 1
    assert verdict_of(proc)["failure_reason"] == "sheet-bytes-mismatch"


def test_exact_bytes_copy_elsewhere_binds(sealed):
    copy_path = sealed["tmp"] / "elsewhere.json"
    copy_path.write_bytes(sealed["sealed_sheet"].read_bytes())
    proc = run_verify(sealed, sheet_path=copy_path)
    assert proc.returncode == 0
    assert verdict_of(proc)["verdict"] == "bound"


# ---------- terminal states ----------

def test_missing_provenance_is_artifact_invalid_not_sealed(sealed):
    (sealed["dir"] / "provenance.json").unlink()
    proc = run_verify(sealed)
    assert proc.returncode == 1
    assert verdict_of(proc)["failure_reason"] == "session-artifact-invalid"


def test_unsealed_session_no_provenance(sealed):
    fresh = sealed["tmp"] / "fresh"
    fresh.mkdir()
    r = i1("init", "--session-dir", fresh, "--workflow", "t7c2", "--sheet-kind", "reviewer-verdicts",
           "--review-stage", "single-stage", "--reviewer-pseudonym", "reviewer-one",
           "--cohort-binding-sha256", binding_digest())
    assert r.returncode == 0
    proc = cli("verify", "--sheet-file", sealed["sealed_sheet"], "--session-dir", fresh)
    assert proc.returncode == 1
    assert verdict_of(proc)["failure_reason"] == "session-artifact-invalid"


@pytest.mark.parametrize("state", ["validation_failed", "rejected_ineligible", "quarantined"])
def test_non_sealed_terminal_states_fail_with_exact_vocabulary(sealed, state):
    prov_path = sealed["dir"] / "provenance.json"
    provenance = json.loads(prov_path.read_bytes())
    # rebuild provenance bytes as the terminal state would carry them
    provenance["terminal_state"] = state
    provenance["terminal_reason"] = f"synthetic {state} fixture"
    if state in ("validation_failed", "rejected_ineligible", "quarantined"):
        provenance["attestation_capture_artifact_sha256"] = None
    if state == "rejected_ineligible":
        provenance["selected_answer_capture_sha256"] = None
        provenance["canonical_sheet_sha256"] = None
        provenance["canonical_sheet_byte_count"] = None
    if state != "sealed":
        provenance["terminal_reason"] = f"synthetic {state} fixture"
    prov_path.unlink()
    prov_path.write_bytes(hi.canonical_bytes(provenance))
    proc = run_verify(sealed)
    assert proc.returncode == 1
    assert verdict_of(proc)["failure_reason"] == f"terminal-not-sealed:{state}"


# ---------- chain digest closure ----------

def test_challenge_digest_mismatch(sealed):
    prov_path = sealed["dir"] / "provenance.json"
    provenance = json.loads(prov_path.read_bytes())
    provenance["challenge_artifact_sha256"] = "0" * 64
    prov_path.unlink()
    prov_path.write_bytes(hi.canonical_bytes(provenance))
    proc = run_verify(sealed)
    assert proc.returncode == 1
    assert verdict_of(proc)["failure_reason"] == "chain-digest-mismatch:challenge"


def test_validation_digest_not_in_session(sealed):
    prov_path = sealed["dir"] / "provenance.json"
    provenance = json.loads(prov_path.read_bytes())
    provenance["validation_artifact_sha256s"] = ["f" * 64]
    prov_path.unlink()
    prov_path.write_bytes(hi.canonical_bytes(provenance))
    proc = run_verify(sealed)
    assert proc.returncode == 1
    assert verdict_of(proc)["failure_reason"] == "chain-digest-mismatch:validation"


def test_selected_capture_digest_absent_from_session(sealed):
    prov_path = sealed["dir"] / "provenance.json"
    provenance = json.loads(prov_path.read_bytes())
    provenance["selected_answer_capture_sha256"] = "e" * 64
    provenance["answer_capture_artifact_sha256s"] = ["e" * 64]
    prov_path.unlink()
    prov_path.write_bytes(hi.canonical_bytes(provenance))
    proc = run_verify(sealed)
    assert proc.returncode == 1
    assert verdict_of(proc)["failure_reason"] == "chain-digest-mismatch:capture"


def test_capture_file_replaced_breaks_digest_binding(sealed):
    cap = sealed["dir"] / "capture-000001.json"
    data = json.loads(cap.read_bytes())
    data["raw_content_byte_count"] = data["raw_content_byte_count"] + 1  # schema-invalid AND digest-differing
    cap.unlink()
    cap.write_bytes(hi.canonical_bytes(data))
    proc = run_verify(sealed)
    assert proc.returncode == 1
    assert verdict_of(proc)["verdict"] == "unbound"


def test_byte_count_tamper_in_provenance_fails_closed(sealed):
    prov_path = sealed["dir"] / "provenance.json"
    provenance = json.loads(prov_path.read_bytes())
    provenance["canonical_sheet_byte_count"] = provenance["canonical_sheet_byte_count"] + 1
    prov_path.unlink()
    prov_path.write_bytes(hi.canonical_bytes(provenance))
    proc = run_verify(sealed)
    assert proc.returncode == 1
    assert verdict_of(proc)["failure_reason"] == "sheet-byte-count-mismatch"


# ---------- attestation binding ----------

def test_attestation_object_corrupted(sealed):
    cap = sealed["dir"] / "capture-000002.json"
    data = json.loads(cap.read_bytes())
    import base64 as b64
    raw = b64.b64decode(data["raw_content_base64"])
    att = json.loads(raw)
    att["declaration"] = "corrupted declaration"
    # recompute digest/count so the capture itself stays schema-valid but the
    # provenance digest no longer matches — binding must fail somewhere closed
    new_raw = json.dumps(att, indent=2).encode()
    data["raw_content_base64"] = b64.b64encode(new_raw).decode()
    data["raw_content_sha256"] = hashlib.sha256(new_raw).hexdigest()
    data["raw_content_byte_count"] = len(new_raw)
    cap.unlink()
    cap.write_bytes(hi.canonical_bytes(data))
    proc = run_verify(sealed)
    assert proc.returncode == 1
    assert verdict_of(proc)["verdict"] == "unbound"


def test_attestation_capture_missing_from_session(sealed):
    prov_path = sealed["dir"] / "provenance.json"
    provenance = json.loads(prov_path.read_bytes())
    provenance["attestation_capture_artifact_sha256"] = "d" * 64
    prov_path.unlink()
    prov_path.write_bytes(hi.canonical_bytes(provenance))
    proc = run_verify(sealed)
    assert proc.returncode == 1
    assert verdict_of(proc)["failure_reason"] == "chain-digest-mismatch:attestation"


# ---------- contamination closure ----------

def test_symlinked_challenge_never_read_and_unbound(sealed):
    challenge = sealed["dir"] / "challenge.json"
    victim = sealed["tmp"] / "victim.json"
    victim.write_bytes(challenge.read_bytes())
    challenge.unlink()
    challenge.symlink_to(victim)
    before = victim.stat()
    proc = run_verify(sealed)
    assert proc.returncode == 1
    assert verdict_of(proc)["verdict"] == "unbound"
    after = victim.stat()
    assert (before.st_mtime_ns, before.st_ctime_ns) == (after.st_mtime_ns, after.st_ctime_ns)


def test_fifo_capture_never_opened_no_hang(sealed):
    cap = sealed["dir"] / "capture-000001.json"
    cap.unlink()
    os.mkfifo(cap)
    proc = cli("verify", "--sheet-file", sealed["sealed_sheet"], "--session-dir", sealed["dir"], timeout=10)
    assert proc.returncode == 1
    assert verdict_of(proc)["verdict"] == "unbound"


def test_symlinked_session_dir_unbound(sealed):
    link = sealed["tmp"] / "session-link"
    link.symlink_to(sealed["dir"], target_is_directory=True)
    proc = cli("verify", "--sheet-file", sealed["sealed_sheet"], "--session-dir", link)
    assert proc.returncode == 1
    assert verdict_of(proc)["failure_reason"] == "session-unreadable"


def test_missing_session_dir_unbound(sealed):
    proc = cli("verify", "--sheet-file", sealed["sealed_sheet"], "--session-dir", sealed["tmp"] / "absent")
    assert proc.returncode == 1
    assert verdict_of(proc)["failure_reason"] == "session-unreadable"


def test_sheet_file_symlink_is_operator_error_not_verdict(sealed):
    link = sealed["tmp"] / "sheet-link"
    link.symlink_to(sealed["sealed_sheet"])
    proc = cli("verify", "--sheet-file", link, "--session-dir", sealed["dir"])
    assert proc.returncode == 2
    out = json.loads(proc.stdout)
    assert out["status"] == "error"


def test_sheet_file_fifo_never_opened(sealed):
    fifo = sealed["tmp"] / "sheet-fifo"
    os.mkfifo(fifo)
    proc = cli("verify", "--sheet-file", fifo, "--session-dir", sealed["dir"], timeout=10)
    assert proc.returncode == 2


# ---------- stdout strictness / nonleak ----------

def test_stdout_never_contains_raw_sheet_or_base64_or_secret(sealed):
    sentinel = "PROVENANCE-VERIFIER-SENTINEL"
    env = dict(os.environ)
    env["GH_TOKEN"] = sentinel
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "verify", "--sheet-file", str(sealed["sealed_sheet"]),
         "--session-dir", str(sealed["dir"])],
        capture_output=True, env=env,
    )
    combined = proc.stdout + proc.stderr
    assert sentinel.encode() not in combined
    assert CANONICAL_SHEET_BYTES not in combined
    assert b"cm93MSI6ICJwYXNz" not in combined  # base64 of sheet fragment


def test_error_output_strict_json_exact_keys(sealed):
    proc = cli("verify", "--sheet-file", sealed["tmp"] / "nonexistent", "--session-dir", sealed["dir"])
    assert proc.returncode == 2
    out = json.loads(proc.stdout)
    assert set(out) == {"status", "reason"}
    assert out["status"] == "error"
    assert proc.stderr == b""


# ---------- --out write containment ----------

def test_out_write_once_private_mode_exact_bytes(sealed):
    out = sealed["tmp"] / "verdict.json"
    proc = cli("verify", "--sheet-file", sealed["sealed_sheet"], "--session-dir", sealed["dir"], "--out", out)
    assert proc.returncode == 0
    assert proc.stdout == b""
    assert stat.S_IMODE(out.stat().st_mode) == 0o600
    obj = json.loads(out.read_bytes())
    assert obj["verdict"] == "bound"
    assert out.read_bytes() == vsp.verdict_canonical_bytes(obj)


def test_out_identical_rewrite_idempotent(sealed):
    out = sealed["tmp"] / "verdict.json"
    assert cli("verify", "--sheet-file", sealed["sealed_sheet"], "--session-dir", sealed["dir"], "--out", out).returncode == 0
    before = out.stat()
    proc = cli("verify", "--sheet-file", sealed["sealed_sheet"], "--session-dir", sealed["dir"], "--out", out)
    assert proc.returncode == 0
    after = out.stat()
    assert (before.st_mtime_ns, before.st_ctime_ns) == (after.st_mtime_ns, after.st_ctime_ns)


def test_out_differing_conflict_fail_closed(sealed):
    out = sealed["tmp"] / "verdict.json"
    out.write_bytes(b"occupant")
    proc = cli("verify", "--sheet-file", sealed["sealed_sheet"], "--session-dir", sealed["dir"], "--out", out)
    assert proc.returncode == 2
    assert out.read_bytes() == b"occupant"


def test_out_symlink_refused_victim_untouched(sealed):
    victim = sealed["tmp"] / "victim"
    victim.write_bytes(b"victim bytes")
    out = sealed["tmp"] / "verdict.json"
    out.symlink_to(victim)
    before = victim.stat()
    proc = cli("verify", "--sheet-file", sealed["sealed_sheet"], "--session-dir", sealed["dir"], "--out", out)
    assert proc.returncode == 2
    after = victim.stat()
    assert victim.read_bytes() == b"victim bytes"
    assert (before.st_mtime_ns, before.st_ctime_ns) == (after.st_mtime_ns, after.st_ctime_ns)


def test_write_fault_no_partial_verdict_no_sibling_damage(sealed, monkeypatch):
    sibling = sealed["tmp"] / "sibling"
    sibling.write_bytes(b"sibling unchanged")

    def failing_link(src, dst):
        raise OSError("injected final-link failure")

    monkeypatch.setattr(vsp.ec.os, "link", failing_link)
    out = sealed["tmp"] / "verdict.json"
    import types
    args = types.SimpleNamespace(
        sheet_file=str(sealed["sealed_sheet"]), session_dir=str(sealed["dir"]),
        channel_evidence=False, out=str(out),
    )
    assert vsp.cmd_verify(args) == 2
    assert not out.exists()
    assert sibling.read_bytes() == b"sibling unchanged"


# ---------- library API ----------

def test_library_bound_and_unbound_pure(sealed):
    verdict = vsp.verify_sheet_provenance(
        sheet_bytes=sealed["sealed_sheet"].read_bytes(),
        session_dir=sealed["dir"],
    )
    assert verdict["verdict"] == "bound"
    verdict2 = vsp.verify_sheet_provenance(
        sheet_bytes=sealed["sealed_sheet"].read_bytes() + b" ",
        session_dir=sealed["dir"],
    )
    assert verdict2["verdict"] == "unbound"
    assert verdict2["failure_reason"] == "sheet-bytes-mismatch"


def test_provenance_identity_divergence_from_challenge_is_binding_inconsistency(sealed):
    prov_path = sealed["dir"] / "provenance.json"
    provenance = json.loads(prov_path.read_bytes())
    provenance["reviewer_pseudonym"] = "reviewer-two"
    prov_path.unlink()
    prov_path.write_bytes(hi.canonical_bytes(provenance))
    proc = run_verify(sealed)
    assert proc.returncode == 1
    assert verdict_of(proc)["failure_reason"] == "session-binding-inconsistency"


def test_capture_binding_inconsistency_foreign_nonce(sealed):
    cap = sealed["dir"] / "capture-000001.json"
    data = json.loads(cap.read_bytes())
    data["challenge_nonce"] = "0" * 32
    cap.unlink()
    cap.write_bytes(hi.canonical_bytes(data))
    proc = run_verify(sealed)
    assert proc.returncode == 1
    assert verdict_of(proc)["failure_reason"] == "session-binding-inconsistency"


def test_validation_failed_outcome_only_never_binds(sealed):
    # replace the validation artifact with an invalid-outcome one whose digest
    # no longer matches the provenance pin — unbound somewhere fail-closed
    val = sealed["dir"] / "validation-000001.json"
    data = json.loads(val.read_bytes())
    data["outcome"] = "invalid"
    data["problems"] = ["synthetic problem"]
    val.unlink()
    val.write_bytes(hi.canonical_bytes(data))
    proc = run_verify(sealed)
    assert proc.returncode == 1
    assert verdict_of(proc)["verdict"] == "unbound"


def test_verdict_byte_deterministic_across_runs(sealed):
    first = cli("verify", "--sheet-file", sealed["sealed_sheet"], "--session-dir", sealed["dir"]).stdout
    second = cli("verify", "--sheet-file", sealed["sealed_sheet"], "--session-dir", sealed["dir"]).stdout
    assert first == second


def test_unbound_verdict_carries_closure_but_not_invented_identity(sealed):
    mutated = sealed["tmp"] / "mut.json"
    mutated.write_bytes(CANONICAL_SHEET_BYTES + b"x")
    proc = run_verify(sealed, sheet_path=mutated)
    verdict = verdict_of(proc)
    assert verdict["verdict"] == "unbound"
    # closure digests still pin the session honestly for downstream evidence diffing
    assert verdict["session_dir_sha256_closure"]["provenance_artifact_sha256"] == hashlib.sha256(
        (sealed["dir"] / "provenance.json").read_bytes()).hexdigest()


# ---------- channel closure ----------

def test_channel_evidence_absent_is_not_failure(sealed):
    proc = cli("verify", "--sheet-file", sealed["sealed_sheet"], "--session-dir", sealed["dir"], "--channel-evidence")
    assert proc.returncode == 0
    verdict = verdict_of(proc)
    assert verdict["verdict"] == "bound"
    assert verdict["channel_closure"] is not None
    assert verdict["channel_closure"]["channel_evidence_sha256s"] == []
    assert verdict["channel_closure"]["channel_capture_link_sha256s"] == []


def test_channel_malformed_artifact_fails_closed(sealed):
    bad = sealed["dir"] / "channel-evidence-000001.json"
    bad.write_bytes(b'{"schema": "garbage"}')
    proc = cli("verify", "--sheet-file", sealed["sealed_sheet"], "--session-dir", sealed["dir"], "--channel-evidence")
    assert proc.returncode == 1
    assert verdict_of(proc)["failure_reason"] == "channel-link-invalid"


def test_channel_closure_requested_includes_link_digests_when_valid(sealed):
    # drive the real I3a offline machinery in a parallel session: ingest-file
    # records channel evidence, capture-evidence derives the I1 capture and
    # the link — real validator-passing artifacts, nothing handcrafted
    sd2 = sealed["tmp"] / "channel-session"
    sd2.mkdir()
    r = i1("init", "--session-dir", sd2, "--workflow", "t7c2", "--sheet-kind", "reviewer-verdicts",
           "--review-stage", "single-stage", "--reviewer-pseudonym", "reviewer-one",
           "--cohort-binding-sha256", binding_digest())
    assert r.returncode == 0, r.stderr
    sheet_input = sealed["sheet_path"]

    def i3a(*args):
        return subprocess.run([sys.executable, str(I3A_SCRIPT)] + [str(a) for a in args], capture_output=True)

    r = i3a("ingest-file", "--session-dir", sd2, "--purpose", "judgment-answer",
            "--channel", "manual-terminal", "--capture-method", "direct-entry",
            "--retrieval-method", "operator-file", "--content-file", sheet_input)
    assert r.returncode == 0, r.stdout.decode() + r.stderr.decode()
    r = i3a("capture-evidence", "--session-dir", sd2, "--evidence-index", "1")
    assert r.returncode == 0, r.stdout.decode() + r.stderr.decode()
    # continue the I1 flow to seal: the linked capture is capture index 1
    r = i1("materialize", "--session-dir", sd2, "--capture-index", "1", "--out", "draft-sheet.json")
    assert r.returncode == 0, r.stderr
    report = sealed["tmp"] / "report2.json"
    report.write_text(json.dumps({"outcome": "valid", "problems": []}))
    r = i1("record-validation", "--session-dir", sd2, "--sheet", "draft-sheet.json",
           "--validator-name", "test-validator", "--validator-report", report)
    assert r.returncode == 0, r.stderr
    r = i1("present", "--session-dir", sd2, "--sheet", "draft-sheet.json", "--out-attestation", "att-draft.json")
    assert r.returncode == 0, r.stderr
    r = i1("capture", "--session-dir", sd2, "--purpose", "attestation",
           "--channel", "manual-terminal", "--capture-method", "copy-paste-human",
           "--raw-file", sd2 / "att-draft.json")
    assert r.returncode == 0, r.stderr
    r = i1("seal", "--session-dir", sd2, "--sheet", "draft-sheet.json",
           "--answer-capture-index", "1", "--validation-index", "1", "--attestation-capture-index", "2")
    assert r.returncode == 0, r.stderr
    proc = cli("verify", "--sheet-file", sd2 / "sealed-sheet.json", "--session-dir", sd2, "--channel-evidence")
    assert proc.returncode == 0, proc.stdout.decode() + proc.stderr.decode()
    verdict = verdict_of(proc)
    assert verdict["verdict"] == "bound"
    closure = verdict["channel_closure"]
    assert closure is not None
    assert len(closure["channel_evidence_sha256s"]) == 1
    assert len(closure["channel_capture_link_sha256s"]) == 1
    assert len(closure["selected_capture_link_sha256s"]) == 1
    ev_bytes = (sd2 / "channel-evidence-000001.json").read_bytes()
    link_bytes = (sd2 / "channel-capture-link-000001.json").read_bytes()
    assert closure["channel_evidence_sha256s"] == [hashlib.sha256(ev_bytes).hexdigest()]
    assert closure["channel_capture_link_sha256s"] == [hashlib.sha256(link_bytes).hexdigest()]


def test_sibling_guard(tmp_path):
    sibling = tmp_path / "sibling-guard"
    sibling.write_bytes(b"sibling unchanged")
    assert sibling.read_bytes() == b"sibling unchanged"


# ---------- exact ordered chain closure (I1 terminal consistency parity) ----------

def _rewritten(provenance_path, mutate):
    prov = json.loads(provenance_path.read_text())
    mutate(prov)
    provenance_path.write_bytes((json.dumps(prov, indent=2, ensure_ascii=False) + "\n").encode())


@pytest.fixture()
def sealed_two(tmp_path):
    """Sealed session whose provenance answer/validation lists have two entries each."""
    sd = tmp_path / "session"
    sd.mkdir()
    r = i1("init", "--session-dir", sd, "--workflow", "t7c2", "--sheet-kind", "reviewer-verdicts",
           "--review-stage", "single-stage", "--reviewer-pseudonym", "reviewer-one",
           "--cohort-binding-sha256", binding_digest())
    assert r.returncode == 0, r.stderr
    sheet_input = make_sheet_file(tmp_path)
    for _ in range(2):
        r = i1("capture", "--session-dir", sd, "--purpose", "judgment-answer",
               "--channel", "manual-terminal", "--capture-method", "direct-entry", "--raw-file", sheet_input)
        assert r.returncode == 0, r.stderr
    r = i1("materialize", "--session-dir", sd, "--capture-index", "1", "--out", "draft-sheet.json")
    assert r.returncode == 0, r.stderr
    report = tmp_path / "report.json"
    report.write_text(json.dumps({"outcome": "valid", "problems": []}))
    for _ in range(2):
        r = i1("record-validation", "--session-dir", sd, "--sheet", "draft-sheet.json",
               "--validator-name", "test-validator", "--validator-report", report)
        assert r.returncode == 0, r.stderr
    r = i1("present", "--session-dir", sd, "--sheet", "draft-sheet.json", "--out-attestation", "att-draft.json")
    assert r.returncode == 0, r.stderr
    r = i1("capture", "--session-dir", sd, "--purpose", "attestation",
           "--channel", "manual-terminal", "--capture-method", "copy-paste-human",
           "--raw-file", sd / "att-draft.json")
    assert r.returncode == 0, r.stderr
    r = i1("seal", "--session-dir", sd, "--sheet", "draft-sheet.json",
           "--answer-capture-index", "1", "--validation-index", "1", "--attestation-capture-index", "3")
    assert r.returncode == 0, r.stderr
    prov = json.loads((sd / "provenance.json").read_text())
    assert len(prov["answer_capture_artifact_sha256s"]) == 2, prov
    assert len(prov["validation_artifact_sha256s"]) == 2, prov
    return {"dir": sd, "tmp": tmp_path, "sheet_path": sheet_input, "sealed_sheet": sd / "sealed-sheet.json"}


def test_control_exact_order_two_entry_session_binds(sealed_two):
    proc = run_verify(sealed_two)
    assert proc.returncode == 0, proc.stdout.decode() + proc.stderr.decode()
    assert verdict_of(proc)["verdict"] == "bound"


def test_reversed_answer_digest_list_unbound(sealed_two):
    prov_path = sealed_two["dir"] / "provenance.json"
    _rewritten(prov_path, lambda prov: prov["answer_capture_artifact_sha256s"].reverse())
    proc = run_verify(sealed_two)
    assert proc.returncode == 1
    assert verdict_of(proc)["failure_reason"] == "chain-digest-mismatch:capture"


def test_reversed_validation_digest_list_unbound(sealed_two):
    prov_path = sealed_two["dir"] / "provenance.json"
    _rewritten(prov_path, lambda prov: prov["validation_artifact_sha256s"].reverse())
    proc = run_verify(sealed_two)
    assert proc.returncode == 1
    assert verdict_of(proc)["failure_reason"] == "chain-digest-mismatch:validation"


def _copy_capture(sd, source_index, target_index):
    src = json.loads((sd / f"capture-{source_index:06d}.json").read_text())
    src["capture_index"] = target_index
    (sd / f"capture-{target_index:06d}.json").write_bytes(
        (json.dumps(src, indent=2, ensure_ascii=False) + "\n").encode()
    )


def test_extra_bound_judgment_answer_capture_unbound(sealed):
    _copy_capture(sealed["dir"], 1, 3)
    proc = run_verify(sealed)
    assert proc.returncode == 1
    assert verdict_of(proc)["failure_reason"] == "chain-digest-mismatch:capture"


def test_extra_bound_attestation_capture_unbound(sealed):
    _copy_capture(sealed["dir"], 2, 3)
    proc = run_verify(sealed)
    assert proc.returncode == 1
    assert verdict_of(proc)["failure_reason"] == "chain-digest-mismatch:attestation"


def test_extra_bound_validation_unbound(sealed):
    sd = sealed["dir"]
    src = json.loads((sd / "validation-000001.json").read_text())
    src["validation_index"] = 2
    (sd / "validation-000002.json").write_bytes((json.dumps(src, indent=2, ensure_ascii=False) + "\n").encode())
    proc = run_verify(sealed)
    assert proc.returncode == 1
    assert verdict_of(proc)["failure_reason"] == "chain-digest-mismatch:validation"


def test_control_unmutated_session_still_binds_after_closure_strengthening(sealed):
    proc = run_verify(sealed)
    assert proc.returncode == 0, proc.stdout.decode() + proc.stderr.decode()
    assert verdict_of(proc)["verdict"] == "bound"
