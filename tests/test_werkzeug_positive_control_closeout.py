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


# ---------- wrong-shape pinned evidence fail-closed closure (B1) ----------

import shutil  # noqa: E402


def evidence_copy(tmp_path: Path, tag: str = "ev") -> Path:
    ev = tmp_path / tag
    shutil.copytree(EVIDENCE, ev)
    return ev


@pytest.mark.parametrize("content,label", [
    (b"null", "null"),
    (b"[]", "list"),
    (b"{}", "empty-object"),
    (b'"string"', "string"),
    (b"42", "number"),
])
def test_closeout_wrong_shape_target_manifest_controlled(tmp_path, content, label):
    """Wrong-shape valid-JSON target manifests are controlled validation failures:
    nonzero exit, no report, no traceback — never vacuous success."""
    ev = evidence_copy(tmp_path, f"ev-{label}")
    (ev / "target_manifest.json").write_bytes(content)
    out = tmp_path / f"report-{label}.md"
    result = closeout_cli("--evidence-root", ev, "--out", out)
    assert result.returncode != 0, label
    assert not out.exists(), label
    assert "Traceback" not in result.stderr, label


@pytest.mark.parametrize("content,label", [(b"null", "null"), (b"[]", "list")])
def test_closeout_wrong_shape_audit_controlled(tmp_path, content, label):
    ev = evidence_copy(tmp_path, f"ev-audit-{label}")
    (ev / "werkzeug_multipart_vulnerable.audit.json").write_bytes(content)
    out = tmp_path / f"report-audit-{label}.md"
    result = closeout_cli("--evidence-root", ev, "--out", out)
    assert result.returncode != 0, label
    assert not out.exists(), label
    assert "Traceback" not in result.stderr, label


@pytest.mark.parametrize("content,label", [(b"null", "null"), (b"[]", "list"), (b"{}", "empty-object")])
def test_closeout_wrong_shape_triage_controlled(tmp_path, content, label):
    ev = evidence_copy(tmp_path, f"ev-triage-{label}")
    (ev / "triage_verdicts.json").write_bytes(content)
    out = tmp_path / f"report-triage-{label}.md"
    result = closeout_cli("--evidence-root", ev, "--out", out)
    assert result.returncode != 0, label
    assert not out.exists(), label
    assert "Traceback" not in result.stderr, label


def test_closeout_empty_manifest_vacuity_decisive_control(tmp_path):
    """Decisive nonvacuity control: a one-byte mutation of a pinned input is
    rejected both with a valid manifest AND with an empty-object manifest —
    the empty object must never silently remove every pin obligation."""
    victim_rel = "inputs/vulnerable/werkzeug/sansio/multipart.py"

    def mutate_and_run(ev: Path, tag: str) -> tuple[int, bool]:
        victim = ev / victim_rel
        data = victim.read_bytes()
        victim.write_bytes(bytes([data[0] ^ 1]) + data[1:])
        out = tmp_path / f"report-{tag}.md"
        result = closeout_cli("--evidence-root", ev, "--out", out)
        return result.returncode, out.exists()

    ev_valid = evidence_copy(tmp_path, "ev-valid")
    rc_valid, written_valid = mutate_and_run(ev_valid, "valid")
    assert rc_valid != 0 and not written_valid

    ev_empty = evidence_copy(tmp_path, "ev-empty")
    (ev_empty / "target_manifest.json").write_bytes(b"{}")
    rc_empty, written_empty = mutate_and_run(ev_empty, "empty")
    assert rc_empty != 0 and not written_empty  # vacuous success forbidden


def test_shape_helpers_accept_committed_evidence():
    """Nonvacuity regression: the shape validators accept the real pinned evidence
    for both targets with zero problems."""
    import positive_control_adjudication_common as common

    for root_rel, audit_names in (
        ("proofs/oss_positive_control_werkzeug_multipart_limit",
         ["werkzeug_multipart_vulnerable.audit.json", "werkzeug_multipart_patched.audit.json"]),
        ("proofs/oss_positive_control_starlette_form_limit",
         ["starlette_form_vulnerable.audit.json", "starlette_form_patched.audit.json"]),
    ):
        root = ROOT / root_rel
        manifest = adj.strict_loads((root / "target_manifest.json").read_bytes())
        assert common.target_manifest_shape_problems(manifest) == [], root_rel
        triage = adj.strict_loads((root / "triage_verdicts.json").read_bytes())
        assert common.triage_shape_problems(triage) == [], root_rel
        for name in audit_names:
            audit = adj.strict_loads((root / name).read_bytes())
            assert common.audit_shape_problems(audit, name) == [], name


def test_shape_helpers_reject_nested_member_defects():
    """Shape validation is load-bearing below the top level: member type
    confusions are controlled problems, not consumed blindly."""
    import positive_control_adjudication_common as common

    manifest = adj.strict_loads((EVIDENCE / "target_manifest.json").read_bytes())
    broken = json.loads(json.dumps(manifest))
    broken["targets"][0]["files"] = []
    assert common.target_manifest_shape_problems(broken)
    broken2 = json.loads(json.dumps(manifest))
    broken2["targets"][0]["files"][0]["bytes"] = "not-an-int"
    assert common.target_manifest_shape_problems(broken2)
    triage = adj.strict_loads((EVIDENCE / "triage_verdicts.json").read_bytes())
    broken3 = json.loads(json.dumps(triage))
    broken3["rows"][0]["candidate_match"] = "yes"
    assert common.triage_shape_problems(broken3)
    broken4 = json.loads(json.dumps(triage))
    broken4["rows"][0]["finding_index"] = True  # bool is not an int index
    assert common.triage_shape_problems(broken4)


# ---------- sheet zero-read containment in default mode (B2) ----------

def test_default_mode_sheet_behind_symlinked_parent_never_read(tmp_path, monkeypatch):
    """Default mode zero-read invariant: a sheet path with a symlinked parent
    component is rejected before opening — victim bytes are never read."""
    realdir = tmp_path / "real"
    realdir.mkdir()
    victim = realdir / "sheet.json"
    sheet_bytes = (ROOT / "proofs/werkzeug_positive_control_adjudication/adjudication-template.v0.json").read_bytes()
    victim.write_bytes(sheet_bytes)
    linkdir = tmp_path / "linkdir"
    linkdir.symlink_to(realdir)
    linkpath = linkdir / "sheet.json"

    reads = []
    original = Path.read_bytes

    def spy(self, *args, **kwargs):
        data = original(self, *args, **kwargs)
        reads.append(str(self))
        return data

    monkeypatch.setattr(Path, "read_bytes", spy)
    # in-process invocation: the read tracer must observe the same process
    text = build_closeout(ROOT, EVIDENCE, PACKET_DIR, linkpath)
    assert not any("linkdir" in entry or str(realdir) in entry for entry in reads), reads[:5]
    assert "is invalid and is not scored" in text
    # nonvacuity: the tracer is live — pinned evidence reads were observed
    assert any("triage_verdicts" in entry for entry in reads)


def test_validate_sheet_symlink_zero_read_matrix(tmp_path, monkeypatch):
    """Validator-side zero-read: final symlink and symlinked parent both
    controlled invalid without ever opening victim bytes."""
    import validate_werkzeug_positive_control_adjudication as validator

    realdir = tmp_path / "real"
    realdir.mkdir()
    victim = realdir / "victim.json"
    victim.write_bytes(b'{"schema": "anything"}')
    linkdir = tmp_path / "linkdir"
    linkdir.symlink_to(realdir)
    final_link = tmp_path / "final.json"
    final_link.symlink_to(victim)

    reads = []
    original = Path.read_bytes

    def spy(self, *args, **kwargs):
        data = original(self, *args, **kwargs)
        reads.append(str(self))
        return data

    monkeypatch.setattr(Path, "read_bytes", spy)
    for probe in (linkdir / "victim.json", final_link):
        reads.clear()
        result = validator.validate(probe, EVIDENCE)
        assert result["outcome"] == "invalid", probe
        assert any("containment" in problem for problem in result["problems"]), probe
        assert not any("victim" in entry for entry in reads), (probe, reads)


def test_validate_sheet_fifo_nonregular_no_hang(tmp_path):
    """Non-regular sheet paths are controlled invalid without blocking."""
    import validate_werkzeug_positive_control_adjudication as validator
    import os
    import threading

    fifo = tmp_path / "fifo-sheet.json"
    os.mkfifo(fifo)
    outcome = {}

    def run():
        outcome["result"] = validator.validate(fifo, EVIDENCE)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(timeout=15)
    assert not thread.is_alive(), "FIFO read hung — zero-read containment broken"
    assert outcome["result"]["outcome"] == "invalid"


def test_validate_valid_template_regression(tmp_path):
    """Regression: a real valid-shape sheet in a regular location still validates."""
    import validate_werkzeug_positive_control_adjudication as validator

    sheet = tmp_path / "sheet.json"
    shutil.copy(ROOT / "proofs/werkzeug_positive_control_adjudication/adjudication-template.v0.json", sheet)
    result = validator.validate(sheet, EVIDENCE)
    assert result["outcome"] == "valid"
    assert result["completeness"] == "pending_independent_human"


def test_closeout_missing_detection_state_controlled(tmp_path):
    """A triage artifact with valid rows but missing/non-string detection state
    is a controlled failure at the consumption point — never a traceback."""
    ev = evidence_copy(tmp_path, "ev-nostate")
    triage = json.loads((ev / "triage_verdicts.json").read_text())
    del triage["positive_control_detection_state"]
    (ev / "triage_verdicts.json").write_text(json.dumps(triage))
    out = tmp_path / "report-nostate.md"
    result = closeout_cli("--evidence-root", ev, "--out", out)
    assert result.returncode != 0
    assert not out.exists()
    assert "Traceback" not in result.stderr
    # non-string variant
    ev2 = evidence_copy(tmp_path, "ev-nullstate")
    triage2 = json.loads((ev2 / "triage_verdicts.json").read_text())
    triage2["positive_control_detection_state"] = None
    (ev2 / "triage_verdicts.json").write_text(json.dumps(triage2))
    out2 = tmp_path / "report-nullstate.md"
    result2 = closeout_cli("--evidence-root", ev2, "--out", out2)
    assert result2.returncode != 0
    assert not out2.exists()
    assert "Traceback" not in result2.stderr


# ---------- exact pin-set closure: partial omission never vacuous (B1-latest) ----------

def _omit_formparser_pin(ev: Path) -> None:
    manifest = json.loads((ev / "target_manifest.json").read_text())
    for target in manifest["targets"]:
        if target["run_id"] == "werkzeug_multipart_vulnerable":
            target["files"] = [f for f in target["files"] if f["path"] != "werkzeug/formparser.py"]
    (ev / "target_manifest.json").write_text(json.dumps(manifest))


def _mutate_formparser(ev: Path) -> None:
    victim = ev / "inputs/vulnerable/werkzeug/formparser.py"
    data = victim.read_bytes()
    victim.write_bytes(bytes([data[0] ^ 1]) + data[1:])


def test_partial_pin_omission_closeout_fail_closed(tmp_path):
    """Partial pin-set omission closure: dropping one pin entry plus mutating
    the omitted input is still controlled failure — never rc0 with a report."""
    ev = evidence_copy(tmp_path, "ev-partial")
    _omit_formparser_pin(ev)
    _mutate_formparser(ev)
    out = tmp_path / "report-partial.md"
    result = closeout_cli("--evidence-root", ev, "--out", out)
    assert result.returncode != 0
    assert not out.exists()
    assert "Traceback" not in result.stderr


def test_partial_pin_omission_without_mutation_still_fail_closed(tmp_path):
    """The omission itself is a missing pin obligation — controlled problem
    even when no input byte was mutated."""
    ev = evidence_copy(tmp_path, "ev-partialonly")
    _omit_formparser_pin(ev)
    out = tmp_path / "report-partialonly.md"
    result = closeout_cli("--evidence-root", ev, "--out", out)
    assert result.returncode != 0
    assert not out.exists()
    assert "Traceback" not in result.stderr


def test_partial_pin_omission_problem_names_missing_entry(tmp_path):
    """Nonvacuity: the controlled problem identifies the omitted pin entry."""
    ev = evidence_copy(tmp_path, "ev-named")
    _omit_formparser_pin(ev)
    problems = adj.verify_input_pins(ev)
    assert problems
    assert any("omits pre-registered pin entries" in problem and "formparser.py" in problem for problem in problems)


def test_extra_pin_entry_rejected(tmp_path):
    """Exact-set closure is bidirectional: unexpected pin entries beyond the
    pre-registered input surface are controlled problems."""
    ev = evidence_copy(tmp_path, "ev-extra")
    manifest = json.loads((ev / "target_manifest.json").read_text())
    for target in manifest["targets"]:
        if target["run_id"] == "werkzeug_multipart_vulnerable":
            target["files"].append({"path": "werkzeug/evil_extra.py", "sha256": "0" * 64, "bytes": 1})
    (ev / "target_manifest.json").write_text(json.dumps(manifest))
    problems = adj.verify_input_pins(ev)
    assert any("unexpected pin entries" in problem for problem in problems)


def test_missing_run_target_rejected(tmp_path):
    """Run-level partial omission: dropping the whole patched target erases its
    pin obligations and is a controlled problem."""
    ev = evidence_copy(tmp_path, "ev-norun")
    manifest = json.loads((ev / "target_manifest.json").read_text())
    manifest["targets"] = [t for t in manifest["targets"] if t["run_id"] == "werkzeug_multipart_vulnerable"]
    (ev / "target_manifest.json").write_text(json.dumps(manifest))
    problems = adj.verify_input_pins(ev)
    assert any("run set differs" in problem for problem in problems)


def test_valid_evidence_exact_pinset_regression():
    """Nonvacuity regression: the committed evidence passes exact pin-set
    closure with zero problems for both targets."""
    assert adj.verify_input_pins(EVIDENCE) == []
    import starlette_positive_control_adjudication as starlette_adj

    assert starlette_adj.verify_input_pins(ROOT / "proofs/oss_positive_control_starlette_form_limit") == []


# ---------- packet builder CLI controlled closure (B2-latest) ----------

PACKET_SCRIPT = ROOT / "scripts/build_werkzeug_positive_control_adjudication_packet.py"


def packet_cli(*args) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(PACKET_SCRIPT)] + [str(a) for a in args],
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize("content,label,target", [
    (b"null", "manifest-null", "target_manifest.json"),
    (b"[]", "manifest-list", "target_manifest.json"),
    (b"{}", "manifest-empty", "target_manifest.json"),
    (b"null", "audit-null", "werkzeug_multipart_vulnerable.audit.json"),
    (b"[]", "audit-list", "werkzeug_multipart_patched.audit.json"),
    (b"{}", "triage-empty", "triage_verdicts.json"),
    (b"null", "triage-null", "triage_verdicts.json"),
])
def test_packet_builder_wrong_shape_controlled_no_traceback(tmp_path, content, label, target):
    """Packet builder CLI matches closeout/validator controlledness: wrong-shape
    or pin-failing evidence exits nonzero with no traceback and nothing written."""
    ev = evidence_copy(tmp_path, f"ev-pb-{label}")
    (ev / target).write_bytes(content)
    outdir = tmp_path / f"out-pb-{label}"
    result = packet_cli("--evidence-root", ev, "--output-dir", outdir)
    assert result.returncode != 0, label
    assert "Traceback" not in result.stderr, label
    written = list(outdir.iterdir()) if outdir.exists() else []
    assert written == [], label


def test_packet_builder_partial_omission_controlled(tmp_path):
    ev = evidence_copy(tmp_path, "ev-pb-partial")
    _omit_formparser_pin(ev)
    _mutate_formparser(ev)
    outdir = tmp_path / "out-pb-partial"
    result = packet_cli("--evidence-root", ev, "--output-dir", outdir)
    assert result.returncode != 0
    assert "Traceback" not in result.stderr
    written = list(outdir.iterdir()) if outdir.exists() else []
    assert written == []


def test_packet_builder_pin_mutation_controlled(tmp_path):
    """Even with a valid manifest shape, a mutated pinned input is controlled
    nonzero with no traceback in the packet builder CLI."""
    ev = evidence_copy(tmp_path, "ev-pb-mutation")
    victim = ev / "inputs/vulnerable/werkzeug/sansio/multipart.py"
    data = victim.read_bytes()
    victim.write_bytes(bytes([data[0] ^ 1]) + data[1:])
    outdir = tmp_path / "out-pb-mutation"
    result = packet_cli("--evidence-root", ev, "--output-dir", outdir)
    assert result.returncode != 0
    assert "Traceback" not in result.stderr
    written = list(outdir.iterdir()) if outdir.exists() else []
    assert written == []


def test_packet_builder_valid_baseline_byte_identical(tmp_path):
    """Regression: valid evidence still produces byte-identical committed bytes."""
    outdir = tmp_path / "out-pb-valid"
    result = packet_cli("--output-dir", outdir)
    assert result.returncode == 0
    for name in ("adjudication-packet.v0.json", "adjudication-template.v0.json"):
        assert (outdir / name).read_bytes() == (PACKET_DIR / name).read_bytes()
