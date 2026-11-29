"""Tests for scripts/check_execution_chain_continuity.py — synthetic chains and ledgers."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.check_execution_chain import GENESIS, SCHEMA, entry_digest  # noqa: E402
from scripts.check_execution_chain_continuity import check_continuity  # noqa: E402

import hashlib  # noqa: E402


def make_chain(length: int, start_index: int = 0, prev: str = GENESIS) -> tuple[list[dict], str]:
    records = []
    for index in range(start_index, start_index + length):
        record = {
            "schema": SCHEMA,
            "prev_chain_digest": prev,
            "input_digest": hashlib.sha256(f"in-{index}".encode()).hexdigest(),
            "verdict_digest": hashlib.sha256(f"v-{index}".encode()).hexdigest(),
            "verifier_build": "test",
            "declared_at": f"2026-11-30T00:00:{index:02d}Z",
        }
        record["chain_digest"] = entry_digest(record)
        records.append(record)
        prev = record["chain_digest"]
    return records, prev


def ledger_entry(head: str, records: int, lane: str | None = None) -> dict:
    entry = {"schema": "mumei-demo.chain-head-publication/v1", "chain_head": head,
             "records": records, "published_at": "2026-11-30T01:00:00Z"}
    if lane:
        entry["lane"] = lane
    return entry


def test_genesis_publication_without_ledger_entries():
    chain, _ = make_chain(3)
    problems, report = check_continuity(chain, [])
    assert problems == []
    assert report["continuity"] == "genesis-publication"


def test_unchanged_head_is_continuous():
    chain, head = make_chain(3)
    problems, report = check_continuity(chain, [ledger_entry(head, 3)])
    assert problems == []
    assert report["continuity"] == "unchanged"


def test_extended_chain_is_continuous():
    base, base_head = make_chain(2)
    # continue the chain: 2 more entries on top of base head
    extension, new_head = make_chain(2, start_index=2, prev=base_head)
    full = base + extension
    problems, report = check_continuity(full, [ledger_entry(base_head, 2)])
    assert problems == []
    assert report["continuity"] == "extended"


def test_regenerated_history_is_rejected():
    base, base_head = make_chain(2)
    # attacker fabricates a same-length chain with different content
    forged, _ = make_chain(2)
    forged[0]["input_digest"] = hashlib.sha256(b"different").hexdigest()
    forged[0]["chain_digest"] = entry_digest(forged[0])
    forged[1]["prev_chain_digest"] = forged[0]["chain_digest"]
    forged[1]["chain_digest"] = entry_digest(forged[1])
    problems, report = check_continuity(forged, [ledger_entry(base_head, 2)])
    assert problems and "rolled back or regenerated" in problems[0]


def test_inconsistent_chain_is_rejected_before_continuity():
    chain, _ = make_chain(2)
    chain[1]["prev_chain_digest"] = "0" * 64
    problems, report = check_continuity(chain, [])
    assert problems
    assert "continuity" not in report


def test_ledger_lane_filtering(tmp_path):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts.check_execution_chain_continuity import load_ledger
    ledger = tmp_path / "ledger.jsonl"
    entries = [ledger_entry("a" * 64, 1, "lane-x"), ledger_entry("b" * 64, 2, "lane-y")]
    ledger.write_text("".join(json.dumps(e) + "\n" for e in entries), encoding="utf-8")
    assert len(load_ledger(ledger, None)) == 2
    assert len(load_ledger(ledger, "lane-x")) == 1
    assert load_ledger(ledger, "missing") == []
    assert load_ledger(tmp_path / "absent.jsonl", None) == []
