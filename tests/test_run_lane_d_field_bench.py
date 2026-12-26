from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from scripts import recheck_lane_d_domain_restricted as recheck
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


@pytest.mark.parametrize(("message", "outcome"), [
    ("Verification Error: unresolved name(s) in requires: __mumei_unexpected_token", "parse_error"),
    ("Verification Error: Unknown function: unknown", "inconclusive"),
])
def test_automatic_verification_distinguishes_syntax_and_encoding_errors(tmp_path, monkeypatch, message, outcome):
    module = tmp_path / "example.mm"
    module.write_text("atom f() -> i64 body: 0;", encoding="utf-8")
    monkeypatch.setattr(bench, "run_command", lambda *args: {
        "exit_code": 1, "seconds": 0.01, "stdout": json.dumps({
            "status": "failed", "outcome_class": "encoding_error", "diagnostics": [{"message": message}],
        }),
    })
    result = bench.verify_modules(
        [module], tmp_path, {}, tmp_path, Path("/mumei"), "not_produced", report_parse_errors=True,
    )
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
        ["--llm-generate"],
        ["--anchor-signature"],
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
        ["--enable-llm-arm", "--mumei-repo", "/mumei"],
        ["--enable-llm-arm", "--auto-mm-dir", "/artifacts"],
        ["--enable-llm-arm", "--anchor-signature"],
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
    assert "auto_mm" not in data["llm_arm"]
    assert all("auto_mm" not in variant for case in data["cases"] for variant in case["variants"].values())
    assert "intent_origin" not in data
    assert "auto_mm" not in data["llm_arm"]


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
@pytest.mark.parametrize("generate", [False, True])
def test_main_llm_arm_fails_closed_on_preflight_failure(
    tmp_path, monkeypatch, preflight_code, preflight_meta, expected_reason, generate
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
        *(["--llm-generate"] if generate else []),
    ])
    assert rc == 2
    data = json.loads(out_path.read_text(encoding="utf-8"))
    assert data["llm_arm"]["status"] == "preflight_failed"
    assert expected_reason in data["llm_arm"]["preflight"]["failure_reason"]
    assert data["cases"] == []
    assert ("auto_mm" in data["llm_arm"]) is generate
    if generate:
        assert data["llm_arm"]["auto_mm"] == bench.summarize_auto_mm([], {})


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
    assert "domain_restricted" not in json.dumps(data)
    first_audit = data["cases"][0]["variants"]["buggy"]["audit"]
    assert "silent_fallback_detected" not in first_audit
    assert "llm_usage" not in first_audit
    assert all("auto_mm" not in variant for case in data["cases"] for variant in case["variants"].values())


@pytest.mark.parametrize(("source", "reason"), [
    ("atom f(days: u64) -> i64 requires: true; body: days;", "parameter type mismatch"),
    ("atom f(x: i64) -> i64 requires: true; body: x;", "parameter name mismatch"),
    ("atom f() -> i64 requires: true; body: 0;", "parameter count mismatch"),
    ("atom f(days: i64) -> u64 requires: true; body: 0;", "return type mismatch"),
    ("atom f(days: i64) -> i64 body: days;", "generated atom has no requires or ensures"),
    ("atom f days: i64 requires: true; body: 0;", "expected a plain atom header"),
    ("atom f(days: i64) -> i64 requires: true body: 0;", "unterminated requires clause"),
    (
        "atom f(days: i64) -> i64 ensures: true; body: 0;"
        "atom g(days: i64) -> i64 ensures: true; body: 0;",
        "multiple generated atoms match the target signature",
    ),
], ids=["type", "name", "count", "return", "no-clauses", "header", "semicolon", "ambiguous"])
def test_transplant_rejects_incompatible_atoms(source, reason):
    target = (bench.ROOT / "lane_d/cases/date-fns-days-to-weeks/buggy.mm").read_text(encoding="utf-8")
    assert bench.transplant_contracts(source, target) == {
        "status": "not_transplantable", "reason": reason, "transplanted_source": None,
    }


def test_transplant_copies_only_clauses_from_unique_matching_atom():
    source = (
        "atom helper() -> i64 body: { let x = 1; x };\n"
        "atom f(days: i64) -> i64\n"
        "  ensures: (result >= 0\n    || days < 0); // comment with ;\n"
        "  body: { let x = 1; x };\n"
    )
    target = (
        "atom days_to_weeks(days: i64) -> i64\n"
        "  requires: days >= -100;\n"
        "  ensures: result == 0;\n"
        "  effects: [];\n"
        "  body: if days < 0 { 0 } else { days / 7 };\n"
    )
    result = bench.transplant_contracts(source, target)
    assert result == {
        "status": "transplanted", "reason": None,
        "transplanted_source": target.replace("requires: days >= -100;", "").replace(
            "ensures: result == 0;", "ensures: (result >= 0\n    || days < 0);"
        ),
    }


def test_domain_restriction_intersects_go_div32_requires_without_changing_other_clauses():
    target = (bench.ROOT / "lane_d/cases/go-div32/fixed.mm").read_text(encoding="utf-8")
    projection_requires = (
        "requires: hi >= 0 && hi <= 4294967295 && y > 0 && y <= 4294967295;"
    )
    generated_requires = (
        "requires: hi >= 0 && hi <= 4294967295 && y >= 0 && y <= 4294967295;"
    )
    assert projection_requires in target
    transplanted = target.replace(projection_requires, generated_requires, 1)

    result = bench.restrict_to_projection_domain(transplanted, target)
    expected_requires = (
        "requires: (hi >= 0 && hi <= 4294967295 && y >= 0 && y <= 4294967295) && "
        "(hi >= 0 && hi <= 4294967295 && y > 0 && y <= 4294967295);"
    )
    assert result["status"] == "transplanted"
    assert result["reason"] is None
    restricted = result["transplanted_source"]
    assert expected_requires in restricted
    assert restricted.count(expected_requires) == 1
    before = bench.projection_atoms(transplanted)[0]["clauses"]
    after = bench.projection_atoms(restricted)[0]["clauses"]
    for clause in ("ensures", "effects", "body"):
        before_start, before_end = before[clause]
        after_start, after_end = after[clause]
        assert transplanted[before_start:before_end] == restricted[after_start:after_end]


def test_domain_restriction_inserts_projection_requires_and_preserves_no_domain_targets():
    transplanted = (
        "atom f(x: i64) -> i64\n"
        "  effects: [];\n"
        "  body: x;\n"
    )
    target = (
        "atom f(x: i64) -> i64\n"
        "  requires: x > 0;\n"
        "  effects: [];\n"
        "  body: x;\n"
    )
    inserted = bench.restrict_to_projection_domain(transplanted, target)
    assert inserted == {
        "status": "transplanted", "reason": None,
        "transplanted_source": (
            "atom f(x: i64) -> i64\n"
            "  requires: x > 0;\n"
            "  effects: [];\n"
            "  body: x;\n"
        ),
    }
    no_domain_target = target.replace("  requires: x > 0;\n", "")
    unchanged = bench.restrict_to_projection_domain(transplanted, no_domain_target)
    assert unchanged == {
        "status": "transplanted", "reason": None, "transplanted_source": transplanted,
    }


@pytest.mark.parametrize(("transplanted", "target"), [
    (
        "atom f(x: i64) -> i64 requires: x >= 0 body: x;",
        "atom f(x: i64) -> i64 requires: x > 0; body: x;",
    ),
    (
        "atom f(y: i64) -> i64 requires: y >= 0; body: y;",
        "atom f(x: i64) -> i64 requires: x > 0; body: x;",
    ),
])
def test_domain_restriction_fails_closed_on_parse_or_signature_errors(transplanted, target):
    result = bench.restrict_to_projection_domain(transplanted, target)
    assert result["status"] == "not_transplantable"
    assert result["transplanted_source"] is None
    assert result["reason"]


def test_transplant_accepts_trailing_comma_and_unterminated_block_body():
    source = (
        "atom helper() -> i64 body: { 0 } // not a clause;\n"
        "atom f( x: i64, ) -> i64\n"
        "  ensures: result == x;\n"
        "  body: { let y = x; y }\n"
    )
    result = bench.transplant_contracts(source, "atom projection(x: i64) -> i64 body: { x };")
    assert result["status"] == "transplanted"
    assert result["transplanted_source"] == "atom projection(x: i64) -> i64 ensures: result == x; body: { x };"


@pytest.mark.parametrize("kind", ["populated", "file", "symlink"])
def test_auto_mm_dir_rejects_existing_artifacts_and_symlinks(tmp_path, capsys, kind):
    destination = tmp_path / "evidence"
    if kind == "populated":
        destination.mkdir()
        (destination / "previous.mm").touch()
    elif kind == "file":
        destination.touch()
    else:
        destination.symlink_to(tmp_path / "missing", target_is_directory=True)
    with pytest.raises(SystemExit) as error:
        bench.main([
            "--mumei-bin", "/m", "--mumei-agent-bin", "/a", "--output", "/o.json",
            "--enable-llm-arm", "--llm-generate", "--auto-mm-dir", str(destination),
        ])
    assert error.value.code == 2
    assert "--auto-mm-dir must be a new or empty directory" in capsys.readouterr().err


def test_raw_artifacts_refuse_overwrite(tmp_path):
    artifact = tmp_path / "evidence/generated/test.mm"
    bench.write_source(artifact, "original")
    with pytest.raises(FileExistsError):
        bench.write_source(artifact, "replacement")
    assert artifact.read_bytes() == b"original"


def test_main_llm_generate_tracks_outputs_and_transplant_outcomes(tmp_path, monkeypatch):
    sentinel = "sk-or-v1-FAKE-GENERATION-KEY"
    monkeypatch.setenv("LLM_API_KEY", sentinel)
    mumei_bin = _fake_mumei_script(tmp_path)
    agent_bin = _fake_agent_script(tmp_path, mode="llm_ok")
    monkeypatch.setattr(bench, "run_preflight", lambda *_: (True, {"ok": True}))
    generated_sources = {
        "date-fns-days-to-weeks-buggy": ("days: i64", "result == days", "proven"),
        "date-fns-days-to-weeks-fixed": ("days: i64", "true", "inconclusive"),
        "go-div32-buggy": ("x: i64, y: i64", "true", "refuted"),
        "cpython-calendar-buggy": ("x: i64", "true", "parse_error"),
    }

    def fake_command(command, cwd, env, workspace, **kwargs):
        def process(exit_code=0, report=None, stderr=""):
            return {"exit_code": exit_code, "process_status": "exited", "seconds": 0.25,
                    "stdout": json.dumps(report) if report else "", "stderr": stderr}

        if command[1] == "audit":
            assert env["LLM_API_KEY"] == sentinel
            return process(report={"spec_extracted": True, "findings": [],
                                   "llm_usage": dict(calls=1, prompt_tokens=10, completion_tokens=5, total_tokens=15)})
        if command[1] == "extract-spec":
            variant = cwd.name.rsplit("-", 1)[-1]
            output = cwd / f"auto/{variant}.mm"
            assert command[-5:] == [
                "--generate", "--generate-output", f"auto/{variant}.mm", "--mumei-repo", str(tmp_path),
            ]
            assert output.parent.is_dir()
            (cwd / "spec.json").write_text('{"atoms": [{"name": "g"}]}', encoding="utf-8")
            case = generated_sources.get(cwd.name)
            if case:
                params, ensures, outcome = case
                output.write_text(
                    f"atom g({params}) -> i64\n  ensures: {ensures};\n  body: 1;\n// {outcome}: {sentinel}\n",
                    encoding="utf-8",
                )
            elif cwd.name == "go-div32-fixed":
                output.touch()
            if cwd.name == "go-div32-buggy":
                return process(1, stderr="internal verification failed")
            return process()

        assert command == [str(mumei_bin), "verify", "module.mm", "--json"]
        assert env["LLM_API_KEY"] == ""
        source = (cwd / "module.mm").read_text(encoding="utf-8")
        if "// parse_error:" in source:
            assert kwargs["redactions"] == (sentinel,)
            return process(4, {"status": "input_error", "diagnostics": [
                {"code": "input_error", "message": "Syntax error(s) in 'module.mm': unknown token"}
            ]})
        if "// inconclusive:" in source:
            return process(0, {"status": "success", "verified": 0})
        if "// refuted:" in source or ("from_buggy_onto_buggy" in str(cwd) and "result == days;" in source):
            return process(1, {"status": "failed", "diagnostics": [
                {"code": "failed", "message": "Verification Error: Postcondition failed"}
            ]})
        return process(0, {"status": "success", "verified": 1})

    monkeypatch.setattr(bench, "run_command", fake_command)
    report_path = tmp_path / "report.json"
    sources_path = tmp_path / "artifacts"
    assert bench.main([
        "--mumei-bin", str(mumei_bin), "--mumei-agent-bin", str(agent_bin), "--output", str(report_path),
        "--enable-llm-arm", "--llm-generate", "--mumei-repo", str(tmp_path), "--auto-mm-dir", str(sources_path),
    ]) == 0
    raw = report_path.read_text(encoding="utf-8")
    assert sentinel not in raw
    result = json.loads(raw)
    assert result["schema"] == "mumei-demo.lane-d-results/v1"
    assert "intent_origin" not in result
    assert result["llm_arm"]["llm_usage_summary"]["total_calls"] == 12
    assert result["metrics"]["real_bug_detection"]["detected"] == 0
    assert result["metrics"]["automatic_spec_generation"]["extract_spec_extracted_variants"] == 12
    summary = result["llm_arm"]["auto_mm"]
    assert summary["enabled"] is True
    assert (summary["generated_variants"], summary["total_variants"], summary["generation_rate"]) == (4, 12, 4 / 12)
    assert summary["verify_outcomes"] == {"proven": 1, "refuted": 1, "inconclusive": 1, "parse_error": 1, "other": 0}
    assert summary["failure_reasons"] == {"no_mm_produced": 8, "internal verification failed": 1}
    assert summary["extract_generate_seconds"] == 3.0
    assert summary["verify_seconds"] == 1.0
    assert summary["out_of_profile_cases"] == 2
    assert "signature_anchored" not in summary
    discrimination = summary["discriminative_power"]
    assert set(discrimination) == {"date-fns-days-to-weeks", "go-div32", "go-binomial", "cpython-calendar"}
    assert discrimination["date-fns-days-to-weeks"]["buggy"]["discriminates"] is True
    assert discrimination["date-fns-days-to-weeks"]["fixed"]["discriminates"] is False
    restricted = discrimination["date-fns-days-to-weeks"]["buggy"]["domain_restricted"]
    assert set(restricted) == {"status", "reason", "discriminates", "classification", "targets"}
    assert restricted["status"] == "transplanted"
    assert restricted["classification"] == "discriminates"
    assert discrimination["go-div32"]["fixed"]["reason"] == "no generated .mm"
    mismatch = discrimination["go-div32"]["buggy"]
    assert mismatch["status"] == "not_transplantable"
    assert "parameter name mismatch" in mismatch["reason"]
    assert mismatch["discriminates"] is None
    go = next(case["variants"] for case in result["cases"] if case["case_id"] == "go-div32")
    assert go["buggy"]["auto_mm"]["extract_exit_code"] == 1
    generated_path = sources_path / "generated/go-div32/buggy.mm"
    assert go["buggy"]["auto_mm"]["source_sha256"] == hashlib.sha256(generated_path.read_bytes()).hexdigest()
    assert go["buggy"]["mumei_verify_automatic"]["modules"][0]["result"]["outcome"] == "refuted"
    assert go["fixed"]["auto_mm"]["source"] is None
    assert go["fixed"]["mumei_verify_automatic"]["modules"] == []
    assert not (sources_path / "generated/go-div32/fixed.mm").exists()
    assert not (sources_path / "transplanted/go-div32").exists()
    transplanted_path = sources_path / "transplanted/date-fns-days-to-weeks/from_buggy_onto_fixed.mm"
    verify_result = discrimination["date-fns-days-to-weeks"]["buggy"]["targets"]["fixed"]
    assert transplanted_path.read_text(encoding="utf-8") == verify_result["source"]
    assert "ensures: result == days;" in verify_result["source"]
    assert len(list(sources_path.rglob("*.mm"))) == 12
    assert all(sentinel not in path.read_text(encoding="utf-8") for path in sources_path.rglob("*.mm"))


def test_projection_manifest_signatures_and_contracts():
    corpus = bench.ROOT / "lane_d"
    manifest = json.loads((corpus / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["schema"] == "mumei-demo.lane-d-corpus/v1"
    expected = {
        "date-fns-days-to-weeks", "go-div32", "go-binomial", "cpython-calendar",
    }
    assert {case["case_id"] for case in manifest["cases"] if case["profile_expectation"] == "in_profile"} == expected
    for case in manifest["cases"]:
        if case["case_id"] not in expected:
            assert "human_contracts" not in case
            assert "intent" not in case
            continue
        intent = case["intent"]
        assert intent["file"] == f"cases/{case['case_id']}/intent.md"
        assert intent["revision"] == case["buggy_revision"]
        assert intent["sources"]
        assert (corpus / intent["file"]).is_file()
        assert set(case["human_contracts"]) == set(bench.VARIANTS)
        assert bench.shared_projection_signature(case, corpus)
        contracts = []
        bodies = []
        for variant in bench.VARIANTS:
            assert case["human_contracts"][variant] == f"cases/{case['case_id']}/{variant}.mm"
            source = (corpus / case["human_contracts"][variant]).read_text(encoding="utf-8")
            [atom] = bench.projection_atoms(source)
            clauses = atom["clauses"]
            contracts.append([source[slice(*clauses[key])] for key in ("requires", "ensures", "effects")])
            bodies.append(source[slice(*clauses["body"])])
        assert contracts[0] == contracts[1]
        assert bodies[0] != bodies[1]


@pytest.mark.parametrize(("buggy", "fixed", "expected"), [
    ("refuted", "proven", "discriminates"),
    ("proven", "proven", "vacuous_or_weak"),
    ("refuted", "refuted", "overstrict"),
    ("proven", "refuted", "overstrict"),
    ("inconclusive", "refuted", "overstrict"),
    ("refuted", "parse_error", "inconclusive"),
    ("inconclusive", "proven", "inconclusive"),
    (None, None, "inconclusive"),
])
def test_classify_discrimination(buggy, fixed, expected):
    assert bench.classify_discrimination(buggy, fixed) == expected


@pytest.mark.parametrize(("flags", "expected_error"), [
    (["--intent-origin"], "--intent-origin requires --enable-llm-arm"),
    (["--enable-llm-arm", "--intent-origin"], "--intent-origin requires --llm-generate"),
    (["--enable-llm-arm", "--llm-generate", "--intent-origin"],
     "--intent-origin requires --anchor-signature"),
])
def test_intent_origin_requires_llm_generation_and_signature(flags, expected_error, capsys):
    parser = bench.build_parser()
    args = parser.parse_args([
        "--mumei-bin", "/mumei", "--mumei-agent-bin", "/mumei-agent", "--output", "/result.json",
        *flags,
    ])
    with pytest.raises(SystemExit) as error:
        bench.resolve_llm_config(args, parser)
    assert error.value.code == 2
    assert expected_error in capsys.readouterr().err


def test_main_signature_anchored_generation(tmp_path, monkeypatch):
    sentinel = "sk-or-v1-FAKE-ANCHOR-TEST-KEY"
    monkeypatch.setenv("LLM_API_KEY", sentinel)
    mumei_bin = _fake_mumei_script(tmp_path)
    agent_bin = _fake_agent_script(tmp_path, mode="llm_ok")
    monkeypatch.setattr(bench, "run_preflight", lambda *_: (True, {"ok": True}))
    expected_signatures = {
        "date-fns-days-to-weeks": "days_to_weeks(days: i64) -> i64",
        "go-div32": "div32_overflow(hi: i64, y: i64) -> i64",
        "go-binomial": "binomial_guard(n: i64, k: i64) -> i64",
        "cpython-calendar": "weekday_name_table(width: i64, mon: i64, tue: i64, wed: i64, thu: i64, "
                            "fri: i64, sat: i64, sun: i64) -> i64",
    }
    extract_calls = set()
    shared_classifications = []
    classify_discrimination = bench.classify_discrimination

    def record_classification(buggy, fixed):
        shared_classifications.append((buggy, fixed))
        return classify_discrimination(buggy, fixed)

    monkeypatch.setattr(bench, "classify_discrimination", record_classification)

    def fake_command(command, cwd, env, workspace, **kwargs):
        def process(exit_code=0, report=None, stderr=""):
            return {"exit_code": exit_code, "process_status": "exited", "seconds": 0.25,
                    "stdout": json.dumps(report) if report else "", "stderr": stderr}

        if command[1] == "audit":
            return process(report={"spec_extracted": True, "findings": [],
                                   "llm_usage": dict(calls=1, prompt_tokens=10, completion_tokens=5, total_tokens=15)})
        if command[1] == "extract-spec":
            case, origin = cwd.name.rsplit("-", 1)
            extract_calls.add((case, origin))
            assert "--generate" in command
            if origin == "intent":
                assert {path.name for path in cwd.iterdir()} == {"intent.md"}
                assert (cwd / "intent.md").read_bytes() == (
                    bench.ROOT / "lane_d" / "cases" / case / "intent.md"
                ).read_bytes()
                assert command[command.index("--text-file") + 1] == "intent.md"
                assert "--code-file" not in command
                assert command[command.index("--generate-output") + 1] == "auto/intent.mm"
                assert command[command.index("--mumei-repo") + 1] == str(tmp_path)
                assert env["LLM_API_KEY"] == sentinel
                assert env["MUMEI_SPEC_CACHE_DIR"] == ""
                assert kwargs["timeout"] == 180
                assert kwargs["redactions"] == (sentinel,)
                assert callable(kwargs["preexec_fn"])
                kwargs["preexec_fn"]()
            (cwd / "spec.json").write_text('{"atoms": [{"name": "g"}]}', encoding="utf-8")
            if case not in expected_signatures:
                assert "--target-signature" not in command
                return process()
            signature = command[command.index("--target-signature") + 1]
            assert signature == expected_signatures[case]
            if (case, origin) == ("go-binomial", "buggy"):
                return process(1, stderr='diagnostic\n{"error": "signature_mismatch", "diffs": {}}\n')
            if (case, origin) == ("go-binomial", "fixed"):
                return process(1, stderr="unrelated generation error")
            clauses = "ensures: true;" if origin in ("buggy", "intent") else ""
            output = cwd / f"auto/{'intent' if origin == 'intent' else origin}.mm"
            output.parent.mkdir(exist_ok=True)
            output.write_text(
                f"atom {signature}\n  {clauses}\n  body: 1;\n", encoding="utf-8",
            )
            return process()
        assert command == [str(mumei_bin), "verify", "module.mm", "--json"]
        if cwd.parent.name in ("from_buggy_onto_buggy", "from_intent_onto_buggy") or (
            cwd.parent.name == "manual" and cwd.parent.parent.name.endswith("-buggy")
        ):
            return process(1, {"status": "failed", "diagnostics": [
                {"code": "failed", "message": "Verification Error: Postcondition failed"}
            ]})
        return process(0, {"status": "success", "verified": 1})

    monkeypatch.setattr(bench, "run_command", fake_command)
    report_path = tmp_path / "report.json"
    auto_mm_dir = tmp_path / "auto-mm"
    argv = [
        "--mumei-bin", str(mumei_bin), "--mumei-agent-bin", str(agent_bin), "--output", str(report_path),
        "--enable-llm-arm", "--llm-generate", "--anchor-signature", "--intent-origin",
        "--mumei-repo", str(tmp_path), "--auto-mm-dir", str(auto_mm_dir),
    ]
    assert bench.main(argv) == 0
    assert extract_calls == {
        (case, origin) for case in {*expected_signatures, "go-slices-clone", "cpython-dedent"}
        for origin in bench.VARIANTS
    } | {(case, "intent") for case in expected_signatures}
    result = json.loads(report_path.read_text(encoding="utf-8"))
    assert result["schema"] == "mumei-demo.lane-d-results/v1"
    assert set(result["intent_origin"]) == {"rows", "summary"}
    assert "intent_origin" not in result["llm_arm"]
    assert result["llm_arm"]["auto_mm"]["generated_variants"] == 6
    intent_rows = result["intent_origin"]["rows"]
    assert [row["case_id"] for row in intent_rows] == list(expected_signatures)
    assert all(row["intent_file"].endswith("/intent.md") for row in intent_rows)
    assert all(row["intent_sha256"] == bench.digest(bench.ROOT / "lane_d" / row["intent_file"])
               for row in intent_rows)
    assert all(row["extract_exit_code"] == 0 and row["extract_failure_reason"] is None
               and row["seconds"] == 0.25 for row in intent_rows)
    assert all(row["generated"] and row["signature_match"] and row["transplantable"] for row in intent_rows)
    assert all((row["buggy_status"], row["fixed_status"], row["classification"])
               == ("refuted", "proven", "discriminates") for row in intent_rows)
    assert all((row["buggy_status_domain_restricted"], row["fixed_status_domain_restricted"],
                row["classification_domain_restricted"]) == ("refuted", "proven", "discriminates")
               for row in intent_rows)
    assert any(outcomes == ("refuted", "proven") for outcomes in shared_classifications)
    assert result["intent_origin"]["summary"] == {
        "generated_count": 4,
        "signature_match_count": 4,
        "transplantable_count": 4,
        "classification_counts": {
            "discriminates": 4, "vacuous_or_weak": 0, "overstrict": 0, "inconclusive": 0,
        },
        "discriminating_case_ids": list(expected_signatures),
        "classification_counts_domain_restricted": {
            "discriminates": 4, "vacuous_or_weak": 0, "overstrict": 0, "inconclusive": 0,
        },
        "discriminating_count_domain_restricted": 4,
        "discriminating_case_ids_domain_restricted": list(expected_signatures),
    }
    assert result["llm_arm"]["auto_mm"]["classification_counts_domain_restricted"][
        "discriminates"
    ] == 3
    assert result["llm_arm"]["auto_mm"]["discriminating_count_domain_restricted"] == 3
    for case in expected_signatures:
        assert (auto_mm_dir / "generated" / case / "intent.mm").is_file()
        assert (auto_mm_dir / "transplanted" / case / "from_intent_onto_buggy.mm").is_file()
        assert (auto_mm_dir / "transplanted" / case / "from_intent_onto_fixed.mm").is_file()
        assert (auto_mm_dir / "transplanted_domain_restricted" / case /
                "from_intent_onto_buggy.mm").is_file()
        assert (auto_mm_dir / "transplanted_domain_restricted" / case /
                "from_intent_onto_fixed.mm").is_file()
    anchored = result["llm_arm"]["auto_mm"]["signature_anchored"]
    assert anchored["in_profile_cases"] == 4
    assert set(anchored["cases"]) == set(expected_signatures)
    calendar = anchored["cases"]["cpython-calendar"]
    assert calendar["target_signature"] == expected_signatures["cpython-calendar"]
    assert calendar["human_contract_verify_outcomes"] == {"buggy": "refuted", "fixed": "proven"}
    assert calendar["origins"]["buggy"] == {
        "generated": True, "signature_match": True, "transplantable": True,
        "verify_outcomes": {"buggy": "refuted", "fixed": "proven"}, "classification": "discriminates",
        "verify_outcomes_domain_restricted": {"buggy": "refuted", "fixed": "proven"},
        "classification_domain_restricted": "discriminates",
    }
    no_transplant = {
        "transplantable": False, "classification": "inconclusive",
        "verify_outcomes": {"buggy": None, "fixed": None},
        "verify_outcomes_domain_restricted": {"buggy": None, "fixed": None},
        "classification_domain_restricted": "inconclusive",
    }
    assert calendar["origins"]["fixed"] == {"generated": True, "signature_match": True, **no_transplant}
    binomial = anchored["cases"]["go-binomial"]["origins"]
    assert binomial["buggy"] == {"generated": False, "signature_match": False, **no_transplant}
    assert binomial["fixed"] == {"generated": False, "signature_match": None, **no_transplant}

    monkeypatch.setattr(bench, "run_preflight", lambda *_: (False, {"failure_reason": "test_failure"}))
    extract_calls.clear()
    preflight_argv = argv.copy()
    preflight_argv[preflight_argv.index("--auto-mm-dir") + 1] = str(tmp_path / "auto-mm-preflight")
    assert bench.main(preflight_argv) == 2
    result = json.loads(report_path.read_text(encoding="utf-8"))
    assert result["llm_arm"]["auto_mm"]["signature_anchored"] == {"in_profile_cases": 4, "cases": {}}
    assert result["intent_origin"] == {
        "rows": [],
        "summary": {
            "generated_count": 0,
            "signature_match_count": 0,
            "transplantable_count": 0,
            "classification_counts": {
                "discriminates": 0, "vacuous_or_weak": 0, "overstrict": 0, "inconclusive": 0,
            },
            "discriminating_case_ids": [],
            "classification_counts_domain_restricted": {
                "discriminates": 0, "vacuous_or_weak": 0, "overstrict": 0, "inconclusive": 0,
            },
            "discriminating_count_domain_restricted": 0,
            "discriminating_case_ids_domain_restricted": [],
        },
    }
    assert not extract_calls
    assert not (tmp_path / "auto-mm-preflight").exists()


def test_auto_mm_summary_without_attempts():
    summary = bench.summarize_auto_mm([], {})
    assert summary["generated_variants"] == summary["total_variants"] == 0
    assert summary["generation_rate"] is None
    assert summary["verify_seconds"] is None
    assert summary["extract_generate_seconds"] is None
    assert summary["discriminative_power"] == {}


def test_discrimination_does_not_transplant_a_parse_error(tmp_path):
    corpus = bench.ROOT / "lane_d"
    case = json.loads((corpus / "manifest.json").read_text(encoding="utf-8"))["cases"][0]
    source = (corpus / case["human_contracts"]["buggy"]).read_text(encoding="utf-8")
    result = bench.measure_discrimination([{
        **case,
        "variants": {variant: {"auto_mm": {"source": source, "verify_outcome": "parse_error"}}
                     for variant in bench.VARIANTS},
    }], corpus, tmp_path, Path("/must-not-run"), None)
    assert result[case["case_id"]] == {
        variant: {
            "status": "not_transplantable",
            "reason": "generated .mm has a parse error",
            "discriminates": None,
            "domain_restricted": {
                "status": "not_transplantable",
                "reason": "generated .mm has a parse error",
                "discriminates": None,
                "classification": "inconclusive",
                "targets": {},
            },
        }
        for variant in bench.VARIANTS
    }
    assert not list(tmp_path.iterdir())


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


def _write_recheck_fixture(
    evidence: Path,
    corpus: Path,
    binary: Path,
    *,
    bad_transplant: bool = False,
    nontransplantable_origin: bool = False,
    nontransplantable_recomputes_transplantable: bool = False,
) -> None:
    case_id = "fixture-case"
    buggy = (
        "atom f(x: i64) -> i64\n"
        "  requires: x > 0;\n"
        "  ensures: result >= 0;\n"
        "  effects: [];\n"
        "  body: x;\n"
    )
    fixed = buggy.replace("body: x;", "body: x + 1;")
    generated = (
        "atom f(x: i64) -> i64\n"
        "  requires: x >= 0;\n"
        "  ensures: result >= 0;\n"
        "  effects: [];\n"
        "  body: x;\n"
    )
    for variant, source in (("buggy", buggy), ("fixed", fixed)):
        path = corpus / f"cases/{case_id}/{variant}.mm"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")
    manifest = {
        "cases": [{
            "case_id": case_id,
            "profile_expectation": "in_profile",
            "human_contracts": {
                "buggy": f"cases/{case_id}/buggy.mm",
                "fixed": f"cases/{case_id}/fixed.mm",
            },
        }],
    }
    manifest_path = corpus / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    generated_path = evidence / f"auto-mm/generated/{case_id}/buggy.mm"
    generated_path.parent.mkdir(parents=True, exist_ok=True)
    generated_path.write_text(generated, encoding="utf-8")
    if nontransplantable_origin:
        nontransplantable_generated = (
            generated if nontransplantable_recomputes_transplantable
            else generated.replace("atom f(x: i64)", "atom f(y: i64)")
        )
        (generated_path.parent / "fixed.mm").write_text(nontransplantable_generated, encoding="utf-8")
    for variant in ("buggy", "fixed"):
        target = (corpus / manifest["cases"][0]["human_contracts"][variant]).read_text(encoding="utf-8")
        result = bench.transplant_contracts(generated, target)
        assert result["status"] == "transplanted"
        frozen = evidence / f"auto-mm/transplanted/{case_id}/from_buggy_onto_{variant}.mm"
        frozen.parent.mkdir(parents=True, exist_ok=True)
        frozen.write_text("non-reproducible bytes" if bad_transplant else result["transplanted_source"],
                          encoding="utf-8")
    binary.write_bytes(b"fixture binary")
    origin_entries = {
        "buggy": {
            "status": "transplanted",
            "targets": {
                variant: {"result": {"outcome": "proven"}}
                for variant in ("buggy", "fixed")
            },
        },
    }
    if nontransplantable_origin:
        origin_entries["fixed"] = {
            "status": "not_transplantable",
            "reason": "frozen parameter signature mismatch",
        }
    results = {
        "toolchain": {
            "mumei_binary_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
            "corpus_manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        },
        "llm_arm": {"auto_mm": {"discriminative_power": {case_id: origin_entries}}},
        "intent_origin": {"rows": []},
    }
    (evidence / "lane-d-intent-origin.json").write_text(json.dumps(results), encoding="utf-8")
    checksum_lines = []
    for path in sorted(path for path in evidence.rglob("*") if path.is_file()):
        relative = path.relative_to(evidence).as_posix()
        checksum_lines.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {relative}")
    (evidence / "SHA256SUMS").write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")


def test_domain_recheck_fails_closed_on_evidence_checksum_mismatch(tmp_path, capsys):
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    (evidence / "lane-d-intent-origin.json").write_text("{}", encoding="utf-8")
    (evidence / "SHA256SUMS").write_text(f"{'0' * 64}  lane-d-intent-origin.json\n", encoding="utf-8")
    output = tmp_path / "output"
    rc = recheck.main([
        "--evidence-dir", str(evidence), "--mumei-bin", str(tmp_path / "unused"),
        "--output-dir", str(output),
    ])
    assert rc == 1
    assert "evidence SHA256SUMS mismatch" in capsys.readouterr().err
    assert not output.exists()


def test_domain_recheck_fails_closed_on_mumei_binary_pin_mismatch(tmp_path, monkeypatch, capsys):
    evidence = tmp_path / "evidence"
    corpus = tmp_path / "corpus"
    binary = tmp_path / "mumei"
    evidence.mkdir()
    binary.write_bytes(b"fixture binary")
    results = {"toolchain": {"mumei_binary_sha256": "0" * 64, "corpus_manifest_sha256": "0" * 64}}
    (evidence / "lane-d-intent-origin.json").write_text(json.dumps(results), encoding="utf-8")
    (evidence / "SHA256SUMS").write_text(
        f"{hashlib.sha256((evidence / 'lane-d-intent-origin.json').read_bytes()).hexdigest()}  "
        "lane-d-intent-origin.json\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(recheck, "CORPUS_DIR", corpus)
    rc = recheck.main([
        "--evidence-dir", str(evidence), "--mumei-bin", str(binary),
        "--output-dir", str(tmp_path / "output"),
    ])
    assert rc == 1
    assert "Mumei binary SHA256 does not match" in capsys.readouterr().err


def test_domain_recheck_fails_closed_on_nonreproducible_frozen_transplant(tmp_path, monkeypatch, capsys):
    evidence = tmp_path / "evidence"
    corpus = tmp_path / "corpus"
    binary = tmp_path / "mumei"
    evidence.mkdir()
    _write_recheck_fixture(evidence, corpus, binary, bad_transplant=True)
    monkeypatch.setattr(recheck, "CORPUS_DIR", corpus)
    monkeypatch.setattr(recheck.bench, "verify_modules", lambda *args, **kwargs: pytest.fail("unexpected verify"))
    output = tmp_path / "output"
    rc = recheck.main([
        "--evidence-dir", str(evidence), "--mumei-bin", str(binary), "--output-dir", str(output),
    ])
    assert rc == 1
    assert "frozen transplant bytes differ from recomputed source" in capsys.readouterr().err
    assert not output.exists()


def test_domain_recheck_writes_separate_unrestricted_and_restricted_results(tmp_path, monkeypatch):
    evidence = tmp_path / "evidence"
    corpus = tmp_path / "corpus"
    binary = tmp_path / "mumei"
    evidence.mkdir()
    _write_recheck_fixture(evidence, corpus, binary)
    monkeypatch.setattr(recheck, "CORPUS_DIR", corpus)

    def fake_verify(modules, cwd, env, workspace, mumei_bin, unavailable, *, report_parse_errors):
        assert report_parse_errors is True
        path = modules[0]
        if "modules" not in path.parts:
            outcome = "proven"
        elif path.name.endswith("_onto_buggy.mm"):
            outcome = "refuted"
        else:
            outcome = "proven"
        return {"modules": [{"result": {"outcome": outcome}}]}

    monkeypatch.setattr(recheck.bench, "verify_modules", fake_verify)
    output_dir = tmp_path / "output"
    assert recheck.main([
        "--evidence-dir", str(evidence), "--mumei-bin", str(binary), "--output-dir", str(output_dir),
    ]) == 0
    output = json.loads((output_dir / "domain-restricted.json").read_text(encoding="utf-8"))
    assert output["schema"] == "lane-d-domain-restricted/v1"
    assert output["rows"] == [{
        "case_id": "fixture-case",
        "origin": "buggy",
        "projection_sha256": {
            "buggy": hashlib.sha256((corpus / "cases/fixture-case/buggy.mm").read_bytes()).hexdigest(),
            "fixed": hashlib.sha256((corpus / "cases/fixture-case/fixed.mm").read_bytes()).hexdigest(),
        },
        "unrestricted": {
            "buggy": "proven", "fixed": "proven", "classification": "vacuous_or_weak",
        },
        "domain_restricted": {
            "buggy": "refuted", "fixed": "proven", "classification": "discriminates",
        },
        "restricted_requires": "requires: (x >= 0) && (x > 0);",
    }]
    assert output["summary"]["code_origin"]["buggy"]["domain_restricted"]["discriminating_count"] == 1
    assert output["summary"]["code_origin"]["buggy"]["unrestricted"]["discriminating_count"] == 0
    assert output["summary"]["intent_origin"]["domain_restricted"]["classification_counts"] == {
        "discriminates": 0, "vacuous_or_weak": 0, "overstrict": 0, "inconclusive": 0,
    }
    recheck.verify_evidence_sums(output_dir)


def test_domain_recheck_records_nontransplantable_origins_without_verifying(tmp_path, monkeypatch):
    evidence = tmp_path / "evidence"
    corpus = tmp_path / "corpus"
    binary = tmp_path / "mumei"
    evidence.mkdir()
    _write_recheck_fixture(evidence, corpus, binary, nontransplantable_origin=True)
    monkeypatch.setattr(recheck, "CORPUS_DIR", corpus)
    verified_paths = []

    def fake_verify(modules, cwd, env, workspace, mumei_bin, unavailable, *, report_parse_errors):
        assert report_parse_errors is True
        path = modules[0]
        verified_paths.append(path)
        if "modules" not in path.parts:
            outcome = "proven"
        elif path.name.endswith("_onto_buggy.mm"):
            outcome = "refuted"
        else:
            outcome = "proven"
        return {"modules": [{"result": {"outcome": outcome}}]}

    monkeypatch.setattr(recheck.bench, "verify_modules", fake_verify)
    output_dir = tmp_path / "output"
    assert recheck.main([
        "--evidence-dir", str(evidence), "--mumei-bin", str(binary), "--output-dir", str(output_dir),
    ]) == 0
    output = json.loads((output_dir / "domain-restricted.json").read_text(encoding="utf-8"))
    rows = {row["origin"]: row for row in output["rows"]}
    assert rows["buggy"]["domain_restricted"]["classification"] == "discriminates"
    assert rows["fixed"]["unrestricted"] == {
        "buggy": None, "fixed": None, "classification": "inconclusive",
    }
    assert rows["fixed"]["domain_restricted"] == {
        "status": "not_transplantable",
        "reason": "frozen parameter signature mismatch",
        "classification": "inconclusive",
    }
    assert rows["fixed"]["restricted_requires"] is None
    assert not any(path.name.startswith("from_fixed_onto_") for path in verified_paths)
    fixed_summary = output["summary"]["code_origin"]["fixed"]["domain_restricted"]
    assert fixed_summary["classification_counts"]["inconclusive"] == 1
    assert fixed_summary["discriminating_count"] == 0


def test_domain_recheck_fails_when_frozen_and_recomputed_transplant_status_disagree(
    tmp_path, monkeypatch, capsys,
):
    evidence = tmp_path / "evidence"
    corpus = tmp_path / "corpus"
    binary = tmp_path / "mumei"
    evidence.mkdir()
    _write_recheck_fixture(
        evidence,
        corpus,
        binary,
        nontransplantable_origin=True,
        nontransplantable_recomputes_transplantable=True,
    )
    monkeypatch.setattr(recheck, "CORPUS_DIR", corpus)
    monkeypatch.setattr(recheck.bench, "verify_modules", lambda *args, **kwargs: pytest.fail("unexpected verify"))
    output_dir = tmp_path / "output"
    assert recheck.main([
        "--evidence-dir", str(evidence), "--mumei-bin", str(binary), "--output-dir", str(output_dir),
    ]) == 1
    assert "frozen and recomputed transplant status disagree" in capsys.readouterr().err
    assert not output_dir.exists()
