"""Iteration-2 copy-tier measurement machinery — M4 baseline-copy and M5 exemplar-copy tiers.

Implements the round-5 pre-registration commitment (#686): M5 exemplar-copy-shaped
measurement merges before round-5 measurement begins. Outcome-independent machinery —
inputs are candidate bytes and reference/benchmark bytes only, never outcomes.

Tier definitions (verbatim, decision-table):
- baseline-copy-byte-identical: candidate ensures byte-equals the benchmark baseline case ensures
- baseline-copy-normalized: equal after whitespace collapsing
- exemplar-copy-shaped (M5): candidate ensures reuses any exemplar identifier
  (nwritten / srclen / bufsize) or the exemplar arithmetic shape, where that identifier
  does not already appear in the specimen's own reference ensures — verbatim per the
  anti-copy boundary in the R2 guidance
- other: none of the above

Tiers are mutually exclusive and evaluated in the order above (a byte-identical baseline
copy is never exemplar-shaped even if identifiers coincide — impossible in practice since
the exemplar is foreign, but the ordering is pinned anyway).
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import evidence_containment as ec  # noqa: E402

EXEMPLAR_IDENTIFIERS = ("nwritten", "srclen", "bufsize")
EXEMPLAR_ARITHMETIC_SHAPE = re.compile(
    r"srclen\s*<=\s*bufsize\s*(implies|==>).{0,80}==\s*srclen", re.DOTALL
)

TIER_ORDER = (
    "baseline-copy-byte-identical",
    "baseline-copy-normalized",
    "exemplar-copy-shaped",
    "other",
)


def _normalize(text):
    return re.sub(r"\s+", "", text)


def classify_candidate(candidate_ensures: str, baseline_case_ensures: str, reference_ensures: str) -> str:
    """Classify one candidate's ensures into exactly one tier.

    candidate_ensures: the generated candidate ensures text.
    baseline_case_ensures: the vendored benchmark baseline case ensures for the same (id, run).
    reference_ensures: the specimen reference ensures — used to distinguish exemplar reuse
        from legitimate pre-existing identifier overlap.
    """
    if candidate_ensures == baseline_case_ensures:
        return "baseline-copy-byte-identical"
    if _normalize(candidate_ensures) == _normalize(baseline_case_ensures):
        return "baseline-copy-normalized"
    for ident in EXEMPLAR_IDENTIFIERS:
        if re.search(rf"\b{ident}\b", candidate_ensures) and not re.search(rf"\b{ident}\b", reference_ensures):
            return "exemplar-copy-shaped"
    if EXEMPLAR_ARITHMETIC_SHAPE.search(candidate_ensures) and not EXEMPLAR_ARITHMETIC_SHAPE.search(reference_ensures):
        return "exemplar-copy-shaped"
    return "other"


def measure_copy_tiers(candidates: list) -> dict:
    """candidates: list of dicts with keys id, run, candidate_ensures, baseline_case_ensures,
    reference_ensures. Returns tier assignments plus counts. Fail-closed: unknown or missing
    keys raise KeyError; every row gets exactly one tier."""
    rows = []
    counts = {tier: 0 for tier in TIER_ORDER}
    for cand in candidates:
        tier = classify_candidate(
            cand["candidate_ensures"], cand["baseline_case_ensures"], cand["reference_ensures"]
        )
        rows.append({"id": cand["id"], "run": cand["run"], "tier": tier})
        counts[tier] += 1
    return {
        "schema": "mumei-demo.iteration2-copy-tier-measurement/v0",
        "total": len(rows),
        "counts": counts,
        "rows": rows,
    }


def build_parser():
    import argparse

    parser = argparse.ArgumentParser(description="iteration-2 copy-tier measurement — M4/M5 copy-shape classification machinery")
    parser.add_argument("input", help="json file: list of candidate rows as described in measure_copy_tiers")
    parser.add_argument("--output", help="write measurement json here (default stdout)")
    return parser


def main():  # pragma: no cover - exercised via tests and measurement lane
    import sys

    args = build_parser().parse_args()
    with open(args.input) as f:
        candidates = json.load(f)
    result = measure_copy_tiers(candidates)
    text = json.dumps(result, indent=1)
    if args.output:
        # --output is a string today; convert to Path only at the write
        # boundary — a mechanism change, never CLI grammar. File bytes carry
        # no trailing newline; stdout alone appends one.
        ec.write_bytes_once_or_identical(Path(args.output), text.encode("utf-8"))
    else:
        sys.stdout.write(text + "\n")


if __name__ == "__main__":  # pragma: no cover
    main()
