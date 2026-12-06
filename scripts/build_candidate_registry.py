#!/usr/bin/env python3
"""Build the cumulative iteration-2 candidate registry by derivation.

Implements the candidate-ID stability design
(docs/analysis/2026-12-06-candidate-id-stability-design.md), phase 1:

- scans the frozen per-round measurement reports under
  evidence/iteration2/round{1..7}/ (round-7: both lanes) and derives the
  cumulative registry keyed by candidate id `cand-<sha256[:16]>`
- derivation only: historical artifacts are never read for rewriting and
  never modified; the registry is additive-only
- deterministic output: sorted keys, stable formatting, no timestamps

Usage:
    python3 scripts/build_candidate_registry.py --evidence-root evidence/iteration2 --output <path>
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

REGISTRY_SCHEMA = "mumei-demo.iteration2-candidate-registry/v0"
ID_PREFIX = "cand-"


def candidate_id_for_digest(digest: str) -> str:
    """Content identity per the design: first 16 hex of the artifact digest."""
    return f"{ID_PREFIX}{digest[:16]}"


def iter_report_files(round_dir: Path) -> list[tuple[str | None, Path]]:
    """Yield (lane, path) for every measurement report in a round directory.

    Round-7 carries lane subdirectories (protection/ naturalistic/); rounds
    1-6 carry report.*.json directly in the round directory.
    """
    direct = sorted(round_dir.glob("report.*.json"))
    if direct:
        return [(None, p) for p in direct]
    out: list[tuple[str | None, Path]] = []
    for lane_dir in sorted(p for p in round_dir.iterdir() if p.is_dir()):
        for p in sorted(lane_dir.glob("report.*.json")):
            out.append((lane_dir.name, p))
    return out


def derive_registry(evidence_root: Path) -> dict:
    entries: dict[str, dict] = {}
    rounds_seen: list[str] = []
    for round_dir in sorted(evidence_root.glob("round*"), key=lambda p: int(p.name[len("round"):])):
        round_name = round_dir.name
        rows_in_round = 0
        for lane, report_path in iter_report_files(round_dir):
            report = json.loads(report_path.read_text())
            cohort = report.get("cohort") or report_path.stem.split(".", 1)[-1]
            for row in report.get("rows", []):
                candidate = row.get("candidate_artifact") or {}
                digest = candidate.get("sha256")
                cohort_key = row.get("cohort_key") or {}
                defect_id = cohort_key.get("id")
                run = cohort_key.get("run")
                if digest is None or defect_id is None or run is None:
                    continue
                rows_in_round += 1
                cid = candidate_id_for_digest(digest)
                entry = entries.setdefault(
                    cid,
                    {
                        "candidate_id": cid,
                        "candidate_sha256": digest,
                        "first_seen_round": round_name,
                        "rounds_carried": [],
                        "rows_carried": [],
                    },
                )
                if entry["candidate_sha256"] != digest:
                    raise SystemExit(
                        f"candidate-id collision: {cid} bound to two distinct digests "
                        f"({entry['candidate_sha256'][:12]}... vs {digest[:12]}...) — "
                        "truncated-identity collision must never silently merge"
                    )
                if round_name not in entry["rounds_carried"]:
                    entry["rounds_carried"].append(round_name)
                row_record = {
                    "round": round_name,
                    "row_key": f"{defect_id}/run{run}",
                    "cohort": cohort,
                }
                if lane is not None:
                    row_record["lane"] = lane
                if row_record not in entry["rows_carried"]:
                    entry["rows_carried"].append(row_record)
        if rows_in_round:
            rounds_seen.append(round_name)
    registry_entries = [entries[cid] for cid in sorted(entries)]

    # phase 2 — row-generation exact accounting: every generation row is either
    # a measured candidate row or a generation-refused row (report aggregations
    # carry generation_refused verbatim); never silently dropped from accounting
    accounting: dict[str, dict] = {}
    for round_dir in sorted(evidence_root.glob("round*"), key=lambda p: int(p.name[len("round"):])):
        round_name = round_dir.name
        lanes_present = [lane for lane, _ in iter_report_files(round_dir)]
        if any(lane is not None for lane in lanes_present):
            scopes = [(round_dir / lane, f"{round_name}/{lane}", lane) for lane in sorted({l for l in lanes_present if l})]
        else:
            scopes = [(round_dir, round_name, None)]
        for scope_dir, lane_key, lane in scopes:
            acc = accounting.setdefault(
                lane_key,
                {"scope": lane_key, "rows_measured": 0, "generation_refused_rows": [], "total_row_generations": 0},
            )
            refusals_path = scope_dir / "candidates_refusals.json"
            if refusals_path.is_file():
                # exact path: the committed generation refusals artifact accounts
                # every refused row-generation, including fully-refused cohorts that
                # never reach a measurement report (empty denominator prohibited)
                acc["refusal_source"] = "candidates_refusals.json — exact"
                for entry in (json.loads(refusals_path.read_text()).get("entries") or []):
                    ck = entry.get("cohort_key") or {}
                    acc["generation_refused_rows"].append({"row_key": f"{ck.get('id')}/run{ck.get('run')}", "cohort": "generation-record"})
            else:
                # partial path: report aggregations only — cohorts whose rows were
                # all refused produce no report, so the accounting is honestly partial
                acc["refusal_source"] = "measurement report aggregations only — partial: fully-refused cohorts are structurally absent"
                for lane2, report_path in iter_report_files(round_dir):
                    if lane is not None and lane2 != lane:
                        continue
                    if lane is None and lane2 is not None:
                        continue
                    report = json.loads(report_path.read_text())
                    cohort = report.get("cohort") or report_path.stem.split(".", 1)[-1]
                    agg = report.get("aggregation") or {}
                    for key in agg.get("generation_refused") or []:
                        record = {"row_key": key, "cohort": cohort}
                        if record not in acc["generation_refused_rows"]:
                            acc["generation_refused_rows"].append(record)
        for lane2, report_path in iter_report_files(round_dir):
            lane_key = f"{round_name}/{lane2}" if lane2 else round_name
            acc = accounting[lane_key]
            report = json.loads(report_path.read_text())
            agg = report.get("aggregation") or {}
            acc["rows_measured"] += agg.get("rows_measured") or len(report.get("rows", []))
    for acc in accounting.values():
        acc["generation_refused_rows"] = sorted(acc["generation_refused_rows"], key=lambda r: r["row_key"])
        acc["generation_refused_count"] = len(acc["generation_refused_rows"])
        acc["total_row_generations"] = acc["rows_measured"] + acc["generation_refused_count"]
    accounting_list = [accounting[k] for k in sorted(accounting)]

    # phase 2 — cross-round position stability: byte-level identity timeline per
    # corpus position. Byte-level identity only — never a semantic-equivalence claim
    positions: dict[str, list] = {}
    for entry in registry_entries:
        for row in entry["rows_carried"]:
            pos = positions.setdefault(row["row_key"], [])
            appearance = {"round": row["round"], "candidate_id": entry["candidate_id"], "candidate_sha256": entry["candidate_sha256"]}
            if "lane" in row:
                appearance["lane"] = row["lane"]
            if appearance not in pos:
                pos.append(appearance)
    stability = []
    for row_key in sorted(positions):
        appearances = sorted(positions[row_key], key=lambda a: (int(a["round"][len("round"):]), a.get("lane") or ""))
        distinct = sorted({a["candidate_id"] for a in appearances})
        stability.append({
            "row_key": row_key,
            "appearances": appearances,
            "distinct_candidate_count": len(distinct),
            "byte_identical_across_all_appearances": len(distinct) == 1,
        })

    for entry in registry_entries:
        entry["rounds_carried"] = sorted(entry["rounds_carried"], key=lambda r: int(r[len("round"):]))
    return {
        "schema_version": REGISTRY_SCHEMA,
        "derivation": {
            "method": "mechanical derivation from frozen per-round measurement reports — additive-only, never modifies historical artifacts",
            "rounds_included": rounds_seen,
            "identity_rule": "candidate_id = 'cand-' + sha256(candidate bytes)[:16]; row key remains a corpus position, never a candidate identity",
        },
        "candidate_count": len(registry_entries),
        "candidates": registry_entries,
        "row_generation_accounting": accounting_list,
        "position_stability": stability,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--evidence-root", type=Path, default=Path("evidence/iteration2"))
    parser.add_argument("--output", type=Path, required=True)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    registry = derive_registry(args.evidence_root)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(registry, indent=2, sort_keys=True) + "\n")
    print(f"candidate registry: {registry['candidate_count']} distinct candidates across {len(registry['derivation']['rounds_included'])} rounds -> {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
