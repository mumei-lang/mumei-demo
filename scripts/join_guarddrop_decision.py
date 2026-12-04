"""Mechanical decision-rule join for the full-cohort guard-drop validation
(mumei-demo#554).

Reads the raw measurement artifact, the label-blind audit artifact, and the
digest-pinned benchmark outcome labels, and applies ONLY the pre-registered
decision rule. This script is mechanical — it makes no audit judgments.
Outcome vocabulary is exactly: pre-registered criterion met / not met /
not_established — never "supported" or "validated" (weak evidence, see the
honest scope statement in the pre-registration).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import measure_llm_contract_mutation_survival as first_order  # noqa: E402

SCHEMA = "mumei-demo.guarddrop-validation-decision/v0"
MARGIN = 0.40  # pre-fixed, see pre-registration honest scope statement


def join(measurement_path: Path, audit_input_path: Path, audit_path: Path, results_path: Path) -> dict:
    try:
        measurement = json.loads(measurement_path.read_text(encoding="utf-8"))
        audit_input_raw = audit_input_path.read_text(encoding="utf-8")
        audit_input = json.loads(audit_input_raw)
        audit = json.loads(audit_path.read_text(encoding="utf-8"))
        outcomes = json.loads(results_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"schema": SCHEMA, "status": "not_established", "reason": f"input artifact unreadable: {exc}"}
    if audit_input.get("schema") != "mumei-demo.guarddrop-audit-input/v0":
        return {"schema": SCHEMA, "status": "not_established", "reason": "audit-input schema mismatch — the pipeline ordering is structural: measurement, audit input, audit, join"}
    for key in ("outcome_bucket", "outcome_label"):
        if f'"{key}"' in audit_input_raw:
            return {"schema": SCHEMA, "status": "not_established", "reason": f"label key {key!r} inside the audit-input artifact — label blindness violated, fail closed"}
    if measurement.get("schema") != "mumei-demo.guarddrop-full-cohort-measurement/v0":
        return {"schema": SCHEMA, "status": "not_established", "reason": "measurement schema mismatch — fail closed"}
    if audit.get("schema") != "mumei-demo.guarddrop-equivalence-audit/v0":
        return {"schema": SCHEMA, "status": "not_established", "reason": "audit schema mismatch — fail closed"}
    if audit.get("label_blind") is not True:
        return {"schema": SCHEMA, "status": "not_established", "reason": "audit artifact does not declare label blindness — fail closed"}
    # the audit artifact must not carry bucket labels anywhere
    if "outcome_bucket" in json.dumps(audit):
        return {"schema": SCHEMA, "status": "not_established", "reason": "bucket label detected inside the audit artifact — label-blindness violated, fail closed"}

    # --- pinned-label verification: buckets are independently derived from
    # the digest-pinned benchmark outcomes, never trusted from the measurement
    # artifact. a digest mismatch or any bucket divergence fails closed
    import hashlib
    digest = hashlib.sha256(results_path.read_bytes()).hexdigest()
    if measurement.get("benchmark_digest") and measurement["benchmark_digest"] != digest:
        return {"schema": SCHEMA, "status": "not_established", "reason": "measurement benchmark digest does not match the pinned outcomes bytes — labels never verify against stale input"}
    runs = outcomes.get("runs")
    if not isinstance(runs, list) or not runs or not isinstance(runs[0], list):
        return {"schema": SCHEMA, "status": "not_established", "reason": "pinned outcome shape malformed — fail closed"}
    import measure_llm_contract_mutation_survival as _fo
    pinned_buckets = {}
    for oc in runs[0]:
        if isinstance(oc, dict) and oc.get("id"):
            pinned_buckets[oc["id"]] = _fo.outcome_bucket(oc)
    for entry in measurement.get("cases") or []:
        cid = entry.get("id")
        claimed = entry.get("outcome_bucket")
        actual = pinned_buckets.get(cid)
        if actual is None or claimed != actual:
            return {"schema": SCHEMA, "status": "not_established", "reason": f"bucket divergence on {cid}: measurement claims {claimed!r} but pinned outcomes derive {actual!r} — rewritten labels never survive verification"}

    # --- audit coverage exactness: every survivor row in the measurement
    # (stable AND unstable) must correspond exactly-once to an audit entry.
    # a dropped audit row could flip the verdict — missing, extra or duplicate
    # coverage is never a verdict input
    def survivor_key(case_id, row):
        return (case_id, row.get("mutant"), row.get("op"), row.get("at"))
    expected_keys = []
    for entry in measurement.get("cases") or []:
        for row in entry.get("rows") or []:
            if row.get("outcome") == "survived":
                expected_keys.append(survivor_key(entry.get("id"), row))
    audit_keys = []
    for a in audit.get("survivor_audit") or []:
        audit_keys.append((a.get("case_id"), a.get("mutant"), a.get("op"), a.get("at")))
    if sorted(map(str, expected_keys)) != sorted(map(str, audit_keys)):
        missing = sorted(set(map(str, expected_keys)) - set(map(str, audit_keys)))
        extra = sorted(set(map(str, audit_keys)) - set(map(str, expected_keys)))
        dupes = sorted(k for k in set(map(str, audit_keys)) if list(map(str, audit_keys)).count(k) > 1)
        return {"schema": SCHEMA, "status": "not_established", "reason": f"audit coverage diverges from the survivor rows exactly-once requirement — missing {missing}, extra {extra}, duplicate {dupes}: unaudited survivors never silently count"}

    audit_by_case: dict[str, list[dict]] = {}
    for a in audit.get("survivor_audit") or []:
        audit_by_case.setdefault(a.get("case_id"), []).append(a)

    buckets: dict[str, dict] = {}
    case_rows = []
    for entry in measurement.get("cases") or []:
        bucket = entry.get("outcome_bucket", "not_established")
        agg = buckets.setdefault(bucket, {
            "cases": 0, "measured": 0, "coverage_not_derivable": 0,
            "survival_cases": 0, "equivalent_only_cases": 0, "inconclusive_survivor_cases": 0,
        })
        agg["cases"] += 1
        status = entry.get("status")
        row = {"case_id": entry.get("id"), "bucket": bucket, "status": status}
        if status == "coverage_not_derivable":
            agg["coverage_not_derivable"] += 1
            row["denominator_role"] = "excluded — coverage_not_derivable"
        elif status != "measured":
            row["denominator_role"] = "excluded — not measured"
        else:
            agg["measured"] += 1
            case_audits = audit_by_case.get(entry.get("id"), [])
            stable_rows = [r for r in entry.get("rows") or [] if r.get("outcome") == "survived" and r.get("stability") == "stable"]
            weakness = [a for a in case_audits if a.get("outcome") == "weakness-by-omission"]
            equivalent = [a for a in case_audits if a.get("outcome") == "contract-equivalent"]
            inconclusive = [a for a in case_audits if a.get("outcome") == "inconclusive"]
            if inconclusive and not weakness:
                agg["inconclusive_survivor_cases"] += 1
            if weakness:
                agg["survival_cases"] += 1
                row["survival_indicator"] = 1
            else:
                row["survival_indicator"] = 0
                if equivalent and not weakness:
                    agg["equivalent_only_cases"] += 1
            row["stable_survivors"] = len(stable_rows)
            row["weakness"] = len(weakness)
            row["contract_equivalent"] = len(equivalent)
            row["inconclusive"] = len(inconclusive)
            row["denominator_role"] = "included"
        case_rows.append(row)

    def rate(bucket: str):
        agg = buckets.get(bucket)
        if not agg or not agg["measured"]:
            return None
        return agg["survival_cases"] / agg["measured"]

    fa_rate = rate("false_acceptance")
    br_rate = rate("both_right")
    br = buckets.get("both_right", {})
    derivable_in_both_right = br.get("measured", 0) > 0

    if fa_rate is None or br_rate is None or not derivable_in_both_right:
        verdict = "not_established"
        verdict_reason = "denominator honesty: both_right yields no derivable guard-drop mutants or no measured cases — comparison cannot be established"
    elif fa_rate - br_rate >= MARGIN:
        verdict = "pre-registered criterion met"
        verdict_reason = (
            f"false_acceptance case-level survival rate {fa_rate:.3f} exceeds both_right {br_rate:.3f} "
            f"by margin {fa_rate - br_rate:.3f} >= {MARGIN} — weak evidence only, never validated"
        )
    else:
        verdict = "pre-registered criterion not met"
        verdict_reason = (
            f"margin {None if fa_rate is None or br_rate is None else round(fa_rate - br_rate, 3)} below pre-fixed {MARGIN} "
            "(or both_right survival comparable) — the guard-drop survival pattern is recorded as an artifact "
            "of the small pilot cohort; defect-directed mutation evidence remains report-only exploratory"
        )

    return {
        "schema": SCHEMA,
        "status": "decided",
        "report_only": True,
        "outcome": verdict,
        "outcome_reason": verdict_reason,
        "benchmark_digest": measurement.get("benchmark_digest"),
        "margin_prefixed": MARGIN,
        "rates": {"false_acceptance": fa_rate, "both_right": br_rate},
        "bucket_detail": buckets,
        "secondary_buckets_note": "false_positive and inconclusive are reported for honesty only — the decision rule uses false_acceptance vs both_right exclusively",
        "trust_boundary": (
            "weak contract-sensitivity evidence only — pre-registered criterion met/not met is never "
            "'supported' or 'validated'; never correctness, semantic equivalence, extraction fidelity, "
            "business adequacy, or a CI gate; the false_acceptance cohort was already complete in the pilot "
            "so the margin is not statistically independent validation for that bucket"
        ),
        "cases": case_rows,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--measurement", type=Path, required=True)
    parser.add_argument("--audit-input", type=Path, required=True)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--results", type=Path, default=first_order.RESULTS)
    parser.add_argument("--output", type=Path)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    result = join(args.measurement, args.audit_input, args.audit, args.results)
    text = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
