#!/usr/bin/env python3
"""Mutation control for the contract benchmark: does each contract reject small changes to the fixed port?

The contract benchmark checks one planted defect per case. A contract can
refute that one defect and still accept many other wrong bodies. This script
makes first-order mutants of every fixed reference port in proofs/ and
verifies each one under the unchanged contract:

  relational   <  <=  >  >=  ==  !=   (each swapped with its neighbour)
  logical      &&  ||
  arithmetic   +  -
  constant     an integer literal n becomes n + 1

Only the atom body is mutated; the prelude, the contract and the loop
`invariant:`/`decreases:` annotations stay fixed (changing an annotation only
breaks the proof, not the code).
Mutants whose text equals another mutant, or the original, are dropped.
A mutant is killed when mumei refutes it, survives when mumei proves it, and
is invalid when it does not verify either way (type errors, timeouts). The
mutation score is killed / (killed + survived). A survivor is either a gap in
the contract or an equivalent mutant (same behaviour on every input the
contract allows); MUTATION.md lists them for review.

`--check` re-derives the mutants from the committed ports offline (no
Mumei) and fails when the recorded result or MUTATION.md is out of date.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import json
import os
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_contract_bench as cb  # noqa: E402

RESULT = cb.PROOFS_ROOT / "mutation.json"
REPORT = cb.PROOFS_ROOT / "MUTATION.md"

SWAPS = {"<": "<=", "<=": "<", ">": ">=", ">=": ">", "==": "!=", "!=": "==",
         "&&": "||", "||": "&&", "+": "-", "-": "+"}
OPERATOR = {"<": "relational", "<=": "relational", ">": "relational", ">=": "relational",
            "==": "relational", "!=": "relational", "&&": "logical", "||": "logical",
            "+": "arithmetic", "-": "arithmetic"}
ANNOTATION = re.compile(r"(?m)^[ \t]*(invariant|decreases)\s*:[^\n]*")
TOKEN = re.compile(r"//[^\n]*|=>|->|<=|>=|==|!=|&&|\|\||[<>+\-]|\b\d+\b")
OUTCOME = {"refuted": "killed", "proven": "survived"}

# Per-mutant verifier metadata: which contract mechanism refuted the mutant,
# classified from the refutation diagnostics. The harness is single-verifier
# (mumei core, Z3 discharge), so the meaningful per-mutant attribution is the
# mechanism inside that verifier rather than a verifier identity, which is
# constant and already recorded in the top-level ``verifier`` block.
KILL_MECHANISMS = (
    ("postcondition", re.compile(r"Postcondition")),
    ("call_precondition", re.compile(r"precondition")),
    ("runtime_safety", re.compile(r"Potential ")),
    ("loop_invariant", re.compile(r"[Ii]nvariant")),
    ("termination", re.compile(r"[Tt]ermination|[Dd]ecreases")),
)


def kill_mechanism(row: dict) -> str | None:
    """Classify which contract mechanism refuted a killed mutant.

    Purely derived from the refutation diagnostics already embedded in the
    row's ``message``, so older mutation.json files can be re-derived without
    re-running the verifier. Returns None for non-killed rows and
    ``other_refutation`` when no known class matches.
    """
    if row.get("outcome") != "killed":
        return None
    message = row.get("message", "")
    for mechanism, pattern in KILL_MECHANISMS:
        if pattern.search(message):
            return mechanism
    return "other_refutation"


def _skip_string_or_comment(body: str, index: int, end: int) -> int | None:
    if body.startswith("//", index):
        newline = body.find("\n", index, end)
        return end if newline < 0 else newline + 1
    if body[index] not in ("'", '"'):
        return None
    quote = body[index]
    index += 1
    while index < end:
        if body[index] == "\\":
            index += 2
        elif body[index] == quote:
            return index + 1
        else:
            index += 1
    return end


def _top_level_separators(body: str, start: int, end: int, separator: str) -> list[int]:
    opening = {"{": "}", "[": "]", "(": ")"}
    stack = []
    positions = []
    i = start
    while i < end:
        skipped = _skip_string_or_comment(body, i, end)
        if skipped is not None:
            i = skipped
            continue
        char = body[i]
        if char in opening:
            stack.append(opening[char])
        elif stack and char == stack[-1]:
            stack.pop()
        elif char == separator and not stack:
            positions.append(i)
        i += 1
    return positions


def _brace_spans(body: str) -> list[tuple[int, int]]:
    stack = []
    spans = []
    i = 0
    while i < len(body):
        skipped = _skip_string_or_comment(body, i, len(body))
        if skipped is not None:
            i = skipped
            continue
        if body[i] == "{":
            stack.append(i)
        elif body[i] == "}" and stack:
            spans.append((stack.pop(), i))
        i += 1
    return spans


def _skip_trivia(body: str, start: int, end: int) -> int:
    i = start
    while i < end:
        if body[i].isspace():
            i += 1
        elif body.startswith("//", i):
            newline = body.find("\n", i, end)
            i = end if newline < 0 else newline + 1
        else:
            break
    return i


def _is_false_literal(body: str, start: int, end: int) -> bool:
    i = _skip_trivia(body, start, end)
    if not body.startswith("false", i):
        return False
    i += len("false")
    if i < end and (body[i].isalnum() or body[i] == "_"):
        return False
    return _skip_trivia(body, i, end) == end


def _error_payload_value_spans(body: str) -> list[tuple[int, int]]:
    value_spans = []
    for brace_start, brace_end in _brace_spans(body):
        if not re.search(r"[A-Za-z_]\w*\s*$", body[:brace_start]):
            continue
        separators = _top_level_separators(body, brace_start + 1, brace_end, ",")
        field_ranges = []
        start = brace_start + 1
        for separator in separators:
            field_ranges.append((start, separator))
            start = separator + 1
        field_ranges.append((start, brace_end))

        fields = []
        has_error_flag = False
        for field_start, field_end in field_ranges:
            colons = _top_level_separators(body, field_start, field_end, ":")
            if not colons:
                continue
            colon = colons[0]
            name = body[field_start:colon].strip()
            if not re.fullmatch(r"[A-Za-z_]\w*", name):
                continue
            value_start = colon + 1
            fields.append((value_start, field_end))
            if name == "ok" and _is_false_literal(body, value_start, field_end):
                has_error_flag = True
        if has_error_flag:
            value_spans.extend(fields)
    return value_spans


def mutants(body: str) -> list[dict]:
    """First-order mutants of a body, in source order, without duplicates or no-ops."""
    out, seen = [], {body}
    proof_only = [a.span() for a in ANNOTATION.finditer(body)]
    # Native functions raise or return an error with no payload, so these mutants test the port encoding, not the specimen.
    error_payload_values = _error_payload_value_spans(body)
    for m in TOKEN.finditer(body):
        tok = m.group(0)
        if tok.startswith("//") or tok in ("=>", "->") or any(lo <= m.start() < hi for lo, hi in proof_only):
            continue
        if tok.isdigit():
            if any(lo <= m.start() < hi for lo, hi in error_payload_values):
                continue
            op, new = "constant", str(int(tok) + 1)
        else:
            op, new = OPERATOR[tok], SWAPS[tok]
        text = body[:m.start()] + new + body[m.end():]
        if text in seen:
            continue
        seen.add(text)
        out.append({"op": op, "at": m.start(), "from": tok, "to": new})
    return out


def apply(body: str, mutant: dict) -> str:
    at = mutant["at"]
    assert body[at:at + len(mutant["from"])] == mutant["from"]
    return body[:at] + mutant["to"] + body[at + len(mutant["from"]):]


def split_fixed(case: dict) -> tuple[str, str]:
    prelude, header, body = cb.split_port(case["ports"]["fixed"], case["atom"])
    return prelude + header, body


def context(body: str, mutant: dict, width: int = 50) -> str:
    """The mutated line around the change, trimmed, for the report."""
    text = apply(body, mutant)
    at, stop = mutant["at"], mutant["at"] + len(mutant["to"])
    line_start = text.rfind("\n", 0, at) + 1
    line_end = text.find("\n", stop)
    line_end = len(text) if line_end < 0 else line_end
    lo, hi = max(line_start, at - width), min(line_end, stop + width)
    snippet = " ".join(text[lo:hi].split())
    return ("… " if lo > line_start else "") + snippet + (" …" if hi < line_end else "")


REQUIRES_RE = re.compile(r"^\s*requires:\s*(.*?);\s*$", re.M)
ATOM_SIG_RE = re.compile(r"(?:trusted\s+)?atom\s+(\w+)\s*\(([^)]*)\)\s*->\s*(\w+)")
STRUCT_RE = re.compile(r"struct\s+(\w+)\s*\{([^}]*)\}")
SCALAR_TYPES = {"i64", "bool", "Str"}


def struct_scalar_fields(prelude: str, ret: str) -> list[str] | None:
    """Field names when `ret` is a struct declared in the prelude with only scalar fields.

    Struct equality is not a mumei spec operator, so equivalence probes for
    struct-returning atoms compare field by field.  A struct with a non-scalar
    (nested struct or array) field is unsupported and the caller falls through
    to the normal kill check.
    """
    if ret in SCALAR_TYPES:
        return None
    for match in STRUCT_RE.finditer(prelude):
        if match.group(1) != ret:
            continue
        fields = []
        for part in match.group(2).split(","):
            part = part.strip()
            if not part:
                continue
            name, _, typ = part.partition(":")
            if typ.strip() not in SCALAR_TYPES:
                return None
            fields.append(name.strip())
        return fields or None
    return None


def body_inner(body: str) -> str:
    """The expression inside `body: { ... }`, without the wrapper."""
    text = body.strip()
    assert text.startswith("body:")
    text = text[len("body:"):].strip()
    assert text.startswith("{") and text.endswith("}")
    return text[1:-1].strip()


def split_statements(inner: str) -> tuple[str, str] | None:
    """Split a body inner into (statements-with-trailing-semicolons, final expression).

    Statements are split at top-level semicolons (brace depth zero).  Returns
    None when the shape is unusual or when the body is a bare expression —
    callers then use the inline form or emit no probe, keeping exclusion
    proof-only.
    """
    depth = 0
    parts = []
    start = 0
    for i, ch in enumerate(inner):
        if ch in "{(":
            depth += 1
        elif ch in "})":
            depth -= 1
            if depth < 0:
                return None
        elif ch == ";" and depth == 0:
            parts.append(inner[start:i + 1])
            start = i + 1
    if depth != 0:
        return None
    tail = inner[start:].strip()
    if not tail or not parts:
        return None
    return "".join(parts).strip(), tail


def probe_text(head: str, body: str, mutant: dict) -> str | None:
    """Full verification input: prelude plus the synthetic equivalence probe atom."""
    # head may hold several atoms; the LAST one is the mutation target — its
    # declaration begins the header portion.  Prelude is everything before it.
    starts = [mm.start() for mm in re.finditer(r"^(?:trusted\s+)?atom\s+\w+\s*\(", head, re.M)]
    if not starts:
        return None
    prelude = head[:starts[-1]]
    header = head[starts[-1]:]
    probe = None
    sig = ATOM_SIG_RE.search(header)
    req = REQUIRES_RE.search(header)
    if sig and req:
        _name, params, ret = sig.groups()
        original = body_inner(body)
        mutated = body_inner(apply(body, mutant))
        if original != mutated:
            comparison = None
            fields = struct_scalar_fields(prelude, ret)
            if fields is not None:
                comparisons = " && ".join(
                    f"probe_original.{field} == probe_mutated.{field}" for field in fields
                )
                comparison = (
                    f"        let probe_original = ({original});\n"
                    f"        let probe_mutated = ({mutated});\n"
                    f"        {comparisons}\n"
                )
            elif ret == "Str" and split_statements(original) is None:
                # Str is owned; the ownership checker rejects moving it twice in a body comparison.
                probe = (
                    f"atom mutant_equivalence_probe({params}) -> Str\n"
                    f"    requires: {req.group(1)};\n"
                    f"    ensures: result == ({original});\n"
                    f"    body: {{\n"
                    f"        {mutated}\n"
                    f"    }}\n"
                )
            elif ret in SCALAR_TYPES:
                split = split_statements(original)
                m_split = split_statements(mutated)
                if split is None or m_split is None:
                    comparison = f"        ({original})\n        ==\n        ({mutated})\n"
                else:
                    # Loop bodies are statement sequences, which mumei cannot
                    # embed in a parenthesized expression.  Re-emit them as
                    # sequential chunks: the original statements run first and
                    # their result is captured, then the mutated statements
                    # re-run with fresh `let` bindings (shadowing is legal in
                    # mumei bodies) and the two results are compared.  Whether
                    # the proof goes through still depends on the loop
                    # invariants characterising the result precisely enough —
                    # unprovable probes fall through like any other.
                    o_stmts, o_tail = split
                    m_stmts, m_tail = m_split
                    comparison = (
                        f"        {o_stmts}\n"
                        f"        let probe_original_result = {o_tail};\n"
                        f"        {m_stmts}\n"
                        f"        let probe_mutated_result = {m_tail};\n"
                        f"        probe_original_result == probe_mutated_result\n"
                    )
            else:
                comparison = None
            if comparison is not None:
                probe = (
                    f"atom mutant_equivalence_probe({params}) -> bool\n"
                    f"    requires: {req.group(1)};\n"
                    f"    ensures: result == true;\n"
                    f"    body: {{\n"
                    + comparison
                    + f"    }}\n"
                )
    return (prelude + probe) if probe else None


def run_case(case: dict, mumei_bin: str, timeout: int) -> dict:
    head, body = split_fixed(case)
    out = {"id": case["id"], "language": case["language"], "function": case["function"],
           "case_hash": case["case_hash"]}
    # A refutation only kills a mutant if the unmutated fixed port is proven by the same build.
    baseline_result = cb.verify_text(mumei_bin, head + body, timeout)
    baseline = baseline_result["outcome"]
    out["baseline_check"] = baseline_result
    if baseline != "proven":
        return {**out, "baseline": baseline, "mutants": []}
    rows = []
    for mt in mutants(body):
        # Honest equivalence exclusion: a mutant leaves the scored pool only when
        # mumei itself proves the probe atom — original and mutant bodies agree on
        # the whole requires domain.  Anything short of a proof (refuted,
        # inconclusive, unsupported struct equality, solver timeout) falls through
        # to the normal kill check, so exclusion can never hide a killable mutant.
        probe = probe_text(head, body, mt)
        if probe is not None:
            eq = cb.verify_text(mumei_bin, probe, timeout)
            if eq["outcome"] == "proven":
                row = {**mt, "outcome": "equivalent", "status": eq["status"],
                       "message": "mumei-proven semantic equivalence on the requires domain"}
                for key in ("seconds", "budget_seconds"):
                    if key in eq:
                        row[key] = eq[key]
                rows.append(row)
                continue
        res = cb.verify_text(mumei_bin, head + apply(body, mt), timeout)
        msg = res["diagnostics"][0]["message"].splitlines()[0][:200] if res["diagnostics"] else ""
        row = {**mt, "outcome": OUTCOME.get(res["outcome"], "invalid"), "status": res["status"],
               "message": msg}
        for key in ("failure_kind", "seconds", "budget_seconds"):
            if key in res:
                row[key] = res[key]
        mechanism = kill_mechanism(row)
        if mechanism is not None:
            row["kill_mechanism"] = mechanism
        rows.append(row)
    return {**out, "baseline": baseline, "mutants": rows}


def mutation_failure_kind(row: dict) -> str | None:
    """The mutually exclusive reason an invalid mutant did not yield a verdict."""
    if row.get("outcome") != "invalid":
        return None
    explicit = row.get("failure_kind")
    if explicit in cb.FAILURE_KINDS:
        return explicit
    synthetic = {"outcome": "inconclusive", "status": row.get("status", ""),
                 "diagnostics": [{"message": row.get("message", "")}]}
    return cb.failure_kind(synthetic) or "inconclusive"


def verification_measurements(cases: list[dict]) -> dict:
    """Wall time and declared timeout budget over baseline plus mutant verifier calls."""
    expected = timed = budgeted = 0
    seconds = budget = 0.0
    for case in cases:
        slots = []
        if "baseline" in case:
            check = case.get("baseline_check")
            slots.append(check if isinstance(check, dict) else {})
        slots.extend(m if isinstance(m, dict) else {} for m in case.get("mutants", []))
        expected += len(slots)
        for slot in slots:
            value = slot.get("seconds")
            if cb.numeric_measurement(value):
                seconds += value
                timed += 1
            value = slot.get("budget_seconds")
            if cb.numeric_measurement(value):
                budget += value
                budgeted += 1
    return {"seconds": round(seconds, 1), "timed_calls": timed, "expected_calls": expected,
            "budget_seconds": round(budget, 1), "budgeted_calls": budgeted}


def baseline_tally(cases: list[dict]) -> dict:
    counts = {"cases": len(cases), "proven": 0, "false_positive": 0,
              "unsupported": 0, "inconclusive": 0, "environment_failure": 0, "budget_exhausted": 0}
    for case in cases:
        baseline = case.get("baseline")
        if baseline == "proven":
            counts["proven"] += 1
        elif baseline == "refuted":
            counts["false_positive"] += 1
        else:
            check = case.get("baseline_check")
            if isinstance(check, dict) and check.get("outcome") == "inconclusive":
                kind = cb.failure_kind(check) or "inconclusive"
            else:
                kind = "inconclusive"
            counts[kind] += 1
    return counts


def tally(rows: list[dict]) -> dict:
    t = {"mutants": len(rows), "killed": 0, "survived": 0, "invalid": 0, "equivalent": 0,
         "unsupported": 0, "inconclusive": 0, "environment_failure": 0, "budget_exhausted": 0}
    for r in rows:
        t[r["outcome"]] += 1
        kind = mutation_failure_kind(r)
        if kind:
            t[kind] += 1
    decided = t["killed"] + t["survived"]
    t["score"] = round(t["killed"] / decided, 3) if decided else None
    return t


def render(doc: dict) -> str:
    cases = doc["cases"]
    every = [m for c in cases for m in c["mutants"]]
    total = tally(every)
    ver = doc.get("verifier") or {}
    out = ["# Mutation control", "",
           "<!-- Generated by scripts/run_mutation_control.py; do not edit by hand. -->", "",
           f"First-order mutants of the {len(cases)} fixed reference ports in the contract benchmark, each verified "
           "under the unchanged contract. A killed mutant is refuted, a surviving one is proven — potential "
           "false acceptance unless the mutant is equivalent. Invalid outcomes are separated into unsupported "
           "input/capability, residual "
           "inconclusive outcome, environment failure and budget exhaustion. Score = killed / (killed + survived).", "",
           f"Verifier: {ver.get('version') or 'unknown'}" + (f" at `{ver['commit'][:12]}`" if ver.get("commit") else ""), "",
           "| | Mutants | Killed | Potential false acceptance | Unsupported | Inconclusive | Env failure | Budget exhausted | Score |",
           "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]

    def row(label, t):
        score = "—" if t["score"] is None else f"{t['score']:.0%}"
        return (f"| {label} | {t['mutants']} | {t['killed']} | {t['survived']} | {t['unsupported']} | "
                f"{t['inconclusive']} | {t['environment_failure']} | {t['budget_exhausted']} | {score} |")
    out.append(row("**all**", total))
    if total["equivalent"]:
        out += ["",
                f"{total['equivalent']} mutant(s) are excluded from every scored pool above as **proven-equivalent**: "
                "mumei itself verified a probe atom asserting original and mutant bodies agree on the whole requires "
                "domain. Exclusion is proof-only and conservative — anything short of a proof stays in the pool — so "
                "it cannot hide a killable mutant, only remove noise that inflates the survivor count."]
    for lang in cb.LANGUAGES:
        rows = [m for c in cases if c["language"] == lang for m in c["mutants"]]
        if rows:
            out.append(row(lang, tally(rows)))
    for op in ("relational", "logical", "arithmetic", "constant"):
        rows = [m for m in every if m["op"] == op]
        if rows:
            out.append(row(f"{op} mutants", tally(rows)))

    bases = baseline_tally(cases)
    measured = verification_measurements(cases)
    time_text = "—" if measured["timed_calls"] == 0 else f"{measured['seconds']:.1f}s"
    budget_text = "—" if measured["budgeted_calls"] == 0 else f"{measured['budget_seconds']:.1f}s"
    out += ["",
            "Baseline fixed ports: "
            f"{bases['proven']} proven, {bases['false_positive']} false positive, {bases['unsupported']} unsupported, "
            f"{bases['inconclusive']} inconclusive, {bases['environment_failure']} environment failure, "
            f"{bases['budget_exhausted']} budget exhausted. A non-proven baseline yields no mutation score for that "
            "case, so missing coverage cannot make the control pass.", "",
            "## Verifier measurement", "",
            "Measured wall time and declared timeout budget cover the baseline and mutant verifier calls below. "
            "Per-call temporary source preparation, verifier execution and result classification inside "
            "`verify_text` are included; mutation generation, report rendering and runner orchestration stay "
            "outside. Historical rows keep unknown timing visible instead of looking fully instrumented.", "",
            "| Measurement | Time | Budget |", "|---|---:|---:|",
            f"| Verifier calls | {time_text} / {measured['timed_calls']} of {measured['expected_calls']} calls | "
            f"{budget_text} / {measured['budgeted_calls']} of {measured['expected_calls']} calls |"]
    mechanisms: dict[str, int] = {}
    for c in cases:
        for m in c["mutants"]:
            if "kill_mechanism" in m:
                mechanisms[m["kill_mechanism"]] = mechanisms.get(m["kill_mechanism"], 0) + 1
    if mechanisms:
        out += ["", "Kills by contract mechanism (which part of the contract refuted the mutant): "
                + ", ".join(f"{mechanism} {count}" for mechanism, count in sorted(mechanisms.items(),
                        key=lambda item: -item[1])) + "."]
    no_mutants = [c["id"] for c in cases if not c["mutants"] and c.get("baseline") == "proven"]
    if no_mutants:
        out += ["", "Ports with no mutable token: " + ", ".join(f"`{i}`" for i in no_mutants) + "."]
    not_scored = [c["id"] for c in cases if not c["mutants"] and c.get("baseline") != "proven"]
    if not_scored:
        out += ["", "Cases with no mutant verifier calls because the baseline fixed port was not proven: "
                + ", ".join(f"`{i}`" for i in not_scored) + "."]
    out += ["", "A survivor is either a behaviour the contract does not pin down or an equivalent mutant. "
            "The benchmark contracts state one requirement each, so survivors in unrelated parts of a body "
            "are expected; they show how much of the body a contract constrains, not a defect in the "
            "benchmark.", "", "## Surviving mutants", ""]
    bodies = doc.get("_bodies", {})
    any_survivor = False
    for c in cases:
        surv = [m for m in c["mutants"] if m["outcome"] == "survived"]
        if not surv:
            continue
        any_survivor = True
        t = tally(c["mutants"])
        out.append(f"- `{c['id']}` ({c['language']}, `{c['function']}`): {t['survived']} of {t['mutants']}")
        body = bodies.get(c["id"])
        for m in surv:
            where = f" — `{context(body, m)}`" if body else ""
            out.append(f"  - {m['op']} `{m['from']}` → `{m['to']}` at {m['at']}{where}")
    if not any_survivor:
        out.append("None.")
    out.append("")
    return "\n".join(out)


def bodies_for(cases: list[dict]) -> dict:
    return {c["id"]: split_fixed(c)[1] for c in cases}


def check(cases: list[dict]) -> list[str]:
    if not RESULT.is_file():
        return [f"{RESULT.relative_to(cb.REPO_ROOT)} is missing; run scripts/run_mutation_control.py"]
    doc = json.loads(RESULT.read_text())
    problems = []
    if not (doc.get("verifier") or {}).get("commit"):
        problems.append("mutation.json does not record the mumei commit it was verified with")
    recorded = {}
    for c in doc["cases"]:
        if c["id"] in recorded:
            problems.append(f"{c['id']}: recorded more than once")
        recorded[c["id"]] = c
    for c in cases:
        r = recorded.pop(c["id"], None)
        if r is None:
            problems.append(f"{c['id']}: no mutation result")
            continue
        if r["case_hash"] != c["case_hash"]:
            problems.append(f"{c['id']}: port or contract changed since the mutation run")
            continue
        if r.get("baseline") != "proven":
            problems.append(f"{c['id']}: the unmutated fixed port was not proven ({r.get('baseline')}), "
                            "so its mutants cannot be scored")
            continue
        want = mutants(split_fixed(c)[1])
        got = [{k: m[k] for k in ("op", "at", "from", "to")} for m in r["mutants"]]
        if got != want:
            problems.append(f"{c['id']}: recorded mutants differ from the mutants of the current port")
        bad = [m for m in r["mutants"] if m.get("outcome") not in ("killed", "survived", "invalid", "equivalent")]
        if bad:
            problems.append(f"{c['id']}: {len(bad)} mutant(s) without a valid outcome")
        bad_kind = [m for m in r["mutants"]
                    if "failure_kind" in m and (m.get("failure_kind") not in cb.FAILURE_KINDS
                                                or m.get("outcome") != "invalid")]
        if bad_kind:
            problems.append(f"{c['id']}: {len(bad_kind)} mutant(s) without a valid failure kind")
        baseline_check = r.get("baseline_check")
        if baseline_check is not None and (
                not isinstance(baseline_check, dict) or baseline_check.get("outcome") != r.get("baseline")):
            problems.append(f"{c['id']}: baseline measurement does not match the recorded baseline outcome")
        if isinstance(baseline_check, dict) and "failure_kind" in baseline_check and (
                baseline_check.get("failure_kind") not in cb.FAILURE_KINDS
                or baseline_check.get("outcome") != "inconclusive"):
            problems.append(f"{c['id']}: baseline measurement has an invalid failure kind")
        mech_bad = [m for m in r["mutants"]
                    if ("kill_mechanism" in m) != (m.get("outcome") == "killed")
                    or ("kill_mechanism" in m and m["kill_mechanism"] != kill_mechanism(m))]
        if mech_bad:
            problems.append(f"{c['id']}: {len(mech_bad)} mutant(s) with missing or inconsistent kill mechanism")
        slots = ([baseline_check] if isinstance(baseline_check, dict) else []) + r["mutants"]
        bad_measurement = [m for m in slots for key in ("seconds", "budget_seconds")
                           if key in m and not cb.numeric_measurement(m[key])]
        if bad_measurement:
            problems.append(f"{c['id']}: verifier time or budget is not numeric")
    problems += [f"{i}: mutation result for a case that no longer exists" for i in sorted(recorded)]
    if not problems:
        expected = render({**doc, "_bodies": bodies_for(cases)})
        if not REPORT.is_file() or REPORT.read_text() != expected:
            problems.append(f"{REPORT.relative_to(cb.REPO_ROOT)} is out of date; run --render-only")
    return problems


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--only", action="append", help="limit to these defect ids (merged into the committed result)")
    p.add_argument("--jobs", type=int, default=4, help="mutants verified in parallel")
    p.add_argument("--timeout", type=int, default=120, help="per-verification timeout in seconds")
    p.add_argument("--mumei-bin", default=os.environ.get("MUMEI_BIN") or shutil.which("mumei"),
                   help="mumei binary (default: $MUMEI_BIN, then mumei on PATH)")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="validate the committed result offline")
    mode.add_argument("--render-only", action="store_true", help="re-render MUTATION.md")
    return p


def main(argv: list[str]) -> int:
    args = build_parser().parse_args(argv)
    cases, errors = cb.load_cases()
    if args.check:
        problems = errors + check(cases)
        for msg in problems:
            print(f"error: {msg}", file=sys.stderr)
        print(f"{len(cases)} cases, {len(problems)} problem(s)")
        return 1 if problems else 0
    if errors:
        for msg in errors:
            print(f"error: {msg}", file=sys.stderr)
        return 1
    if args.render_only:
        doc = json.loads(RESULT.read_text())
        REPORT.write_text(render({**doc, "_bodies": bodies_for(cases)}))
        return 0
    if not args.mumei_bin:
        raise SystemExit("mumei binary not found; pass --mumei-bin or set MUMEI_BIN")
    todo = [c for c in cases if not args.only or c["id"] in set(args.only)]
    verifier = cb.verifier_identity(args.mumei_bin)
    if args.only:
        if not RESULT.is_file():
            raise SystemExit(f"{RESULT.relative_to(cb.REPO_ROOT)} does not exist yet; run every case before using --only")
        if json.loads(RESULT.read_text()).get("verifier") != verifier:
            raise SystemExit(f"{RESULT.relative_to(cb.REPO_ROOT)} was recorded with another mumei build; "
                             "rerun every case instead of using --only")
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        done = {r["id"]: r for r in pool.map(lambda c: run_case(c, args.mumei_bin, args.timeout), todo)}
    if args.only:
        old = {c["id"]: c for c in json.loads(RESULT.read_text())["cases"]}
        done = {**old, **done}
    doc = {"recorded_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
           "verifier": verifier,
           "cases": [done[c["id"]] for c in cases if c["id"] in done]}
    RESULT.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
    REPORT.write_text(render({**doc, "_bodies": bodies_for(cases)}))
    print(f"mutation: {tally([m for c in doc['cases'] for m in c['mutants']])} -> {RESULT.relative_to(cb.REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
