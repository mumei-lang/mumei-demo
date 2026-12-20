"""Conformance, failure boundaries, and scenario wiring for the H3 IO demo."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_scenario_contracts as contracts  # noqa: E402
import run_io_behavioral_refinement as runner  # noqa: E402
from io_behavioral_refinement_concrete import Event, Trace, read_all_lines  # noqa: E402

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
    row = next(row for row in report["observations"] if row["id"] == case_id)
    assert row["status"] == "PASS"
    assert row["diagnostic"] is None
    assert row["termination"] == termination
    assert row["capture_complete"] is True
    assert row["pending_request_at_checked_prefix"] == pending
    assert [event["kind"] for event in row["observable_events"]] == observable_kinds
    if case_id == "normal":
        assert [event["value"] for event in row["observable_events"] if event["kind"] == "line"] == [
            "first", "", "終"
        ]


CONTROL_DIAGNOSTICS = {
    "response_before_request": "response_correspondence",
    "wrong_response_id": "response_correspondence",
    "duplicate_response": "response_correspondence",
    "wrong_payload": "response_value",
    "premature_eof": "premature_or_invalid_eof",
    "request_after_eof": "event_after_eof",
    "unfinished_normal": "unfinished_normal_request",
    "empty_normal": "missing_eof",
    "incomplete_capture": "incomplete_capture",
    "unsupported_effect": "unsupported_event",
    "unmodeled_abort": "unexpected_modeled_read_failure",
    "abort_as_success": "unfinished_normal_request",
}


def test_negative_controls():
    report, code = runner.run_scenario(runner.SPEC_PATH.read_bytes(), controls=True)
    assert code == 1
    assert report["summary"]["controls_matched"] == len(CONTROL_DIAGNOSTICS)
    assert len(report["controls"]) == len(CONTROL_DIAGNOSTICS)
    assert {row["id"]: row["diagnostic"] for row in report["controls"]} == CONTROL_DIAGNOSTICS
    assert all(row["status"] == "REJECTED" for row in report["controls"])
    assert all(row["diagnostic"] == row["expected_diagnostic"] for row in report["controls"])


def test_negative_control_fails_when_expected_diagnostic_changes(monkeypatch):
    original = runner.negative_controls

    def wrong_expected(*args):
        first, *rest = original(*args)
        return [(first[0], first[1], "wrong"), *rest]

    monkeypatch.setattr(runner, "negative_controls", wrong_expected)
    report, code = runner.run_scenario(runner.SPEC_PATH.read_bytes(), controls=True)
    assert code == 2
    assert report["summary"]["controls_matched"] == len(CONTROL_DIAGNOSTICS) - 1


def test_negative_control_fails_when_mutation_is_not_rejected(monkeypatch):
    monkeypatch.setattr(
        runner, "negative_controls", lambda normal, aborted: [("no_mutation", normal, "unsupported_event")]
    )
    report, code = runner.run_scenario(runner.SPEC_PATH.read_bytes(), controls=True)
    assert code == 2
    assert report["controls"][0]["status"] == "PASS"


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
    text = runner.SPEC_PATH.read_text()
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


def test_contract_checker_rejects_invalid_abstract_spec(monkeypatch, tmp_path, capsys):
    (tmp_path / "abstract_spec.json").write_text('{"schema": NaN}')
    monkeypatch.setattr(contracts, "REPO_ROOT", tmp_path.parent)
    monkeypatch.setattr(contracts, "SCENARIO_FILES", [])
    monkeypatch.setattr(contracts, "DOCS_UNDER_CONTRACT", [])
    monkeypatch.setattr(contracts, "IO_SCENARIO_DIR", tmp_path)
    assert contracts.main() == 1
    assert "abstract_spec.json: unsupported JSON number: NaN" in capsys.readouterr().err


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
