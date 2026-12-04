"""Label-blind equivalent-mutant audit of guard-drop survivors (mumei-demo#554).

Pre-registered protocol: reads the raw measurement artifact, audits every
stable survivor using ONLY the mutant diff, the case body, and the contract —
NEVER the bucket label. This script does not read benchmark outcome labels at
all; the audit artifact carries no bucket labels, and joining outcomes to
labels is a separate mechanical step. Audit outcomes per survivor:
weakness-by-omission / contract-equivalent / inconclusive — inconclusive
stays visible, never resolved in the favorable direction.

Equivalence probe (pre-registered input shape): a dropped guard disjunct or
conjunct preserves semantics iff the surviving body context logically entails
the dropped clause. Mechanically: collect the surviving comparisons in the
mutated body as context C and the dropped clause D; the mutation is
contract-equivalent if (C AND NOT D) is UNSAT over the visible constraints.
Probe construction uses z3 via a simple translation of the integer
comparisons; rows the probe cannot handle (nonlinear arithmetic, unparseable
context, solver timeout, unmapped variables) are inconclusive — fail closed.
Where the probe is inconclusive an AGENT-authored rationale may be recorded;
it is externally inspectable hand-authored text, never human-reviewed.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_contract_bench as cb  # noqa: E402
import measure_defect_directed_mutation as dd  # noqa: E402

SCHEMA = "mumei-demo.guarddrop-equivalence-audit/v0"
CMP = dd.CMP
GUARD_PAIR = dd.GUARD_PAIR
PROVE_TIMEOUT_MS = 10000


def _parse_comparison(text: str):
    m = re.match(rf"^\s*(?P<l>{dd.OPERAND})\s*(?P<op><=|>=|==|!=|<|>)\s*(?P<r>{dd.OPERAND})\s*$", text)
    if not m:
        return None
    return m.group("l"), m.group("op"), m.group("r")


def z3_implication_probe(context_clauses: list[str], dropped_clause: str, connector: str) -> dict:
    """Pre-registered probe: is (context AND NOT dropped) unsat?

    For a dropped CONJUNCT (a && b -> a): semantics preserved iff a implies b,
    i.e. (a AND NOT b) unsat with context = surviving conjuncts.
    For a dropped DISJUNCT (a || b -> a): dropping a disjunct STRENGTHENS the
    guard, which never preserves semantics of an omission defect — the probe
    still runs uniformly: semantics preserved iff the mutated expression is
    logically equivalent, approximated by (surviving AND NOT dropped-disjunct-
    weakened) shape. Rows the translation cannot handle are inconclusive.
    """
    try:
        import z3  # type: ignore
    except ImportError:
        return {"probe": "unavailable", "outcome": "inconclusive", "reason": "z3 python bindings unavailable — fail closed"}

    def operand(term, env):
        term = term.strip()
        if term.isdigit():
            return z3.IntVal(int(term))
        name = term.split(".")[-1]
        if not re.match(r"^[A-Za-z_]\w*$", name):
            raise ValueError(f"unmapped operand {term!r}")
        if name not in env:
            env[name] = z3.Int(name)
        return env[name]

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
    except ValueError as exc:
        return {"probe": "unconstructible", "outcome": "inconclusive", "reason": f"{exc} — fail closed"}

    solver = z3.Solver()
    solver.set("timeout", PROVE_TIMEOUT_MS)
    if connector == "||":
        # disjunct drop `a || b` -> `a`: equivalent iff the DROPPED disjunct
        # implies the kept one (then a||b collapses to a) — probe unsat of
        # (dropped AND NOT kept). testing the converse direction would
        # misclassify equivalence
        solver.add(drop)
        if len(ctx) == 1:
            solver.add(z3.Not(ctx[0]))
        if len(ctx) > 1:
            # multi-clause context is only sound for conjuncts — fail closed
            return {"probe": "unconstructible", "outcome": "inconclusive", "reason": "disjunct probe with multi-clause context is not sound — fail closed"}
    else:
        # conjunct drop `a && b` -> `a`: equivalent iff the kept conjunct
        # entails the dropped one — probe unsat of (kept AND NOT dropped)
        for c in ctx:
            solver.add(c)
        solver.add(z3.Not(drop))
    try:
        res = solver.check()
    except z3.Z3Exception as exc:
        return {"probe": "solver_error", "outcome": "inconclusive", "reason": f"{type(exc).__name__} — fail closed"}
    if res == z3.unsat:
        return {"probe": "unsat", "outcome": "contract-equivalent", "reason": "surviving context entails the dropped clause — the drop preserves semantics"}
    if res == z3.sat:
        return {"probe": "sat", "outcome": "weakness-by-omission", "reason": "a counterexample exists where the dropped clause matters — the contract genuinely fails to distinguish"}
    return {"probe": "unknown", "outcome": "inconclusive", "reason": "solver returned unknown — fail closed"}


def audit(measurement_path: Path, cases: list[dict]) -> dict:
    try:
        doc = json.loads(measurement_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"schema": SCHEMA, "status": "not_established", "reason": f"measurement artifact unreadable: {exc}"}
    if doc.get("schema") != "mumei-demo.guarddrop-full-cohort-measurement/v0":
        return {"schema": SCHEMA, "status": "not_established", "reason": "measurement schema mismatch — fail closed"}
    bench_by_id = {c["id"]: c for c in cases}
    audits = []
    for entry in doc.get("cases") or []:
        if entry.get("status") != "measured":
            continue
        case_id = entry["id"]
        bc = bench_by_id.get(case_id)
        if bc is None:
            continue
        # the audit sees structure only — never any label input
        for row in entry.get("rows") or []:
            if row.get("outcome") != "survived":
                continue
            if row.get("stability") != "stable":
                audits.append({
                    "case_id": case_id, "mutant": row.get("mutant"), "op": row.get("op"),
                    "outcome": "inconclusive", "probe": "not_applicable",
                    "reason": "unstable survivor — pre-registered fail-closed, never weakness or equivalence",
                })
                continue
            # reconstruct body and extract the dropped clause mechanically
            # from the recorded replacement span — no labels involved
            body = cb.split_port(bc["ports"]["fixed"], bc["atom"])[2]
            mutated_text = body[: row["at"]] + row["replacement"] + body[row["end"]:]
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
            if connector == "&&":
                # dropped conjunct: semantics preserved iff surviving context entails dropped
                context = [c.strip() for c in re.findall(CMP, mutated_text) if c.strip() != dropped][:6]
                context = [kept] + [c for c in context if c != kept]
            else:
                context = [kept]
            probe = z3_implication_probe(context, dropped, connector)
            audits.append({
                "case_id": case_id,
                "mutant": row.get("mutant"),
                "op": row.get("op"),
                "at": row.get("at"),
                "dropped_clause": dropped,
                "kept_clause": kept,
                "connector": connector,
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
            "audit decisions use only mutant diffs, bodies, and contracts — never benchmark outcome labels; "
            "written rationales where present are AGENT-authored, externally inspectable, never human-reviewed; "
            "inconclusive outcomes fail closed, never favorable"
        ),
        "survivor_audit": audits,
    }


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
    result = audit(args.measurement, cases)
    text = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
