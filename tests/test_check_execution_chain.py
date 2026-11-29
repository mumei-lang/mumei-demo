"""Tests for scripts/check_execution_chain.py — synthetic fixture chains only."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from scripts.check_execution_chain import GENESIS, SCHEMA, entry_digest, main, verify_chain


def make_record(index: int, prev: str) -> dict:
    record = {
        "schema": SCHEMA,
        "prev_chain_digest": prev,
        "input_digest": hashlib.sha256(f"input-{index}".encode()).hexdigest(),
        "verdict_digest": hashlib.sha256(f"verdict-{index}".encode()).hexdigest(),
        "verifier_build": "mumei 0.7.1+policy1 test-fixture",
        "declared_at": f"2026-11-30T00:00:{index:02d}Z",
    }
    record["chain_digest"] = entry_digest(record)
    return record


def honest_chain(length: int = 4) -> list[dict]:
    records, prev = [], GENESIS
    for index in range(length):
        record = make_record(index, prev)
        records.append(record)
        prev = record["chain_digest"]
    return records


def write_jsonl(path: Path, records: list[dict]) -> Path:
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    return path


def test_honest_chain_is_consistent():
    records = honest_chain()
    head, problems = verify_chain(records)
    assert problems == []
    assert head == records[-1]["chain_digest"]


def test_genesis_is_literal_string():
    assert GENESIS == "genesis"


def test_entry_digest_matches_manual_compact_array():
    record = honest_chain(1)[0]
    payload = json.dumps([
        record["schema"], record["prev_chain_digest"], record["input_digest"],
        record["verdict_digest"], record["verifier_build"], record["declared_at"],
    ], separators=(",", ":"), ensure_ascii=False).encode()
    assert entry_digest(record) == hashlib.sha256(payload).hexdigest()


def test_tampered_field_breaks_digest():
    records = honest_chain()
    records[1]["verifier_build"] = "mumei 0.0.0 forged"
    _, problems = verify_chain(records)
    assert any("record 1" in p and "recomputed payload digest" in p for p in problems)


def test_removed_record_breaks_linkage():
    records = honest_chain()
    del records[1]
    _, problems = verify_chain(records)
    assert any("record 1" in p and "prev_chain_digest" in p for p in problems)


def test_inserted_record_breaks_linkage():
    records = honest_chain()
    forged = make_record(99, records[0]["chain_digest"])
    records.insert(1, forged)
    _, problems = verify_chain(records)
    assert any("prev_chain_digest" in p for p in problems)


def test_rollback_detection():
    records = honest_chain()[:2]
    head, problems = verify_chain(records)
    assert problems == []
    assert head != honest_chain()[-1]["chain_digest"]


def test_reordered_records_break_linkage():
    records = honest_chain()
    records[1], records[2] = records[2], records[1]
    _, problems = verify_chain(records)
    assert problems


def test_wrong_schema_rejected():
    records = honest_chain()
    records[0]["schema"] = "mumei.execution-log-entry/v0"
    _, problems = verify_chain(records)
    assert any("schema" in p for p in problems)


def test_extra_keys_rejected():
    records = honest_chain()
    records[0]["extra"] = "x"
    _, problems = verify_chain(records)
    assert any("keys must be exactly" in p for p in problems)


def test_empty_chain_is_a_problem(tmp_path):
    path = write_jsonl(tmp_path / "empty.jsonl", [])
    assert main([str(path)]) == 1


def test_missing_file_is_operational_error():
    assert main(["/nonexistent/chain.jsonl"]) == 2


def test_main_passes_honest_chain(tmp_path, capsys):
    path = write_jsonl(tmp_path / "chain.jsonl", honest_chain())
    assert main([str(path)]) == 0
    assert "witnessless" in capsys.readouterr().out


def test_expect_head_match_and_mismatch(tmp_path):
    records = honest_chain()
    path = write_jsonl(tmp_path / "chain.jsonl", records)
    assert main([str(path), "--expect-head", records[-1]["chain_digest"]]) == 0
    assert main([str(path), "--expect-head", "0" * 64]) == 1


def test_input_membership_check(tmp_path):
    input_file = tmp_path / "input.mm"
    input_file.write_text("atom f(x: i64) -> i64\n")
    digest = hashlib.sha256(input_file.read_bytes()).hexdigest()
    records = honest_chain()
    records[1]["input_digest"] = digest
    records[1]["chain_digest"] = entry_digest(records[1])
    # relink successors after the edit
    for i in range(2, len(records)):
        records[i]["prev_chain_digest"] = records[i - 1]["chain_digest"]
        records[i]["chain_digest"] = entry_digest(records[i])
    path = write_jsonl(tmp_path / "chain.jsonl", records)
    assert main([str(path), "--input", str(input_file)]) == 0
    absent = tmp_path / "absent.mm"
    absent.write_text("atom g(x: i64) -> i64\n")
    assert main([str(path), "--input", str(absent)]) == 1


def test_json_output_shape(tmp_path, capsys):
    path = write_jsonl(tmp_path / "chain.jsonl", honest_chain())
    assert main([str(path), "--json"]) == 0
    verdict = json.loads(capsys.readouterr().out)
    assert verdict["consistent"] is True and verdict["witnessed"] is False
    assert verdict["records"] == 4 and len(verdict["chain_head"]) == 64


def test_publish_writes_ledger_entry(tmp_path):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts import publish_execution_chain_head as pub

    log = tmp_path / "log.jsonl"
    write_jsonl(log, honest_chain(2))
    ledger = tmp_path / "ledger.jsonl"
    entry = pub.publish(log, ledger, "audit-lane")
    assert entry["schema"] == "mumei-demo.chain-head-publication/v1"
    assert entry["records"] == 2
    assert entry["lane"] == "audit-lane"
    lines = ledger.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1 and json.loads(lines[0])["chain_head"] == entry["chain_head"]
    # append-only: a second publication adds a line, never rewrites
    entry2 = pub.publish(log, ledger)
    assert len(ledger.read_text(encoding="utf-8").strip().splitlines()) == 2
    assert "lane" not in entry2


def test_publish_refuses_inconsistent_chain(tmp_path):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts import publish_execution_chain_head as pub

    log = tmp_path / "log.jsonl"
    bad_records = honest_chain(1)
    bad_records[0]["verdict_digest"] = "0" * 64
    write_jsonl(log, bad_records)
    with pytest.raises(SystemExit, match="refusing to publish"):
        pub.publish(log, tmp_path / "ledger.jsonl")
