"""Tests for the real generation adapter lane: versioned prompt template
binding, OpenRouter-compatible adapter transport behavior, secret non-leakage.

The real adapter is NEVER executed against a live endpoint here — all tests
inject a mock transport layer. No real LLM calls, no real candidates.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import generate_iteration2_candidates as gr  # noqa: E402

SENTINEL_KEY = "fake-sentinel-key-never-a-real-credential-000000"


import pytest


@pytest.fixture(autouse=True)
def sentinel_env(monkeypatch):
    """Adapter tests inject the credential through the environment exclusively —
    the adapter API deliberately has no key parameter."""
    monkeypatch.setenv("LLM_API_KEY", SENTINEL_KEY)


def make_adapter(transport, **kwargs):
    return gr.OpenRouterProvider(model="test-model-v0", transport=transport, **kwargs)


def capture_transport(status=200, body=None, recorded=None):
    def transport(url, payload, headers, timeout):
        if recorded is not None:
            recorded.append({"url": url, "payload": payload, "headers": dict(headers), "timeout": timeout})
        response = body
        if response is None:
            response = json.dumps({"choices": [{"message": {"content": '{"atom": "f"}'}}]}).encode()
        return status, response
    return transport


# ---------------------------------------------------------------------------
# versioned prompt template binding
# ---------------------------------------------------------------------------

def test_template_digest_matches_actual_template_bytes():
    template_bytes = (ROOT / "scripts" / "iteration2_prompt_template_v1.txt").read_bytes()
    assert gr.PROMPT_TEMPLATE_SHA256 == hashlib.sha256(template_bytes).hexdigest()


def test_template_digest_pin_in_policy_matches_template_bytes():
    policy = gr.build_policy_document("mock", "mock-deterministic-v0", {"seed": 0})
    template_bytes = (ROOT / "scripts" / "iteration2_prompt_template_v1.txt").read_bytes()
    assert policy["llm_identity"]["prompt_template_sha256"] == hashlib.sha256(template_bytes).hexdigest()


def test_template_mutation_changes_digest_negative(tmp_path):
    """A mutated template produces a different digest — stale pins fail closed."""
    template_bytes = (ROOT / "scripts" / "iteration2_prompt_template_v1.txt").read_bytes()
    mutated = template_bytes + b"\n"
    assert hashlib.sha256(mutated).hexdigest() != gr.PROMPT_TEMPLATE_SHA256


def test_template_declares_contract_only_output_contract():
    text = gr.PROMPT_TEMPLATE_TEXT
    # the template must instruct contract-fields-only output, no metadata keys
    for key in ("atom", "params", "types", "struct_defs", "requires", "ensures"):
        assert f'"{key}"' in text
    assert "schema_version" in text and "provenance" in text and "policy_id" in text  # named as prohibited
    assert "FAIL" in text  # fail instruction present


def test_rendered_prompt_carries_only_sanitized_metadata():
    meta = {"id": "X", "function": "f", "requires": "x > 0"}
    prompt = gr.build_prompt(meta)
    parsed = gr.extract_case_metadata(prompt)
    assert parsed == meta
    assert gr.STRENGTHENING_PRINCIPLES in prompt


def test_mock_pipeline_still_passes_through_rendered_template(tmp_path):
    """Mock regression: the identical rendered prompt surface drives both mock
    and real adapters — the mock parses the same template format."""
    import hashlib as h
    cases = json.loads((ROOT / "proofs" / "replacement_recheck" / "vendored" / "llm_contract_benchmark_round6_v2.json").read_text())["cases"]
    bench = ROOT / "proofs" / "replacement_recheck" / "vendored" / "llm_contract_benchmark_round6_v2.json"
    result = gr.run_generation(cases[:1], bench.read_bytes(),
                               gr.TemplateMockProvider(), {"seed": 0}, tmp_path / "ws", rows=[("GO03-D06", 1)])
    assert result["status"] in ("completed", "incomplete")  # row subset may fail coverage — surface check only
    prompts = list((tmp_path / "ws").rglob("run1.txt")) if (tmp_path / "ws").exists() else []
    if prompts:
        content = prompts[0].read_text()
        assert "CASE_METADATA_JSON_BEGIN" in content


# ---------------------------------------------------------------------------
# adapter transport behavior — mock transport only, never a live endpoint
# ---------------------------------------------------------------------------

def test_adapter_positive_returns_content_only():
    recorded = []
    adapter = make_adapter(capture_transport(recorded=recorded))
    out = adapter.complete("prompt text", {"temperature": 0, "seed": 0})
    assert out == '{"atom": "f"}'
    # correct endpoint/payload shape, key only in the Authorization header
    assert recorded[0]["url"] == "https://openrouter.ai/api/v1/chat/completions"
    payload = json.loads(recorded[0]["payload"])
    assert payload["model"] == "test-model-v0"
    assert payload["messages"][0]["content"] == "prompt text"
    assert payload["temperature"] == 0 and isinstance(payload["temperature"], (int, float)) and not isinstance(payload["temperature"], bool)  # regression pin: JSON number, never string — real providers reject string temperatures
    assert recorded[0]["headers"]["Authorization"] == f"Bearer {SENTINEL_KEY}"


def test_adapter_http_failure_fail_closed():
    adapter = make_adapter(capture_transport(status=500))
    try:
        adapter.complete("x", {})
        raise AssertionError("must raise")
    except gr.ProviderError as exc:
        assert "HTTP 500" in str(exc)
        assert SENTINEL_KEY not in str(exc)


def test_adapter_malformed_response_fail_closed():
    adapter = make_adapter(capture_transport(body=b"not json"))
    try:
        adapter.complete("x", {})
        raise AssertionError("must raise")
    except gr.ProviderError as exc:
        assert SENTINEL_KEY not in str(exc)


def test_adapter_empty_content_fail_closed():
    body = json.dumps({"choices": [{"message": {"content": ""}}]}).encode()
    adapter = make_adapter(capture_transport(body=body))
    try:
        adapter.complete("x", {})
        raise AssertionError("must raise")
    except gr.ProviderError:
        pass


def test_adapter_no_key_in_environment_fail_closed(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    try:
        gr.OpenRouterProvider(model="m", transport=capture_transport())
        raise AssertionError("must raise")
    except gr.ProviderError as exc:
        assert "no API key" in str(exc)


def test_adapter_reads_key_from_environment(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", SENTINEL_KEY)
    adapter = gr.OpenRouterProvider(model="m", transport=capture_transport())
    assert adapter._api_key == SENTINEL_KEY  # noqa: SLF001 — test-only presence check, never printed


def test_secret_sentinel_never_in_errors_or_artifacts(tmp_path, monkeypatch):
    """Secret scan sentinel: the key must never appear in any error message,
    rejection, or workspace artifact byte — across success and failure paths."""
    monkeypatch.setenv("LLM_API_KEY", SENTINEL_KEY)

    def failing_transport(url, payload, headers, timeout):
        return 503, b"upstream exploded"

    adapter = gr.OpenRouterProvider(model="m", transport=failing_transport)
    try:
        adapter.complete("x", {})
        raise AssertionError("must raise")
    except gr.ProviderError as exc:
        assert SENTINEL_KEY not in str(exc)
        assert SENTINEL_KEY not in repr(exc)

    # full generation run with failing adapter: rejections carry no secret
    import hashlib as h
    bench = ROOT / "proofs" / "replacement_recheck" / "vendored" / "llm_contract_benchmark_round6_v2.json"
    cases = json.loads(bench.read_text())["cases"]
    result = gr.run_generation(cases, bench.read_bytes(),
                               adapter, {"seed": 0}, tmp_path / "ws")
    assert result["status"] == "incomplete"
    assert any("provider failure" in r for r in result["rejections"])
    serialized = json.dumps(result)
    assert SENTINEL_KEY not in serialized
    if (tmp_path / "ws").exists():
        for file in (tmp_path / "ws").rglob("*"):
            if file.is_file():
                assert SENTINEL_KEY.encode() not in file.read_bytes()


def test_adapter_provenance_class_is_producer_declared():
    adapter = make_adapter(capture_transport())
    assert adapter.provenance_class == "producer_declared"
    assert gr.MockProvider.provenance_class == "producer_declared"


def test_adapter_transport_exception_fail_closed_no_secret():
    def exploding_transport(url, payload, headers, timeout):
        raise gr.ProviderError("transport failure: TimeoutError")
    adapter = make_adapter(exploding_transport)
    try:
        adapter.complete("x", {})
        raise AssertionError("must raise")
    except gr.ProviderError as exc:
        assert SENTINEL_KEY not in str(exc)


def test_adapter_non_https_endpoint_rejected():
    for url in ("http://openrouter.ai/api/v1/chat/completions", "http://localhost:8080/v1", "ftp://x", "openrouter.ai/no-scheme"):
        try:
            gr.OpenRouterProvider(model="m", base_url=url, transport=capture_transport())
            raise AssertionError(f"must reject {url}")
        except gr.ProviderError as exc:
            assert "https" in str(exc)
            assert SENTINEL_KEY not in str(exc)


def test_adapter_unexpected_transport_exception_normalized():
    def weird_transport(url, payload, headers, timeout):
        raise RuntimeError("unexpected internal detail must never propagate")
    adapter = make_adapter(weird_transport)
    try:
        adapter.complete("x", {})
        raise AssertionError("must raise")
    except gr.ProviderError as exc:
        # category-only: the original message never propagates
        assert "unexpected internal detail" not in str(exc)
        assert SENTINEL_KEY not in str(exc)


def test_adapter_non_unicode_response_normalized():
    adapter = make_adapter(capture_transport(body=b"\xff\xfe\x00invalid"))
    try:
        adapter.complete("x", {})
        raise AssertionError("must raise")
    except gr.ProviderError as exc:
        assert SENTINEL_KEY not in str(exc)


def test_policy_document_records_decode_params_as_json_numbers(tmp_path):
    """Regression pin: the policy document emitted by the mock pipeline must
    record decode_parameters typed as JSON numbers — a stringly temperature
    passed real provider validation undetected because the mock never type-checks."""
    import hashlib as h
    bench = ROOT / "proofs" / "replacement_recheck" / "vendored" / "llm_contract_benchmark_round6_v2.json"
    cases = json.loads(bench.read_text())["cases"]
    result = gr.run_generation(cases, bench.read_bytes(),
                               gr.TemplateMockProvider(), {"seed": 0, "temperature": 0}, tmp_path / "ws")
    assert result["status"] == "completed"
    policy = json.loads((tmp_path / "ws" / "policy.json").read_text())
    decode = policy["llm_identity"]["decode_parameters"]
    assert isinstance(decode["temperature"], (int, float)) and not isinstance(decode["temperature"], bool)
    assert isinstance(decode["seed"], int) and not isinstance(decode["seed"], bool)
    # serialized form must round-trip as numbers, not strings
    reparsed = json.loads(json.dumps(policy))
    assert isinstance(reparsed["llm_identity"]["decode_parameters"]["temperature"], (int, float))
