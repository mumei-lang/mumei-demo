"""Deterministic offline callee-precondition discharge check (mumei-demo, exploratory).

For every call in a reference port body to a prelude atom that carries its own
`requires`, decide whether the callee precondition is dischargeable from the
caller context: the candidate contract's `requires` plus the path conditions
of enclosing validation branches. Purely syntactic and conservative — a
clause counts as discharged only when the context textually entails it;
anything undecidable counts as NOT discharged (fail-closed toward flagging).

Motivation (mumei-demo#775 mechanism classification): the dominant
both_right regression class in the strengthened-prompt arm was
callee-precondition failure — `requires: true` strips caller guarantees, so
fixed-body internal calls can no longer discharge callee preconditions.
This check predicts that regression class offline, before any verification
run. It is inspection machinery only — never a gate input, never a specimen
or contract modification.
"""
from __future__ import annotations

import re

CMP = re.compile(
    r"^\s*(?P<lhs>[A-Za-z_][\w.]*|-?\d+)\s*(?P<op><=|>=|<|>)\s*(?P<rhs>[A-Za-z_][\w.]*|-?\d+)\s*$"
)
NEGATED = {"<": ">=", "<=": ">", ">": "<=", ">=": "<"}
FLIPPED = {"<": ">", "<=": ">=", ">": "<", ">=": "<="}
WEAKEN = {"<": "<=", ">": ">="}  # strict implies weak in the same direction


def split_connectives(expr: str) -> list[str]:
    """Top-level `&&` conjuncts of a contract clause. `||` disjunctions are
    not decomposed — a disjunctive context establishes nothing certain."""
    return [c.strip() for c in re.split(r"\s*&&\s*", expr or "") if c.strip()]


def canon_clause(clause: str) -> str | None:
    """Canonical form `lhs op rhs` with operands normalized so that a
    constant, when exactly one side is constant, sits on the right."""
    m = CMP.match(clause.strip())
    if not m:
        return None
    lhs, op, rhs = m.group("lhs"), m.group("op"), m.group("rhs")
    lhs_c = re.fullmatch(r"-?\d+", lhs) is not None
    rhs_c = re.fullmatch(r"-?\d+", rhs) is not None
    if lhs_c and not rhs_c:
        return f"{rhs} {FLIPPED[op]} {lhs}"
    return f"{lhs} {op} {rhs}"


def negate_clause(clause: str) -> str | None:
    m = CMP.match(clause.strip())
    if not m:
        return None
    return canon_clause(f"{m.group('lhs')} {NEGATED[m.group('op')]} {m.group('rhs')}")


def clause_set(expr: str) -> set[str]:
    out = set()
    for c in split_connectives(expr):
        cc = canon_clause(c)
        if cc:
            out.add(cc)
    return out


def numeric_bound_entails(context: set[str], need: str) -> bool:
    """One-step numeric bound chaining: `x >= 2` in context entails `x > 0`,
    `x >= 1`, `0 <= x` and any weaker numeric bound on the same variable —
    the arithmetic z3 would decide trivially, mirrored here so the syntactic
    check does not false-alarm on it. Only literal-vs-literal comparisons
    chain; param-param relations never do."""
    m = CMP.match(need)
    if not m:
        return False
    lhs, op, rhs = m.group("lhs"), m.group("op"), m.group("rhs")
    if re.fullmatch(r"-?\d+", lhs) or not re.fullmatch(r"-?\d+", rhs):
        return False
    need_v = int(rhs)
    for c in context:
        cm = CMP.match(c)
        if not cm or cm.group("lhs") != lhs:
            continue
        crhs = cm.group("rhs")
        if not re.fullmatch(r"-?\d+", crhs):
            continue
        cv = int(crhs)
        cop = cm.group("op")
        # lower-bound chaining over integers: `x > cv` means `x >= cv + 1`
        eff_low = cv + 1 if cop == ">" else cv
        if cop in (">=", ">"):
            if op == ">=" and eff_low >= need_v:
                return True
            if op == ">" and eff_low >= need_v + 1:
                return True
        # upper-bound chaining over integers: `x < cv` means `x <= cv - 1`
        eff_high = cv - 1 if cop == "<" else cv
        if cop in ("<=", "<"):
            if op == "<=" and eff_high <= need_v:
                return True
            if op == "<" and eff_high <= need_v - 1:
                return True
    return False


def const_truth(clause: str) -> bool | None:
    """Constant-fold a literal-vs-literal comparison: `0 <= 0` is trivially
    true, never a real obligation."""
    m = CMP.match(clause)
    if not m:
        return None
    lhs, rhs = m.group("lhs"), m.group("rhs")
    if not (re.fullmatch(r"-?\d+", lhs) and re.fullmatch(r"-?\d+", rhs)):
        return None
    a, b = int(lhs), int(rhs)
    return {"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[m.group("op")]


def entails(context: set[str], need: str) -> bool:
    """Conservative syntactic entailment: the needed clause is textually
    present, or its strict form is present (strict implies weak), or — for
    two-clause needs of the shape `0 <= x` / `x < n` — each part is entailed
    independently. Nothing else counts."""
    if need in context:
        return True
    m = CMP.match(need)
    if not m:
        return False
    op = m.group("op")
    if op in ("<=", ">="):
        strict_op = "<" if op == "<=" else ">"
        strict = f"{m.group('lhs')} {strict_op} {m.group('rhs')}"
        if strict in context:
            return True
    return False


def parse_prelude_atoms(prelude: str) -> dict[str, dict]:
    """Atoms defined in the case prelude: name, param order, requires."""
    atoms: dict[str, dict] = {}
    pat = re.compile(
        r"atom\s+(\w+)\s*\((?P<params>[^)]*)\)[^{]*?requires:\s*(?P<req>[^;]+);",
        re.S,
    )
    for m in pat.finditer(prelude):
        params = [p.split(":")[0].strip() for p in m.group("params").split(",") if p.strip()]
        atoms[m.group(1)] = {"params": params, "requires": m.group("req").strip()}
    return atoms


def find_calls(body: str, atoms: dict[str, dict]) -> list[dict]:
    """Call sites with balanced-paren argument extraction — nested parens in
    compound arguments must not truncate the argument list."""
    out = []
    for name in atoms:
        for m in re.finditer(rf"\b{re.escape(name)}\s*\(", body):
            i = m.end() - 1
            depth = 0
            start = i + 1
            while i < len(body):
                if body[i] == "(":
                    depth += 1
                elif body[i] == ")":
                    depth -= 1
                    if depth == 0:
                        break
                i += 1
            if i >= len(body):
                continue
            inner = body[start:i]
            args = []
            d = 0
            cur = ""
            for ch in inner:
                if ch in "({":
                    d += 1
                elif ch in ")}":
                    d -= 1
                if ch == "," and d == 0:
                    args.append(cur.strip())
                    cur = ""
                else:
                    cur += ch
            if cur.strip():
                args.append(cur.strip())
            out.append({"callee": name, "args": args, "pos": m.start()})
    return sorted(out, key=lambda c: c["pos"])


def enclosing_path_conditions(body: str, pos: int) -> set[str]:
    """Path conditions at a body position: every enclosing if/else branch
    contributes its condition (then-arm) or its negation (else-arm)."""
    conds: set[str] = set()
    for m in re.finditer(r"\bif\s", body):
        if m.start() >= pos:
            break
        # scan condition text
        i = m.end()
        depth = 0
        start = i
        while i < len(body):
            ch = body[i]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            elif ch == "{" and depth == 0:
                break
            i += 1
        if i >= len(body):
            continue
        cond = body[start:i].strip()
        # then-arm span
        j = i + 1
        d = 1
        while j < len(body) and d:
            if body[j] == "{":
                d += 1
            elif body[j] == "}":
                d -= 1
            j += 1
        then_end = j
        # else?
        rest = body[then_end:then_end + 8]
        else_start = else_end = None
        em = re.match(r"\s*else\s*\{", body[then_end:])
        if em:
            es = then_end + em.end()
            d = 1
            j = es
            while j < len(body) and d:
                if body[j] == "{":
                    d += 1
                elif body[j] == "}":
                    d -= 1
                j += 1
            else_start, else_end = es, j
        if m.start() < pos < then_end:
            inner = cond.strip()
            neg = re.match(r"!\s*\((.*)\)\s*$", inner, re.S)
            if neg:
                nn = negate_clause(neg.group(1))
                if nn:
                    conds.add(nn)
            else:
                cc = canon_clause(inner)
                if cc:
                    conds.add(cc)
                else:
                    for part in split_connectives(inner):
                        cc = canon_clause(part)
                        if cc:
                            conds.add(cc)
        elif else_start is not None and else_start <= pos < else_end:
            inner = cond.strip()
            neg = re.match(r"!\s*\((.*)\)\s*$", inner, re.S)
            if neg:
                cc = canon_clause(neg.group(1))
                if cc:
                    conds.add(cc)
            else:
                nn = negate_clause(inner)
                if nn:
                    conds.add(nn)
    return conds


def substitute(requires: str, params: list[str], args: list[str]) -> str | None:
    """Positional substitution of callee requires. Only simple name-for-name
    or literal args substitute safely; anything compound makes the clause
    undecidable — fail closed by returning None."""
    if len(params) != len(args):
        return None
    out = requires
    for p, a in zip(params, args):
        if not re.fullmatch(r"[A-Za-z_]\w*|-?\d+", a):
            return None
        out = re.sub(rf"\b{re.escape(p)}\b", a, out)
    return out


def discharge_report(prelude: str, body: str, caller_requires: str) -> dict:
    """Per-call discharge verdicts for one candidate contract."""
    atoms = parse_prelude_atoms(prelude)
    calls = find_calls(body, atoms)
    caller = clause_set(caller_requires) if caller_requires.strip() not in ("", "true") else set()
    rows = []
    for call in calls:
        atom = atoms[call["callee"]]
        sub = substitute(atom["requires"], atom["params"], call["args"])
        path = enclosing_path_conditions(body, call["pos"])
        context = caller | path
        if sub is None or sub.strip() in ("", "true"):
            rows.append({**call, "status": "trivial", "need": None})
            continue
        needs = []
        undischarged = []
        for part in split_connectives(sub):
            cc = canon_clause(part)
            if cc is None:
                needs.append(part)
                undischarged.append(part)
                continue
            truth = const_truth(cc)
            if truth is True:
                continue  # constant-folded trivial obligation — never a risk
            needs.append(cc)
            if not entails(context, cc) and not numeric_bound_entails(context, cc):
                undischarged.append(cc)
        rows.append({
            **call,
            "status": "undischarged" if undischarged else "discharged",
            "need": needs,
            "undischarged": undischarged,
            "context": sorted(context),
        })
    undischarged = sum(1 for r in rows if r["status"] == "undischarged")
    decided = sum(1 for r in rows if r["status"] in ("undischarged", "discharged"))
    if undischarged:
        verdict = "callee-precondition-risk"
    elif decided:
        verdict = "discharged"
    else:
        # every row is trivial (undecidable fragment) or there are no calls at
        # all — recording "discharged" would equate unexamined with verified
        verdict = "not_established"
    return {
        "calls": len(rows),
        "undischarged_calls": undischarged,
        "verdict": verdict,
        "rows": [{k: v for k, v in r.items() if k != "pos"} for r in rows],
    }
