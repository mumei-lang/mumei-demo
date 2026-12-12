"""Report-only mutation-survival measurement for LLM-written contracts (mumei-demo#512).

The committed mutation harness (`run_mutation_control.py`) covers reference
contracts only. This script parameterizes the measurement by contract source:
it places *LLM-written* contracts (digest-pinned benchmark outcomes in
`proofs/results/llm-contract-*.json`, never recomputed or re-judged) on the
reference port bodies, mutates the bodies with the same operator set as the
reference harness, and measures mutant survival under the LLM contract.

Survival of defect-adjacent mutants under a contract is weakness-by-omission
made observable. This is finite sensitivity evidence only — never semantic
equivalence, business adequacy, extraction fidelity, proof of correctness, or
a gate. No outcome label is rewritten; absence, malformed input, timeout, and
incomplete coverage are explicit `not_established`, never clean.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import evidence_containment as ec  # noqa: E402
import run_contract_bench as cb  # noqa: E402
import run_mutation_control as mc  # noqa: E402

SCHEMA = "mumei-demo.llm-contract-mutation-survival/v0"
RESULTS = cb.PROOFS_ROOT / "results" / "llm-contract-openai__gpt-6-luna.json"

OUTCOME_BUCKETS = {
    ("refuted", "proven"): "both_right",
    ("proven", "proven"): "false_acceptance",
    ("refuted", "refuted"): "false_positive",
}
OUTCOME_VALUES = {"refuted", "proven", "inconclusive"}


def outcome_bucket(case: dict) -> str:
    """Bucket derived mechanically from the recorded outcomes — never re-judged."""
    buggy = case.get("buggy", {})
    fixed = case.get("fixed", {})
    b, f = buggy.get("outcome"), fixed.get("outcome")
    if b not in OUTCOME_VALUES or f not in OUTCOME_VALUES:
        return "not_established"
    return OUTCOME_BUCKETS.get((b, f), "inconclusive")


def source_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_text(mumei_bin: str, text: str, timeout: int, workdir: Path) -> dict:
    """Verify spec text with the real mumei binary in an isolated cwd
    (cross_spec.json hygiene — never pollute the repository)."""
    target = workdir / "probe.mm"
    target.write_text(text, encoding="utf-8")
    try:
        proc = subprocess.run(
            [mumei_bin, "verify", str(target), "--json"],
            cwd=workdir,
            text=True,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"outcome": "invalid", "reason": "timeout"}
    try:
        doc = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {"outcome": "invalid", "reason": "unparseable verifier output"}
    status = doc.get("status")
    if status == "verified":
        return {"outcome": "survived"}
    if status in {"failed", "refuted"} or doc.get("verification_status") == "failed":
        return {"outcome": "killed"}
    atoms = doc.get("atoms") or []
    if atoms and all(a.get("status") in {"verified", "proven"} for a in atoms if isinstance(a, dict)):
        return {"outcome": "survived"}
    if atoms and any(a.get("status") in {"failed", "refuted"} for a in atoms if isinstance(a, dict)):
        return {"outcome": "killed"}
    return {"outcome": "invalid", "reason": f"unrecognized verifier status {status!r}"}


def measure_case(case_bench: dict, outcome_case: dict, mumei_bin: str, timeout: int, max_mutants: int, workdir: Path) -> dict:
    """Measure mutation survival of the fixed body under the LLM-written contract."""
    requires = outcome_case.get("contract", {}).get("requires")
    ensures = outcome_case.get("contract", {}).get("ensures")
    if not requires or not ensures:
        return {"id": outcome_case.get("id"), "status": "not_established", "reason": "missing contract source — fails closed"}
    header = cb.contract_header(case_bench, requires, ensures)
    body = cb.split_port(case_bench["ports"]["fixed"], case_bench["atom"])[2]
    mutants = mc.mutants(body)
    coverage_note = None
    if len(mutants) > max_mutants:
        mutants = mutants[:max_mutants]
        coverage_note = f"mutation coverage truncated to first {max_mutants} mutants — incomplete coverage is explicit, never clean"
    if not mutants:
        return {"id": outcome_case.get("id"), "status": "not_established", "reason": "no mutants derivable from body — incomplete mutation coverage"}

    rows = []
    for mutant in mutants:
        mutated = mc.apply(body, mutant)
        spec = case_bench["prelude"] + header + mutated
        verdict = verify_text(mumei_bin, spec, timeout, workdir)
        rows.append({"mutant": mutant.get("description", str(mutant)), "outcome": verdict["outcome"], "reason": verdict.get("reason")})

    killed = sum(1 for r in rows if r["outcome"] == "killed")
    survived = sum(1 for r in rows if r["outcome"] == "survived")
    invalid = sum(1 for r in rows if r["outcome"] == "invalid")
    denominator = killed + survived
    entry = {
        "id": outcome_case.get("id"),
        "specimen": outcome_case.get("specimen"),
        "language": outcome_case.get("language"),
        "case_hash": outcome_case.get("case_hash"),
        "outcome_bucket": outcome_bucket(outcome_case),
        "vacuity_control": (outcome_case.get("vacuity_control") or {}).get("outcome", "not_established"),
        "status": "measured" if denominator else "not_established",
        "killed": killed,
        "survived": survived,
        "invalid": invalid,
        "mutation_score": (killed / denominator) if denominator else None,
        "rows": rows,
    }
    if not denominator:
        entry["reason"] = "no valid mutants — all invalid/timeout; incomplete evidence is explicit not_established"
    if coverage_note:
        entry["coverage_note"] = coverage_note
    return entry


def build_report(results_path: Path, cases: list[dict], mumei_bin: str, timeout: int, max_cases: int, max_mutants: int) -> dict:
    try:
        doc = json.loads(results_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"schema": SCHEMA, "status": "not_established", "reason": f"benchmark outcomes unreadable — malformed input is never clean: {exc}"}
    runs = doc.get("runs")
    if not isinstance(runs, list) or not runs or not isinstance(runs[0], list):
        return {"schema": SCHEMA, "status": "not_established", "reason": "benchmark outcome shape malformed — fail closed"}
    outcome_cases = runs[0]
    by_id = {}
    for oc in outcome_cases:
        if not isinstance(oc, dict) or not oc.get("id"):
            return {"schema": SCHEMA, "status": "not_established", "reason": "flipped or malformed outcome labels detected — fail closed"}
        by_id[oc["id"]] = oc

    bench_by_id = {c["id"]: c for c in cases}
    # deterministic bucket-stratified selection: cover every outcome bucket
    # before filling remaining slots — a sorted-id slice would hide the
    # false-acceptance bucket that matters most
    ordered = sorted(by_id)
    by_bucket: dict[str, list[str]] = {}
    for case_id in ordered:
        by_bucket.setdefault(outcome_bucket(by_id[case_id]), []).append(case_id)
    selected = []
    round_index = 0
    while len(selected) < max_cases:
        added = False
        for bucket in sorted(by_bucket):
            ids = by_bucket[bucket]
            if round_index < len(ids) and len(selected) < max_cases:
                candidate = ids[round_index]
                if candidate not in selected:
                    selected.append(candidate)
                    added = True
        if not added:
            break
        round_index += 1
    measured = []
    with tempfile.TemporaryDirectory(prefix="mutation-survival-") as tmp:
        workdir = Path(tmp)
        for case_id in selected:
            oc = by_id[case_id]
            bc = bench_by_id.get(case_id)
            if bc is None:
                measured.append({"id": case_id, "status": "not_established", "reason": "reference ports missing for case"})
                continue
            measured.append(measure_case(bc, oc, mumei_bin, timeout, max_mutants, workdir))

    buckets: dict[str, dict] = {}
    for entry in measured:
        bucket = entry.get("outcome_bucket", "not_established")
        agg = buckets.setdefault(bucket, {"cases": 0, "measured": 0, "killed": 0, "survived": 0, "scores": []})
        agg["cases"] += 1
        if entry.get("status") == "measured":
            agg["measured"] += 1
            agg["killed"] += entry["killed"]
            agg["survived"] += entry["survived"]
            agg["scores"].append(entry["mutation_score"])
    separation = {}
    for bucket, agg in buckets.items():
        scores = agg.pop("scores")
        separation[bucket] = {
            **agg,
            "mean_mutation_score": (sum(scores) / len(scores)) if scores else None,
        }
    return {
        "schema": SCHEMA,
        "status": "measured",
        "report_only": True,
        "benchmark_digest": source_digest(results_path),
        "limits": {"max_cases": max_cases, "max_mutants_per_case": max_mutants, "verify_timeout_seconds": timeout},
        "interpretation_caveat": (
            "carried forward per supersession-not-rewrite (first recorded for mumei-demo#553, "
            "2026-12-04): this measurer's verdict parser expects verifier status 'verified', but "
            "the verifier emits 'success' for surviving mutants — survivors are misclassified as "
            "invalid. Kills remain real kills, but invalid counts may include misclassified "
            "survivors: every survived==0 aggregate in this artifact is not_established, never "
            "evidence of absence. Corrected measurement: "
            "proofs/mutation-survival/defect-directed-sensitivity.json"
        ),
        "trust_boundary": (
            "finite mutation survival is contract-sensitivity evidence only — not semantic equivalence, "
            "business adequacy, extraction fidelity, or correctness proof; benchmark outcome labels are "
            "digest-pinned inputs, never recomputed or re-judged; incomplete coverage is explicit"
        ),
        "bucket_separation": separation,
        "cases": measured,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=RESULTS)
    parser.add_argument("--mumei-bin", default=os.environ.get("MUMEI_BIN", "mumei"))
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument("--max-cases", type=int, default=3, help="bounded deterministic slice size")
    parser.add_argument("--max-mutants", type=int, default=6, help="per-case mutation coverage bound")
    parser.add_argument("--output", type=Path)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    cases, errors = cb.load_cases()
    if errors:
        print(json.dumps({"schema": SCHEMA, "status": "not_established", "reason": f"benchmark cases inconsistent: {errors[:2]}"}, indent=2))
        return 0
    report = build_report(args.results, cases, args.mumei_bin, args.timeout, args.max_cases, args.max_mutants)
    text = json.dumps(report, indent=2) + "\n"
    if args.output:
        ec.write_bytes_once_or_identical(args.output, text.encode("utf-8"))
    print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
