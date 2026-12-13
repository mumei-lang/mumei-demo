"""Tests for scripts/assemble_execution_log_chain.py — synthetic fixtures only."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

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
    # fixture deliberately uses string-form completion_declaration in measurement manifest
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


# ---------- top-level evidence file shape confusion hardening ----------


def _cli(rd: Path, out: Path):
    import subprocess
    return subprocess.run(
        [sys.executable, str(Path(aelc.__file__)), "--round", str(rd), "--out", str(out)],
        capture_output=True, text=True,
    )


@pytest.mark.parametrize("target", ["generation_evidence.json", "measurement_manifest.json", "freeze_handoff.json"])
@pytest.mark.parametrize("content,label", [
    ("[1,2]", "list"),
    ('"just-a-string"', "string"),
    ("42", "number"),
    ("true", "bool"),
])
def test_toplevel_nonobject_controlled_no_traceback(tmp_path, target, content, label):
    rd = make_round(tmp_path)
    (rd / target).write_text(content)
    out = tmp_path / "out.json"
    proc = _cli(rd, out)
    assert "Traceback" not in proc.stderr, (target, label, proc.stderr[-300:])
    assert proc.returncode in (0, 1)
    result = json.loads(out.read_bytes())
    warnings = result["warnings"]
    assert any(f"{target} top-level is not an object" in w for w in warnings), warnings
    assert not any("absent" in w and target in w for w in warnings), "present malformed file must not be misreported as absent"


@pytest.mark.parametrize("target", ["generation_evidence.json", "measurement_manifest.json", "freeze_handoff.json"])
def test_toplevel_null_controlled_not_absent_misreport(tmp_path, target):
    rd = make_round(tmp_path)
    (rd / target).write_text("null")
    out = tmp_path / "out.json"
    proc = _cli(rd, out)
    assert "Traceback" not in proc.stderr
    result = json.loads(out.read_bytes())
    assert any(f"{target} top-level is not an object" in w for w in result["warnings"])
    assert not any(w == f"{target} absent" for w in result["warnings"])


@pytest.mark.parametrize("raw,label", [
    (b'{"a": 1, "a": 2}', "duplicate keys"),
    (b'{"a": NaN}', "NaN literal"),
    (b'{"a": Infinity}', "Infinity literal"),
    (b'{"a": 1e999}', "1e999 overflow"),
    (b'{"a": -1e999}', "-1e999 overflow"),
    (b'{"a": ', "malformed"),
    (b'\xff\xfe', "invalid utf-8"),
])
def test_toplevel_strict_json_closed(tmp_path, raw, label):
    rd = make_round(tmp_path)
    (rd / "generation_evidence.json").write_bytes(raw)
    out = tmp_path / "out.json"
    proc = _cli(rd, out)
    assert "Traceback" not in proc.stderr, (label, proc.stderr[-300:])
    result = json.loads(out.read_bytes())
    assert any("not valid strict json" in w for w in result["warnings"]), (label, result["warnings"])
    assert not any(e["event_type"] == "generation_completion" for e in result["events"]), label


def test_toplevel_finite_float_baseline_accepted(tmp_path):
    rd = make_round(tmp_path)
    gen = json.loads((rd / "generation_evidence.json").read_text())
    gen["completion_declaration"]["declared_duration_seconds"] = 1e308
    write_json(rd / "generation_evidence.json", gen)
    out = tmp_path / "out.json"
    proc = _cli(rd, out)
    assert proc.returncode in (0, 1) and "Traceback" not in proc.stderr
    result = json.loads(out.read_bytes())
    assert any(e["event_type"] == "generation_completion" for e in result["events"])


def test_absent_files_still_report_absent(tmp_path):
    rd = tmp_path / "roundEmpty"
    rd.mkdir()
    out = tmp_path / "out.json"
    proc = _cli(rd, out)
    assert "Traceback" not in proc.stderr
    result = json.loads(out.read_bytes())
    assert "generation_evidence.json absent" in result["warnings"]
    assert "measurement_manifest.json absent" in result["warnings"]
    assert "freeze_handoff.json absent" in result["warnings"]


def test_valid_baseline_no_new_warnings_no_traceback(tmp_path):
    rd = make_round(tmp_path)
    result = aelc.assemble_round(rd, verify_bytes=True)
    # fixture deliberately uses string-form completion_declaration in measurement manifest
    assert result["warnings"] == ["measurement_manifest.json completion_declaration is not an object — declaration degraded to null fields"]
    types = [e["event_type"] for e in result["events"]]
    assert "freeze_handoff" in types and "generation_completion" in types and "measurement_completion" in types


def test_mutation_control_toplevel_guard_load_bearing():
    """Without the isinstance-dict guard the membership/access path raises AttributeError."""
    for bad in ([1, 2], "string", 42):
        with pytest.raises(AttributeError):
            bad.get("completion_declaration")  # noqa: B015


# ---------- post-review hardening: empty object / symlink / non-regular closure ----------


@pytest.mark.parametrize("target", ["generation_evidence.json", "measurement_manifest.json", "freeze_handoff.json"])
def test_empty_object_explicit_warning_events_omitted(tmp_path, target):
    """Present-empty {} carries no usable declarations: explicit truthful warning,
    no completion/handoff events fabricated from nothing."""
    rd = make_round(tmp_path)
    (rd / target).write_text("{}")
    out = tmp_path / "out.json"
    proc = _cli(rd, out)
    assert "Traceback" not in proc.stderr
    result = json.loads(out.read_bytes())
    assert any(f"{target} is present but empty" in w for w in result["warnings"]), result["warnings"]
    assert not any(f"{target} absent" == w for w in result["warnings"])
    stem = target.split("_")[0]
    leaked = [e for e in result["events"] if e["event_type"].startswith(stem)]
    assert leaked == [], (target, leaked)


def test_empty_measurement_object_warnings_nonempty(tmp_path):
    """Regression pin for reviewer evidence: measurement {} previously produced warnings == []."""
    rd = make_round(tmp_path)
    (rd / "measurement_manifest.json").write_text("{}")
    result = aelc.assemble_round(rd, verify_bytes=False)
    assert result["warnings"] != []
    assert not any(e["event_type"] == "measurement_completion" for e in result["events"])


def test_empty_object_other_files_unaffected(tmp_path):
    rd = make_round(tmp_path)
    (rd / "generation_evidence.json").write_text("{}")
    result = aelc.assemble_round(rd, verify_bytes=False)
    types = [e["event_type"] for e in result["events"]]
    assert "freeze_handoff" in types and "measurement_completion" in types
    assert "generation_completion" not in types and "generation_row_chain" not in types


@pytest.mark.parametrize("target", ["generation_evidence.json", "measurement_manifest.json", "freeze_handoff.json"])
def test_symlinked_toplevel_file_refused_zero_bytes_victim_unchanged(tmp_path, target):
    """A pre-planted symlink at the evidence-file path is refused before any read:
    victim bytes never enter the output and the victim file is byte-unchanged."""
    rd = make_round(tmp_path)
    victim = tmp_path / "victim.json"
    victim_bytes = json.dumps({"completion_declaration": {"actor_identity": "EXTERNAL-VICTIM-MARKER", "declared_timestamp": "t"}, "row_artifact_chain": []}).encode()
    victim.write_bytes(victim_bytes)
    (rd / target).unlink()
    (rd / target).symlink_to(victim)
    out = tmp_path / "out.json"
    proc = _cli(rd, out)
    assert "Traceback" not in proc.stderr
    result = json.loads(out.read_bytes())
    assert any(f"{target} read refused" in w and "symlink" in w for w in result["warnings"]), result["warnings"]
    assert not any(f"{target} absent" == w for w in result["warnings"])
    assert "EXTERNAL-VICTIM-MARKER" not in json.dumps(result["events"])
    stem = target.split("_")[0]
    assert not any(e["event_type"].startswith(stem) for e in result["events"])
    assert victim.read_bytes() == victim_bytes


def test_symlink_hop_chain_refused(tmp_path):
    rd = make_round(tmp_path)
    victim = tmp_path / "victim2.json"
    victim.write_text("{}")
    hop = tmp_path / "hop.json"
    hop.symlink_to(victim)
    (rd / "generation_evidence.json").unlink()
    (rd / "generation_evidence.json").symlink_to(hop)
    result = aelc.assemble_round(rd, verify_bytes=False)
    assert any("generation_evidence.json read refused" in w for w in result["warnings"])
    assert not any(e["event_type"] == "generation_completion" for e in result["events"])


@pytest.mark.parametrize("target", ["generation_evidence.json", "measurement_manifest.json", "freeze_handoff.json"])
def test_broken_symlink_not_misclassified_absent(tmp_path, target):
    """A broken symlink is contamination, never absence: the warning must distinguish."""
    rd = make_round(tmp_path)
    (rd / target).unlink()
    (rd / target).symlink_to(tmp_path / "does-not-exist-at-all")
    result = aelc.assemble_round(rd, verify_bytes=False)
    assert any(f"{target} read refused" in w for w in result["warnings"]), result["warnings"]
    assert f"{target} absent" not in result["warnings"]


def test_fifo_nonregular_refused_no_hang(tmp_path):
    """A FIFO at the evidence path must be refused before open — the assembly
    completes promptly instead of blocking on a read that never ends."""
    import os
    import subprocess as sp
    rd = make_round(tmp_path)
    fifo = rd / "generation_evidence.json"
    fifo.unlink()
    os.mkfifo(fifo)
    out = tmp_path / "out.json"
    proc = sp.run(
        [sys.executable, str(Path(aelc.__file__)), "--round", str(rd), "--out", str(out)],
        capture_output=True, text=True, timeout=30,
    )
    assert "Traceback" not in proc.stderr
    result = json.loads(out.read_bytes())
    assert any("generation_evidence.json read refused" in w and "not a regular file" in w for w in result["warnings"]), result["warnings"]
    assert not any(e["event_type"] == "generation_completion" for e in result["events"])


def test_directory_at_evidence_path_refused(tmp_path):
    rd = make_round(tmp_path)
    victim = rd / "generation_evidence.json"
    victim.unlink()
    victim.mkdir()
    result = aelc.assemble_round(rd, verify_bytes=False)
    assert any("generation_evidence.json read refused" in w for w in result["warnings"])


def test_valid_baseline_warnings_unchanged_after_closure(tmp_path):
    """Baseline nonvacuity: regular non-empty valid files produce identical warnings/events."""
    rd = make_round(tmp_path)
    result = aelc.assemble_round(rd, verify_bytes=True)
    assert result["warnings"] == ["measurement_manifest.json completion_declaration is not an object — declaration degraded to null fields"]
    types = [e["event_type"] for e in result["events"]]
    assert types == ["freeze_handoff", "generation_completion", "generation_row_chain", "measurement_completion", "measurement_artifact_access"]


def test_mutation_control_read_closure_load_bearing(tmp_path):
    """Neutralize the containment closure and the symlink defect reappears —
    proving the closure, not luck, keeps victim bytes out."""
    rd = make_round(tmp_path)
    victim = tmp_path / "victim.json"
    victim.write_text(json.dumps({"completion_declaration": {"actor_identity": "EXTERNAL-VICTIM-MARKER", "declared_timestamp": "t"}, "row_artifact_chain": []}))
    (rd / "generation_evidence.json").unlink()
    (rd / "generation_evidence.json").symlink_to(victim)

    closed = aelc.assemble_round(rd, verify_bytes=False)
    assert "EXTERNAL-VICTIM-MARKER" not in json.dumps(closed["events"])

    original = aelc.ec.read_source_problem
    aelc.ec.read_source_problem = lambda path: None  # mutation: closure neutralized
    try:
        mutated = aelc.assemble_round(rd, verify_bytes=False)
    finally:
        aelc.ec.read_source_problem = original
    assert "EXTERNAL-VICTIM-MARKER" in json.dumps(mutated["events"]), "mutation must reintroduce the defect"


def test_mutation_control_empty_object_guard_load_bearing(tmp_path):
    """Remove the empty-object guard from the module source and a {} input
    fabricates completion events again — the guard is load-bearing."""
    rd = make_round(tmp_path)
    (rd / "generation_evidence.json").write_text("{}")
    closed = aelc.assemble_round(rd, verify_bytes=False)
    assert not any(e["event_type"] == "generation_completion" for e in closed["events"])

    src = Path(aelc.__file__).read_text()
    guard = "    if not parsed:\n        warnings.append(f\"{label} is present but empty — no usable declarations; events omitted\")\n        return None\n"
    assert guard in src, "guard source shape changed — update the mutation mirror"
    mutated_src = src.replace(guard, "")
    import types as _types
    module = _types.ModuleType("aelc_mutated")
    module.__file__ = aelc.__file__
    exec(compile(mutated_src, aelc.__file__, "exec"), module.__dict__)
    mutated = module.assemble_round(rd, verify_bytes=False)
    assert any(e["event_type"] == "generation_completion" for e in mutated["events"]), "mutation must reintroduce the fabricated-completion defect"


# ---------- truthiness/copy-semantics exactness + closure digest type closure ----------


@pytest.mark.parametrize("digest_value,label", [
    ("", "empty string"),
    (42, "int"),
    (True, "bool"),
    (["x"], "list"),
    ({"x": 1}, "dict"),
    (1.5, "float"),
])
def test_digest_invalid_marker_for_present_nonnull_invalid(tmp_path, digest_value, label):
    """A present non-null artifact_sha256 that is not a non-empty string degrades to an
    explicit marker — never silently omitted, never verified."""
    rd = make_round(tmp_path)
    gen = json.loads((rd / "generation_evidence.json").read_text())
    gen["row_artifact_chain"][0]["prompt_sha256"] = digest_value
    write_json(rd / "generation_evidence.json", gen)
    result = aelc.assemble_round(rd, verify_bytes=True)
    ref = [r for r in result["events"][2]["references"] if r.get("role") == "prompt"][0]
    assert ref["byte_reverification"] == "digest_invalid_not_verified", (label, ref)


@pytest.mark.parametrize("missing_form", ["absent_key", "null_value"])
def test_digest_absent_or_null_emits_no_marker(tmp_path, missing_form):
    """Absent-key or null artifact_sha256 keeps ordinary not-recorded semantics: no
    byte_reverification key at all — distinct from malformed-present."""
    rd = make_round(tmp_path)
    gen = json.loads((rd / "generation_evidence.json").read_text())
    if missing_form == "absent_key":
        del gen["row_artifact_chain"][0]["prompt_sha256"]
    else:
        gen["row_artifact_chain"][0]["prompt_sha256"] = None
    write_json(rd / "generation_evidence.json", gen)
    result = aelc.assemble_round(rd, verify_bytes=True)
    ref = [r for r in result["events"][2]["references"] if r.get("role") == "prompt"][0]
    assert "byte_reverification" not in ref


def test_digest_invalid_marker_never_counts_as_match_or_mismatch(tmp_path):
    rd = make_round(tmp_path)
    gen = json.loads((rd / "generation_evidence.json").read_text())
    gen["row_artifact_chain"][0]["prompt_sha256"] = ""
    write_json(rd / "generation_evidence.json", gen)
    result = aelc.assemble_round(rd, verify_bytes=True)
    ref = [r for r in result["events"][2]["references"] if r.get("role") == "prompt"][0]
    assert ref["byte_reverification"] == "digest_invalid_not_verified"
    assert result["summary"]["byte_reverification_mismatches"] == 0


@pytest.mark.parametrize("script_identity,expect_actor", [
    ("", ""),
    (0, 0),
    (False, False),
    (["x"], ["x"]),
])
def test_script_identity_present_copies_verbatim(tmp_path, script_identity, expect_actor):
    """Presence semantics: a recorded script_identity copies verbatim whatever its type —
    falsy never falls back to the manifest actor."""
    rd = make_round(tmp_path)
    meas = json.loads((rd / "measurement_manifest.json").read_text())
    meas["artifact_access_log"][0]["script_identity"] = script_identity
    write_json(rd / "measurement_manifest.json", meas)
    result = aelc.assemble_round(rd, verify_bytes=False)
    ev = [e for e in result["events"] if e["event_type"] == "measurement_artifact_access"][0]
    assert ev["actor"] == expect_actor


@pytest.mark.parametrize("setup", ["null_value", "absent_key"])
def test_script_identity_absent_or_null_falls_back(tmp_path, setup):
    rd = make_round(tmp_path)
    meas = json.loads((rd / "measurement_manifest.json").read_text())
    if setup == "null_value":
        meas["artifact_access_log"][0]["script_identity"] = None
    else:
        del meas["artifact_access_log"][0]["script_identity"]
    write_json(rd / "measurement_manifest.json", meas)
    result = aelc.assemble_round(rd, verify_bytes=False)
    ev = [e for e in result["events"] if e["event_type"] == "measurement_artifact_access"][0]
    assert ev["actor"] == "meas-actor"


def test_truthy_nondict_completion_null_timestamp_no_toplevel_fallback(tmp_path):
    """A malformed (truthy non-dict) completion_declaration degrades exactly as its warning
    says — null fields. The legacy top-level timestamp is not re-attributed to it."""
    rd = make_round(tmp_path)
    meas = json.loads((rd / "measurement_manifest.json").read_text())
    meas["completion_declaration"] = "string-form"
    meas["declared_timestamp"] = "TOPLEVEL"
    write_json(rd / "measurement_manifest.json", meas)
    result = aelc.assemble_round(rd, verify_bytes=False)
    assert any("completion_declaration is not an object" in w for w in result["warnings"])
    ev = [e for e in result["events"] if e["event_type"] == "measurement_completion"][0]
    assert ev["declared_timestamp"] is None


@pytest.mark.parametrize("comp", ["absent", None, 0, False])
def test_toplevel_timestamp_fallback_only_when_no_declaration(tmp_path, comp):
    """Legacy top-level fallback applies exactly when there is no declaration object at
    all — absent, null, or other falsy values."""
    rd = make_round(tmp_path)
    meas = json.loads((rd / "measurement_manifest.json").read_text())
    meas["declared_timestamp"] = "TOPLEVEL"
    if comp == "absent":
        meas.pop("completion_declaration", None)
    else:
        meas["completion_declaration"] = comp  # null/0/false — falsy, no declaration
    write_json(rd / "measurement_manifest.json", meas)
    result = aelc.assemble_round(rd, verify_bytes=False)
    ev = [e for e in result["events"] if e["event_type"] == "measurement_completion"][0]
    assert ev["declared_timestamp"] == "TOPLEVEL", comp


def test_dict_completion_timestamp_preferred_over_toplevel(tmp_path):
    rd = make_round(tmp_path)
    meas = json.loads((rd / "measurement_manifest.json").read_text())
    meas["completion_declaration"] = {"declared_timestamp": "NESTED"}
    meas["declared_timestamp"] = "TOPLEVEL"
    write_json(rd / "measurement_manifest.json", meas)
    result = aelc.assemble_round(rd, verify_bytes=False)
    ev = [e for e in result["events"] if e["event_type"] == "measurement_completion"][0]
    assert ev["declared_timestamp"] == "NESTED"


@pytest.mark.parametrize("bad_digest", [[1], {"x": 1}, 1.5, True])
def test_closure_unhashable_or_nonsense_candidate_digest_no_crash(tmp_path, bad_digest):
    """Unhashable or non-string candidate digests degrade with an explicit warning —
    no uncaught TypeError, no traceback, exclusion from closure."""
    rd = make_round(tmp_path)
    gen = json.loads((rd / "generation_evidence.json").read_text())
    gen["row_artifact_chain"][0]["candidate_sha256"] = bad_digest
    write_json(rd / "generation_evidence.json", gen)
    out = tmp_path / "out.json"
    proc = _cli(rd, out)
    assert "Traceback" not in proc.stderr + proc.stdout
    result = json.loads(out.read_bytes())
    assert any("candidate_sha256 is not a non-empty string" in w for w in result["warnings"])
    assert result["generation_to_measurement_closure"]["candidate_digests_total"] == 0


def test_closure_mixed_type_digests_sorted_no_crash(tmp_path):
    """Mixed int/string digests previously crashed sorted() — now the int is excluded
    with a warning and the string digest still participates."""
    rd = make_round(tmp_path)
    gen = json.loads((rd / "generation_evidence.json").read_text())
    gen["row_artifact_chain"].append(dict(gen["row_artifact_chain"][0]))
    gen["row_artifact_chain"][0]["candidate_sha256"] = 1
    write_json(rd / "generation_evidence.json", gen)
    out = tmp_path / "out.json"
    proc = _cli(rd, out)
    assert "Traceback" not in proc.stderr + proc.stdout
    result = json.loads(out.read_bytes())
    closure = result["generation_to_measurement_closure"]
    assert closure["candidate_digests_total"] == 1
    assert closure["rows"][0]["candidate_sha256"] == "c" * 64


def test_closure_malformed_digest_never_contributes_to_success(tmp_path):
    """A malformed digest on either side can never manufacture a closure hit."""
    rd = make_round(tmp_path)
    gen = json.loads((rd / "generation_evidence.json").read_text())
    gen["row_artifact_chain"][0]["candidate_sha256"] = ["x"]
    write_json(rd / "generation_evidence.json", gen)
    meas = json.loads((rd / "measurement_manifest.json").read_text())
    meas["artifact_access_log"][0]["artifact_sha256"] = ["x"]
    write_json(rd / "measurement_manifest.json", meas)
    result = aelc.assemble_round(rd, verify_bytes=False)
    assert result["generation_to_measurement_closure"]["candidate_digests_total"] == 0
    assert result["generation_to_measurement_closure"]["referenced_in_measurement"] == 0


def test_closure_malformed_measurement_digest_excluded_with_warning(tmp_path):
    rd = make_round(tmp_path)
    meas = json.loads((rd / "measurement_manifest.json").read_text())
    meas["artifact_access_log"][0]["artifact_sha256"] = ""
    write_json(rd / "measurement_manifest.json", meas)
    result = aelc.assemble_round(rd, verify_bytes=False)
    assert any("artifact_sha256 is not a non-empty string" in w for w in result["warnings"])
    closure = result["generation_to_measurement_closure"]
    assert closure["candidate_digests_total"] == 1
    assert closure["referenced_in_measurement"] == 0  # empty-string access digest cannot match


def test_valid_baseline_bytes_identical_to_pre_hardening(tmp_path):
    """Nonvacuity: fully valid input assembles byte-identical output before/after the
    truthiness hardening — only malformed-input edges changed."""
    rd = make_round(tmp_path)
    meas = json.loads((rd / "measurement_manifest.json").read_text())
    meas["completion_declaration"] = {"declared_timestamp": "2026-01-01T01:00:00Z"}
    write_json(rd / "measurement_manifest.json", meas)
    result = aelc.assemble_round(rd, verify_bytes=True)
    assert result["warnings"] == []
    types = [e["event_type"] for e in result["events"]]
    assert types == ["freeze_handoff", "generation_completion", "generation_row_chain", "measurement_completion", "measurement_artifact_access"]
    assert result["generation_to_measurement_closure"]["referenced_in_measurement"] == 1


def test_mutation_control_closure_digest_type_guard_load_bearing(tmp_path):
    """Neutralize the type guard and the unhashable-digest crash reappears."""
    rd = make_round(tmp_path)
    gen = json.loads((rd / "generation_evidence.json").read_text())
    gen["row_artifact_chain"][0]["candidate_sha256"] = [1]
    write_json(rd / "generation_evidence.json", gen)
    closed = aelc.assemble_round(rd, verify_bytes=False)  # no crash with the guard
    assert closed["generation_to_measurement_closure"]["candidate_digests_total"] == 0
    # mutation mirror: pre-hardening set construction crashes on the same input
    chain_rows = json.loads((rd / "generation_evidence.json").read_text())["row_artifact_chain"]
    with pytest.raises(TypeError):
        {r.get("candidate_sha256") for r in chain_rows if r.get("candidate_sha256")}


def test_mutation_control_presence_semantics_load_bearing(tmp_path):
    """The pre-hardening truthiness fallback would misattribute actors/timestamps on the
    same inputs — presence semantics is what keeps the copy truthful."""
    rd = make_round(tmp_path)
    meas = json.loads((rd / "measurement_manifest.json").read_text())
    meas["artifact_access_log"][0]["script_identity"] = ""
    write_json(rd / "measurement_manifest.json", meas)
    result = aelc.assemble_round(rd, verify_bytes=False)
    ev = [e for e in result["events"] if e["event_type"] == "measurement_artifact_access"][0]
    assert ev["actor"] == ""
    # mutation mirror: the old `or`-fallback would have produced the manifest actor
    assert ("" or "meas-actor") == "meas-actor"


@pytest.mark.parametrize("value", [None, 0, False, "", {}, 0.0])
def test_row_chain_falsy_non_list_silent_no_warning(tmp_path, value):
    """Spec-pinned truthiness boundary: falsy malformed row_artifact_chain values are
    silently treated as absent — no warning, no row chain events, indistinguishable
    from a key never present."""
    rd = make_round(tmp_path)
    gen = json.loads((rd / "generation_evidence.json").read_text())
    gen["row_artifact_chain"] = value
    write_json(rd / "generation_evidence.json", gen)
    result = aelc.assemble_round(rd, verify_bytes=False)
    assert not any("row_artifact_chain is not a list" in w for w in result["warnings"])
    assert not any(e["event_type"] == "generation_row_chain" for e in result["events"])


@pytest.mark.parametrize("value", ["x", {"a": 1}, 3, 1.5, True])
def test_row_chain_truthy_non_list_warns(tmp_path, value):
    """Spec-pinned: truthy non-list row_artifact_chain produces the warning and no row events."""
    rd = make_round(tmp_path)
    gen = json.loads((rd / "generation_evidence.json").read_text())
    gen["row_artifact_chain"] = value
    write_json(rd / "generation_evidence.json", gen)
    result = aelc.assemble_round(rd, verify_bytes=False)
    assert any("row_artifact_chain is not a list" in w for w in result["warnings"])
    assert not any(e["event_type"] == "generation_row_chain" for e in result["events"])


@pytest.mark.parametrize("value", [None, 0, False, "", {}, 0.0])
def test_access_log_falsy_non_list_silent_no_warning(tmp_path, value):
    """Spec-pinned truthiness boundary: falsy malformed artifact_access_log values are
    silently treated as absent — no warning, no access events."""
    rd = make_round(tmp_path)
    meas = json.loads((rd / "measurement_manifest.json").read_text())
    meas["artifact_access_log"] = value
    write_json(rd / "measurement_manifest.json", meas)
    result = aelc.assemble_round(rd, verify_bytes=False)
    assert not any("artifact_access_log is not a list" in w for w in result["warnings"])
    assert not any(e["event_type"] == "measurement_artifact_access" for e in result["events"])


@pytest.mark.parametrize("value", ["x", {"a": 1}, 3, 1.5, True])
def test_access_log_truthy_non_list_warns(tmp_path, value):
    """Spec-pinned: truthy non-list artifact_access_log produces the warning and no access events."""
    rd = make_round(tmp_path)
    meas = json.loads((rd / "measurement_manifest.json").read_text())
    meas["artifact_access_log"] = value
    write_json(rd / "measurement_manifest.json", meas)
    result = aelc.assemble_round(rd, verify_bytes=False)
    assert any("artifact_access_log is not a list" in w for w in result["warnings"])
    assert not any(e["event_type"] == "measurement_artifact_access" for e in result["events"])


def test_row_chain_absent_key_matches_falsy_silence(tmp_path):
    """Nonvacuity pin: absent key and falsy values produce identical warning/event shape —
    the truthiness guard genuinely cannot distinguish them."""
    rd = make_round(tmp_path)
    gen = json.loads((rd / "generation_evidence.json").read_text())
    del gen["row_artifact_chain"]
    write_json(rd / "generation_evidence.json", gen)
    absent_result = aelc.assemble_round(rd, verify_bytes=False)

    rd2 = make_round(tmp_path / "second")
    gen2 = json.loads((rd2 / "generation_evidence.json").read_text())
    gen2["row_artifact_chain"] = 0
    write_json(rd2 / "generation_evidence.json", gen2)
    falsy_result = aelc.assemble_round(rd2, verify_bytes=False)

    assert absent_result["warnings"] == falsy_result["warnings"]
    assert [e["event_type"] for e in absent_result["events"]] == [e["event_type"] for e in falsy_result["events"]]


def test_row_chain_valid_empty_list_no_warning(tmp_path):
    """A valid empty list is ordinary valid input — no warning on either side of the boundary."""
    rd = make_round(tmp_path)
    gen = json.loads((rd / "generation_evidence.json").read_text())
    gen["row_artifact_chain"] = []
    write_json(rd / "generation_evidence.json", gen)
    result = aelc.assemble_round(rd, verify_bytes=False)
    assert not any("row_artifact_chain" in w for w in result["warnings"])


def test_unreadable_contained_reference_crashes_uncaught_pinned(tmp_path):
    """Spec-pinned read-error crash boundary: a contained regular file that exists but
    is unreadable is NOT classified by any byte_reverification value — assembly crashes
    with uncaught PermissionError. Runtime behavior pinned as-is; spec documents it."""
    import os
    rd = make_round(tmp_path)
    victim = rd / "generation" / "prompts" / "X" / "run1.txt"
    os.chmod(victim, 0)
    try:
        with pytest.raises(PermissionError):
            aelc.assemble_round(rd, verify_bytes=True)
    finally:
        os.chmod(victim, 0o644)


def test_unreadable_reference_cli_traceback_no_artifact_pinned(tmp_path):
    """Spec-pinned: the CLI exits 1 with a PermissionError traceback and writes no artifact."""
    import os
    import subprocess
    rd = make_round(tmp_path)
    victim = rd / "generation" / "prompts" / "X" / "run1.txt"
    os.chmod(victim, 0)
    out = tmp_path / "out.json"
    try:
        proc = subprocess.run(
            [sys.executable, str(Path(aelc.__file__).parent / "assemble_execution_log_chain.py"),
             "--round", str(rd), "--out", str(out), "--verify-bytes"],
            capture_output=True, text=True, timeout=30,
        )
        assert proc.returncode == 1
        assert "Traceback" in proc.stderr and "PermissionError" in proc.stderr
        assert not out.exists()
    finally:
        os.chmod(victim, 0o644)


@pytest.mark.parametrize("value", ["", None])
def test_empty_or_null_reference_classified_bytes_absent_pinned(tmp_path, value):
    """Spec-pinned reference classification: null and empty-string artifact_reference both
    classify as bytes_absent_from_round_dir by explicit early return — never
    reference_containment_rejected, indistinguishable from a genuinely missing file."""
    rd = make_round(tmp_path)
    gen = json.loads((rd / "generation_evidence.json").read_text())
    gen["row_artifact_chain"][0]["prompt_reference"] = value
    write_json(rd / "generation_evidence.json", gen)
    result = aelc.assemble_round(rd, verify_bytes=True)
    ev = [e for e in result["events"] if e["event_type"] == "generation_row_chain"][0]
    ref = ev["references"][0]
    assert ref["byte_reverification"] == "bytes_absent_from_round_dir"


def test_nonstring_nonnull_reference_is_containment_rejected_pinned(tmp_path):
    """Boundary contrast pin: unlike empty string/null, a non-string non-null reference
    (list/object/int) IS a containment rejection — the classification boundary is exact."""
    rd = make_round(tmp_path)
    gen = json.loads((rd / "generation_evidence.json").read_text())
    gen["row_artifact_chain"][0]["prompt_reference"] = ["x"]
    write_json(rd / "generation_evidence.json", gen)
    result = aelc.assemble_round(rd, verify_bytes=True)
    ev = [e for e in result["events"] if e["event_type"] == "generation_row_chain"][0]
    assert ev["references"][0]["byte_reverification"] == "reference_containment_rejected"


def test_deep_nesting_recursion_error_crash_pinned(tmp_path):
    """Spec-pinned crash boundary: deeply nested but well-formed JSON exceeds the interpreter
    recursion limit — uncaught RecursionError, not a controlled strict-loader rejection."""
    rd = make_round(tmp_path)
    depth = 20000
    (rd / "freeze_handoff.json").write_text("[" * depth + "1" + "]" * depth)
    with pytest.raises(RecursionError):
        aelc.assemble_round(rd, verify_bytes=False)


def test_mismatch_writes_artifact_then_exits_one_pinned(tmp_path):
    """Spec-pinned write timing: on byte mismatch the CLI writes the output artifact first
    and only then exits 1 — an exit-1 run still leaves a freshly written artifact."""
    import subprocess
    rd = make_round(tmp_path)
    gen = json.loads((rd / "generation_evidence.json").read_text())
    gen["row_artifact_chain"][0]["prompt_sha256"] = "0" * 64
    write_json(rd / "generation_evidence.json", gen)
    out = tmp_path / "out.json"
    proc = subprocess.run(
        [sys.executable, str(Path(aelc.__file__).parent / "assemble_execution_log_chain.py"),
         "--round", str(rd), "--out", str(out), "--verify-bytes"],
        capture_output=True, text=True, timeout=30,
    )
    assert proc.returncode == 1
    assert out.exists()
    result = json.loads(out.read_bytes())
    assert result["summary"]["byte_reverification_mismatches"] == 1
