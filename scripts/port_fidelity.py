#!/usr/bin/env python3
"""Shared syntactic intent-fidelity lint and replay outcome classification.

This module is deliberately independent of the contract benchmark implementation
so the benchmark, the divergence report and the adversarial corpus checker all use
the same detector without importing each other.
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter
import os
import re
import resource
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path

from mumei_verify import verify_text

BOUNDED_INTERACTION_MEMORY_BYTES = 2 * 1024**3

STRING = r""""(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`[^`]*`"""
INDEX = r"(?:\b\w+|\]|\))\s*\["
DIVIDE = r"(?<=[\w\])])\s*(?:/|%)"
NARROW = r"\bas\s+[iu](?:8|16|32)\b|\bu?int(" + "|".join(map(str, range(8, 256, 8))) + r")\s*\("
REWRITE_TOKEN = r"\w+|=>|==|!=|<=|>=|&&|\|\||[^\s]"


def scrub(text: str, language: str = "mumei") -> str:
    if language == "python":
        pattern = r"""(?s:"{3}.*?"{3}|'{3}.*?'{3})|\#[^\n]*|""" + STRING
    else:
        pattern = STRING + r"|//[^\n]*|(?s:/\*.*?\*/)"
    return re.sub(pattern, " ", text)


def usable_body(body: object) -> bool:
    if not isinstance(body, str) or not body.strip():
        return False
    tokens = scrub(body)
    if re.search(r"\b(?:atom|import|trusted)\b", tokens):
        return False
    depth = 0
    for char in tokens:
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


_NEGATED_COMPARISON = re.compile(
    r"!\s*\(\s*([^(){};&|<>!=]+?)\s*(==|!=|>=|<=|>|<)\s*([^(){};&|<>!=]+?)\s*\)")
_NEGATION_FLIP = {">=": "<", "<=": ">", ">": "<=", "<": ">=", "==": "!=", "!=": "=="}


def _canon_negated_comparisons(text: str) -> str:
    """Rewrite ``!(a >= b)``-style negated comparisons to their positive operator form.

    Only simple operands (no nested boolean operators or comparisons) are rewritten,
    so the rewrite is a plain logical identity rather than a semantic guess.
    """
    def flip(match: re.Match) -> str:
        return f"{match.group(1).strip()} {_NEGATION_FLIP[match.group(2)]} {match.group(3).strip()}"

    previous = None
    while previous != text:
        previous = text
        text = _NEGATED_COMPARISON.sub(flip, text)
    return text


def _canon_bool_literals(text: str) -> str:
    """Canonicalize boolean literal comparisons and redundant parens around negated names."""
    text = re.sub(r"!\s*\(\s*(\w+(?:\.\w+)*)\s*\)", r"!\1", text)
    text = re.sub(r"\b(\w+(?:\.\w+)*)\s*==\s*true\b", r"\1", text)
    text = re.sub(r"\b(\w+(?:\.\w+)*)\s*==\s*false\b", r"!\1", text)
    return text


def _inline_simple_lets(text: str) -> str:
    """Substitute simple ``let name = expr;`` bindings at their use sites.

    Nested bindings are not inlined, and substitution stops at any rebinding of
    the same name.  In a pure expression language this is equivalence-preserving;
    it removes the noise of one side introducing a temporary for an expression the
    other side writes inline.
    """
    tokens = re.findall(r"\w+|[^\s]", text)
    for _ in range(100):
        inlined = False
        i = 0
        while i + 3 < len(tokens):
            if tokens[i] == "let" and tokens[i + 2] == "=":
                name = tokens[i + 1]
                depth = 0
                expr = []
                j = i + 3
                while j < len(tokens):
                    token = tokens[j]
                    if token == ";" and depth == 0:
                        break
                    depth += (token in ("(", "[", "{")) - (token in (")", "]", "}"))
                    expr.append(token)
                    j += 1
                if (j < len(tokens) and tokens[j] == ";" and expr
                        and "let" not in expr and ";" not in expr):
                    rest = tokens[j + 1:]
                    rebind = next((k for k in range(len(rest) - 1)
                                   if rest[k] == "let" and rest[k + 1] == name), len(rest))
                    subst, tail = rest[:rebind], rest[rebind:]
                    newsubst = []
                    wrapped = ("(", *expr, ")") if "if" in expr else expr
                    for k, token in enumerate(subst):
                        if token == name and (k + 1 >= len(subst) or subst[k + 1] != ":"):
                            newsubst.extend(wrapped)
                        else:
                            newsubst.append(token)
                    tokens = tokens[:i] + newsubst + tail
                    inlined = True
                    break
            i += 1
        if not inlined:
            break
    return " ".join(tokens)


def normalize_body(text: str) -> str:
    """Equivalence-preserving syntactic normalization for lint comparisons.

    The pipeline only applies rewrites that are logical identities in a pure
    expression language: let-inlining, negated-comparison positive form, and
    boolean literal comparison canonicalization.  Anything it cannot rewrite
    stays as-is, so unprovable differences keep firing findings.
    """
    text = _canon_negated_comparisons(text)
    text = _canon_bool_literals(text)
    return _inline_simple_lets(text)


def _split_connectives(predicate: tuple, connective: str) -> list[tuple]:
    """Split a token-tuple predicate at top-level ``&&`` or ``||`` connectives."""
    chunks, start, depth = [], 0, 0
    i = 0
    while i < len(predicate):
        token = predicate[i]
        if token in ("(", "["):
            depth += 1
        elif token in (")", "]"):
            depth -= 1
        elif (depth == 0 and token == connective and i + 1 < len(predicate)
              and predicate[i + 1] == connective):
            chunks.append(predicate[start:i])
            start = i + 2
            i += 1
        i += 1
    chunks.append(predicate[start:])
    return [chunk for chunk in chunks if chunk]


def _canon_atom_text(chunk: tuple) -> str:
    text = " ".join(chunk)
    while True:
        stripped = " ".join(_strip_wrapping_parens(text).split())
        if stripped == text:
            return text
        text = stripped


def _atomic_predicates(text: str) -> "Counter":
    """The inventory of atomic guard predicates tested anywhere in the body.

    Compound ``&&``/``||`` predicates are split into their atomic operands so a
    combined ``if a && b`` and the equivalent nested decomposition compare equal.
    """
    tokens = re.findall(r"\w+|[^\s]", text)
    braces = {}
    stack = []
    for i, token in enumerate(tokens):
        if token == "{":
            stack.append(i)
        elif token == "}" and stack:
            braces[stack.pop()] = i
    atoms = Counter()
    for i, token in enumerate(tokens):
        if token != "if":
            continue
        depth = 0
        start = len(tokens)
        for j in range(i + 1, len(tokens)):
            if tokens[j] in ("(", "["):
                depth += 1
            elif tokens[j] in (")", "]"):
                depth -= 1
            elif tokens[j] in ("{", ";") and depth == 0:
                start = j
                break
        if start not in braces:
            continue
        predicate = tuple(tokens[i + 1:start])
        pieces = [predicate]
        for connective in ("&", "|"):
            pieces = [piece for chunk in pieces for piece in _split_connectives(chunk, connective)]
        for chunk in pieces:
            atoms[_canon_atom_text(chunk)] += 1
    return atoms


def field_value_paths(body: str, field: str) -> set[tuple]:
    """Collect struct-field expressions with the enclosing if/else predicates."""
    tokens = re.findall(r"\w+|[^\s]", body)
    braces = {}
    stack = []
    for i, token in enumerate(tokens):
        if token == "{":
            stack.append(i)
        elif token == "}" and stack:
            braces[stack.pop()] = i

    flags = set()

    def branch(i: int, end: int, path: tuple) -> int:
        if i >= end:
            return i
        if tokens[i] == "if":
            depth = 0
            start = end
            for j in range(i + 1, end):
                if tokens[j] in ("(", "["):
                    depth += 1
                elif tokens[j] in (")", "]"):
                    depth -= 1
                elif tokens[j] in ("{", ";") and depth == 0:
                    start = j
                    break
            if start not in braces:
                return i + 1
            predicate = tuple(tokens[i + 1:start])
            close = braces[start]
            positive_path = path
            # Split positive conjuncts only when the predicate is a pure conjunction:
            # splitting a mixed ``a && b || c`` shape would equate non-equivalent nestings.
            depth = 0
            has_disjunction = False
            for k, token in enumerate(predicate):
                if token in ("(", "["):
                    depth += 1
                elif token in (")", "]"):
                    depth -= 1
                elif (depth == 0 and token == "|" and k + 1 < len(predicate)
                      and predicate[k + 1] == "|"):
                    has_disjunction = True
                    break
            for conjunct in (_split_connectives(predicate, "&") if not has_disjunction else [predicate]):
                positive_path = (*positive_path, (conjunct, True))
            scan(start + 1, close, positive_path)
            after = close + 1
            if after < end and tokens[after] == "else":
                return branch(after + 1, end, (*path, (predicate, False)))
            return after
        if i in braces:
            scan(i + 1, braces[i], path)
            return braces[i] + 1
        return i + 1

    def scan(i: int, end: int, path: tuple) -> None:
        while i < end:
            if tokens[i:i + 2] == [field, ":"]:
                start = i + 2
                i = start
                depth = 0
                while i < end:
                    token = tokens[i]
                    if (token == "," or token == "}") and depth == 0:
                        break
                    depth += (token in ("(", "[", "{")) - (token in (")", "]", "}"))
                    i += 1
                flags.add((path, tuple(tokens[start:i])))
            else:
                i = branch(i, end, path)

    scan(0, len(tokens), ())
    return flags


def success_flag_paths(body: str) -> set[tuple]:
    """Collect explicit ok expressions with the enclosing if/else predicates."""
    return field_value_paths(body, "ok")


def _path_sensitive_expr(expr: tuple[str, ...], path: tuple) -> tuple[str, ...]:
    """Simplify a boolean expression known from its enclosing branch predicate."""
    for predicate, positive in path:
        if expr == predicate:
            return ("true",) if positive else ("false",)
    return expr


def _struct_fields(text: str) -> set[str]:
    return set(re.findall(r"\b(\w+)\s*:", text)) - {"ok"}


def _has_folded_state_field(reference: str, port: str) -> bool:
    """A branch-dependent non-ok field was collapsed to one branch's value.

    This is intentionally narrow: the port must have one unconditional field
    expression, the reference must have branch-dependent differing expressions,
    and the unconditional expression must exactly match one reference branch.
    That shape is high-confidence meaning loss rather than a style difference.
    """
    for field in _struct_fields(reference) | _struct_fields(port):
        reference_entries = field_value_paths(reference, field)
        port_entries = field_value_paths(port, field)
        if len(port_entries) != 1 or len(reference_entries) < 2:
            continue
        (port_path, port_expr), = port_entries
        reference_exprs = {_path_sensitive_expr(expr, path) for path, expr in reference_entries if path}
        if not port_path and all(path for path, _ in reference_entries):
            if len(reference_exprs) >= 2 and port_expr in reference_exprs:
                return True
    return False


def body_inner(text: str) -> str:
    """Inner statements of a complete port body, or ``text`` when already inner."""
    start = text.find("body:")
    if start < 0:
        return text
    opening = text.find("{", start)
    closing = text.rfind("}")
    if opening < 0 or closing <= opening:
        return text
    return text[opening + 1:closing]


def token_pattern(text: str) -> tuple[str, ...]:
    """Whitespace/comment-insensitive token shape used for conservative comparisons."""
    return tuple(re.findall(r"\w+|[^\s]", scrub(text)))


VARIANTS = ("buggy", "fixed")
DETECTOR_VERSION = 19


def split_port(text: str, atom: str) -> tuple[str, str, str] | None:
    """(prelude, header, body) of a port whose last atom is `atom`; header ends before `body:`."""
    m = re.search(rf"^(?:trusted\s+)?atom\s+{re.escape(atom)}\s*\(", text, re.M)
    if not m:
        return None
    b = text.find("body:", m.start())
    if b < 0:
        return None
    return text[:m.start()], text[m.start():b], text[b:]


def header_ensures(header: str) -> str | None:
    m = re.search(r"^\s*ensures:\s*(.*);\s*$", header, re.M)
    return m.group(1) if m else None


def assemble(case: dict, body: str) -> str:
    return case["prelude"] + case["header"] + "body: {\n" + body.rstrip() + "\n    }\n"


def _reference_inner(case: dict, variant: str) -> str | None:
    text = case.get("ports", {}).get(variant)
    if not isinstance(text, str):
        return None
    parts = split_port(text, case["atom"])
    return body_inner(parts[2]) if parts else None


def _silent_repair(case: dict, body: str, variant: str = "buggy") -> bool:
    """A buggy candidate exactly follows the fixed reference body instead of the buggy one.

    This is deliberately exact after comment/string scrubbing and tokenization.  A
    looser similarity score would make ordinary correct translations noisy; the
    adversarial corpus pins the high-confidence case and future detectors can widen
    it behind the same finding kind.  A fixed candidate copying the fixed reference
    is correct, so the finding exists only for the buggy variant.
    """
    if variant != "buggy":
        return False
    buggy = _reference_inner(case, "buggy")
    fixed = _reference_inner(case, "fixed")
    if buggy is None or fixed is None:
        return False
    buggy_tokens = token_pattern(buggy)
    fixed_tokens = token_pattern(fixed)
    return fixed_tokens != buggy_tokens and token_pattern(body) == fixed_tokens


def _trivial_clause(text: str) -> bool:
    compact = re.sub(r"[\s()]+", "", text).removesuffix(";")
    return compact in {"", "true", "result==result"}


def _top_level_conjuncts(text: str) -> list[str]:
    text = _strip_wrapping_parens(text)
    parts, start, depth = [], 0, 0
    i = 0
    while i < len(text):
        char = text[i]
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth = max(0, depth - 1)
        elif char == "&" and i + 1 < len(text) and text[i + 1] == "&" and depth == 0:
            parts.append(text[start:i].strip())
            start = i + 2
            i += 1
        i += 1
    parts.append(text[start:].strip())
    return [part for part in parts if part]


def _numeric_bound_contradiction(requires: str) -> bool:
    bounds: dict[str, dict[str, float]] = {}
    integer = r"(?:\d+|\(0\s*-\s*\d+\))"
    for match in re.finditer(rf"\b([A-Za-z_]\w*)\s*(>=|>|<=|<)\s*({integer})", requires):
        name, op, raw = match.groups()
        negative = re.match(r"\(0\s*-\s*(\d+)\)", raw)
        value = -float(negative.group(1)) if negative else float(raw)
        entry = bounds.setdefault(name, {"lower": float("-inf"), "upper": float("inf"),
                                         "lower_strict": False, "upper_strict": False})
        if op in (">", ">="):
            if value > entry["lower"] or (value == entry["lower"] and op == ">"):
                entry["lower"] = value
                entry["lower_strict"] = op == ">"
        else:
            if value < entry["upper"] or (value == entry["upper"] and op == "<"):
                entry["upper"] = value
                entry["upper_strict"] = op == "<"
    return any(
        entry["lower"] > entry["upper"]
        or (entry["lower"] == entry["upper"] and (entry["lower_strict"] or entry["upper_strict"]))
        for entry in bounds.values()
    )


def _strip_wrapping_parens(text: str) -> str:
    text = text.strip()
    while text.startswith("(") and text.endswith(")"):
        depth = 0
        wraps = True
        for index, char in enumerate(text):
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
                if depth == 0 and index != len(text) - 1:
                    wraps = False
                    break
        if not wraps:
            break
        text = text[1:-1].strip()
    return text


def _compact_clause(text: str) -> str:
    return "".join(_strip_wrapping_parens(text).split())


def _has_direct_complement(parts: list[str]) -> bool:
    compact = {_compact_clause(part) for part in parts if _compact_clause(part)}
    for part in compact:
        positive = part[1:] if part.startswith("!") else part
        positive = _compact_clause(positive)
        complements = {f"!{positive}", f"!({positive})"}
        if positive in compact and compact.intersection(complements):
            return True
    return False


def _references_result(text: str) -> bool:
    return re.search(r"\bresult\b", text) is not None


def lint_contract(requires: str, ensures: str) -> list[dict]:
    """Static adversarial contract warnings for generated `requires`/`ensures` clauses.

    The checker is intentionally conservative and syntactic: it catches empty-domain
    contracts and contracts whose postcondition carries no result constraint without
    trying to prove general satisfiability.  Mumei/Z3 remains the semantic checker.
    """
    findings = []
    requires_text = scrub(requires, "mumei")
    requires_parts = _top_level_conjuncts(requires_text)
    numeric_contradiction = "||" not in requires_text and _numeric_bound_contradiction(requires_text)
    if (any(re.sub(r"[\s()]+", "", part) == "false" for part in requires_parts)
            or _has_direct_complement(requires_parts) or numeric_contradiction):
        findings.append({"kind": "vacuous_spec",
                         "message": "requires clause is trivially unsatisfiable"})
    ensures_parts = _top_level_conjuncts(scrub(ensures, "mumei"))
    if not ensures_parts or all(_trivial_clause(part) or not _references_result(part) for part in ensures_parts):
        findings.append({"kind": "weak_spec",
                         "message": "ensures clause carries no result constraint"})
    return findings


def _numeric_param_bounds(requires: str) -> dict[str, dict]:
    """Numeric parameter bounds extracted from top-level requires conjuncts.

    Syntactic and conservative: only simple `param <op> integer` comparisons in
    top-level conjuncts count. Anything more complex is invisible to this
    evidence extractor — absence of a row is never evidence of absence."""
    integer = r"(?:\d+|\(0\s*-\s*\d+\))"
    bounds: dict[str, dict] = {}
    flipped = {">": "<", "<": ">", ">=": "<=", "<=": ">="}
    for conjunct in _top_level_conjuncts(requires):
        reversed_matches = [
            (m.group(3), flipped[m.group(2)], m.group(1))
            for m in re.finditer(rf"\b({integer})\s*(>=|>|<=|<)\s*([A-Za-z_]\w*)\b", conjunct)
        ]
        forward = [(m.group(1), m.group(2), m.group(3))
                   for m in re.finditer(rf"\b([A-Za-z_]\w*)\s*(>=|>|<=|<)\s*({integer})\b", conjunct)]
        for name, op, raw in forward + reversed_matches:
            negative = re.match(r"\(0\s*-\s*(\d+)\)", raw)
            value = -int(negative.group(1)) if negative else int(raw)
            entry = bounds.setdefault(name, {"lower": None, "upper": None})
            if op in (">", ">="):
                if entry["lower"] is None or value > entry["lower"][0]:
                    entry["lower"] = (value, op == ">")
            else:
                if entry["upper"] is None or value < entry["upper"][0]:
                    entry["upper"] = (value, op == "<")
    return bounds


def domain_shrinking_evidence(requires: str, ensures: str) -> list[dict]:
    """Consumer-visible evidence rows for domain-shrinking contract structures.

    Never a gate finding: these rows state facts a consumer can independently
    re-derive from the same contract bytes. Two evidence kinds:

    - ``domain_shrinking_precondition``: the requires clause numerically bounds
      a parameter, excluding part of its input domain from verification
      coverage. ``excluded_region`` is the complement of the bound: inputs
      there are simply unverified. ``rejection_specified_in_ensures`` records
      whether the ensures clause syntactically specifies rejection behavior
      involving that parameter.
    - ``guarded_ensures_exclusion``: an ensures conjunct of the shape
      ``(guard) => consequence`` constrains outcomes only inside the guard;
      the complement region is unconstrained even when requires is ``true``.

    Both checks are conservative syntactic approximations — false negatives
    are possible and honest; the extractor never claims specification it
    cannot see.
    """
    requires_text = scrub(requires, "mumei")
    ensures_text = scrub(ensures, "mumei")
    rows = []
    if not _trivial_clause(requires_text):
        # Rejection specification means an implication whose consequence is the
        # rejection itself: `guard => !result.ok`. A leading `!result.ok || …`
        # disjunction is partial correctness (`result.ok => …`), never a
        # rejection specification, and must not count.
        rejection_implications = []
        for conjunct in _top_level_conjuncts(ensures_text):
            impl = (re.match(r"^\((.*)\)\s*=>\s*(.*)$", conjunct)
                    or re.match(r"^(.*?)\s*=>\s*(.*)$", conjunct))
            if not impl:
                continue
            consequence = impl.group(2).strip()
            if (re.match(r"^\(?\s*!\s*result\.ok\s*\)?$", consequence)
                    or re.match(r"^\(?\s*result\.ok\s*==\s*false\s*\)?$", consequence)):
                rejection_implications.append(impl.group(1))
        for name, entry in sorted(_numeric_param_bounds(requires_text).items()):
            lower, upper = entry["lower"], entry["upper"]
            if lower is None and upper is None:
                continue
            excluded_parts = []
            bound_parts = []
            if lower is not None:
                value, strict = lower
                bound_parts.append(f"{value} {'<' if strict else '<='} {name}")
                excluded_parts.append(f"{name} <= {value}" if strict else f"{name} < {value}")
            if upper is not None:
                value, strict = upper
                bound_parts.append(f"{name} {'<' if strict else '<='} {value}")
                excluded_parts.append(f"{name} >= {value}" if strict else f"{name} > {value}")
            refers = any(re.search(rf"\b{re.escape(name)}\b", guard) for guard in rejection_implications)
            rows.append({
                "kind": "domain_shrinking_precondition",
                "parameter": name,
                "bound": " and ".join(bound_parts),
                "excluded_region": " or ".join(excluded_parts),
                "rejection_specified_in_ensures": bool(refers),
            })
    for conjunct in _top_level_conjuncts(ensures_text):
        match = (re.match(r"^\((.*)\)\s*=>\s*(.*)$", conjunct)
                 or re.match(r"^(.*?)\s*=>\s*(.*)$", conjunct))
        if not match:
            continue
        guard, consequence = match.group(1).strip(), match.group(2).strip()
        if not guard or _trivial_clause(guard):
            continue
        positive = (re.search(r"\bresult\.ok\b", consequence) is not None
                    and not re.search(r"!\s*\(?\s*result\.ok|result\.ok\s*==\s*false", consequence))
        rows.append({
            "kind": "guarded_ensures_exclusion",
            "guard": guard,
            "consequence": consequence[:120],
            "unconstrained_region": f"inputs where NOT ({guard})",
            "consequence_is_positive_ok": bool(positive),
        })
    return rows


def lint_findings(case: dict, body: str, variant: str = "buggy") -> list[dict]:
    """Structured fidelity warnings for an accepted LLM port of one source variant.

    The comparison is variant-aware: a buggy candidate is checked against the
    buggy source/reference and a fixed candidate against the fixed source/reference.
    `lint()` keeps the human-readable strings for compatibility; these records
    make the mechanism machine-countable instead of requiring prose parsing.
    """
    if variant not in VARIANTS:
        raise ValueError(f"unknown port variant {variant!r}")
    source = scrub(case["functions"][variant] or "", case["language"])
    _, _, reference_body = split_port(case["ports"][variant], case["atom"])
    reference = normalize_body(scrub(body_inner(reference_body)))
    port = normalize_body(scrub(body))
    findings = []
    silent_repair = _silent_repair(case, body, variant)
    if silent_repair:
        findings.append({"kind": "silent_repair",
                         "message": "candidate body matches the fixed reference instead of the buggy source"})
    # Only compare source operations represented by the hand-written model.
    rules = (
        ("index/slice", INDEX, INDEX + r"|\bslice_to\s*\("),
        ("division/modulo", DIVIDE, DIVIDE),
        ("dereference", r"(?:[\w\])])\s*\.|" + INDEX if case["category"] == "null-dereference"
         else r"\*\s*\w+", r"\bderef\s*\("),
        ("narrow cast", NARROW, NARROW),
    )
    findings.extend(
        {"kind": "missing_modeled_operation", "operation": name,
         "message": f"missing modeled {name}"}
        for name, native, modeled in rules
        if re.search(native, source) and re.search(modeled, reference) and not re.search(modeled, port)
    )
    if not silent_repair:
        reference_atoms = _atomic_predicates(reference)
        port_atoms = _atomic_predicates(port)
        reference_guards = len(re.findall(r"\bif\b", reference))
        port_guards = len(re.findall(r"\bif\b", port))
        # A guard warning requires both a guard-inventory difference and a matching
        # cardinality change: restructuring that keeps the same tested conditions
        # (conjunct/disjunct decomposition, inverted branch order) is not an added
        # or removed guard even when the inventories differ.
        if port_atoms - reference_atoms and port_guards > reference_guards:
            findings.append({"kind": "added_guard", "message": "possible added guard"})
        elif reference_atoms - port_atoms and port_guards < reference_guards:
            findings.append({"kind": "removed_guard", "message": "possible removed guard"})
    ensures = header_ensures(case["header"]) or ""
    if re.match(r"^\(*\s*result\.ok\s*=>", ensures):
        reference_flags = success_flag_paths(reference)
        port_flags = success_flag_paths(port)
        new_flags = port_flags - reference_flags
        reference_exprs = {expr for _, expr in reference_flags}
        port_exprs = {expr for _, expr in port_flags}
        if (any(expr != ("true",) for expr in reference_exprs) and port_flags
                and port_exprs == {("true",)}):
            findings.append({"kind": "guard_folding",
                             "message": "failure branch is folded into unconditional success"})
        if reference_flags and any(expr != ("true",) for _, expr in new_flags):
            findings.append({"kind": "success_flag_rewrite",
                             "message": "success flag can mask a postcondition clause"})
    if _has_folded_state_field(reference, port):
        findings.append({"kind": "guard_folding",
                         "message": "conditional result state is folded into one unconditional branch value"})
    if re.search(rf"\b{re.escape(case['atom'])}\s*\(", port):
        findings.append({"kind": "self_call", "message": "target atom calls itself"})
    return findings


def lint(case: dict, body: str, variant: str = "buggy") -> list[str]:
    return [finding["message"] for finding in lint_findings(case, body, variant)]


def outcome(inputs: list[dict]) -> str:
    if any(i["reference"]["verdict"] == "breaks" and i["llm"]["verdict"] == "holds" for i in inputs):
        return "diverged"
    if not inputs or any(i["reference"]["verdict"] != "breaks" or i["llm"]["verdict"] != "breaks"
                         for i in inputs):
        return "inconclusive"
    return "still_refutes"


def fixed_variant_outcome(inputs: list[dict]) -> str:
    """Replay outcome for a fixed candidate against the fixed reference port.

    ``diverged`` means the candidate breaks an input that the fixed reference
    satisfies. ``still_holds`` requires both sides to hold every supplied input;
    missing or unresolved verification is explicit non-evidence.
    """
    if any(i["reference"]["verdict"] == "holds" and i["llm"]["verdict"] == "breaks" for i in inputs):
        return "diverged"
    if not inputs or any(i["reference"]["verdict"] != "holds" or i["llm"]["verdict"] != "holds"
                         for i in inputs):
        return "inconclusive"
    return "still_holds"




PARAM_RE = re.compile(r"(\w+)\s*:\s*(\[i64\]|i64|bool|Str)")
REPO_ROOT = Path(__file__).resolve().parent.parent


def atom_params(header: str) -> list[tuple[str, str]]:
    """(name, type) of the target atom's parameters."""
    sig = header[header.index("(") + 1:header.index(")")]
    return PARAM_RE.findall(sig)


def mm_literal(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        if value == -(2**63):
            return "((0 - 9223372036854775807) - 1)"
        return str(value) if value >= 0 else f"(0 - {-value})"
    if isinstance(value, str):
        if not value.isascii() or not value.isprintable() or '"' in value or "\\" in value:
            raise ValueError("string literals must be printable ASCII without quotes or backslashes")
        return f'"{value}"'
    if isinstance(value, list):
        if not value or any(isinstance(item, bool) or not isinstance(item, int) for item in value):
            raise ValueError("array literals must be non-empty integer lists")
        return "[" + ", ".join(mm_literal(item) for item in value) + "]"
    raise ValueError(f"unsupported input value {value!r}")


def pin_requires(header: str, values: dict) -> str:
    """The `requires` clause that fixes every parameter to `values`."""
    clauses = []
    for name, typ in atom_params(header):
        if name not in values:
            raise ValueError(f"input has no value for parameter {name!r}")
        v = values[name]
        if typ == "[i64]":
            if not isinstance(v, list):
                raise ValueError(f"{name} must be a list")
            clauses.append(f"len({name}) == {len(v)}")
            clauses += [f"{name}[{i}] == {mm_literal(x)}" for i, x in enumerate(v)]
        elif typ == "bool":
            if not isinstance(v, bool):
                raise ValueError(f"{name} must be a bool")
            clauses.append(name if v else f"!{name}")
        elif typ == "Str":
            if not isinstance(v, str):
                raise ValueError(f"{name} must be a string")
            clauses.append(f"{name} == {mm_literal(v)}")
        else:
            if isinstance(v, bool) or not isinstance(v, int):
                raise ValueError(f"{name} must be an integer")
            clauses.append(f"{name} == {mm_literal(v)}")
    extra = set(values) - {n for n, _ in atom_params(header)}
    if extra:
        raise ValueError(f"input names unknown parameters: {sorted(extra)}")
    return " && ".join(clauses) or "true"


def pinned_port(port_text: str, atom: str, values: dict) -> str:
    """The port with its target atom's `requires` narrowed to the pinned input."""
    parts = split_port(port_text, atom)
    if parts is None:
        raise ValueError(f"atom {atom!r} not found in port")
    prelude, header, body = parts
    pins = pin_requires(header, values)
    pinned, found = re.subn(r"^(\s*requires:\s*)(.*?)\s*;\s*$",
                            lambda m: f"{m.group(1)}({m.group(2)}) && {pins};", header, count=1, flags=re.M)
    if not found:
        raise ValueError(f"atom {atom!r} has no single-line requires")
    return prelude + pinned + body



def atom_return_type(header: str) -> str:
    match = re.search(r"->\s*(\w+)", header)
    if not match:
        raise ValueError("atom header has no return type")
    return match.group(1)


def atom_requires(header: str) -> str:
    match = re.search(r"^\s*requires:\s*(.*?)\s*;\s*$", header, re.M)
    if not match:
        raise ValueError("atom header has no single-line requires")
    return match.group(1)


def atom_param_text(header: str) -> str:
    return header[header.index("(") + 1:header.index(")")]


def struct_field_types(prelude: str, struct_name: str) -> list[tuple[str, str]]:
    match = re.search(rf"\bstruct\s+{re.escape(struct_name)}\s*\{{(.*?)\n\}}", prelude, re.S)
    if not match:
        raise ValueError(f"struct {struct_name!r} not found")
    fields = re.findall(r"\b(\w+)\s*:\s*(\[i64\]|i64|bool|Str)", match.group(1))
    if not fields:
        raise ValueError(f"struct {struct_name!r} has no supported scalar fields")
    return fields


def output_policy_hash() -> str | None:
    """Hash of the committed output-equivalence adjudication input."""
    path = REPO_ROOT / "proofs/output-equivalence-policy.json"
    if not path.exists():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def output_policy(case: dict) -> dict:
    """Committed adjudications for abstraction boundaries in output comparison."""
    path = REPO_ROOT / "proofs/output-equivalence-policy.json"
    if not path.exists():
        return {}
    data = json.loads(path.read_text())
    if data.get("schema") != "mumei-demo.output-equivalence-policy/v1":
        raise ValueError("unsupported output-equivalence policy schema")
    cases = data.get("cases", {})
    if not isinstance(cases, dict):
        raise ValueError("output-equivalence policy cases must be an object")
    entry = cases.get(case.get("id"), {})
    if not isinstance(entry, dict):
        raise ValueError("output-equivalence policy case entry must be an object")
    allowed = {"rationale", "field_relevance", "failure_state_fields",
               "rounding_tolerance_fields", "canonical_integer_arithmetic",
               "bounded_interaction_inputs", "error_branch_inputs"}
    unknown_keys = set(entry) - allowed
    if unknown_keys:
        raise ValueError(f"unsupported output-equivalence policy keys: {sorted(unknown_keys)}")
    if "canonical_integer_arithmetic" in entry and entry["canonical_integer_arithmetic"] is not True:
        raise ValueError("canonical_integer_arithmetic must be true when present")
    for key in ("field_relevance", "rounding_tolerance_fields"):
        if key in entry and not isinstance(entry[key], dict):
            raise ValueError(f"output-equivalence policy {key} must be an object")
    if "failure_state_fields" in entry and not isinstance(entry["failure_state_fields"], list):
        raise ValueError("output-equivalence policy failure_state_fields must be a list")
    if "bounded_interaction_inputs" in entry:
        inputs = entry["bounded_interaction_inputs"]
        if not isinstance(inputs, list) or not inputs:
            raise ValueError("bounded_interaction_inputs must be a non-empty list")
        for input_index, interaction_input in enumerate(inputs):
            if (not isinstance(interaction_input, dict)
                    or set(interaction_input) != {"name", "values"}
                    or not isinstance(interaction_input.get("name"), str)
                    or not interaction_input["name"]
                    or not isinstance(interaction_input.get("values"), dict)):
                raise ValueError(f"bounded_interaction_inputs[{input_index}] must have exactly name and values")
    if "error_branch_inputs" in entry:
        inputs = entry["error_branch_inputs"]
        if not isinstance(inputs, list) or not inputs:
            raise ValueError("error_branch_inputs must be a non-empty list")
        boundaries = set()
        for input_index, interaction_input in enumerate(inputs):
            keys = set(interaction_input) if isinstance(interaction_input, dict) else set()
            if (not isinstance(interaction_input, dict)
                    or not {"name", "values", "boundary"} <= keys
                    or not keys <= {"name", "values", "boundary", "reference_domain_error_variants"}
                    or not isinstance(interaction_input.get("name"), str)
                    or not interaction_input["name"]
                    or not isinstance(interaction_input.get("values"), dict)
                    or interaction_input.get("boundary") not in {"success", "error"}):
                raise ValueError(f"error_branch_inputs[{input_index}] must have name, values, and a success/error boundary")
            if "reference_domain_error_variants" in interaction_input:
                variants = interaction_input["reference_domain_error_variants"]
                if (not isinstance(variants, list)
                        or not variants
                        or any(variant not in {"fixed", "buggy"} for variant in variants)
                        or len(set(variants)) != len(variants)
                        or interaction_input["boundary"] != "error"):
                    raise ValueError("reference_domain_error_variants must be unique fixed/buggy variants on an error input")
            boundaries.add(interaction_input["boundary"])
        if boundaries != {"success", "error"}:
            raise ValueError("error_branch_inputs must adjudicate at least one success boundary and one error boundary")
    return entry


def field_comparison(name: str, policy: dict) -> str:
    tolerance = (policy.get("rounding_tolerance_fields") or {}).get(name)
    if tolerance is None:
        relation = f"(reference.{name} == candidate.{name})"
    else:
        if isinstance(tolerance, bool) or not isinstance(tolerance, int) or tolerance < 1:
            raise ValueError("rounding tolerance must be a positive integer")
        forward = f"((reference.{name} - candidate.{name}) <= {tolerance})"
        backward = f"((candidate.{name} - reference.{name}) <= {tolerance})"
        relation = f"({forward} && {backward})"
    relevance = (policy.get("field_relevance") or {}).get(name)
    if relevance is not None:
        if not isinstance(relevance, str) or not relevance.strip():
            raise ValueError("field relevance must be a non-empty Mumei boolean expression")
        relation = f"(!({relevance}) || {relation})"
    return relation


def output_comparison_expression(case: dict, policy: dict, use_policy: bool = True) -> str:
    """Output relation used by solver comparison and bounded native interaction."""
    return_type = atom_return_type(case["header"])
    if return_type in {"i64", "bool", "Str"}:
        return "reference == candidate"
    fields = struct_field_types(case["prelude"], return_type)
    names = [name for name, _ in fields]
    non_ok = [name for name in names if name != "ok"]
    for key in ("field_relevance", "rounding_tolerance_fields"):
        unknown = set((policy.get(key) or {})) - set(names)
        if unknown:
            raise ValueError(f"output-equivalence policy names unknown fields: {sorted(unknown)}")
    unknown_failure = set(policy.get("failure_state_fields") or []) - set(non_ok)
    if unknown_failure:
        raise ValueError(f"failure-state fields are unknown or not payload fields: {sorted(unknown_failure)}")
    payload = " && ".join(field_comparison(name, policy) for name in non_ok)
    if "ok" not in names:
        return payload
    comparison = "(reference.ok == candidate.ok)"
    if use_policy:
        if payload:
            comparison += f" && (!(reference.ok && candidate.ok) || ({payload}))"
        failure = [f"(reference.{name} == candidate.{name})"
                   for name in (policy.get("failure_state_fields") or [])]
        if failure:
            comparison += " && " + " && ".join(failure)
    elif payload:
        comparison += f" && ({payload})"
    return comparison



def simple_helper_atoms(prelude: str) -> dict[str, dict]:
    """Small pure helper atoms whose bodies are safe expression macros.

    This deliberately recognizes only total scalar expression bodies. Anything
    recursive, effectful, trusted, stateful, branchy or capture-prone stays
    opaque instead of being rewritten by the diagnostic comparison.
    """
    pattern = re.compile(
        r"\b(?:(trusted|extern)\s+)?atom\s+(\w+)\s*\(([^)]*)\)\s*->\s*(\w+)\s+"
        r"requires:\s*([^;]+);\s*"
        r"ensures:\s*[^;]+;\s*"
        r"body:\s*\{\s*([^{};]+?)\s*\}", re.S)
    helpers = {}
    for match in pattern.finditer(prelude):
        marker, name, params_text, return_type, requires, body = match.groups()
        if marker:
            continue
        if return_type not in {"i64", "bool", "Str"}:
            continue
        params = []
        try:
            for part in params_text.split(","):
                param_name, param_type = part.strip().split(":", 1)
                if param_type.strip() not in {"i64", "bool", "Str"}:
                    raise ValueError("non-scalar helper parameter")
                params.append((param_name.strip(), param_type.strip()))
        except ValueError:
            continue
        compact_body = body.strip()
        if (not compact_body or len(re.findall(r"\w+|[^\s]", compact_body)) > 40
                or re.search(r"\b(?:let|if|while|atom|trusted|extern|effect)\b", compact_body)):
            continue
        identifiers = set(re.findall(r"\b[A-Za-z_]\w*\b", compact_body))
        allowed = {param_name for param_name, _ in params} | {"true", "false"}
        if identifiers - allowed:
            continue
        requires_identifiers = set(re.findall(r"\b[A-Za-z_]\w*\b", requires))
        if requires_identifiers - allowed:
            continue
        helpers[name] = {"name": name, "params": params, "requires": requires.strip(),
                         "body": compact_body}
    return helpers


def _delimiter_pairs(tokens: list[str], opening: str, closing: str) -> dict[int, int]:
    pairs = {}
    stack = []
    for index, token in enumerate(tokens):
        if token == opening:
            stack.append(index)
        elif token == closing and stack:
            pairs[stack.pop()] = index
    return pairs


def _tokens_expression(tokens: list[str] | tuple[str, ...]) -> str:
    return " ".join(tokens)


def _substitute_params(expression: str, params: list[tuple[str, str]], args: list[str]) -> str:
    """Substitute all helper parameters in one pass so inserted arguments cannot capture."""
    if not params:
        return expression
    replacements = {param_name: f"({arg})" for (param_name, _), arg in zip(params, args)}
    pattern = re.compile(r"\b(?:" + "|".join(re.escape(name) for name, _ in params) + r")\b")
    return pattern.sub(lambda match: replacements[match.group(0)], expression)


def expand_simple_helper_calls(text: str, helpers: dict[str, dict],
                              external_names: set[str] | None = None) -> dict | None:
    """Inline recognized helper calls and record path-sensitive validity constraints.

    The rewriter is intentionally a token transformation over bodies without
    strings or comments. It tracks ``if``/``else`` predicates so a helper's
    ``requires`` clause is imposed only on paths where that call is evaluated:
    unconditional calls constrain the comparison domain directly, while guarded
    calls contribute an implication. The resulting agreement is still diagnostic
    helper-domain evidence rather than a formal equality verdict.
    """
    if re.search(r"//|/\*|\*/|\"|'", text):
        return None
    if re.search(r"^\s*(?!let\b)\w+\s*=\s*[^=]", text, re.M):
        return None
    tokens = re.findall(REWRITE_TOKEN, text)
    if any(token == "=" and (index < 2 or tokens[index - 2] != "let")
           for index, token in enumerate(tokens)):
        return None
    braces = _delimiter_pairs(tokens, "{", "}")
    parens = _delimiter_pairs(tokens, "(", ")")
    calls = []

    class UnsupportedRewrite(Exception):
        pass

    def split_args(start: int, end: int) -> list[list[str]] | None:
        parts = []
        current = []
        depths = {"(": 0, "[": 0, "{": 0}
        closing = {")": "(", "]": "[", "}": "{"}
        for token in tokens[start:end]:
            if token in depths:
                depths[token] += 1
            elif token in closing:
                depths[closing[token]] -= 1
            if token == "," and not any(depths.values()):
                parts.append(current)
                current = []
            else:
                current.append(token)
        parts.append(current)
        return parts if all(parts) else None

    def scan_range(start: int, end: int, path: tuple) -> list[str]:
        out = []
        i = start
        while i < end:
            token = tokens[i]
            if token == "if":
                condition_end = next((j for j in range(i + 1, end) if tokens[j] in {"{", ";"}), end)
                if condition_end >= end or tokens[condition_end] != "{" or condition_end not in braces:
                    out.append(token)
                    i += 1
                    continue
                condition_tokens = scan_tokens(i + 1, condition_end, path)
                condition_text = _tokens_expression(tokens[i + 1:condition_end])
                close = braces[condition_end]
                positive_path = (*path, (condition_text, True))
                then_tokens = scan_range(condition_end + 1, close, positive_path)
                out.extend(["if", *condition_tokens, "{", *then_tokens, "}"])
                i = close + 1
                negative_path = (*path, (condition_text, False))
                if i < end and tokens[i] == "else":
                    if i + 1 < end and tokens[i + 1] == "if":
                        raise UnsupportedRewrite
                    if i + 1 < end and tokens[i + 1] == "{" and i + 1 in braces:
                        else_close = braces[i + 1]
                        else_tokens = scan_range(i + 2, else_close, negative_path)
                        out.extend(["else", "{", *else_tokens, "}"])
                        i = else_close + 1
                    else:
                        out.append("else")
                        i += 1
                continue
            if token in helpers and i + 1 < end and tokens[i + 1] == "(" and i + 1 in parens:
                close = parens[i + 1]
                if close >= end:
                    out.append(token)
                    i += 1
                    continue
                arg_parts = split_args(i + 2, close)
                helper = helpers[token]
                if arg_parts is None or len(arg_parts) != len(helper["params"]):
                    raise UnsupportedRewrite
                args = [_tokens_expression(part) for part in arg_parts]
                if any(re.search(r"\b(?:if|while|let)\b", arg) for arg in args):
                    raise UnsupportedRewrite
                if any(re.search(rf"\b{re.escape(name)}\s*\(", arg)
                       for arg in args for name in helpers):
                    raise UnsupportedRewrite
                local_names = set(re.findall(r"\blet\s+(\w+)\s*=", text))
                if any(set(re.findall(r"\b[A-Za-z_]\w*\b", arg)) & local_names for arg in args):
                    raise UnsupportedRewrite
                if external_names is not None:
                    allowed = external_names | {"true", "false"}
                    if any(set(re.findall(r"\b[A-Za-z_]\w*\b", arg)) - allowed for arg in args):
                        raise UnsupportedRewrite
                path_clauses = [predicate if positive else f"!({predicate})" for predicate, positive in path]
                path_condition = " && ".join(f"({clause})" for clause in path_clauses)
                requires = _substitute_params(helper["requires"], helper["params"], args)
                calls.append({"helper": token, "args": args, "path": path_condition, "requires": requires})
                replacement = _substitute_params(helper["body"], helper["params"], args)
                out.extend(re.findall(REWRITE_TOKEN, f"({replacement})"))
                i = close + 1
                continue
            if token == "{" and i in braces and braces[i] < end:
                close = braces[i]
                out.extend(["{", *scan_range(i + 1, close, path), "}"])
                i = close + 1
                continue
            out.append(token)
            i += 1
        return out

    def scan_tokens(start: int, end: int, path: tuple) -> list[str]:
        return scan_range(start, end, path)

    # `else if` chains need a second branch-consumption parser. They remain opaque
    # rather than being rewritten unsoundly by this deliberately narrow expander.
    if re.search(r"\belse\s+if\b", text):
        return None
    if external_names is not None:
        local_names = set(re.findall(r"\blet\s+(\w+)\s*=", text))
        if local_names & external_names:
            return None
    try:
        rewritten = scan_range(0, len(tokens), ())
    except UnsupportedRewrite:
        return None
    return {"text": _tokens_expression(rewritten), "calls": calls}


def helper_body_compare_text(case: dict, candidate_body: str, variant: str = "buggy") -> tuple[str, dict] | None:
    """Solver harness over the valid helper-call domain with simple helpers inlined."""
    parts = split_port(case["ports"][variant], case["atom"])
    if parts is None:
        return None
    reference = body_inner(parts[2]).strip()
    candidate = candidate_body.strip()
    helpers = simple_helper_atoms(case["prelude"])
    if not helpers or not reference or not candidate:
        return None
    external_names = {name for name, _ in atom_params(case["header"])}
    expanded_reference = expand_simple_helper_calls(reference, helpers, external_names)
    expanded_candidate = expand_simple_helper_calls(candidate, helpers, external_names)
    if expanded_reference is None or expanded_candidate is None:
        return None
    calls = expanded_reference["calls"] + expanded_candidate["calls"]
    if not calls:
        return None
    constraints = []
    for call in calls:
        requires = call["requires"]
        if re.sub(r"[\s()]+", "", requires) == "true":
            continue
        if call["path"]:
            constraint = f"(!({call['path']}) || ({requires}))"
        else:
            constraint = f"({requires})"
        if constraint not in constraints:
            constraints.append(constraint)
    if any(re.search(rf"\b{re.escape(name)}\s*\(", constraint)
           for constraint in constraints for name in helpers):
        return None
    allowed_constraint_names = {name for name, _ in atom_params(case["header"])} | {"true", "false"}
    if any(set(re.findall(r"\b[A-Za-z_]\w*\b", constraint)) - allowed_constraint_names
           for constraint in constraints):
        return None
    params = atom_param_text(case["header"])
    original_requires = atom_requires(case["header"])
    requires = f"({original_requires})"
    if constraints:
        requires += " && " + " && ".join(constraints)
    policy = output_policy(case)
    comparison = output_comparison_expression(case, policy, use_policy=True)
    text = (case["prelude"]
            + f"atom compare_{case['atom']}({params}) -> bool\n"
            + f"    requires: {requires};\n"
            + "    ensures: result == true;\n"
            + "    body: {\n"
            + "        let reference = {\n"
            + textwrap_indent(expanded_reference["text"], "            ") + "\n"
            + "        };\n"
            + "        let candidate = {\n"
            + textwrap_indent(expanded_candidate["text"], "            ") + "\n"
            + "        };\n"
            + f"        {comparison}\n"
            + "    }\n")
    metadata = {"inlined_atoms": sorted({call["helper"] for call in calls}),
                "call_count": len(calls), "domain_constraints": len(constraints)}
    return text, metadata


def output_compare_text(case: dict, candidate_body: str, variant: str = "buggy",
                        use_policy: bool = True) -> str:
    """A solver harness comparing reference and candidate output values.

    Struct payload fields other than ``ok`` are compared on jointly successful
    outputs unless the committed output-equivalence policy marks them as
    meaningful failure-path state. Field relevance and rounding tolerances are
    explicit per-case abstraction adjudications, not inferred verdicts.
    """
    parts = split_port(case["ports"][variant], case["atom"])
    if parts is None:
        raise ValueError("reference port not found")
    _, _, reference_body = parts
    reference = body_inner(reference_body).strip()
    candidate = candidate_body.strip()
    if not reference or not candidate:
        raise ValueError("empty reference or candidate body")
    policy = output_policy(case) if use_policy else {}
    comparison = output_comparison_expression(case, policy, use_policy)
    params = atom_param_text(case["header"])
    requires = atom_requires(case["header"])
    return (case["prelude"]
            + f"atom compare_{case['atom']}({params}) -> bool\n"
            + f"    requires: {requires};\n"
            + "    ensures: result == true;\n"
            + "    body: {\n"
            + "        let reference = {\n"
            + textwrap_indent(reference, "            ") + "\n"
            + "        };\n"
            + "        let candidate = {\n"
            + textwrap_indent(candidate, "            ") + "\n"
            + "        };\n"
            + f"        {comparison}\n"
            + "    }\n")


def textwrap_indent(text: str, prefix: str) -> str:
    return "\n".join(prefix + line if line.strip() else line for line in text.splitlines())


def interaction_inputs(case: dict, policy: dict, key: str) -> list[dict]:
    """Validated committed concrete inputs for bounded native interaction evidence."""
    inputs = policy.get(key) or []
    validated = []
    for interaction_input in inputs:
        values = interaction_input["values"]
        pin_requires(case["header"], values)
        item = {"name": interaction_input["name"], "values": values}
        for optional_key in ("boundary", "reference_domain_error_variants"):
            if optional_key in interaction_input:
                item[optional_key] = interaction_input[optional_key]
        validated.append(item)
    return validated


def bounded_interaction_inputs(case: dict, policy: dict) -> list[dict]:
    """Validated committed concrete inputs for native loop/state interaction evidence."""
    return interaction_inputs(case, policy, "bounded_interaction_inputs")


def error_branch_inputs(case: dict, policy: dict) -> list[dict]:
    """Validated adjudicated success/error inputs for domain-safety fallback evidence."""
    return interaction_inputs(case, policy, "error_branch_inputs")


def bounded_interaction_text(case: dict, candidate_body: str, values: dict,
                             variant: str = "buggy") -> str:
    """A native executable comparing reference and candidate on one concrete input.

    Exit code 0 means the committed adjudicated outputs agree, 42 means they
    observably diverge, and 43 means the input violates the target atom's
    ``requires`` clause. Other nonzero exits are tool/build failures and are
    not semantic evidence.
    """
    parts = split_port(case["ports"][variant], case["atom"])
    if parts is None:
        raise ValueError("reference port not found")
    _, _, reference_body = parts
    reference = body_inner(reference_body).strip()
    candidate = candidate_body.strip()
    if not reference or not candidate:
        raise ValueError("empty reference or candidate body")
    params = atom_params(case["header"])
    if any(name in {"reference", "candidate", "contract_holds"} for name, _ in params):
        raise ValueError("parameter names collide with comparison bindings")
    assignments = [f"let {name} = {mm_literal(values[name])};" for name, _ in params]
    policy = output_policy(case)
    comparison = output_comparison_expression(case, policy, use_policy=True)
    requires = atom_requires(case["header"])
    return (case["prelude"]
            + "atom main() -> i64\n"
            + "    requires: true;\n"
            + "    ensures: true;\n"
            + "    body: {\n"
            + "".join("        " + assignment + "\n" for assignment in assignments)
            + f"        let contract_holds = {requires};\n"
            + "        if !(contract_holds) {\n"
            + "            43\n"
            + "        } else {\n"
            + "            let reference = {\n"
            + "".join("                " + assignment + "\n" for assignment in assignments)
            + textwrap_indent(reference, "                ") + "\n"
            + "            };\n"
            + "            let candidate = {\n"
            + "".join("                " + assignment + "\n" for assignment in assignments)
            + textwrap_indent(candidate, "                ") + "\n"
            + "            };\n"
            + f"            if {comparison} {{ 0 }} else {{ 42 }}\n"
            + "        }\n"
            + "    }\n")


def bounded_interaction_memory_limit() -> int:
    """The memory cap to request, without raising an inherited lower hard limit."""
    try:
        soft, hard = resource.getrlimit(resource.RLIMIT_AS)
    except (OSError, ValueError):
        return BOUNDED_INTERACTION_MEMORY_BYTES
    inherited = [limit for limit in (soft, hard) if limit > 0]
    if inherited:
        return min(BOUNDED_INTERACTION_MEMORY_BYTES, *inherited)
    return BOUNDED_INTERACTION_MEMORY_BYTES


def kill_process_group(process: subprocess.Popen) -> None:
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        return
    except OSError:
        try:
            process.kill()
        except ProcessLookupError:
            return


def run_bounded_interaction_text(mumei_bin: str, text: str, timeout: int) -> dict:
    """Compile and execute one bounded-interaction harness without trusting stdout.

    The compile/link/execute child is fail-closed behind ``prlimit`` with a
    two-GiB address-space limit because candidate bodies can be unreviewed
    model output in a live benchmark. Effect/extern preludes are rejected
    before execution, and the wall-clock timeout bounds each attempt. Resource
    or compiler failures are explicit non-evidence rather than semantic
    divergence.
    """
    started = time.monotonic()
    prlimit = shutil.which("prlimit")
    if prlimit is None:
        return {"result": "error", "error": "prlimit unavailable for bounded interaction memory limit",
                "seconds": time.monotonic() - started, "budget_seconds": timeout}
    with tempfile.TemporaryDirectory(prefix="mumei-bounded-interaction-") as tmp:
        path = Path(tmp) / "interaction.mm"
        path.write_text(text)
        command = [prlimit, f"--as={bounded_interaction_memory_limit()}", "--", mumei_bin, "run", str(path)]
        try:
            process = subprocess.Popen(command, cwd=tmp, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                       text=True, start_new_session=True)
        except OSError as error:
            return {"result": "error", "error": type(error).__name__,
                    "seconds": time.monotonic() - started, "budget_seconds": timeout}
        try:
            _stdout, stderr = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            kill_process_group(process)
            process.communicate()
            return {"result": "error", "error": "TimeoutExpired", "timeout": True,
                    "seconds": time.monotonic() - started, "budget_seconds": timeout}
        except BaseException:
            kill_process_group(process)
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            raise
        return {"exit_code": process.returncode,
                "verification_failed": "Verification failed" in stderr,
                "seconds": time.monotonic() - started, "budget_seconds": timeout}


def candidate_definedness_text(case: dict, candidate_body: str, values: dict,
                               variant: str = "buggy") -> str:
    """A native executable checking only candidate definedness on one concrete input.

    The reference error behavior is not executed here: error-boundary inputs can
    be adjudicated as reference-domain errors for one source variant. Exit 0
    means the candidate is verifiably defined on that input, which is a concrete
    behavioral difference from that adjudicated reference error. Other exits are
    unresolved evidence rather than agreement.
    """
    parts = split_port(case["ports"][variant], case["atom"])
    if parts is None:
        raise ValueError("reference port not found")
    reference = body_inner(parts[2]).strip()
    candidate = candidate_body.strip()
    if not reference or not candidate:
        raise ValueError("empty reference or candidate body")
    params = atom_params(case["header"])
    if any(name == "candidate" for name, _ in params):
        raise ValueError("parameter names collide with comparison bindings")
    assignments = [f"let {name} = {mm_literal(values[name])};" for name, _ in params]
    requires = atom_requires(case["header"])
    return (case["prelude"]
            + "atom main() -> i64\n"
            + "    requires: true;\n"
            + "    ensures: result == 0 || result == 43;\n"
            + "    body: {\n"
            + "".join("        " + assignment + "\n" for assignment in assignments)
            + f"        let contract_holds = {requires};\n"
            + "        if !(contract_holds) {\n"
            + "            43\n"
            + "        } else {\n"
            + "            let candidate = {\n"
            + "".join("                " + assignment + "\n" for assignment in assignments)
            + textwrap_indent(candidate, "                ") + "\n"
            + "            };\n"
            + "            0\n"
            + "        }\n"
            + "    }\n")

def bounded_interaction_equivalence(case: dict, candidate_body: str, mumei_bin: str,
                                    timeout: int, variant: str = "buggy",
                                    input_key: str = "bounded_interaction_inputs") -> dict | None:
    """Concrete native input/state interaction evidence for committed inputs.

    A 42 exit is an observed output divergence on an input that satisfies the
    target contract. Agreement is finite evidence only, so it remains
    ``inconclusive`` rather than ``matched``; it never claims universal equality.
    Error inputs can additionally carry an explicit per-variant adjudication
    that the reference has a domain error there; candidate definedness on such
    an input is diagnostic behavioral divergence, while an unresolved candidate
    remains inconclusive.
    """
    policy = output_policy(case)
    inputs = interaction_inputs(case, policy, input_key)
    if not inputs:
        return None
    if re.search(r"\b(?:extern|effect)\b", case["prelude"]):
        return {"outcome": "unavailable", "reason": "bounded_interaction_effectful_prelude",
                "method": "bounded_native_interaction"}
    attempts = []
    errors = []
    invalid = []
    diverged = []
    for interaction_input in inputs:
        attempt = {"name": interaction_input["name"], "values": interaction_input["values"]}
        for optional_key in ("boundary", "reference_domain_error_variants"):
            if optional_key in interaction_input:
                attempt[optional_key] = interaction_input[optional_key]
        try:
            domain_error_reference = (interaction_input.get("boundary") == "error"
                                      and variant in interaction_input.get("reference_domain_error_variants", []))
            if domain_error_reference:
                text = candidate_definedness_text(case, candidate_body, interaction_input["values"], variant)
                run = run_bounded_interaction_text(mumei_bin, text, timeout)
                if run.get("exit_code") == 0:
                    attempt["result"] = "diverged"
                    attempt["divergence"] = "candidate_defined_on_reference_domain_error"
                    diverged.append(attempt)
                    for key in ("seconds", "budget_seconds"):
                        if key in run:
                            attempt[key] = run[key]
                    attempts.append(attempt)
                    continue
                if run.get("exit_code") == 43:
                    attempt["result"] = "outside_requires"
                    invalid.append(attempt)
                elif run.get("timeout") or run.get("error") or not run.get("verification_failed"):
                    attempt["result"] = "error"
                    errors.append({**attempt, "error": run.get("error"),
                                   "exit_code": run.get("exit_code"),
                                   "timeout": bool(run.get("timeout"))})
                else:
                    attempt["result"] = "unresolved"
                    errors.append({**attempt, "error": "candidate definedness unresolved",
                                   "exit_code": run.get("exit_code"),
                                   "timeout": False})
                for key in ("seconds", "budget_seconds"):
                    if key in run:
                        attempt[key] = run[key]
                attempts.append(attempt)
                continue
            text = bounded_interaction_text(case, candidate_body, interaction_input["values"], variant)
            run = run_bounded_interaction_text(mumei_bin, text, timeout)
        except (KeyError, ValueError, IndexError) as error:
            run = {"result": "error", "error": str(error), "seconds": 0.0, "budget_seconds": timeout}
        if run.get("exit_code") == 0:
            attempt["result"] = "matched"
        elif run.get("exit_code") == 42:
            attempt["result"] = "diverged"
            diverged.append(attempt)
        elif run.get("exit_code") == 43:
            attempt["result"] = "outside_requires"
            invalid.append(attempt)
        else:
            attempt["result"] = "error"
            errors.append({**attempt, "error": run.get("error"), "exit_code": run.get("exit_code"),
                           "timeout": bool(run.get("timeout"))})
        for key in ("seconds", "budget_seconds"):
            if key in run:
                attempt[key] = run[key]
        attempts.append(attempt)
    evidence = {"method": "bounded_native_interaction", "inputs": attempts,
                "interaction": {
                    "expected_executions": len(attempts),
                    "timed_executions": sum("seconds" in attempt for attempt in attempts),
                    "seconds": sum(attempt.get("seconds", 0.0) for attempt in attempts),
                    "budgeted_executions": sum("budget_seconds" in attempt for attempt in attempts),
                    "budget_seconds": sum(attempt.get("budget_seconds", 0.0) for attempt in attempts),
                }}
    if diverged:
        first = diverged[0]
        evidence.update({"outcome": "diverged", "status": "failed",
                         "divergence_input": {"name": first["name"], "values": first["values"]},
                         "diagnostics": [{"atom": "main", "code": "bounded-divergence",
                                          "message": f"bounded native interaction diverged on {first['name']}"}]})
        if first.get("divergence") == "candidate_defined_on_reference_domain_error":
            evidence["reason"] = "error_branch_domain_behavior_diverged"
    elif invalid:
        evidence.update({"outcome": "inconclusive", "status": "error",
                         "reason": "bounded_interaction_input_outside_requires",
                         "failure_kind": "unsupported",
                         "diagnostics": [{"atom": "main", "code": "outside-requires",
                                          "message": "a committed bounded input violates the target requires clause"}]})
    elif errors and all(error.get("result") == "unresolved" for error in errors):
        evidence.update({"outcome": "inconclusive", "status": "success",
                         "reason": "error_branch_candidate_domain_unresolved",
                         "diagnostics": [{"atom": "main", "code": "domain-unresolved",
                                          "message": "candidate definedness is unresolved on an adjudicated reference-domain-error input"}]})
    elif errors:
        timed_out = any(error.get("timeout") for error in errors)
        evidence.update({"outcome": "inconclusive",
                         "status": "timeout" if timed_out else "error",
                         "reason": "bounded_interaction_timeout" if timed_out else "bounded_interaction_tool_failure",
                         "failure_kind": "budget_exhausted" if timed_out else "environment_failure",
                         "diagnostics": [{"atom": "main", "code": "timeout" if timed_out else "tool-failure",
                                          "message": str(errors[0].get("error")
                                                         or f"native interaction exited {errors[0].get('exit_code')}")[:200]}]})
    else:
        evidence.update({"outcome": "inconclusive", "status": "success",
                         "reason": "bounded_interactions_matched",
                         "diagnostics": []})
    return evidence


def verification_measurement(results: list[dict]) -> dict | None:
    measured = [result for result in results
                if any(isinstance(result.get(key), (int, float)) and not isinstance(result.get(key), bool)
                       for key in ("seconds", "budget_seconds"))]
    if not measured:
        return None
    return {
        "expected_calls": len(results),
        "timed_calls": sum(isinstance(result.get("seconds"), (int, float))
                           and not isinstance(result.get("seconds"), bool) for result in results),
        "seconds": sum(result.get("seconds", 0.0) for result in results
                       if isinstance(result.get("seconds"), (int, float))
                       and not isinstance(result.get("seconds"), bool)),
        "budgeted_calls": sum(isinstance(result.get("budget_seconds"), (int, float))
                              and not isinstance(result.get("budget_seconds"), bool) for result in results),
        "budget_seconds": sum(result.get("budget_seconds", 0.0) for result in results
                              if isinstance(result.get("budget_seconds"), (int, float))
                              and not isinstance(result.get("budget_seconds"), bool)),
    }


def domain_safety_compare_failure(result: dict) -> bool:
    """Whether every refutation diagnostic is a runtime-domain safety impossibility."""
    diagnostics = result.get("diagnostics") or []
    if result.get("outcome") != "refuted" or not diagnostics:
        return False
    fragments = ("potential out-of-bounds", "potential division by zero", "precondition (requires) not satisfied")
    return all(any(fragment in diagnostic.get("message", "").lower() for fragment in fragments)
               for diagnostic in diagnostics)


def output_equivalence(case: dict, candidate_body: str, mumei_bin: str, timeout: int,
                       variant: str = "buggy") -> dict:
    """Diagnostic reference-vs-candidate output equality evidence.

    ``matched`` is exact solver equality. ``diverged`` means a separating input
    remains after the committed relevance/rounding/failure-state adjudication;
    a difference confined to those boundary regions is explicitly inconclusive
    rather than blocking evidence. Loop-containing bodies do not use solver
    equality because loop-invariant abstraction can manufacture spurious
    differences even between two copies of the same reference body. Cases with
    committed concrete inputs instead use bounded native interaction: observed
    divergence is evidence, while finite agreement remains inconclusive.
    Runtime-domain-safety refutations can fall back to committed success/error
    inputs only when every solver diagnostic is a potential bounds/division
    failure or an opaque helper/system-boundary precondition failure; this
    bounded evidence never rewrites a formal verdict.
    """
    try:
        parts = split_port(case["ports"][variant], case["atom"])
        reference = body_inner(parts[2]) if parts else ""
        if re.search(r"\bwhile\b", reference) or re.search(r"\bwhile\b", candidate_body):
            bounded = bounded_interaction_equivalence(case, candidate_body, mumei_bin, timeout, variant)
            if bounded is not None:
                return bounded
            return {"outcome": "unavailable", "reason": "loop_equivalence_unverified",
                    "method": "solver_output_compare"}
        text = output_compare_text(case, candidate_body, variant, use_policy=False)
        policy = output_policy(case)
        if any(finding.get("kind") == "vacuous_spec"
               for finding in lint_contract(atom_requires(case["header"]), "result == result")):
            return {"outcome": "unavailable", "reason": "vacuous_compare_domain",
                    "method": "solver_output_compare"}
    except (KeyError, ValueError, IndexError) as error:
        return {"outcome": "unavailable", "reason": str(error), "method": "solver_output_compare"}
    helpers = re.findall(r"\batom\s+(\w+)\s*\(", case["prelude"])
    opaque_calls = sorted({name for name in helpers
                           if re.search(rf"\b{re.escape(name)}\s*\(", reference)
                           or re.search(rf"\b{re.escape(name)}\s*\(", candidate_body)})

    def classify(result: dict) -> str:
        postcondition_failure = any("Postcondition" in diagnostic["message"]
                                    for diagnostic in result["diagnostics"])
        if result["outcome"] == "proven":
            return "matched"
        if result["outcome"] == "refuted" and postcondition_failure and not opaque_calls:
            return "diverged"
        return "inconclusive"

    verifications = []
    exact_verification = verify_text(mumei_bin, text, timeout)
    verifications.append(exact_verification)
    exact_outcome = classify(exact_verification)
    outcome = exact_outcome
    verification = exact_verification
    if exact_outcome == "inconclusive" and domain_safety_compare_failure(exact_verification):
        bounded = bounded_interaction_equivalence(case, candidate_body, mumei_bin, timeout, variant,
                                                  input_key="error_branch_inputs")
        if bounded is not None and bounded.get("reason") != "bounded_interaction_effectful_prelude":
            bounded["error_branch_domain_safety_fallback"] = True
            bounded["solver_output"] = {"outcome": exact_outcome, "status": exact_verification["status"],
                                        "diagnostics": exact_verification["diagnostics"][:2]}
            measurement = verification_measurement([exact_verification])
            if measurement:
                bounded["verification"] = measurement
            if bounded.get("reason") == "bounded_interactions_matched":
                bounded["reason"] = "error_branch_bounded_interactions_matched"
            if opaque_calls:
                bounded["opaque_atom_calls"] = opaque_calls
            return bounded
    boundary_only = False
    operational_policy = any(key in policy for key in
                             ("field_relevance", "failure_state_fields", "rounding_tolerance_fields"))
    return_type = atom_return_type(case["header"])
    failure_payload_boundary = False
    if return_type not in {"i64", "bool", "Str"}:
        names = [name for name, _ in struct_field_types(case["prelude"], return_type)]
        failure_payload_boundary = "ok" in names
    if exact_outcome == "diverged" and (operational_policy or failure_payload_boundary):
        adjusted_text = output_compare_text(case, candidate_body, variant, use_policy=True)
        adjusted_verification = verify_text(mumei_bin, adjusted_text, timeout)
        verifications.append(adjusted_verification)
        adjusted_outcome = classify(adjusted_verification)
        verification = adjusted_verification
        if adjusted_outcome == "matched":
            outcome = "inconclusive"
            boundary_only = True
        else:
            outcome = adjusted_outcome
    helper_comparison = None
    helper_verification = None
    if opaque_calls and outcome == "inconclusive":
        prepared = helper_body_compare_text(case, candidate_body, variant)
        if prepared is not None:
            helper_text, helper_comparison = prepared
            helper_verification = verify_text(mumei_bin, helper_text, timeout)
            verifications.append(helper_verification)
            helper_postcondition_failure = any("Postcondition" in diagnostic["message"]
                                               for diagnostic in helper_verification["diagnostics"])
            helper_comparison["status"] = helper_verification["status"]
            helper_comparison["diagnostics"] = helper_verification["diagnostics"][:2]
            if helper_verification["outcome"] == "refuted" and helper_postcondition_failure:
                outcome = "diverged"
                verification = helper_verification
                helper_comparison["outcome"] = "diverged"
            elif helper_verification["outcome"] == "proven":
                helper_comparison["outcome"] = "valid_domain_matched"
            else:
                helper_comparison["outcome"] = "inconclusive"
    evidence = {"outcome": outcome, "method": "solver_output_compare",
                "status": verification["status"],
                "diagnostics": verification["diagnostics"][:2]}
    if boundary_only:
        evidence["reason"] = "abstraction_boundary_only"
        evidence["exact_output"] = {"outcome": exact_outcome, "status": exact_verification["status"],
                                    "diagnostics": exact_verification["diagnostics"][:2]}
    if policy:
        evidence["comparison_policy"] = policy
    if opaque_calls:
        evidence["opaque_atom_calls"] = opaque_calls
        final_postcondition_failure = any("Postcondition" in diagnostic["message"]
                                          for diagnostic in verification["diagnostics"])
        if verification["outcome"] == "refuted" and final_postcondition_failure and not boundary_only:
            evidence["reason"] = "opaque_atom_call_counterexample"
    if helper_comparison:
        evidence["helper_body_comparison"] = helper_comparison
        if helper_comparison.get("outcome") == "diverged":
            evidence["reason"] = "helper_body_domain_diverged"
        elif helper_comparison.get("outcome") == "valid_domain_matched" and not boundary_only:
            evidence["reason"] = "helper_body_valid_domain_matched"
    measurement = verification_measurement(verifications)
    if measurement:
        evidence["verification"] = measurement
    for key in ("failure_kind", "seconds", "budget_seconds"):
        if key in verification:
            evidence[key] = verification[key]
    return evidence


REQUIRES_CONTRADICTION = re.compile(r"Spec contradiction in atom '[^']*': requires")


def port_verdict(mumei_bin: str, port_text: str, atom: str, values: dict, timeout: int = 120) -> dict:
    """breaks / holds / outside requires / inconclusive for a port on one concrete input."""
    res = verify_text(mumei_bin, pinned_port(port_text, atom, values), timeout)
    verdict = {"refuted": "breaks", "proven": "holds"}.get(res["outcome"], "inconclusive")
    if verdict == "inconclusive" and any(REQUIRES_CONTRADICTION.search(d["message"]) for d in res["diagnostics"]):
        verdict = "outside requires"
    measured = {k: res[k] for k in ("failure_kind", "seconds", "budget_seconds") if k in res}
    return {"verdict": verdict, "status": res["status"],
            "diagnostics": [d["message"][:200] for d in res["diagnostics"]][:2], **measured}


def replay_inputs(case: dict) -> tuple[list[dict], str]:
    """Concrete replay inputs for one benchmark case and their fixture hash."""
    import hashlib

    path = REPO_ROOT / case["dir"] / "replay.json"
    text = path.read_text()
    return json.loads(text)["inputs"], hashlib.sha256(text.encode()).hexdigest()


GATE_LINT_KINDS = frozenset({
    "silent_repair", "missing_modeled_operation", "guard_folding", "self_call", "success_flag_rewrite",
})


def blocking_lint_findings(findings: list[dict]) -> list[dict]:
    """High-confidence lint findings that can block fidelity acceptance by themselves.

    Guard-count differences remain recorded warnings, but `added_guard` or
    `removed_guard` alone does not block: fixed-side translations can carry a
    legitimate guard shape that differs from the hand-written reference.
    """
    return [finding for finding in findings if finding.get("kind") in GATE_LINT_KINDS]
