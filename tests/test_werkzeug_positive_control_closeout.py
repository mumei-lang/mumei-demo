"""Werkzeug positive-control closeout report machinery tests (W5).

Covers the deterministic closeout builder mirror, the committed-report
regeneration pin, and the opt-in strict provenance binding integration:
verify-first, unbound nonzero with no report written, byte identity, and
report-field honesty. Default mode never performs a provenance check.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import werkzeug_positive_control_adjudication as adj  # noqa: E402
import verify_scored_sheet_provenance as vsp  # noqa: E402
from build_werkzeug_positive_control_closeout_report import build_closeout  # noqa: E402

EVIDENCE = ROOT / "proofs/oss_positive_control_werkzeug_multipart_limit"
PACKET_DIR = ROOT / "proofs/werkzeug_positive_control_adjudication"
CLOSEOUT_DOC = ROOT / "docs/analysis/2026-12-13-werkzeug-positive-control-closeout.md"
CLOSEOUT_SCRIPT = ROOT / "scripts/build_werkzeug_positive_control_closeout_report.py"
I1_SCRIPT = ROOT / "scripts/human_intake.py"

BOUNDARY = vsp.VERDICT_BOUNDARY


def write_json(path: Path, obj) -> Path:
    path.write_bytes(adj.canonical_bytes(obj))
    return path


def closeout_cli(*args) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(CLOSEOUT_SCRIPT)] + [str(a) for a in args],
        capture_output=True,
        text=True,
    )


def i1(*args) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(I1_SCRIPT)] + [str(a) for a in args], capture_output=True)


def seal_session(tmp_path: Path, sheet_bytes: bytes, tag="session") -> Path:
    """Fully sealed I1 session whose terminal sheet bytes are exactly `sheet_bytes`,
    driven through the real I1 CLI (mirrors the t7c2 strict-binding helper)."""
    sd = tmp_path / tag
    sd.mkdir()
    binding = hashlib.sha256(b"cohort-binding").hexdigest()
    r = i1("init", "--session-dir", sd, "--workflow", "werkzeug-positive-control",
           "--sheet-kind", "positive-control-adjudication", "--review-stage", "single-stage",
           "--reviewer-pseudonym", "reviewer-one", "--cohort-binding-sha256", binding)
    assert r.returncode == 0, r.stderr
    sheet_input = tmp_path / f"{tag}-input.json"
    sheet_input.write_bytes(sheet_bytes)
    r = i1("capture", "--session-dir", sd, "--purpose", "judgment-answer",
           "--channel", "manual-terminal", "--capture-method", "direct-entry", "--raw-file", sheet_input)
    assert r.returncode == 0, r.stderr
    r = i1("materialize", "--session-dir", sd, "--capture-index", "1", "--out", "draft-sheet.json")
    assert r.returncode == 0, r.stderr
    report = tmp_path / f"{tag}-report.json"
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
    return sd


@pytest.fixture()
def valid_sheet(tmp_path):
    sheet = write_json(tmp_path / "sheet.json", adj.build_empty_template(EVIDENCE))
    return sheet


# ---------- committed report mirror ----------

def test_closeout_committed_doc_matches_regeneration():
    text = build_closeout(ROOT, EVIDENCE, PACKET_DIR, None)
    assert CLOSEOUT_DOC.read_bytes() == text.encode("utf-8")


def test_closeout_states_pinned():
    text = build_closeout(ROOT, EVIDENCE, PACKET_DIR, None)
    assert "`inconclusive_environment_or_extraction`" in text
    assert "`pending_independent_human`" in text
    assert "final machine-surface state" in text
    assert "no adjudication outcome" in text


def test_closeout_digest_pins_match_files():
    text = build_closeout(ROOT, EVIDENCE, PACKET_DIR, None)
    pinned = 0
    for line in text.splitlines():
        if line.startswith("| `") and " | `" in line:
            parts = [part.strip() for part in line.split("|")]
            if len(parts) >= 5 and parts[1].startswith("`") and parts[3].startswith("`"):
                rel = parts[1].strip("`")
                size = int(parts[2])
                digest = parts[3].strip("`")
                path = ROOT / rel
                assert path.is_file(), rel
                raw = path.read_bytes()
                assert len(raw) == size, rel
                assert adj.sha256_bytes(raw) == digest, rel
                pinned += 1
    assert pinned == 11  # 9 evidence inputs + packet + template


def test_closeout_scope_counts():
    text = build_closeout(ROOT, EVIDENCE, PACKET_DIR, None)
    assert "| 28 |" in text
    assert "| 4 (vulnerable 2, patched 2) |" in text
    assert "| 24 |" in text
    assert "| 0 |" in text


def test_closeout_non_establishment_boundaries():
    text = build_closeout(ROOT, EVIDENCE, PACKET_DIR, None)
    for phrase in (
        "confirmed detection or confirmed miss",
        "defect truth",
        "exploitability",
        "production acceptance",
        "complete noise surface",
        "never modified",
    ):
        assert phrase in text


def test_closeout_references_amendment_and_preregistration():
    text = build_closeout(ROOT, EVIDENCE, PACKET_DIR, None)
    assert "2026-12-13-werkzeug-positive-control-adjudication-amendment.md" in text
    assert "2026-12-12-werkzeug-positive-control-preregistration.md" in text
    assert "2026-12-12-werkzeug-positive-control-execution.md" in text


def test_closeout_werkzeug_specific_endpoint_language_exact():
    text = build_closeout(ROOT, EVIDENCE, PACKET_DIR, None)
    # werkzeug-specific: unverifiable per-function statuses + 12 unsupported rows,
    # never the starlette-specific requests.py language
    assert "`unverifiable`" in text
    assert "12" in text
    assert "requests.py" not in text
    assert "starlette" not in text.lower().replace("starlette-positive-control-adjudication-amendment", "")


def test_closeout_check_cli_passes():
    result = closeout_cli("--check")
    assert result.returncode == 0, result.stderr + result.stdout


def test_closeout_invalid_adjudication_not_scored(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text('{"schema": "nonsense"}')
    text = build_closeout(ROOT, EVIDENCE, PACKET_DIR, bad)
    assert "`pending_independent_human`" in text
    assert "not scored" in text


def test_closeout_valid_empty_sheet_stays_pending(valid_sheet):
    text = build_closeout(ROOT, EVIDENCE, PACKET_DIR, valid_sheet)
    assert "`pending_independent_human`" in text


def test_closeout_does_not_modify_evidence():
    before = {path: adj.sha256_file(path) for path in EVIDENCE.rglob("*") if path.is_file()}
    build_closeout(ROOT, EVIDENCE, PACKET_DIR, None)
    after = {path: adj.sha256_file(path) for path in EVIDENCE.rglob("*") if path.is_file()}
    assert before == after


# ---------- default mode: provenance binding honesty ----------

def test_default_mode_states_no_provenance_check():
    text = build_closeout(ROOT, EVIDENCE, PACKET_DIR, None, None, False)
    assert "no provenance binding check was" in text.lower() or "no provenance binding check was" in text
    assert "`not_established` in this mode" in text
    assert "verdict artifact sha256" not in text


def test_default_mode_cli_has_no_strict_section(tmp_path):
    out = tmp_path / "report.md"
    result = closeout_cli("--output", out)
    assert result.returncode == 0, result.stderr
    text = out.read_text()
    assert "## 3. Provenance binding state" in text
    assert "Strict provenance binding (opt-in)" not in text


# ---------- strict mode: bound ----------

def test_strict_bound_valid_sheet(tmp_path, valid_sheet):
    session = seal_session(tmp_path, valid_sheet.read_bytes())
    out = tmp_path / "report.md"
    result = closeout_cli("--adjudication", valid_sheet, "--sheet-provenance", session, "--output", out)
    assert result.returncode == 0, result.stderr
    text = out.read_text()
    assert "Strict provenance binding (opt-in)" in text
    assert "| binding mode | `strict` |" in text
    assert "| verdict | `bound` |" in text
    assert BOUNDARY in text
    # digest matches independent verifier computation over same bytes/session
    verdict = vsp.verify_sheet_provenance(sheet_bytes=valid_sheet.read_bytes(), session_dir=session)
    assert verdict["verdict"] == "bound"
    expected = hashlib.sha256(vsp.verdict_canonical_bytes(verdict)).hexdigest()
    assert f"| verdict artifact sha256 | `{expected}` |" in text


def test_strict_mode_never_promotes_boundary_language(tmp_path, valid_sheet):
    session = seal_session(tmp_path, valid_sheet.read_bytes())
    out = tmp_path / "report.md"
    result = closeout_cli("--adjudication", valid_sheet, "--sheet-provenance", session, "--output", out)
    assert result.returncode == 0, result.stderr
    text = out.read_text()
    assert "never proof of humanity" in text
    assert "auto_provisional" in text  # named exactly as a non-promotion
    assert "channel attribution and process evidence only" in text


# ---------- strict mode: unbound fail-closed, verify-first no report ----------

def test_strict_unbound_no_session_writes_no_report(tmp_path, valid_sheet):
    out = tmp_path / "report.md"
    result = closeout_cli("--adjudication", valid_sheet, "--sheet-provenance", tmp_path / "nonexistent", "--output", out)
    assert result.returncode != 0
    assert not out.exists(), "verify-first: unbound writes no report at all"


def test_strict_sheet_bytes_mismatch_unbound(tmp_path, valid_sheet):
    sheet_bytes = valid_sheet.read_bytes()
    session = seal_session(tmp_path, sheet_bytes)
    # mutate one byte of the sheet after sealing — any one-byte difference is unbound
    mutated = bytearray(sheet_bytes)
    idx = mutated.index(ord("0")) if ord("0") in mutated else 10
    mutated[idx] = ord("1") if mutated[idx] != ord("1") else ord("2")
    bad_sheet = tmp_path / "mutated.json"
    bad_sheet.write_bytes(bytes(mutated))
    assert bad_sheet.read_bytes() != sheet_bytes, "mutation nonvacuity: bytes must differ"
    out = tmp_path / "report.md"
    result = closeout_cli("--adjudication", bad_sheet, "--sheet-provenance", session, "--output", out)
    assert result.returncode != 0
    assert not out.exists()


def test_strict_sheet_byte_count_mismatch_unbound(tmp_path, valid_sheet):
    sheet_bytes = valid_sheet.read_bytes()
    session = seal_session(tmp_path, sheet_bytes)
    longer = tmp_path / "longer.json"
    longer.write_bytes(sheet_bytes + b" ")
    out = tmp_path / "report.md"
    result = closeout_cli("--adjudication", longer, "--sheet-provenance", session, "--output", out)
    assert result.returncode != 0
    assert not out.exists()


def test_strict_session_missing_attestation_unbound(tmp_path, valid_sheet):
    session = seal_session(tmp_path, valid_sheet.read_bytes())
    prov = json.loads((session / "provenance.json").read_text())
    prov["attestation_capture_artifact_sha256"] = None
    (session / "provenance.json").write_text(json.dumps(prov))
    out = tmp_path / "report.md"
    result = closeout_cli("--adjudication", valid_sheet, "--sheet-provenance", session, "--output", out)
    assert result.returncode != 0
    assert not out.exists()


def test_strict_session_malformed_provenance_unbound(tmp_path, valid_sheet):
    session = seal_session(tmp_path, valid_sheet.read_bytes())
    (session / "provenance.json").write_text('{"schema": "nonsense"}')
    out = tmp_path / "report.md"
    result = closeout_cli("--adjudication", valid_sheet, "--sheet-provenance", session, "--output", out)
    assert result.returncode != 0
    assert not out.exists()


def test_strict_provenance_requires_adjudication(tmp_path):
    out = tmp_path / "report.md"
    result = closeout_cli("--sheet-provenance", tmp_path, "--output", out)
    assert result.returncode != 0
    assert "requires --adjudication" in result.stderr
    assert not out.exists()


def test_strict_verify_first_preserves_existing_report_bytes(tmp_path, valid_sheet):
    """Verify-first: an unbound strict invocation must not touch even a pre-existing output."""
    out = tmp_path / "report.md"
    preexisting = b"pre-existing committed report bytes"
    out.write_bytes(preexisting)
    result = closeout_cli("--adjudication", valid_sheet, "--sheet-provenance", tmp_path / "nonexistent", "--output", out)
    assert result.returncode != 0
    assert out.read_bytes() == preexisting


def test_strict_write_once_or_identical_output(tmp_path, valid_sheet):
    session = seal_session(tmp_path, valid_sheet.read_bytes())
    out = tmp_path / "report.md"
    first = closeout_cli("--adjudication", valid_sheet, "--sheet-provenance", session, "--output", out)
    assert first.returncode == 0, first.stderr
    committed = out.read_bytes()
    # identical regeneration tolerated
    second = closeout_cli("--adjudication", valid_sheet, "--sheet-provenance", session, "--output", out)
    assert second.returncode == 0, second.stderr
    assert out.read_bytes() == committed
    # differing pre-existing bytes rejected without overwrite
    out.write_bytes(b"differing bytes")
    third = closeout_cli("--adjudication", valid_sheet, "--sheet-provenance", session, "--output", out)
    assert third.returncode != 0
    assert out.read_bytes() == b"differing bytes"


def test_strict_output_symlink_refused_victim_untouched(tmp_path, valid_sheet):
    session = seal_session(tmp_path, valid_sheet.read_bytes())
    victim = tmp_path / "victim.md"
    victim.write_bytes(b"victim bytes")
    link = tmp_path / "link.md"
    link.symlink_to(victim)
    result = closeout_cli("--adjudication", valid_sheet, "--sheet-provenance", session, "--output", link)
    assert result.returncode != 0
    assert victim.read_bytes() == b"victim bytes"


def test_strict_binding_is_byte_identity_not_reencoding(tmp_path, valid_sheet):
    """A semantically identical but byte-different sheet (re-encoded) must be unbound:
    byte identity is exact, never canonical object re-encoding."""
    sheet_bytes = valid_sheet.read_bytes()
    session = seal_session(tmp_path, sheet_bytes)
    doc = json.loads(sheet_bytes)
    reencoded = tmp_path / "reencoded.json"
    reencoded.write_text(json.dumps(doc, indent=4))  # same object, different bytes
    assert reencoded.read_bytes() != sheet_bytes
    if reencoded.read_bytes() != sheet_bytes:
        out = tmp_path / "report.md"
        result = closeout_cli("--adjudication", reencoded, "--sheet-provenance", session, "--output", out)
        assert result.returncode != 0
        assert not out.exists()


def test_strict_mode_report_differs_only_in_binding_section(tmp_path, valid_sheet):
    """Nonvacuity: strict mode actually changes the report content vs default —
    the strict section must be present in strict and absent in default."""
    session = seal_session(tmp_path, valid_sheet.read_bytes())
    strict_text = build_closeout(ROOT, EVIDENCE, PACKET_DIR, valid_sheet,
                                 vsp.verify_sheet_provenance(sheet_bytes=valid_sheet.read_bytes(), session_dir=session), True)
    default_text = build_closeout(ROOT, EVIDENCE, PACKET_DIR, valid_sheet)
    assert strict_text != default_text, "strict mode must produce observably different honest report"
    assert "Strict provenance binding (opt-in)" in strict_text
    assert "Strict provenance binding (opt-in)" not in default_text
    # shared endpoints/machinery/pins sections unchanged
    assert "## 1. Endpoints" in strict_text and "## 1. Endpoints" in default_text
    assert strict_text.split("## 1. Endpoints")[1].split("## 2.")[0] == default_text.split("## 1. Endpoints")[1].split("## 2.")[0]


def test_strict_unbound_error_message_exact(tmp_path, valid_sheet):
    out = tmp_path / "report.md"
    result = closeout_cli("--adjudication", valid_sheet, "--sheet-provenance", tmp_path / "nope", "--output", out)
    assert "strict provenance binding unbound" in result.stderr


# ---------- mutation control: closure is load-bearing ----------

def test_mutation_control_strict_closure_load_bearing(tmp_path, valid_sheet, monkeypatch):
    """Mutating the verifier to always return bound must convert an unbound case
    into a written report — proving the strict gate is load-bearing, not decorative."""
    import build_werkzeug_positive_control_closeout_report as closeout_mod

    sheet_bytes = valid_sheet.read_bytes()
    session = seal_session(tmp_path, sheet_bytes + b"delta")  # sealed for OTHER bytes
    out = tmp_path / "report.md"
    baseline = closeout_cli("--adjudication", valid_sheet, "--sheet-provenance", session, "--output", out)
    assert baseline.returncode != 0 and not out.exists(), "baseline must be unbound"

    real_verify = closeout_mod.verify_strict_provenance

    def fake_verify(path, session_dir):
        verdict = real_verify(path, session_dir)
        verdict["verdict"] = "bound"  # mutation: forge the verdict
        return verdict

    monkeypatch.setattr(closeout_mod, "verify_strict_provenance", fake_verify)
    rc = closeout_mod.main(["--adjudication", str(valid_sheet), "--sheet-provenance", str(session), "--output", str(out)])
    assert rc == 0, "mutation must convert outcome — gate is load-bearing"
    assert out.exists()


# ---------- strict byte identity: read-once closure, sheet digest pin ----------

import shutil  # noqa: E402

import build_werkzeug_positive_control_closeout_report as closeout_mod  # noqa: E402


def copy_evidence(tmp_path: Path) -> tuple[Path, Path]:
    ev = tmp_path / "evidence"
    pk = tmp_path / "packet"
    shutil.copytree(EVIDENCE, ev)
    shutil.copytree(PACKET_DIR, pk)
    return ev, pk


def sheet_pin_digest(text: str) -> str | None:
    for line in text.splitlines():
        if line.startswith("| `supplied adjudication sheet"):
            parts = [part.strip() for part in line.split("|")]
            return parts[3].strip("`")
    return None


def test_strict_report_pins_sheet_sha256_and_byte_count(tmp_path, valid_sheet):
    sheet_bytes = valid_sheet.read_bytes()
    session = seal_session(tmp_path, sheet_bytes)
    out = tmp_path / "report.md"
    result = closeout_cli("--adjudication", valid_sheet, "--sheet-provenance", session, "--output", out)
    assert result.returncode == 0, result.stderr
    text = out.read_text()
    digest = adj.sha256_bytes(sheet_bytes)
    assert sheet_pin_digest(text) == digest
    assert f"| `supplied adjudication sheet ({valid_sheet})` | {len(sheet_bytes)} | `{digest}` |" in text


def test_default_mode_also_pins_sheet_digest(tmp_path, valid_sheet):
    sheet_bytes = valid_sheet.read_bytes()
    out = tmp_path / "report.md"
    result = closeout_cli("--adjudication", valid_sheet, "--output", out)
    assert result.returncode == 0, result.stderr
    text = out.read_text()
    assert sheet_pin_digest(text) == adj.sha256_bytes(sheet_bytes)



def decide_first_row(doc: dict) -> dict:
    """Test-only partial sheet: exactly one decided row with valid adjudicator metadata."""
    row = doc["rows"][0]
    row["decision"] = "false_positive"
    row["rationale"] = "test-only rationale referencing pinned source lines"
    row["source_lines"] = [1]
    doc["adjudicator"] = "reviewer-test-pseudonym-1"
    doc["adjudicated_at_utc"] = "2026-12-12T00:00:00Z"
    doc["independence_declarations"] = {
        "not_machine_output_producer": True,
        "not_target_selector": True,
        "not_audit_implementation_author": True,
    }
    doc["conflict_of_interest"] = None
    return doc

def test_partial_sheet_digest_appears_in_report(tmp_path, valid_sheet):
    """The reviewer probe case: a valid partial sheet's digest must reach the report."""
    doc = decide_first_row(adj.strict_loads(valid_sheet.read_bytes()))
    partial = write_json(tmp_path / "partial.json", doc)
    out = tmp_path / "report.md"
    result = closeout_cli("--adjudication", partial, "--output", out)
    assert result.returncode == 0, result.stderr
    text = out.read_text()
    assert sheet_pin_digest(text) == adj.sha256_bytes(partial.read_bytes())


def test_strict_toctou_replacement_after_verification_cannot_leak(tmp_path, valid_sheet, monkeypatch):
    """Read-once closure: even if the sheet path is replaced after verification
    begins, validation/scoring/pinning consume exactly the verified bytes."""
    sheet_bytes = valid_sheet.read_bytes()  # valid empty template -> pending state
    session = seal_session(tmp_path, sheet_bytes)
    garbage = tmp_path / "garbage-bytes-sentinel"
    replacement = b'{"schema": "sentinel-replacement-not-even-parseable",'
    real_verify = vsp.verify_sheet_provenance
    captured = {}

    def swapping_verify(*, sheet_bytes: bytes, session_dir, channel_evidence=False, now=None):
        captured["verified_bytes"] = sheet_bytes
        # attacker/accident: swap the path content mid-verification
        valid_sheet.write_bytes(replacement)
        garbage.write_bytes(b"mutation happened")
        return real_verify(sheet_bytes=sheet_bytes, session_dir=session_dir)

    monkeypatch.setattr(closeout_mod.sheet_provenance, "verify_sheet_provenance", swapping_verify)
    out = tmp_path / "report.md"
    rc = closeout_mod.main(
        [
            "--adjudication",
            str(valid_sheet),
            "--sheet-provenance",
            str(session),
            "--output",
            str(out),
        ]
    )
    assert rc == 0
    text = out.read_text()
    # the verified (original) bytes — not the replacement — drive scoring and pinning
    assert captured["verified_bytes"] == sheet_bytes
    assert sheet_pin_digest(text) == adj.sha256_bytes(sheet_bytes)
    assert "carries no non-pending decisions" in text  # original empty-template scoring
    assert "is invalid and is not scored" not in text  # replacement bytes never reached validation
    assert adj.sha256_bytes(replacement) not in text


def test_read_once_bytes_not_path_content_drive_scoring(tmp_path, valid_sheet):
    """Load-bearing pin of the read-once closure: when the read-once bytes and
    the current path content diverge, scoring/pinning follow the read-once
    bytes — a re-reading implementation cannot produce this result."""
    sheet_bytes = valid_sheet.read_bytes()
    # path now carries byte-different content after the conceptual read
    write_json(valid_sheet, decide_first_row(adj.strict_loads(sheet_bytes)))
    assert valid_sheet.read_bytes() != sheet_bytes, "nonvacuity: path bytes must diverge"
    text = build_closeout(ROOT, EVIDENCE, PACKET_DIR, valid_sheet, adjudication_bytes=sheet_bytes)
    # scoring used the read-once empty-template bytes: still pending
    assert "carries no non-pending decisions" in text
    assert sheet_pin_digest(text) == adj.sha256_bytes(sheet_bytes)
    assert adj.sha256_bytes(valid_sheet.read_bytes()) not in text


# ---------- pinned evidence read containment ----------

def test_closeout_symlinked_triage_controlled_no_report(tmp_path):
    ev, pk = copy_evidence(tmp_path)
    victim = tmp_path / "victim.json"
    victim.write_bytes((EVIDENCE / "triage_verdicts.json").read_bytes().replace(b"inconclusive_environment_or_extraction", b"missed_no_machine_candidate"))
    (ev / "triage_verdicts.json").unlink()
    (ev / "triage_verdicts.json").symlink_to(victim)
    out = tmp_path / "report.md"
    result = closeout_cli("--evidence-root", ev, "--packet-dir", pk, "--output", out)
    assert result.returncode != 0
    assert not out.exists(), "zero-read closure: no report written"
    assert "Traceback" not in result.stderr
    assert "missed_no_machine_candidate" not in result.stdout


def test_closeout_symlinked_audit_controlled_no_report(tmp_path):
    ev, pk = copy_evidence(tmp_path)
    victim = tmp_path / "victim-audit.json"
    victim.write_bytes((ev / "werkzeug_multipart_vulnerable.audit.json").read_bytes())
    (ev / "werkzeug_multipart_vulnerable.audit.json").unlink()
    (ev / "werkzeug_multipart_vulnerable.audit.json").symlink_to(victim)
    out = tmp_path / "report.md"
    result = closeout_cli("--evidence-root", ev, "--packet-dir", pk, "--output", out)
    assert result.returncode != 0
    assert not out.exists()
    assert "Traceback" not in result.stderr


def test_closeout_symlinked_target_manifest_controlled_no_report(tmp_path):
    ev, pk = copy_evidence(tmp_path)
    victim = tmp_path / "victim-manifest.json"
    victim.write_bytes((ev / "target_manifest.json").read_bytes())
    (ev / "target_manifest.json").unlink()
    (ev / "target_manifest.json").symlink_to(victim)
    out = tmp_path / "report.md"
    result = closeout_cli("--evidence-root", ev, "--packet-dir", pk, "--output", out)
    assert result.returncode != 0
    assert not out.exists()
    assert "Traceback" not in result.stderr


def test_closeout_broken_symlink_triage_controlled(tmp_path):
    ev, pk = copy_evidence(tmp_path)
    (ev / "triage_verdicts.json").unlink()
    (ev / "triage_verdicts.json").symlink_to(tmp_path / "nonexistent-victim")
    out = tmp_path / "report.md"
    result = closeout_cli("--evidence-root", ev, "--packet-dir", pk, "--output", out)
    assert result.returncode != 0
    assert not out.exists()
    assert "Traceback" not in result.stderr


def test_closeout_nonregular_triage_controlled(tmp_path):
    ev, pk = copy_evidence(tmp_path)
    (ev / "triage_verdicts.json").unlink()
    (ev / "triage_verdicts.json").mkdir()
    out = tmp_path / "report.md"
    result = closeout_cli("--evidence-root", ev, "--packet-dir", pk, "--output", out)
    assert result.returncode != 0
    assert not out.exists()
    assert "Traceback" not in result.stderr


def test_closeout_symlinked_packet_controlled_no_report(tmp_path):
    ev, pk = copy_evidence(tmp_path)
    victim = tmp_path / "victim-packet.json"
    victim.write_bytes((pk / "adjudication-packet.v0.json").read_bytes())
    (pk / "adjudication-packet.v0.json").unlink()
    (pk / "adjudication-packet.v0.json").symlink_to(victim)
    out = tmp_path / "report.md"
    result = closeout_cli("--evidence-root", ev, "--packet-dir", pk, "--output", out)
    assert result.returncode != 0
    assert not out.exists()
    assert "Traceback" not in result.stderr


def test_closeout_symlinked_input_source_controlled_no_report(tmp_path):
    ev, pk = copy_evidence(tmp_path)
    victim = tmp_path / "victim.py"
    victim.write_text("def victim():\n    return 1\n")
    target = ev / "inputs/vulnerable/werkzeug/sansio/multipart.py"
    target.unlink()
    target.symlink_to(victim)
    out = tmp_path / "report.md"
    result = closeout_cli("--evidence-root", ev, "--packet-dir", pk, "--output", out)
    assert result.returncode != 0
    assert not out.exists()
    assert "Traceback" not in result.stderr


def test_closeout_malformed_pinned_triage_controlled_no_traceback(tmp_path):
    ev, pk = copy_evidence(tmp_path)
    (ev / "triage_verdicts.json").write_bytes(b'{"a": 1, "a": 2}')
    out = tmp_path / "report.md"
    result = closeout_cli("--evidence-root", ev, "--packet-dir", pk, "--output", out)
    assert result.returncode != 0
    assert not out.exists()
    assert "Traceback" not in result.stderr


def test_closeout_nonfinite_pinned_triage_controlled(tmp_path):
    ev, pk = copy_evidence(tmp_path)
    raw = (EVIDENCE / "triage_verdicts.json").read_bytes()
    (ev / "triage_verdicts.json").write_bytes(raw.replace(b"[", b"[NaN,", 1) if b"NaN" not in raw else b"NaN")
    out = tmp_path / "report.md"
    result = closeout_cli("--evidence-root", ev, "--packet-dir", pk, "--output", out)
    assert result.returncode != 0
    assert not out.exists()
    assert "Traceback" not in result.stderr


def test_validator_symlinked_evidence_controlled_invalid(tmp_path, valid_sheet):
    ev, _pk = copy_evidence(tmp_path)
    victim = tmp_path / "victim.json"
    victim.write_bytes((ev / "triage_verdicts.json").read_bytes())
    (ev / "triage_verdicts.json").unlink()
    (ev / "triage_verdicts.json").symlink_to(victim)
    validator = ROOT / "scripts/validate_werkzeug_positive_control_adjudication.py"
    result = subprocess.run(
        [sys.executable, str(validator), str(valid_sheet), "--evidence-root", str(ev)],
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "Traceback" not in result.stderr
    report = json.loads(result.stdout)
    assert report["outcome"] == "invalid"
    assert any("pinned evidence" in p or "containment" in p for p in report["problems"])


def test_default_mode_symlinked_sheet_invalid_not_scored_regression(tmp_path, valid_sheet):
    """Default-mode regression pin: a symlinked sheet is a controlled invalid
    input (report still written, sheet not scored), never a fatal error."""
    ev, pk = copy_evidence(tmp_path)
    linked = tmp_path / "linked-sheet.json"
    linked.symlink_to(valid_sheet)
    text = build_closeout(ROOT, ev, pk, linked)
    assert "not scored" in text
    assert "`pending_independent_human`" in text


def test_strict_symlinked_sheet_rejected_no_report(tmp_path, valid_sheet):
    session = seal_session(tmp_path, valid_sheet.read_bytes())
    linked = tmp_path / "linked-sheet.json"
    linked.symlink_to(valid_sheet)
    out = tmp_path / "report.md"
    result = closeout_cli("--adjudication", linked, "--sheet-provenance", session, "--output", out)
    assert result.returncode != 0
    assert not out.exists()
