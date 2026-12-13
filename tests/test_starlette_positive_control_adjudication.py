#!/usr/bin/env python3
"""Tests for the Starlette positive-control adjudication packet machinery.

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

import starlette_positive_control_adjudication as adj  # noqa: E402
from build_starlette_positive_control_adjudication_packet import (  # noqa: E402
    PACKET_NAME,
    TEMPLATE_NAME,
    write_bytes_once_or_identical,
)
from validate_starlette_positive_control_adjudication import validate  # noqa: E402
from build_starlette_positive_control_closeout_report import build_closeout  # noqa: E402

EVIDENCE = ROOT / "proofs/oss_positive_control_starlette_form_limit"
PACKET_DIR = ROOT / "proofs/starlette_positive_control_adjudication"
CLOSEOUT_DOC = ROOT / "docs/analysis/2026-12-12-starlette-positive-control-closeout.md"
RUNS = ("starlette_form_vulnerable", "starlette_form_patched")


def copy_evidence(tmp_path: Path) -> Path:
    dest = tmp_path / "evidence"
    shutil.copytree(EVIDENCE, dest)
    return dest


def decided_template(evidence_root: Path, row_ids: list[str] | None = None) -> dict:
    """Test-only fully shaped filled sheet inside tmp dirs; never cohort evidence."""
    doc = adj.build_empty_template(evidence_root)
    target_ids = set(row_ids or [row["row_id"] for row in doc["rows"]])
    for row in doc["rows"]:
        if row["row_id"] in target_ids:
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


# ---------- packet generation ----------


def test_packet_schema_and_determinism():
    packet = adj.build_packet(EVIDENCE)
    assert packet["schema"] == adj.SCHEMA_PACKET
    assert packet["cohort"] == adj.COHORT
    assert adj.canonical_bytes(packet) == adj.canonical_bytes(adj.build_packet(EVIDENCE))


def test_committed_packet_matches_regeneration():
    regenerated = adj.canonical_bytes(adj.build_packet(EVIDENCE))
    assert (PACKET_DIR / PACKET_NAME).read_bytes() == regenerated


def test_committed_template_matches_regeneration():
    regenerated = adj.canonical_bytes(adj.build_empty_template(EVIDENCE))
    assert (PACKET_DIR / TEMPLATE_NAME).read_bytes() == regenerated


def test_packet_row_inventory_and_scope():
    packet = adj.build_packet(EVIDENCE)
    rows = packet["rows"]
    assert len(rows) == 37
    required = packet["scope"]["required_row_ids"]
    optional = packet["scope"]["optional_row_ids"]
    assert len(required) == 4
    assert len(optional) == 33
    assert set(required) | set(optional) == {row["row_id"] for row in rows}
    assert not set(required) & set(optional)
    for row in rows:
        assert (row["adjudication_scope"] == "required") == (row["row_id"] in required)


def test_packet_no_candidates_and_no_truth_claims():
    packet = adj.build_packet(EVIDENCE)
    assert not any(row["candidate_match"] for row in packet["rows"])
    assert all(row["bucket"] not in {"positive_control_true_positive", "positive_control_candidate_refuted", "false_positive", "unrelated_true_defect"} for row in packet["rows"])
    assert "not confirmed true positives" in packet["boundary"]
    assert "never required" in packet["scope"]["explanation"] or "not required" in packet["scope"]["explanation"]


def test_packet_required_row_fields():
    packet = adj.build_packet(EVIDENCE)
    for row in packet["rows"]:
        for key in (
            "row_id",
            "fingerprint",
            "file_artifact_path",
            "function",
            "bucket",
            "evidence_tier",
            "verification_basis",
            "candidate_match",
            "input_file_sha256",
            "run_side",
            "line",
            "source_snippet",
        ):
            assert key in row, key
        assert adj.SHA256_RE.match(row["fingerprint"])
        assert adj.SHA256_RE.match(row["input_file_sha256"])
        assert row["run_side"] in ("vulnerable", "patched")
        assert row["file_artifact_path"].startswith(f"inputs/{row['run_side']}/starlette/")


def test_packet_embeds_pinned_source():
    packet = adj.build_packet(EVIDENCE)
    sources = {row["artifact_path"]: row for row in packet["source_files"]}
    assert len(sources) == 4
    expected = {
        "inputs/vulnerable/starlette/formparsers.py": ("02ce7ad4d0c090cedc6fda32a8efe2b14bd40c24eba92f70aa9be7979a8606dc", 11143),
        "inputs/vulnerable/starlette/requests.py": ("8ff5749426520d23b0ed5960ff591bcca59c32c3b2a4cf3543578a968b0b35f6", 12303),
        "inputs/patched/starlette/formparsers.py": ("748b5a89cb7ab2a54b994b3cd9d96db0b5250f33c0481a193c807cc722257ec6", 12079),
        "inputs/patched/starlette/requests.py": ("8691b01ae49ecfa085fe6419343678f73b77c92fc63a411106a77d8e9bf0ac44", 12708),
    }
    for rel, (digest, size) in expected.items():
        assert sources[rel]["sha256"] == digest
        assert sources[rel]["bytes"] == size
        assert len(sources[rel]["text"]) > 0


def test_packet_generated_from_digests_match_evidence():
    packet = adj.build_packet(EVIDENCE)
    assert packet["generated_from"]["triage_verdicts_sha256"] == adj.sha256_file(EVIDENCE / "triage_verdicts.json")
    assert packet["generated_from"]["target_manifest_sha256"] == (
        "346c4d5e6ed5da701a49ef198eb0ff11d9ea49298538cc620782b13ea200664f"
    )


def test_snippet_present_for_lined_findings():
    packet = adj.build_packet(EVIDENCE)
    lined = [row for row in packet["rows"] if row["line"] is not None]
    assert lined, "expected some findings to carry line numbers"
    for row in lined:
        assert row["source_snippet"] is not None
        snippet = row["source_snippet"]
        assert snippet["start_line"] <= row["line"] <= snippet["end_line"]
        assert len(snippet["lines"]) == snippet["end_line"] - snippet["start_line"] + 1


def test_fingerprint_binding_detects_audit_mutation(tmp_path):
    evidence = copy_evidence(tmp_path)
    audit_path = evidence / "starlette_form_vulnerable.audit.json"
    audit = json.loads(audit_path.read_text())
    audit["findings"][0]["fingerprint"] = "0" * 64
    audit_path.write_text(json.dumps(audit))
    with pytest.raises(ValueError, match="fingerprint mismatch"):
        adj.derive_packet_rows(evidence)


def test_input_pin_enforcement_detects_mutation(tmp_path):
    evidence = copy_evidence(tmp_path)
    target = evidence / "inputs/vulnerable/starlette/requests.py"
    target.write_bytes(target.read_bytes() + b"\n# tampered\n")
    with pytest.raises(ValueError, match="pinned input verification failed"):
        adj.derive_packet_rows(evidence)


def test_missing_evidence_fails(tmp_path):
    evidence = copy_evidence(tmp_path)
    (evidence / "triage_verdicts.json").unlink()
    with pytest.raises((ValueError, FileNotFoundError, OSError)):
        adj.derive_packet_rows(evidence)


def test_write_bytes_once_or_identical(tmp_path):
    path = tmp_path / "out.json"
    assert write_bytes_once_or_identical(path, b"one") == "written"
    assert write_bytes_once_or_identical(path, b"one") == "identical"
    with pytest.raises(SystemExit):
        write_bytes_once_or_identical(path, b"two")


def test_write_bytes_refuses_symlink(tmp_path):
    target = tmp_path / "target"
    target.write_bytes(b"x")
    link = tmp_path / "link"
    link.symlink_to(target)
    with pytest.raises(SystemExit):
        write_bytes_once_or_identical(link, b"x")


def test_builder_cli_end_to_end(tmp_path):
    out = tmp_path / "out"
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/build_starlette_positive_control_adjudication_packet.py"),
            "--output-dir",
            str(out),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert (out / PACKET_NAME).is_file()
    assert (out / TEMPLATE_NAME).is_file()


# ---------- empty template ----------


def test_template_is_empty_and_valid():
    template = adj.build_empty_template(EVIDENCE)
    assert template["adjudicator"] is None
    assert template["adjudicated_at_utc"] is None
    assert all(value is None for value in template["independence_declarations"].values())
    assert all(row["decision"] == "pending" for row in template["rows"])
    assert all(row["rationale"] == "" for row in template["rows"])
    assert all(row["source_lines"] == [] for row in template["rows"])
    assert adj.validate_adjudication_document(template, EVIDENCE) == []


def test_template_binds_every_machine_finding_row():
    template = adj.build_empty_template(EVIDENCE)
    triage = adj.strict_load(EVIDENCE / "triage_verdicts.json")
    triage_ids = {f"{row['run_id']}/{row['finding_index']}" for row in triage["rows"]}
    assert {row["row_id"] for row in template["rows"]} == triage_ids
    for row in template["rows"]:
        triage_row = next(r for r in triage["rows"] if f"{r['run_id']}/{r['finding_index']}" == row["row_id"])
        assert row["fingerprint"] == triage_row["fingerprint"]


def test_template_validator_cli_exit_zero():
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/validate_starlette_positive_control_adjudication.py"),
            str(PACKET_DIR / TEMPLATE_NAME),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["outcome"] == "valid"
    assert report["completeness"] == "pending_independent_human"
    assert report["problems"] == []


# ---------- validator rejection matrix ----------


def validate_doc(tmp_path: Path, doc) -> list[str]:
    path = write_json(tmp_path / "adjudication.json", doc)
    return validate(path, EVIDENCE)["problems"]


def test_valid_filled_sheet_accepted_in_tmp(tmp_path):
    doc = decided_template(EVIDENCE)
    problems = validate_doc(tmp_path, doc)
    assert problems == []


def test_filled_sheet_completeness_states(tmp_path):
    doc = decided_template(EVIDENCE)
    rows = adj.derive_packet_rows(EVIDENCE)
    assert adj.adjudication_completeness(doc, rows) == "complete"

    partial = decided_template(EVIDENCE, row_ids=["starlette_form_vulnerable/7"])
    assert adj.adjudication_completeness(partial, rows) == "partial"

    empty = adj.build_empty_template(EVIDENCE)
    assert adj.adjudication_completeness(empty, rows) == "pending_independent_human"


@pytest.mark.parametrize("bad_actor", ["devin-bot", "gpt-reviewer", "llm-judge", "claude-1", "auto reviewer", "synthetic-human", "ai"])
def test_automated_adjudicator_rejected(tmp_path, bad_actor):
    doc = decided_template(EVIDENCE)
    doc["adjudicator"] = bad_actor
    problems = validate_doc(tmp_path, doc)
    assert any("automated" in problem for problem in problems), problems


def test_candidate_decision_on_noncandidate_row_rejected(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["rows"][0]["decision"] = "positive_control_true_positive"
    problems = validate_doc(tmp_path, doc)
    assert any("not a positive-control candidate" in problem for problem in problems)


def test_unknown_decision_rejected(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["rows"][0]["decision"] = "true_positive"
    problems = validate_doc(tmp_path, doc)
    assert any("outside the pre-registered vocabulary" in problem for problem in problems)


def test_decided_row_requires_rationale(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["rows"][0]["rationale"] = "  "
    problems = validate_doc(tmp_path, doc)
    assert any("non-empty rationale" in problem for problem in problems)


@pytest.mark.parametrize("source_lines", [[], None, "1", [0], [-1], [1.5], [True], []])
def test_decided_row_requires_integer_source_lines(tmp_path, source_lines):
    doc = decided_template(EVIDENCE)
    doc["rows"][0]["source_lines"] = source_lines
    problems = validate_doc(tmp_path, doc)
    assert any("source line" in problem for problem in problems), problems


def test_missing_independence_declaration_rejected(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["independence_declarations"]["not_target_selector"] = None
    problems = validate_doc(tmp_path, doc)
    assert any("not_target_selector" in problem for problem in problems)


def test_independence_declarations_keyset_rejected(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["independence_declarations"]["extra_key"] = True
    problems = validate_doc(tmp_path, doc)
    assert any("independence_declarations key set mismatch" in problem for problem in problems)


@pytest.mark.parametrize("bad_ts", ["2026-12-12", "2026-12-12T00:00:00+00:00", "not-a-time", 0, None])
def test_bad_timestamp_rejected(tmp_path, bad_ts):
    doc = decided_template(EVIDENCE)
    doc["adjudicated_at_utc"] = bad_ts
    problems = validate_doc(tmp_path, doc)
    assert any("timestamp" in problem for problem in problems)


def test_missing_adjudicator_with_decisions_rejected(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["adjudicator"] = None
    problems = validate_doc(tmp_path, doc)
    assert any("pseudonymous adjudicator" in problem for problem in problems)


def test_adjudicator_without_decisions_rejected(tmp_path):
    doc = adj.build_empty_template(EVIDENCE)
    doc["adjudicator"] = "reviewer-test-pseudonym-1"
    problems = validate_doc(tmp_path, doc)
    assert any("no decided rows" in problem for problem in problems)


def test_tampered_triage_binding_rejected(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["triage_verdicts_sha256"] = "0" * 64
    problems = validate_doc(tmp_path, doc)
    assert any("triage_verdicts_sha256" in problem for problem in problems)


def test_tampered_target_binding_rejected(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["target_manifest_sha256"] = "0" * 64
    problems = validate_doc(tmp_path, doc)
    assert any("target_manifest_sha256" in problem for problem in problems)


def test_duplicate_row_rejected(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["rows"].append(dict(doc["rows"][0]))
    problems = validate_doc(tmp_path, doc)
    assert any("duplicate row id" in problem for problem in problems)


def test_missing_row_rejected(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["rows"] = doc["rows"][1:]
    problems = validate_doc(tmp_path, doc)
    assert any("row set does not match" in problem for problem in problems)


def test_unknown_row_rejected(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["rows"][0]["row_id"] = "starlette_form_vulnerable/999"
    problems = validate_doc(tmp_path, doc)
    assert any("does not bind any pinned machine finding" in problem for problem in problems)


def test_fingerprint_tamper_rejected(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["rows"][0]["fingerprint"] = "f" * 64
    problems = validate_doc(tmp_path, doc)
    assert any("fingerprint does not match" in problem for problem in problems)


def test_extra_top_level_key_rejected(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["extra"] = 1
    problems = validate_doc(tmp_path, doc)
    assert any("top-level key set mismatch" in problem for problem in problems)


def test_missing_top_level_key_rejected(tmp_path):
    doc = decided_template(EVIDENCE)
    del doc["boundary"]
    problems = validate_doc(tmp_path, doc)
    assert any("top-level key set mismatch" in problem for problem in problems)


def test_row_keyset_rejected(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["rows"][0]["extra"] = 1
    problems = validate_doc(tmp_path, doc)
    assert any("row key set mismatch" in problem for problem in problems)


def test_boundary_text_tamper_rejected(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["boundary"] = "weakened"
    problems = validate_doc(tmp_path, doc)
    assert any("boundary text mismatch" in problem for problem in problems)


def test_schema_tamper_rejected(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["schema"] = "other"
    problems = validate_doc(tmp_path, doc)
    assert any("schema mismatch" in problem for problem in problems)


def test_duplicate_key_json_rejected(tmp_path):
    template = adj.build_empty_template(EVIDENCE)
    raw = adj.canonical_bytes(template).decode()
    # inject a duplicate top-level key by hand
    injected = raw.replace("{", '{\n  "schema": "duplicate",', 1)
    path = tmp_path / "dup.json"
    path.write_text(injected)
    result = validate(path, EVIDENCE)
    assert result["outcome"] == "invalid"
    assert any("strict JSON parse failure" in problem for problem in result["problems"])


def test_non_finite_json_rejected(tmp_path):
    template = adj.build_empty_template(EVIDENCE)
    doc_rows = template["rows"]
    template["rows"] = doc_rows
    raw = adj.canonical_bytes(template).decode().replace('"finding_index": 0', '"finding_index": NaN', 1)
    path = tmp_path / "nan.json"
    path.write_text(raw)
    result = validate(path, EVIDENCE)
    assert result["outcome"] == "invalid"
    assert any("strict JSON parse failure" in problem for problem in result["problems"])


def test_symlink_artifact_rejected(tmp_path):
    real = write_json(tmp_path / "real.json", adj.build_empty_template(EVIDENCE))
    link = tmp_path / "link.json"
    link.symlink_to(real)
    result = validate(link, EVIDENCE)
    assert any("symlink" in problem for problem in result["problems"])


def test_missing_artifact_rejected(tmp_path):
    result = validate(tmp_path / "absent.json", EVIDENCE)
    assert result["outcome"] == "invalid"
    assert any("absent" in problem for problem in result["problems"])


def test_machine_artifact_aliasing_rejected(tmp_path):
    # An adjudication artifact must never overwrite or alias pinned machine evidence.
    triage_path = EVIDENCE / "triage_verdicts.json"
    result = validate(triage_path, EVIDENCE)
    assert result["outcome"] == "invalid"
    assert any("must not overwrite or alias a pinned machine artifact" in problem for problem in result["problems"])


def test_validator_report_shape(tmp_path):
    path = write_json(tmp_path / "adjudication.json", adj.build_empty_template(EVIDENCE))
    result = validate(path, EVIDENCE)
    assert set(result) == {"schema", "artifact", "outcome", "completeness", "problems", "boundary"}
    assert "never" in result["boundary"]


# ---------- closeout report ----------


def test_closeout_committed_doc_matches_regeneration():
    text = build_closeout(ROOT, EVIDENCE, PACKET_DIR, None)
    assert CLOSEOUT_DOC.read_bytes() == text.encode("utf-8")


def test_closeout_states_pinned():
    text = build_closeout(ROOT, EVIDENCE, PACKET_DIR, None)
    assert "`inconclusive_environment_or_extraction`" in text
    assert "`pending_independent_human`" in text
    assert "final machine-surface state" in text
    assert "no adjudication" in text or "no adjudication outcome" in text


def test_closeout_digest_pins_match_files():
    text = build_closeout(ROOT, EVIDENCE, PACKET_DIR, None)
    for line in text.splitlines():
        if line.startswith("| `") and " | `" in line:
            parts = [part.strip() for part in line.split("|")]
            if len(parts) >= 5 and parts[1].startswith("`"):
                rel = parts[1].strip("`")
                size = int(parts[2])
                digest = parts[3].strip("`")
                path = ROOT / rel
                assert path.is_file(), rel
                raw = path.read_bytes()
                assert len(raw) == size, rel
                assert adj.sha256_bytes(raw) == digest, rel


def test_closeout_scope_counts():
    text = build_closeout(ROOT, EVIDENCE, PACKET_DIR, None)
    assert "| 37 |" in text
    assert "| 4 (vulnerable 2, patched 2) |" in text
    assert "| 33 |" in text
    assert "| 0 |" in text


def test_closeout_non_establishment_boundaries():
    text = build_closeout(ROOT, EVIDENCE, PACKET_DIR, None)
    for phrase in (
        "confirmed detection or confirmed miss",
        "defect truth",
        "exploitability",
        "production acceptance",
        "complete noise surface",
    ):
        assert phrase in text


def test_closeout_check_cli_passes():
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/build_starlette_positive_control_closeout_report.py"), "--check"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr + result.stdout


def test_closeout_invalid_adjudication_not_scored(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text('{"schema": "nonsense"}')
    text = build_closeout(ROOT, EVIDENCE, PACKET_DIR, bad)
    assert "`pending_independent_human`" in text
    assert "not scored" in text


def test_closeout_valid_empty_sheet_stays_pending(tmp_path):
    sheet = write_json(tmp_path / "empty.json", adj.build_empty_template(EVIDENCE))
    text = build_closeout(ROOT, EVIDENCE, PACKET_DIR, sheet)
    assert "`pending_independent_human`" in text


def test_closeout_does_not_modify_evidence():
    before = {path: adj.sha256_file(path) for path in EVIDENCE.rglob("*") if path.is_file()}
    build_closeout(ROOT, EVIDENCE, PACKET_DIR, None)
    adj.build_packet(EVIDENCE)
    adj.build_empty_template(EVIDENCE)
    after = {path: adj.sha256_file(path) for path in EVIDENCE.rglob("*") if path.is_file()}
    assert before == after


# ---------- strictness helpers ----------


def test_strict_loads_rejects_duplicate_keys():
    with pytest.raises(ValueError, match="duplicate object key"):
        adj.strict_loads(b'{"a": 1, "a": 2}')


def test_strict_loads_rejects_non_finite():
    with pytest.raises(ValueError, match="non-finite"):
        adj.strict_loads(b'{"a": NaN}')
    with pytest.raises(ValueError, match="non-finite"):
        adj.strict_loads(b'{"a": Infinity}')


def test_adjudicator_token_scan():
    assert adj.adjudicator_is_automated("devin-ai-integration")
    assert adj.adjudicator_is_automated("GPT-4 reviewer")
    assert not adj.adjudicator_is_automated("reviewer-test-pseudonym-1")
    assert not adj.adjudicator_is_automated("human-reviewer-7")


def test_candidate_row_decision_binding_both_directions(tmp_path):
    # Mutate a tmp evidence copy so one row becomes a candidate; candidate rows
    # must reject non-candidate decisions and accept candidate decisions.
    evidence = copy_evidence(tmp_path)
    triage_path = evidence / "triage_verdicts.json"
    triage = json.loads(triage_path.read_text())
    triage["rows"][0]["candidate_match"] = True
    triage_path.write_text(json.dumps(triage))

    doc = decided_template(evidence)
    doc["rows"][0]["decision"] = "false_positive"
    problems = validate_doc(tmp_path, doc)
    # note: validate_doc uses the committed EVIDENCE, not the tmp copy; use direct validation here
    problems = adj.validate_adjudication_document(doc, evidence)
    assert any("is a positive-control candidate; non-candidate decisions are invalid" in p for p in problems)

    doc["rows"][0]["decision"] = "positive_control_true_positive"
    problems = adj.validate_adjudication_document(doc, evidence)
    assert not any("non-candidate decisions are invalid" in p for p in problems)


def test_closeout_reflects_complete_adjudication(tmp_path):
    sheet = write_json(tmp_path / "filled.json", decided_template(EVIDENCE))
    text = build_closeout(ROOT, EVIDENCE, PACKET_DIR, sheet)
    assert "`complete`" in text
    assert "procedural only" in text
    assert "`inconclusive_environment_or_extraction`" in text


def test_closeout_partial_adjudication_state(tmp_path):
    partial = decided_template(EVIDENCE, row_ids=["starlette_form_vulnerable/7"])
    sheet = write_json(tmp_path / "partial.json", partial)
    text = build_closeout(ROOT, EVIDENCE, PACKET_DIR, sheet)
    assert "`partial`" in text


def closeout_status_line(report_text: str) -> str:
    for line in report_text.splitlines():
        if line.startswith("- **Status:**"):
            return line[len("- **Status:** "):].strip()
    raise AssertionError("status line missing")


def test_closeout_header_status_tracks_pending_state():
    text = build_closeout(ROOT, EVIDENCE, PACKET_DIR, None)
    assert closeout_status_line(text) == (
        "machine-surface measurement closed out as pinned; independent human adjudication pending"
    )


def test_closeout_header_status_tracks_complete_state(tmp_path):
    """Regression: header was hardcoded pending while the table showed complete."""
    sheet = write_json(tmp_path / "filled.json", decided_template(EVIDENCE))
    text = build_closeout(ROOT, EVIDENCE, PACKET_DIR, sheet)
    status = closeout_status_line(text)
    assert "adjudication complete" in status
    assert "adjudication pending" not in status
    assert "`complete`" in text


def test_closeout_header_status_tracks_partial_state(tmp_path):
    partial = decided_template(EVIDENCE, row_ids=["starlette_form_vulnerable/7"])
    sheet = write_json(tmp_path / "partial.json", partial)
    text = build_closeout(ROOT, EVIDENCE, PACKET_DIR, sheet)
    status = closeout_status_line(text)
    assert "adjudication partial" in status
    assert "adjudication pending" not in status
    assert "`partial`" in text


def test_closeout_header_and_table_never_contradict(tmp_path):
    """Non-vacuity: a fixed pending header string fails this test on any decided sheet."""
    for target, marker in ((None, "complete"), (["starlette_form_vulnerable/7"], "partial")):
        doc = decided_template(EVIDENCE, row_ids=target)
        sheet = write_json(tmp_path / "sheet.json", doc)
        text = build_closeout(ROOT, EVIDENCE, PACKET_DIR, sheet)
        status = closeout_status_line(text)
        assert marker in status, (marker, status)
        assert "pending" not in status


def test_status_line_unknown_state_fails_closed():
    import pytest as _pytest

    from build_starlette_positive_control_closeout_report import status_line

    with _pytest.raises(SystemExit):
        status_line("adjudicated_by_machine")


# ---------------------------------------------------------------------------
# Review-fix regressions: calendar timestamps, compound automation tokens,
# pinned source-line range binding, output containment, amendment binding
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad_ts",
    [
        "2026-99-99T99:99:99Z",
        "2026-13-01T00:00:00Z",
        "2026-00-01T00:00:00Z",
        "2026-12-32T00:00:00Z",
        "2026-02-30T00:00:00Z",
        "2026-12-12T24:00:00Z",
        "2026-12-12T23:60:00Z",
        "2026-12-12T23:59:60Z",
        "2026-12-12T00:00:00.99999999999999999999Z99",
    ],
)
def test_impossible_calendar_timestamp_rejected(tmp_path, bad_ts):
    """Regression: the bare regex accepted 2026-99-99T99:99:99Z; calendar validation must not."""
    doc = decided_template(EVIDENCE)
    doc["adjudicated_at_utc"] = bad_ts
    problems = validate_doc(tmp_path, doc)
    assert any("timestamp" in problem for problem in problems), (bad_ts, problems)


@pytest.mark.parametrize("good_ts", ["2026-12-12T00:00:00Z", "2026-02-28T23:59:59Z", "2024-02-29T12:00:00Z", "2026-12-12T00:00:00.5Z"])
def test_real_calendar_timestamp_accepted(tmp_path, good_ts):
    """Non-vacuity: real calendar timestamps still validate clean."""
    doc = decided_template(EVIDENCE)
    doc["adjudicated_at_utc"] = good_ts
    problems = validate_doc(tmp_path, doc)
    assert problems == [], problems


@pytest.mark.parametrize(
    "adjudicator",
    [
        "automated-reviewer",
        "automation-botnet",
        "automated",
        "automation",
        "robot-reviewer",
        "copilot-judge",
        "agent-007",
        "machinery-of-review",
        "modeler-x",
    ],
)
def test_compound_automated_adjudicator_rejected(tmp_path, adjudicator):
    """Regression: compound automation identities slipped through word tokenization."""
    doc = decided_template(EVIDENCE)
    doc["adjudicator"] = adjudicator
    problems = validate_doc(tmp_path, doc)
    assert any("automated-identity" in problem for problem in problems), (adjudicator, problems)


@pytest.mark.parametrize(
    "adjudicator",
    [
        "reviewer-test-pseudonym-1",
        "aditya-r",
        "human-reviewer-two",
        "j-smith",
        "auditor-prime",
    ],
)
def test_legitimate_pseudonyms_accepted(tmp_path, adjudicator):
    """Non-vacuity: ordinary pseudonyms without automation tokens still pass."""
    doc = decided_template(EVIDENCE)
    doc["adjudicator"] = adjudicator
    problems = validate_doc(tmp_path, doc)
    assert problems == [], (adjudicator, problems)


def test_source_line_outside_pinned_range_rejected(tmp_path):
    """Regression: source_lines=[999999] was accepted; range binding must reject it."""
    doc = decided_template(EVIDENCE)
    doc["rows"][0]["source_lines"] = [999999]
    problems = validate_doc(tmp_path, doc)
    assert any("outside the pinned source file line range" in problem for problem in problems), problems


def test_source_line_at_exact_file_boundary_accepted(tmp_path):
    """Non-vacuity: the exact final line of the pinned file is in range."""
    doc = decided_template(EVIDENCE)
    row = doc["rows"][0]
    packet_rows = adj.derive_packet_rows(EVIDENCE)
    expected = next(item for item in packet_rows if item["row_id"] == row["row_id"])
    rel = expected["file_artifact_path"]
    line_counts = {
        item["artifact_path"]: len(item["text"].splitlines())
        for item in adj.input_file_rows(EVIDENCE)
    }
    row["source_lines"] = [1, line_counts[rel]]
    problems = validate_doc(tmp_path, doc)
    assert problems == [], problems


def test_source_line_one_past_boundary_rejected(tmp_path):
    doc = decided_template(EVIDENCE)
    row = doc["rows"][0]
    packet_rows = adj.derive_packet_rows(EVIDENCE)
    expected = next(item for item in packet_rows if item["row_id"] == row["row_id"])
    rel = expected["file_artifact_path"]
    line_counts = {
        item["artifact_path"]: len(item["text"].splitlines())
        for item in adj.input_file_rows(EVIDENCE)
    }
    row["source_lines"] = [line_counts[rel] + 1]
    problems = validate_doc(tmp_path, doc)
    assert any("outside the pinned source file line range" in problem for problem in problems), problems


@pytest.mark.parametrize("bad_line", [0, -1, True, "12"])
def test_source_line_type_matrix_rejected(tmp_path, bad_line):
    doc = decided_template(EVIDENCE)
    doc["rows"][0]["source_lines"] = [bad_line]
    problems = validate_doc(tmp_path, doc)
    assert problems, bad_line


# --- output containment (packet/closeout builders) ---


def test_containment_rejects_output_inside_evidence_root(tmp_path):
    evidence_copy = copy_evidence(tmp_path)
    inside = evidence_copy / "adjudication"
    problems = adj.output_containment_problems(inside, evidence_copy)
    assert any("inside the closed evidence root" in problem for problem in problems)


def test_containment_rejects_output_equal_to_evidence_root(tmp_path):
    evidence_copy = copy_evidence(tmp_path)
    problems = adj.output_containment_problems(evidence_copy, evidence_copy)
    assert problems


def test_containment_rejects_output_containing_evidence_root(tmp_path):
    evidence_copy = copy_evidence(tmp_path)
    problems = adj.output_containment_problems(evidence_copy.parent, evidence_copy)
    assert any("contains the closed evidence root" in problem for problem in problems)


def test_containment_rejects_symlink_component(tmp_path):
    evidence_copy = copy_evidence(tmp_path)
    link = tmp_path / "link-dir"
    real = tmp_path / "real-dir"
    real.mkdir()
    link.symlink_to(real)
    problems = adj.output_containment_problems(link / "subdir", evidence_copy)
    assert any("symlink component" in problem for problem in problems)


def test_containment_accepts_sibling_output(tmp_path):
    """Non-vacuity: a sibling output directory outside the evidence root passes."""
    evidence_copy = copy_evidence(tmp_path)
    sibling = tmp_path / "generated-output"
    assert adj.output_containment_problems(sibling, evidence_copy) == []


def test_packet_builder_cli_refuses_output_inside_evidence_root(tmp_path):
    evidence_copy = copy_evidence(tmp_path)
    result = subprocess.run(
        [
            sys.executable,
            "scripts/build_starlette_positive_control_adjudication_packet.py",
            "--evidence-root", str(evidence_copy),
            "--output-dir", str(evidence_copy),
        ],
        capture_output=True, text=True, cwd=Path("."),
    )
    assert result.returncode != 0
    assert "containment" in result.stderr or "containment" in result.stdout


def test_packet_builder_cli_refuses_nested_output_inside_evidence_root(tmp_path):
    """Regression: --output-dir inside the 17-file closed root exited 0 and polluted it."""
    evidence_copy = copy_evidence(tmp_path)
    nested = evidence_copy / "adjudication"
    result = subprocess.run(
        [
            sys.executable,
            "scripts/build_starlette_positive_control_adjudication_packet.py",
            "--evidence-root", str(evidence_copy),
            "--output-dir", str(nested),
        ],
        capture_output=True, text=True, cwd=Path("."),
    )
    assert result.returncode != 0
    assert not nested.exists(), "closed root must not be polluted"


# --- amendment binding (review item 1) ---


def test_amendment_document_exists_and_covers_required_content():
    doc_path = Path("docs/analysis/2026-12-12-starlette-positive-control-adjudication-amendment.md")
    assert doc_path.is_file()
    text = doc_path.read_text(encoding="utf-8")
    for required in (
        "before any",
        "post-adjudication artifact",
        "row_id",
        "decision",
        "rationale",
        "outcome-independent",
        "void rule 7",
    ):
        assert required in text, required


def test_template_binds_amendment():
    template = adj.build_empty_template(EVIDENCE)
    assert template["amendment"] == adj.AMENDMENT_DOC


def test_amendment_mismatch_rejected(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["amendment"] = "docs/analysis/some-other-doc.md"
    problems = validate_doc(tmp_path, doc)
    assert any("amendment reference mismatch" in problem for problem in problems)


def test_closeout_references_amendment():
    text = Path("docs/analysis/2026-12-12-starlette-positive-control-closeout.md").read_text(encoding="utf-8")
    assert "2026-12-12-starlette-positive-control-adjudication-amendment.md" in text
    assert "as transparently amended" in text
    # the bare imprecise claim must not stand alone
    assert "matching the pre-registration.\n" not in text


# ---------- fail-closed type hardening (post-#881 review holes) ----------

def test_unhashable_row_id_list_no_traceback(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["rows"][0]["row_id"] = []
    problems = validate_doc(tmp_path, doc)
    assert problems
    assert any("row_id is not a string" in problem for problem in problems)


def test_unhashable_row_id_dict_no_traceback(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["rows"][0]["row_id"] = {"nested": 1}
    problems = validate_doc(tmp_path, doc)
    assert any("row_id is not a string" in problem for problem in problems)


def test_scalar_wrong_type_row_id_int(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["rows"][0]["row_id"] = 42
    problems = validate_doc(tmp_path, doc)
    assert any("row_id is not a string" in problem for problem in problems)


def test_unhashable_decision_list_no_traceback(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["rows"][0]["decision"] = []
    problems = validate_doc(tmp_path, doc)
    assert any("decision is not a string" in problem for problem in problems)


def test_unhashable_decision_dict_no_traceback(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["rows"][0]["decision"] = {"decision": "pending"}
    problems = validate_doc(tmp_path, doc)
    assert any("decision is not a string" in problem for problem in problems)


def test_pending_row_rationale_int_rejected(tmp_path):
    doc = adj.build_empty_template(EVIDENCE)
    doc["rows"][0]["rationale"] = 42
    problems = validate_doc(tmp_path, doc)
    assert any("rationale is not a string" in problem for problem in problems)


def test_pending_row_rationale_list_rejected(tmp_path):
    doc = adj.build_empty_template(EVIDENCE)
    doc["rows"][0]["rationale"] = ["text"]
    problems = validate_doc(tmp_path, doc)
    assert any("rationale is not a string" in problem for problem in problems)


def test_pending_row_rationale_null_rejected(tmp_path):
    doc = adj.build_empty_template(EVIDENCE)
    doc["rows"][0]["rationale"] = None
    problems = validate_doc(tmp_path, doc)
    assert any("rationale is not a string" in problem for problem in problems)


def test_pending_row_source_lines_string_rejected(tmp_path):
    doc = adj.build_empty_template(EVIDENCE)
    doc["rows"][0]["source_lines"] = "not-a-list"
    problems = validate_doc(tmp_path, doc)
    assert any("source_lines is not a list of positive integers" in problem for problem in problems)


def test_pending_row_source_lines_int_rejected(tmp_path):
    doc = adj.build_empty_template(EVIDENCE)
    doc["rows"][0]["source_lines"] = 7
    problems = validate_doc(tmp_path, doc)
    assert any("source_lines is not a list of positive integers" in problem for problem in problems)


def test_pending_row_source_lines_dict_rejected(tmp_path):
    doc = adj.build_empty_template(EVIDENCE)
    doc["rows"][0]["source_lines"] = {"line": 1}
    problems = validate_doc(tmp_path, doc)
    assert any("source_lines is not a list of positive integers" in problem for problem in problems)


def test_pending_row_source_lines_bool_member_rejected(tmp_path):
    doc = adj.build_empty_template(EVIDENCE)
    doc["rows"][0]["source_lines"] = [True]
    problems = validate_doc(tmp_path, doc)
    assert any("source_lines is not a list of positive integers" in problem for problem in problems)


def test_pending_row_source_lines_zero_member_rejected(tmp_path):
    doc = adj.build_empty_template(EVIDENCE)
    doc["rows"][0]["source_lines"] = [0]
    problems = validate_doc(tmp_path, doc)
    assert any("source_lines is not a list of positive integers" in problem for problem in problems)


def test_bool_finding_index_true_rejected(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["rows"][0]["finding_index"] = True
    problems = validate_doc(tmp_path, doc)
    assert any("finding_index is not an integer" in problem for problem in problems)


def test_bool_finding_index_false_rejected(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["rows"][0]["finding_index"] = False
    problems = validate_doc(tmp_path, doc)
    assert any("finding_index is not an integer" in problem for problem in problems)


def test_float_finding_index_rejected(tmp_path):
    doc = decided_template(EVIDENCE)
    original = doc["rows"][0]["finding_index"]
    doc["rows"][0]["finding_index"] = float(original)
    problems = validate_doc(tmp_path, doc)
    assert any("finding_index is not an integer" in problem for problem in problems)


def test_nonstring_run_id_rejected(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["rows"][0]["run_id"] = 7
    problems = validate_doc(tmp_path, doc)
    assert any("run_id is not a string" in problem for problem in problems)


def test_valid_baseline_nonvacuity_after_hardening(tmp_path):
    doc = decided_template(EVIDENCE)
    assert validate_doc(tmp_path, doc) == []


def test_empty_template_still_valid_after_hardening(tmp_path):
    doc = adj.build_empty_template(EVIDENCE)
    assert validate_doc(tmp_path, doc) == []


def test_producer_join_bool_finding_index_rejected(tmp_path):
    dest = copy_evidence(tmp_path)
    triage_path = dest / "triage_verdicts.json"
    triage = json.loads(triage_path.read_bytes())
    triage["rows"][0]["finding_index"] = True
    triage_path.write_text(json.dumps(triage))
    try:
        adj.derive_packet_rows(dest)
    except ValueError as exc:
        # rejected fail-closed either at triage shape validation or the join
        # range check — never silently joined as index 1
        assert "finding_index" in str(exc)
    else:
        raise AssertionError("bool finding_index must not join as index 1")


def test_cli_validator_no_traceback_on_unhashable(tmp_path):
    doc = decided_template(EVIDENCE)
    doc["rows"][0]["row_id"] = []
    doc["rows"][0]["decision"] = []
    doc_path = tmp_path / "doc.json"
    doc_path.write_text(json.dumps(doc))
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/validate_starlette_positive_control_adjudication.py"),
         str(doc_path), "--evidence-root", str(EVIDENCE)],
        capture_output=True, text=True,
    )
    assert "Traceback" not in result.stderr
    assert "Traceback" not in result.stdout
    assert result.returncode != 0
