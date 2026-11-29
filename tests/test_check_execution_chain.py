"""Tests for scripts/check_execution_chain.py — synthetic fixture chains only."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.check_execution_chain import GENESIS, chain_step, main, record_digest, verify_chain


def make_record(index: int, prev: str) -> dict:
    return {
        "prev_chain_digest": prev,
        "input_digest": hash_input(index),
        "verdict_digest": hash_verdict(index),
        "verifier_build": "mumei 0.7.1 test-fixture",
        "declared_at": f"2026-11-30T00:00:{index:02d}Z",
    }


def hash_input(index: int) -> str:
    import hashlib
    return hashlib.sha256(f"input-{index}".encode()).hexdigest()


def hash_verdict(index: int) -> str:
    import hashlib
    return hashlib.sha256(f"verdict-{index}".encode()).hexdigest()


def honest_chain(length: int = 4) -> list[dict]:
    records, prev = [], GENESIS
    for index in range(length):
        record = make_record(index, prev)
        records.append(record)
        prev = chain_step(prev, record)
    return records


def write_jsonl(path: Path, records: list[dict]) -> Path:
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    return path


def test_honest_chain_is_consistent():
    records = honest_chain()
    digest, problems = verify_chain(records)
    assert problems == []
    assert digest is not None


def test_fold_matches_manual_recompute():
    records = honest_chain()
    prev = GENESIS
    for record in records:
        prev = chain_step(prev, record)
    digest, problems = verify_chain(records)
    assert digest == prev


def test_record_removal_detected():
    records = honest_chain()
    del records[2]
    _, problems = verify_chain(records)
    assert any("prev_chain_digest" in p for p in problems)


def test_record_reordering_detected():
    records = honest_chain()
    records[1], records[2] = records[2], records[1]
    _, problems = verify_chain(records)
    assert any("prev_chain_digest" in p for p in problems)


def test_single_field_tamper_detected():
    records = honest_chain()
    tampered = dict(records[1])
    tampered["input_digest"] = hash_input(999)
    records[1] = tampered
    _, problems = verify_chain(records)
    assert any("prev_chain_digest" in p for p in problems)


def test_last_record_truncation_detected_against_claimed_digest(tmp_path):
    records = honest_chain()
    full_digest, _ = verify_chain(records)
    path = write_jsonl(tmp_path / "chain.jsonl", records[:-1])
    rc = main([str(path), "--expect-digest", full_digest])
    assert rc == 1


def test_genesis_must_be_zero_digest():
    records = honest_chain()
    records[0]["prev_chain_digest"] = "f" * 64
    _, problems = verify_chain(records)
    assert any("prev_chain_digest" in p for p in problems)


def test_missing_key_detected():
    records = honest_chain()
    del records[0]["declared_at"]
    _, problems = verify_chain(records)
    assert any("keys must be exactly" in p for p in problems)


def test_extra_key_detected():
    records = honest_chain()
    records[0]["witnessed_at"] = "2026-11-30T00:00:00Z"
    _, problems = verify_chain(records)
    assert any("keys must be exactly" in p for p in problems)


def test_empty_chain_is_a_problem():
    digest, problems = verify_chain([])
    assert digest is None
    assert any("empty" in p for p in problems)


def test_cli_passes_honest_chain(tmp_path, capsys):
    records = honest_chain()
    digest, _ = verify_chain(records)
    path = write_jsonl(tmp_path / "chain.jsonl", records)
    assert main([str(path), "--expect-digest", digest]) == 0
    out = capsys.readouterr().out
    assert "chain consistent" in out


def test_cli_json_reports_witnessless_reading(tmp_path, capsys):
    path = write_jsonl(tmp_path / "chain.jsonl", honest_chain())
    assert main([str(path), "--json"]) == 0
    verdict = json.loads(capsys.readouterr().out)
    assert verdict["consistent"] is True
    assert verdict["witnessed"] is False
    assert "not forgery-proof" in verdict["reading"]


def test_non_json_lines_are_reported(tmp_path):
    path = tmp_path / "chain.jsonl"
    path.write_text('{"a": 1}\nnot json\n', encoding="utf-8")
    assert main([str(path)]) == 1


def test_canonical_record_digest_is_key_order_independent():
    record = make_record(0, GENESIS)
    shuffled = dict(reversed(list(record.items())))
    assert record_digest(record) == record_digest(shuffled)
