#!/usr/bin/env python3
"""Witnessing-lite skeleton: publish an execution-chain head to consumer-controlled append-only storage.

Phase B/C external anchoring is deferred — the measured marginal value over
Phase-A-plus-pinning is exactly the wholesale-regeneration threat.  This
skeleton is the cheap intermediate: it appends the current chain head, with
the publication timestamp and an optional lane label, to a jsonl ledger the
consumer controls (a git-tracked file, a CI artifact, or anything append-only
in practice).  No upstream change is required.

The ledger is consumer-controlled, so a producer rewriting history cannot
erase past publications: any later presented head that is not a descendant of
a published head is detectable by re-walking the presented chain — the full
descendant check is the consumer checker's job; this script only publishes.

Usage: publish_execution_chain_head.py <execution-log.jsonl> <ledger.jsonl> [--lane NAME]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import check_execution_chain  # noqa: E402
from scripts.evidence_containment import append_bytes_line  # noqa: E402

LEDGER_SCHEMA = "mumei-demo.chain-head-publication/v1"


def publish(log_path: Path, ledger_path: Path, lane: str | None = None) -> dict:
    records, load_problems = check_execution_chain.load_chain(log_path)
    head, fold_problems = check_execution_chain.verify_chain(records)
    problems = load_problems + fold_problems
    if problems or head is None:
        raise SystemExit(f"refusing to publish an inconsistent chain: {'; '.join(problems[:3])}")
    entry = {
        "schema": LEDGER_SCHEMA,
        "chain_head": head,
        "records": len(records),
        "published_at": dt.datetime.now(dt.UTC).isoformat(),
    }
    if lane is not None:
        entry["lane"] = lane
    line = json.dumps(entry, separators=(",", ":")) + "\n"
    append_bytes_line(ledger_path, line.encode("utf-8"))
    return entry


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("ledger", type=Path)
    parser.add_argument("--lane", default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv or sys.argv[1:])
    entry = publish(args.log, args.ledger, args.lane)
    print(f"published head {entry['chain_head'][:16]}… ({entry['records']} records) to {args.ledger}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
