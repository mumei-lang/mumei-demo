"""Mechanical label-free audit-input extraction (mumei-demo#554).

The pre-registration requires the audit runner to consume ONLY mutant diffs,
original bodies, mutant bodies, and verdicts — never bucket labels. This
script mechanically strips everything else from the raw measurement artifact
and emits the label-free audit-input artifact. It fails closed if any label
field survives extraction, and the audit runner accepts only this schema.
Artifact ordering is structural: measurement -> audit input -> audit -> join.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_contract_bench as cb  # noqa: E402
import measure_defect_directed_mutation as dd  # noqa: E402

SCHEMA = "mumei-demo.guarddrop-audit-input/v0"
MEASUREMENT_SCHEMA = "mumei-demo.guarddrop-full-cohort-measurement/v0"
LABEL_KEYS = {"outcome_bucket", "bucket", "label", "outcome_label"}
ALLOWED_ROW_KEYS = {"op", "mutant", "at", "end", "replacement", "outcome", "reason", "stability", "stability_reverifications"}


def extract(measurement_path: Path, cases: list[dict]) -> dict:
    try:
        doc = json.loads(measurement_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"schema": SCHEMA, "status": "not_established", "reason": f"measurement artifact unreadable: {exc}"}
    if doc.get("schema") != MEASUREMENT_SCHEMA:
        return {"schema": SCHEMA, "status": "not_established", "reason": "measurement schema mismatch — fail closed"}
    bench_by_id = {c["id"]: c for c in cases}
    inputs = []
    for entry in doc.get("cases") or []:
        if entry.get("status") != "measured":
            continue
        case_id = entry["id"]
        bc = bench_by_id.get(case_id)
        if bc is None:
            continue
        body = cb.split_port(bc["ports"]["fixed"], bc["atom"])[2]
        rows = []
        for row in entry.get("rows") or []:
            stripped = {k: v for k, v in row.items() if k in ALLOWED_ROW_KEYS}
            mutated = body[: row["at"]] + row["replacement"] + body[row["end"]:]
            rows.append({**stripped, "mutated_body": mutated})
        inputs.append({"case_id": case_id, "original_body": body, "rows": rows})
    artifact = {
        "schema": SCHEMA,
        "status": "extracted",
        "report_only": True,
        "label_free": True,
        "provenance": "mechanically stripped from the measurement artifact — mutants, bodies and verdicts only, never labels",
        "cases": inputs,
    }
    text = json.dumps(artifact)
    for key in LABEL_KEYS:
        if f'"{key}"' in text:
            return {"schema": SCHEMA, "status": "not_established", "reason": f"label key {key!r} survived extraction — fail closed"}
    return artifact


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--measurement", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    cases, errors = cb.load_cases()
    if errors:
        print(json.dumps({"schema": SCHEMA, "status": "not_established", "reason": f"benchmark cases inconsistent: {errors[:2]}"}, indent=2))
        return 0
    result = extract(args.measurement, cases)
    text = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
