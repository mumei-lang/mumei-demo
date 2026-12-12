"""Pinned replay-witness evaluator for iteration-2 vacuity scaffolding.

Extracts a requires-region SAT witness from the verifier's requires_witness
output surface (mumei#1682) on a control spec (candidate requires + ensures
false), then independently replays the witness values against the requires
expression inside a bounded fragment. The evaluator is outcome-blind: it takes
candidate bytes (and an optional plan digest binding) only — never measurement
outcomes or reports.

Verdicts — deliberately disjoint from the iteration-2 admission vocabulary:
`retained`/`excluded` there mean pinned BASELINE defect witness retention, a
different unimplemented lane. This evaluator NEVER emits those words.
- nonempty_witness_replayed: witness present, provenance complete, replay
  inside the bounded fragment evaluates the requires clause to true —
  requires-region non-emptiness scaffolding ONLY, never correctness, adequacy,
  detection, separation, resolution, baseline-witness retention, or
  semantic-equivalence evidence
- witness_inconsistent: replay inside the bounded fragment evaluates the
  requires clause to false — the producer witness contradicts the requires
  expression it claims to satisfy; the scaffolding claim collapses
- unknown: unsupported syntax/type, incomplete provenance, division by zero in
  replay, missing or non-scaffolding boundary text, or any ambiguity — fail closed
- not_established: witness absent, verifier output missing/unparseable, binary
  too old to carry the witness surface, or solver never produced a definitive
  sat — fail closed; control failure is NEVER promoted to resolution
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import evidence_containment as ec  # noqa: E402

SCHEMA = "mumei-demo.replay-witness-evaluation/v1"

BOUNDARY = (
    "requires-region non-emptiness scaffolding only — never correctness, adequacy, "
    "detection, separation, resolution, or semantic-equivalence evidence; control "
    "failure is never promoted to resolution"
)

VERDICT_VOCABULARY = {"nonempty_witness_replayed", "witness_inconsistent", "unknown", "not_established"}
# the iteration-2 admission validator's retained/excluded vocabulary is pinned
# BASELINE defect witness retention only — this evaluator must never emit it
ADMISSION_ONLY_VOCABULARY = {"retained", "excluded"}

INTEGER_TYPES = {"i8", "i16", "i32", "i64", "u8", "u16", "u32", "u64", "isize", "usize"}


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()



class Unsupported(Exception):
    pass


class ReplayUnknown(Exception):
    pass


# ---------------------------------------------------------------------------
# bounded-fragment expression parser/evaluator
# ---------------------------------------------------------------------------

_TOKEN_RE = re.compile(r"""
    \s*(?:(?P<int>\d+)|(?P<ident>[A-Za-z_][A-Za-z0-9_]*)|
    (?P<op>&&|\|\||==|!=|<=|>=|<|>|\+|-|\*|/|%|!|\(|\)))
""", re.VERBOSE)


def _tokenize(expr: str) -> list:
    tokens = []
    pos = 0
    while pos < len(expr):
        m = _TOKEN_RE.match(expr, pos)
        if not m:
            if expr[pos:].strip() == "":
                break
            raise Unsupported(f"unparseable token at position {pos}: {expr[pos:pos + 12]!r}")
        pos = m.end()
        if m.group("int") is not None:
            tokens.append(("int", int(m.group("int"))))
        elif m.group("ident") is not None:
            tokens.append(("ident", m.group("ident")))
        else:
            tokens.append(("op", m.group("op")))
    return tokens


class _Parser:
    """Recursive-descent parser for the bounded fragment: integer literals,
    boolean literals, parameter identifiers, && || ! == != < <= > >= + - * / %
    and parentheses. Anything else is Unsupported."""

    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def peek(self):
        return self.tokens[self.pos] if self.pos < len(self.tokens) else (None, None)

    def next(self):
        tok = self.peek()
        self.pos += 1
        return tok

    def expect_op(self, op):
        kind, val = self.next()
        if kind != "op" or val != op:
            raise Unsupported(f"expected {op!r}, got {val!r}")

    def parse(self):
        node = self.parse_or()
        if self.pos != len(self.tokens):
            raise Unsupported("trailing tokens after expression")
        return node

    def parse_or(self):
        left = self.parse_and()
        while self.peek() == ("op", "||"):
            self.next()
            left = ("or", left, self.parse_and())
        return left

    def parse_and(self):
        left = self.parse_eq()
        while self.peek() == ("op", "&&"):
            self.next()
            left = ("and", left, self.parse_eq())
        return left

    def parse_eq(self):
        left = self.parse_cmp()
        while self.peek() in (("op", "=="), ("op", "!=")):
            op = self.next()[1]
            left = ("eq" if op == "==" else "ne", left, self.parse_cmp())
        return left

    def parse_cmp(self):
        left = self.parse_add()
        while self.peek() in (("op", "<"), ("op", "<="), ("op", ">"), ("op", ">=")):
            op = self.next()[1]
            left = ({"<": "lt", "<=": "le", ">": "gt", ">=": "ge"}[op], left, self.parse_add())
        return left

    def parse_add(self):
        left = self.parse_mul()
        while self.peek() in (("op", "+"), ("op", "-")):
            op = self.next()[1]
            left = ("add" if op == "+" else "sub", left, self.parse_mul())
        return left

    def parse_mul(self):
        left = self.parse_unary()
        while self.peek() in (("op", "*"), ("op", "/"), ("op", "%")):
            op = self.next()[1]
            left = ({"*": "mul", "/": "div", "%": "mod"}[op], left, self.parse_unary())
        return left

    def parse_unary(self):
        if self.peek() == ("op", "!"):
            self.next()
            return ("not", self.parse_unary())
        if self.peek() == ("op", "-"):
            self.next()
            return ("neg", self.parse_unary())
        return self.parse_atom()

    def parse_atom(self):
        kind, val = self.next()
        if kind == "int":
            return ("lit", val)
        if kind == "ident":
            if val == "true":
                return ("lit", True)
            if val == "false":
                return ("lit", False)
            if val == "result":
                raise Unsupported("'result' is not a requires parameter")
            return ("var", val)
        if kind == "op" and val == "(":
            node = self.parse_or()
            self.expect_op(")")
            return node
        raise Unsupported(f"unexpected token {val!r}")


def _trunc_div(a: int, b: int) -> int:
    if b == 0:
        raise ReplayUnknown("division by zero in replay")
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q


def _trunc_mod(a: int, b: int) -> int:
    if b == 0:
        raise ReplayUnknown("modulo by zero in replay")
    return a - _trunc_div(a, b) * b


def _eval(node, values: dict) -> object:
    tag = node[0]
    if tag == "lit":
        return node[1]
    if tag == "var":
        if node[1] not in values:
            raise Unsupported(f"identifier {node[1]!r} absent from witness")
        return values[node[1]]
    if tag == "neg":
        v = _eval(node[1], values)
        if not isinstance(v, int) or isinstance(v, bool):
            raise Unsupported("unary minus on non-integer")
        return -v
    if tag == "not":
        v = _eval(node[1], values)
        if not isinstance(v, bool):
            raise Unsupported("logical not on non-boolean")
        return not v
    if tag in ("and", "or"):
        a = _eval(node[1], values)
        b = _eval(node[2], values)
        if not isinstance(a, bool) or not isinstance(b, bool):
            raise Unsupported("boolean connective on non-boolean operand")
        return (a and b) if tag == "and" else (a or b)
    a = _eval(node[1], values)
    b = _eval(node[2], values)
    if isinstance(a, bool) or isinstance(b, bool):
        if isinstance(a, bool) != isinstance(b, bool):
            # python conflates True == 1 — mumei typing never equates bool with
            # integer, so mixed equality is outside the honest fragment
            raise Unsupported("mixed boolean/integer equality")
        if tag in ("eq", "ne"):
            return (a == b) if tag == "eq" else (a != b)
        raise Unsupported("arithmetic/comparison on boolean operand")
    if not isinstance(a, int) or not isinstance(b, int):
        raise Unsupported("operand of unsupported type")
    if tag == "eq":
        return a == b
    if tag == "ne":
        return a != b
    if tag == "lt":
        return a < b
    if tag == "le":
        return a <= b
    if tag == "gt":
        return a > b
    if tag == "ge":
        return a >= b
    if tag == "add":
        return a + b
    if tag == "sub":
        return a - b
    if tag == "mul":
        return a * b
    if tag == "div":
        return _trunc_div(a, b)
    if tag == "mod":
        return _trunc_mod(a, b)
    raise Unsupported(f"unknown node {tag!r}")


def replay_witness_values(requires_expr: str, witness: dict, types: dict) -> dict:
    """Independently replay witness values against the requires expression inside
    the bounded fragment. Returns consistent=True/False, or unsupported with a
    reason. Never executes anything but pure integer/boolean arithmetic."""
    typed_values = {}
    problems = []
    for name, raw in witness.items():
        ptype = types.get(name)
        if ptype == "bool":
            # solver witnesses surface booleans as exactly "true"/"false" — any
            # other spelling, numeric form, or non-string is malformed input
            if raw == "true":
                typed_values[name] = True
            elif raw == "false":
                typed_values[name] = False
            else:
                problems.append(f"{name}: bool witness value {raw!r} is not exactly 'true' or 'false'")
            continue
        if ptype not in INTEGER_TYPES:
            problems.append(f"{name}: type {ptype!r} outside the integer/boolean bounded fragment")
            continue
        if not isinstance(raw, str) or not re.fullmatch(r"-?\d+", raw):
            problems.append(f"{name}: witness value {raw!r} not an integer string")
            continue
        typed_values[name] = int(raw)
    if problems:
        return {"consistent": None, "unsupported": problems}
    try:
        tokens = _tokenize(requires_expr)
        node = _Parser(tokens).parse()
    except Unsupported as exc:
        return {"consistent": None, "unsupported": [f"requires expression outside the bounded fragment: {exc}"]}
    try:
        result = _eval(node, typed_values)
    except ReplayUnknown as exc:
        return {"consistent": None, "unknown": [str(exc)]}
    except Unsupported as exc:
        return {"consistent": None, "unsupported": [str(exc)]}
    if not isinstance(result, bool):
        return {"consistent": None, "unsupported": ["requires expression did not evaluate to boolean"]}
    return {"consistent": result, "unsupported": []}


# ---------------------------------------------------------------------------
# control-spec construction + witness extraction
# ---------------------------------------------------------------------------

def build_control_spec(candidate: dict) -> str:
    """Control spec bytes: candidate requires verbatim, ensures false, trivial
    body. The ensures:false control makes spec validation surface the
    requires-region SAT witness when — and only when — the region is non-empty."""
    atom = candidate["atom"]
    params = ", ".join(f"{p['name']}: {p['type']}" for p in candidate["params"])
    ret = "i64"
    struct_defs = "".join(s + "\n" for s in candidate.get("struct_defs") or [])
    return (
        f"{struct_defs}atom control_{atom}({params}) -> {ret}\n"
        f"  requires: {candidate['requires']};\n"
        f"  ensures: false;\n"
        f"  body: {{\n    0\n  }}\n"
    )


def extract_control_witness(control_spec_bytes: str, mumei_bin: str) -> dict:
    """Run the verifier on the control spec and extract the requires witness.
    not_established — never skip — when the binary is missing/too old, output
    unparseable, witness absent, or the failure is not ensures_unsat."""
    with tempfile.TemporaryDirectory(prefix="witness-control-") as tmp:
        spec = Path(tmp) / "control.mm"
        spec.write_text(control_spec_bytes, encoding="utf-8")
        try:
            proc = subprocess.run(
                [mumei_bin, "verify", str(spec), "--json"],
                cwd=tmp, text=True, capture_output=True, timeout=120, check=False,
            )
        except (subprocess.TimeoutExpired, OSError) as exc:
            return {"status": "not_established", "reason": f"verifier failed to run: {type(exc).__name__} — fail closed"}
        try:
            verdict = json.loads(proc.stdout)
        except json.JSONDecodeError:
            return {"status": "not_established", "reason": "verifier stdout unparseable — fail closed"}
    witness = verdict.get("requires_witness")
    provenance = verdict.get("requires_witness_provenance")
    boundary = verdict.get("requires_witness_boundary")
    failure_type = verdict.get("failure_type")
    if witness is None:
        if failure_type == "ensures_unsat":
            reason = "ensures_unsat observed but no requires_witness in output — binary witness surface absent or solver result not definitive-sat; fail closed, never a success signal"
        elif failure_type == "requires_unsat":
            reason = "requires region is unsat — no non-emptiness witness can exist; witness absence is never a success signal"
        else:
            reason = f"no requires_witness in verifier output (failure_type {failure_type!r}) — witness absence is never a success signal"
        return {"status": "not_established", "reason": reason, "failure_type": failure_type}
    if failure_type != "ensures_unsat":
        return {"status": "not_established", "reason": f"witness present but failure_type {failure_type!r} is not ensures_unsat — unexpected surface shape, fail closed"}
    if not isinstance(provenance, dict) or provenance.get("complete") is not True:
        return {"status": "not_established", "reason": "witness provenance incomplete — producer claim insufficient for replay, fail closed"}
    # never trust producer wording implicitly: the boundary text must carry the
    # scaffolding non-claim shape, or the surface is not the contract we replay against
    if not isinstance(boundary, str) or "scaffolding" not in boundary or "not correctness" not in boundary:
        return {"status": "not_established", "reason": "requires_witness_boundary missing or lacks the scaffolding non-claim shape — producer surface not the pinned contract, fail closed"}
    return {
        "status": "measured",
        "witness": witness,
        "witness_provenance": provenance,
        "witness_boundary": boundary,
        "failure_type": failure_type,
    }


def evaluate_replay_witness(candidate: dict, mumei_bin: str, *, plan_digest: str | None = None) -> dict:
    """Outcome-blind replay-witness evaluation. Inputs are the candidate bytes
    (and an optional plan digest binding) only — never measurement outcomes or
    reports. Fail closed on every ambiguity."""
    control = build_control_spec(candidate)
    extraction = extract_control_witness(control, mumei_bin)
    artifact = {
        "schema": SCHEMA,
        "atom": candidate.get("atom"),
        "plan_digest": plan_digest,
        "control_spec_sha256": _sha256(control.encode()),
        "extraction": {k: v for k, v in extraction.items() if k != "witness"},
        "boundary": BOUNDARY,
        "outcome_blind": "inputs are candidate bytes, the optional plan digest, and the control witness only — measurement outcomes/reports are never read",
    }
    if extraction["status"] != "measured":
        artifact["verdict"] = "not_established"
        artifact["reason"] = extraction["reason"]
        return artifact
    witness = extraction["witness"]
    provenance = extraction["witness_provenance"]
    types = candidate.get("types") or {}
    values_meta = provenance.get("values") or {}
    raised = all(values_meta.get(name, {}).get("status") == "raised" for name in witness)
    if not raised:
        artifact["verdict"] = "unknown"
        artifact["reason"] = "provenance reports non-raised witness values — fail closed"
        artifact["witness_sha256"] = _sha256(json.dumps(witness, sort_keys=True).encode())
        artifact["witness_raw_values"] = witness
        return artifact
    replay = replay_witness_values(candidate["requires"], witness, types)
    artifact["witness_sha256"] = _sha256(json.dumps(witness, sort_keys=True).encode())
    # raw witness values are auxiliary replay evidence: they let an independent
    # consumer recompute replay.consistent without trusting the producer's
    # evaluation. they are never a classification decision-table input — the
    # verdict logic above is computed before this inclusion and never reads
    # them back. round-3 bundles omitted them and the consumer could not
    # independently recompute replay.consistent (26/26 rows missing_evidence);
    # round-4 packaging requires their inclusion verbatim.
    artifact["witness_raw_values"] = witness
    artifact["witness_raw_values_boundary"] = (
        "auxiliary replay evidence only — independent-recomputation input for "
        "replay.consistent; never a classification decision-table input, never "
        "correctness, adequacy, or resolution evidence"
    )
    artifact["replay"] = replay
    if replay.get("unsupported"):
        artifact["verdict"] = "unknown"
        artifact["reason"] = "requires expression or witness outside the bounded fragment — fail closed: " + "; ".join(replay["unsupported"])
    elif replay.get("unknown"):
        artifact["verdict"] = "unknown"
        artifact["reason"] = "replay inconclusive — fail closed: " + "; ".join(replay["unknown"])
    elif replay["consistent"] is True:
        artifact["verdict"] = "nonempty_witness_replayed"
        artifact["reason"] = "witness replay inside the bounded fragment satisfies the requires expression — requires-region non-emptiness scaffolding only, never resolution, adequacy, or baseline-witness retention"
    elif replay["consistent"] is False:
        artifact["verdict"] = "witness_inconsistent"
        artifact["reason"] = "witness replay inside the bounded fragment contradicts the requires expression — the producer witness is inconsistent; scaffolding claim collapses"
    else:
        artifact["verdict"] = "unknown"
        artifact["reason"] = "replay produced no consistency verdict — fail closed"
    return artifact


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Pinned replay-witness evaluator — requires-region non-emptiness scaffolding only")
    parser.add_argument("candidate_json", type=Path, help="iteration-2 candidate JSON bytes")
    parser.add_argument("--mumei-bin", required=True)
    parser.add_argument("--plan-digest", default=None)
    parser.add_argument("--output", type=Path, default=None)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    candidate = json.loads(args.candidate_json.read_text(encoding="utf-8"))
    artifact = evaluate_replay_witness(candidate, args.mumei_bin, plan_digest=args.plan_digest)
    text = json.dumps(artifact, indent=2, sort_keys=True) + "\n"
    if args.output:
        ec.write_bytes_once_or_identical(args.output, text.encode("utf-8"))
    print(json.dumps({"verdict": artifact["verdict"], "reason": artifact["reason"]}, indent=2))
    return 0 if artifact["verdict"] in VERDICT_VOCABULARY else 1


if __name__ == "__main__":
    sys.exit(main())
