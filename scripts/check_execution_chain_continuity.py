#!/usr/bin/env python3
"""Continuity check for a continuously operating verification lane.

Witnessing-lite in practice: the lane republishes its execution-chain head
into a consumer-controlled ledger (a git-tracked jsonl file).  This script
verifies the chain itself, then checks continuity against the ledger:

- the newest published head for the lane must appear in the presented chain
  (the presented chain is a descendant continuation), or equal the presented
  head exactly (no new verifications since publication);
- anything else means the lane's history was rolled back or regenerated —
  exactly the wholesale-regeneration class a witnessless chain cannot catch
  on its own.

Usage: check_execution_chain_continuity.py <execution-log.jsonl> <ledger.jsonl> [--lane NAME] [--json]
Exit 0 when the chain is consistent and continuous, 1 otherwise.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import check_execution_chain  # noqa: E402

LEDGER_SCHEMA = "mumei-demo.chain-head-publication/v1"


def load_ledger(ledger_path: Path, lane: str | None) -> list[dict]:
    if not ledger_path.is_file():
        return []
    entries = []
    for line in ledger_path.read_text(encoding="utf-8").strip().splitlines():
        entry = json.loads(line)
        if entry.get("schema") != LEDGER_SCHEMA:
            continue
        if lane is None or entry.get("lane") == lane:
            entries.append(entry)
    return entries


def check_continuity(chain_records: list[dict], ledger_entries: list[dict]) -> tuple[list[str], dict]:
    head, problems = check_execution_chain.verify_chain(chain_records)
    report = {"records": len(chain_records), "chain_head": head, "ledger_entries": len(ledger_entries)}
    if problems:
        return problems, report
    if not ledger_entries:
        report["continuity"] = "genesis-publication"
        return [], report
    published = ledger_entries[-1]
    published_head = published.get("chain_head")
    digests = {r.get("chain_digest") for r in chain_records}
    report["published_head"] = published_head
    if published_head == head:
        report["continuity"] = "unchanged"
        return [], report
    if published_head in digests:
        report["continuity"] = "extended"
        return [], report
    return [
        "chain is not a continuation of the published head: history rolled back or regenerated "
        f"(published {published_head}, presented head {head})"
    ], report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("ledger", type=Path)
    parser.add_argument("--lane", default=None)
    parser.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv or sys.argv[1:])
    records, load_problems = check_execution_chain.load_chain(args.log)
    problems, report = check_continuity(records, load_ledger(args.ledger, args.lane))
    problems = load_problems + problems
    if args.json:
        print(json.dumps({**report, "problems": problems}, indent=1))
    elif problems:
        print("chain continuity failure: " + "; ".join(problems[:3]))
    else:
        print(f"chain continuous ({report['continuity']}): {report['records']} records, head {report['chain_head'][:16]}…")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
