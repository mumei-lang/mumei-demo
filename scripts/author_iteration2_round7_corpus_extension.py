"""Round-7 corpus extension authoring machinery — run6/run7 surface variants
for confirmatory/auxiliary defects only (power-first extension, option C1).

Outcome-independent machinery, same discipline as round-6: authoring transforms
are syntactic surface restructuring only, machine-verified for canonical
conjunct-set equality against the base run. Outcomes copy verbatim — the
authored case is the same logical case by verified construction.

Authoring method (verbatim, pre-registered in #713):
- scope: the six confirmatory/auxiliary defects only — GO03-D06, RS01-D04,
  SOL03-D08 (confirmatory); PY03-D03, SOL01-D07, TS03-D04 (auxiliary)
- base: run 1 bytes per defect
- run6: top-level conjuncts of requires and ensures in reversed order, each
  conjunct single-parenthesized with inner whitespace `( c )` — the inner
  whitespace guarantees byte-distinctness even for single-conjunct specimens
  where reordering alone is byte-inert
- run7: top-level conjuncts in original order, each conjunct
  double-parenthesized with inner whitespace `(( c ))`
- distinctness: every authored case must differ byte-wise from every existing
  run of the same defect in both requires and ensures, or authoring fails closed
- verification: canonical conjunct-set equality — identical between base and
  authored variant, or authoring fails closed
- every other field copied verbatim from the base run; run field updated
"""

import hashlib
import json
import sys

try:
    from author_iteration2_round6_corpus_extension import (
        split_top_level_conjuncts,
        verify_logical_equivalence,
    )
except ImportError:  # package-style import (tests import scripts.*)
    from scripts.author_iteration2_round6_corpus_extension import (
        split_top_level_conjuncts,
        verify_logical_equivalence,
    )

EXTENSION_DEFECTS = [
    "GO03-D06", "RS01-D04", "SOL03-D08",  # confirmatory
    "PY03-D03", "SOL01-D07", "TS03-D04",  # auxiliary
]
BASE_RUN = {d: 1 for d in EXTENSION_DEFECTS}

OUTCOME_FIELDS = ("buggy_outcome", "fixed_outcome", "vacuity_control_outcome", "vacuity_flag")


def author_run6(text):
    # reversed conjunct order, single-parenthesized with inner whitespace —
    # distinct from run4's tight single parenthesization by spacing even for
    # single-conjunct specimens where reversal alone is byte-inert
    conjuncts = split_top_level_conjuncts(text)
    return " && ".join(f"( {c} )" for c in reversed(conjuncts))


def author_run7(text):
    # original conjunct order, double-parenthesized with inner whitespace —
    # distinct from run5's reversed tight double parenthesization by both
    # ordering and spacing
    conjuncts = split_top_level_conjuncts(text)
    return " && ".join(f"(( {c} ))" for c in conjuncts)


def author_case(base_case, run):
    authored = json.loads(json.dumps(base_case))
    authored["run"] = run
    for field in ("requires", "ensures"):
        base_text = base_case[field]
        variant = author_run6(base_text) if run == 6 else author_run7(base_text)
        verify_logical_equivalence(base_text, variant)
        if variant.strip() == base_text.strip():
            raise ValueError(
                f"{base_case['id']} run{run}: authored variant byte-identical to base — not a new surface form, refused fail-closed"
            )
        authored[field] = variant
    for field in OUTCOME_FIELDS:
        if field not in base_case:
            raise ValueError(f"{base_case['id']}: missing outcome field {field} — refused fail-closed")
    return authored


def author_extension(benchmark_cases):
    authored = []
    report_rows = []
    for defect in EXTENSION_DEFECTS:
        base_run = BASE_RUN[defect]
        base = [c for c in benchmark_cases if c["id"] == defect and c["run"] == base_run]
        if len(base) != 1:
            raise ValueError(f"{defect}: base run{base_run} not exactly once present — refused fail-closed")
        base = base[0]
        for run in (6, 7):
            case = author_case(base, run)
            siblings = [c for c in benchmark_cases if c["id"] == defect]
            for sib in siblings:
                if sib["run"] in (6, 7):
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
        "schema": "mumei-demo.iteration2-round7-corpus-authoring/v0",
        "method": "surface-only conjunct restructuring — run6 reversed conjunct order bare, run7 original order single-parenthesized; canonical conjunct-set equality verified fail-closed; byte-distinctness from every existing run verified fail-closed; outcomes copied verbatim from the base run as the same logical case by verified construction; scope confirmatory/auxiliary defects only per pre-registration #713 power-first extension C1",
        "authored_count": len(authored),
        "rows": report_rows,
    }


def build_parser():
    import argparse

    parser = argparse.ArgumentParser(description="round-7 corpus extension authoring — run6/run7 surface variants for confirmatory/auxiliary defects, fail-closed")
    parser.add_argument("benchmark", help="vendored benchmark json (round-6, 258 cases)")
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
