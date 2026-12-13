#!/usr/bin/env python3
"""Tests for the Werkzeug positive-control adjudication validator (PR-W3).

These tests exercise schema/binding machinery only. Fabricated verdict sheets
use obviously synthetic test identifiers inside disposable tmp directories and
are never evidence; they exist to verify that the validator accepts valid
shapes and rejects invalid ones. No test manufactures human adjudication in
the real cohort, and no test executes the audit or target code.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import evidence_containment as ec  # noqa: E402
import werkzeug_positive_control_adjudication as adj  # noqa: E402
from validate_werkzeug_positive_control_adjudication import (  # noqa: E402
    VALIDATION_SCHEMA,
    report_bytes,
    validate,
    write_bytes_once_or_identical,
)

EVIDENCE = ROOT / "proofs/oss_positive_control_werkzeug_multipart_limit"
PACKET_DIR = ROOT / "proofs/werkzeug_positive_control_adjudication"
VALIDATOR = ROOT / "scripts/validate_werkzeug_positive_control_adjudication.py"


def copy_evidence(tmp_path: Path) -> Path:
    dest = tmp_path / "evidence"
    shutil.copytree(EVIDENCE, dest)
    return dest


def decided_template(evidence_root: Path) -> dict:
    """Test-only fully shaped filled sheet inside tmp dirs; never cohort evidence."""
    doc = adj.build_empty_template(evidence_root)
    for row in doc["rows"]:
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


def write_json(path: Path, doc) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(adj.canonical_bytes(doc))
    return path


def validate_doc(tmp_path: Path, doc) -> list[str]:
    path = write_json(tmp_path / "adjudication.json", doc)
    return validate(path, EVIDENCE)["problems"]


# ---------- valid baseline nonvacuity ----------


def test_committed_template_validates_valid_pending():
    result = validate(PACKET_DIR / "adjudication-template.v0.json", EVIDENCE)
    assert result["outcome"] == "valid", result["problems"]
    assert result["completeness"] == "pending_independent_human"
    assert result["problems"] == []
    assert result["schema"] == VALIDATION_SCHEMA


def test_valid_filled_sheet_accepted(tmp_path):
    problems = validate_doc(tmp_path, decided_template(EVIDENCE))
    assert problems == []


def test_filled_sheet_completeness_complete(tmp_path):
    doc = decided_template(EVIDENCE)
    rows = adj.derive_packet_rows(EVIDENCE)
    assert adj.adjudication_completeness(doc, rows) == "complete"


def test_validator_cli_strict_json_stdout_exit_zero():
    result = subprocess.run(
        [sys.executable, str(VALIDATOR), str(PACKET_DIR / "adjudication-template.v0.json")],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    report = json.loads(result.stdout)  # strict parse of single-line stdout
    assert report["outcome"] == "valid"
    assert set(report) == {"schema", "artifact", "outcome", "completeness", "problems", "boundary"}


def test_werkzeug_shape_has_no_amendment_key_and_template_omits_it():
    doc = adj.build_empty_template(EVIDENCE)
    assert "amendment" not in doc
    assert "amendment" not in adj.TEMPLATE_TOP_KEYS
    assert len(adj.TEMPLATE_TOP_KEYS) == 10


# ---------- amendment injection rejection ----------


@pytest.mark.parametrize("injected", [None, "docs/analysis/some-doc.md"])
def test_amendment_key_injection_rejected(tmp_path, injected):
    doc = adj.build_empty_template(EVIDENCE)
    doc["amendment"] = injected
    problems = validate_doc(tmp_path, doc)
    assert any("top-level key set mismatch" in p for p in problems)


# ---------- row binding: missing/extra/order ----------


def test_missing_row_rejected(tmp_path):
    doc = adj.build_empty_template(EVIDENCE)
    doc["rows"] = doc["rows"][1:]
    problems = validate_doc(tmp_path, doc)
    assert any("missing" in p or "row ids" in p for p in problems)


def test_extra_row_rejected(tmp_path):
    doc = adj.build_empty_template(EVIDENCE)
    extra = dict(doc["rows"][0])
    extra["row_id"] = "werkzeug_multipart_vulnerable/999"
    doc["rows"].append(extra)
    problems = validate_doc(tmp_path, doc)
    assert any("does not bind any pinned machine finding" in p or "row ids" in p for p in problems)


def test_duplicate_row_rejected(tmp_path):
    doc = adj.build_empty_template(EVIDENCE)
    doc["rows"].append(dict(doc["rows"][0]))
    problems = validate_doc(tmp_path, doc)
    assert any("duplicate row id" in p for p in problems)


def test_row_order_permutation_accepted(tmp_path):
    """Row order is not part of the contract — set-closure binding only."""
    doc = decided_template(EVIDENCE)
    doc["rows"] = list(reversed(doc["rows"]))
    assert validate_doc(tmp_path, doc) == []


def test_row_keyset_mismatch_rejected(tmp_path):
    doc = adj.build_empty_template(EVIDENCE)
    doc["rows"][0]["unexpected"] = 1
    problems = validate_doc(tmp_path, doc)
    assert any("key set mismatch" in p for p in problems)


# ---------- digest binding ----------


def test_target_manifest_digest_mismatch_rejected(tmp_path):
    doc = adj.build_empty_template(EVIDENCE)
    doc["target_manifest_sha256"] = "0" * 64
    problems = validate_doc(tmp_path, doc)
    assert any("target_manifest_sha256" in p for p in problems)


def test_triage_digest_mismatch_rejected(tmp_path):
    doc = adj.build_empty_template(EVIDENCE)
    doc["triage_verdicts_sha256"] = "0" * 64
    problems = validate_doc(tmp_path, doc)
    assert any("triage_verdicts_sha256" in p for p in problems)


def test_live_digest_binding_invalidates_after_evidence_mutation(tmp_path):
    dest = copy_evidence(tmp_path)
    doc = decided_template(dest)
    path = write_json(tmp_path / "adjudication.json", doc)
    assert validate(path, dest)["outcome"] == "valid"
    triage_path = dest / "triage_verdicts.json"
    triage_path.write_bytes(triage_path.read_bytes() + b"\n")  # parseable, digest changed
    result = validate(path, dest)
    assert result["outcome"] == "invalid"
    assert any("triage_verdicts_sha256" in p for p in result["problems"])


def test_sheet_template_bytes_mismatch_binding(tmp_path):
    """A row fingerprint not matching the pinned audit finding is rejected — sheet contents must bind pinned bytes."""
    doc = adj.build_empty_template(EVIDENCE)
    doc["rows"][0]["fingerprint"] = "tampered-fingerprint"
    problems = validate_doc(tmp_path, doc)
    assert any("fingerprint" in p for p in problems)


# ---------- candidate/required scope semantics ----------


def test_packet_row_inventory_and_scope_exact():
    rows = adj.derive_packet_rows(EVIDENCE)
    assert len(rows) == 28
    scopes = [adj.adjudication_scope(row["bucket"], row["candidate_match"]) for row in rows]
    required = [row["row_id"] for row, scope in zip(rows, scopes) if scope == "required"]
    assert len(required) == 4
    assert sum(1 for row in rows if row.get("candidate_match")) == 0


def test_candidate_decision_on_non_candidate_row_rejected(tmp_path):
    """No candidate rows exist in this cohort; candidate decisions are always invalid."""
    doc = decided_template(EVIDENCE)
    doc["rows"][0]["decision"] = "positive_control_true_positive"
    problems = validate_doc(tmp_path, doc)
    assert any("not a positive-control candidate" in p for p in problems)


def test_non_candidate_decisions_accepted_on_all_rows(tmp_path):
    """With zero candidate rows, non-candidate decisions are valid everywhere — nonvacuity."""
    doc = decided_template(EVIDENCE)  # all false_positive
    assert validate_doc(tmp_path, doc) == []
    doc2 = decided_template(EVIDENCE)
    for row in doc2["rows"]:
        row["decision"] = "unrelated_true_defect"
    assert validate_doc(tmp_path, doc2) == []


def test_pending_rows_do_not_manufacture_completion(tmp_path):
    doc = adj.build_empty_template(EVIDENCE)  # every row pending
    rows = adj.derive_packet_rows(EVIDENCE)
    assert adj.adjudication_completeness(doc, rows) == "pending_independent_human"


def test_partial_completion_when_only_some_rows_decided(tmp_path):
    doc = adj.build_empty_template(EVIDENCE)
    row = doc["rows"][0]
    row["decision"] = "false_positive"
    row["rationale"] = "test-only rationale"
    row["source_lines"] = [1]
    doc["adjudicator"] = "reviewer-test-pseudonym-1"
    doc["adjudicated_at_utc"] = "2026-12-12T00:00:00Z"
    doc["independence_declarations"] = {
        "not_machine_output_producer": True,
        "not_target_selector": True,
        "not_audit_implementation_author": True,
    }
    rows = adj.derive_packet_rows(EVIDENCE)
    assert adj.adjudication_completeness(doc, rows) == "partial"


# ---------- decision vocabulary / no-invention ----------


def test_decision_outside_vocabulary_rejected(tmp_path):
    for bad in ("needs_more_context", "uncertain", "true_positive", "approved"):
        doc = decided_template(EVIDENCE)
        doc["rows"][0]["decision"] = bad
        problems = validate_doc(tmp_path, doc)
        assert any("outside the pre-registered vocabulary" in p for p in problems), bad


def test_decided_row_requires_rationale_and_source_lines(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["rows"][0]["rationale"] = ""
    problems = validate_doc(tmp_path, doc)
    assert any("rationale" in p for p in problems)
    doc = decided_template(EVIDENCE)
    doc["rows"][0]["source_lines"] = []
    problems = validate_doc(tmp_path, doc)
    assert any("source line" in p for p in problems)


# ---------- pseudonym scan / independence / conflict ----------


def test_automated_adjudicator_identity_rejected(tmp_path):
    for bad in ("mumei-bot", "automated review pipeline", "LLM-assisted-review"):
        doc = decided_template(EVIDENCE)
        doc["adjudicator"] = bad
        problems = validate_doc(tmp_path, doc)
        assert problems, bad


def test_independence_declarations_must_be_exactly_true(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["independence_declarations"]["not_machine_output_producer"] = 1  # truthy, not True
    problems = validate_doc(tmp_path, doc)
    assert any("independence" in p for p in problems)


def test_conflict_of_interest_string_accepted_null_accepted(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["conflict_of_interest"] = "test-only declared conflict note"
    assert validate_doc(tmp_path, doc) == []
    doc = decided_template(EVIDENCE)
    doc["conflict_of_interest"] = None
    assert validate_doc(tmp_path, doc) == []


# ---------- strict JSON ----------


def test_duplicate_keys_rejected(tmp_path):
    doc = decided_template(EVIDENCE)
    raw = adj.canonical_bytes(doc)
    # inject a duplicate key at top level
    raw = raw.replace(b'"cohort"', b'"schema": "dup", "cohort"', 1)
    path = tmp_path / "adjudication.json"
    path.write_bytes(raw)
    result = validate(path, EVIDENCE)
    assert result["outcome"] == "invalid"
    assert any("strict JSON parse failure" in p for p in result["problems"])


def test_nan_constant_rejected(tmp_path):
    doc = decided_template(EVIDENCE)
    raw = adj.canonical_bytes(doc).replace(b'"conflict_of_interest": null', b'"conflict_of_interest": NaN', 1)
    path = tmp_path / "adjudication.json"
    path.write_bytes(raw)
    result = validate(path, EVIDENCE)
    assert result["outcome"] == "invalid"
    assert any("strict JSON parse failure" in p for p in result["problems"])


def test_float_overflow_rejected_at_parse(tmp_path):
    doc = decided_template(EVIDENCE)
    raw = adj.canonical_bytes(doc).replace(b'"conflict_of_interest": null', b'"conflict_of_interest": 1e999', 1)
    path = tmp_path / "adjudication.json"
    path.write_bytes(raw)
    result = validate(path, EVIDENCE)
    assert result["outcome"] == "invalid"
    assert any("strict JSON parse failure" in p for p in result["problems"])
    # finite floats parse normally
    assert adj.strict_loads(b'{"x":1e308}')["x"] == 1e308


# ---------- type/bool matrix ----------


def test_row_type_matrix_rejected(tmp_path):
    cases = [
        ("finding_index", True, "finding_index is not an integer"),
        ("finding_index", 1.0, "finding_index is not an integer"),
        ("rationale", ["x"], "rationale is not a string"),
        ("source_lines", "not-a-list", "source_lines is not a list of positive integers"),
        ("decision", 7, "decision is not a string"),
    ]
    for key, bad_value, fragment in cases:
        doc = decided_template(EVIDENCE)
        doc["rows"][0][key] = bad_value
        problems = validate_doc(tmp_path, doc)
        assert any(fragment in p for p in problems), (key, bad_value, problems)


def test_source_lines_bool_zero_negative_float_rejected(tmp_path):
    for bad_lines in ([True], [0], [-1], [1.0], ["1"]):
        doc = adj.build_empty_template(EVIDENCE)  # pending rows — constraint still applies
        doc["rows"][0]["source_lines"] = bad_lines
        problems = validate_doc(tmp_path, doc)
        assert any("source_lines is not a list of positive integers" in p for p in problems), bad_lines
    doc = adj.build_empty_template(EVIDENCE)
    doc["rows"][0]["source_lines"] = [1]
    path = write_json(tmp_path / "adjudication.json", doc)
    assert validate(path, EVIDENCE)["outcome"] == "valid"


# ---------- artifact file closure ----------


def test_symlink_artifact_rejected(tmp_path):
    doc = decided_template(EVIDENCE)
    real = write_json(tmp_path / "real.json", doc)
    link = tmp_path / "link.json"
    link.symlink_to(real)
    result = validate(link, EVIDENCE)
    assert result["outcome"] == "invalid"
    assert any("symlink" in p for p in result["problems"])


def test_absent_artifact_rejected(tmp_path):
    result = validate(tmp_path / "nonexistent.json", EVIDENCE)
    assert result["outcome"] == "invalid"
    assert any("absent" in p for p in result["problems"])


def test_machine_artifact_aliasing_rejected(tmp_path):
    """Using a pinned machine artifact as the adjudication sheet is rejected."""
    result = validate(EVIDENCE / "triage_verdicts.json", EVIDENCE)
    assert result["outcome"] == "invalid"
    assert any("alias" in p or "overwrite" in p for p in result["problems"]) or result["problems"]


# ---------- write containment (--out) ----------


def test_out_write_byte_identity_and_write_once(tmp_path):
    artifact = write_json(tmp_path / "adjudication.json", decided_template(EVIDENCE))
    out = tmp_path / "report.json"
    proc = subprocess.run(
        [sys.executable, str(VALIDATOR), str(artifact), "--out", str(out)],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    written = out.read_bytes()
    # byte identity: written bytes equal stdout bytes exactly (single line + newline)
    assert written == (proc.stdout).encode("utf-8")
    assert written == report_bytes(json.loads(proc.stdout))
    # write-once-or-identical: identical regeneration tolerated, differing refused
    assert write_bytes_once_or_identical(out, written) == "identical"
    with pytest.raises(SystemExit):
        write_bytes_once_or_identical(out, written + b"x")


def test_out_write_refuses_symlink(tmp_path):
    artifact = write_json(tmp_path / "adjudication.json", decided_template(EVIDENCE))
    victim = tmp_path / "victim.json"
    victim.write_bytes(b"pre-existing")
    link = tmp_path / "link-report.json"
    link.symlink_to(victim)
    proc = subprocess.run(
        [sys.executable, str(VALIDATOR), str(artifact), "--out", str(link)],
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0
    # victim bytes unchanged — the symlink is never followed
    assert victim.read_bytes() == b"pre-existing"


def test_out_write_refuses_differing_overwrite_and_siblings_unchanged(tmp_path):
    artifact = write_json(tmp_path / "adjudication.json", decided_template(EVIDENCE))
    out = tmp_path / "report.json"
    sibling = tmp_path / "sibling.json"
    sibling.write_bytes(b"sibling-bytes")
    out.write_bytes(b"differing-existing")
    proc = subprocess.run(
        [sys.executable, str(VALIDATOR), str(artifact), "--out", str(out)],
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0
    assert out.read_bytes() == b"differing-existing"  # never overwritten
    assert sibling.read_bytes() == b"sibling-bytes"  # sibling unchanged


def test_out_write_no_partial_write_on_invalid_artifact(tmp_path):
    """verify-first: even for invalid artifacts the report — when written — is complete byte-identical bytes."""
    doc = decided_template(EVIDENCE)
    doc["rows"][0]["fingerprint"] = "tampered"
    artifact = write_json(tmp_path / "adjudication.json", doc)
    out = tmp_path / "report.json"
    proc = subprocess.run(
        [sys.executable, str(VALIDATOR), str(artifact), "--out", str(out)],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 1
    # report still written after validation completed, byte-identical to stdout, never partial
    assert out.read_bytes() == proc.stdout.encode("utf-8")
    report = json.loads(out.read_bytes())
    assert report["outcome"] == "invalid"
    assert report["problems"]


def test_out_write_refuses_nonregular_target(tmp_path):
    import os
    artifact = write_json(tmp_path / "adjudication.json", decided_template(EVIDENCE))
    fifo = tmp_path / "fifo-report"
    os.mkfifo(fifo)
    # a FIFO already exists at the target — atomic_write_bytes refuses since it exists
    proc = subprocess.run(
        [sys.executable, str(VALIDATOR), str(artifact), "--out", str(fifo)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode != 0  # must refuse rather than hang or write


# ---------- registry additive exact ----------


def test_validation_schema_registry_entry_exact():
    registry = json.loads((ROOT / "schemas" / "registry.json").read_text())
    entries = {e["id"]: e for e in registry["entries"]}
    entry = entries.get(VALIDATION_SCHEMA)
    assert entry is not None, "validation schema must be registered"
    assert entry["status"] == "active"
    assert entry["owner"] == ["scripts/validate_werkzeug_positive_control_adjudication.py"]


def test_out_write_inside_evidence_root_refused(tmp_path):
    """The report path must never land inside the closed evidence root."""
    artifact = write_json(tmp_path / "adjudication.json", decided_template(EVIDENCE))
    inside = tmp_path / "evidence" / "report.json"
    shutil.copytree(EVIDENCE, tmp_path / "evidence")
    proc = subprocess.run(
        [sys.executable, str(VALIDATOR), str(artifact), "--evidence-root", str(tmp_path / "evidence"), "--out", str(inside)],
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0
    assert "containment" in proc.stderr or "containment" in proc.stdout
    assert not inside.exists()


def test_out_write_refuses_symlink_component_in_parent(tmp_path):
    artifact = write_json(tmp_path / "adjudication.json", decided_template(EVIDENCE))
    realdir = tmp_path / "realdir"
    realdir.mkdir()
    linkdir = tmp_path / "linkdir"
    linkdir.symlink_to(realdir)
    out = linkdir / "report.json"
    proc = subprocess.run(
        [sys.executable, str(VALIDATOR), str(artifact), "--out", str(out)],
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0
    assert not out.exists()
    assert not (realdir / "report.json").exists()


# ---------- wrong-shape pinned evidence controlled invalid (B1 validator side) ----------

import shutil as shutil  # noqa: E402


@pytest.mark.parametrize("content,label,target", [
    (b"null", "manifest-null", "target_manifest.json"),
    (b"[]", "manifest-list", "target_manifest.json"),
    (b"{}", "manifest-empty-object", "target_manifest.json"),
    (b"null", "audit-null", "werkzeug_multipart_vulnerable.audit.json"),
    (b"[]", "audit-list", "werkzeug_multipart_patched.audit.json"),
    (b"null", "triage-null", "triage_verdicts.json"),
    (b"[]", "triage-list", "triage_verdicts.json"),
])
def test_validator_wrong_shape_pinned_evidence_controlled(tmp_path, content, label, target):
    """Validator-side fail-closed closure: wrong-shape but valid-JSON pinned
    evidence is a controlled invalid outcome — never an uncaught traceback
    and never a pass."""
    ev = tmp_path / f"ev-{label}"
    shutil.copytree(EVIDENCE, ev)
    (ev / target).write_bytes(content)
    sheet = tmp_path / f"sheet-{label}.json"
    shutil.copy(ROOT / "proofs/werkzeug_positive_control_adjudication/adjudication-template.v0.json", sheet)
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/validate_werkzeug_positive_control_adjudication.py"),
         str(sheet), "--evidence-root", str(ev)],
        capture_output=True, text=True,
    )
    assert result.returncode == 1, label
    assert "Traceback" not in result.stderr, label
    doc = json.loads(result.stdout)
    assert doc["outcome"] == "invalid", label
