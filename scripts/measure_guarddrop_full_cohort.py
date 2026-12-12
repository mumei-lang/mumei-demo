"""Full-cohort guard-drop mutation-sensitivity validation (mumei-demo#554).

Pre-registered in docs/analysis/2026-12-04-guarddrop-full-cohort-preregistration.md
(committed before any measurement). ALL 71 benchmark cases, no sampling.
Guard-drop operators (D1/D2) exactly as implemented in the #553 harness —
imported unchanged, never tuned. Survival rows here are RAW observations:
stability re-verification (exactly two additional runs) is applied inline,
and contract-equivalence auditing happens in a separate label-blind script;
the decision-rule join is a third mechanical script. This script never reads
bucket labels into audit decisions — labels pass through only as opaque
digest-pinned metadata for the final mechanical join.

Finite mutation survival is contract-sensitivity evidence only — never
correctness, semantic equivalence, extraction fidelity, business adequacy,
or a CI gate. report-only.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import evidence_containment as ec  # noqa: E402
import measure_defect_directed_mutation as dd  # noqa: E402
import measure_llm_contract_mutation_survival as first_order  # noqa: E402
import run_contract_bench as cb  # noqa: E402

SCHEMA = "mumei-demo.guarddrop-full-cohort-measurement/v0"
GUARDDROP_OPS = {"guard-drop-disjunct", "guard-drop-conjunct"}
STABILITY_REVERIFICATIONS = 2  # pre-registered fixed count


def measure_case(case_bench: dict, outcome_case: dict, mumei_bin: str, timeout: int, workdir_root: Path) -> dict:
    requires = outcome_case.get("contract", {}).get("requires")
    ensures = outcome_case.get("contract", {}).get("ensures")
    case_id = outcome_case.get("id")
    if not requires or not ensures:
        return {"id": case_id, "status": "not_established", "reason": "missing contract source — fails closed"}
    header = cb.contract_header(case_bench, requires, ensures)
    body = cb.split_port(case_bench["ports"]["fixed"], case_bench["atom"])[2]
    mutants = [m for m in dd.defect_directed_mutants(body) if m["op"] in GUARDDROP_OPS]
    if not mutants:
        return {
            "id": case_id,
            "outcome_bucket": first_order.outcome_bucket(outcome_case),
            "status": "coverage_not_derivable",
            "reason": "no guard-drop mutants derivable from body — excluded from both denominators, never a kill or survival",
        }

    def run_one(mutant: dict) -> dict:
        wdir = workdir_root / f"{case_id}-{mutant['op']}-{mutant['at']}"
        wdir.mkdir(parents=True, exist_ok=True)
        mutated = dd.apply_span(body, mutant)
        spec = case_bench["prelude"] + header + mutated
        verdict = dd.verify_text_correct(mumei_bin, spec, timeout, wdir)
        row = {
            "op": mutant["op"],
            "mutant": mutant["description"],
            "at": mutant["at"],
            "end": mutant["end"],
            "replacement": mutant["replacement"],
            "outcome": verdict["outcome"],
            "reason": verdict.get("reason"),
        }
        if verdict["outcome"] == "survived":
            # pre-registered stability protocol: exactly two additional
            # re-verifications; ANY instability reclassifies as inconclusive —
            # never weakness, never equivalence
            reverdicts = []
            for i in range(STABILITY_REVERIFICATIONS):
                rwdir = workdir_root / f"{case_id}-{mutant['op']}-{mutant['at']}-re{i}"
                rwdir.mkdir(parents=True, exist_ok=True)
                reverdicts.append(dd.verify_text_correct(mumei_bin, spec, timeout, rwdir)["outcome"])
            row["stability_reverifications"] = reverdicts
            row["stability"] = "stable" if all(v == "survived" for v in reverdicts) else "unstable"
        return row

    with ThreadPoolExecutor(max_workers=8) as pool:
        rows = list(pool.map(run_one, mutants))

    killed = sum(1 for r in rows if r["outcome"] == "killed")
    survived_stable = sum(1 for r in rows if r["outcome"] == "survived" and r.get("stability") == "stable")
    survived_unstable = sum(1 for r in rows if r["outcome"] == "survived" and r.get("stability") == "unstable")
    invalid = sum(1 for r in rows if r["outcome"] == "invalid")
    return {
        "id": case_id,
        "outcome_bucket": first_order.outcome_bucket(outcome_case),
        "status": "measured",
        "guarddrop_mutants": len(rows),
        "killed": killed,
        "survived_stable": survived_stable,
        "survived_unstable": survived_unstable,
        "invalid": invalid,
        "rows": rows,
    }


def build_report(results_path: Path, cases: list[dict], mumei_bin: str, timeout: int) -> dict:
    try:
        doc = json.loads(results_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"schema": SCHEMA, "status": "not_established", "reason": f"benchmark outcomes unreadable: {exc}"}
    runs = doc.get("runs")
    if not isinstance(runs, list) or not runs or not isinstance(runs[0], list):
        return {"schema": SCHEMA, "status": "not_established", "reason": "benchmark outcome shape malformed — fail closed"}
    outcome_cases = runs[0]
    by_id = {}
    for oc in outcome_cases:
        if not isinstance(oc, dict) or not oc.get("id") or not isinstance(oc.get("buggy"), dict) or not isinstance(oc.get("fixed"), dict):
            return {"schema": SCHEMA, "status": "not_established", "reason": "flipped or malformed outcome labels — fail closed"}
        by_id[oc["id"]] = oc

    bench_by_id = {c["id"]: c for c in cases}
    measured = []
    with tempfile.TemporaryDirectory(prefix="guarddrop-full-") as tmp:
        root = Path(tmp)
        # complete cohort — every case, sorted id order, no sampling
        for case_id in sorted(by_id):
            oc = by_id[case_id]
            bc = bench_by_id.get(case_id)
            if bc is None:
                measured.append({"id": case_id, "outcome_bucket": first_order.outcome_bucket(oc), "status": "not_established", "reason": "reference ports missing for case"})
                continue
            measured.append(measure_case(bc, oc, mumei_bin, timeout, root))

    bucket_coverage: dict[str, dict] = {}
    for entry in measured:
        bucket = entry.get("outcome_bucket", "not_established")
        agg = bucket_coverage.setdefault(bucket, {"cases": 0, "measured": 0, "coverage_not_derivable": 0, "not_established": 0})
        agg["cases"] += 1
        agg[entry["status"] if entry["status"] in ("measured", "coverage_not_derivable", "not_established") else "not_established"] += 1

    return {
        "schema": SCHEMA,
        "status": "measured",
        "report_only": True,
        "benchmark_digest": first_order.source_digest(results_path),
        "preregistration": "docs/analysis/2026-12-04-guarddrop-full-cohort-preregistration.md",
        "operators": sorted(GUARDDROP_OPS),
        "limits": {"verify_timeout_seconds": timeout, "parallel_workers": 8, "stability_reverifications": STABILITY_REVERIFICATIONS},
        "trust_boundary": (
            "finite mutation survival is contract-sensitivity evidence only — never correctness, semantic "
            "equivalence, extraction fidelity, business adequacy, or a CI gate; benchmark outcome labels are "
            "digest-pinned inputs, never re-judged; invalid/timeout mutants count in neither denominator; "
            "survival rows here are pre-audit raw observations — equivalence auditing is label-blind and the "
            "decision-rule join is mechanical"
        ),
        "bucket_coverage": bucket_coverage,
        "cases": measured,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=first_order.RESULTS)
    parser.add_argument("--mumei-bin", default=os.environ.get("MUMEI_BIN", "mumei"))
    parser.add_argument("--timeout", type=int, default=30, help="pre-registered 30s")
    parser.add_argument("--output", type=Path)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    cases, errors = cb.load_cases()
    if errors:
        print(json.dumps({"schema": SCHEMA, "status": "not_established", "reason": f"benchmark cases inconsistent: {errors[:2]}"}, indent=2))
        return 0
    report = build_report(args.results, cases, args.mumei_bin, args.timeout)
    text = json.dumps(report, indent=2) + "\n"
    if args.output:
        ec.write_bytes_once_or_identical(args.output, text.encode("utf-8"))
    print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
