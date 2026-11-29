#!/usr/bin/env python3
"""Verify a mumei execution chain log against the Phase A specification.

The execution chain is the append-only log proposed in mumei-lang/mumei#1556
(Phase A): every verify/build execution appends one JSON line

    {"prev_chain_digest", "input_digest", "verdict_digest",
     "verifier_build", "declared_at"}

where ``prev_chain_digest`` binds the record to its predecessor, so the chain
digest of the whole log is a fold over every record in order.  Recomputing the
fold detects single-record tampering, removal, insertion, rollback and
reordering without trusting the producer's timestamps.

This script implements the *consumer side* of that check.  It is upstream
independent: the fold and the validations are fully determined by the spec,
so the checker is final even though mumei core does not emit the log yet.
When the upstream implementation lands, the only replaceable part is how the
log file is located/extracted from a distribution, not how it is checked.

Honest limit, by design: the chain is witnessless.  A producer can fabricate
an entire consistent history from scratch.  The check detects partial or
accidental tampering of an honestly-begun chain, never wholesale forgery;
only external witnessing (Phase C) closes that.  Consumers must read a PASS
as "this history is internally consistent", not "this history happened".
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

REQUIRED_KEYS = {"prev_chain_digest", "input_digest", "verdict_digest", "verifier_build", "declared_at"}
GENESIS = "0" * 64


def _valid_digest(value: object) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def record_digest(record: dict) -> str:
    """Canonical digest of one chain record (spec: sha256 of canonical JSON, sorted keys, no whitespace)."""
    canonical = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def chain_step(prev_chain_digest: str, record: dict) -> str:
    """One fold step: sha256(prev_chain_digest || record_digest)."""
    return hashlib.sha256(bytes.fromhex(prev_chain_digest) + bytes.fromhex(record_digest(record))).hexdigest()


def verify_chain(records: list[dict]) -> tuple[str | None, list[str]]:
    """Recompute the fold.  Returns (chain_digest or None, problems)."""
    problems: list[str] = []
    prev = GENESIS
    for index, record in enumerate(records):
        label = f"record {index}"
        keys = set(record)
        if keys != REQUIRED_KEYS:
            problems.append(f"{label}: keys must be exactly {sorted(REQUIRED_KEYS)}, got {sorted(keys)}")
            continue
        if record["prev_chain_digest"] != prev:
            problems.append(f"{label}: prev_chain_digest does not match the running chain (removal, insertion or reordering)")
        for field in ("prev_chain_digest", "input_digest", "verdict_digest"):
            if not _valid_digest(record[field]):
                problems.append(f"{label}: {field} is not a lowercase sha256 hex digest")
        if not isinstance(record["verifier_build"], str) or not record["verifier_build"]:
            problems.append(f"{label}: verifier_build must be a non-empty string")
        if not isinstance(record["declared_at"], str) or not record["declared_at"]:
            problems.append(f"{label}: declared_at must be a non-empty string (declared, not witnessed)")
        # Fold regardless of field-level problems (as long as the digests parse),
        # so one malformed record does not mask later linkage problems.
        if _valid_digest(record["prev_chain_digest"]) and _valid_digest(record["input_digest"]):
            prev = chain_step(prev, record)
    if not records:
        problems.append("the chain is empty")
        return None, problems
    return (prev if not problems else None), problems


def load_chain(path: Path) -> tuple[list[dict], list[str]]:
    records, problems = [], []
    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            problems.append(f"line {lineno}: not valid JSON")
            continue
        if not isinstance(record, dict):
            problems.append(f"line {lineno}: each line must be a JSON object")
            continue
        records.append(record)
    return records, problems


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("chain", type=Path, help="execution chain log (JSONL)")
    parser.add_argument("--expect-digest", help="chain digest the distribution claims; verified against the fold")
    parser.add_argument("--json", action="store_true", help="machine-readable verdict")
    return parser


def main(argv: list[str]) -> int:
    args = build_parser().parse_args(argv)

    if not args.chain.is_file():
        print(f"error: {args.chain} not found", file=sys.stderr)
        return 2
    records, problems = load_chain(args.chain)
    digest, fold_problems = verify_chain(records)
    problems.extend(fold_problems)
    if digest and args.expect_digest and digest != args.expect_digest:
        problems.append(f"chain digest {digest} does not match the claimed {args.expect_digest}")

    verdict = {"chain_digest": digest, "records": len(records), "consistent": not problems, "problems": problems,
               "witnessed": False,
               "reading": "internally consistent history; ordering only, not witnessed time, not forgery-proof"}
    if args.json:
        print(json.dumps(verdict, indent=2))
    elif problems:
        for problem in problems:
            print(f"error: {problem}", file=sys.stderr)
    else:
        print(f"chain consistent: {len(records)} record(s), digest {digest} (witnessless — ordering only)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
