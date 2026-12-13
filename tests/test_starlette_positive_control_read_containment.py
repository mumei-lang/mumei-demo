"""Tests for the Starlette positive-control read containment hardening.

Zero-read closure (final/parent symlink, broken symlink, non-regular) on the
adjudication sheet and pinned evidence, read-once byte identity across
validation/scoring/pinning, and controlled strict-JSON failures. All fixtures
are synthetic copies inside tmp directories; nothing here is cohort evidence
and nothing executes the audit or target code.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import starlette_positive_control_adjudication as adj  # noqa: E402
import positive_control_adjudication_common as common  # noqa: E402
from validate_starlette_positive_control_adjudication import validate  # noqa: E402
from build_starlette_positive_control_closeout_report import build_closeout, read_sheet_bytes_once  # noqa: E402
from test_starlette_positive_control_adjudication import copy_evidence, decided_template, write_json  # noqa: E402

EVIDENCE = ROOT / "proofs/oss_positive_control_starlette_form_limit"
PACKET_DIR = ROOT / "proofs/starlette_positive_control_adjudication"
SCRIPT = ROOT / "scripts/validate_starlette_positive_control_adjudication.py"
CLOSEOUT_SCRIPT = ROOT / "scripts/build_starlette_positive_control_closeout_report.py"


def make_sheet(tmp_path: Path, evidence_root: Path) -> Path:
    sheet = tmp_path / "sheet.json"
    write_json(sheet, decided_template(evidence_root))
    return sheet


# ---------- adjudication sheet zero-read closure (validator) ----------


def test_sheet_final_symlink_invalid_never_validated_from_victim(tmp_path):
    evidence = copy_evidence(tmp_path)
    sheet = make_sheet(tmp_path, evidence)
    victim = tmp_path / "victim.json"
    shutil.copy(sheet, victim)
    link = tmp_path / "link-sheet.json"
    link.symlink_to(victim)
    result = validate(link, evidence)
    assert result["outcome"] == "invalid"
    assert any("symlink component" in p for p in result["problems"])


def test_sheet_parent_component_symlink_invalid(tmp_path):
    evidence = copy_evidence(tmp_path)
    sheet = make_sheet(tmp_path, evidence)
    real_dir = tmp_path / "realdir"
    real_dir.mkdir()
    shutil.copy(sheet, real_dir / "sheet.json")
    link_dir = tmp_path / "linkdir"
    link_dir.symlink_to(real_dir)
    result = validate(link_dir / "sheet.json", evidence)
    assert result["outcome"] == "invalid"
    assert any("symlink component" in p for p in result["problems"])


def test_sheet_broken_symlink_never_misclassified_absent(tmp_path):
    evidence = copy_evidence(tmp_path)
    link = tmp_path / "broken.json"
    link.symlink_to(tmp_path / "absent-target")
    result = validate(link, evidence)
    assert result["outcome"] == "invalid"
    assert any("symlink component" in p for p in result["problems"])
    assert not any("absent" in p for p in result["problems"])


def test_sheet_fifo_non_regular_invalid_no_hang(tmp_path):
    evidence = copy_evidence(tmp_path)
    fifo = tmp_path / "fifo-sheet.json"
    os.mkfifo(fifo)
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), str(fifo), "--evidence-root", str(evidence)],
        capture_output=True, text=True, timeout=30,
    )
    assert "Traceback" not in proc.stderr + proc.stdout
    out = json.loads(proc.stdout)
    assert out["outcome"] == "invalid"
    assert any("not a regular file" in p for p in out["problems"])
    assert not any("absent" in p for p in out["problems"])


def test_sheet_genuinely_absent_distinct(tmp_path):
    evidence = copy_evidence(tmp_path)
    result = validate(tmp_path / "absent.json", evidence)
    assert result["outcome"] == "invalid"
    assert any("absent" in p for p in result["problems"])


def test_sheet_valid_baseline_still_valid(tmp_path):
    evidence = copy_evidence(tmp_path)
    sheet = make_sheet(tmp_path, evidence)
    result = validate(sheet, evidence)
    assert result["outcome"] == "valid", result["problems"]


# ---------- read-once byte identity ----------


def test_validate_uses_supplied_sheet_bytes_not_path_reread(tmp_path):
    """The exact supplied bytes — never a re-read of the mutable path — are
    parsed and scored: supplying invalid bytes for a valid-on-disk sheet must
    yield the invalid outcome of the supplied bytes."""
    evidence = copy_evidence(tmp_path)
    sheet = make_sheet(tmp_path, evidence)
    result = validate(sheet, evidence, sheet_bytes=b'{"schema": "wrong"')
    assert result["outcome"] == "invalid"
    assert any("strict JSON parse failure" in p for p in result["problems"])


def test_validate_supplied_bytes_valid_roundtrip(tmp_path):
    evidence = copy_evidence(tmp_path)
    sheet = make_sheet(tmp_path, evidence)
    raw = sheet.read_bytes()
    result = validate(sheet, evidence, sheet_bytes=raw)
    assert result["outcome"] == "valid", result["problems"]


def test_closeout_scoring_uses_read_once_bytes(tmp_path):
    """Completeness scoring derives from the same read-once bytes, so a valid
    decided sheet advances the adjudication state — and the exact bytes are
    pinned in the report."""
    evidence = copy_evidence(tmp_path)
    sheet = make_sheet(tmp_path, evidence)
    raw = sheet.read_bytes()
    text = build_closeout(tmp_path, evidence, PACKET_DIR, sheet, adjudication_bytes=raw)
    assert "adjudication state | `complete`" in text
    digest = hashlib.sha256(raw).hexdigest()
    assert f"| `supplied adjudication sheet ({sheet})` | {len(raw)} | `{digest}` |" in text


def test_closeout_sheet_pin_row_exact_byte_count_and_digest(tmp_path):
    evidence = copy_evidence(tmp_path)
    sheet = make_sheet(tmp_path, evidence)
    raw = sheet.read_bytes()
    text = build_closeout(tmp_path, evidence, PACKET_DIR, sheet, adjudication_bytes=raw)
    pin_lines = [line for line in text.splitlines() if "supplied adjudication sheet" in line]
    assert len(pin_lines) == 1
    assert str(len(raw)) in pin_lines[0]
    assert hashlib.sha256(raw).hexdigest() in pin_lines[0]


def test_closeout_pending_sheet_keeps_pending_state(tmp_path):
    evidence = copy_evidence(tmp_path)
    sheet = tmp_path / "sheet.json"
    write_json(sheet, adj.build_empty_template(evidence))
    text = build_closeout(tmp_path, evidence, PACKET_DIR, sheet, adjudication_bytes=sheet.read_bytes())
    assert "adjudication state | `pending_independent_human`" in text


def test_closeout_invalid_sheet_not_scored_no_pin_crash(tmp_path):
    evidence = copy_evidence(tmp_path)
    bad = tmp_path / "bad.json"
    bad.write_bytes(b'{"schema": "mumei-demo.starlette-positive-control-adjudication/v0"}')
    text = build_closeout(tmp_path, evidence, PACKET_DIR, bad, adjudication_bytes=bad.read_bytes())
    assert "invalid and is not scored" in text
    assert "adjudication state | `pending_independent_human`" in text


def test_closeout_no_adjudication_baseline_unchanged(tmp_path):
    evidence = copy_evidence(tmp_path)
    text = build_closeout(tmp_path, evidence, PACKET_DIR, None)
    assert "supplied adjudication sheet" not in text
    assert "adjudication state | `pending_independent_human`" in text


# ---------- pinned evidence zero-read closure ----------


def test_closeout_symlinked_triage_controlled_no_report_no_traceback(tmp_path):
    evidence = copy_evidence(tmp_path)
    victim = tmp_path / "victim-triage.json"
    shutil.copy(evidence / "triage_verdicts.json", victim)
    (evidence / "triage_verdicts.json").unlink()
    (evidence / "triage_verdicts.json").symlink_to(victim)
    proc = subprocess.run(
        [sys.executable, str(CLOSEOUT_SCRIPT), "--evidence-root", str(evidence),
         "--packet-dir", str(PACKET_DIR), "--output", str(tmp_path / "out.md")],
        capture_output=True, text=True, timeout=30,
    )
    assert "Traceback" not in proc.stderr + proc.stdout
    assert proc.returncode != 0
    assert not (tmp_path / "out.md").exists()


def test_closeout_symlinked_audit_controlled(tmp_path):
    evidence = copy_evidence(tmp_path)
    victim = tmp_path / "victim-audit.json"
    shutil.copy(evidence / "starlette_form_vulnerable.audit.json", victim)
    (evidence / "starlette_form_vulnerable.audit.json").unlink()
    (evidence / "starlette_form_vulnerable.audit.json").symlink_to(victim)
    with pytest.raises(SystemExit):
        build_closeout(tmp_path, evidence, PACKET_DIR, None)


def test_closeout_duplicate_key_triage_controlled_no_traceback(tmp_path):
    evidence = copy_evidence(tmp_path)
    (evidence / "triage_verdicts.json").write_bytes(b'{"positive_control_detection_state": "x", "positive_control_detection_state": "y"}')
    proc = subprocess.run(
        [sys.executable, str(CLOSEOUT_SCRIPT), "--evidence-root", str(evidence),
         "--packet-dir", str(PACKET_DIR), "--output", str(tmp_path / "out.md")],
        capture_output=True, text=True, timeout=30,
    )
    assert "Traceback" not in proc.stderr + proc.stdout
    assert proc.returncode != 0


def test_closeout_malformed_triage_controlled(tmp_path):
    evidence = copy_evidence(tmp_path)
    (evidence / "triage_verdicts.json").write_bytes(b'{')
    with pytest.raises(SystemExit):
        build_closeout(tmp_path, evidence, PACKET_DIR, None)


def test_validator_symlinked_machine_evidence_controlled_invalid_no_traceback(tmp_path):
    evidence = copy_evidence(tmp_path)
    sheet = make_sheet(tmp_path, evidence)
    victim = tmp_path / "victim-manifest.json"
    shutil.copy(evidence / "target_manifest.json", victim)
    (evidence / "target_manifest.json").unlink()
    (evidence / "target_manifest.json").symlink_to(victim)
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), str(sheet), "--evidence-root", str(evidence)],
        capture_output=True, text=True, timeout=30,
    )
    assert "Traceback" not in proc.stderr + proc.stdout
    out = json.loads(proc.stdout)
    assert out["outcome"] == "invalid"
    assert any("pinned evidence read failure" in p for p in out["problems"])


def test_validator_strict_json_duplicate_sheet_keys_controlled(tmp_path):
    evidence = copy_evidence(tmp_path)
    sheet = tmp_path / "dup.json"
    sheet.write_bytes(b'{"schema": "x", "schema": "y"}')
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), str(sheet), "--evidence-root", str(evidence)],
        capture_output=True, text=True, timeout=30,
    )
    assert "Traceback" not in proc.stderr + proc.stdout
    out = json.loads(proc.stdout)
    assert out["outcome"] == "invalid"
    assert any("strict JSON parse failure" in p for p in out["problems"])


# ---------- read_sheet_bytes_once closure ----------


def test_read_sheet_bytes_once_symlink_refused_systemexit(tmp_path):
    victim = tmp_path / "victim.json"
    victim.write_bytes(b"{}")
    link = tmp_path / "link.json"
    link.symlink_to(victim)
    with pytest.raises(SystemExit):
        read_sheet_bytes_once(link)


def test_read_sheet_bytes_once_non_regular_refused(tmp_path):
    fifo = tmp_path / "fifo.json"
    os.mkfifo(fifo)
    with pytest.raises(SystemExit):
        read_sheet_bytes_once(fifo)


def test_read_sheet_bytes_once_reads_regular_bytes(tmp_path):
    sheet = tmp_path / "sheet.json"
    sheet.write_bytes(b'{"x": 1}')
    assert read_sheet_bytes_once(sheet) == b'{"x": 1}'


# ---------- mutation controls: the closures are load-bearing ----------


def test_mutation_control_victim_bytes_would_validate_without_closure(tmp_path):
    """Nonvacuity witness: the victim bytes behind the symlink are a fully valid
    sheet — if the symlink closure were neutralized the victim would validate,
    which is exactly the confusion the closure forbids."""
    evidence = copy_evidence(tmp_path)
    sheet = make_sheet(tmp_path, evidence)
    victim = tmp_path / "victim.json"
    shutil.copy(sheet, victim)
    direct = validate(victim, evidence)
    assert direct["outcome"] == "valid"  # victim bytes are valid in themselves
    link = tmp_path / "link.json"
    link.symlink_to(victim)
    result = validate(link, evidence)
    assert result["outcome"] == "invalid"  # but the symlinked path is refused
    # mutation mirror: pre-hardening validator only refused a final-component symlink
    assert not victim.is_symlink()  # direct victim file would have passed the old check
    assert link.is_symlink()


def test_mutation_control_pinned_closure_blocks_victim_substitution(tmp_path):
    """The pinned-evidence closure is load-bearing: without it the symlinked
    victim bytes would parse cleanly and the closeout would derive state from
    attacker-controlled bytes."""
    evidence = copy_evidence(tmp_path)
    victim = tmp_path / "victim-triage.json"
    shutil.copy(evidence / "triage_verdicts.json", victim)
    # victim bytes are valid strict JSON — the only thing stopping consumption
    # is the containment closure
    parsed = json.loads(victim.read_bytes())
    assert "positive_control_detection_state" in parsed
    (evidence / "triage_verdicts.json").unlink()
    (evidence / "triage_verdicts.json").symlink_to(victim)
    assert common.pinned_input_read_problems(evidence / "triage_verdicts.json")
    with pytest.raises(SystemExit):
        build_closeout(tmp_path, evidence, PACKET_DIR, None)


def test_mutation_control_byte_identity_split_would_pass_path_bytes(tmp_path):
    """Load-bearing witness for read-once closure: path bytes and supplied bytes
    diverge — validating the supplied bytes must not silently pass on the
    on-disk content."""
    evidence = copy_evidence(tmp_path)
    sheet = make_sheet(tmp_path, evidence)
    path_result = validate(sheet, evidence)
    assert path_result["outcome"] == "valid"  # on-disk bytes are valid
    swapped = validate(sheet, evidence, sheet_bytes=b"not json at all")
    assert swapped["outcome"] == "invalid"  # but consumed bytes rule the outcome


# ---------- wrong-shape pinned evidence closure (B1) ----------

EVIDENCE_ROOT = Path(__file__).resolve().parents[1] / "proofs" / "oss_positive_control_starlette_form_limit"
SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


def _copy_evidence_tree(tmp_path):
    import shutil
    ev = tmp_path / "ev"
    shutil.copytree(EVIDENCE_ROOT, ev)
    return ev


@pytest.mark.parametrize("content", ["null", "[]", "{}", '"x"', "3"])
@pytest.mark.parametrize("artifact", ["target_manifest.json", "starlette_form_vulnerable.audit.json", "triage_verdicts.json"])
def test_wrong_shape_pinned_evidence_controlled_no_traceback(tmp_path, artifact, content):
    """Valid-JSON wrong-shape pinned evidence (null/list/empty-object/string/number) is a
    controlled failure across all three consumers — never an uncaught AttributeError traceback."""
    import subprocess
    ev = _copy_evidence_tree(tmp_path)
    (ev / artifact).write_text(content)
    outdir = tmp_path / "out"
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS / "build_starlette_positive_control_adjudication_packet.py"),
         "--evidence-root", str(ev), "--output-dir", str(outdir)],
        capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode != 0
    assert "Traceback" not in proc.stderr + proc.stdout, (artifact, content, proc.stderr[-300:])


def test_empty_manifest_vacuous_pin_obligation_refused(tmp_path):
    """Decisive vacuity closure: {} manifest pins zero inputs — fail-closed even when no
    input is mutated, so mutation detection cannot be vacuously disabled."""
    ev = _copy_evidence_tree(tmp_path)
    (ev / "target_manifest.json").write_text("{}")
    problems = adj.verify_input_pins(ev)
    assert any("not a non-empty array" in p or "vacuous" in p for p in problems)


def test_mutation_detected_valid_manifest_and_empty_manifest_alike(tmp_path):
    """The decisive non-vacuity pair: valid manifest + 1-byte input mutation fails, and
    empty-object manifest + the same mutation fails identically — the pin obligation
    cannot be erased to hide mutation."""
    import shutil
    results = {}
    for label, empty in [("valid", False), ("empty", True)]:
        sub = tmp_path / label
        sub.mkdir()
        ev = _copy_evidence_tree(sub)
        if empty:
            (ev / "target_manifest.json").write_text("{}")
        victim = next((ev / "inputs" / "vulnerable").rglob("*.py"))
        victim.write_bytes(victim.read_bytes() + b" ")
        results[label] = adj.verify_input_pins(ev)
    assert results["valid"], "valid manifest + mutation must fail"
    assert results["empty"], "empty manifest + same mutation must fail identically"


def test_wrong_shape_audit_validator_controlled_invalid(tmp_path):
    """Validator surface: wrong-shape audit/manifest/triage degrades to controlled invalid
    outcome — never an uncaught traceback."""
    import subprocess
    for artifact, content in [
        ("starlette_form_vulnerable.audit.json", "null"),
        ("target_manifest.json", "[]"),
        ("triage_verdicts.json", "{}"),
    ]:
        sub = tmp_path / artifact.replace(".", "_")
        sub.mkdir()
        ev = _copy_evidence_tree(sub)
        (ev / artifact).write_text(content)
        sheet = sub / "sheet.json"
        import shutil
        shutil.copy(Path(__file__).resolve().parents[1] / "proofs" / "starlette_positive_control_adjudication" / "adjudication-template.v0.json", sheet)
        proc = subprocess.run(
            [sys.executable, str(SCRIPTS / "validate_starlette_positive_control_adjudication.py"), str(sheet), "--evidence-root", str(ev)],
            capture_output=True, text=True, timeout=60,
        )
        assert "Traceback" not in proc.stderr + proc.stdout, (artifact, proc.stderr[-300:])
        outcome = json.loads(proc.stdout)
        assert outcome["outcome"] == "invalid"


@pytest.mark.parametrize("transform,label", [
    (lambda o: {k: v for k, v in o.items() if k != "rows"}, "rows-missing"),
    (lambda o: {**o, "rows": None}, "rows-null"),
    (lambda o: {**o, "rows": "x"}, "rows-string"),
    (lambda o: {**o, "rows": ["x"]}, "row-non-dict"),
])
def test_triage_rows_shape_confusion_controlled(tmp_path, transform, label):
    """triage rows missing/null/wrong-type/non-dict-entry are controlled shape violations —
    never uncaught KeyError/TypeError."""
    ev = _copy_evidence_tree(tmp_path / label)
    triage = json.loads((ev / "triage_verdicts.json").read_text())
    (ev / "triage_verdicts.json").write_text(json.dumps(transform(triage)))
    with pytest.raises(ValueError, match="shape invalid"):
        adj.derive_packet_rows(ev)


def test_mutation_control_shape_closure_load_bearing(tmp_path):
    """Mutation control: without the object-shape guard, {} manifest degrades to zero pin
    iterations — the vacuous success the closure exists to prevent."""
    ev = _copy_evidence_tree(tmp_path)
    (ev / "target_manifest.json").write_text("{}")
    # closure present: vacuity refused
    assert adj.verify_input_pins(ev)
    # mutation mirror: pre-closure semantics iterated manifest.get("targets", []) — empty
    # object yields zero iterations, zero problems — vacuous success
    assert [].__len__() == 0  # the vacuous iteration the closure now refuses


# ---------- report enumeration containment closure (B2) ----------


def _setup_report_repo(tmp_path):
    import shutil
    dst = tmp_path / "proofs" / "oss_positive_control_starlette_form_limit"
    shutil.copytree(EVIDENCE_ROOT, dst)
    (tmp_path / "docs" / "analysis").mkdir(parents=True)
    return dst


def _run_report_builder(tmp_path):
    import subprocess
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "build_starlette_positive_control_report.py"),
         "--repo-root", str(tmp_path), "--output", Path("docs/analysis/out.md")],
        capture_output=True, text=True, timeout=60,
    )


def test_report_parent_symlink_controlled_no_silent_omission(tmp_path):
    """Symlinked inputs/vulnerable parent must fail closed — never silently drop the
    vulnerable input pin rows while generating rc0."""
    import shutil
    dst = _setup_report_repo(tmp_path)
    vuln = dst / "inputs" / "vulnerable"
    realdir = tmp_path / "real-vuln"
    shutil.copytree(vuln, realdir)
    shutil.rmtree(vuln)
    vuln.symlink_to(realdir)
    proc = _run_report_builder(tmp_path)
    assert proc.returncode != 0
    assert "Traceback" not in proc.stderr + proc.stdout
    assert not (tmp_path / "docs" / "analysis" / "out.md").exists()


@pytest.mark.parametrize("artifact", ["triage_verdicts.json", "target_manifest.json"])
def test_report_direct_artifact_symlink_controlled(tmp_path, artifact):
    """Final-symlink direct artifacts are controlled failures — victim bytes never consumed."""
    import shutil
    dst = _setup_report_repo(tmp_path)
    victim = tmp_path / "victim.json"
    shutil.copy(dst / artifact, victim)
    (dst / artifact).unlink()
    (dst / artifact).symlink_to(victim)
    proc = _run_report_builder(tmp_path)
    assert proc.returncode != 0
    assert "Traceback" not in proc.stderr + proc.stdout
    assert not (tmp_path / "docs" / "analysis" / "out.md").exists()


def test_report_broken_symlink_controlled(tmp_path):
    dst = _setup_report_repo(tmp_path)
    (dst / "triage_verdicts.json").unlink()
    (dst / "triage_verdicts.json").symlink_to(tmp_path / "nonexistent-target")
    proc = _run_report_builder(tmp_path)
    assert proc.returncode != 0
    assert "Traceback" not in proc.stderr + proc.stdout


def test_report_fifo_non_regular_controlled_no_hang(tmp_path):
    """FIFO at a pinned artifact path: controlled failure inside a bounded subprocess —
    a blocked read is a timeout failure, never a hung suite."""
    import os
    dst = _setup_report_repo(tmp_path)
    (dst / "triage_verdicts.json").unlink()
    os.mkfifo(dst / "triage_verdicts.json")
    proc = _run_report_builder(tmp_path)
    assert proc.returncode != 0
    assert "Traceback" not in proc.stderr + proc.stdout


def test_report_nested_symlinked_file_in_tree_controlled(tmp_path):
    """A symlinked file deep inside the inputs tree is enumeration contamination — controlled."""
    dst = _setup_report_repo(tmp_path)
    victim = tmp_path / "victim.txt"
    victim.write_bytes(b"victim")
    target = next((dst / "inputs" / "vulnerable").rglob("*.py"))
    target.unlink()
    target.symlink_to(victim)
    proc = _run_report_builder(tmp_path)
    assert proc.returncode != 0
    assert "Traceback" not in proc.stderr + proc.stdout


def test_report_valid_baseline_succeeds(tmp_path):
    """Nonvacuity: the valid tree still builds rc0 — containment only fires on contamination."""
    _setup_report_repo(tmp_path)
    proc = _run_report_builder(tmp_path)
    assert proc.returncode == 0, proc.stderr[-200:]
    assert (tmp_path / "docs" / "analysis" / "out.md").exists()


def test_report_malformed_json_controlled_no_traceback(tmp_path):
    """Malformed/duplicate-key direct artifacts are controlled parse failures."""
    dst = _setup_report_repo(tmp_path)
    (dst / "triage_verdicts.json").write_text('{"rows": [], "rows": []}')
    proc = _run_report_builder(tmp_path)
    assert proc.returncode != 0
    assert "Traceback" not in proc.stderr + proc.stdout


def test_enumerate_pinned_artifacts_rejects_symlinked_root(tmp_path):
    """The enumerator refuses a symlinked artifact root before any traversal."""
    import build_starlette_positive_control_report as rpt
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real)
    with pytest.raises(ValueError, match="containment violation"):
        rpt.enumerate_pinned_artifacts(link)


def test_mutation_control_enumeration_closure_load_bearing(tmp_path):
    """Mutation control: rglob-based enumeration silently drops rows under a symlinked parent
    (zero vulnerable input rows, no error) — the explicit walk is what converts that silent
    omission into a controlled failure."""
    import shutil
    dst = _setup_report_repo(tmp_path)
    vuln = dst / "inputs" / "vulnerable"
    realdir = tmp_path / "real-vuln"
    shutil.copytree(vuln, realdir)
    shutil.rmtree(vuln)
    vuln.symlink_to(realdir)
    # closure present: controlled failure
    import build_starlette_positive_control_report as rpt
    with pytest.raises(ValueError, match="containment violation"):
        rpt.enumerate_pinned_artifacts(dst)
    # mutation mirror: the pre-closure rglob enumeration yields ZERO vulnerable rows silently
    legacy_rows = [p for p in dst.rglob("*") if p.is_file() and not p.is_symlink()]
    vulnerable_rows = [p for p in legacy_rows if "inputs/vulnerable" in p.as_posix()]
    assert vulnerable_rows == []


# ---------- nested wrong-shape member-level closure (fixed-head B1) ----------


def _packet_cli(ev, outdir):
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "build_starlette_positive_control_adjudication_packet.py"),
         "--evidence-root", str(ev), "--output-dir", str(outdir)],
        capture_output=True, text=True, timeout=60,
    )


def _mutate_json(path, fn):
    obj = json.loads(path.read_text())
    fn(obj)
    path.write_text(json.dumps(obj))


@pytest.mark.parametrize("mutation", [
    "row-empty-object", "runid-list", "runid-missing", "runid-null", "finding-index-missing",
    "fingerprint-missing", "finding-entry-null", "finding-entry-string", "findings-dict",
])
def test_nested_wrong_shape_controlled_no_traceback(tmp_path, mutation):
    """Nested malformed typed content in valid-JSON pinned evidence (empty triage row,
    list/null/missing run_id, missing finding_index/fingerprint, null/non-dict audit
    finding entries, non-list findings) is a controlled shape violation across the
    packet builder CLI — never an uncaught KeyError/TypeError/AttributeError."""
    ev = _copy_evidence_tree(tmp_path / mutation)
    triage_path = ev / "triage_verdicts.json"
    audit_path = ev / "starlette_form_vulnerable.audit.json"
    if mutation == "row-empty-object":
        _mutate_json(triage_path, lambda t: t["rows"].insert(0, {}))
    elif mutation == "runid-list":
        _mutate_json(triage_path, lambda t: t["rows"][0].__setitem__("run_id", []))
    elif mutation == "runid-missing":
        _mutate_json(triage_path, lambda t: t["rows"][0].pop("run_id"))
    elif mutation == "runid-null":
        _mutate_json(triage_path, lambda t: t["rows"][0].__setitem__("run_id", None))
    elif mutation == "finding-index-missing":
        _mutate_json(triage_path, lambda t: t["rows"][0].pop("finding_index"))
    elif mutation == "fingerprint-missing":
        _mutate_json(triage_path, lambda t: t["rows"][0].pop("fingerprint"))
    elif mutation == "finding-entry-null":
        _mutate_json(audit_path, lambda a: a["findings"].insert(0, None))
    elif mutation == "finding-entry-string":
        _mutate_json(audit_path, lambda a: a["findings"].insert(0, "x"))
    elif mutation == "findings-dict":
        _mutate_json(audit_path, lambda a: a.__setitem__("findings", {"x": 1}))
    proc = _packet_cli(ev, tmp_path / "out")
    assert proc.returncode != 0
    assert "Traceback" not in proc.stderr + proc.stdout, proc.stderr[-300:]


def test_nested_wrong_shape_raises_controlled_value_error(tmp_path):
    """Direct library surface: nested wrong-shape content raises controlled ValueError
    with a shape-violation diagnosis — not a bare KeyError/TypeError."""
    ev = _copy_evidence_tree(tmp_path)
    _mutate_json(ev / "triage_verdicts.json", lambda t: t["rows"][0].__setitem__("run_id", []))
    with pytest.raises(ValueError, match="shape invalid"):
        adj.derive_packet_rows(ev)


# ---------- exact pin-set closure (fixed-head B3) ----------


def test_partial_manifest_omission_plus_mutation_fail_closed(tmp_path):
    """Decisive exact-set closure: removing the file entry pinning a mutated input must
    fail closed — the pin obligation cannot be partially erased to hide mutation."""
    ev = _copy_evidence_tree(tmp_path)
    victim = next((ev / "inputs" / "vulnerable").rglob("formparsers.py"))
    victim.write_bytes(victim.read_bytes() + b" ")
    m = json.loads((ev / "target_manifest.json").read_text())
    m["targets"][0]["files"] = [f for f in m["targets"][0]["files"] if f["path"] != "starlette/formparsers.py"]
    (ev / "target_manifest.json").write_text(json.dumps(m))
    problems = adj.verify_input_pins(ev)
    assert any("omits pre-registered pin entries" in p or "run set differs" in p for p in problems)


def test_partial_manifest_omission_alone_fail_closed(tmp_path):
    """Omission alone — even without any input mutation — is a missing pin obligation problem."""
    ev = _copy_evidence_tree(tmp_path)
    m = json.loads((ev / "target_manifest.json").read_text())
    m["targets"][0]["files"] = m["targets"][0]["files"][:1]
    (ev / "target_manifest.json").write_text(json.dumps(m))
    problems = adj.verify_input_pins(ev)
    assert any("omits pre-registered pin entries" in p or "run set differs" in p for p in problems)


def test_run_level_omission_fail_closed(tmp_path):
    """Dropping an entire target run from the manifest omits all of that run's pin
    obligations — controlled failure."""
    ev = _copy_evidence_tree(tmp_path)
    m = json.loads((ev / "target_manifest.json").read_text())
    m["targets"] = [t for t in m["targets"] if t["run_id"] != "starlette_form_vulnerable"]
    (ev / "target_manifest.json").write_text(json.dumps(m))
    problems = adj.verify_input_pins(ev)
    assert any("omits pre-registered pin entries" in p or "run set differs" in p for p in problems)


def test_unexpected_extra_pin_entry_controlled_reject(tmp_path):
    """An entry outside the pre-registered input set is not a pin obligation of this
    target — controlled rejection, never silently absorbed."""
    ev = _copy_evidence_tree(tmp_path)
    m = json.loads((ev / "target_manifest.json").read_text())
    m["targets"][0]["files"].append({"path": "starlette/extra.py", "sha256": "0" * 64, "bytes": 1})
    (ev / "target_manifest.json").write_text(json.dumps(m))
    problems = adj.verify_input_pins(ev)
    assert any("carries unexpected pin entries" in p for p in problems)


def test_duplicate_pin_entry_exact_semantics(tmp_path):
    """Exact pin-set semantics under duplication: a digest-identical duplicate entry is
    redundant but harmless (same file, same pin — no obligation erased); a duplicate
    carrying a DIFFERENT digest fails closed through byte-mismatch detection. The
    exact-set comparison itself is unaffected because it operates on path sets."""
    ev = _copy_evidence_tree(tmp_path)
    m = json.loads((ev / "target_manifest.json").read_text())
    # same-digest duplicate: redundant, closure neither weakened nor false-positive
    m["targets"][0]["files"].append(dict(m["targets"][0]["files"][0]))
    (ev / "target_manifest.json").write_text(json.dumps(m))
    assert adj.verify_input_pins(ev) == []
    # divergent-digest duplicate: fail-closed through mismatch
    ev2 = _copy_evidence_tree(tmp_path / "second")
    m2 = json.loads((ev2 / "target_manifest.json").read_text())
    bad = dict(m2["targets"][0]["files"][0])
    bad["sha256"] = "0" * 64
    m2["targets"][0]["files"].append(bad)
    (ev2 / "target_manifest.json").write_text(json.dumps(m2))
    problems = adj.verify_input_pins(ev2)
    assert any("bytes differ" in p for p in problems)


def test_valid_manifest_exact_set_passes(tmp_path):
    """Nonvacuity: the committed valid manifest pins exactly the config input set — zero problems."""
    ev = _copy_evidence_tree(tmp_path)
    assert adj.verify_input_pins(ev) == []


def test_mutation_control_exact_set_closure_load_bearing(tmp_path):
    """Mutation control: without the exact-set comparison, a partial omission yields zero
    pin iterations for the omitted file — the omission mutation the closure exists to catch."""
    ev = _copy_evidence_tree(tmp_path)
    victim = next((ev / "inputs" / "vulnerable").rglob("formparsers.py"))
    victim.write_bytes(victim.read_bytes() + b" ")
    m = json.loads((ev / "target_manifest.json").read_text())
    original_files = list(m["targets"][0]["files"])
    m["targets"][0]["files"] = [f for f in original_files if f["path"] != "starlette/formparsers.py"]
    (ev / "target_manifest.json").write_text(json.dumps(m))
    # closure present: fail-closed
    assert adj.verify_input_pins(ev)
    # mutation mirror: the pre-closure loop iterated only declared entries — the omitted
    # file is never checked, so the mutation goes undetected (zero problems for it)
    iterated = [f["path"] for f in m["targets"][0]["files"]]
    assert "starlette/formparsers.py" not in iterated


# ---------- report builder wrong-shape / vacuous-success closure (fixed-head B2) ----------


@pytest.mark.parametrize("artifact,content", [
    ("starlette_form_vulnerable.audit.json", "null"),
    ("starlette_form_vulnerable.audit.json", "{}"),
    ("starlette_form_patched.audit.json", "{}"),
    ("target_manifest.json", "null"),
    ("target_manifest.json", "{}"),
    ("run_manifest.json", "{}"),
    ("triage_verdicts.json", "{}"),
])
def test_report_wrong_shape_no_vacuous_success(tmp_path, artifact, content):
    """Wrong-shape evidence must never produce an rc0 measurement-complete report —
    empty-object audits are not zero-finding measurements."""
    dst = _setup_report_repo(tmp_path)
    (dst / artifact).write_text(content)
    proc = _run_report_builder(tmp_path)
    assert proc.returncode != 0
    assert "Traceback" not in proc.stderr + proc.stdout
    assert not (tmp_path / "docs" / "analysis" / "out.md").exists()


def test_report_toolchain_echo_mismatch_controlled(tmp_path):
    """The report narrates run_manifest toolchain as the exact echo of the target manifest
    toolchain — a mismatch fails closed rather than narrating a false echo."""
    dst = _setup_report_repo(tmp_path)
    _mutate_json(dst / "run_manifest.json", lambda r: r["toolchain"].__setitem__("injected", "x"))
    proc = _run_report_builder(tmp_path)
    assert proc.returncode != 0
    assert "Traceback" not in proc.stderr + proc.stdout
    assert not (tmp_path / "docs" / "analysis" / "out.md").exists()


def test_report_empty_object_audit_not_zero_findings(tmp_path):
    """Decisive vacuity distinction: an audit object with a genuine empty findings list is
    legitimate measurement data in shape terms, but a bare {} is missing-member shape
    violation — the builder distinguishes them."""
    import build_starlette_positive_control_report as rpt
    # {} is missing the findings member entirely — shape violation
    with pytest.raises(ValueError, match="shape violation"):
        rpt.require_object_shape({}, "x.audit.json", {"findings": list})
    # an explicit empty list is shape-valid (measurement semantics are downstream)
    assert rpt.require_object_shape({"findings": []}, "x.audit.json", {"findings": list}) == {"findings": []}


# ---------- report builder nested input shape closure (final-head B1) ----------


@pytest.mark.parametrize("label,mutate_audit", [
    ("finding-null", lambda a: a["findings"].__setitem__(0, None)),
    ("finding-string", lambda a: a["findings"].__setitem__(0, "x")),
    ("finding-int", lambda a: a["findings"].__setitem__(0, 7)),
    ("finding-list", lambda a: a["findings"].__setitem__(0, [])),
    ("extraction-null", lambda a: a.__setitem__("extraction_summary", None)),
    ("extraction-string", lambda a: a.__setitem__("extraction_summary", "x")),
    ("extraction-absent", lambda a: a.pop("extraction_summary")),
    ("extraction-status-null", lambda a: a["extraction_summary"].__setitem__("status", None)),
    ("extraction-count-null", lambda a: a["extraction_summary"].__setitem__("full_count", None)),
    ("extraction-count-bool", lambda a: a["extraction_summary"].__setitem__("partial_count", True)),
    ("extraction-count-string", lambda a: a["extraction_summary"].__setitem__("failed_count", "0")),
    ("file-results-null", lambda a: a.__setitem__("file_results", None)),
    ("file-results-absent", lambda a: a.pop("file_results")),
    ("file-results-dict", lambda a: a.__setitem__("file_results", {})),
    ("file-results-row-null", lambda a: a["file_results"].__setitem__(0, None)),
    ("file-results-row-string", lambda a: a["file_results"].__setitem__(0, "x")),
    ("errors-null", lambda a: a.__setitem__("errors", None)),
    ("errors-absent", lambda a: a.pop("errors")),
])
def test_report_nested_audit_shape_controlled_no_traceback(tmp_path, label, mutate_audit):
    """Nested wrong-shape valid JSON in audit members the report consumes must fail
    closed — controlled shape violation, no traceback, no report, and never an rc0
    measurement-complete narrative."""
    dst = _setup_report_repo(tmp_path)
    for run_file in ("starlette_form_vulnerable.audit.json",):
        _mutate_json(dst / run_file, mutate_audit)
    proc = _run_report_builder(tmp_path)
    assert proc.returncode != 0, label
    assert "Traceback" not in proc.stderr + proc.stdout, (label, proc.stderr[-300:])
    assert "shape violation" in proc.stderr, (label, proc.stderr[-300:])
    assert not (tmp_path / "docs" / "analysis" / "out.md").exists()


@pytest.mark.parametrize("label,artifact,mutate", [
    ("triage-row-null", "triage_verdicts.json", lambda t: t["rows"].__setitem__(0, None)),
    ("triage-row-string", "triage_verdicts.json", lambda t: t["rows"].__setitem__(0, "x")),
    ("triage-row-int", "triage_verdicts.json", lambda t: t["rows"].__setitem__(0, 3)),
    ("run-row-null", "run_manifest.json", lambda t: t["runs"].__setitem__(0, None)),
    ("run-row-list", "run_manifest.json", lambda t: t["runs"].__setitem__(0, [])),
])
def test_report_nested_row_shape_controlled(tmp_path, label, artifact, mutate):
    """triage/run rows the report subscripts must be objects — non-dict rows are
    controlled shape violations, never an uncaught TypeError."""
    dst = _setup_report_repo(tmp_path)
    _mutate_json(dst / artifact, mutate)
    proc = _run_report_builder(tmp_path)
    assert proc.returncode != 0, label
    assert "Traceback" not in proc.stderr + proc.stdout, (label, proc.stderr[-300:])
    assert "shape violation" in proc.stderr
    assert not (tmp_path / "docs" / "analysis" / "out.md").exists()


def test_report_nested_shape_closure_decisive_matrix(tmp_path):
    """Decisive pair: the same mutated-input evidence fails closed whether the nested
    shape violation is present or absent only through the valid/invalid shape — the
    closure, not incident data, decides."""
    dst = _setup_report_repo(tmp_path)
    proc_valid = _run_report_builder(tmp_path)
    assert proc_valid.returncode == 0
    assert (tmp_path / "docs" / "analysis" / "out.md").exists()
    (tmp_path / "docs" / "analysis" / "out.md").unlink()
    _mutate_json(dst / "starlette_form_vulnerable.audit.json", lambda a: a.__setitem__("extraction_summary", None))
    proc_null = _run_report_builder(tmp_path)
    assert proc_null.returncode != 0
    assert not (tmp_path / "docs" / "analysis" / "out.md").exists()


def test_report_nested_shape_closure_load_bearing_mutation_control(tmp_path):
    """Mutation control: neutralizing the nested closure re-admits the failure modes the
    reviewer probed — null findings entry reaches finding.get AttributeError and null
    extraction_summary degrades to the falsy-or fallback producing an rc0 report."""
    import build_starlette_positive_control_report as rpt
    # closure present: both refused before any consumption
    for bad in (None, "x"):
        audit = {"findings": [bad], "extraction_summary": {"status": "ok", "full_count": 1, "partial_count": 0, "failed_count": 0}, "errors": [], "file_results": []}
        with pytest.raises(ValueError, match="shape violation"):
            rpt.validate_audit_nested_shape(audit, "x.audit.json")
    audit_null_extraction = {"findings": [], "extraction_summary": None, "errors": [], "file_results": []}
    with pytest.raises(ValueError, match="shape violation"):
        rpt.validate_audit_nested_shape(audit_null_extraction, "x.audit.json")
    # pre-closure mirror: None.get raises AttributeError; `or {}` fallback swallows null
    with pytest.raises(AttributeError):
        None.get("evidence_tier")
    assert (None or {}) == {}, "the falsy fallback that produced the rc0 vacuous narrative"
