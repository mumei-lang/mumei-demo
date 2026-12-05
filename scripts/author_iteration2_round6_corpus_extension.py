"""Round-6 corpus extension authoring machinery — run4/run5 surface variants.

Outcome-independent machinery: authoring transforms are syntactic surface
restructuring only (top-level conjunct reordering and parenthesization),
machine-verified for canonical conjunct-set equality against the base run.
Never derives, alters, or even reads outcome data beyond verbatim copying
from the base run — outcomes carry over because the authored case is the
same logical case by construction, verified fail-closed.

Authoring method (verbatim, pre-registered):
- base: run 1 bytes per defect (TS01-D07: run 3 — its only corpus row)
- run4: top-level conjuncts of requires and ensures in reversed order, each
  conjunct single-parenthesized
- run5: top-level conjuncts in reversed order, each conjunct double-parenthesized
- distinctness: every authored case must differ byte-wise from every existing
  run of the same defect in both requires and ensures, or authoring fails closed
- verification: canonical conjunct-set equality — depth-aware top-level &&
  split, all parentheses and whitespace stripped, conjuncts sorted — must be
  identical between base and authored variant, or authoring fails closed
- every other field copied verbatim from the base run; run field updated
"""

import hashlib
import json
import sys

CORPUS_DEFECTS = [
    "GO03-D06", "PY01-D10", "PY03-D03", "RS01-D04", "RS03-D02",
    "SOL01-D07", "SOL03-D08", "TS01-D07", "TS03-D04", "TS03-D09",
    "PY05-D01", "PY06-D01", "PY07-D01", "PY08-D01", "TS04-D01",
]
# TS01-D07 has only run 3 in the corpus — base selection is per-defect explicit
BASE_RUN = {d: 1 for d in CORPUS_DEFECTS}
BASE_RUN["TS01-D07"] = 3

OUTCOME_FIELDS = ("buggy_outcome", "fixed_outcome", "vacuity_control_outcome", "vacuity_flag")


def split_top_level_conjuncts(text):
    """Depth-aware split on top-level && — conjuncts inside parentheses are never split."""
    parts, depth, current = [], 0, []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth < 0:
                raise ValueError("unbalanced parentheses — authoring refused fail-closed")
        if depth == 0 and text[i:i + 2] == "&&":
            parts.append("".join(current))
            current = []
            i += 2
            continue
        current.append(ch)
        i += 1
    if depth != 0:
        raise ValueError("unbalanced parentheses — authoring refused fail-closed")
    parts.append("".join(current))
    return [p.strip() for p in parts]


def _strip_parens_ws(text):
    return text.replace("(", "").replace(")", "").replace(" ", "").replace("\t", "")


def canonical_conjunct_set(text):
    return sorted(_strip_parens_ws(p) for p in split_top_level_conjuncts(text))


def verify_logical_equivalence(base_text, variant_text):
    """Fail-closed canonical conjunct-set equality — the only admitted verification."""
    if canonical_conjunct_set(base_text) != canonical_conjunct_set(variant_text):
        raise ValueError(
            "canonical conjunct-set mismatch — semantic preservation unproven, authoring refused fail-closed"
        )


def author_run4(text):
    conjuncts = split_top_level_conjuncts(text)
    return " && ".join(f"({c})" for c in reversed(conjuncts))


def author_run5(text):
    conjuncts = split_top_level_conjuncts(text)
    return " && ".join(f"(({c}))" for c in reversed(conjuncts))


def author_case(base_case, run):
    """Produce one authored case from a base case. Fail-closed on any deviation."""
    authored = json.loads(json.dumps(base_case))  # deep copy via canonical json
    authored["run"] = run
    for field in ("requires", "ensures"):
        base_text = base_case[field]
        variant = author_run4(base_text) if run == 4 else author_run5(base_text)
        verify_logical_equivalence(base_text, variant)
        if variant.strip() == base_text.strip():
            raise ValueError(
                f"{base_case['id']} run{run}: authored variant byte-identical to base — not a new surface form, refused fail-closed"
            )
        authored[field] = variant
    # outcomes copy verbatim — same logical case by verified construction
    for field in OUTCOME_FIELDS:
        if field not in base_case:
            raise ValueError(f"{base_case['id']}: missing outcome field {field} — refused fail-closed")
    return authored


def author_extension(benchmark_cases):
    """Author run4/run5 for every corpus defect. Returns (authored_cases, report)."""
    authored = []
    report_rows = []
    for defect in CORPUS_DEFECTS:
        base_run = BASE_RUN[defect]
        base = [c for c in benchmark_cases if c["id"] == defect and c["run"] == base_run]
        if len(base) != 1:
            raise ValueError(f"{defect}: base run{base_run} not exactly once present — refused fail-closed")
        base = base[0]
        for run in (4, 5):
            case = author_case(base, run)
            siblings = [c for c in benchmark_cases if c["id"] == defect]
            for sib in siblings:
                if sib["run"] in (4, 5):
                    continue
                for field in ("requires", "ensures"):
                    if sib[field] == case[field]:
                        raise ValueError(
                            f"{defect} run{run}: authored {field} byte-identical to existing run{sib['run']} — not a new surface form, refused fail-closed"
                        )
            authored.append(case)
            report_rows.append({
                "id": defect,
                "run": run,
                "base_run": base_run,
                "requires_sha256": hashlib.sha256(case["requires"].encode()).hexdigest(),
                "ensures_sha256": hashlib.sha256(case["ensures"].encode()).hexdigest(),
                "verification": "canonical-conjunct-set-equality",
            })
    return authored, {
        "schema": "mumei-demo.iteration2-round6-corpus-authoring/v0",
        "method": "surface-only conjunct restructuring — run4 reversed conjunct order with single parenthesization, run5 reversed conjunct order with double parenthesization; canonical conjunct-set equality verified fail-closed; byte-distinctness from every existing run verified fail-closed; outcomes copied verbatim from the base run as the same logical case by verified construction",
        "authored_count": len(authored),
        "rows": report_rows,
    }


def build_parser():
    import argparse

    parser = argparse.ArgumentParser(description="round-6 corpus extension authoring — run4/run5 surface variants, fail-closed")
    parser.add_argument("benchmark", help="vendored benchmark json (228 cases)")
    parser.add_argument("--output", required=True, help="extended benchmark json output path")
    parser.add_argument("--report", required=True, help="authoring report json output path")
    return parser


def main():  # pragma: no cover - exercised via tests
    args = build_parser().parse_args()
    with open(args.benchmark) as f:
        benchmark = json.load(f)
    cases = benchmark["cases"]
    authored, report = author_extension(cases)
    extended = dict(benchmark)
    extended["cases"] = cases + authored
    with open(args.output, "w") as f:
        json.dump(extended, f, indent=1, ensure_ascii=False)
        f.write("\n")
    with open(args.report, "w") as f:
        json.dump(report, f, indent=1)
        f.write("\n")
    print(f"authored {len(authored)} cases — total {len(extended['cases'])}")


if __name__ == "__main__":  # pragma: no cover
    main()
