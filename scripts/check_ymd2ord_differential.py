"""Recheck the finite W7-1 Python fixed/buggy controls."""

import argparse
import json
import sys
from hashlib import sha256
from math import isfinite
from pathlib import Path

FIXTURE = Path(__file__).resolve().parents[1] / "scenarios" / "real_migration_ymd2ord" / "w7_1_differential_cases.json"
FIXTURE_SHA256 = "1789de3e1dcc3739609ca770aca4aef374c274e4962458d49491884ef1c3ab77"


def _unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate JSON key")
        obj[key] = value
    return obj


def _reject_constant(_value):
    raise ValueError("non-finite JSON number")


def _finite_float(token):
    value = float(token)
    if not isfinite(value):
        _reject_constant(token)
    return value


def _load_fixture():
    source = FIXTURE.read_bytes()
    if sha256(source).hexdigest() != FIXTURE_SHA256:
        raise ValueError("case fixture digest mismatch")
    return json.loads(source, object_pairs_hook=_unique_object, parse_constant=_reject_constant, parse_float=_finite_float)


def _recheck(fixture):
    from agent.ymd2ord_replay import CaseResult, replay_ymd2ord

    cases = fixture["cases"]
    report = replay_ymd2ord(tuple(row["input"]) for row in cases)
    if {"fixed": report.fixed_sha256, "buggy": report.buggy_sha256} != fixture["sources"]:
        raise ValueError("control source digests do not match the Demo pins")
    expected = tuple(
        CaseResult(
            status=row["status"],
            normalized=None if row["status"] == "unsupported" else tuple(map(int, row["input"])),
            fixed=row.get("fixed"),
            buggy=row.get("buggy"),
            reason=row.get("reason"),
        )
        for row in cases
    )
    for index, (actual, reference) in enumerate(zip(report.cases, expected, strict=True), start=1):
        if actual != reference:
            raise ValueError(f"case {index}: replay differs from the pinned expectation")
    for row, actual in zip(cases, report.cases, strict=True):
        outcome = actual.reason if actual.status == "unsupported" else f"fixed={actual.fixed}, buggy={actual.buggy}"
        print(f"{json.dumps(row['input'])}: {actual.status} ({outcome})")
    counts = {status: sum(case.status == status for case in expected) for status in ("match", "difference", "unsupported")}
    print(f"Finite replay: {counts['match']} matches, {counts['difference']} differences, {counts['unsupported']} unsupported.")
    print("Not whole-function equivalence, human approval, or production acceptance.")


def build_parser():
    return argparse.ArgumentParser(description=__doc__)


def main(argv=None):
    build_parser().parse_args(argv)
    try:
        _recheck(_load_fixture())
    except ImportError:
        print("W7-1 recheck requires mumei-agent with agent.ymd2ord_replay on PYTHONPATH.", file=sys.stderr)
        return 1
    except OSError:
        print("W7-1 recheck failed: case fixture unavailable.", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"W7-1 recheck failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
