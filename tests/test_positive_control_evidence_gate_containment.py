from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

import scripts.validate_starlette_positive_control_evidence as starlette
import scripts.validate_werkzeug_positive_control_evidence as werkzeug
from tests.test_starlette_positive_control_evidence_validator import EXACT_FILES
from tests.test_werkzeug_positive_control_machinery import build_candidate_bundle, build_valid_bundle

import positive_control_evidence_inputs as inputs

ROOT = Path(__file__).resolve().parents[1]
STARLETTE_ROOT = ROOT / starlette.ARTIFACT_ROOT_SUFFIX
REPORT = ROOT / "docs/analysis/2026-12-11-starlette-positive-control-execution.md"
FILES = {"starlette": EXACT_FILES, "werkzeug": sorted(werkzeug.EXPECTED_ARTIFACT_FILES)}
CASES = [(name, rel) for name, files in FILES.items() for rel in files]
JSON_CASES = [(name, rel) for name, rel in CASES if rel.endswith(".json")]


def make_bundle(name, tmp_path):
    if name == "starlette":
        target = tmp_path / "artifact"
        shutil.copytree(STARLETTE_ROOT, target)
        return target
    return build_valid_bundle(tmp_path)


def invoke(name, root, *, cli=False, report=None, capsys=None):
    args = [str(root)]
    if name == "starlette":
        if cli:
            if report is not None:
                args.extend(["--report", str(report)])
            assert starlette.main(args) == 1
            captured = capsys.readouterr()
            assert captured.err == ""
            return json.loads(captured.out)
        return starlette.validate(root, report)
    if cli:
        assert werkzeug.main(args + ["--repo-root", str(ROOT)]) == 1
        captured = capsys.readouterr()
        assert "Traceback" not in captured.err
        lines = captured.out.splitlines()
        assert lines[-1] == "outcome: not_established"
        return {"outcome": "not_established", "problems": [line.removeprefix("problem: ") for line in lines[:-1]]}
    return werkzeug._validate(root, ROOT)


def assert_refused(result, diagnostic):
    assert result["outcome"] == "not_established", result
    assert any(diagnostic in problem for problem in result["problems"]), result


@pytest.fixture
def track_open(monkeypatch):
    opened = []
    original = Path.open

    def track(path, *args, **kwargs):
        opened.append(path)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", track)
    return opened


def contaminate(path, kind, outside):
    if kind == "link":
        path.rename(outside)
        path.symlink_to(outside)
        return "symlink"
    path.unlink()
    if kind == "dangling":
        path.symlink_to(outside)
        return "symlink"
    if kind == "fifo":
        os.mkfifo(path)
        return "non-regular artifact"
    path.mkdir()
    return "unexpected directories"


@pytest.mark.parametrize(("name", "rel"), CASES)
@pytest.mark.parametrize("kind", ["link", "dangling", "fifo", "directory"])
def test_contaminated_artifact_hard_stops_before_any_evidence_open(name, rel, kind, tmp_path, track_open):
    bundle = make_bundle(name, tmp_path)
    diagnostic = contaminate(bundle / rel, kind, tmp_path / "outside")
    track_open.clear()
    result = invoke(name, bundle)
    assert_refused(result, diagnostic)
    assert any(rel in problem for problem in result["problems"])
    assert not track_open


@pytest.mark.parametrize("name", FILES)
@pytest.mark.parametrize("kind", ["root-link", "root-dangling", "ancestor-link", "ancestor-dangling", "lexical-dotdot", "input-dir-link"])
def test_symlinked_root_or_directory_is_not_followed(name, kind, tmp_path, track_open, capsys):
    bundle = make_bundle(name, tmp_path)
    link = tmp_path / "link"
    if kind.startswith("root"):
        link.symlink_to(bundle if kind == "root-link" else tmp_path / "missing")
        root = link
    elif kind == "input-dir-link":
        (bundle / "inputs").rename(tmp_path / "input-victim")
        (bundle / "inputs").symlink_to(tmp_path / "input-victim")
        root = bundle
    else:
        link.symlink_to(bundle.parent if kind != "ancestor-dangling" else tmp_path / "missing")
        root = link / bundle.name if kind != "lexical-dotdot" else link / ".." / bundle.parent.name / bundle.name
    track_open.clear()
    assert_refused(invoke(name, root, cli=True, capsys=capsys), "symlink")
    assert not track_open


@pytest.mark.parametrize("kind", ["link", "dangling", "fifo", "directory", "parent-link"])
def test_starlette_optional_report_contamination_is_zero_read(kind, tmp_path, track_open, capsys):
    bundle = make_bundle("starlette", tmp_path)
    report = tmp_path / "report.md"
    shutil.copyfile(REPORT, report)
    if kind == "parent-link":
        alias = tmp_path / "alias"
        alias.symlink_to(tmp_path)
        report = alias / report.name
    else:
        contaminate(report, kind, tmp_path / "report-victim")
    track_open.clear()
    assert_refused(invoke("starlette", bundle, cli=True, report=report, capsys=capsys), "containment violation")
    assert not track_open


@pytest.mark.parametrize("name", FILES)
def test_cli_fifo_returns_without_blocking(name, tmp_path):
    bundle = make_bundle(name, tmp_path)
    os.mkfifo(bundle / "extra.fifo")
    command = [sys.executable, str(ROOT / f"scripts/validate_{name}_positive_control_evidence.py"), str(bundle)]
    proc = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=10)
    assert proc.returncode == 1
    assert "Traceback" not in proc.stderr
    assert "not_established" in proc.stdout
    assert "non-regular artifact" in proc.stdout


@pytest.mark.parametrize("name", FILES)
def test_socket_is_not_opened(name, tmp_path, track_open):
    bundle = make_bundle(name, tmp_path)
    # A short relative bind path keeps long pytest temp directories below the
    # Unix socket address limit.
    with socket.socket(socket.AF_UNIX) as listener:
        cwd_fd = os.open(".", os.O_RDONLY)
        try:
            os.chdir(bundle)
            listener.bind("unexpected.sock")
        finally:
            os.fchdir(cwd_fd)
            os.close(cwd_fd)
        track_open.clear()
        assert_refused(invoke(name, bundle), "non-regular artifact")
        assert not track_open


@pytest.mark.parametrize(("name", "rel"), JSON_CASES)
@pytest.mark.parametrize("raw", [b'{"x":1,"x":2}', b'{"x":NaN}', b'{"x":Infinity}', b'{"x":1e999}', b'{"x":"\xff"}', b'{"x":', b"[]", b"null"])
def test_every_execution_json_is_strict(name, rel, raw, tmp_path):
    bundle = make_bundle(name, tmp_path)
    (bundle / rel).write_bytes(raw)
    message = "root must be an object" if raw in (b"[]", b"null") else "malformed or duplicate-key JSON"
    assert_refused(invoke(name, bundle), f"{rel}: {message}")


PATH_FIELDS = [
    ("run", ("runs", 0, "workdir"), "run workdir"),
    ("run", ("runs", 0, "input_dir"), "run input_dir"),
    ("run", ("runs", 0, "audit_json"), "audit_json"),
    ("run", ("runs", 0, "sarif_json"), "sarif_json"),
    ("run", ("runs", 0, "stdout"), "stdout"),
    ("run", ("runs", 0, "stderr"), "stderr"),
    ("audit", ("source_dir",), "audit source_dir"),
    ("audit", ("file_results", 0, "source_file"), "file_results[0].source_file is not a path string"),
    ("audit", ("findings", 0, "source_file"), "findings[0].source_file is not a path string"),
    ("audit", ("extraction_summary", "full_files", 0), "extraction summary full_files mismatch"),
    ("audit", ("skipped_rate_limited_files",), "skipped_rate_limited_files is not a string array"),
    ("triage", ("rows", 0, "file"), "triage file is not a path string"),
    ("snapshot", ("files", 0, "artifact_path"), "input snapshot artifact_path is not a path string"),
    ("snapshot", ("files", 0, "source_path"), "input snapshot source_path is not a path string"),
]
STARLETTE_PATH_FIELDS = [
    ("run", ("runs", 0, "command"), "run command is not a string"),
]
WERKZEUG_PATH_FIELDS = [
    ("run", ("runs", 0, "command", 9), "run command is not a JSON argv array of strings"),
    ("run", ("harness_provenance", "base_interpreter", "realpath"), "base_interpreter.realpath is not an absolute path"),
    ("run", ("harness_provenance", "base_interpreter", "path"), "base_interpreter.path"),
    ("run", ("harness_provenance", "base_interpreter", "installation_root"), "base_interpreter.installation_root"),
    ("run", ("harness_provenance", "environment_construction_cwd"), "environment_construction_cwd is not an absolute path"),
    ("run", ("harness_provenance", "python_executable"), "python_executable is not an absolute path"),
    ("run", ("harness_provenance", "uv_binary_path"), "uv_binary_path is not an absolute path"),
    ("run", ("harness_provenance", "venv_probe_cwd"), "venv_probe_cwd is not the build root"),
    ("run", ("harness_provenance", "environment_construction_env_values", "HOME"), "ephemeral directory value is not an absolute path: construction HOME"),
    ("run", ("harness_provenance", "venv_probe_runs", 0, "env", "PYTHONPATH"), "venv probe env PYTHONPATH is not an absolute pinned path"),
    ("run", ("harness_provenance", "venv_probe_runs", 0, "stdout_json", "executable"), "venv probe sys.executable"),
]


@pytest.mark.parametrize(("name", "artifact", "keys", "diagnostic"), [
    pytest.param(name, artifact, keys, diagnostic, id=f"{name}-{artifact}-" + ".".join(map(str, keys)))
    for name in FILES
    for artifact, keys, diagnostic in PATH_FIELDS + (WERKZEUG_PATH_FIELDS if name == "werkzeug" else STARLETTE_PATH_FIELDS)
])
@pytest.mark.parametrize("value", [None, [None], {}, True, 1], ids=["null", "array", "object", "bool", "int"])
def test_evidence_path_fields_reject_wrong_types(name, artifact, keys, diagnostic, value, tmp_path):
    bundle = build_candidate_bundle(tmp_path) if name == "werkzeug" else make_bundle(name, tmp_path)
    baseline = invoke(name, bundle)
    assert baseline["outcome"] == ("verified" if name == "starlette" else "valid"), baseline
    run_ids = (starlette if name == "starlette" else werkzeug).RUN_IDS
    paths = {
        "run": "run_manifest.json",
        "audit": f"{run_ids[0]}.audit.json",
        "triage": "triage_verdicts.json",
        "snapshot": "input_snapshot_manifest.json",
    }
    path = bundle / paths[artifact]
    data = json.loads(path.read_bytes())
    container = data
    for key in keys[:-1]:
        container = container[key]
    container[keys[-1]] = value
    path.write_text(json.dumps(data, allow_nan=False), encoding="utf-8")

    result = invoke(name, bundle)
    assert_refused(result, diagnostic)
    assert not any("validator internal error" in problem for problem in result["problems"])
    command = [sys.executable, str(ROOT / f"scripts/validate_{name}_positive_control_evidence.py"), str(bundle)]
    proc = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=10)
    assert proc.returncode == 1
    assert proc.stderr == ""
    if name == "starlette":
        assert json.loads(proc.stdout) == result
    else:
        assert proc.stdout.splitlines() == [
            *(f"problem: {problem}" for problem in result["problems"]),
            "outcome: not_established",
        ]


def test_werkzeug_reports_bad_source_path_even_with_wrong_file_count(tmp_path):
    bundle = make_bundle("werkzeug", tmp_path)
    assert invoke("werkzeug", bundle)["outcome"] == "valid"
    path = bundle / f"{werkzeug.RUN_IDS[0]}.audit.json"
    data = json.loads(path.read_bytes())
    data["file_results"].pop()
    data["file_results"][0]["source_file"] = []
    path.write_text(json.dumps(data, allow_nan=False), encoding="utf-8")
    result = invoke("werkzeug", bundle)
    assert_refused(result, "file_results does not cover exactly two files")
    assert_refused(result, "file_results[0].source_file is not a path string")


UTC_TIMESTAMP_FIELDS = [
    ("run_manifest.json", "started_at_utc", "run manifest"),
    ("run_manifest.json", "completed_at_utc", "run manifest"),
    ("input_snapshot_manifest.json", "extracted_at_utc", "input snapshot"),
]


@pytest.mark.parametrize("name", FILES)
@pytest.mark.parametrize(("artifact", "field", "label"), UTC_TIMESTAMP_FIELDS)
@pytest.mark.parametrize("value", [
    None, [], {}, False, 1797176482, "", "2026-12-12", "2026-12-12T08:00:00",
    "2026-12-12T08:00:00+00:00", "2026-12-12T08:00:00+09:00",
    "2026-12-12 08:00:00Z", "2026-02-29T08:00:00Z", "2026-12-12T08:00:60Z",
    "2026-12-12T08:00:00Z\n",
])
def test_top_level_timestamp_requires_utc_string(name, artifact, field, label, value, tmp_path):
    bundle = make_bundle(name, tmp_path)
    path = bundle / artifact
    data = json.loads(path.read_bytes())
    data[field] = value
    path.write_text(json.dumps(data, allow_nan=False), encoding="utf-8")

    result = invoke(name, bundle)
    assert_refused(result, f"{label} {field} is malformed or non-UTC")
    assert not any("validator internal error" in problem for problem in result["problems"])
    command = [sys.executable, str(ROOT / f"scripts/validate_{name}_positive_control_evidence.py"), str(bundle)]
    proc = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=10)
    assert proc.returncode == 1
    assert proc.stderr == ""
    if name == "starlette":
        assert json.loads(proc.stdout) == result
    else:
        assert proc.stdout.splitlines() == [
            *(f"problem: {problem}" for problem in result["problems"]),
            "outcome: not_established",
        ]


@pytest.mark.parametrize("name", FILES)
def test_top_level_timestamps_accept_fractional_seconds(name, tmp_path):
    bundle = make_bundle(name, tmp_path)
    baseline = invoke(name, bundle)
    assert baseline["outcome"] == ("verified" if name == "starlette" else "valid"), baseline
    for artifact, field, _ in UTC_TIMESTAMP_FIELDS:
        path = bundle / artifact
        data = json.loads(path.read_bytes())
        data[field] = data[field].split(".", 1)[0].removesuffix("Z") + ".123456Z"
        path.write_text(json.dumps(data), encoding="utf-8")
    assert invoke(name, bundle) == baseline


@pytest.mark.parametrize("digit", ["７", "٧"], ids=["fullwidth", "arabic-indic"])
@pytest.mark.parametrize(("name", "artifact", "field", "label", "run_index"), [
    *((name, artifact, field, label, None) for name in FILES for artifact, field, label in UTC_TIMESTAMP_FIELDS),
    ("werkzeug", "run_manifest.json", "started_at_utc", "run row", 0),
    ("werkzeug", "run_manifest.json", "started_at_utc", "run row", 1),
])
def test_timestamp_rejects_unicode_digits_past_microsecond_precision(
    name, artifact, field, label, run_index, digit, tmp_path, monkeypatch,
):
    bundle = make_bundle(name, tmp_path)
    baseline = invoke(name, bundle)
    assert baseline["outcome"] == ("verified" if name == "starlette" else "valid"), baseline
    path = bundle / artifact
    data = json.loads(path.read_bytes())
    row = data if run_index is None else data["runs"][run_index]
    prefix = row[field].split(".", 1)[0].removesuffix("Z")
    row[field] = f"{prefix}.123456{digit}Z"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    assert inputs.parse_utc_timestamp(row[field]) is None
    assert_refused_cli_and_library(name, bundle, f"{label} {field} is malformed or non-UTC")

    monkeypatch.setattr(inputs, "UTC_Z_RE", re.compile(inputs.UTC_Z_RE.pattern))
    assert inputs.parse_utc_timestamp(row[field]) == inputs.parse_utc_timestamp(f"{prefix}.1234567Z")
    assert invoke(name, bundle) == baseline


@pytest.mark.parametrize("name", FILES)
@pytest.mark.parametrize("duration", [0, 600.0], ids=["zero", "exact-timeout"])
def test_run_manifest_duration_bounds_are_inclusive(name, duration, tmp_path):
    bundle = make_bundle(name, tmp_path)
    baseline = invoke(name, bundle)
    assert baseline["outcome"] == ("verified" if name == "starlette" else "valid"), baseline
    run_manifest = bundle / "run_manifest.json"
    data = json.loads(run_manifest.read_bytes())
    data["runs"][0]["duration_seconds"] = duration
    run_manifest.write_text(json.dumps(data, allow_nan=False), encoding="utf-8")
    assert invoke(name, bundle) == baseline


@pytest.mark.parametrize("name", FILES)
@pytest.mark.parametrize(("field", "value"), [
    ("external_timeout_seconds", None),
    ("external_timeout_seconds", "600"),
    ("external_timeout_seconds", True),
    ("external_timeout_seconds", -1),
    ("external_timeout_seconds", 600.0),
    ("duration_seconds", None),
    ("duration_seconds", "12.5"),
    ("duration_seconds", False),
    ("duration_seconds", -1),
    ("duration_seconds", 600.001),
    pytest.param("duration_seconds", 10**400, id="large-integer-duration"),
    ("exit_code", None),
    ("exit_code", "0"),
    ("exit_code", False),
    ("exit_code", 0.0),
    ("order", None),
    ("order", "1"),
    ("order", True),
    ("order", -1),
    ("order", 1.0),
])
def test_run_manifest_numeric_fields_fail_closed(name, field, value, tmp_path):
    bundle = make_bundle(name, tmp_path)
    baseline = invoke(name, bundle)
    assert baseline["outcome"] == ("verified" if name == "starlette" else "valid"), baseline
    run_manifest = bundle / "run_manifest.json"
    data = json.loads(run_manifest.read_bytes())
    data["runs"][0][field] = value
    run_manifest.write_text(json.dumps(data, allow_nan=False), encoding="utf-8")

    if field == "duration_seconds" and type(value) in {int, float}:
        diagnostic = (
            "run duration violates the external wall-clock bound" if name == "starlette"
            else "run duration negative or exceeding the external timeout"
        )
    elif field in {"duration_seconds", "exit_code"} and name == "starlette":
        diagnostic = "run row exit/duration types invalid"
    else:
        diagnostic = {
            "external_timeout_seconds": "external timeout is not exactly integer 600",
            "duration_seconds": "run row duration is not a finite number",
            "exit_code": "run row exit code is not an integer",
            "order": "run rows are not exactly vulnerable order 1 then patched order 2",
        }[field]
    result = invoke(name, bundle)
    assert_refused(result, diagnostic)
    assert not any("validator internal error" in problem for problem in result["problems"])

    command = [sys.executable, str(ROOT / f"scripts/validate_{name}_positive_control_evidence.py"), str(bundle)]
    proc = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=10)
    assert proc.returncode == 1
    assert proc.stderr == ""
    if name == "starlette":
        assert json.loads(proc.stdout) == result
    else:
        assert proc.stdout.splitlines() == [
            *(f"problem: {problem}" for problem in result["problems"]),
            "outcome: not_established",
        ]


@pytest.mark.parametrize("name", FILES)
@pytest.mark.parametrize("value", [None, [], {}, True, 1], ids=["null", "array", "object", "bool", "int"])
@pytest.mark.parametrize(("artifact", "keys", "diagnostic"), [
    ("run", ("runs", 0, "run_id"), "run row run_id is not a string"),
    ("run", ("mumei_demo_commit",), "mumei_demo_commit is not a full lowercase commit sha"),
    ("audit", ("file_results", 0, "extraction_status"), "file extraction status is not recognized"),
    ("audit", ("verification_status",), "verification status"),
    ("patched_audit", ("verification_status",), "verification status"),
    ("audit", ("file_results", 0, "verification_status"), "verification status"),
    ("audit", ("file_results", 0, "function_verification"), "verification status"),
    ("audit", ("function_verification",), "verification status"),
    ("audit", ("findings", 0, "rule_id"), "finding rule_id is not a string"),
    ("audit", ("findings", 0, "evidence_tier"), "finding evidence_tier is not a string"),
    ("audit", ("findings", 0, "triage_bucket"), "finding triage_bucket is not a string"),
    ("audit", ("findings", 0, "fingerprint"), "finding fingerprint is not a string"),
    ("triage", ("rows", 0, "run_id"), "triage run_id is not a string"),
    ("triage", ("rows", 0, "fingerprint"), "triage fingerprint is not a string"),
    ("triage", ("rows", 0, "bucket"), "triage bucket is not a string"),
    ("triage", ("adjudication_state",), "adjudication state"),
    ("triage", ("positive_control_detection_state",), "detection state"),
])
def test_identifier_and_enum_types_fail_closed(name, value, artifact, keys, diagnostic, tmp_path):
    bundle = make_bundle(name, tmp_path) if name == "starlette" else build_candidate_bundle(tmp_path)
    assert invoke(name, bundle)["outcome"] == ("verified" if name == "starlette" else "valid")
    run_ids = (starlette if name == "starlette" else werkzeug).RUN_IDS
    path = bundle / {
        "run": "run_manifest.json",
        "audit": f"{run_ids[0]}.audit.json",
        "patched_audit": f"{run_ids[1]}.audit.json",
        "triage": "triage_verdicts.json",
    }[artifact]
    data = json.loads(path.read_bytes())
    row = data
    for key in keys[:-1]:
        row = row[key]
    if keys[-1] == "function_verification":
        value = {"probe": value}
        if len(keys) == 1:
            value = {"file": value}
    row[keys[-1]] = value
    path.write_text(json.dumps(data, allow_nan=False), encoding="utf-8")
    if name == "starlette":
        diagnostic = {
            ("adjudication_state",): "adjudication_state is not pending_independent_human",
            ("positive_control_detection_state",): "positive_control_detection_state",
        }.get(keys, diagnostic)
    assert_refused_cli_and_library(name, bundle, diagnostic)


def assert_refused_cli_and_library(name, bundle, diagnostic, *, report=None):
    result = invoke(name, bundle, report=report)
    assert_refused(result, diagnostic)
    assert not any("validator internal error" in problem for problem in result["problems"]), result
    command = [sys.executable, str(ROOT / f"scripts/validate_{name}_positive_control_evidence.py"), str(bundle)]
    if report is not None:
        command.extend(["--report", str(report)])
    proc = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=10)
    assert proc.returncode == 1
    assert proc.stderr == ""
    if name == "starlette":
        assert json.loads(proc.stdout) == result
    else:
        assert proc.stdout.splitlines() == [
            *(f"problem: {problem}" for problem in result["problems"]),
            "outcome: not_established",
        ]


def test_starlette_report_with_wrong_typed_bucket_fails_closed(tmp_path):
    bundle = make_bundle("starlette", tmp_path)
    path = bundle / "triage_verdicts.json"
    data = json.loads(path.read_bytes())
    data["rows"][0]["bucket"] = []
    path.write_text(json.dumps(data), encoding="utf-8")
    assert_refused_cli_and_library("starlette", bundle, "triage bucket is not a string", report=REPORT)


@pytest.mark.parametrize("name", FILES)
def test_reports_wrong_extraction_status_even_with_wrong_file_count(name, tmp_path):
    bundle = make_bundle(name, tmp_path)
    run_id = (starlette if name == "starlette" else werkzeug).RUN_IDS[0]
    path = bundle / f"{run_id}.audit.json"
    data = json.loads(path.read_bytes())
    data["file_results"].pop()
    data["file_results"][0]["extraction_status"] = []
    path.write_text(json.dumps(data), encoding="utf-8")
    assert_refused(invoke(name, bundle), "file_results does not cover exactly two files")
    assert_refused_cli_and_library(name, bundle, "file extraction status is not recognized")


def test_werkzeug_probe_with_wrong_typed_phase_fails_closed(tmp_path):
    bundle = make_bundle("werkzeug", tmp_path)
    path = bundle / "run_manifest.json"
    data = json.loads(path.read_bytes())
    data["harness_provenance"]["venv_probe_runs"][0]["phase"] = []
    path.write_text(json.dumps(data), encoding="utf-8")
    assert_refused_cli_and_library("werkzeug", bundle, "venv probe phase is not a string")


@pytest.mark.parametrize(("name", "rel"), CASES)
def test_evidence_open_refusal_is_controlled(name, rel, tmp_path, monkeypatch, capsys):
    bundle = make_bundle(name, tmp_path)
    victim = bundle / rel
    original = Path.open

    def deny(path, *args, **kwargs):
        if path == victim:
            raise PermissionError("Permission denied")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", deny)
    result = invoke(name, bundle, cli=True, capsys=capsys)
    assert_refused(result, "evidence input unreadable")
    assert str(victim) in result["problems"][0]
    assert result["problems"][0].endswith("Permission denied")


def test_starlette_optional_report_open_refusal_is_controlled(tmp_path, monkeypatch, capsys):
    bundle = make_bundle("starlette", tmp_path)
    original = Path.open

    def deny(path, *args, **kwargs):
        if path == REPORT:
            raise PermissionError("Permission denied")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", deny)
    assert_refused(invoke("starlette", bundle, cli=True, report=REPORT, capsys=capsys), "evidence input unreadable")


@pytest.mark.parametrize("name", FILES)
def test_clean_tree_reads_each_artifact_exactly_once(name, tmp_path, track_open):
    bundle = make_bundle(name, tmp_path)
    report = REPORT if name == "starlette" else None
    track_open.clear()
    result = invoke(name, bundle, report=report)
    assert result["outcome"] == ("verified" if name == "starlette" else "valid"), result
    assert sorted(track_open) == sorted([*(bundle / rel for rel in FILES[name]), *([report] if report else [])])


@pytest.mark.parametrize("name", FILES)
def test_tree_preflight_mutant_reads_evidence_before_refusing_link(name, tmp_path, monkeypatch, track_open):
    bundle = make_bundle(name, tmp_path)
    license_path = next(bundle.glob(f"{name}-LICENSE.*"))
    contaminate(license_path, "link", tmp_path / "license-victim")
    track_open.clear()
    assert_refused(invoke(name, bundle), "symlink")
    assert not track_open

    monkeypatch.setattr(starlette if name == "starlette" else werkzeug, "scan_execution_tree", lambda *_: FILES[name])
    assert_refused(invoke(name, bundle), "symlink")
    assert bundle / "target_manifest.json" in track_open
    assert license_path not in track_open


@pytest.mark.parametrize("name", FILES)
def test_unpinned_manifest_stops_before_opening_other_artifacts(name, tmp_path, track_open):
    bundle = make_bundle(name, tmp_path)
    manifest = bundle / "target_manifest.json"
    manifest.write_bytes(manifest.read_bytes() + b"\n")
    track_open.clear()
    assert_refused(invoke(name, bundle), "does not match the merged pre-registration digest")
    assert track_open == [manifest]


@pytest.mark.parametrize("name", FILES)
def test_permissive_parser_mutant_accepts_duplicate_sarif_key(name, tmp_path, monkeypatch):
    bundle = make_bundle(name, tmp_path)
    sarif = next(bundle.glob("*.sarif.json"))
    sarif.write_bytes(b'{"runs":[],"runs":[]}\n')
    assert_refused(invoke(name, bundle), f"{sarif.name}: malformed or duplicate-key JSON")
    monkeypatch.setattr(inputs.common, "strict_loads", json.loads)
    result = invoke(name, bundle)
    assert result["outcome"] == ("verified" if name == "starlette" else "valid"), result


def test_werkzeug_manifest_paths_cannot_open_files_outside_inventory(tmp_path, track_open):
    bundle = make_bundle("werkzeug", tmp_path)
    outside = tmp_path / "outside.json"
    outside.write_text("{}", encoding="utf-8")
    manifest = bundle / "run_manifest.json"
    doc = json.loads(manifest.read_bytes())
    doc["runs"][0]["audit_json"] = str(outside)
    doc["runs"][0]["sarif_json"] = "../outside.json"
    manifest.write_text(json.dumps(doc), encoding="utf-8")
    track_open.clear()
    assert_refused(invoke("werkzeug", bundle), "not the exact artifact filename")
    assert len(track_open) == len(FILES["werkzeug"])
    assert all(path.is_relative_to(bundle) for path in track_open)


def assert_scalar_rejected(name, bundle, diagnostic):
    result = invoke(name, bundle)
    assert_refused(result, diagnostic)
    command = [sys.executable, str(ROOT / f"scripts/validate_{name}_positive_control_evidence.py"), str(bundle)]
    proc = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=10)
    assert proc.returncode == 1
    assert proc.stderr == ""
    if name == "starlette":
        assert json.loads(proc.stdout) == result
    else:
        assert proc.stdout.splitlines() == [
            *(f"problem: {problem}" for problem in result["problems"]),
            "outcome: not_established",
        ]


@pytest.mark.parametrize("name", FILES)
@pytest.mark.parametrize("transform", [float, bool, str, lambda _: None, lambda _: [], lambda _: {}],
                         ids=["equal-float", "bool", "string", "null", "array", "object"])
def test_snapshot_bytes_requires_exact_integer(name, transform, tmp_path):
    bundle = make_bundle(name, tmp_path)
    assert invoke(name, bundle)["outcome"] == ("verified" if name == "starlette" else "valid")
    path = bundle / "input_snapshot_manifest.json"
    data = json.loads(path.read_bytes())
    row = data["files"][0]
    row["bytes"] = transform(row["bytes"])
    path.write_text(json.dumps(data, allow_nan=False), encoding="utf-8")
    assert_scalar_rejected(name, bundle, "input snapshot bytes is not an integer")


@pytest.mark.parametrize(("expected", "value"), [
    (True, 1), (True, 1.0), (True, "true"), (True, None), (True, []), (True, {}),
    (False, 0), (False, 0.0),
])
def test_werkzeug_candidate_match_requires_exact_boolean(expected, value, tmp_path):
    bundle = build_candidate_bundle(tmp_path)
    path = bundle / "triage_verdicts.json"
    data = json.loads(path.read_bytes())
    if not expected:
        audit_path = bundle / f"{werkzeug.RUN_IDS[0]}.audit.json"
        audit = json.loads(audit_path.read_bytes())
        audit["findings"][0]["message"] = "Unrelated machine finding"
        audit_path.write_text(json.dumps(audit), encoding="utf-8")
        data["positive_control_detection_state"] = "missed_no_machine_candidate"
        data["rows"][0]["bucket"] = "unadjudicated_machine_finding"
        data["rows"][0]["candidate_match"] = False
        path.write_text(json.dumps(data), encoding="utf-8")
    assert invoke("werkzeug", bundle)["outcome"] == "valid"
    assert data["rows"][0]["candidate_match"] is expected
    data["rows"][0]["candidate_match"] = value
    path.write_text(json.dumps(data, allow_nan=False), encoding="utf-8")
    assert_scalar_rejected("werkzeug", bundle, "triage candidate_match is not a boolean")


def test_werkzeug_reports_wrong_candidate_type_in_extra_triage_row(tmp_path):
    bundle = build_candidate_bundle(tmp_path)
    path = bundle / "triage_verdicts.json"
    data = json.loads(path.read_bytes())
    data["rows"].append(dict(data["rows"][0], candidate_match=1))
    path.write_text(json.dumps(data), encoding="utf-8")
    assert_refused(invoke("werkzeug", bundle), "triage row count does not match machine finding count")
    assert_scalar_rejected("werkzeug", bundle, "triage candidate_match is not a boolean at row 1")


@pytest.mark.parametrize("name", FILES)
@pytest.mark.parametrize("keys", [
    ("total_files",),
    ("extraction_summary", "total_files"),
    ("extraction_summary", "full_count"),
    ("extraction_summary", "partial_count"),
    ("extraction_summary", "failed_count"),
    ("rows", 0, "finding_index"),
], ids=["audit-total", "extraction-total", "full-count", "partial-count", "failed-count", "finding-index"])
@pytest.mark.parametrize("kind", ["integral-float", "bool", "negative", "null", "string", "wrong-int"])
def test_audit_counts_and_finding_index_require_exact_integers(name, keys, kind, tmp_path):
    bundle = build_candidate_bundle(tmp_path) if name == "werkzeug" else make_bundle(name, tmp_path)
    baseline = invoke(name, bundle)
    assert baseline["outcome"] == ("verified" if name == "starlette" else "valid"), baseline
    wrong_type = kind in {"integral-float", "bool", "null", "string"}
    if keys[0] == "rows":
        path = bundle / "triage_verdicts.json"
        if wrong_type:
            diagnostic = "triage finding_index is not an integer"
        else:
            diagnostic = "triage row ordering mismatch" if name == "starlette" else "recomputation: finding_index"
    else:
        run_ids = (starlette if name == "starlette" else werkzeug).RUN_IDS
        path = bundle / f"{run_ids[0]}.audit.json"
        if keys[0] == "extraction_summary":
            diagnostic = f"extraction summary {keys[-1]} " + ("is not an integer" if wrong_type else "mismatch")
        else:
            diagnostic = "audit total_files is not an integer" if wrong_type else "cover exactly two files"
    data = json.loads(path.read_bytes())
    container = data
    for key in keys[:-1]:
        container = container[key]
    expected = container[keys[-1]]
    assert type(expected) is int and expected >= 0
    container[keys[-1]] = {
        "integral-float": float(expected),
        "bool": bool(expected),
        "negative": -1,
        "null": None,
        "string": str(expected),
        "wrong-int": expected + 1,
    }[kind]
    path.write_text(json.dumps(data, allow_nan=False), encoding="utf-8")

    result = invoke(name, bundle)
    assert_refused(result, diagnostic)
    assert not any("validator internal error" in problem for problem in result["problems"])

    command = [sys.executable, str(ROOT / f"scripts/validate_{name}_positive_control_evidence.py"), str(bundle)]
    proc = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=10)
    assert proc.returncode == 1
    assert proc.stderr == ""
    if name == "starlette":
        assert json.loads(proc.stdout) == result
    else:
        assert proc.stdout.splitlines() == [
            *(f"problem: {problem}" for problem in result["problems"]),
            "outcome: not_established",
        ]
