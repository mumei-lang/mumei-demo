"""Report-only defect-directed mutation-sensitivity measurement (mumei-demo#549).

Pre-registered follow-up to the first bounded first-order measurement (#512/#513,
which observed no separation). Operators are designed from the benchmark defect
taxonomy (specimens DEFECTS.json categories/CWEs) and port body structure —
never tuned against known false-acceptance labels. The pre-registration is
docs/analysis/2026-12-04-defect-directed-mutation-preregistration.md.

Finite mutation survival is contract-sensitivity evidence only — never semantic
equivalence, correctness, extraction fidelity, business adequacy, or a CI gate.
Benchmark outcome labels are digest-pinned inputs, never recomputed or re-judged.
Invalid/timeout mutants count in neither killed nor survived denominators.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import evidence_containment as ec  # noqa: E402
import hashlib
import subprocess

import measure_llm_contract_mutation_survival as first_order  # noqa: E402
import run_contract_bench as cb  # noqa: E402
import run_mutation_control as mc  # noqa: E402

SCHEMA = "mumei-demo.defect-directed-mutation-sensitivity/v0"
RESULTS = first_order.RESULTS

# simple comparison: scalar operands around a relational/equality operator
OPERAND = r"[A-Za-z_][\w.]*|\d+"
CMP = rf"(?:{OPERAND})\s*(?:<=|>=|==|!=|<|>)\s*(?:{OPERAND})"
GUARD_PAIR = re.compile(rf"(?P<a>{CMP})\s*(?P<conn>&&|\|\|)\s*(?P<b>{CMP})")
INTCONST = re.compile(r"\b\d+\b")


def _proof_spans(body: str) -> list[tuple[int, int]]:
    return [a.span() for a in mc.ANNOTATION.finditer(body)]


def _in_spans(pos: int, spans: list[tuple[int, int]]) -> bool:
    return any(lo <= pos < hi for lo, hi in spans)


def defect_directed_mutants(body: str) -> list[dict]:
    """Taxonomy-directed mutants per the pre-registration. No outcome labels
    are anywhere near this function — operators derive from defect categories
    and body structure only."""
    out: list[dict] = []
    seen = {body}
    proof_only = _proof_spans(body)
    error_payloads = mc._error_payload_value_spans(body)

    def add(op: str, start: int, end: int, replacement: str, note: str) -> None:
        text = body[:start] + replacement + body[end:]
        if text in seen:
            return
        seen.add(text)
        out.append({"op": op, "at": start, "end": end, "replacement": replacement, "description": note})

    # D1/D2 guard-drop: drop one simple-comparison disjunct/conjunct once
    for m in GUARD_PAIR.finditer(body):
        if _in_spans(m.start(), proof_only):
            continue
        conn = m.group("conn")
        op = "guard-drop-disjunct" if conn == "||" else "guard-drop-conjunct"
        add(op, m.start(), m.end(), m.group("a"), f"{op}: drop right operand of {conn}")
        add(op, m.start(), m.end(), m.group("b"), f"{op}: drop left operand of {conn}")

    # D3 boundary-decrement / D4 zero-inject on integer constants
    for m in INTCONST.finditer(body):
        if _in_spans(m.start(), proof_only) or _in_spans(m.start(), error_payloads):
            continue
        value = int(m.group(0))
        add("boundary-decrement", m.start(), m.end(), str(value - 1), f"constant {value} -> {value - 1}")
        if value != 0:
            add("zero-inject", m.start(), m.end(), "0", f"constant {value} -> 0")
    return out


def apply_span(body: str, mutant: dict) -> str:
    return body[: mutant["at"]] + mutant["replacement"] + body[mutant["end"]:]



def verify_text_correct(mumei_bin: str, text: str, timeout: int, workdir: Path) -> dict:
    """Verdict parsing against the actual verifier JSON schema: 'success' is a
    survived mutant, 'failed'/'refuted' a kill, everything else invalid. The
    first-order parser expects status 'verified', which this verifier never
    emits — reusing it would misclassify every survivor as invalid."""
    target = workdir / "probe.mm"
    target.write_text(text, encoding="utf-8")
    try:
        proc = subprocess.run(
            [mumei_bin, "verify", str(target), "--json"],
            cwd=workdir, text=True, capture_output=True, timeout=timeout, check=False,
        )
    except subprocess.TimeoutExpired:
        return {"outcome": "invalid", "reason": "timeout"}
    try:
        doc = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {"outcome": "invalid", "reason": "unparseable verifier output"}
    status = doc.get("status")
    if status == "success":
        return {"outcome": "survived"}
    if status in {"failed", "refuted"}:
        return {"outcome": "killed"}
    if status in {"error", "parse_error", "type_error"}:
        return {"outcome": "invalid", "reason": f"verifier error status {status!r}"}
    return {"outcome": "invalid", "reason": f"unrecognized verifier status {status!r}"}


COHORT = {
    # pre-registered deterministic cohort: sorted-id order within bucket,
    # never outcome-informed; False means the whole bucket
    "false_acceptance": None,   # every case — the measurement target
    "both_right": 10,
    "false_positive": 5,
    "inconclusive": None,       # small bucket — cover fully
}


def select_cohort(by_id: dict[str, dict]) -> tuple[list[str], dict]:
    by_bucket: dict[str, list[str]] = {}
    for case_id in sorted(by_id):
        by_bucket.setdefault(first_order.outcome_bucket(by_id[case_id]), []).append(case_id)
    selected: list[str] = []
    coverage: dict[str, dict] = {}
    for bucket in sorted(by_bucket):
        ids = by_bucket[bucket]
        cap = COHORT.get(bucket, 0)
        take = ids if cap is None else ids[:cap]
        selected.extend(take)
        coverage[bucket] = {
            "bucket_total": len(ids),
            "selected": len(take),
            "coverage_note": None if len(take) == len(ids) else f"sampled {len(take)} of {len(ids)} by sorted id — incomplete coverage is explicit",
        }
    return sorted(selected), coverage


def measure_case(case_bench: dict, outcome_case: dict, mumei_bin: str, timeout: int, max_mutants: int, workdir_root: Path) -> dict:
    requires = outcome_case.get("contract", {}).get("requires")
    ensures = outcome_case.get("contract", {}).get("ensures")
    case_id = outcome_case.get("id")
    if not requires or not ensures:
        return {"id": case_id, "status": "not_established", "reason": "missing contract source — fails closed"}
    header = cb.contract_header(case_bench, requires, ensures)
    body = cb.split_port(case_bench["ports"]["fixed"], case_bench["atom"])[2]
    mutants = defect_directed_mutants(body)
    coverage_note = None
    truncated = False
    if len(mutants) > max_mutants:
        mutants = mutants[:max_mutants]
        truncated = True
        coverage_note = f"mutation coverage truncated to first {max_mutants} mutants — incomplete coverage is explicit, never clean"
    if not mutants:
        return {
            "id": case_id,
            "outcome_bucket": first_order.outcome_bucket(outcome_case),
            "status": "not_established",
            "reason": "no defect-directed mutants derivable from body — incomplete coverage, never a kill",
        }

    def run_one(mutant: dict) -> dict:
        # one isolated workdir per mutant — cross_spec.json hygiene
        wdir = workdir_root / f"{case_id}-{mutant['op']}-{mutant['at']}"
        wdir.mkdir(parents=True, exist_ok=True)
        mutated = apply_span(body, mutant)
        spec = case_bench["prelude"] + header + mutated
        verdict = verify_text_correct(mumei_bin, spec, timeout, wdir)
        return {
            "op": mutant["op"],
            "mutant": mutant["description"],
            "outcome": verdict["outcome"],
            "reason": verdict.get("reason"),
        }

    with ThreadPoolExecutor(max_workers=8) as pool:
        rows = list(pool.map(run_one, mutants))

    killed = sum(1 for r in rows if r["outcome"] == "killed")
    survived = sum(1 for r in rows if r["outcome"] == "survived")
    invalid = sum(1 for r in rows if r["outcome"] == "invalid")
    timeout_count = sum(1 for r in rows if r.get("reason") == "timeout")
    denominator = killed + survived
    per_op: dict[str, dict] = {}
    for r in rows:
        agg = per_op.setdefault(r["op"], {"killed": 0, "survived": 0, "invalid": 0})
        agg[r["outcome"] if r["outcome"] in ("killed", "survived", "invalid") else "invalid"] += 1
    entry = {
        "id": case_id,
        "outcome_bucket": first_order.outcome_bucket(outcome_case),
        "vacuity_control": (outcome_case.get("vacuity_control") or {}).get("outcome", "not_established"),
        "status": "measured" if denominator else "not_established",
        "killed": killed,
        "survived": survived,
        "invalid": invalid,
        "timeouts": timeout_count,
        "mutation_score": (killed / denominator) if denominator else None,
        "per_operator": per_op,
        "rows": rows,
    }
    if not denominator:
        entry["reason"] = "no valid mutants — all invalid/timeout; incomplete evidence is explicit not_established"
    if coverage_note:
        entry["coverage_note"] = coverage_note
        entry["truncated"] = truncated
    return entry


def build_report(results_path: Path, cases: list[dict], mumei_bin: str, timeout: int, max_mutants: int) -> dict:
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
        if not isinstance(oc.get("buggy"), dict) or not isinstance(oc.get("fixed"), dict):
            return {"schema": SCHEMA, "status": "not_established", "reason": "flipped or missing outcome labels — outcome structure malformed, fail closed"}
        by_id[oc["id"]] = oc

    bench_by_id = {c["id"]: c for c in cases}
    selected, coverage = select_cohort(by_id)
    measured = []
    with tempfile.TemporaryDirectory(prefix="defect-directed-") as tmp:
        root = Path(tmp)
        for case_id in selected:
            oc = by_id[case_id]
            bc = bench_by_id.get(case_id)
            if bc is None:
                measured.append({"id": case_id, "outcome_bucket": first_order.outcome_bucket(oc), "status": "not_established", "reason": "reference ports missing for case"})
                continue
            measured.append(measure_case(bc, oc, mumei_bin, timeout, max_mutants, root))

    buckets: dict[str, dict] = {}
    for entry in measured:
        bucket = entry.get("outcome_bucket", "not_established")
        agg = buckets.setdefault(bucket, {"cases": 0, "measured": 0, "killed": 0, "survived": 0, "invalid": 0, "scores": []})
        agg["cases"] += 1
        if entry.get("status") == "measured":
            agg["measured"] += 1
            agg["killed"] += entry["killed"]
            agg["survived"] += entry["survived"]
            agg["invalid"] += entry["invalid"]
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
        "benchmark_digest": first_order.source_digest(results_path),
        "preregistration": "docs/analysis/2026-12-04-defect-directed-mutation-preregistration.md",
        "operators": ["guard-drop-disjunct", "guard-drop-conjunct", "boundary-decrement", "zero-inject"],
        "limits": {"max_mutants_per_case": max_mutants, "verify_timeout_seconds": timeout, "parallel_workers": 8},
        "cohort_coverage": coverage,
        "trust_boundary": (
            "finite mutation survival is contract-sensitivity evidence only — not semantic equivalence, "
            "correctness, extraction fidelity, business adequacy, or a CI gate; benchmark outcome labels "
            "are digest-pinned inputs, never recomputed or re-judged; invalid/timeout mutants count in "
            "neither denominator; incomplete coverage is explicit"
        ),
        "bucket_separation": separation,
        "cases": measured,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=RESULTS)
    parser.add_argument("--mumei-bin", default=os.environ.get("MUMEI_BIN", "mumei"))
    parser.add_argument("--timeout", type=int, default=30, help="pre-registered 30s")
    parser.add_argument("--max-mutants", type=int, default=24, help="pre-registered per-case cap")
    parser.add_argument("--output", type=Path)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    cases, errors = cb.load_cases()
    if errors:
        print(json.dumps({"schema": SCHEMA, "status": "not_established", "reason": f"benchmark cases inconsistent: {errors[:2]}"}, indent=2))
        return 0
    report = build_report(args.results, cases, args.mumei_bin, args.timeout, args.max_mutants)
    text = json.dumps(report, indent=2) + "\n"
    if args.output:
        ec.write_bytes_once_or_identical(args.output, text.encode("utf-8"))
    print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
