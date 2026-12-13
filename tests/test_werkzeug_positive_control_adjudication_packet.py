"""Werkzeug positive-control adjudication packet/template builder tests (PR-W2).

Scope: deterministic derivation of the human-review packet and empty
adjudication template over pinned werkzeug measurement bytes only. No
measurement re-run, no target execution, no manufactured judgment.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import werkzeug_positive_control_adjudication as adj  # noqa: E402
import positive_control_adjudication_common as common  # noqa: E402
from build_werkzeug_positive_control_adjudication_packet import (  # noqa: E402
    PACKET_NAME,
    TEMPLATE_NAME,
    write_bytes_once_or_identical,
)

EVIDENCE = ROOT / "proofs/oss_positive_control_werkzeug_multipart_limit"
PACKET_DIR = ROOT / "proofs/werkzeug_positive_control_adjudication"

PINNED_PACKET_SHA256 = "c817c663dc0ca948de1b3223fea668cb8bad1cc27f6e56745389dcb5c18260f5"
PINNED_PACKET_BYTES = 103811
PINNED_TEMPLATE_SHA256 = "0f02ed15e7375d608c100c664bbdf6f0358e15eb4256d97c6b8933be722f9771"
PINNED_TEMPLATE_BYTES = 9508


def copy_evidence(tmp_path: Path) -> Path:
    dest = tmp_path / "evidence"
    shutil.copytree(EVIDENCE, dest, symlinks=False)
    return dest


# ---------- determinism / digest pins ----------

def test_packet_digest_pinned_exact():
    raw = adj.canonical_bytes(adj.build_packet(EVIDENCE))
    assert len(raw) == PINNED_PACKET_BYTES
    assert hashlib.sha256(raw).hexdigest() == PINNED_PACKET_SHA256


def test_template_digest_pinned_exact():
    raw = adj.canonical_bytes(adj.build_empty_template(EVIDENCE))
    assert len(raw) == PINNED_TEMPLATE_BYTES
    assert hashlib.sha256(raw).hexdigest() == PINNED_TEMPLATE_SHA256


def test_packet_regeneration_deterministic():
    assert adj.canonical_bytes(adj.build_packet(EVIDENCE)) == adj.canonical_bytes(adj.build_packet(EVIDENCE))


def test_template_regeneration_deterministic():
    assert adj.canonical_bytes(adj.build_empty_template(EVIDENCE)) == adj.canonical_bytes(adj.build_empty_template(EVIDENCE))


def test_committed_packet_matches_regeneration():
    regenerated = adj.canonical_bytes(adj.build_packet(EVIDENCE))
    assert (PACKET_DIR / PACKET_NAME).read_bytes() == regenerated


def test_committed_template_matches_regeneration():
    regenerated = adj.canonical_bytes(adj.build_empty_template(EVIDENCE))
    assert (PACKET_DIR / TEMPLATE_NAME).read_bytes() == regenerated


# ---------- schema / cohort / shape ----------

def test_schema_literals_exact():
    assert adj.SCHEMA_PACKET == "mumei-demo.werkzeug-positive-control-adjudication-packet/v0"
    assert adj.SCHEMA_ADJUDICATION == "mumei-demo.werkzeug-positive-control-adjudication/v0"
    assert adj.COHORT == "werkzeug-multipart-limit-positive-control-2026-12-12"
    assert adj.RUN_IDS == ("werkzeug_multipart_vulnerable", "werkzeug_multipart_patched")


def test_amendment_key_absent_from_template():
    template = adj.build_empty_template(EVIDENCE)
    assert "amendment" not in template
    assert set(template) == adj.TEMPLATE_TOP_KEYS
    assert "amendment" not in adj.TEMPLATE_TOP_KEYS


def test_amendment_key_absent_from_packet_protocol():
    packet = adj.build_packet(EVIDENCE)
    assert "amendment" not in packet["adjudication_protocol"]


def test_template_is_empty_and_manufactures_nothing():
    template = adj.build_empty_template(EVIDENCE)
    assert template["adjudicator"] is None
    assert template["adjudicated_at_utc"] is None
    assert template["conflict_of_interest"] is None
    assert all(value is None for value in template["independence_declarations"].values())
    assert len(template["rows"]) == 28
    for row in template["rows"]:
        assert row["decision"] == "pending"
        assert row["rationale"] == ""
        assert row["source_lines"] == []


def test_template_row_shape_matches_starlette_rule():
    template = adj.build_empty_template(EVIDENCE)
    for row in template["rows"]:
        assert set(row) == common.TEMPLATE_ROW_KEYS
        assert row["row_id"] == f"{row['run_id']}/{row['finding_index']}"


# ---------- data-driven scope honesty ----------

def test_required_scope_exactly_four_unadjudicated_rows():
    packet = adj.build_packet(EVIDENCE)
    required = packet["scope"]["required_row_ids"]
    assert len(required) == 4
    rows = {row["row_id"]: row for row in packet["rows"]}
    for row_id in required:
        assert rows[row_id]["bucket"] == "unadjudicated_machine_finding"
        assert rows[row_id]["candidate_match"] is False


def test_zero_positive_control_candidates_honest():
    packet = adj.build_packet(EVIDENCE)
    assert len(packet["rows"]) == 28
    assert not any(row["candidate_match"] for row in packet["rows"])
    assert len(packet["scope"]["optional_row_ids"]) == 24


def test_no_truth_claims_in_packet():
    packet = adj.build_packet(EVIDENCE)
    assert "not confirmed true positives" in packet["boundary"]
    assert "production acceptance" in packet["boundary"]
    template = adj.build_empty_template(EVIDENCE)
    assert "production-acceptance" in template["boundary"]


def test_packet_binds_pinned_evidence_digests():
    packet = adj.build_packet(EVIDENCE)
    generated = packet["generated_from"]
    assert generated["target_manifest_sha256"] == adj.sha256_file(EVIDENCE / "target_manifest.json")
    assert generated["run_manifest_sha256"] == adj.sha256_file(EVIDENCE / "run_manifest.json")
    assert generated["triage_verdicts_sha256"] == adj.sha256_file(EVIDENCE / "triage_verdicts.json")
    assert generated["audit_json_sha256"]["werkzeug_multipart_vulnerable"] == adj.sha256_file(
        EVIDENCE / "werkzeug_multipart_vulnerable.audit.json"
    )
    assert generated["audit_json_sha256"]["werkzeug_multipart_patched"] == adj.sha256_file(
        EVIDENCE / "werkzeug_multipart_patched.audit.json"
    )


def test_template_binds_pinned_digests():
    template = adj.build_empty_template(EVIDENCE)
    assert template["target_manifest_sha256"] == adj.sha256_file(EVIDENCE / "target_manifest.json")
    assert template["triage_verdicts_sha256"] == adj.sha256_file(EVIDENCE / "triage_verdicts.json")


def test_template_validates_against_own_validator():
    template = adj.build_empty_template(EVIDENCE)
    assert adj.validate_adjudication_document(template, EVIDENCE) == []


def test_nested_input_files_bound():
    """Werkzeug nested layout: sansio/multipart.py must resolve through the
    full-path pin derivation, not a basename-only reconstruction."""
    packet = adj.build_packet(EVIDENCE)
    artifact_paths = {row["artifact_path"] for row in packet["source_files"]}
    assert "inputs/vulnerable/werkzeug/sansio/multipart.py" in artifact_paths
    assert "inputs/patched/werkzeug/sansio/multipart.py" in artifact_paths
    rels = {row["file_artifact_path"] for row in packet["rows"] if row["file_artifact_path"]}
    assert any("sansio/multipart.py" in rel for rel in rels)


# ---------- fail-closed evidence handling ----------

def test_missing_evidence_fails(tmp_path):
    dest = copy_evidence(tmp_path)
    (dest / "triage_verdicts.json").unlink()
    with pytest.raises((ValueError, OSError)):
        adj.build_packet(dest)


def test_missing_audit_fails(tmp_path):
    dest = copy_evidence(tmp_path)
    (dest / "werkzeug_multipart_vulnerable.audit.json").unlink()
    with pytest.raises((ValueError, OSError)):
        adj.build_packet(dest)


def test_mutated_pinned_input_fails_closed(tmp_path):
    dest = copy_evidence(tmp_path)
    target = dest / "inputs/vulnerable/werkzeug/sansio/multipart.py"
    target.write_bytes(target.read_bytes() + b"\n# mutation\n")
    with pytest.raises(ValueError, match="pinned input verification failed"):
        adj.build_packet(dest)


def test_fingerprint_mutation_detected(tmp_path):
    dest = copy_evidence(tmp_path)
    audit_path = dest / "werkzeug_multipart_vulnerable.audit.json"
    audit = json.loads(audit_path.read_bytes())
    audit["findings"][0]["fingerprint"] = "0" * 64
    audit_path.write_text(json.dumps(audit))
    with pytest.raises(ValueError, match="fingerprint mismatch"):
        adj.derive_packet_rows(dest)


def test_symlinked_evidence_artifact_refused_by_cli(tmp_path):
    dest = copy_evidence(tmp_path)
    victim = tmp_path / "victim.json"
    victim.write_bytes(b"{}")
    link = dest / "triage_verdicts.json"
    link.unlink()
    link.symlink_to(victim)
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/build_werkzeug_positive_control_adjudication_packet.py"),
         "--evidence-root", str(dest), "--output-dir", str(tmp_path / "out")],
        capture_output=True, text=True,
    )
    assert result.returncode != 0
    assert "symlink" in (result.stderr + result.stdout).lower()


def test_cli_missing_evidence_nonzero(tmp_path):
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/build_werkzeug_positive_control_adjudication_packet.py"),
         "--evidence-root", str(tmp_path / "nonexistent"), "--output-dir", str(tmp_path / "out")],
        capture_output=True, text=True,
    )
    assert result.returncode != 0


# ---------- write containment ----------

def test_write_bytes_once_or_identical(tmp_path):
    path = tmp_path / "out.json"
    assert write_bytes_once_or_identical(path, b"abc") == "written"
    assert write_bytes_once_or_identical(path, b"abc") == "identical"
    with pytest.raises(SystemExit):
        write_bytes_once_or_identical(path, b"different")
    assert path.read_bytes() == b"abc"


def test_write_bytes_refuses_symlink(tmp_path):
    victim = tmp_path / "victim"
    victim.write_bytes(b"precious")
    link = tmp_path / "link"
    link.symlink_to(victim)
    with pytest.raises(SystemExit):
        write_bytes_once_or_identical(link, b"abc")
    assert victim.read_bytes() == b"precious"


def test_cli_output_containment_inside_evidence_root_fails(tmp_path):
    inside = EVIDENCE / "should-never-exist"
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/build_werkzeug_positive_control_adjudication_packet.py"),
         "--output-dir", str(inside)],
        capture_output=True, text=True,
    )
    assert result.returncode != 0
    assert "containment" in (result.stderr + result.stdout).lower()
    assert not inside.exists()


def test_cli_output_symlink_component_fails(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real)
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/build_werkzeug_positive_control_adjudication_packet.py"),
         "--output-dir", str(link / "out")],
        capture_output=True, text=True,
    )
    assert result.returncode != 0
    assert not (real / "out").exists()


def test_cli_end_to_end_stdout_strict_json(tmp_path):
    out = tmp_path / "out"
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/build_werkzeug_positive_control_adjudication_packet.py"),
         "--output-dir", str(out)],
        capture_output=True, text=True,
    )
    assert result.returncode == 0
    payload = json.loads(result.stdout)
    assert set(payload) == {
        "packet", "packet_state", "packet_sha256", "packet_bytes",
        "template", "template_state", "template_sha256", "template_bytes",
        "required_scope_rows", "optional_scope_rows",
    }
    assert payload["packet_sha256"] == PINNED_PACKET_SHA256
    assert payload["packet_bytes"] == PINNED_PACKET_BYTES
    assert payload["template_sha256"] == PINNED_TEMPLATE_SHA256
    assert payload["template_bytes"] == PINNED_TEMPLATE_BYTES
    assert payload["required_scope_rows"] == 4
    assert payload["optional_scope_rows"] == 24
    # nonleak: no source text or raw evidence content in stdout
    assert "def parse" not in result.stdout
    assert "multipart" not in result.stdout.lower().replace("werkzeug_multipart", "")


def test_cli_rerun_identical_no_conflict(tmp_path):
    out = tmp_path / "out"
    for expected in ("written", "identical"):
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts/build_werkzeug_positive_control_adjudication_packet.py"),
             "--output-dir", str(out)],
            capture_output=True, text=True,
        )
        assert result.returncode == 0
        assert json.loads(result.stdout)["packet_state"] == expected


def test_cli_conflict_refuses_differing_bytes(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    packet_path = out / PACKET_NAME
    packet_path.write_bytes(b'{"different": true}')
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/build_werkzeug_positive_control_adjudication_packet.py"),
         "--output-dir", str(out)],
        capture_output=True, text=True,
    )
    assert result.returncode != 0
    assert packet_path.read_bytes() == b'{"different": true}'


def test_sibling_artifacts_unchanged_on_conflict(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    template_path = out / TEMPLATE_NAME
    template_path.write_bytes(b'{"different": true}')
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/build_werkzeug_positive_control_adjudication_packet.py"),
         "--output-dir", str(out)],
        capture_output=True, text=True,
    )
    assert result.returncode != 0
    assert template_path.read_bytes() == b'{"different": true}'


# ---------- validator negative controls (shape machinery live for werkzeug) ----------

def decided_template() -> dict:
    template = adj.build_empty_template(EVIDENCE)
    row = template["rows"][0]
    row["decision"] = "false_positive"
    row["rationale"] = "pinned source lines show the finding does not hold"
    row["source_lines"] = [1]
    template["adjudicator"] = "reviewer-alpha-7"
    template["adjudicated_at_utc"] = "2026-12-13T00:00:00Z"
    template["independence_declarations"] = {
        "not_machine_output_producer": True,
        "not_target_selector": True,
        "not_audit_implementation_author": True,
    }
    return template


def test_valid_decided_document_passes():
    doc = decided_template()
    # false_positive requires a non-candidate row; row 0 of template ordering
    # may be any row — pick validity per candidate binding
    problems = adj.validate_adjudication_document(doc, EVIDENCE)
    rows = {r["row_id"]: r for r in adj.derive_packet_rows(EVIDENCE)}
    if rows[doc["rows"][0]["row_id"]]["candidate_match"]:
        assert "non-candidate decisions are invalid" in " ".join(problems)
    else:
        assert problems == []


def test_amendment_key_injection_rejected():
    doc = adj.build_empty_template(EVIDENCE)
    doc["amendment"] = "docs/analysis/some-invented-amendment.md"
    problems = adj.validate_adjudication_document(doc, EVIDENCE)
    assert any("top-level key set mismatch" in p for p in problems)


def test_schema_mutation_rejected():
    doc = adj.build_empty_template(EVIDENCE)
    doc["schema"] = "mumei-demo.starlette-positive-control-adjudication/v0"
    problems = adj.validate_adjudication_document(doc, EVIDENCE)
    assert "schema mismatch" in problems


def test_automated_adjudicator_rejected():
    doc = decided_template()
    doc["adjudicator"] = "devin-automated-reviewer"
    problems = adj.validate_adjudication_document(doc, EVIDENCE)
    assert any("automated-identity" in p for p in problems)


def test_completeness_pending_classification():
    template = adj.build_empty_template(EVIDENCE)
    rows = adj.derive_packet_rows(EVIDENCE)
    assert adj.adjudication_completeness(template, rows) == "pending_independent_human"


def test_completeness_partial_when_required_pending():
    doc = decided_template()
    rows = adj.derive_packet_rows(EVIDENCE)
    result = adj.adjudication_completeness(doc, rows)
    required_ids = [r["row_id"] for r in rows if r["adjudication_scope"] == "required"]
    decided_required = doc["rows"][0]["row_id"] in required_ids
    assert result == ("partial" if len(required_ids) > (1 if decided_required else 0) else "complete")


# ---------- inputs/** read closure + strict numeric boundary (post-#882-review) ----------

def test_input_file_symlink_to_byte_identical_victim_rejected(tmp_path):
    dest = copy_evidence(tmp_path)
    target = dest / "inputs/vulnerable/werkzeug/formparser.py"
    victim = tmp_path / "victim.py"
    victim.write_bytes(target.read_bytes())
    target.unlink()
    target.symlink_to(victim)
    with pytest.raises(ValueError, match="pinned input"):
        adj.build_packet(dest)


def test_input_file_symlink_absolute_escape_rejected(tmp_path):
    dest = copy_evidence(tmp_path)
    target = dest / "inputs/vulnerable/werkzeug/formparser.py"
    escape = tmp_path / "escape.py"
    escape.write_bytes(b"untrusted producer output")
    target.unlink()
    target.symlink_to(escape)
    with pytest.raises(ValueError, match="pinned input"):
        adj.build_packet(dest)


def test_input_file_symlink_relative_escape_rejected(tmp_path):
    dest = copy_evidence(tmp_path)
    target = dest / "inputs/vulnerable/werkzeug/formparser.py"
    escape = dest / "inputs/evil.py"
    escape.write_bytes(b"smuggled")
    target.unlink()
    target.symlink_to(Path("../evil.py"))
    with pytest.raises(ValueError, match="pinned input"):
        adj.build_packet(dest)


def test_input_parent_dir_symlink_rejected(tmp_path):
    dest = copy_evidence(tmp_path)
    real_inputs = dest / "inputs"
    moved = tmp_path / "moved-inputs"
    shutil.move(str(real_inputs), str(moved))
    real_inputs.symlink_to(moved)
    with pytest.raises(ValueError, match="pinned input"):
        adj.build_packet(dest)


def test_input_nested_parent_symlink_rejected(tmp_path):
    dest = copy_evidence(tmp_path)
    sansio = dest / "inputs/vulnerable/werkzeug/sansio"
    moved = tmp_path / "moved-sansio"
    shutil.move(str(sansio), str(moved))
    sansio.symlink_to(moved)
    with pytest.raises(ValueError, match="pinned input"):
        adj.build_packet(dest)


def test_input_nonregular_fifo_rejected(tmp_path):
    dest = copy_evidence(tmp_path)
    target = dest / "inputs/vulnerable/werkzeug/formparser.py"
    target.unlink()
    import os

    os.mkfifo(target)
    with pytest.raises(ValueError, match="pinned input"):
        adj.build_packet(dest)


def test_regular_file_baseline_nonvacuity():
    packet = adj.build_packet(EVIDENCE)
    assert len(packet["rows"]) == 28
    assert adj.canonical_bytes(packet) == (PACKET_DIR / PACKET_NAME).read_bytes()


def test_strict_parse_rejects_overflow_positive():
    with pytest.raises(ValueError, match="non-finite"):
        common.strict_loads(b'{"x": 1e999}')


def test_strict_parse_rejects_overflow_negative():
    with pytest.raises(ValueError, match="non-finite"):
        common.strict_loads(b'{"x": -1e999}')


def test_strict_parse_rejects_overflow_nested_object():
    with pytest.raises(ValueError, match="non-finite"):
        common.strict_loads(b'{"a": {"b": {"c": 1e999}}}')


def test_strict_parse_rejects_overflow_nested_array():
    with pytest.raises(ValueError, match="non-finite"):
        common.strict_loads(b'{"a": [1, [2, 1e999]]}')


def test_strict_parse_rejects_nan_infinity_literals():
    for raw in (b'{"x": NaN}', b'{"x": Infinity}', b'{"x": -Infinity}'):
        with pytest.raises(ValueError):
            common.strict_loads(raw)


def test_strict_parse_large_finite_baseline():
    assert common.strict_loads(b'{"x": 1e308}') == {"x": 1e308}


def test_overflow_in_audit_fails_packet_build(tmp_path):
    dest = copy_evidence(tmp_path)
    audit_path = dest / "werkzeug_multipart_vulnerable.audit.json"
    raw = audit_path.read_text()
    pos = raw.index('"confidence"')
    end = raw.index(",", pos)
    raw = raw[:pos] + '"confidence": 1e999' + raw[end:]
    audit_path.write_text(raw)
    with pytest.raises(ValueError, match="non-finite"):
        adj.build_packet(dest)


def test_canonical_packet_roundtrips_through_strict_parser():
    raw = adj.canonical_bytes(adj.build_packet(EVIDENCE))
    reloaded = common.strict_loads(raw)
    assert reloaded["schema"] == adj.SCHEMA_PACKET
    assert len(reloaded["rows"]) == 28
    template_raw = adj.canonical_bytes(adj.build_empty_template(EVIDENCE))
    reloaded_template = common.strict_loads(template_raw)
    assert reloaded_template["schema"] == adj.SCHEMA_ADJUDICATION


def test_committed_artifacts_roundtrip_through_strict_parser():
    for name in (PACKET_NAME, TEMPLATE_NAME):
        reloaded = common.strict_loads((PACKET_DIR / name).read_bytes())
        assert isinstance(reloaded, dict)


def test_digest_pins_unchanged_after_closure_hardening():
    assert hashlib.sha256(adj.canonical_bytes(adj.build_packet(EVIDENCE))).hexdigest() == PINNED_PACKET_SHA256
    assert hashlib.sha256(adj.canonical_bytes(adj.build_empty_template(EVIDENCE))).hexdigest() == PINNED_TEMPLATE_SHA256
