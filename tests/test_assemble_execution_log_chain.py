"""Tests for scripts/assemble_execution_log_chain.py — synthetic fixtures only."""

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import assemble_execution_log_chain as aelc


def write_json(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj))


def make_round(tmp: Path) -> Path:
    rd = tmp / "roundT"
    prompt = b"prompt-bytes"
    write_json(rd / "generation" / "prompts" / "X" / "run1.txt", None) if False else None
    (rd / "generation" / "prompts" / "X").mkdir(parents=True, exist_ok=True)
    (rd / "generation" / "prompts" / "X" / "run1.txt").write_bytes(prompt)
    pdigest = hashlib.sha256(prompt).hexdigest()
    write_json(rd / "freeze_handoff.json", {"provenance_class": "test", "manifest_reference": "artifact://candidates/manifest.json", "manifest_digest": "abc", "policy_id": "p"})
    write_json(rd / "generation_evidence.json", {
        "completion_declaration": {"actor_identity": "gen-actor", "declared_timestamp": "2026-01-01T00:00:00Z", "candidate_manifest_digest": "cmd"},
        "row_artifact_chain": [{"cohort_key": {"id": "X", "run": 1}, "prompt_reference": "generation/prompts/X/run1.txt", "prompt_sha256": pdigest, "draft_reference": "generation/drafts/X/run1.json", "draft_sha256": "d" * 64, "candidate_reference": "artifact://candidates/X/run1.json", "candidate_sha256": "c" * 64}],
    })
    write_json(rd / "measurement_manifest.json", {
        "actor_identity": "meas-actor",
        "declared_timestamp": "2026-01-01T01:00:00Z",
        "completion_declaration": "string-form",
        "executor_identity": {"binary_sha256": "e" * 64},
        "artifact_access_log": [{"artifact_reference": "artifact://candidates/X/run1.json", "artifact_sha256": "c" * 64, "access_phase": "measurement", "script_identity": "measure@v0"}],
    })
    return rd


def test_chain_assembly_structure(tmp_path):
    rd = make_round(tmp_path)
    result = aelc.assemble_round(rd, verify_bytes=True)
    assert result["schema"] == "mumei-demo.execution-log-chain/v0"
    types = [e["event_type"] for e in result["events"]]
    assert "freeze_handoff" in types
    assert "generation_row_chain" in types
    assert "measurement_completion" in types
    assert result["summary"]["byte_reverification_mismatches"] == 0


def test_closure_detection(tmp_path):
    rd = make_round(tmp_path)
    result = aelc.assemble_round(rd, verify_bytes=False)
    closure = result["generation_to_measurement_closure"]
    assert closure["candidate_digests_total"] == 1
    assert closure["referenced_in_measurement"] == 1


def test_closure_miss_when_unreferenced(tmp_path):
    rd = make_round(tmp_path)
    meas = json.loads((rd / "measurement_manifest.json").read_text())
    meas["artifact_access_log"] = []
    (rd / "measurement_manifest.json").write_text(json.dumps(meas))
    result = aelc.assemble_round(rd, verify_bytes=False)
    assert result["generation_to_measurement_closure"]["referenced_in_measurement"] == 0


def test_prompt_bytes_reverification(tmp_path):
    rd = make_round(tmp_path)
    result = aelc.assemble_round(rd, verify_bytes=True)
    row_events = [e for e in result["events"] if e["event_type"] == "generation_row_chain"]
    prompt_ref = [r for r in row_events[0]["references"] if r.get("role") == "prompt"][0]
    assert prompt_ref["byte_reverification"] == "match"


def test_mismatch_detected(tmp_path):
    rd = make_round(tmp_path)
    (rd / "generation" / "prompts" / "X" / "run1.txt").write_bytes(b"tampered")
    result = aelc.assemble_round(rd, verify_bytes=True)
    assert result["summary"]["byte_reverification_mismatches"] >= 1


def test_uncaptured_fields_honest_nulls(tmp_path):
    rd = make_round(tmp_path)
    result = aelc.assemble_round(rd, verify_bytes=False)
    row_events = [e for e in result["events"] if e["event_type"] == "generation_row_chain"]
    assert row_events[0]["llm_request_id"] is None
    assert row_events[0]["llm_request_id_status"] == "never_captured_unrecoverable"
    assert row_events[0]["timestamp_status"] == "not_captured_at_origin"


def test_missing_manifests_warn_not_crash(tmp_path):
    rd = tmp_path / "empty_round"
    rd.mkdir()
    result = aelc.assemble_round(rd, verify_bytes=False)
    assert "freeze_handoff.json absent" in result["warnings"]
    assert "measurement_manifest.json absent" in result["warnings"]
