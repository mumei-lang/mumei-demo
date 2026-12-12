"""Report-only negative-domain mutation-sensitivity measurement (mumei-demo#747).

Pre-registered additive operator family measuring the complement of the
within-domain slices: behavior OUTSIDE the domain the contract chooses to
cover. Operators are fixed by docs/analysis/2026-12-06-negative-domain-mutation
-operators-preregistration.md before implementation and derive from reference
port body structure only — never from outcome labels.

Operator interpretation decision (recorded at implementation, before any
measurement): the pre-registration's operator signs are illustrative; the
semantic anchors are its parenthetical examples ("negative-input rejection").
Classification is therefore by what a validation clause ENFORCES, not by the
sign appearing in the rejection condition: rejecting `x <= C`/`x < C` enforces
a lower bound (input must exceed C), rejecting `x >= C`/`x > C` enforces an
upper bound. This interpretation is structural and outcome-blind exactly as
the pre-registration requires.

Finite mutation survival is contract-sensitivity evidence only — never semantic
equivalence, correctness, extraction fidelity, business adequacy, or a CI gate.
Benchmark outcome labels are digest-pinned inputs, never recomputed or re-judged.
Invalid/timeout mutants count in neither killed nor survived denominators.
Cases without matching validation structure are inapplicable, never kills.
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
import measure_defect_directed_mutation as dd  # noqa: E402
import measure_llm_contract_mutation_survival as first_order  # noqa: E402
import port_fidelity  # noqa: E402
import run_contract_bench as cb  # noqa: E402

SCHEMA = "mumei-demo.negative-domain-mutation-sensitivity/v0"
RESULTS = first_order.RESULTS

CLAUSE = re.compile(
    r"(?P<name>[A-Za-z_][\w.]*)\s*(?P<op><=|>=|<|>)\s*(?P<const>-?\d+)"
)
CONN = re.compile(r"\s*(&&|\|\|)\s*")


def scan_if_else(body: str, start: int) -> dict | None:
    """Parse `if COND { THEN } else { REST }` at the position of `if`.
    Returns span information or None when the shape does not match."""
    m = re.match(r"if\s+", body[start:])
    if not m:
        return None
    i = start + m.end()
    j = body.find("{", i)
    if j < 0:
        return None
    cond = body[i:j].strip()
    depth, k = 0, j
    while k < len(body):
        if body[k] == "{":
            depth += 1
        elif body[k] == "}":
            depth -= 1
            if depth == 0:
                break
        k += 1
    if depth != 0:
        return None
    then = body[j + 1:k]
    rest = body[k + 1:]
    em = re.match(r"\s*else\s*\{", rest)
    elsebody, endif = None, k + 1
    if em:
        j2 = k + 1 + em.end() - 1
        depth, k2 = 0, j2
        while k2 < len(body):
            if body[k2] == "{":
                depth += 1
            elif body[k2] == "}":
                depth -= 1
                if depth == 0:
                    break
            k2 += 1
        if depth == 0:
            elsebody = body[j2 + 1:k2]
            endif = k2 + 1
    return {"if_start": start, "cond_start": i, "cond_end": j,
            "cond": cond, "then": then, "else": elsebody, "end": endif}


def validation_branches(body: str) -> list[dict]:
    """If/else branches that reject out-of-domain input. Two shapes exist in
    the reference ports: rejection in the then-payload (`if bad { ok: false }`)
    where the condition is written in rejection form, and rejection in the
    else-payload (`if good { happy } else { ok: false }`) where the condition
    is written in acceptance form — exactly the semantics of an explicit
    leading negation `!(...)`. `polarity` records which form the clauses are
    in: acceptance-form clauses enforce flipped bounds and widen in the
    flipped direction."""
    out = []
    for m in re.finditer(r"\bif\s", body):
        r = scan_if_else(body, m.start())
        if not r or r["else"] is None:
            continue
        if "ok: false" in (r["then"] or ""):
            polarity = "rejection"
            r["happy"] = r["else"]
        elif "ok: false" in (r["else"] or ""):
            polarity = "acceptance"
            r["happy"] = r["then"]
        else:
            continue
        cond = r["cond"]
        inner_start, inner_end = r["cond_start"], r["cond_end"]
        neg = re.match(r"!\s*\(", cond)
        if neg and cond.rstrip().endswith(")"):
            # strip the negation wrapper: clause positions shift into the
            # inner text, and the form flips (negated acceptance is
            # rejection semantics over acceptance-form clauses)
            open_at = cond.index("(", neg.start())
            inner = cond[open_at + 1:cond.rindex(")")]
            lead = len(inner) - len(inner.lstrip())
            trail = len(inner.rstrip())
            inner_start = r["cond_start"] + open_at + 1 + lead
            inner_end = r["cond_start"] + open_at + 1 + trail
            r["cond"] = inner.strip()
            polarity = "acceptance" if polarity == "rejection" else "rejection"
        r["polarity"] = polarity
        r["clause_start"], r["clause_end"] = inner_start, inner_end
        out.append(r)
    return out


def clause_enforcement(clause: str) -> str | None:
    """What a rejection clause enforces: rejecting small values enforces a
    lower bound, rejecting large values an upper bound. None when the clause
    is not a simple name-vs-constant comparison."""
    m = CLAUSE.fullmatch(clause.strip())
    if not m:
        return None
    op = m.group("op")
    if op in ("<=", "<"):
        return "lower"
    return "upper"


def negative_domain_mutants(body: str) -> list[dict]:
    """The four pre-registered operators, applied to validation branches only.
    Proof annotations and non-validation code are never mutation targets."""
    out: list[dict] = []
    seen: set[tuple[str, str]] = set()

    def add(op: str, start: int, end: int, replacement: str, note: str) -> None:
        # dedupe within an operator family only: when two families converge on
        # the same mutant text (single-clause bound validation — removing the
        # clause IS removing the rejection path), each family keeps its own
        # row so per-operator attribution stays semantically exact rather
        # than one family silently swallowing the other.
        text = body[:start] + replacement + body[end:]
        if text == body or (op, text) in seen:
            return
        seen.add((op, text))
        out.append({"op": op, "at": start, "end": end, "replacement": replacement, "description": note})

    for br in validation_branches(body):
        cond = br["cond"]
        cond_start, cond_end = br["clause_start"], br["clause_end"]
        acceptance = br["polarity"] == "acceptance"
        clauses = CONN.split(cond)
        comparisons = [c for c in clauses if CLAUSE.fullmatch(c.strip())]
        enforced = {}
        for c in comparisons:
            kind = clause_enforcement(c)
            if kind is not None and acceptance:
                kind = "upper" if kind == "lower" else "lower"
            enforced[c.strip()] = kind

        # fall-through target is whichever payload is NOT the rejection —
        # tracked at branch detection, independent of clause polarity: a
        # negated acceptance condition (`!(good) { reject }`) flips clause
        # semantics but the happy payload still sits in the else arm;
        # keying the substitution off clause polarity would make the mutant
        # reject every input rather than none
        happy = br["happy"]
        # drop-lower-bound / drop-upper-bound: remove one enforcing clause.
        # Multi-clause conditions drop the clause plus one connective; a
        # single-clause condition degenerates to whole-branch removal —
        # the fall-through the pre-registration describes.
        for clause, kind in enforced.items():
            op_name = f"drop-{kind}-bound"
            if len(comparisons) > 1:
                idx = clauses.index(next(c for c in clauses if c.strip() == clause))
                # remove clause with a neighboring connective
                if idx + 1 < len(clauses) and CONN.fullmatch(clauses[idx + 1]):
                    new_cond = "".join(clauses[:idx] + clauses[idx + 2:])
                elif idx - 1 >= 0 and CONN.fullmatch(clauses[idx - 1]):
                    new_cond = "".join(clauses[:idx - 1] + clauses[idx + 1:])
                else:
                    continue
                if not new_cond.strip():
                    continue
                add(op_name, cond_start, cond_end, " " + new_cond.strip() + " ",
                    f"{op_name}: drop clause '{clause}' from validation condition")
            else:
                replacement = happy
                add(op_name, br["if_start"], br["end"], replacement,
                    f"{op_name}: single-clause validation branch '{clause}' removed — falls through to happy path")

        # widen-bound: shift the constant one unit in the direction that
        # shrinks the rejected region (rejection becomes weaker).
        for cm in CLAUSE.finditer(cond):
            kind = clause_enforcement(cm.group(0))
            if kind is None:
                continue
            value = int(cm.group("const"))
            down = cm.group("op") in ("<=", "<")
            if acceptance:
                down = not down
            shifted = value - 1 if down else value + 1
            abs_start = cond_start + cm.start("const")
            abs_end = cond_start + cm.end("const")
            add("widen-bound", abs_start, abs_end, str(shifted),
                f"widen-bound: constant {value} -> {shifted} (weaker rejection)")

        # drop-rejection-path: remove the entire validation branch — execution
        # falls through to the happy path for out-of-domain input.
        add("drop-rejection-path", br["if_start"], br["end"], happy,
            f"drop-rejection-path: validation branch '{cond[:40]}' removed — falls through to happy path")
    return out


def implication_antecedents(ensures: str) -> list[str]:
    """Antecedents of implication-form ensures clauses (`g => P`), the
    syntactic position the implication-shifted exclusion mechanism lives in:
    correctness conditionalized on `g`, vacuous wherever `g` is false.
    Both parenthesized antecedents (`(g) => P`) and bare antecedents nested
    in a parenthesized clause (`(g => P)`) are captured — the same exclusion
    mechanism with different surface bracketing. Purely structural, outcome-
    blind."""
    out: list[str] = []
    for m in re.finditer(r"=>", ensures):
        i = m.start() - 1
        while i >= 0 and ensures[i] == " ":
            i -= 1
        if i < 0:
            continue
        if ensures[i] == ")":
            depth = 0
            j = i
            while j >= 0:
                if ensures[j] == ")":
                    depth += 1
                elif ensures[j] == "(":
                    depth -= 1
                    if depth == 0:
                        break
                j -= 1
            guard = ensures[j + 1:i].strip() if j >= 0 and depth == 0 else ""
        else:
            j = i
            while j >= 0 and ensures[j] not in "(&|":
                j -= 1
            guard = ensures[j + 1:i + 1].strip()
        # output-conditional implications (`result.ok => …`) are not input-
        # domain exclusion: they conditionalize on the outcome, and their
        # vacuous region is the rejection path where the happy payload is
        # unreachable by construction — including them would measure
        # reachability noise, never input-space vacuity
        if guard and "result" not in guard and guard not in out:
            out.append(guard)
    return out


def _corrupt_first_literal(text: str) -> str | None:
    """Minimal type-plausible corruption of a payload expression: shift the
    first integer literal by +1, else flip the first boolean literal. None
    when nothing corruptible exists — the mutant is then never generated."""
    m = re.search(r"(?<![\w.\d])(\d+)(?![\w.\d])", text)
    if m:
        return text[: m.start(1)] + str(int(m.group(1)) + 1) + text[m.end(1):]
    m = re.search(r"\b(true|false)\b", text)
    if m:
        flipped = "false" if m.group(1) == "true" else "true"
        return text[: m.start(1)] + flipped + text[m.end(1):]
    return None


def antecedent_vacuity_mutants(body: str, ensures: str) -> list[dict]:
    """Guard-targeted corruption mutants. For each ensures implication
    antecedent `g` and each validation branch happy payload `H`, the mutant
    rewrites `H` into `if (g) { H } else { Hc }` where `Hc` corrupts one
    literal: correct behavior wherever the contract's promise holds, wrong
    behavior only inside the antecedent-excluded region. A contract whose
    ensures is vacuous there cannot kill it; unconditional coverage can.

    Reachability caveat (honest operator boundary): when the body's own
    validation already rejects every `g`-false input, the corrupted arm is
    unreachable and the mutant survives trivially regardless of the contract
    — a surviving row is therefore vacuity evidence only when the exclusion
    is genuine, and survival counts here are upper bounds. This is reported,
    never hidden.
    """
    guards = implication_antecedents(ensures)
    if not guards:
        return []
    out: list[dict] = []
    seen: set[str] = set()
    for br in validation_branches(body):
        happy = br.get("happy")
        if not happy or not happy.strip():
            continue
        corrupted = _corrupt_first_literal(happy)
        if corrupted is None:
            continue
        # happy payload span: it is the then- or else-arm content; locate it
        # inside the branch text. scan_if_else exposes payload text only, so
        # the span is recovered by searching the branch body region.
        branch_text = body[br["if_start"]:br["end"]]
        rel = branch_text.find(happy)
        if rel < 0:
            continue
        h_start = br["if_start"] + rel
        h_end = h_start + len(happy)
        for guard in guards:
            replacement = f"if ({guard}) {{{happy}}} else {{{corrupted}}}"
            text = body[:h_start] + replacement + body[h_end:]
            if text in seen:
                continue
            seen.add(text)
            out.append({
                "op": "antecedent-vacuity",
                "at": h_start,
                "end": h_end,
                "replacement": replacement,
                "description": f"antecedent-vacuity: corrupt happy payload where guard '{guard[:40]}' is false",
            })
    return out


def measure_case(case_bench: dict, outcome_case: dict, mumei_bin: str, timeout: int, max_mutants: int, workdir_root: Path) -> dict:
    requires = outcome_case.get("contract", {}).get("requires")
    ensures = outcome_case.get("contract", {}).get("ensures")
    case_id = outcome_case.get("id")
    if not requires or not ensures:
        return {"id": case_id, "status": "not_established", "reason": "missing contract source — fails closed"}
    header = cb.contract_header(case_bench, requires, ensures)
    body = cb.split_port(case_bench["ports"]["fixed"], case_bench["atom"])[2]
    negative = negative_domain_mutants(body)
    vacuity = antecedent_vacuity_mutants(body, ensures)
    # round-robin interleave across operator families before truncation:
    # concatenating families in fixed order would let the per-case cap
    # silently starve whichever family sorts last, producing absent rows
    # indistinguishable from structural inapplicability
    mutants: list[dict] = []
    pools = [negative, vacuity]
    while any(pools):
        for pool in pools:
            if pool:
                mutants.append(pool.pop(0))
    coverage_note = None
    truncated = False
    if len(mutants) > max_mutants:
        mutants = mutants[:max_mutants]
        truncated = True
        coverage_note = f"mutation coverage truncated to first {max_mutants} mutants — incomplete coverage is explicit"
    domain_rows = port_fidelity.domain_shrinking_evidence(requires, ensures)
    base = {
        "id": case_id,
        "outcome_bucket": first_order.outcome_bucket(outcome_case),
        "domain_shrinking_rows": len(domain_rows),
    }
    if not mutants:
        return {**base, "status": "inapplicable",
                "reason": "no negative-domain validation structure in reference body — inapplicable, never a kill"}

    def run_one(indexed) -> dict:
        index, mutant = indexed
        # index-keyed workdir: distinct clauses of one condition share both the
        # operator name and the replacement span start, so position-keyed dirs
        # collide and parallel verifies overwrite each other's mutant file
        wdir = workdir_root / f"{case_id}-{index}"
        wdir.mkdir(parents=True, exist_ok=True)
        mutated = body[: mutant["at"]] + mutant["replacement"] + body[mutant["end"]:]
        spec = case_bench["prelude"] + header + mutated
        verdict = dd.verify_text_correct(mumei_bin, spec, timeout, wdir)
        return {"op": mutant["op"], "mutant": mutant["description"],
                "outcome": verdict["outcome"], "reason": verdict.get("reason")}

    with ThreadPoolExecutor(max_workers=8) as pool:
        rows = list(pool.map(run_one, enumerate(mutants)))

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
        **base,
        "vacuity_control": (outcome_case.get("vacuity_control") or {}).get("outcome", "not_established"),
        "status": "measured" if denominator else "not_established",
        "killed": killed, "survived": survived, "invalid": invalid, "timeouts": timeout_count,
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
    selected, coverage = dd.select_cohort(by_id)
    measured = []
    with tempfile.TemporaryDirectory(prefix="negative-domain-") as tmp:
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
        agg = buckets.setdefault(bucket, {"cases": 0, "measured": 0, "inapplicable": 0, "killed": 0, "survived": 0, "invalid": 0, "scores": []})
        agg["cases"] += 1
        if entry.get("status") == "inapplicable":
            agg["inapplicable"] += 1
        if entry.get("rows"):
            agg["killed"] += entry["killed"]
            agg["survived"] += entry["survived"]
            agg["invalid"] += entry["invalid"]
        if entry.get("status") == "measured":
            agg["measured"] += 1
            agg["scores"].append(entry["mutation_score"])
    separation = {}
    for bucket, agg in buckets.items():
        scores = agg.pop("scores")
        separation[bucket] = {**agg, "mean_mutation_score": (sum(scores) / len(scores)) if scores else None}

    # pre-registered hypothesis: contracts WITH domain-shrinking evidence rows
    # show LOWER boundary-mutation kill rates than contracts without — finite
    # sensitivity evidence for the rows' discriminating power, reportable
    # either way, never a failure.
    with_rows = [e for e in measured if e.get("status") == "measured" and e.get("domain_shrinking_rows")]
    without_rows = [e for e in measured if e.get("status") == "measured" and not e.get("domain_shrinking_rows")]

    def mean_score(entries):
        scores = [e["mutation_score"] for e in entries if e.get("mutation_score") is not None]
        return (sum(scores) / len(scores)) if scores else None

    hypothesis = {
        "with_domain_shrinking_rows": {"measured_cases": len(with_rows), "mean_mutation_score": mean_score(with_rows)},
        "without_domain_shrinking_rows": {"measured_cases": len(without_rows), "mean_mutation_score": mean_score(without_rows)},
    }
    return {
        "schema": SCHEMA,
        "status": "measured",
        "report_only": True,
        "benchmark_digest": first_order.source_digest(results_path),
        "preregistration": "docs/analysis/2026-12-06-negative-domain-mutation-operators-preregistration.md",
        "operators": ["drop-lower-bound", "drop-upper-bound", "widen-bound", "drop-rejection-path", "antecedent-vacuity"],
        "limits": {"max_mutants_per_case": max_mutants, "verify_timeout_seconds": timeout, "parallel_workers": 8},
        "cohort_coverage": coverage,
        "trust_boundary": (
            "finite mutation survival is contract-sensitivity evidence only — not semantic equivalence, "
            "correctness, extraction fidelity, business adequacy, or a CI gate; benchmark outcome labels "
            "are digest-pinned inputs, never recomputed or re-judged; invalid/timeout mutants count in "
            "neither denominator; cases without validation structure are inapplicable, never kills"
        ),
        "bucket_separation": separation,
        "hypothesis_evaluation": hypothesis,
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
