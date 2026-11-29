#!/usr/bin/env python3
"""Measure Phase A execution-chain tamper detection and verification cost on a real log.

Generates a real chain by running `mumei verify` repeatedly in a scratch
workspace, then applies each synthetic tamper class and records whether the
consumer checker (`check_execution_chain.verify_chain`) detects it.  Output is
a JSON object written to stdout; the analysis doc records the committed
measurement.
"""
from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_execution_chain as cc  # noqa: E402

PROBE = """atom inc(x: i64) -> i64
    requires: x >= 0;
    ensures: result > x;
    body: { x + 1 }
"""


def detected(records: list[dict]) -> bool:
    try:
        head, problems = cc.verify_chain(records)
        return head is None or len(problems) > 0
    except Exception:
        return True


def build_real_chain(mumei_bin: str, workspace: Path, runs: int) -> list[dict]:
    (workspace / "w.mm").write_text(PROBE, encoding="utf-8")
    for _ in range(runs):
        subprocess.run([mumei_bin, "verify", "w.mm", "--json"], cwd=workspace, capture_output=True)
    log = workspace / ".mumei" / "execution-log.jsonl"
    return [json.loads(line) for line in log.read_text(encoding="utf-8").strip().splitlines()]


def measure(mumei_bin: str, runs: int = 50) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        entries = build_real_chain(mumei_bin, Path(tmp), runs)
    tampers: dict[str, bool] = {}
    tampers["remove-middle"] = detected(copy.deepcopy(entries[: len(entries) // 2] + entries[len(entries) // 2 + 1:]))
    tampers["remove-first"] = detected(copy.deepcopy(entries[1:]))
    tampers["insert-duplicate"] = detected(copy.deepcopy(entries[:2] + [entries[1]] + entries[2:]))
    reordered = copy.deepcopy(entries)
    reordered[1], reordered[2] = reordered[2], reordered[1]
    tampers["reorder-adjacent"] = detected(reordered)
    for field in ("verdict_digest", "input_digest", "prev_chain_digest"):
        tampered = copy.deepcopy(entries)
        value = tampered[2][field]
        tampered[2][field] = ("0" if value[0] != "0" else "1") + value[1:]
        tampers[f"tamper-{field}"] = detected(tampered)
    tampers["truncate-tail"] = detected(copy.deepcopy(entries[:-1]))
    tampers["rollback-prefix"] = detected(copy.deepcopy(entries[: len(entries) // 2]))
    # With the creation-time head pin (zero-cost control), the same two
    # classes become detectable: detection here means the presented head or
    # length no longer matches the pinned one.
    pinned_head = cc.verify_chain(copy.deepcopy(entries))[0]
    pinned_records = len(entries)
    for label, recs in (("truncate-tail-pinned", entries[:-1]),
                        ("rollback-prefix-pinned", entries[: len(entries) // 2])):
        head, problems = cc.verify_chain(copy.deepcopy(recs))
        tampers[label] = bool(problems) or head != pinned_head or len(recs) != pinned_records
    timings = []
    for _ in range(3):
        start = time.time()
        cc.verify_chain(entries)
        timings.append(round((time.time() - start) * 1000, 2))
    return {
        "entries": len(entries),
        "bytes_per_entry": len(json.dumps(entries, separators=(",", ":"))) // len(entries),
        "tamper_detection": tampers,
        "consumer_check_ms": timings,
    }


def main() -> int:
    mumei_bin = os.environ.get("MUMEI_BIN")
    if not mumei_bin:
        print("MUMEI_BIN required", file=sys.stderr)
        return 2
    print(json.dumps(measure(mumei_bin), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
