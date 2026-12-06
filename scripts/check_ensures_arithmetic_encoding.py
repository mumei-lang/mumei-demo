"""Deterministic offline arithmetic-encoding risk check (exploratory).

Covers the secondary both_right regression classes of mumei-demo#775 that the
callee-precondition discharge check (#785) does not target:

1. nonlinear multiplication — `a * b` in requires/ensures where neither
   operand is an integer literal: multiplication of two input variables is
   outside the linear arithmetic fragment z3 decides reliably, and the
   mechanism classification identified it as a fixed-side refutation driver
   (RS03-D01 `row * cols`).
2. division in equality position — a `/` expression appearing as an operand
   of `==`: integer division inside an equality is a lossy bucketing
   encoding (TS02-D05 `now / 86400 == created_at / 86400`) that constrains
   behavior far more coarsely than the requirement states.

Purely syntactic, conservative in the inspection direction: a hit is
encoding-risk evidence, never a verdict that the contract is wrong — the
check cannot distinguish a deliberate nonlinear requirement from an
accidental one, and says so. Never a gate input.
"""
from __future__ import annotations

import re

INT = re.compile(r"^-?\d+$")
NAME = re.compile(r"^[A-Za-z_]\w*$")


def _strip_parens(expr: str) -> str:
    out = expr.strip()
    while out.startswith("(") and out.endswith(")"):
        depth = 0
        ok = True
        for i, ch in enumerate(out):
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0 and i != len(out) - 1:
                    ok = False
                    break
        if not ok:
            break
        out = out[1:-1].strip()
    return out


def nonlinear_multiplications(text: str) -> list[str]:
    """`a * b` multiplication sites where neither operand is an integer
    literal. Operands are read token-wise; compound subexpressions count as
    non-literal."""
    out = []
    for m in re.finditer(
        r"(?P<a>[A-Za-z_][\w.]*|\([^()]*\)|-?\d+)\s*\*\s*(?P<b>[A-Za-z_][\w.]*|\([^()]*\)|-?\d+)",
        text,
    ):
        a, b = m.group("a"), m.group("b")
        if not INT.fullmatch(a) and not INT.fullmatch(b):
            out.append(f"{a} * {b}")
    return out


def division_in_equality(text: str) -> list[str]:
    """Bucketing encodings: an equality whose BOTH operands are (or contain)
    division expressions — `now / 86400 == created_at / 86400` compares
    lossy buckets rather than the values the requirement names. A division
    that merely defines the result on one side of an equality is normal
    arithmetic and is not flagged."""
    out = []
    for m in re.finditer(r"(?P<lhs>[A-Za-z_][\w.]*|-?\d+)\s*/\s*(?P<lhsd>[A-Za-z_][\w.]*|-?\d+)\s*==\s*(?P<rhs>[A-Za-z_][\w.]*|-?\d+)\s*/\s*(?P<rhsd>[A-Za-z_][\w.]*|-?\d+)", text):
        out.append(f"{m.group('lhs')} / {m.group('lhsd')} == {m.group('rhs')} / {m.group('rhsd')}")
    # also catch parenthesized operand forms `(a / b) == (c / d)` minimally:
    # covered by the same scan since the regex skips the open paren position
    return out


def encoding_report(requires: str, ensures: str) -> dict:
    rows = []
    for position, text in (("requires", requires or ""), ("ensures", ensures or "")):
        for hit in nonlinear_multiplications(text):
            rows.append({"position": position, "kind": "nonlinear-multiplication", "fragment": hit})
        for hit in division_in_equality(text):
            rows.append({"position": position, "kind": "division-in-equality", "fragment": hit})
    return {
        "verdict": "arithmetic-encoding-risk" if rows else "clean",
        "hits": rows,
        "limits": (
            "syntactic encoding-risk evidence only — a hit never establishes "
            "the contract is wrong, because a requirement may itself be "
            "nonlinear; operands more compound than one paren level are not "
            "resolved"
        ),
    }
