"""Conformance, failure boundaries, and scenario wiring for the H3 IO demo."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_scenario_contracts as contracts  # noqa: E402
import run_io_behavioral_refinement as runner  # noqa: E402
from io_behavioral_refinement_concrete import Event, Trace, read_all_lines  # noqa: E402
from scenario_evidence import resolve_environment_premises  # noqa: E402

CLI = ROOT / "scripts" / "run_io_behavioral_refinement.py"
SCENARIO = runner.SCENARIO_DIR / "scenario.json"


@pytest.mark.parametrize(
    ("case_id", "termination", "pending", "observable_kinds"),
    [
        ("empty", "normal", None, ["request", "eof"]),
        ("normal", "normal", None, ["request", "line"] * 3 + ["request", "eof"]),
        ("abort_first", "modeled_read_failure", 1, ["request"]),
        ("abort_after_line", "modeled_read_failure", 2, ["request", "line", "request"]),
        ("abort_before_eof", "modeled_read_failure", 2, ["request", "line", "request"]),
    ],
)
def test_finite_executions(case_id, termination, pending, observable_kinds):
    spec = runner.SPEC_PATH.read_bytes()
    report, code = runner.run_scenario(spec, controls=False)
    assert code == 0
    assert report["spec_sha256"] == hashlib.sha256(spec).hexdigest()
    assert report["schema"] == runner.REPORT_SCHEMA
    assert report["evidence_kind"] == "finite_execution_observation"
    assert report["summary"] == {"observation_passes": 5, "controls_matched": 0, "deductive_proofs": 0}
    assert report["controls"] == []
    assert set(report["boundary"]) == {"checked", "assumed", "unchecked", "unsupported"}
    assert all(report["boundary"].values())
    assert not any("synthetic controls" in item for item in report["boundary"]["checked"])
    row = next(row for row in report["observations"] if row["id"] == case_id)
    assert row["evidence_kind"] == "finite_execution_observation"
    assert row["status"] == "PASS"
    assert row["diagnostic"] is None
    assert row["termination"] == termination
    assert row["capture_complete"] is True
    assert row["pending_request_at_checked_prefix"] == pending
    assert [event["kind"] for event in row["observable_events"]] == observable_kinds
    assert [event for event in row["input_events"] if event["kind"] != "buffer_update"] == row["observable_events"]
    assert sum(event["kind"] == "buffer_update" for event in row["input_events"]) == sum(
        kind in {"line", "eof"} for kind in observable_kinds
    )
    if case_id == "normal":
        assert [event["value"] for event in row["observable_events"] if event["kind"] == "line"] == [
            "first", "", "終"
        ]


def test_failure_mapping_separates_success_occurrences_and_immediate_failure():
    report, code = runner.run_scenario(runner.SPEC_PATH.read_bytes(), controls=False)
    assert code == 0
    edge = report["transformation_edge"]
    assert edge["status"] == "checked"
    assert edge["relation_kind"] == "observation"
    assert edge["to"]["sha256"] == report["spec_sha256"]
    mapping = edge["failure_mapping"]
    assert {name: row["classification"] for name, row in mapping["outcomes"].items()} == {
        "trap": "model_unsupported",
        "kill": "unmappable",
        "exhaustion": "model_unsupported",
        "panic": "check_unimplemented",
        "abort": "abnormal_termination",
        "no_response": "incomplete_execution",
    }
    premises = resolve_environment_premises(json.loads(SCENARIO.read_bytes()), SCENARIO.parent)
    assert mapping["environment_premise_ids"] == [premise["id"] for premise in premises]
    by_id = {row["id"]: row for row in report["observations"]}

    def assert_ref(ref, entry):
        row = by_id[entry]
        raw = json.dumps(row, sort_keys=True, separators=(",", ":")).encode("ascii")
        assert ref == {
            "kind": "finite_execution_observation", "sha256": hashlib.sha256(raw).hexdigest(), "entry": entry,
        }

    witness = mapping["success_witness"]
    assert_ref(witness, "normal")
    occurrences = {row["event"]: row["evidence"] for row in mapping["event_occurrences"]}
    assert set(occurrences) == {"request", "eof"}
    assert_ref(occurrences["request"], "abort_first")
    assert_ref(occurrences["eof"], "normal")
    control = report["immediate_failure_control"]
    assert control == {
        "id": "immediate_failure_is_not_success",
        "evidence": occurrences["request"],
        "accepted_as_success": False,
        "status": "REJECTED",
    }
    assert by_id["abort_first"]["status"] == "PASS"
    assert by_id["abort_first"]["observable_events"] == [{"kind": "request", "request_id": 1, "value": None}]


@pytest.mark.parametrize("broken_case", ["normal", "abort_first"])
def test_failure_mapping_gate_does_not_accept_missing_witness_or_missing_control(monkeypatch, broken_case):
    def read_with_fault(lines, fail_after):
        if broken_case == "normal" and len(lines) >= 2 and fail_after is None:
            fail_after = 0
        if broken_case == "abort_first" and fail_after == 0:
            fail_after = None
        return read_all_lines(lines, fail_after)

    monkeypatch.setattr(runner, "read_all_lines", read_with_fault)
    report, code = runner.run_scenario(runner.SPEC_PATH.read_bytes(), controls=False)
    assert code == 2
    edge = report["transformation_edge"]
    assert edge["status"] == "unchecked"
    assert (edge["failure_mapping"]["success_witness"] is None) == (broken_case == "normal")
    assert report["immediate_failure_control"]["status"] == ("REJECTED" if broken_case == "normal" else "FAIL")


def test_failure_mapping_matches_upstream_schema():
    checkout = os.environ.get("MUMEI_REPO")
    repo = Path(checkout) if checkout else ROOT.parent / "mumei"
    if not checkout and not repo.is_dir():
        pytest.skip("upstream schema checkout is not available")
    schema = json.loads((repo / "schema" / "transformation-edge.schema.json").read_bytes())
    report, _ = runner.run_scenario(runner.SPEC_PATH.read_bytes(), controls=False)
    Draft202012Validator(schema).validate(report["transformation_edge"])


CONTROL_DIAGNOSTICS = {
    "response_before_request": "response_correspondence",
    "wrong_response_id": "response_correspondence",
    "duplicate_response": "response_correspondence",
    "wrong_payload": "response_value",
    "overlapping_request": "request_order",
    "premature_eof": "premature_or_invalid_eof",
    "request_after_eof": "event_after_eof",
    "unfinished_normal": "unfinished_normal_request",
    "empty_normal": "missing_eof",
    "incomplete_capture": "incomplete_capture",
    "unsupported_effect": "unsupported_event",
    "unmodeled_abort": "unexpected_modeled_read_failure",
    "abort_as_success": "unfinished_normal_request",
    "response_at_fault": "response_at_fault",
}


def test_negative_controls():
    report, code = runner.run_scenario(runner.SPEC_PATH.read_bytes(), controls=True)
    assert code == 1
    assert report["summary"]["controls_matched"] == len(CONTROL_DIAGNOSTICS)
    assert any("synthetic controls" in item for item in report["boundary"]["checked"])
    assert len(report["controls"]) == len(CONTROL_DIAGNOSTICS)
    assert {row["id"]: row["diagnostic"] for row in report["controls"]} == CONTROL_DIAGNOSTICS
    assert all(row["evidence_kind"] == "synthetic_trace_mutation" for row in report["controls"])
    assert all(row["status"] == "REJECTED" for row in report["controls"])
    assert all(row["diagnostic"] == row["expected_diagnostic"] for row in report["controls"])
    by_id = {row["id"]: row for row in report["controls"]}
    fault = by_id["response_at_fault"]
    assert fault["base_case"] == "abort_after_line"
    assert fault["pending_request_at_checked_prefix"] == 2
    assert fault["observable_events"][-1] == {"kind": "line", "request_id": 2, "value": "second"}
    assert by_id["wrong_payload"]["observable_events"][1] == {"kind": "line", "request_id": 1, "value": "first!"}


def test_negative_control_fails_when_expected_diagnostic_changes(monkeypatch):
    original = runner.negative_controls

    def wrong_expected(*args):
        first, *rest = original(*args)
        return [(*first[:3], "wrong"), *rest]

    monkeypatch.setattr(runner, "negative_controls", wrong_expected)
    report, code = runner.run_scenario(runner.SPEC_PATH.read_bytes(), controls=True)
    assert code == 2
    assert report["summary"]["controls_matched"] == len(CONTROL_DIAGNOSTICS) - 1


def test_negative_control_fails_when_mutation_is_not_rejected(monkeypatch):
    monkeypatch.setattr(
        runner, "negative_controls",
        lambda normal, *_: [("no_mutation", "normal", normal, "unsupported_event")],
    )
    report, code = runner.run_scenario(runner.SPEC_PATH.read_bytes(), controls=True)
    assert code == 2
    assert report["controls"][0]["status"] == "PASS"


@pytest.mark.parametrize("change", [lambda controls: controls[:-1], lambda controls: [*controls[:-1], controls[0]]])
def test_negative_controls_reject_missing_or_duplicate_witnesses(monkeypatch, change):
    original = runner.negative_controls
    monkeypatch.setattr(runner, "negative_controls", lambda *args: change(original(*args)))
    _, code = runner.run_scenario(runner.SPEC_PATH.read_bytes(), controls=True)
    assert code == 2


def test_maximum_length_and_count_are_accepted():
    spec = json.loads(runner.SPEC_PATH.read_bytes())
    lines = [str(index) * 64 for index in range(16)]
    spec["cases"]["normal"]["lines"] = lines
    spec["cases"]["abort_before_eof"] = {"lines": lines, "fail_after": len(lines)}
    report, code = runner.run_scenario(json.dumps(spec).encode(), controls=True)
    assert code == 1
    rows = {row["id"]: row for row in report["observations"]}
    assert rows["normal"]["observable_events"][-1] == {"kind": "eof", "request_id": 17, "value": None}
    assert rows["abort_before_eof"]["pending_request_at_checked_prefix"] == 17
    assert len(rows["abort_before_eof"]["observable_events"]) == 33


def test_negative_control_cannot_mask_broken_concrete_implementation(monkeypatch):
    monkeypatch.setattr(runner, "read_all_lines", lambda **case: Trace((), "normal"))
    report, code = runner.run_scenario(runner.SPEC_PATH.read_bytes(), controls=True)
    assert code == 2
    assert report["summary"]["observation_passes"] == 0
    assert report["controls"] == []


def test_projection_hides_only_exact_buffer_update():
    trace = read_all_lines(["hello"], None)
    without_internal = replace(trace, events=tuple(e for e in trace.events if e.kind != "buffer_update"))
    assert trace != without_internal
    assert runner.check_trace(trace, ["hello"], None) == runner.check_trace(without_internal, ["hello"], None)
    masquerade = replace(trace, events=(Event("buffer_update", 1, "write"), *trace.events))
    assert runner.check_trace(masquerade, ["hello"], None)["diagnostic"] == "unsupported_event"


@pytest.mark.parametrize(
    ("trace", "lines", "fault", "diagnostic"),
    [
        (Trace((Event("request", 2),), "normal"), [], None, "request_order"),
        (Trace((Event("request", True),), "normal"), [], None, "request_order"),
        (Trace((Event("request", 1), Event("request", 2)), "normal"), [], None, "request_order"),
        (Trace((Event("request", 1, "other"),), "normal"), [], None, "request_order"),
        (Trace((Event("request", 1), Event("eof", True)), "normal"), [], None, "response_correspondence"),
        (Trace((Event("request", 1), Event("line", 1, "unexpected")), "normal"), [],
         None, "response_value"),
        (Trace((Event("request", 1), Event("eof", 1, "unexpected")), "normal"), [],
         None, "premature_or_invalid_eof"),
        (Trace((Event("request", 1), Event("line", 1, "first")), "modeled_read_failure"), ["first"],
         0, "response_at_fault"),
        (Trace((), "modeled_read_failure"), ["first"], 0, "unexpected_modeled_read_failure"),
        (Trace((), "normal"), ["first"], 0, "expected_modeled_read_failure"),
        (Trace((Event("request", 1),), "modeled_read_failure", False), ["first"], 0, "incomplete_capture"),
        (Trace((Event("request", 1),), "external_intervention"), ["first"], 0, "unsupported_termination"),
    ],
)
def test_unreachable_accepted_outcomes(trace, lines, fault, diagnostic):
    report = runner.check_trace(trace, lines, fault)
    assert report["status"] == "REJECTED"
    assert report["diagnostic"] == diagnostic


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ('"cases": {', '"cases": {"empty": {},'),
        ('"profile":', '"profile": "duplicate", "profile":'),
        ('"lines": []', '"lines": [], "lines": []'),
        ('"fail_after": 0', '"fail_after": NaN'),
        ('"fail_after": 0', '"fail_after": Infinity'),
        ('"fail_after": 0', '"fail_after": -Infinity'),
        ('"fail_after": 0', '"fail_after": 0.0'),
        ('"fail_after": 0', '"fail_after": 1e999'),
        ('"fail_after": 0', '"fail_after": false'),
        ('"fail_after": 0', '"fail_after": -1'),
        ('"fail_after": 0', '"fail_after": "0"'),
        ('"fail_after": null', '"fail_after": [null]'),
        ('"lines": []', '"lines": null'),
        ('"lines": []', '"lines": {}, "extra": []'),
        ('"lines": []', '"lines": ["unreachable empty witness"]'),
        ('"lines": ["first", "", "終"]', '"lines": ["only one"]'),
        ('"lines": ["first", "", "終"]', '"lines": ["x", 2]'),
        ('"lines": ["first", "", "終"]', '"lines": ["x", "embedded\\nline"]'),
        ('"lines": ["first", "", "終"]', '"lines": ["x", "\\ud800"]'),
        ('"lines": ["first", "", "終"]', '"lines": [' + '"", ' * 16 + '""]'),
        ('"lines": ["first", "", "終"]', '"lines": ["first", "' + "x" * 129 + '"]'),
        ('"empty":', '"unsupported":'),
        ('"schema":', '"unexpected_schema":'),
        ('serial_in_memory_line_read/v1', 'serial_in_memory_line_read/v2'),
    ],
)
def test_spec_fail_closed(old, new):
    text = runner.SPEC_PATH.read_text(encoding="utf-8")
    assert old in text
    with pytest.raises(ValueError):
        runner.load_spec(text.replace(old, new, 1).encode())


@pytest.mark.parametrize("raw", [b"null", b"[]", b"0", b"{}", b"\xff", b"{", b'{"schema":[]}'])
def test_malformed_spec_root(raw):
    with pytest.raises(ValueError):
        runner.load_spec(raw)


def test_cli_reserves_exit_one_for_matching_control_rejections(tmp_path):
    output = tmp_path / "report.json"
    args = [sys.executable, str(CLI), "--output", str(output), "--negative-controls"]
    result = subprocess.run(args, capture_output=True, check=False)
    assert result.returncode == 1, result.stderr
    original = output.read_bytes()
    assert json.loads(original)["summary"]["controls_matched"] == len(CONTROL_DIAGNOSTICS)
    bad = tmp_path / "invalid.json"
    bad.write_text("[]")
    result = subprocess.run([*args, "--spec", str(bad)], capture_output=True, check=False)
    assert result.returncode == 2
    assert output.read_bytes() == original


@pytest.mark.parametrize("alias", ["direct", "hardlink", "symlink", "symlink_parent", "input_symlink"])
def test_cli_refuses_to_overwrite_its_input_spec(tmp_path, alias):
    original = runner.SPEC_PATH.read_bytes()
    spec = tmp_path / "spec.json"
    spec.write_bytes(original)
    source = output = spec
    if alias == "hardlink":
        output = tmp_path / "hardlink.json"
        output.hardlink_to(spec)
    elif alias == "symlink":
        output = tmp_path / "linked.json"
        output.symlink_to(spec)
    elif alias == "symlink_parent":
        parent = tmp_path / "linked-parent"
        parent.symlink_to(tmp_path, target_is_directory=True)
        output = parent / spec.name
    elif alias == "input_symlink":
        source = tmp_path / "linked-input.json"
        source.symlink_to(spec)
    result = subprocess.run([sys.executable, str(CLI), "--spec", source, "--output", output],
                            capture_output=True, check=False, timeout=5)
    assert result.returncode == 2
    assert b"output must not replace the abstract spec" in result.stderr
    assert spec.read_bytes() == output.read_bytes() == original


@pytest.mark.parametrize(
    ("raw", "expected_error"),
    [
        (b'{"cases":{},"cases":{}}', b"duplicate JSON object key"),
        (b'{"cases":NaN}', b"unsupported JSON number"),
        (b'{"cases":Infinity}', b"unsupported JSON number"),
        (b'{"cases":1e999}', b"unsupported JSON number"),
        (b"[" * 5000 + b"]" * 5000, b"abstract spec"),
        (b" " * (runner.MAX_SPEC_BYTES + 1), b"abstract spec exceeds"),
    ],
)
def test_cli_rejects_malformed_specs_without_tracebacks(tmp_path, raw, expected_error):
    spec = tmp_path / "spec.json"
    spec.write_bytes(raw)
    output = tmp_path / "report.json"
    result = subprocess.run([sys.executable, str(CLI), "--spec", spec, "--output", output],
                            capture_output=True, check=False, timeout=5)
    assert result.returncode == 2
    assert expected_error in result.stderr
    assert b"Traceback" not in result.stderr
    assert not output.exists()


@pytest.mark.parametrize("source_kind", ["symlink", "symlink_parent", "fifo", "directory", "traversal"])
def test_cli_refuses_uncontained_spec(tmp_path, source_kind):
    real = tmp_path / "real"
    real.mkdir()
    spec = real / "spec.json"
    spec.write_bytes(runner.SPEC_PATH.read_bytes())
    if source_kind == "symlink":
        source = tmp_path / "link.json"
        source.symlink_to(spec)
    elif source_kind == "symlink_parent":
        parent = tmp_path / "link"
        parent.symlink_to(real, target_is_directory=True)
        source = parent / spec.name
    elif source_kind == "fifo":
        if not hasattr(os, "mkfifo"):
            pytest.skip("named pipes unavailable")
        source = tmp_path / "fifo"
        os.mkfifo(source)
    elif source_kind == "directory":
        source = real
    else:
        source = real / ".." / real.name / spec.name
    output = tmp_path / "report.json"
    result = subprocess.run([sys.executable, str(CLI), "--spec", source, "--output", output],
                            capture_output=True, check=False, timeout=5)
    assert result.returncode == 2
    assert b"Traceback" not in result.stderr
    assert not output.exists()


@pytest.mark.parametrize(
    "target_kind", ["same_spec", "committed_spec", "symlink", "symlink_parent", "directory", "traversal"],
)
def test_cli_refuses_uncontained_output(tmp_path, target_kind):
    spec = tmp_path / "spec.json"
    original = runner.SPEC_PATH.read_bytes()
    spec.write_bytes(original)
    unrelated = tmp_path / "unrelated.txt"
    unrelated.write_bytes(b"unchanged")
    if target_kind == "same_spec":
        output = spec
    elif target_kind == "committed_spec":
        output = runner.SPEC_PATH
    elif target_kind == "symlink":
        output = tmp_path / "report.json"
        output.symlink_to(unrelated)
    elif target_kind == "symlink_parent":
        parent = tmp_path / "link"
        parent.symlink_to(tmp_path, target_is_directory=True)
        output = parent / unrelated.name
    elif target_kind == "directory":
        output = tmp_path
    else:
        subdir = tmp_path / "sub"
        subdir.mkdir()
        output = subdir / ".." / unrelated.name
    result = subprocess.run([sys.executable, str(CLI), "--spec", spec, "--output", output],
                            capture_output=True, check=False, timeout=5)
    assert result.returncode == 2
    assert b"Traceback" not in result.stderr
    assert unrelated.read_bytes() == b"unchanged"
    assert spec.read_bytes() == runner.SPEC_PATH.read_bytes() == original


def test_contract_checker_rejects_invalid_abstract_spec(monkeypatch, tmp_path, capsys):
    (tmp_path / "abstract_spec.json").write_text('{"schema": NaN}')
    monkeypatch.setattr(contracts, "REPO_ROOT", tmp_path.parent)
    monkeypatch.setattr(contracts, "SCENARIO_FILES", [])
    monkeypatch.setattr(contracts, "DOCS_UNDER_CONTRACT", [])
    monkeypatch.setattr(contracts, "IO_SCENARIO_DIR", tmp_path)
    assert contracts.main() == 1
    assert "abstract_spec.json: unsupported JSON number" in capsys.readouterr().err


def test_scenario_harness_contract():
    assert not contracts._check_file(SCENARIO)
    data = json.loads(SCENARIO.read_bytes())
    assert data["layers"] == data["harness_contract"]["acceptance_path"] == ["l1_z3"]
    positive, negative = data["l1_z3"]["steps"]
    assert positive["expected_exit"] == 0
    assert negative["depends_on"] == [positive["id"]]
    assert negative["expected_exit"] == 1
    assert negative["expect_failure"] is True
    assert negative["expected_patterns"][0] == f'"controls_matched": {len(CONTROL_DIAGNOSTICS)}'
    for step in (positive, negative):
        artifact, = step["artifacts"]
        assert f"--output {{output_dir}}/{artifact}" in step["command"]
