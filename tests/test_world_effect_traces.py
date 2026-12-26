"""Exercise live line-read observations and compare them with the upstream checker."""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_scenario_contracts as contracts  # noqa: E402
import run_world_effect_traces as runner  # noqa: E402
from scenario_evidence import EvidenceError, resolve_environment_premises  # noqa: E402

PREMISE = "io.trace-capture-fidelity"
SCENARIO = runner.SCENARIO_DIR / "scenario.json"
REPORT = "world_effect_trace_checks.json"


def load(path):
    return json.loads(path.read_bytes())


def invoke(*args, env=None):
    return subprocess.run(
        [sys.executable, str(runner.SCRIPT), *map(str, args)],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=60, check=False,
    )


@pytest.fixture(scope="module")
def mumei_args():
    configured = os.environ.get("MUMEI_BIN")
    if configured is None:
        for binary in (runner.DEFAULT_BIN, runner.DEFAULT_BIN.parent.parent / "release" / "mumei"):
            if binary.is_file() and os.access(binary, os.X_OK):
                break
        else:
            pytest.skip("mumei binary is not available")
        return ["--mumei-bin", binary]
    return []


@pytest.fixture(scope="module")
def output(tmp_path_factory, mumei_args):
    path = tmp_path_factory.mktemp("live-worlds")
    result = invoke("--output-dir", path, *mumei_args)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {"checks_matched": 8}
    return path


def test_symlinked_tmpdir_preserves_kill_capture(tmp_path, mumei_args):
    real_tmp = tmp_path / "scratch"
    real_tmp.mkdir()
    linked_tmp = tmp_path / "linked-scratch"
    linked_tmp.symlink_to(real_tmp, target_is_directory=True)
    output = tmp_path / "output"
    result = invoke("--output-dir", output, *mumei_args, env={**os.environ, "TMPDIR": str(linked_tmp)})
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {"checks_matched": 8}
    assert load(output / REPORT)["kill_worker_returncode"] == -signal.SIGKILL
    assert list(real_tmp.iterdir()) == []


def test_explicit_worker_input_symlink_is_refused(tmp_path):
    source = tmp_path / "input.txt"
    source.write_bytes(b"first\n")
    link = tmp_path / "linked-input"
    link.symlink_to(source)
    log = tmp_path / "kill-events.jsonl"
    result = invoke("--kill-worker", link, log)
    assert result.returncode == 2
    assert "read source is a symlink" in result.stderr
    assert not log.exists()


@pytest.mark.parametrize(
    ("trace", "profile", "status", "exit_code", "projected", "terminal", "failures", "uncovered"),
    [
        ("ideal", "ideal", "checked", 0, True, True, (), None),
        ("error", "error", "checked", 0, True, False, (), None),
        ("kill", "kill", "unchecked", 3, True, False,
         ("world_uncovered_responses", "external_intervention"), ("aborted", "incomplete_execution")),
        ("error", "ideal", "inconsistent", 1, True, False,
         ("world_uncovered_responses", "abnormal_termination"), ("error_response", "model_unsupported")),
        ("kill", "kill_with_postconditions", "inconsistent", 1, True, False,
         ("kill_prefix_terminal_postconditions", "world_uncovered_responses", "external_intervention"),
         ("aborted", "incomplete_execution")),
        ("kill", "ideal", "inconsistent", 1, True, False,
         ("kill_prefix_terminal_postconditions", "world_scheduler_mismatch",
          "world_uncovered_responses", "external_intervention"), ("aborted", "incomplete_execution")),
        ("ideal", "unspecified_resources", "unchecked", 3, True, False, ("world_resources_unspecified",), None),
        ("incomplete_capture", "ideal", "unchecked", 3, False, False, ("capture_incomplete",), None),
    ],
)
def test_world_check_matrix(output, trace, profile, status, exit_code, projected, terminal, failures, uncovered):
    summary = load(output / REPORT)
    assert summary["environment_premise_ids"] == [PREMISE]
    assert len(summary["checks"]) == 8
    row, = (r for r in summary["checks"] if (r["trace"], r["profile"]) == (trace, profile))
    report = row["report"]
    assert row["exit_code"] == exit_code
    assert report["status"] == status
    assert {failure["kind"] for failure in report["failures"]} == set(failures)
    world = report["world"]
    assert world["environment_premise_ids"] == [PREMISE]
    assert world["projection_available"] is projected
    assert world["terminal_postconditions_evaluated"] is terminal
    assert world["uncovered_responses"] == (
        [{"request_sequence": 4, "kind": uncovered[0], "classification": uncovered[1]}] if uncovered else []
    )
    assert [(event["sequence"], event["kind"]) for event in world["observed_effects"]] == {
        "ideal": [(1, "request"), (3, "commit"), (4, "request"), (6, "commit"), (7, "request"), (8, "commit")],
        "error": [(1, "request"), (3, "commit"), (4, "request"), (5, "error_response")],
        "kill": [(1, "request"), (3, "commit"), (4, "request")],
        "incomplete_capture": [],
    }[trace]


@pytest.mark.parametrize(
    ("name", "termination", "requests", "results"),
    [
        ("ideal", "normal", ["r1", "r2", "r3"],
         [{"status": "ok", "line": "first"}, {"status": "ok", "line": "終"}, {"status": "eof"}]),
        ("error", "abnormal", ["r1", "r2"], [{"status": "ok", "line": "first"}, {"status": "error", "error": "EBADF"}]),
        ("kill", "external_intervention", ["r1", "r2"], [{"status": "ok", "line": "first"}]),
    ],
)
def test_live_capture(output, name, termination, requests, results):
    trace = load(output / f"world_{name}_trace.json")
    assert trace["capture"]["runtime_observed"] is True
    assert trace["capture"]["capture_complete"] is True
    assert trace["termination"]["kind"] == termination
    events = trace["events"]
    assert [e["sequence"] for e in events] == list(range(1, len(events) + 1))
    request_events = [e for e in events if e["kind"] == "file_line_read_request"]
    response_events = [e for e in events if e["kind"] == "file_line_read_response"]
    internal = [e for e in events if e["kind"] == "internal_state_transition"]
    assert [e["request_id"] for e in request_events] == requests
    assert [e["arguments"] for e in request_events] == [{"path": "input.txt"}] * len(requests)
    assert [e["request_id"] for e in response_events] == requests[:len(results)]
    assert [e["result"] for e in response_events] == results
    assert all(e["visibility"] == "observable" for e in request_events + response_events)
    assert all(e["visibility"] == "internal" and e["request_id"] is None for e in internal)
    assert len(internal) == sum(r["status"] == "ok" for r in results)


def test_kill_wait_status_and_log(output):
    assert load(output / REPORT)["kill_worker_returncode"] == -signal.SIGKILL
    trace = load(output / "world_kill_trace.json")
    assert [json.loads(line) for line in (output / "kill-events.jsonl").read_bytes().splitlines()] == trace["events"]
    assert trace["events"][-1]["kind"] == "file_line_read_request"
    assert trace["events"][-1]["request_id"] == "r2"


def test_incomplete_capture_is_only_a_derived_control(output):
    ideal = load(output / "world_ideal_trace.json")
    control = load(output / "world_incomplete_capture_trace.json")
    assert control["events"] == ideal["events"]
    assert control["capture"]["capture_complete"] is False
    assert control["termination"]["kind"] == "incomplete_capture"


def test_upstream_schemas(output):
    upstream = Path(os.environ.get("MUMEI_REPO", ROOT.parent / "mumei")) / "schema"
    if "MUMEI_REPO" not in os.environ and not upstream.is_dir():
        pytest.skip("upstream schema checkout is not available")
    groups = {
        "effect-trace": (load(p) for p in output.glob("world_*_trace.json")),
        "effect-trace-profile": (load(p) for p in (runner.SCENARIO_DIR / "profiles").glob("*.json")),
        "effect-trace-check": (row["report"] for row in load(output / REPORT)["checks"]),
    }
    for schema, instances in groups.items():
        validator = Draft202012Validator(load(upstream / f"{schema}.schema.json"))
        for instance in instances:
            validator.validate(instance)


def test_empty_file_emits_request_and_eof(tmp_path):
    path = tmp_path / "empty.txt"
    path.touch()
    events = []
    assert runner.read_lines(path, events.append) == "normal"
    assert [(e["kind"], e["request_id"], e["result"]) for e in events] == [
        ("file_line_read_request", "r1", None),
        ("file_line_read_response", "r1", {"status": "eof"}),
    ]


def test_missing_binary(tmp_path):
    output = tmp_path / "output"
    result = invoke("--mumei-bin", tmp_path / "missing", "--output-dir", output)
    assert result.returncode == 2
    assert "Mumei binary is missing or not executable" in result.stderr
    assert not output.exists()


def test_malformed_executable_does_not_publish(tmp_path):
    binary = tmp_path / "mumei"
    binary.write_text("not an executable format", encoding="utf-8")
    binary.chmod(0o700)
    output = tmp_path / "output"
    result = invoke("--mumei-bin", binary, "--output-dir", output)
    assert result.returncode == 2
    assert "Exec format error" in result.stderr
    assert not output.exists()


def test_worker_exits_before_boundary(tmp_path):
    path = tmp_path / "input.txt"
    path.touch()
    log = tmp_path / "log.jsonl"
    with pytest.raises(RuntimeError, match="did not signal the flushed r2 boundary"):
        runner.capture_kill(path, log)
    assert [json.loads(line)["request_id"] for line in log.read_bytes().splitlines()] == ["r1", "r1"]


def test_worker_timeout_reaps_and_closes_pipes(monkeypatch, tmp_path):
    popen = subprocess.Popen
    workers = []

    def silent_worker(_command, **kwargs):
        worker = popen([sys.executable, "-c", "import sys; sys.stdin.buffer.read(1)"], **kwargs)
        workers.append(worker)
        return worker

    monkeypatch.setattr(runner.subprocess, "Popen", silent_worker)
    monkeypatch.setattr(runner, "TIMEOUT", 0.05)
    with pytest.raises(RuntimeError, match="did not signal the flushed r2 boundary"):
        runner.capture_kill(tmp_path / "input.txt", tmp_path / "log.jsonl")
    worker, = workers
    assert worker.returncode == -signal.SIGKILL
    assert worker.stdin.closed and worker.stdout.closed
    with pytest.raises(ChildProcessError):
        os.waitpid(worker.pid, os.WNOHANG)


def test_oversize_worker_line_is_not_logged(tmp_path, monkeypatch):
    path = tmp_path / "input.txt"
    path.write_bytes(b"x" * 5 + b"\n")
    monkeypatch.setattr(runner, "MAX_JSON_BYTES", 4)
    events = []
    with pytest.raises(ValueError, match="input line exceeds"):
        runner.read_lines(path, events.append)
    assert [event["kind"] for event in events] == ["file_line_read_request"]


@pytest.mark.parametrize(
    ("case", "message"),
    [
        ("traversal", "parent traversal"),
        ("root_symlink", "output root is a symlink"),
        ("parent_symlink", "output root parent component is a symlink"),
        ("artifact_symlink", "write target escapes the output root"),
        ("file", "output root exists and is not a directory"),
        ("artifact_directory", "output artifact exists and is not a regular file"),
    ],
)
def test_invalid_output_path(tmp_path, case, message):
    output = tmp_path / "output"
    protected = tmp_path / "protected"
    protected.mkdir()
    sentinel = protected / "sentinel"
    sentinel.write_bytes(b"untouched")
    if case == "traversal":
        output = output / ".." / "protected"
    elif case == "root_symlink":
        output.symlink_to(protected, target_is_directory=True)
    elif case == "parent_symlink":
        output.symlink_to(protected, target_is_directory=True)
        output /= "child"
    elif case == "artifact_symlink":
        output.mkdir()
        (output / REPORT).symlink_to(sentinel)
    elif case == "file":
        output.touch()
    else:
        output.mkdir()
        (output / REPORT).mkdir()
    result = invoke("--mumei-bin", tmp_path / "missing", "--output-dir", output)
    assert result.returncode == 2
    assert message in result.stderr
    assert list(protected.iterdir()) == [sentinel]
    assert sentinel.read_bytes() == b"untouched"
    if case in {"artifact_symlink", "artifact_directory"}:
        assert list(output.iterdir()) == [output / REPORT]


def test_checker_requires_json_on_stdout(tmp_path):
    binary = tmp_path / "mumei"
    binary.write_text("#!/bin/sh\nprintf '%s\\n' '{\"status\":\"checked\"}' >&2\nexit 2\n", encoding="utf-8")
    binary.chmod(0o700)
    with pytest.raises(ValueError, match="did not emit a JSON check report"):
        runner.check_trace(binary, tmp_path, runner.CHECKS[0], {})


@pytest.mark.parametrize(
    ("field", "value", "exit_code"),
    [
        ("proof_relationship", "deductive_proof", 0),
        ("total_event_count", 0, 0),
        ("runtime_observation_present", 1, 0),
        ("unexpected_field", "not in the report schema", 0),
        ("status", "checked", 3),
    ],
)
def test_checker_rejects_boundary_or_exit_mismatch(output, monkeypatch, field, value, exit_code):
    report = load(output / REPORT)["checks"][0]["report"]
    report[field] = value
    monkeypatch.setattr(runner, "run_checker", lambda _: (exit_code, json.dumps(report).encode()))
    with pytest.raises(ValueError, match="unexpected Mumei diagnostic"):
        runner.check_trace(Path("unused"), output, runner.CHECKS[0], load(output / "world_ideal_trace.json"))


def test_checker_rejects_oversized_stdout(monkeypatch):
    monkeypatch.setattr(runner, "MAX_JSON_BYTES", 32)
    with pytest.raises(ValueError, match="checker stdout exceeds"):
        runner.run_checker([sys.executable, "-c", "print('a' * 32)"])


def test_checker_times_out(monkeypatch):
    monkeypatch.setattr(runner, "TIMEOUT", 0.05)
    with pytest.raises(TimeoutError, match="checker timed out"):
        runner.run_checker([sys.executable, "-c", "import time; time.sleep(30)"])


def test_scenario_contract_and_assumed_premise():
    scenario = load(SCENARIO)
    assert contracts._check_file(SCENARIO) == []
    premise, = resolve_environment_premises(scenario, SCENARIO.parent)
    assert (premise["id"], premise["status"]) == (PREMISE, "assumed")
    step, = scenario["l1_z3"]["steps"]
    assert step["expected_exit"] == 0
    assert set(step["artifacts"]) == {
        "world_ideal_trace.json", "world_error_trace.json", "world_kill_trace.json",
        "world_incomplete_capture_trace.json", "kill-events.jsonl", REPORT,
    }
    assert set(premise["dependent_evidence_refs"]) == set(step["artifacts"]) - {"world_incomplete_capture_trace.json"}
    with pytest.raises(EvidenceError, match="unknown premise ID"):
        resolve_environment_premises({"environment_premise_ids": ["unknown"]}, SCENARIO.parent)
