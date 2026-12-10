"""Integrity checks for the live Lane C LLM provenance validation evidence."""

import hashlib
import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ROUND = REPO_ROOT / "docs" / "analysis" / "evidence" / "lane-c-provenance-live-2026-12-11"
REPORT = REPO_ROOT / "docs" / "analysis" / "2026-12-11-lane-c-provenance-live-validation.md"
PREREG = REPO_ROOT / "docs" / "analysis" / "2026-12-11-lane-c-provenance-live-validation-preregistration.md"
ARTIFACTS = ROUND / "artifacts" / "specimens" / "python" / "py-05-intutils"
EXPECTED_LIMITATIONS = [
    "sdk-internal retry attempts are collapsed into the final success or error event",
    "injected clients, direct OpenAI construction outside AgentConfig.create_client, MCP sampling, successful streaming completions, alternate SDK accessors, and subprocesses are outside this capture path",
    "concurrent independent audit invocations in one Python process are outside this capture path",
    "programmatic capture in long-running processes uses an unbounded in-memory buffer unless the caller manages the recorder lifecycle",
    "unrelated non-audit factory clients in the same Python process during an active audit window cannot be distinguished from audit calls",
    "capture-disabled factory clients constructed before the active audit window and reused during it are outside this capture path",
    "source-file, callsite, cache-hit, logical-call, transport-attempt, commit/config-digest, process, and thread attribution are not captured by this minimum slice",
]
RUN_START_KEYS = {"schema", "record_type", "run_id", "timestamp_utc", "capture_scope", "capture_coverage", "limitations"}
EVENT_KEYS = {
    "schema", "record_type", "run_id", "sequence", "timestamp_utc", "provider", "operation", "model",
    "status", "status_code", "error_type", "response_id", "request_id", "attribution",
}
RUN_END_KEYS = {"schema", "record_type", "run_id", "timestamp_utc", "event_count"}

EXPECTED_FILES = {
    "artifacts/specimens/python/py-05-intutils/audit.json",
    "artifacts/specimens/python/py-05-intutils/audit.md",
    "artifacts/specimens/python/py-05-intutils/coverage.json",
    "artifacts/specimens/python/py-05-intutils/llm-provenance.jsonl",
    "artifacts/specimens/python/py-05-intutils/llm-provenance.markdown.jsonl",
    "cache-policy.json",
    "invocations/specimens/python/py-05-intutils/attempt-01.stderr",
    "invocations/specimens/python/py-05-intutils/attempt-01.stdout",
    "invocations/specimens/python/py-05-intutils/attempts.jsonl",
    "preflight/metadata.json",
    "preflight/response-body.bin",
    "run.json",
}


def strict_object(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate object key {key!r}")
        out[key] = value
    return out


def strict_loads(text: str):
    def reject_constant(value):
        raise ValueError(f"non-finite JSON constant {value!r}")
    return json.loads(text, object_pairs_hook=strict_object, parse_constant=reject_constant)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path) -> dict:
    return strict_loads(path.read_text(encoding="utf-8"))


def rows(name: str) -> list[dict]:
    return [strict_loads(line) for line in (ARTIFACTS / name).read_text(encoding="utf-8").splitlines()]


def test_evidence_file_set_is_closed():
    actual = {p.relative_to(ROUND).as_posix() for p in ROUND.rglob("*") if p.is_file()}
    assert actual == EXPECTED_FILES


def test_report_pins_every_raw_file():
    text = REPORT.read_text(encoding="utf-8")
    for rel in sorted(EXPECTED_FILES):
        p = ROUND / rel
        assert f"| `{rel}` | {p.stat().st_size} | `{sha(p)}` |" in text, rel
    assert "67697e2925ef3d05bcc1cdeed5c91b5c7b7d36c9" in text
    assert "a00ea7d6041fe26183b1624a4e42b3eb88a9648b648e4537774002be29c7ac7e" in text
    assert "53637 bytes" in text
    assert "b634b038e656a80f7967b637e1969fce0b81516e" in text
    assert "pending_post_merge" not in text


def test_run_protocol_and_pins_match_preregistration():
    run = load_json(ROUND / "run.json")
    prereg = PREREG.read_text(encoding="utf-8")
    assert run["protocol"]["specimens"] == ["specimens/python/py-05-intutils"]
    assert run["protocol"]["max_attempts"] == 2
    assert run["protocol"]["jobs"] == 1
    assert run["protocol"]["audit_timeout"] == 900
    assert run["protocol"]["invocation_timeout"] == 3900
    assert run["protocol"]["llm_temperature"] == 0.0
    assert run["protocol"]["llm_provenance_capture"] is True
    pins = run["pins"]
    assert pins["mumei_demo_commit"] == "074197fad537421a519148d80d2f5c9298f8894e"
    assert pins["mumei_agent_commit"] == "f939d7c355d072ac2da17d4380669636275639c5"
    assert pins["mumei_commit"] == "becfff7bcabd343dc3539afed9efd8711ab5917d"
    assert pins["mumei_version"] == "mumei 0.7.4"
    assert pins["mumei_bin_sha256"] == "1822e995d0973c678f636dd843b5cef6fc22ad75e21200fca0bc41cd8a863148"
    assert pins["llm_model"] == "openai/gpt-6-luna"
    assert pins["llm_base_url_host"] == "openrouter.ai"
    assert pins["llm_temperature"] == "0"
    assert pins["llm_key_set"] is True
    assert pins["openai_api_key_set"] is False
    assert "6ebe36c3635beb11acf69a4aceaf9dd73a084ea2" in prereg
    assert "71cc7316e3bdf35a07ba47cb3c701a0a32a0e512" in prereg
    assert "merge commit of this pre-registration PR" in prereg


def test_preflight_and_cache_policy_gate_facts():
    preflight = load_json(ROUND / "preflight" / "metadata.json")
    cache = load_json(ROUND / "cache-policy.json")
    assert preflight["status"] == 200
    assert preflight["ok"] is True
    assert preflight["compatibility_dropped"] == []
    assert preflight["llm_api_key_set"] is True
    assert preflight["openai_api_key_set"] is False
    assert preflight["llm_response_id"] is not None
    assert preflight["llm_request_id"] is None
    assert cache["cache_disabled_by_empty_value"] is True
    assert cache["mumei_spec_cache_dir_present"] is True
    assert cache["mumei_spec_cache_dir_empty"] is True
    assert cache["dotenv_absent_in_mumei_agent_checkout"] is True
    assert cache["resolved_model_endpoint_match"] is True
    assert cache["spec_cache_schema_version"] == 4


def test_exact_sidecar_shape_and_coverage_binding():
    coverage = load_json(ARTIFACTS / "coverage.json")
    binding = coverage["llm_provenance"]
    assert binding["schema"] == "mumei-demo.lane-c-llm-provenance-binding/v0"
    assert binding["capture_schema"] == "mumei-agent.llm-provenance/v1"
    assert sorted(p.name for p in ARTIFACTS.glob("llm-provenance*.jsonl")) == [
        "llm-provenance.jsonl",
        "llm-provenance.markdown.jsonl",
    ]
    assert sorted(x["path"] for x in binding["artifacts"]) == [
        "llm-provenance.jsonl",
        "llm-provenance.markdown.jsonl",
    ]
    for entry in binding["artifacts"]:
        p = ARTIFACTS / entry["path"]
        assert sha(p) == entry["sha256"]
        assert p.stat().st_size == entry["bytes"]
    assert len({x["run_id"] for x in binding["artifacts"]}) == 2


def test_sidecar_event_structure_and_primary_endpoint_values():
    expected = {
        "llm-provenance.jsonl": "0fbcec4674c8472787f786a9648ed2e2",
        "llm-provenance.markdown.jsonl": "e863dba3cf4d40469ccabd6cc2919867",
    }
    for name, run_id in expected.items():
        rs = rows(name)
        assert [r["record_type"] for r in rs] == ["run_start", "event", "event", "run_end"]
        assert set(rs[0]) == RUN_START_KEYS
        assert set(rs[-1]) == RUN_END_KEYS
        assert all(set(r) == EVENT_KEYS for r in rs[1:-1])
        assert all(r["schema"] == "mumei-agent.llm-provenance/v1" for r in rs)
        assert all(r["run_id"] == run_id for r in rs)
        assert re.fullmatch(r"[0-9a-f]{32}", run_id)
        assert all(isinstance(r["timestamp_utc"], str) and r["timestamp_utc"].endswith("Z") for r in rs)
        assert rs[0]["capture_scope"] == "openai_compatible_chat_completions_final_response"
        assert rs[0]["capture_coverage"] == "agent_config_create_client_only"
        assert rs[0]["limitations"] == EXPECTED_LIMITATIONS
        assert rs[-1]["event_count"] == 2
        events = rs[1:-1]
        assert [r["sequence"] for r in events] == [1, 2]
        assert all(r["status"] == "success" for r in events)
        assert all(r["status_code"] is None for r in events)
        assert all(r["error_type"] is None for r in events)
        assert all(r["attribution"] == {"callsite": None, "source_file": None} for r in events)
        assert all(r["provider"] == "openai-compatible" for r in events)
        assert all(r["operation"] == "chat.completions.create" for r in events)
        assert all(r["model"] == "openai/gpt-6-luna" for r in events)
        assert all(isinstance(r["response_id"], str) and r["response_id"] for r in events)
        assert len({r["response_id"] for r in events}) == 2
        assert all(r["request_id"] is None for r in events)


def test_usage_lower_bound_and_invocation_completeness():
    audit = load_json(ARTIFACTS / "audit.json")
    coverage = load_json(ARTIFACTS / "coverage.json")
    json_events = rows("llm-provenance.jsonl")[1:-1]
    assert audit["success"] is True
    assert audit["errors"] == []
    assert audit["heal_errors"] == []
    assert audit["skipped_rate_limited_files"] == []
    assert audit["source_dir"] == "specimens/python/py-05-intutils"
    assert audit["llm_usage"]["calls"] == 2
    assert len(json_events) >= audit["llm_usage"]["calls"]
    assert any(r["status"] == "success" for r in json_events)
    assert coverage["meta"]["llm_provenance_capture"] is True
    attempts = [strict_loads(line) for line in (ROUND / "invocations" / "specimens" / "python" / "py-05-intutils" / "attempts.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(attempts) == 1
    assert attempts[0]["attempt"] == 1
    assert attempts[0]["outcome"] == "success"
    assert attempts[0]["exit_code"] == 0
    assert attempts[0]["failure_signature"] is None
    assert sha(ROUND / "invocations" / "specimens" / "python" / "py-05-intutils" / "attempt-01.stdout") == attempts[0]["stdout_sha256"]
    assert sha(ROUND / "invocations" / "specimens" / "python" / "py-05-intutils" / "attempt-01.stderr") == attempts[0]["stderr_sha256"]


def test_no_secret_or_void_signature_in_evidence():
    key_shape = re.compile(rb"sk-or-[A-Za-z0-9_-]{8,}")
    void = re.compile(r"HTTP[/ ]+(?:4\d\d|5\d\d)|status(?: code)?[ :=]+(?:4\d\d|5\d\d)|API key expired|no LLM calls recorded", re.I)
    for p in ROUND.rglob("*"):
        if not p.is_file():
            continue
        raw = p.read_bytes()
        assert not key_shape.search(raw), p
        if "invocations" in p.parts or p.name == "audit.json":
            assert not void.search(raw.decode("utf-8", "ignore")), p


def test_no_checkout_local_paths_in_evidence():
    for p in ROUND.rglob("*"):
        if not p.is_file():
            continue
        text = p.read_bytes().decode("utf-8", "ignore")
        assert "/home/" not in text, p
        assert "lane-c-provenance-live/mumei" not in text, p
        assert "/tmp/" not in text, p


def test_report_preserves_preregistered_boundary_and_result():
    text = REPORT.read_text(encoding="utf-8")
    assert "response IDs were captured for all" in text
    assert "`unresolved_provider_or_capture`" in text
    assert "not proof of either provider non-emission or a capture defect" in text
    assert "not a Lane C detection or extraction remeasurement" in text
    assert "not correctness," in text
    assert "semantic-equivalence, or production-acceptance evidence" in text
    assert "not proof of deterministic provider behavior" in text
    assert "complete logical-call capture" in text
    assert "wire-level completeness" in text
    assert "cache hits, logical" in text
    assert "transport retry attempts" in text
    assert "out-of-factory clients" in text


def test_lane_registration():
    workflow = (REPO_ROOT / ".github" / "workflows" / "specimens.yml").read_text(encoding="utf-8")
    assert "tests/test_lane_c_provenance_live_evidence.py" in workflow
    assert "docs/analysis/evidence/lane-c-provenance-live-2026-12-11/**" in workflow
    assert "docs/analysis/2026-12-11-lane-c-provenance-live-validation.md" in workflow
