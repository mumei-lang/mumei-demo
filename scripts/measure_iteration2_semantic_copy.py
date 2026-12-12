"""Iteration-2 semantic-copy tier measurement machinery — round-6 pre-registration prerequisite.

Outcome-independent machinery — inputs are candidate bytes and baseline bytes only,
never outcomes. Implements the 3-tier semantic copy classification required before
round-6 pre-registration (direct copy prohibition guidance R3).

Tier definitions (verbatim, decision-table, mutually exclusive, evaluated in order):
- byte-identical: candidate ensures byte-equals the baseline case ensures
- whitespace-normalized: equal after whitespace collapsing, but not byte-identical
- alpha-renamed-semantic-copy: equal after canonical alpha-renaming of identifiers,
  but not matched by the two tiers above — the candidate is a copy of the baseline
  up to consistent renaming of identifiers (the copy evasion shape)
- other: none of the above

Alpha-renaming canonicalization: every identifier token (excluding language keywords
and numeric literals) is replaced by a canonical name v0, v1, ... in order of first
occurrence, scanning left to right. Two texts whose canonical forms are byte-equal
differ only by consistent identifier renaming — that is the definition of semantic
copy this machinery measures. Numeric literals and language keywords are never
canonicalized: `0` versus `1` is a semantic difference, never a rename.
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import evidence_containment as ec  # noqa: E402

TIER_ORDER = (
    "byte-identical",
    "whitespace-normalized",
    "alpha-renamed-semantic-copy",
    "other",
)

KEYWORDS = frozenset({
    "and", "or", "not", "implies", "true", "false", "forall", "exists",
    "if", "then", "else", "let", "in",
})

TOKEN_PATTERN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|\d+|[^A-Za-z0-9_\s]+|\s+")


def _collapse_whitespace(text: str) -> str:
    return re.sub(r"\s+", "", text)


def alpha_canonicalize(text: str) -> str:
    """Canonicalize identifiers by order of first occurrence. Keywords and numeric
    literals pass through unchanged; whitespace is collapsed."""
    mapping = {}
    out = []
    for token in TOKEN_PATTERN.findall(text):
        if token.isspace():
            continue
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", token) and token not in KEYWORDS:
            if token not in mapping:
                mapping[token] = f"v{len(mapping)}"
            out.append(mapping[token])
        else:
            out.append(token)
    return "".join(out)


def classify_semantic_copy(candidate_ensures: str, baseline_case_ensures: str) -> str:
    """Classify one candidate's ensures into exactly one semantic-copy tier."""
    if candidate_ensures == baseline_case_ensures:
        return "byte-identical"
    if _collapse_whitespace(candidate_ensures) == _collapse_whitespace(baseline_case_ensures):
        return "whitespace-normalized"
    if alpha_canonicalize(candidate_ensures) == alpha_canonicalize(baseline_case_ensures):
        return "alpha-renamed-semantic-copy"
    return "other"


def measure_semantic_copy(candidates: list) -> dict:
    """candidates: list of dicts with keys id, run, candidate_ensures, baseline_case_ensures.
    Returns tier assignments plus counts. Fail-closed: missing keys raise KeyError;
    every row gets exactly one tier."""
    rows = []
    counts = {tier: 0 for tier in TIER_ORDER}
    for cand in candidates:
        tier = classify_semantic_copy(cand["candidate_ensures"], cand["baseline_case_ensures"])
        rows.append({"id": cand["id"], "run": cand["run"], "tier": tier})
        counts[tier] += 1
    return {
        "schema": "mumei-demo.iteration2-semantic-copy-measurement/v0",
        "total": len(rows),
        "counts": counts,
        "rows": rows,
    }


def build_parser():
    import argparse

    parser = argparse.ArgumentParser(
        description="iteration-2 semantic-copy tier measurement — alpha-renaming-robust copy detection machinery"
    )
    parser.add_argument("input", help="json file: list of candidate rows as described in measure_semantic_copy")
    parser.add_argument("--output", help="write measurement json here (default stdout)")
    return parser


def main():  # pragma: no cover - exercised via tests and measurement lane
    import sys

    args = build_parser().parse_args()
    with open(args.input) as f:
        candidates = json.load(f)
    result = measure_semantic_copy(candidates)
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
