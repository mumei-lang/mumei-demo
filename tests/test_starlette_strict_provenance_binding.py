"""Scorer admission tests using synthetic I1 sessions, never human judgment."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_starlette_positive_control_closeout_report as closeout  # noqa: E402
import starlette_positive_control_adjudication as adj  # noqa: E402
import verify_scored_sheet_provenance as vsp  # noqa: E402
from test_starlette_positive_control_adjudication import EVIDENCE, PACKET_DIR, decided_template  # noqa: E402


def cli(*args):
    return subprocess.run(
        [sys.executable, closeout.__file__, *map(str, args)],
        capture_output=True, text=True, timeout=10,
    )


def i1(session, command, *args):
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/human_intake.py"), command, "--session-dir", str(session), *map(str, args)],
        capture_output=True, text=True, timeout=10,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def init_session(session, workflow="starlette-positive-control"):
    session.mkdir()
    i1(session, "init", "--workflow", workflow,
       "--sheet-kind", "positive-control-adjudication", "--review-stage", "single-stage",
       "--reviewer-pseudonym", "reviewer-one", "--cohort-binding-sha256", "a" * 64)


def seal(sheet, session, workflow="starlette-positive-control"):
    init_session(session, workflow)
    validation = session.parent / "test-validator-report.json"
    validation.write_text('{"outcome":"valid","problems":[]}')
    i1(session, "capture", "--purpose", "judgment-answer", "--channel", "manual-terminal",
       "--capture-method", "direct-entry", "--raw-file", sheet)
    i1(session, "materialize", "--capture-index", 1, "--out", "draft.json")
    i1(session, "record-validation", "--sheet", "draft.json",
       "--validator-name", "synthetic-fixture", "--validator-report", validation)
    i1(session, "present", "--sheet", "draft.json", "--out-attestation", "attestation.json")
    i1(session, "capture", "--purpose", "attestation", "--channel", "manual-terminal",
       "--capture-method", "copy-paste-human", "--raw-file", session / "attestation.json")
    i1(session, "seal", "--sheet", "draft.json", "--answer-capture-index", 1,
       "--validation-index", 1, "--attestation-capture-index", 2)
    return session


@pytest.fixture
def sheet(tmp_path):
    path = tmp_path / "sheet.json"
    path.write_bytes(adj.canonical_bytes(decided_template(EVIDENCE)))
    return path


@pytest.fixture
def session(tmp_path, sheet):
    return seal(sheet, tmp_path / "session")


def score_args(sheet, output, session=None):
    args = ["--adjudication", str(sheet), "--output", str(output)]
    if session is not None:
        args += ["--sheet-provenance", str(session)]
    return args


def assert_unbound(result, reason):
    assert result.returncode != 0
    assert "strict provenance binding unbound" in result.stderr
    assert reason in result.stderr
    assert "Traceback" not in result.stderr


def test_strict_bound_pins_exact_verdict_and_sheet(tmp_path, sheet, session):
    out = tmp_path / "strict.md"
    result = cli(*score_args(sheet, out, session))
    assert result.returncode == 0, result.stderr
    text = out.read_text()
    raw = sheet.read_bytes()
    verdict = vsp.verify_sheet_provenance(sheet_bytes=raw, session_dir=session)
    assert verdict["verdict"] == "bound"
    digest = hashlib.sha256(vsp.verdict_canonical_bytes(verdict)).hexdigest()
    assert "| binding mode | `strict` |" in text
    assert "| verdict | `bound` |" in text
    assert f"| verdict artifact sha256 | `{digest}` |" in text
    assert f"| intake session id | `{verdict['intake_session_id']}` |" in text
    assert f"| sheet byte count | {len(raw)} |" in text
    assert f"| `supplied adjudication sheet ({sheet})` | {len(raw)} | `{hashlib.sha256(raw).hexdigest()}` |" in text
    assert vsp.VERDICT_BOUNDARY in text
    assert "Binding does not replace the adjudication validator or promote any verdict" in text
    assert "to `auto_provisional` or production acceptance" in text
    assert "| adjudication state | `complete` |" in text
    assert "| positive-control detection state | `inconclusive_environment_or_extraction` |" in text


def test_default_never_verifies_and_strict_changes_only_provenance(tmp_path, sheet, session, monkeypatch):
    strict = closeout.build_closeout(ROOT, EVIDENCE, PACKET_DIR, sheet, sheet_provenance_dir=session)

    def unexpected_verification(**kwargs):
        pytest.fail("default mode must not check provenance")

    monkeypatch.setattr(vsp, "verify_sheet_provenance", unexpected_verification)
    out = tmp_path / "default.md"
    assert closeout.main(score_args(sheet, out)) == 0
    default = out.read_text()
    assert "No provenance binding check was performed" in default
    assert "`not_established`" in default
    assert "verdict artifact sha256" not in default
    assert strict.split("## 3.")[0] == default.split("## 3.")[0]
    assert strict.split("## 4.")[1] == default.split("## 4.")[1]


def test_bound_invalid_adjudication_still_not_scored(tmp_path):
    sheet = tmp_path / "invalid.json"
    sheet.write_bytes(b'{"duplicate": 1, "duplicate": 2}')
    session = seal(sheet, tmp_path / "session")
    out = tmp_path / "report.md"
    result = cli(*score_args(sheet, out, session))
    assert result.returncode == 0, result.stderr
    text = out.read_text()
    assert "| verdict | `bound` |" in text
    assert "invalid and is not scored" in text
    assert "| adjudication state | `pending_independent_human` |" in text


@pytest.mark.parametrize(
    ("mutation", "reason"),
    [
        ("reencoded", "sheet-bytes-mismatch"),
        ("byte-count", "sheet-byte-count-mismatch"),
        ("missing-attestation", "chain-digest-mismatch:attestation"),
        ("missing-validation", "chain-digest-mismatch:validation"),
        ("malformed-provenance", "session-artifact-invalid"),
    ],
)
def test_strict_unbound_leaves_output_untouched(tmp_path, sheet, session, mutation, reason):
    provenance = session / "provenance.json"
    if mutation == "reencoded":
        original = sheet.read_bytes()
        sheet.write_bytes(original + b" ")
        assert json.loads(original) == json.loads(sheet.read_bytes())
    elif mutation == "byte-count":
        doc = json.loads(provenance.read_bytes())
        doc["canonical_sheet_byte_count"] += 1
        provenance.write_bytes(adj.canonical_bytes(doc))
    elif mutation == "missing-attestation":
        (session / "capture-000002.json").unlink()
    elif mutation == "missing-validation":
        (session / "validation-000001.json").unlink()
    else:
        provenance.write_bytes(b'{"bad": 1, "bad": 2}')

    out = tmp_path / "report.md"
    assert_unbound(cli(*score_args(sheet, out, session)), reason)
    assert not out.exists()
    out.write_bytes(b"existing report")
    assert_unbound(cli(*score_args(sheet, out, session), "--check"), reason)
    assert_unbound(cli(*score_args(sheet, out, session)), reason)
    assert out.read_bytes() == b"existing report"


@pytest.mark.parametrize(
    ("session_state", "reason"),
    [
        ("absent", "session-unreadable"),
        ("unsealed", "session-artifact-invalid"),
        ("quarantined", "terminal-not-sealed:quarantined"),
        ("wrong-workflow", "session workflow mismatch"),
    ],
)
def test_strict_rejects_ineligible_session(tmp_path, sheet, session_state, reason):
    intake = tmp_path / "intake"
    if session_state == "wrong-workflow":
        seal(sheet, intake, "werkzeug-positive-control")
        assert vsp.verify_sheet_provenance(sheet_bytes=sheet.read_bytes(), session_dir=intake)["verdict"] == "bound"
    elif session_state != "absent":
        init_session(intake)
        if session_state == "quarantined":
            i1(intake, "quarantine", "--reason", "synthetic fixture")
    out = tmp_path / "report.md"
    assert_unbound(cli(*score_args(sheet, out, intake)), reason)
    assert not out.exists()


def test_strict_requires_adjudication(tmp_path):
    out = tmp_path / "report.md"
    result = cli("--sheet-provenance", tmp_path / "session", "--output", out)
    assert result.returncode != 0
    assert "--sheet-provenance requires --adjudication" in result.stderr
    assert not out.exists()


@pytest.mark.parametrize("contamination", ["symlink", "broken-symlink", "parent-symlink", "directory", "fifo"])
def test_contaminated_sheet_is_refused_before_open(tmp_path, sheet, contamination, monkeypatch):
    unsafe = tmp_path / "unsafe"
    if contamination == "symlink":
        unsafe.symlink_to(sheet)
    elif contamination == "broken-symlink":
        unsafe.symlink_to(tmp_path / "missing")
    elif contamination == "parent-symlink":
        unsafe.symlink_to(sheet.parent, target_is_directory=True)
        unsafe = unsafe / sheet.name
    elif contamination == "directory":
        unsafe.mkdir()
    else:
        os.mkfifo(unsafe)

    original = Path.read_bytes

    def checked_read(path):
        assert path not in {unsafe, sheet}
        return original(path)

    monkeypatch.setattr(Path, "read_bytes", checked_read)
    out = tmp_path / "report.md"
    with pytest.raises(SystemExit, match="adjudication sheet containment violation"):
        closeout.main(score_args(unsafe, out, tmp_path / "session"))
    assert not out.exists()


@pytest.mark.parametrize("parent_link", [False, True])
def test_session_symlink_is_refused_before_verifier(tmp_path, sheet, parent_link, monkeypatch):
    parent = tmp_path / "real"
    parent.mkdir()
    intake = parent / "intake"
    intake.mkdir()
    link = tmp_path / "link"
    link.symlink_to(parent if parent_link else intake, target_is_directory=True)

    def unexpected_verification(**kwargs):
        pytest.fail("the verifier must not receive a symlinked intake path")

    monkeypatch.setattr(vsp, "verify_sheet_provenance", unexpected_verification)
    out = tmp_path / "report.md"
    with pytest.raises(SystemExit, match="session path has a symlink component"):
        closeout.main(score_args(sheet, out, link / "intake" if parent_link else link))
    assert not out.exists()


def test_strict_write_once_check_and_no_downgrade(tmp_path, sheet, session):
    out = tmp_path / "report.md"
    args = score_args(sheet, out, session)
    assert cli(*args, "--check").returncode != 0
    assert not out.exists()
    assert cli(*args).returncode == 0
    first = out.read_bytes()
    assert cli(*args).returncode == 0
    assert json.loads(cli(*args, "--check").stdout)["outcome"] == "verified"
    assert cli(*score_args(sheet, out)).returncode != 0
    assert cli(*score_args(sheet, out), "--check").returncode != 0
    assert out.read_bytes() == first
    out.unlink()
    assert cli(*score_args(sheet, out)).returncode == 0
    default = out.read_bytes()
    assert cli(*args).returncode != 0
    assert out.read_bytes() == default


def test_strict_output_symlink_is_refused(tmp_path, sheet, session):
    victim = tmp_path / "victim"
    victim.write_bytes(b"untouched")
    link = tmp_path / "report.md"
    link.symlink_to(victim)
    result = cli(*score_args(sheet, link, session))
    assert result.returncode != 0
    assert "output containment violation" in result.stderr
    assert victim.read_bytes() == b"untouched"


def test_strict_scoring_and_pins_use_verified_bytes_after_path_replacement(tmp_path, sheet, session, monkeypatch):
    raw = sheet.read_bytes()
    replacement = adj.canonical_bytes(adj.build_empty_template(EVIDENCE))
    real_read = Path.read_bytes
    real_verify = vsp.verify_sheet_provenance
    real_validate = closeout.validate
    reads = []
    verified = []
    validated = []

    def read(path):
        value = real_read(path)
        if path == sheet:
            reads.append(value)
        return value

    def verify(*, sheet_bytes, session_dir):
        verified.append(sheet_bytes)
        sheet.write_bytes(replacement)
        return real_verify(sheet_bytes=sheet_bytes, session_dir=session_dir)

    def validate(path, evidence_root, sheet_bytes=None, **kwargs):
        validated.append(sheet_bytes)
        return real_validate(path, evidence_root, sheet_bytes=sheet_bytes, **kwargs)

    monkeypatch.setattr(Path, "read_bytes", read)
    monkeypatch.setattr(vsp, "verify_sheet_provenance", verify)
    monkeypatch.setattr(closeout, "validate", validate)
    out = tmp_path / "report.md"
    assert closeout.main(score_args(sheet, out, session)) == 0
    assert reads == verified == validated == [raw]
    assert reads[0] is verified[0] is validated[0]
    assert real_read(sheet) == replacement
    text = out.read_text()
    assert "| adjudication state | `complete` |" in text
    sheet_pins = [line for line in text.splitlines() if line.startswith("| `supplied adjudication sheet (")]
    assert sheet_pins == [
        f"| `supplied adjudication sheet ({sheet})` | {len(raw)} | `{hashlib.sha256(raw).hexdigest()}` |"
    ]
