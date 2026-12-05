#!/usr/bin/env python3
"""Migration review queue generator — workload-bounded review ordering (B2+B3).

Implements the review-workload bounding directions B2 (clause-delta review)
and B3 (risk-ordered review queue) from
docs/analysis/2026-12-05-migration-review-workload.md against a migration
execution artifact (`mumei.migration-execution/v1`).

B3 risk ordering (prioritization, never workload reduction — bounded-effort
review degrades gracefully instead of randomly):
  1. candidates with type-fidelity or heal blockers — known manual-design cost;
  2. candidates with substantive extracted contracts (non-trivial requires or
     ensures) — highest review value;
  3. vacuity-shaped candidates (requires true / trivially weak ensures) —
     cheap to defer in batch;
  4. operational-error candidates — never reviewable intent, listed last for
     triage completeness.

B2 clause-delta view: requires/ensures clauses are split into top-level
conjuncts mechanically and diffed between the extracted baseline contract
and the final (post-heal) generated contract. Delta review is an ordering
aid, never a replacement — the full clause text is always carried verbatim
in the queue output; when conjunct parsing fails the entry falls back to
full-text review with the fallback recorded, never hidden.

Honesty boundaries: the ordering is heuristic metadata ordering, never a
correctness/adequacy/semantic-equivalence signal; nothing here relaxes any
review step in MIGRATION_REVIEW.md.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCHEMA = "mumei-demo.migration-review-queue/v0"


def split_conjuncts(clause: str) -> list[str] | None:
    """Split a requires/ensures clause into top-level `&&` conjuncts.
    Returns None when the clause shape is unsplittable (unbalanced
    parentheses) — the caller must fall back to full-text review."""
    if not isinstance(clause, str) or not clause.strip():
        return None
    depth = 0
    parts = []
    buf = []
    i = 0
    while i < len(clause):
        ch = clause[i]
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
            if depth < 0:
                return None
        if ch == "&" and i + 1 < len(clause) and clause[i + 1] == "&" and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
            i += 2
            continue
        buf.append(ch)
        i += 1
    if depth != 0:
        return None
    parts.append("".join(buf).strip())
    return [p for p in parts if p]


def clause_delta(baseline_clause: str | None, final_clause: str | None) -> dict:
    """Conjunct-level delta between baseline and final clause text.
    Falls back to full-text when either side is unsplittable — the fallback
    is recorded, never hidden."""
    if baseline_clause is None or final_clause is None:
        return {"mode": "absent", "added": [], "removed": [], "note": "one side absent — full-text review required"}
    base = split_conjuncts(baseline_clause)
    fin = split_conjuncts(final_clause)
    if base is None or fin is None:
        return {
            "mode": "full-text-fallback",
            "added": [], "removed": [],
            "note": "conjunct parsing failed (unbalanced or empty clause shape) — full-text review required; the fallback is recorded, never hidden",
            "baseline_verbatim": baseline_clause,
            "final_verbatim": final_clause,
        }
    added = [c for c in fin if c not in base]
    removed = [c for c in base if c not in fin]
    return {
        "mode": "conjunct-delta",
        "added": added,
        "removed": removed,
        "unchanged_count": len([c for c in fin if c in base]),
        "baseline_verbatim": baseline_clause,
        "final_verbatim": final_clause,
    }


def is_vacuity_shaped(requires: str | None, ensures: str | None) -> bool:
    """Heuristic vacuity shape: requires trivially true or ensures trivially
    weak. Heuristic metadata only — never a vacuity verdict."""
    req_trivial = requires is None or requires.strip() in ("true", "")
    ens = (ensures or "").strip()
    ens_weak = ens in ("true", "", "result == result") or len(ens) < 12
    return req_trivial or ens_weak


def contract_texts(candidate: dict) -> dict:
    """Extract baseline/final requires/ensures text best-effort from the
    candidate schema. Missing pieces are None — never invented."""
    extracted = candidate.get("extracted_contract") or {}
    generated = candidate.get("generated_mm") or {}
    heal = candidate.get("heal") or {}
    final = heal.get("final_contract") or generated.get("contract") or {}
    out = {
        "baseline_requires": extracted.get("requires"),
        "baseline_ensures": extracted.get("ensures"),
        "final_requires": final.get("requires"),
        "final_ensures": final.get("ensures"),
    }
    return out


def risk_tier(candidate: dict) -> tuple[int, str]:
    """B3 ordering — heuristic metadata ordering only."""
    blockers = candidate.get("evidence_blockers") or []
    state = candidate.get("execution_state")
    texts = contract_texts(candidate)
    if state == "operational_error":
        return 4, "operational error — action/consumer-policy failure, never reviewable migration intent"
    if blockers:
        return 1, "blockers present — known manual-design cost: " + "; ".join(str(b)[:80] for b in blockers[:2])
    if is_vacuity_shaped(texts["final_requires"] or texts["baseline_requires"], texts["final_ensures"] or texts["baseline_ensures"]):
        return 3, "vacuity-shaped heuristic — trivially weak contract shape, batchable defer candidate"
    return 2, "substantive contract shape — highest review value per unit effort"


BATCHING_CONTRACT = (
    "B4 decision batching (#685): batches group reviewer attention, never replace judgment — "
    "no auto-decide fast path, every row remains individually visible and individually decidable, "
    "batch membership is mechanical (never reviewer-editable) by clause-delta mode x risk tier, "
    "batch size never exceeds 3; a batch spanning rows whose merged deltas diverge structurally "
    "is flagged rather than hidden, because divergence inside a batch is itself reviewable evidence"
)

BATCH_MAX_SIZE = 3


def form_batches(rows: list[dict]) -> list[dict]:
    """Mechanical batch formation per #685: key = (risk_tier, requires delta mode, ensures
    delta mode). Rows are already tier-sorted; oversized groups split into sequential
    batch units of at most BATCH_MAX_SIZE, never mixing keys. Structural divergence —
    members whose added/removed conjunct sets differ — sets the divergence flag."""
    groups: dict[tuple, list[dict]] = {}
    for row in rows:
        key = (row["risk_tier"], row["requires_delta"]["mode"], row["ensures_delta"]["mode"])
        groups.setdefault(key, []).append(row)
    batches = []
    for key in sorted(groups):
        members = groups[key]
        for chunk_start in range(0, len(members), BATCH_MAX_SIZE):
            chunk = members[chunk_start:chunk_start + BATCH_MAX_SIZE]
            # honest divergence: any two members whose delta shapes differ on either clause
            shapes = []
            for m in chunk:
                shapes.append((
                    tuple(sorted(m["requires_delta"].get("added") or [])),
                    tuple(sorted(m["requires_delta"].get("removed") or [])),
                    tuple(sorted(m["ensures_delta"].get("added") or [])),
                    tuple(sorted(m["ensures_delta"].get("removed") or [])),
                ))
            divergent = len(set(shapes)) > 1
            batches.append({
                "batch_id": f"tier{key[0]}-{key[1]}-{key[2]}-{chunk_start // BATCH_MAX_SIZE + 1}",
                "formation_key": {"risk_tier": key[0], "requires_delta_mode": key[1], "ensures_delta_mode": key[2]},
                "members": [str(m["function_name"]) for m in chunk],
                "divergent": divergent,
                "divergence_meaning": "member deltas differ structurally — generation/translation instability on this batch is itself reviewable evidence" if divergent else None,
            })
    return batches


def build_queue(execution: dict) -> dict:
    if execution.get("schema") != "mumei.migration-execution/v1":
        raise ValueError("migration execution schema must be exactly mumei.migration-execution/v1 — fail closed")
    candidates = execution.get("candidates")
    if not isinstance(candidates, list):
        raise ValueError("candidates missing or malformed — fail closed")
    rows = []
    for cand in candidates:
        if not isinstance(cand, dict):
            continue
        texts = contract_texts(cand)
        tier, tier_reason = risk_tier(cand)
        rows.append({
            "function_name": cand.get("function_name"),
            "execution_state": cand.get("execution_state"),
            "risk_tier": tier,
            "risk_tier_reason": tier_reason,
            "evidence_blockers": cand.get("evidence_blockers") or [],
            "requires_delta": clause_delta(texts["baseline_requires"], texts["final_requires"]),
            "ensures_delta": clause_delta(texts["baseline_ensures"], texts["final_ensures"]),
        })
    rows.sort(key=lambda r: (r["risk_tier"], str(r["function_name"])))
    batches = form_batches(rows)
    return {
        "schema": SCHEMA,
        "boundary": "heuristic metadata ordering + ordering-aid delta views — never correctness, adequacy, defect-detection, approval, or semantic-equivalence evidence; delta review never replaces full-text review, the full clause text is always carried verbatim",
        "tiers": {
            "1": "blockers present — known manual-design cost, review first",
            "2": "substantive contract shape — highest review value",
            "3": "vacuity-shaped heuristic — batchable defer candidates",
            "4": "operational error — never reviewable intent",
        },
        "candidates": rows,
        "counts": {str(t): sum(1 for r in rows if r["risk_tier"] == t) for t in (1, 2, 3, 4)},
        "batches": batches,
        "batching_contract": BATCHING_CONTRACT,
    }


def render_markdown(queue: dict) -> str:
    lines = [
        "# Migration review queue (generated ordering aid)",
        "",
        queue["boundary"],
        "",
    ]
    for row in queue["candidates"]:
        lines.append(f"## tier {row['risk_tier']} — {row['function_name']} ({row['execution_state']})")
        lines.append(f"- ordering reason: {row['risk_tier_reason']}")
        for label, delta in (("requires", row["requires_delta"]), ("ensures", row["ensures_delta"])):
            if delta["mode"] == "conjunct-delta":
                lines.append(f"- {label} delta: +{len(delta['added'])} added conjuncts, -{len(delta['removed'])} removed, {delta.get('unchanged_count', 0)} unchanged")
                for c in delta["added"]:
                    lines.append(f"  - ADDED: `{c}`")
                for c in delta["removed"]:
                    lines.append(f"  - REMOVED: `{c}`")
            else:
                lines.append(f"- {label}: {delta['mode']} — {delta.get('note', 'full-text review required')}")
            if delta.get("final_verbatim"):
                lines.append(f"  - final verbatim: `{delta['final_verbatim']}`")
        lines.append("")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execution", type=Path, required=True)
    parser.add_argument("--output-json", type=Path, required=True)
    parser.add_argument("--output-md", type=Path)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    execution = json.loads(args.execution.read_bytes().decode("utf-8"))
    queue = build_queue(execution)
    args.output_json.write_bytes((json.dumps(queue, indent=2, sort_keys=True) + "\n").encode())
    if args.output_md:
        args.output_md.write_text(render_markdown(queue), encoding="utf-8")
    print(json.dumps({"status": "written", "candidates": len(queue["candidates"]), "counts": queue["counts"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
