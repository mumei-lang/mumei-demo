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


# ---------- hardening regression tests (read containment + type guards + artifact URI) ----------


def _ref_entry(result, role=None, event_type="generation_row_chain"):
    rows = [e for e in result["events"] if e["event_type"] == event_type]
    refs = rows[0]["references"]
    if role:
        refs = [r for r in refs if r.get("role") == role]
    return refs[0]


def _set_prompt_ref(rd, reference, digest):
    gen = json.loads((rd / "generation_evidence.json").read_text())
    gen["row_artifact_chain"][0]["prompt_reference"] = reference
    gen["row_artifact_chain"][0]["prompt_sha256"] = digest
    (rd / "generation_evidence.json").write_text(json.dumps(gen))


def test_valid_baseline_artifact_scheme_prefix_still_matches(tmp_path):
    """Baseline preservation: artifact://-prefixed valid contained refs resolve as before."""
    rd = make_round(tmp_path)
    payload = b"prompt-bytes"
    digest = hashlib.sha256(payload).hexdigest()
    _set_prompt_ref(rd, "artifact://generation/prompts/X/run1.txt", digest)
    result = aelc.assemble_round(rd, verify_bytes=True)
    assert _ref_entry(result, role="prompt")["byte_reverification"] == "match"
    assert result["summary"]["byte_reverification_mismatches"] == 0


def test_traversal_reference_rejected_and_victim_never_read(tmp_path, monkeypatch):
    """Non-vacuous non-read witness: byte-identical victim outside the round is never opened."""
    rd = make_round(tmp_path)
    victim = tmp_path / "victim.txt"
    victim.write_bytes(b"victim-bytes")
    digest = hashlib.sha256(b"victim-bytes").hexdigest()
    _set_prompt_ref(rd, "../victim.txt", digest)
    # positive control: a valid in-round reference alongside the malicious one
    pdigest = hashlib.sha256(b"prompt-bytes").hexdigest()
    gen = json.loads((rd / "generation_evidence.json").read_text())
    gen["row_artifact_chain"][0]["draft_reference"] = "generation/prompts/X/run1.txt"
    gen["row_artifact_chain"][0]["draft_sha256"] = pdigest
    (rd / "generation_evidence.json").write_text(json.dumps(gen))

    read_paths = []
    real_read_bytes = Path.read_bytes
    def traced(self, *a, **k):
        read_paths.append(Path(self))
        return real_read_bytes(self, *a, **k)
    monkeypatch.setattr(Path, "read_bytes", traced)

    result = aelc.assemble_round(rd, verify_bytes=True)
    entry = _ref_entry(result, role="prompt")
    assert entry["byte_reverification"] == "reference_containment_rejected"
    assert victim not in read_paths
    # positive control: the legitimate in-round artifact is still read and matches
    in_round = rd / "generation" / "prompts" / "X" / "run1.txt"
    assert in_round in read_paths
    assert _ref_entry(result, role="draft")["byte_reverification"] == "match"


def test_absolute_escape_rejected(tmp_path):
    rd = make_round(tmp_path)
    victim = tmp_path / "victim.txt"
    victim.write_bytes(b"victim-bytes")
    digest = hashlib.sha256(b"victim-bytes").hexdigest()
    _set_prompt_ref(rd, str(victim), digest)
    result = aelc.assemble_round(rd, verify_bytes=True)
    assert _ref_entry(result, role="prompt")["byte_reverification"] == "reference_containment_rejected"


def test_file_symlink_reference_rejected(tmp_path, monkeypatch):
    rd = make_round(tmp_path)
    victim = tmp_path / "victim.txt"
    victim.write_bytes(b"victim-bytes")
    digest = hashlib.sha256(b"victim-bytes").hexdigest()
    link = rd / "generation" / "prompts" / "X" / "link.txt"
    link.symlink_to(victim)
    _set_prompt_ref(rd, "generation/prompts/X/link.txt", digest)

    read_paths = []
    real_read_bytes = Path.read_bytes
    def traced(self, *a, **k):
        read_paths.append(Path(self))
        return real_read_bytes(self, *a, **k)
    monkeypatch.setattr(Path, "read_bytes", traced)

    result = aelc.assemble_round(rd, verify_bytes=True)
    assert _ref_entry(result, role="prompt")["byte_reverification"] == "reference_containment_rejected"
    assert victim not in read_paths
    assert link not in read_paths


def test_parent_component_symlink_rejected(tmp_path):
    rd = make_round(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "run1.txt").write_bytes(b"x")
    digest = hashlib.sha256(b"x").hexdigest()
    linkdir = rd / "generation" / "linkdir"
    linkdir.symlink_to(outside)
    _set_prompt_ref(rd, "generation/linkdir/run1.txt", digest)
    result = aelc.assemble_round(rd, verify_bytes=True)
    assert _ref_entry(result, role="prompt")["byte_reverification"] == "reference_containment_rejected"


def test_non_regular_file_rejected_without_hang(tmp_path):
    rd = make_round(tmp_path)
    fifo = rd / "generation" / "prompts" / "X" / "fifo"
    import os
    os.mkfifo(fifo)
    _set_prompt_ref(rd, "generation/prompts/X/fifo", "0" * 64)
    result = aelc.assemble_round(rd, verify_bytes=True)
    assert _ref_entry(result, role="prompt")["byte_reverification"] == "reference_containment_rejected"


def test_directory_reference_rejected_not_crashed(tmp_path):
    rd = make_round(tmp_path)
    _set_prompt_ref(rd, "generation/prompts/X", "0" * 64)
    result = aelc.assemble_round(rd, verify_bytes=True)
    assert _ref_entry(result, role="prompt")["byte_reverification"] == "reference_containment_rejected"


def test_contained_missing_reference_still_absent_not_rejected(tmp_path):
    rd = make_round(tmp_path)
    _set_prompt_ref(rd, "generation/prompts/X/nonexistent.txt", "0" * 64)
    result = aelc.assemble_round(rd, verify_bytes=True)
    assert _ref_entry(result, role="prompt")["byte_reverification"] == "bytes_absent_from_round_dir"


def test_embedded_artifact_scheme_occurrence_rejected(tmp_path):
    """Quirk-fix pin: embedded artifact:// is no longer stripped — edge behavior changes only here."""
    rd = make_round(tmp_path)
    # plant the file at the location the OLD global-replace quirk would have resolved to
    quirk_target = rd / "x" / "y"
    quirk_target.parent.mkdir(parents=True)
    quirk_target.write_bytes(b"quirk-bytes")
    digest = hashlib.sha256(b"quirk-bytes").hexdigest()
    _set_prompt_ref(rd, "artifact://x/artifact://y", digest)
    result = aelc.assemble_round(rd, verify_bytes=True)
    # old behavior: resolved to x/y and matched; hardened: containment-rejected, never read
    assert _ref_entry(result, role="prompt")["byte_reverification"] == "reference_containment_rejected"


def test_valid_baseline_output_bytes_unchanged_by_hardening(tmp_path):
    """Baseline nonvacuity: a fully-valid round assembles the same events/closure as pre-hardening."""
    rd = make_round(tmp_path)
    # use a proper dict completion declaration (valid input) in both documents
    meas = json.loads((rd / "measurement_manifest.json").read_text())
    meas["completion_declaration"] = {"declared_timestamp": "2026-01-01T01:00:00Z"}
    (rd / "measurement_manifest.json").write_text(json.dumps(meas))
    result = aelc.assemble_round(rd, verify_bytes=True)
    assert result["warnings"] == []
    types = [e["event_type"] for e in result["events"]]
    assert types == ["freeze_handoff", "generation_completion", "generation_row_chain", "measurement_completion", "measurement_artifact_access"]
    assert result["summary"]["byte_reverification_mismatches"] == 0
    assert result["generation_to_measurement_closure"]["referenced_in_measurement"] == 1
    meas_completion = [e for e in result["events"] if e["event_type"] == "measurement_completion"][0]
    assert meas_completion["declared_timestamp"] == "2026-01-01T01:00:00Z"


def test_truthy_non_dict_completion_declaration_no_crash_both_paths(tmp_path):
    rd = make_round(tmp_path)
    gen = json.loads((rd / "generation_evidence.json").read_text())
    gen["completion_declaration"] = "truthy-string"
    (rd / "generation_evidence.json").write_text(json.dumps(gen))
    meas = json.loads((rd / "measurement_manifest.json").read_text())
    meas["completion_declaration"] = ["list-form"]
    (rd / "measurement_manifest.json").write_text(json.dumps(meas))
    result = aelc.assemble_round(rd, verify_bytes=False)
    assert any("generation_evidence.json completion_declaration is not an object" in w for w in result["warnings"])
    assert any("measurement_manifest.json completion_declaration is not an object" in w for w in result["warnings"])
    gen_completion = [e for e in result["events"] if e["event_type"] == "generation_completion"][0]
    assert gen_completion["actor"] is None
    assert gen_completion["declared_timestamp"] is None


def test_falsy_completion_declaration_baseline_preserved(tmp_path):
    rd = make_round(tmp_path)
    gen = json.loads((rd / "generation_evidence.json").read_text())
    gen["completion_declaration"] = None
    (rd / "generation_evidence.json").write_text(json.dumps(gen))
    meas = json.loads((rd / "measurement_manifest.json").read_text())
    meas["completion_declaration"] = None
    (rd / "measurement_manifest.json").write_text(json.dumps(meas))
    result = aelc.assemble_round(rd, verify_bytes=False)
    assert not any("completion_declaration" in w for w in result["warnings"])
    assert any(e["event_type"] == "generation_completion" for e in result["events"])


def test_non_list_row_artifact_chain_no_crash(tmp_path):
    rd = make_round(tmp_path)
    gen = json.loads((rd / "generation_evidence.json").read_text())
    gen["row_artifact_chain"] = "not-a-list"
    (rd / "generation_evidence.json").write_text(json.dumps(gen))
    result = aelc.assemble_round(rd, verify_bytes=False)
    assert any("row_artifact_chain is not a list" in w for w in result["warnings"])
    assert not any(e["event_type"] == "generation_row_chain" for e in result["events"])


def test_non_dict_chain_entry_omitted_no_crash(tmp_path):
    rd = make_round(tmp_path)
    gen = json.loads((rd / "generation_evidence.json").read_text())
    gen["row_artifact_chain"] = [42, gen["row_artifact_chain"][0]]
    (rd / "generation_evidence.json").write_text(json.dumps(gen))
    result = aelc.assemble_round(rd, verify_bytes=False)
    assert any("row_artifact_chain entry is not an object" in w for w in result["warnings"])
    rows = [e for e in result["events"] if e["event_type"] == "generation_row_chain"]
    assert len(rows) == 1  # the valid entry survives


def test_non_list_access_log_and_non_dict_entry_no_crash(tmp_path):
    rd = make_round(tmp_path)
    meas = json.loads((rd / "measurement_manifest.json").read_text())
    valid_entry = meas["artifact_access_log"][0]
    meas["artifact_access_log"] = [7, valid_entry]
    (rd / "measurement_manifest.json").write_text(json.dumps(meas))
    result = aelc.assemble_round(rd, verify_bytes=False)
    assert any("artifact_access_log entry is not an object" in w for w in result["warnings"])
    access = [e for e in result["events"] if e["event_type"] == "measurement_artifact_access"]
    assert len(access) == 1
    # closure digest computation is guarded identically — no crash, valid digest still counted
    assert result["generation_to_measurement_closure"]["referenced_in_measurement"] == 1


def test_cli_malformed_input_strict_json_no_traceback(tmp_path):
    import subprocess
    rd = make_round(tmp_path)
    gen = json.loads((rd / "generation_evidence.json").read_text())
    gen["completion_declaration"] = {"nested": "still-a-dict-but"}
    gen["row_artifact_chain"] = "not-a-list"
    (rd / "generation_evidence.json").write_text(json.dumps(gen))
    out = tmp_path / "out.json"
    proc = subprocess.run(
        [sys.executable, str(Path(aelc.__file__)), "--round", str(rd), "--out", str(out), "--verify-bytes"],
        capture_output=True, text=True,
    )
    assert proc.returncode == 0
    assert "Traceback" not in proc.stderr
    assert proc.stderr == ""
    report = json.loads(proc.stdout)  # strict JSON parse succeeds
    assert set(report) == {"round", "events_total", "byte_reverification_mismatches", "byte_reverification_absent", "closure"}
    artifact = json.loads(out.read_text())
    assert artifact["schema"] == "mumei-demo.execution-log-chain/v0"
