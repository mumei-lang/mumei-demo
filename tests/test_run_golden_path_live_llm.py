"""Hermetic tests for scripts/run_golden_path_live_llm.py — the golden path
live LLM lane. Never a live endpoint: mock transport bytes only."""
import json
import os
import stat
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run_golden_path_live_llm as lane  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SCENARIO = ROOT / "scenarios" / "real_migration_payment_ledger"


@pytest.fixture
def fake_mumei(tmp_path):
    exe = tmp_path / "mumei-fake"
    exe.write_text('#!/usr/bin/env bash\necho \'{"status": "success", "diagnostics": [], "z3_version": "4.14.1.0"}\'\n')
    exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    return str(exe)


def test_fixture_mode_end_to_end(tmp_path, fake_mumei):
    out = tmp_path / "evidence"
    result = lane.run_lane(
        scenario_dir=SCENARIO, atom="split_cents", mumei_bin=fake_mumei,
        output_dir=out, with_llm=False, model="unused",
    )
    assert result["status"] == "complete", result
    assert result["mode"] == "fixture"
    artifact = json.loads((out / "lane_evidence.json").read_bytes())
    assert artifact["verification"]["outcome"] == "proven"
    assert artifact["cost_evidence"]["model"] == "mock-deterministic-v0"
    assert artifact["llm_output"]["sha256"]
    # raw untrusted bytes persisted digest-pinned
    raw = (out / "llm_output.untrusted.bytes").read_bytes()
    import hashlib
    assert hashlib.sha256(raw).hexdigest() == artifact["llm_output"]["sha256"]
    # report carries digest+byte_count, full text flagged
    assert artifact["llm_output"]["byte_count"] == len(raw)
    # manifest pins both artifacts
    manifest = json.loads((out / "lane_manifest.json").read_bytes())
    assert set(manifest["artifacts"]) == {"lane_evidence.json", "llm_output.untrusted.bytes"}


def test_with_llm_without_key_fails_closed(tmp_path, fake_mumei, monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    result = lane.run_lane(
        scenario_dir=SCENARIO, atom="split_cents", mumei_bin=fake_mumei,
        output_dir=tmp_path / "o", with_llm=True, model="m",
    )
    assert result["status"] == "fail_closed"
    assert "no provider key" in result["reason"]


def test_live_mode_with_mock_transport(tmp_path, fake_mumei, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "test-sentinel-never-logged")
    captured = {}

    def mock_transport(url, payload, headers, timeout):
        captured["auth_in_payload_or_url"] = "test-sentinel" in payload.decode() or "test-sentinel" in url
        body = json.dumps({
            "choices": [{"message": {"content": json.dumps({"atom": "split_cents", "requires": "amount_cents >= 0 && recipient_count > 0", "ensures": "result >= 0 && result * recipient_count <= amount_cents"})}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
        }).encode()
        return 200, body

    result = lane.run_lane(
        scenario_dir=SCENARIO, atom="split_cents", mumei_bin=fake_mumei,
        output_dir=tmp_path / "o", with_llm=True, model="openai/gpt-5.1",
        transport=mock_transport,
    )
    assert result["status"] == "complete", result
    assert result["mode"] == "live-llm"
    artifact = json.loads((tmp_path / "o" / "lane_evidence.json").read_bytes())
    # cost evidence: provider-reported usage recorded verbatim
    assert artifact["cost_evidence"]["token_usage"] == {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150}
    assert artifact["cost_evidence"]["model"] == "openai/gpt-5.1"
    # secret never in artifacts
    evidence_bytes = (tmp_path / "o" / "lane_evidence.json").read_bytes() + (tmp_path / "o" / "lane_manifest.json").read_bytes()
    assert b"test-sentinel" not in evidence_bytes
    assert not captured["auth_in_payload_or_url"]


def test_unparseable_llm_output_is_observation_not_failure(tmp_path, fake_mumei, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "x")

    def bad_transport(url, payload, headers, timeout):
        return 200, json.dumps({"choices": [{"message": {"content": "not json at all"}}]}).encode()

    result = lane.run_lane(
        scenario_dir=SCENARIO, atom="split_cents", mumei_bin=fake_mumei,
        output_dir=tmp_path / "o", with_llm=True, model="m", transport=bad_transport,
    )
    assert result["status"] == "fail_closed"
    assert "observation data recorded" in result["reason"]
    assert "llm_output_sha256" in result


def test_full_text_capped_by_default(tmp_path, fake_mumei, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "x")
    long_clause = "result >= 0 && " + " && ".join(f"x{i} >= 0" for i in range(2000))

    def t(url, payload, headers, timeout):
        return 200, json.dumps({"choices": [{"message": {"content": json.dumps({"atom": "split_cents", "requires": "amount_cents >= 0", "ensures": long_clause})}}]}).encode()

    lane.run_lane(
        scenario_dir=SCENARIO, atom="split_cents", mumei_bin=fake_mumei,
        output_dir=tmp_path / "o", with_llm=True, model="m", transport=t,
    )
    artifact = json.loads((tmp_path / "o" / "lane_evidence.json").read_bytes())
    assert len(artifact["candidate"]["ensures"]) <= lane.FULL_TEXT_CAP + 20
    assert artifact["candidate"]["full_text_included"] is False


def test_unknown_atom_fails_closed(fake_mumei):
    with pytest.raises(ValueError, match="atom"):
        lane.load_atom_contract(SCENARIO / "mumei" / "payment_ledger.mm", "nonexistent_atom")


def test_reference_digests_recorded(tmp_path, fake_mumei):
    lane.run_lane(
        scenario_dir=SCENARIO, atom="split_cents", mumei_bin=fake_mumei,
        output_dir=tmp_path / "o", with_llm=False, model="unused",
    )
    artifact = json.loads((tmp_path / "o" / "lane_evidence.json").read_bytes())
    assert artifact["reference_requires_sha256"] != artifact["reference_ensures_sha256"]
    assert artifact["human_review_handoff"]
    assert "never correctness" in artifact["boundary"]
