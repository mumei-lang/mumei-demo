from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from scripts import run_lane_d_field_bench as bench


def test_only_pinned_verified_finding_counts():
    case = {"target_function": "Div32", "defect_message_pattern": "quotient overflow"}
    matching = {
        "category": "code",
        "evidence_tier": "verified_defect_evidence",
        "source_file": "buggy.go",
        "message": "Div32 quotient overflow",
    }
    report = {"spec_extracted": True, "findings": [
        matching,
        {**matching, "source_file": "other.go"},
        {**matching, "message": "Div32 postcondition failed"},
        {**matching, "evidence_tier": "llm_hypothesis"},
    ]}
    process = {"process_status": "exited", "exit_code": 1, "stdout": json.dumps(report)}
    assert bench.score_audit(case, process, "buggy.go")["matching_defect_findings"] == 1
    assert bench.score_audit(case, process, "fixed.go")["matching_defect_findings"] == 0


@pytest.mark.parametrize(("stdout", "exit_code"), [
    ("not json", 1),
    ('{"findings": [], "spec_extracted": false}', 2),
    ('{"findings": [], "spec_extracted": true}', 2),
])
def test_failed_audit_is_not_a_clean_result(stdout, exit_code):
    process = {"process_status": "exited", "exit_code": exit_code, "stdout": stdout}
    result = bench.score_audit({"target_function": "f", "defect_message_pattern": "^f$"}, process, "file.py")
    assert result["status"] == "unscorable"


def test_extraction_counts_all_atoms_and_missing_clauses():
    process = {"process_status": "exited", "exit_code": 0, "stderr": ""}
    result = bench.score_extraction(process, '{"atoms":[{"requires":["x > 0"], "ensures":["result > 0"]}, {}]}')
    assert result["status"] == "extracted"
    assert result["counts"] == {"atoms": 2, "requires": 1, "ensures": 1}
    str_result = bench.score_extraction(
        process, '{"atoms":[{"name":"f","requires":"x > 0","ensures":"result >= 0"},{"requires":"   ","ensures":"true"}]}'
    )
    assert str_result["status"] == "extracted"
    assert str_result["counts"] == {"atoms": 2, "requires": 1, "ensures": 2}
    assert bench.score_extraction(process, '{"atoms":[{"requires":123}]}')["reason"] == "missing or invalid forge atoms"
    assert bench.score_extraction(process, '{"atoms":[{"requires":[123]}]}')["reason"] == "missing or invalid forge atoms"
    assert bench.score_extraction(process, '{"atoms":[]}')["reason"] == "no forge atoms"
    assert bench.score_extraction(process, "broken")["reason"] == "missing or invalid forge atoms"
    assert bench.score_extraction({**process, "exit_code": 1, "stderr": "missing credentials\n"}, "") == {
        "status": "extraction_failed", "reason": "missing credentials", "counts": None,
    }


def test_empty_summary_has_no_verification_timings():
    summary = bench.summarize([])
    assert summary["real_bug_detection"]["total"] == 0
    assert summary["automatic_spec_generation"]["total_variants"] == 0
    assert summary["human_editing_required"] == {}
    assert all(row["seconds"] is None for row in summary["verification_time_seconds"]["by_stage"].values())


@pytest.mark.parametrize(("report", "outcome"), [
    ({"status": "success", "atom": "f", "outcome_class": "passed"}, "proven"),
    ({"status": "success", "verified": 0}, "inconclusive"),
])
def test_direct_verification_requires_a_proven_atom(tmp_path, monkeypatch, report, outcome):
    module = tmp_path / "example.mm"
    module.write_text("atom f() -> i64 body: 0;")
    monkeypatch.setattr(bench, "run_command", lambda *args: {
        "exit_code": 0, "stdout": json.dumps(report), "seconds": 0.01,
    })
    result = bench.verify_modules([module], tmp_path, {}, tmp_path, Path("/mumei"), "not_produced")
    assert result["status"] == "attempted"
    assert result["modules"][0]["result"]["outcome"] == outcome


def test_command_gets_only_deterministic_child_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("LD_LIBRARY_PATH", "/test/linux/lib")
    monkeypatch.setenv("DYLD_LIBRARY_PATH", "/test/macos/lib")
    monkeypatch.setenv("LLM_API_KEY", "test-placeholder")
    monkeypatch.setenv("OPENAI_API_KEY", "test-placeholder")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-placeholder")
    env = bench.child_environment(tmp_path, Path("/mumei"))
    assert env["LD_LIBRARY_PATH"] == "/test/linux/lib"
    assert env["DYLD_LIBRARY_PATH"] == "/test/macos/lib"
    assert env["OPENAI_API_KEY"] == env["LLM_API_KEY"] == ""
    assert "OPENROUTER_API_KEY" not in env
    assert env["PYTHON_DOTENV_DISABLED"] == "1"
    process = bench.run_command(["/nonexistent/lane-d-test"], tmp_path, env, tmp_path)
    assert process["process_status"] == "startup_failed"
    assert process["exit_code"] is None


@pytest.mark.parametrize("launcher", [".venv/bin/mumei-agent", "target/debug/mumei"])
def test_tool_revision_does_not_use_demo_git_commit(monkeypatch, launcher):
    head = "a" * 40
    path = (bench.ROOT / launcher).parent

    def git_revision(command, **kwargs):
        assert command == ["git", "-C", str(path), "rev-parse", "--show-toplevel", "HEAD"]
        return subprocess.CompletedProcess(command, 0, f"{bench.ROOT}\n{head}\n")

    monkeypatch.setattr(bench.subprocess, "run", git_revision)
    assert bench.revision(path) == head
    assert bench.revision(path, excluded_root=bench.ROOT) is None


def test_sanitize_base_url_strips_userinfo_query_and_fragment():
    raw = "https://user:pass@openrouter.ai:8443/api/v1/?api_key=secret#frag"
    assert bench.sanitize_base_url(raw) == "https://openrouter.ai:8443/api/v1"


@pytest.mark.parametrize(
    "extra_args",
    [
        ["--llm-model", "openai/gpt-6-luna"],
        ["--llm-base-url", "https://openrouter.ai/api/v1"],
        ["--llm-temperature", "0"],
        ["--llm-timeout", "120"],
        ["--preflight-dir", "/tmp/pf"],
    ],
)
def test_llm_options_require_enable_flag(extra_args):
    parser = bench.build_parser()
    args = parser.parse_args(
        ["--mumei-bin", "/m", "--mumei-agent-bin", "/a", "--output", "/o.json", *extra_args]
    )
    with pytest.raises(SystemExit):
        bench.resolve_llm_config(args, parser)


@pytest.mark.parametrize(
    "extra_args",
    [
        ["--enable-llm-arm", "--llm-model", "gpt-4o"],  # missing provider prefix on openrouter.ai
        ["--enable-llm-arm", "--llm-model", "   "],
        ["--enable-llm-arm", "--llm-base-url", "not-a-url"],
        ["--enable-llm-arm", "--llm-temperature", "-0.1"],
        ["--enable-llm-arm", "--llm-temperature", "nan"],
        ["--enable-llm-arm", "--llm-timeout", "0"],
    ],
)
def test_llm_config_validation_rejects_invalid_values(extra_args):
    parser = bench.build_parser()
    args = parser.parse_args(
        ["--mumei-bin", "/m", "--mumei-agent-bin", "/a", "--output", "/o.json", *extra_args]
    )
    with pytest.raises(SystemExit):
        bench.resolve_llm_config(args, parser)


def test_child_environment_with_llm_config_sets_llm_vars_and_disables_cache(tmp_path):
    cfg = {
        "api_key": "fake-sentinel-key-123",
        "base_url": "https://openrouter.ai/api/v1",
        "model": "openai/gpt-6-luna",
        "temperature": 0.0,
    }
    env = bench.child_environment(tmp_path, Path("/mumei"), llm_config=cfg)
    assert env["LLM_API_KEY"] == "fake-sentinel-key-123"
    assert env["OPENAI_API_KEY"] == ""
    assert env["LLM_BASE_URL"] == "https://openrouter.ai/api/v1"
    assert env["LLM_MODEL"] == "openai/gpt-6-luna"
    assert env["LLM_TEMPERATURE"] == "0.0"
    assert env["MUMEI_SPEC_CACHE_DIR"] == ""
    assert env["PYTHON_DOTENV_DISABLED"] == "1"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ({"calls": 2, "prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
         {"calls": 2, "prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150}),
        (None, None),
        ({"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
         {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}),
        ({"calls": True, "prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}, None),
        ({"calls": -1, "prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}, None),
        ({"calls": 1, "prompt_tokens": 1}, None),
    ],
)
def test_parse_llm_usage(raw, expected):
    assert bench.parse_llm_usage(raw) == expected


@pytest.mark.parametrize(
    "llm_usage",
    [
        None,
        {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        {"calls": "invalid"},
    ],
)
def test_score_audit_detects_silent_fallback_when_llm_required(llm_usage):
    case = {"target_function": "Div32", "defect_message_pattern": "quotient overflow"}
    report = {
        "spec_extracted": True,
        "findings": [{
            "category": "code",
            "evidence_tier": "verified_defect_evidence",
            "source_file": "buggy.go",
            "message": "Div32 quotient overflow",
        }],
        "llm_usage": llm_usage,
    }
    process = {"process_status": "exited", "exit_code": 0, "stdout": json.dumps(report)}
    scored = bench.score_audit(case, process, "buggy.go", require_llm_calls=True)
    assert scored["status"] == "unscorable"
    assert scored["silent_fallback_detected"] is True
    assert scored["llm_usage_error"] == "no_llm_calls_recorded"
    assert scored["matching_defect_findings"] is None
    assert scored["other_verified_code_findings"] is None


def test_score_audit_accepts_llm_usage_with_positive_calls():
    case = {"target_function": "Div32", "defect_message_pattern": "quotient overflow"}
    usage = {"calls": 3, "prompt_tokens": 400, "completion_tokens": 120, "total_tokens": 520}
    report = {
        "spec_extracted": True,
        "findings": [{
            "category": "code",
            "evidence_tier": "verified_defect_evidence",
            "source_file": "buggy.go",
            "message": "Div32 quotient overflow",
        }],
        "llm_usage": usage,
    }
    process = {"process_status": "exited", "exit_code": 1, "stdout": json.dumps(report)}
    scored = bench.score_audit(case, process, "buggy.go", require_llm_calls=True)
    assert scored["status"] == "scored"
    assert scored["silent_fallback_detected"] is False
    assert scored["llm_usage"] == usage
    assert scored["llm_usage_error"] is None
    assert scored["matching_defect_findings"] == 1


def _make_executable(path: Path, body: str) -> Path:
    path.write_text(body, encoding="utf-8")
    path.chmod(0o755)
    return path


def _fake_mumei_script(tmp_path: Path) -> Path:
    return _make_executable(
        tmp_path / "fake-mumei",
        "#!/usr/bin/env python3\n"
        "import json\n"
        "print(json.dumps({'status': 'success', 'atom': 'f', 'outcome_class': 'passed'}))\n",
    )


def _fake_agent_script(tmp_path: Path, *, mode: str, sentinel: str = "") -> Path:
    return _make_executable(
        tmp_path / f"fake-agent-{mode}",
        "#!/usr/bin/env python3\n"
        "import json, os, sys\n"
        "from pathlib import Path\n"
        f"MODE = {mode!r}\n"
        f"SENTINEL = {sentinel!r}\n"
        "cmd = sys.argv[1]\n"
        "if cmd == 'audit':\n"
        "    code_file = sys.argv[sys.argv.index('--code-file') + 1]\n"
        "    if MODE == 'llm_ok':\n"
        "        usage = {'calls': 2, 'prompt_tokens': 100, 'completion_tokens': 40, 'total_tokens': 140}\n"
        "    else:\n"
        "        usage = None\n"
        "    findings = []\n"
        "    if code_file == 'buggy.go' and 'Div32' in Path(code_file).read_text(encoding='utf-8'):\n"
        "        findings.append({\n"
        "            'category': 'code',\n"
        "            'evidence_tier': 'verified_defect_evidence',\n"
        "            'source_file': code_file,\n"
        "            'message': 'Div32 quotient overflow',\n"
        "        })\n"
        "    if SENTINEL:\n"
        "        sys.stderr.write(f'debug key={SENTINEL}\\n')\n"
        "    print(json.dumps({'spec_extracted': True, 'findings': findings, 'llm_usage': usage, "
        "'extraction_status': 'full_success', 'verification_status': 'verified'}))\n"
        "    sys.exit(1 if findings else 0)\n"
        "elif cmd == 'extract-spec':\n"
        "    out = Path(sys.argv[sys.argv.index('--output') + 1])\n"
        "    out.write_text(json.dumps({'atoms': [{'name': 'target', 'requires': ['x >= 0'], 'ensures': ['result >= 0']}]}), encoding='utf-8')\n"
        "    if SENTINEL:\n"
        "        sys.stdout.write(f'leaked={SENTINEL}\\n')\n"
        "    sys.exit(0)\n",
    )


def test_main_llm_arm_happy_path_and_secret_redaction(tmp_path, monkeypatch, capsys):
    sentinel = "sk-or-v1-FAKE-SENTINEL-DO-NOT-LEAK-999"
    monkeypatch.setenv("LLM_API_KEY", sentinel)
    mumei_bin = _fake_mumei_script(tmp_path)
    agent_bin = _fake_agent_script(tmp_path, mode="llm_ok", sentinel=sentinel)
    out_path = tmp_path / "out.json"
    preflight_dir = tmp_path / "preflight"

    def fake_preflight(output_dir, *, base_url, model, timeout, temperature=0, environ):
        assert environ == {"LLM_API_KEY": sentinel}
        assert temperature == 0.0
        output_dir.mkdir(parents=True, exist_ok=True)
        meta = {
            "status": 200,
            "ok": True,
            "captured_at": "2026-12-26T00:00:00Z",
            "base_url_host": "openrouter.ai",
            "model": model,
            "llm_response_id": "gen-test-123",
            "llm_request_id": "req-test-123",
            "response_body_sha256": "0" * 64,
            "response_body_bytes": 12,
            "compatibility_dropped": [],
            "error": None,
        }
        (output_dir / "metadata.json").write_text(json.dumps(meta), encoding="utf-8")
        return 0, meta

    monkeypatch.setattr(bench, "capture_preflight", fake_preflight)
    rc = bench.main([
        "--mumei-bin", str(mumei_bin),
        "--mumei-agent-bin", str(agent_bin),
        "--output", str(out_path),
        "--enable-llm-arm",
        "--llm-model", "openai/gpt-6-luna",
        "--llm-base-url", "https://openrouter.ai/api/v1",
        "--llm-temperature", "0",
        "--preflight-dir", str(preflight_dir),
    ])
    captured = capsys.readouterr()
    raw_text = out_path.read_text(encoding="utf-8")
    assert rc == 0
    assert sentinel not in raw_text
    assert sentinel not in captured.out
    assert sentinel not in captured.err
    data = json.loads(raw_text)
    assert data["schema"] == "mumei-demo.lane-d-results/v1"
    assert data["llm_arm"]["status"] == "measured"
    assert data["llm_arm"]["model"] == "openai/gpt-6-luna"
    assert data["llm_arm"]["temperature"] == 0.0
    assert data["llm_arm"]["preflight"]["ok"] is True
    usage = data["llm_arm"]["llm_usage_summary"]
    assert usage["audit_variants_with_llm_calls"] == 12
    assert usage["silent_fallback_variants"] == 0
    assert usage["total_calls"] == 24
    assert usage["total_tokens"] == 1680
    assert data["metrics"]["real_bug_detection"]["detected"] == 1
    assert data["metrics"]["automatic_spec_generation"]["extract_spec_extracted_variants"] == 12
    assert "combined_score" not in data["metrics"]


def test_main_llm_arm_detects_403_silent_fallback(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "sk-or-v1-fake-fallback-test")
    mumei_bin = _fake_mumei_script(tmp_path)
    agent_bin = _fake_agent_script(tmp_path, mode="silent_fallback")
    out_path = tmp_path / "fallback.json"

    def fake_preflight(output_dir, **kwargs):
        return 0, {
            "status": 200, "ok": True, "captured_at": "2026-12-26T00:00:00Z",
            "base_url_host": "openrouter.ai", "model": kwargs["model"],
            "llm_response_id": "gen-1", "llm_request_id": None,
            "response_body_sha256": "1" * 64, "response_body_bytes": 10,
            "compatibility_dropped": [], "error": None,
        }

    monkeypatch.setattr(bench, "capture_preflight", fake_preflight)
    rc = bench.main([
        "--mumei-bin", str(mumei_bin),
        "--mumei-agent-bin", str(agent_bin),
        "--output", str(out_path),
        "--enable-llm-arm",
    ])
    assert rc == 1
    data = json.loads(out_path.read_text(encoding="utf-8"))
    assert data["llm_arm"]["status"] == "measured_with_silent_fallback"
    assert data["llm_arm"]["llm_usage_summary"]["silent_fallback_variants"] == 12
    assert data["llm_arm"]["llm_usage_summary"]["audit_variants_with_llm_calls"] == 0
    assert data["metrics"]["real_bug_detection"]["detected"] == 0
    assert data["metrics"]["real_bug_detection"]["buggy_unscorable_cases"] == 6
    assert data["metrics"]["real_bug_detection"]["fixed_unscorable_cases"] == 6
    assert data["metrics"]["automatic_spec_generation"]["audit_spec_extracted_variants"] == 0
    assert data["metrics"]["automatic_spec_generation"]["audit_target_clause_counts"] == {
        "requires": 0, "ensures": 0,
    }


@pytest.mark.parametrize(
    ("preflight_code", "preflight_meta", "expected_reason"),
    [
        (1, {"status": 401, "ok": False, "compatibility_dropped": [], "error": None}, "preflight HTTP 401"),
        (2, {"status": None, "ok": False, "compatibility_dropped": [], "error": "no provider key set"}, "no provider key set"),
        (0, {"status": 200, "ok": True, "compatibility_dropped": ["temperature"], "error": None}, "temperature 0"),
    ],
)
def test_main_llm_arm_fails_closed_on_preflight_failure(
    tmp_path, monkeypatch, preflight_code, preflight_meta, expected_reason
):
    monkeypatch.setenv("LLM_API_KEY", "sk-or-v1-fake-pf-fail")
    mumei_bin = _fake_mumei_script(tmp_path)
    agent_bin = _make_executable(tmp_path / "must-not-run", "#!/usr/bin/env python3\nimport sys; sys.exit(99)\n")
    out_path = tmp_path / "pf_fail.json"
    monkeypatch.setattr(bench, "capture_preflight", lambda *a, **kw: (preflight_code, preflight_meta))
    rc = bench.main([
        "--mumei-bin", str(mumei_bin),
        "--mumei-agent-bin", str(agent_bin),
        "--output", str(out_path),
        "--enable-llm-arm",
    ])
    assert rc == 2
    data = json.loads(out_path.read_text(encoding="utf-8"))
    assert data["llm_arm"]["status"] == "preflight_failed"
    assert expected_reason in data["llm_arm"]["preflight"]["failure_reason"]
    assert data["cases"] == []


def test_main_deterministic_arm_ignores_env_llm_key_and_preserves_schema(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "sk-or-v1-must-not-be-used")
    mumei_bin = _fake_mumei_script(tmp_path)
    agent_bin = _fake_agent_script(tmp_path, mode="silent_fallback")
    out_path = tmp_path / "det.json"
    rc = bench.main([
        "--mumei-bin", str(mumei_bin),
        "--mumei-agent-bin", str(agent_bin),
        "--output", str(out_path),
    ])
    assert rc == 0
    data = json.loads(out_path.read_text(encoding="utf-8"))
    assert data["schema"] == "mumei-demo.lane-d-results/v1"
    assert data["llm_arm"] == {
        "status": "not_measured",
        "reason": "No LLM credentials configured for deterministic Lane D run",
    }
    first_audit = data["cases"][0]["variants"]["buggy"]["audit"]
    assert "silent_fallback_detected" not in first_audit
    assert "llm_usage" not in first_audit


def test_sanitize_base_url_preserves_ipv6_brackets():
    assert bench.sanitize_base_url("http://user:pass@[::1]:8080/v1/?token=abc#frag") == "http://[::1]:8080/v1"


@pytest.mark.parametrize("bad_model", ["openai/", "/gpt-6-luna", " / "])
def test_openrouter_rejects_empty_provider_or_model_slug(bad_model):
    parser = bench.build_parser()
    args = parser.parse_args([
        "--mumei-bin", "m", "--mumei-agent-bin", "a", "--output", "o",
        "--enable-llm-arm", "--llm-model", bad_model,
    ])
    with pytest.raises(SystemExit):
        bench.resolve_llm_config(args, parser)


def test_run_preflight_redacts_api_key_in_error_message(tmp_path, monkeypatch):
    sentinel = "sk-or-v1-preflight-secret-sentinel"
    monkeypatch.setattr(
        bench,
        "capture_preflight",
        lambda *a, **kw: (1, {
            "status": 500,
            "ok": False,
            "error": f"bad header {sentinel}",
            "llm_request_id": f"req-{sentinel}",
            "llm_response_id": f"resp-{sentinel}",
        }),
    )
    ok, summary = bench.run_preflight(
        {
            "api_key": sentinel,
            "base_url": "https://openrouter.ai/api/v1",
            "model": "openai/gpt-6-luna",
            "temperature": 0.0,
            "timeout": 30,
        },
        tmp_path / "pf",
    )
    assert ok is False
    assert sentinel not in json.dumps(summary)
    assert "<redacted>" in summary["error"]
    assert "<redacted>" in summary["llm_request_id"]
    assert "<redacted>" in summary["llm_response_id"]


def test_resolve_llm_config_does_not_forward_openai_key(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-openai-only-secret")
    parser = bench.build_parser()
    args = parser.parse_args([
        "--mumei-bin", "m", "--mumei-agent-bin", "a", "--output", "o",
        "--enable-llm-arm",
    ])
    cfg = bench.resolve_llm_config(args, parser)
    assert cfg["api_key"] == ""
    assert cfg["llm_api_key_set"] is False
    assert cfg["openai_api_key_set"] is True


def test_resolve_llm_config_rejects_remote_http_and_allows_loopback_http():
    parser = bench.build_parser()
    remote_args = parser.parse_args([
        "--mumei-bin", "m", "--mumei-agent-bin", "a", "--output", "o",
        "--enable-llm-arm", "--llm-base-url", "http://example.com/v1", "--llm-model", "gpt-test",
    ])
    with pytest.raises(SystemExit):
        bench.resolve_llm_config(remote_args, parser)

    for local_url in ("http://127.0.0.1:8080/v1", "http://127.0.0.2:8080/v1", "http://[::1]:8080/v1"):
        local_args = parser.parse_args([
            "--mumei-bin", "m", "--mumei-agent-bin", "a", "--output", "o",
            "--enable-llm-arm", "--llm-base-url", local_url, "--llm-model", "gpt-test",
        ])
        cfg = bench.resolve_llm_config(local_args, parser)
        assert cfg["base_url_sanitized"] == local_url


def test_main_llm_arm_fails_when_audits_are_unscorable(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "sk-or-v1-unscorable-test")
    mumei_bin = _fake_mumei_script(tmp_path)
    agent_bin = _make_executable(
        tmp_path / "broken-agent",
        "#!/usr/bin/env python3\nimport sys\nprint('not-json', file=sys.stderr)\nsys.exit(1)\n",
    )
    out_path = tmp_path / "unscorable.json"
    monkeypatch.setattr(
        bench,
        "capture_preflight",
        lambda *a, **kw: (0, {"status": 200, "ok": True, "compatibility_dropped": []}),
    )
    rc = bench.main([
        "--mumei-bin", str(mumei_bin),
        "--mumei-agent-bin", str(agent_bin),
        "--output", str(out_path),
        "--enable-llm-arm",
    ])
    assert rc == 1
    data = json.loads(out_path.read_text(encoding="utf-8"))
    assert data["llm_arm"]["status"] == "measured_with_unscorable_audits"
    assert data["llm_arm"]["failures_and_out_of_profile"]["audit_unscorable_variants"] == 12
    assert data["llm_arm"]["llm_usage_summary"]["audit_variants_with_llm_calls"] == 0


def test_run_preflight_forwards_temperature_and_fails_if_dropped(tmp_path, monkeypatch):
    seen: dict[str, object] = {}

    def fake_capture(*args, **kwargs):
        seen["temperature"] = kwargs.get("temperature")
        return 0, {"status": 200, "ok": True, "compatibility_dropped": ["temperature"]}

    monkeypatch.setattr(bench, "capture_preflight", fake_capture)
    ok, summary = bench.run_preflight(
        {
            "api_key": "sk-or-v1-temp-test",
            "base_url": "https://openrouter.ai/api/v1",
            "model": "openai/gpt-6-luna",
            "temperature": 0.7,
            "timeout": 30,
        },
        tmp_path / "pf",
    )
    assert seen["temperature"] == 0.7
    assert ok is False
    assert "0.7" in summary["failure_reason"]







