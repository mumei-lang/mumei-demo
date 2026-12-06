"""Deterministic offline lint for implication-shifted domain exclusion.

Detects the mechanism classified in
docs/analysis/2026-12-06-mechanism-classification.md: correctness-relevant
ensures content conditionalized behind input-domain implication antecedents
that exclude input regions the requires clause does not exclude. The
contract no longer rejects those inputs up front; it conditionalizes the
promise instead, and the defect region survives as vacuous coverage.

Purely syntactic and deterministic: no LLM, no solver, no measurement.
Honest boundary of the syntactic entailment check: `requires |= g` is
approximated by conjunct-set inclusion after canonicalization. Semantic
entailment through non-identical syntax (e.g. requires `x > 0` entailing
antecedent `x >= 1` over integers) is NOT recognized, so the lint may
over-fire in those cases — the conservative direction, disclosed in every
report. Under-firing is not possible for the structural classes below:
any input-domain antecedent not textually covered by requires is flagged.
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path

# --------------------------------------------------------------------------
# tokenizer / parser for the contract expression language
# --------------------------------------------------------------------------

TOKEN_SPEC = [
    ("ws", r"\s+"),
    ("implies", r"=>"),
    ("and", r"&&"),
    ("or", r"\|\|"),
    ("eq", r"=="),
    ("ne", r"!="),
    ("le", r"<="),
    ("ge", r">="),
    ("lt", r"<"),
    ("gt", r">"),
    ("not", r"!"),
    ("lparen", r"\("),
    ("rparen", r"\)"),
    ("plus", r"\+"),
    ("minus", r"-"),
    ("mul", r"\*"),
    ("div", r"/"),
    ("mod", r"%"),
    ("num", r"\d+"),
    ("ident", r"[A-Za-z_][A-Za-z0-9_.]*"),
]
TOKEN_RE = re.compile("|".join(f"(?P<{name}>{pat})" for name, pat in TOKEN_SPEC))


@dataclass
class Tok:
    kind: str
    text: str


def tokenize(text: str) -> list[Tok]:
    out: list[Tok] = []
    pos = 0
    while pos < len(text):
        m = TOKEN_RE.match(text, pos)
        if not m:
            raise ValueError(f"tokenize error at {pos}: {text[pos:pos+20]!r}")
        pos = m.end()
        kind = m.lastgroup
        if kind == "ws":
            continue
        out.append(Tok(kind, m.group()))
    out.append(Tok("eof", ""))
    return out


# AST nodes are tuples: (op, *children) or ("num", text) or ("ident", name)

def parse_expr(tokens: list[Tok], pos: int = 0):
    """Recursive descent, precedence low to high:
    implies (right) < or < and < equality < relational < additive < multiplicative < unary < atom
    """
    node, pos = parse_implies(tokens, pos)
    if tokens[pos].kind != "eof":
        raise ValueError(f"trailing tokens at {pos}: {tokens[pos].text!r}")
    return node


def parse_implies(tokens, pos):
    left, pos = parse_or(tokens, pos)
    if tokens[pos].kind == "implies":
        right, pos = parse_implies(tokens, pos + 1)  # right associative
        return ("=>", left, right), pos
    return left, pos


def parse_or(tokens, pos):
    node, pos = parse_and(tokens, pos)
    while tokens[pos].kind == "or":
        rhs, pos = parse_and(tokens, pos + 1)
        node = ("||", node, rhs)
    return node, pos


def parse_and(tokens, pos):
    node, pos = parse_eq(tokens, pos)
    while tokens[pos].kind == "and":
        rhs, pos = parse_eq(tokens, pos + 1)
        node = ("&&", node, rhs)
    return node, pos


def parse_eq(tokens, pos):
    node, pos = parse_rel(tokens, pos)
    while tokens[pos].kind in ("eq", "ne"):
        op = tokens[pos].kind
        rhs, pos = parse_rel(tokens, pos + 1)
        node = ({"eq": "==", "ne": "!="}[op], node, rhs)
    return node, pos


def parse_rel(tokens, pos):
    node, pos = parse_add(tokens, pos)
    while tokens[pos].kind in ("lt", "gt", "le", "ge"):
        op = tokens[pos].kind
        rhs, pos = parse_add(tokens, pos + 1)
        node = ({"lt": "<", "gt": ">", "le": "<=", "ge": ">="}[op], node, rhs)
    return node, pos


def parse_add(tokens, pos):
    node, pos = parse_mul(tokens, pos)
    while tokens[pos].kind in ("plus", "minus"):
        op = tokens[pos].kind
        rhs, pos = parse_mul(tokens, pos + 1)
        node = ({"plus": "+", "minus": "-"}[op], node, rhs)
    return node, pos


def parse_mul(tokens, pos):
    node, pos = parse_unary(tokens, pos)
    while tokens[pos].kind in ("mul", "div", "mod"):
        op = tokens[pos].kind
        rhs, pos = parse_unary(tokens, pos + 1)
        node = ({"mul": "*", "div": "/", "mod": "%"}[op], node, rhs)
    return node, pos


def parse_unary(tokens, pos):
    if tokens[pos].kind == "not":
        node, pos = parse_unary(tokens, pos + 1)
        return ("!", node), pos
    if tokens[pos].kind == "minus":
        node, pos = parse_unary(tokens, pos + 1)
        return ("neg", node), pos
    return parse_atom(tokens, pos)


def parse_atom(tokens, pos):
    t = tokens[pos]
    if t.kind == "num":
        return ("num", t.text), pos + 1
    if t.kind == "ident":
        return ("ident", t.text), pos + 1
    if t.kind == "lparen":
        node, pos = parse_implies(tokens, pos + 1)
        if tokens[pos].kind != "rparen":
            raise ValueError(f"unclosed paren at {pos}")
        return node, pos + 1
    raise ValueError(f"unexpected token {t.text!r} kind {t.kind}")


def parse(text: str):
    return parse_expr(tokenize(text.strip()))


# --------------------------------------------------------------------------
# analysis
# --------------------------------------------------------------------------

def identifiers(node) -> set[str]:
    if node[0] == "ident":
        return {node[1]}
    out: set[str] = set()
    for child in node[1:]:
        if isinstance(child, tuple):
            out |= identifiers(child)
    return out


def is_output_ident(name: str) -> bool:
    return name == "result" or name.startswith("result.")


def top_conjuncts(node) -> list:
    """Flatten top-level && chains (the ensures outermost conjunction)."""
    if node[0] == "&&":
        return top_conjuncts(node[1]) + top_conjuncts(node[2])
    return [node]


def canonical(node) -> str:
    """Canonical serialization for syntactic entailment comparison."""
    if node[0] in ("num", "ident"):
        return node[1]
    if node[0] == "neg":
        return "(-" + canonical(node[1]) + ")"
    if node[0] == "!":
        return "(!" + canonical(node[1]) + ")"
    return "(" + canonical(node[1]) + node[0] + canonical(node[2]) + ")"




def split_top_conjuncts_text(text: str) -> list[str]:
    """Paren-aware textual split on top-level `&&`.

    Corpus contracts use `&&` as the clause separator BETWEEN implications
    (`(g1) => P1 && (g2) => P2` means two clauses), which standard operator
    precedence would misread as implication-chain nesting. The lint follows
    corpus intent: split clauses first, parse each clause separately.
    """
    parts: list[str] = []
    depth = 0
    i = 0
    start = 0
    while i < len(text):
        ch = text[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "&" and depth == 0 and text[i:i + 2] == "&&":
            parts.append(text[start:i].strip())
            i += 2
            start = i
            continue
        i += 1
    tail = text[start:].strip()
    if tail:
        parts.append(tail)
    return parts


def is_true_literal(node) -> bool:
    return node[0] == "ident" and node[1] == "true"


def syntactically_entails(requires_node, guard_node) -> bool:
    """requires |= guard approximated by conjunct-set inclusion.

    Conservative direction: only exact canonical conjunct matches count as
    coverage. Semantic entailment through different syntax is invisible —
    lint may over-fire, never silently under-fire for structural exclusion.
    """
    if is_true_literal(guard_node):
        return True
    if is_true_literal(requires_node):
        return False
    req_conj = {canonical(c) for c in top_conjuncts(requires_node)}
    for gc in top_conjuncts(guard_node):
        if canonical(gc) not in req_conj:
            return False
    return True


def _is_rejection_consequent(node) -> bool:
    """Consequent specifies rejection: shape `!result.ok` or conjunction containing it."""
    if node[0] == "!" and node[1] == ("ident", "result.ok"):
        return True
    if node[0] == "&&":
        return _is_rejection_consequent(node[1]) or _is_rejection_consequent(node[2])
    return False


def _positive_correctness(node) -> bool:
    """Consequent carries positive correctness content: constrains result values
    or the success channel affirmatively (mentions result without being pure rejection)."""
    ids = identifiers(node)
    if not any(is_output_ident(i) for i in ids):
        return False
    return not _is_rejection_consequent(node)


def analyze_contract(requires: str, ensures: str) -> dict:
    """Classify one contract against the implication-shifted exclusion mechanism.

    Detection rule (deterministic, syntactic): an input-domain implication
    antecedent `g` excludes input regions when requires does not textually
    cover `g` (conjunct-set inclusion). The finding is *unmitigated* when
    positive correctness content sits behind such a guard AND the contract
    offers no input-unconditional behavioral specification at all (no
    unconditional result-constraining clause, no rejection-specifying
    clause) — the shape in which the defect region survives as vacuous
    coverage. Where some input-unconditional behavioral content exists, the
    finding is reported as mitigated: the guard may still hide region-
    specific defects, but the contract is not vacuous there by construction.

    Verdicts:
    - total_exclusion: positive correctness exists ONLY behind unmitigated
      excluding input-domain guards (PY04-D10 shape — the entire contract)
    - partial_exclusion: unmitigated excluding guards present alongside some
      input-unconditional or unguarded correctness content
    - clean: no unmitigated excluding input-domain guard
    - parse_error: contract text outside the supported grammar
    """
    try:
        clause_texts = split_top_conjuncts_text(ensures)
        req_node = parse(requires)
        clauses = [parse(c) for c in clause_texts]
    except ValueError as exc:
        return {"verdict": "parse_error", "error": str(exc), "findings": []}


    unconditional_behavior = False
    rejection_specified = False
    for clause in clauses:
        if clause[0] == "=>":
            guard, consequent = clause[1], clause[2]
            guard_ids = identifiers(guard)
            if any(is_output_ident(i) for i in guard_ids):
                # output-conditional: input-unconditional behavioral content
                if identifiers(consequent):
                    unconditional_behavior = True
            elif _is_rejection_consequent(consequent):
                # input-domain guard with rejection consequent: the contract
                # specifies what happens to excluded inputs rather than
                # leaving them vacuous — mitigation evidence (coarse: region
                # overlap is not reasoned about, disclosed boundary)
                rejection_specified = True
            continue
        if identifiers(clause):
            unconditional_behavior = True

    findings = []
    positive_guarded = 0
    positive_total = 0
    unmitigated = 0
    for clause in clauses:
        if clause[0] != "=>":
            if _positive_correctness(clause):
                positive_total += 1
            continue
        guard, consequent = clause[1], clause[2]
        guard_ids = identifiers(guard)
        if any(is_output_ident(i) for i in guard_ids):
            if _positive_correctness(consequent):
                positive_total += 1  # input-unconditional positive content
            continue
        if syntactically_entails(req_node, guard):
            continue  # redundant guard — requires already excludes the region
        positive = _positive_correctness(consequent)
        if positive:
            positive_total += 1
            positive_guarded += 1
        mitigated = unconditional_behavior or rejection_specified
        if not mitigated:
            unmitigated += 1
        findings.append({
            "kind": "input_domain_guarded_clause",
            "guard": canonical(guard),
            "positive_correctness": positive,
            "rejection_specifying": _is_rejection_consequent(consequent),
            "mitigated": mitigated,
            "guard_identifiers": sorted(guard_ids),
        })
    if unmitigated == 0:
        verdict = "clean"
    elif positive_total > 0 and positive_guarded == positive_total:
        verdict = "total_exclusion"
    else:
        verdict = "partial_exclusion"
    return {
        "verdict": verdict,
        "findings": findings,
        "clauses_total": len(clauses),
        "unmitigated_excluding_guards": unmitigated,
    }


def lint_case(case_id: str, contract: dict) -> dict:
    res = analyze_contract(contract.get("requires", "true"), contract.get("ensures", "true"))
    res["case_id"] = case_id
    return res


def evaluate_artifact(path: Path) -> dict:
    """Run the lint over one pinned replication/initial-run artifact."""
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = data.get("runs") or []
    # artifacts nest the 71-case list as the single element of `runs`
    if len(rows) == 1 and isinstance(rows[0], list):
        rows = rows[0]
    per_case = []
    for row in rows:
        if not isinstance(row, dict) or "contract" not in row:
            continue
        case_id = row.get("id", "?")
        lint = lint_case(case_id, row["contract"])
        buggy = (row.get("buggy") or {}).get("outcome")
        fixed = (row.get("fixed") or {}).get("outcome")
        if buggy == "proven":
            label = "false_acceptance"
        elif buggy in ("refuted", "failed") and fixed == "proven":
            label = "both_right"
        else:
            label = "other"
        per_case.append({
            "case_id": case_id,
            "label": label,
            "verdict": lint["verdict"],
            "excluding_guards": len(lint["findings"]),
            "findings": lint["findings"],
        })
    return {"artifact": str(path), "arm": data.get("arm"), "cases": per_case}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Deterministic offline lint for implication-shifted domain exclusion")
    parser.add_argument("--contract-json", type=Path, default=None, help="single contract {requires, ensures} JSON to lint")
    parser.add_argument("--artifact", type=Path, default=None, help="pinned benchmark artifact to evaluate")
    parser.add_argument("--out", type=Path, default=None)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)

    if args.contract_json:
        contract = json.loads(args.contract_json.read_text(encoding="utf-8"))
        result = analyze_contract(contract.get("requires", "true"), contract.get("ensures", "true"))
    elif args.artifact:
        result = evaluate_artifact(args.artifact)
    else:
        build_parser().error("--contract-json or --artifact required")
    text = json.dumps(result, indent=2, sort_keys=True)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
