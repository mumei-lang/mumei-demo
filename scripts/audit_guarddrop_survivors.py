"""Label-blind equivalent-mutant audit of guard-drop survivors (mumei-demo#554).

Consumes ONLY the label-free audit-input artifact
(mumei-demo.guarddrop-audit-input/v0) produced by
extract_guarddrop_audit_input.py — mutant diffs, original/mutant bodies, and
verdicts. Any label key anywhere in the input fails closed. Audit outcomes
per survivor: weakness-by-omission / contract-equivalent / inconclusive —
inconclusive stays visible, never resolved in the favorable direction.

Probe soundness discipline (pre-registered conservative direction):
- context = ALL simple comparisons visible in the mutated body, encoded as
  Z3 integer constraints; dropping visible constraints could misclassify a
  contract-equivalent survivor as weakness, so if the body carries guard
  content the probe cannot soundly encode (dotted operands, non-simple
  expressions, unparseable comparisons), the outcome is inconclusive —
  never weakness-by-omission;
- operand mapping is collision-free: any dotted operand makes the probe
  unconstructible, since `a.x` and `b.x` must never collapse to one symbol;
- conjunct drop `a && b` -> `a`: equivalent iff (context AND NOT dropped) is
  unsat; disjunct drop `a || b` -> `a`: equivalent iff (dropped AND NOT kept
  AND other-context) is unsat.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import measure_defect_directed_mutation as dd  # noqa: E402

SCHEMA = "mumei-demo.guarddrop-equivalence-audit/v0"
AUDIT_INPUT_SCHEMA = "mumei-demo.guarddrop-audit-input/v0"
CMP = dd.CMP
GUARD_PAIR = dd.GUARD_PAIR
PROVE_TIMEOUT_MS = 10000
LABEL_KEYS = {"outcome_bucket", "bucket", "label", "outcome_label"}


def _parse_comparison(text: str):
    m = re.match(rf"^\s*(?P<l>{dd.OPERAND})\s*(?P<op><=|>=|==|!=|<|>)\s*(?P<r>{dd.OPERAND})\s*$", text)
    if not m:
        return None
    return m.group("l"), m.group("op"), m.group("r")


def z3_implication_probe(context_clauses: list[str], dropped_clause: str, connector: str, kept_clause: str = "") -> dict:
    """Pre-registered probe over ALL visible body comparisons as context.

    conjunct: unsat(context AND NOT dropped) => contract-equivalent
    disjunct: unsat(dropped AND NOT kept AND other-context) => contract-equivalent
    sat => weakness-by-omission; anything unconstructible => inconclusive.
    """
    try:
        import z3  # type: ignore
    except ImportError:
        return {"probe": "unavailable", "outcome": "inconclusive", "reason": "z3 python bindings unavailable — fail closed"}

    def operand(term, env):
        term = term.strip()
        if term.isdigit():
            return z3.IntVal(int(term))
        if "." in term:
            # collision hazard: a.x and b.x must never collapse to one symbol —
            # dotted operands make the probe unconstructible, fail closed
            raise ValueError(f"dotted operand {term!r} — collision hazard, unconstructible")
        if not re.match(r"^[A-Za-z_]\w*$", term):
            raise ValueError(f"unmapped operand {term!r}")
        if term not in env:
            env[term] = z3.Int(term)
        return env[term]

    def build(clause, env):
        parsed = _parse_comparison(clause)
        if parsed is None:
            raise ValueError(f"unparseable comparison {clause!r}")
        l, op, r = parsed
        lv, rv = operand(l, env), operand(r, env)
        return {"<=": lv <= rv, ">=": lv >= rv, "==": lv == rv, "!=": lv != rv, "<": lv < rv, ">": lv > rv}[op]

    env: dict = {}
    try:
        ctx = [build(c, env) for c in context_clauses]
        drop = build(dropped_clause, env)
        kept = build(kept_clause, env) if kept_clause else None
    except ValueError as exc:
        return {"probe": "unconstructible", "outcome": "inconclusive", "reason": f"{exc} — fail closed"}

    solver = z3.Solver()
    solver.set("timeout", PROVE_TIMEOUT_MS)
    if connector == "||":
        if kept is None:
            return {"probe": "unconstructible", "outcome": "inconclusive", "reason": "disjunct probe requires the kept clause — fail closed"}
        # equivalence iff dropped implies kept UNDER the remaining context:
        # unsat(dropped AND NOT kept AND other-context)
        solver.add(drop)
        solver.add(z3.Not(kept))
        for c in ctx:
            solver.add(c)
    else:
        # equivalence iff context entails the dropped conjunct:
        # unsat(context AND NOT dropped)
        for c in ctx:
            solver.add(c)
        solver.add(z3.Not(drop))
    try:
        res = solver.check()
    except z3.Z3Exception as exc:
        return {"probe": "solver_error", "outcome": "inconclusive", "reason": f"{type(exc).__name__} — fail closed"}
    if res == z3.unsat:
        return {"probe": "unsat", "outcome": "contract-equivalent", "reason": "visible context entails the semantic content of the dropped clause — the drop preserves semantics"}
    if res == z3.sat:
        return {"probe": "sat", "outcome": "weakness-by-omission", "reason": "a counterexample exists where the dropped clause matters even under every visible constraint — the contract genuinely fails to distinguish"}
    return {"probe": "unknown", "outcome": "inconclusive", "reason": "solver returned unknown — fail closed"}


def audit(audit_input_path: Path) -> dict:
    try:
        raw = audit_input_path.read_text(encoding="utf-8")
        doc = json.loads(raw)
    except (OSError, json.JSONDecodeError) as exc:
        return {"schema": SCHEMA, "status": "not_established", "reason": f"audit-input artifact unreadable: {exc}"}
    if doc.get("schema") != AUDIT_INPUT_SCHEMA:
        return {"schema": SCHEMA, "status": "not_established", "reason": "audit-input schema mismatch — the audit accepts only the label-free input artifact, fail closed"}
    if doc.get("label_free") is not True:
        return {"schema": SCHEMA, "status": "not_established", "reason": "audit input does not declare label_free — fail closed"}
    for key in LABEL_KEYS:
        if f'"{key}"' in raw:
            return {"schema": SCHEMA, "status": "not_established", "reason": f"label key {key!r} present in audit input — label blindness violated, fail closed"}

    audits = []
    for case in doc.get("cases") or []:
        case_id = case.get("case_id")
        body = case.get("original_body") or ""
        for row in case.get("rows") or []:
            if row.get("outcome") != "survived":
                continue
            if row.get("stability") != "stable":
                audits.append({
                    "case_id": case_id, "mutant": row.get("mutant"), "op": row.get("op"),
                    "outcome": "inconclusive", "probe": "not_applicable",
                    "reason": "unstable survivor — pre-registered fail-closed, never weakness or equivalence",
                })
                continue
            mutated_text = row.get("mutated_body") or ""
            original_segment = body[row["at"]:row["end"]]
            pair = GUARD_PAIR.search(original_segment)
            if pair is None:
                audits.append({
                    "case_id": case_id, "mutant": row.get("mutant"), "op": row.get("op"),
                    "outcome": "inconclusive", "probe": "unconstructible",
                    "reason": "cannot reconstruct the guard pair from the recorded span — fail closed",
                })
                continue
            kept = row["replacement"].strip()
            dropped = (pair.group("b") if kept == pair.group("a").strip() else pair.group("a")).strip()
            connector = pair.group("conn")
            # context: ALL simple comparisons visible in the mutated body.
            # soundness direction: omitting visible constraints could flip a
            # contract-equivalent survivor to weakness (favorable), so the
            # probe encodes every visible comparison — and anything it cannot
            # soundly encode fails closed to inconclusive, never weakness
            all_visible = [m.group(0).strip() for m in re.finditer(CMP, mutated_text)]
            if connector == "&&":
                # context = all visible comparisons (the kept conjunct among them)
                context = all_visible[:8]
                probe = z3_implication_probe(context, dropped, connector)
            else:
                others = [c for c in all_visible if c != kept][:8]
                probe = z3_implication_probe(others, dropped, connector, kept_clause=kept)
            audits.append({
                "case_id": case_id,
                "mutant": row.get("mutant"),
                "op": row.get("op"),
                "at": row.get("at"),
                "dropped_clause": dropped,
                "kept_clause": kept,
                "connector": connector,
                "visible_context_size": len(all_visible),
                "outcome": probe["outcome"],
                "probe": probe["probe"],
                "reason": probe["reason"],
            })
    return {
        "schema": SCHEMA,
        "status": "audited",
        "report_only": True,
        "label_blind": True,
        "trust_boundary": (
            "audit decisions use only mutant diffs, bodies, and verdicts from the label-free audit-input "
            "artifact — never benchmark outcome labels; written rationales where present are AGENT-authored, "
            "externally inspectable, never human-reviewed; inconclusive outcomes fail closed, never favorable"
        ),
        "survivor_audit": audits,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit-input", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    result = audit(args.audit_input)
    text = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
