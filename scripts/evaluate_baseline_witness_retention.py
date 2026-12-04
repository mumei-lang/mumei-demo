"""Independent pinned baseline defect witness retention evaluator.

For a candidate contract's requires clause and a digest-pinned specimen-level
baseline defect witness (proofs/<lang>/<specimen>/<DEFECT>/replay.json pinned
in proofs/replacement_recheck/baseline_defect_witnesses.json — deliberately OUTSIDE vendored/ so the measurement chain fail-closed invariant stays intact), decide
whether the witness input is inside the candidate-admitted input region.

Verdicts — this vocabulary is pinned BASELINE defect witness retention only.
It must never be used for the direct requires-witness vacuity evaluator
(replay_requires_witness.py emits nonempty_witness_replayed etc. — a disjoint
vocabulary by design):
- retained: witness keys exactly match candidate params, the requires clause
  parses inside the bounded fragment, and substitution evaluates to true —
  the pinned witness is inside the candidate-admitted region
- excluded: same but the substitution evaluates to false — the candidate
  contract does not admit the defect witness input and must never be counted
  as resolving the defect through it
- unknown: param mismatch, missing/extra key, fragment-outside syntax, type
  mismatch, malformed bool, mixed bool/int equality, integer range overflow,
  division by zero in replay, digest tampering, missing witness — fail closed
- not_established: evaluator inputs malformed or the pin manifest itself is
  unreadable/invalid — no evaluation happened

Nothing here is correctness, adequacy, separation, resolution, detection, or
semantic-equivalence evidence. The witness is a caller-supplied fixture
witness regardless of provenance class; provenance is recorded, never
promoted. No mumei binary execution — pure integer/boolean evaluation only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path, PurePosixPath

SCHEMA = "mumei-demo.baseline-witness-retention-evaluation/v0"
MANIFEST_SCHEMA = "mumei-demo.baseline-defect-witnesses/v0"
VERDICTS = {"retained", "excluded", "unknown", "not_established"}

BOUNDARY = (
    "pinned baseline defect witness retention evaluation only — never correctness, "
    "adequacy, separation, resolution, detection, host correctness, or "
    "semantic-equivalence evidence; the witness is a caller-supplied fixture "
    "witness whatever its provenance class"
)

# the direct requires-witness vacuity evaluator's vocabulary must never appear
# in this evaluator's verdicts — retention and vacuity scaffolding are disjoint
VACUITY_ONLY_VOCABULARY = {"nonempty_witness_replayed", "witness_inconsistent"}

I64_MIN = -(2**63)
I64_MAX = 2**63 - 1

INTEGER_TYPES = {"i8", "i16", "i32", "i64", "u8", "u16", "u32", "u64", "isize", "usize"}
INT_RANGES = {
    "i8": (-(2**7), 2**7 - 1), "i16": (-(2**15), 2**15 - 1),
    "i32": (-(2**31), 2**31 - 1), "i64": (I64_MIN, I64_MAX),
    "u8": (0, 2**8 - 1), "u16": (0, 2**16 - 1),
    "u32": (0, 2**32 - 1), "u64": (0, 2**64 - 1),
    "isize": (I64_MIN, I64_MAX), "usize": (0, 2**64 - 1),
}


class Unsupported(Exception):
    pass


class ReplayUnknown(Exception):
    pass


class NotEstablished(Exception):
    """Input artifact invalid — no evaluation happened. Distinct from unknown,
    which is an executed evaluation hitting a fail-closed boundary."""


_TOKEN_RE = re.compile(r"""
    \s*(?:(?P<int>\d+)|(?P<ident>[A-Za-z_][A-Za-z0-9_]*)|
    (?P<op>&&|\|\||==|!=|<=|>=|<|>|\+|-|\*|/|%|!|\(|\)))
""", re.VERBOSE)


def _tokenize(expr: str):
    tokens = []
    pos = 0
    while pos < len(expr):
        m = _TOKEN_RE.match(expr, pos)
        if not m:
            raise Unsupported(f"unlexable at offset {pos}")
        pos = m.end()
        if m.lastgroup == "int":
            tokens.append(("int", int(m.group())))
        elif m.lastgroup == "ident":
            tokens.append(("ident", m.group().strip()))
        else:
            tokens.append(("op", m.group().strip()))
    return tokens


class _Parser:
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
        if (kind, val) != ("op", op):
            raise Unsupported(f"expected {op!r}, found {val!r}")

    def parse(self):
        node = self.parse_or()
        if self.pos != len(self.tokens):
            raise Unsupported("trailing tokens")
        return node

    def parse_or(self):
        left = self.parse_and()
        while self.peek() == ("op", "||"):
            self.next()
            left = ("or", left, self.parse_and())
        return left

    def parse_and(self):
        left = self.parse_cmp()
        while self.peek() == ("op", "&&"):
            self.next()
            left = ("and", left, self.parse_cmp())
        return left

    def parse_cmp(self):
        left = self.parse_add()
        while self.peek() in (("op", "=="), ("op", "!="), ("op", "<"), ("op", "<="), ("op", ">"), ("op", ">=")):
            op = self.next()[1]
            tag = {"==": "eq", "!=": "ne", "<": "lt", "<=": "le", ">": "gt", ">=": "ge"}[op]
            left = (tag, left, self.parse_add())
        return left

    def parse_add(self):
        left = self.parse_mul()
        while self.peek() in (("op", "+"), ("op", "-")):
            op = self.next()[1]
            left = ({"+": "add", "-": "sub"}[op], left, self.parse_mul())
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


def _trunc_div(a, b):
    if b == 0:
        raise ReplayUnknown("division by zero in replay")
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q


def _trunc_mod(a, b):
    if b == 0:
        raise ReplayUnknown("modulo by zero in replay")
    return a - _trunc_div(a, b) * b


def _eval(node, values):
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


def load_manifest(root: Path) -> dict:
    path = root / "proofs" / "replacement_recheck" / "baseline_defect_witnesses.json"
    try:
        manifest = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        raise NotEstablished(f"witness manifest unreadable: {exc}") from exc
    if not isinstance(manifest, dict) or manifest.get("schema") != MANIFEST_SCHEMA:
        raise NotEstablished("witness manifest schema mismatch")
    if not isinstance(manifest.get("witnesses"), list):
        raise NotEstablished("witness manifest missing witnesses list")
    seen: set[str] = set()
    for entry in manifest["witnesses"]:
        if not isinstance(entry, dict):
            raise NotEstablished("witness manifest entry is not an object")
        for key in ("defect_id", "replay_path", "sha256"):
            if not isinstance(entry.get(key), str) or not entry[key]:
                raise NotEstablished(f"witness manifest entry missing required string key {key!r}")
        if entry["defect_id"] in seen:
            raise NotEstablished(f"duplicate defect_id {entry['defect_id']} in manifest — ambiguous pin, fail closed")
        seen.add(entry["defect_id"])
    return manifest


def load_pinned_witness(root: Path, defect_id: str) -> dict:
    """Load witness bytes for a defect id, verifying the digest pin exactly.
    A tampered or missing witness is unknown, never silently skipped."""
    manifest = load_manifest(root)
    entries = [w for w in manifest["witnesses"] if w.get("defect_id") == defect_id]
    if not entries:
        raise ReplayUnknown(f"no pinned witness for defect {defect_id}")
    entry = entries[0]
    # replay_path must be a relative path inside the repo's proofs/ tree —
    # absolute paths or traversal outside the repository are malformed evidence
    # references even when the digest happens to match
    rel = PurePosixPath(entry["replay_path"])
    if (
        rel.is_absolute()
        or ".." in rel.parts
        or not rel.parts
        or rel.parts[0] != "proofs"
    ):
        raise ReplayUnknown(f"witness replay_path {entry['replay_path']!r} is not a repo-relative proofs/ path — malformed evidence reference")
    path = root / Path(*rel.parts)
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise ReplayUnknown(f"witness bytes unreadable: {exc}") from exc
    if hashlib.sha256(data).hexdigest() != entry.get("sha256"):
        raise ReplayUnknown(f"witness digest mismatch for {defect_id} — pinned bytes were modified")
    try:
        doc = json.loads(data)
    except json.JSONDecodeError as exc:
        raise ReplayUnknown(f"pinned witness bytes are malformed JSON: {exc}") from exc
    if not isinstance(doc, dict):
        raise ReplayUnknown("pinned witness document is not an object")
    inputs = doc.get("inputs")
    if not isinstance(inputs, list):
        raise ReplayUnknown("pinned witness inputs missing or not a list")
    # exactly one input named "counterexample" is required — a missing or
    # duplicated counterexample is ambiguous/malformed, never a silent fallback
    counterexamples = [i for i in inputs if isinstance(i, dict) and i.get("name") == "counterexample"]
    if len(counterexamples) != 1:
        raise ReplayUnknown(f"pinned witness must declare exactly one counterexample input, found {len(counterexamples)} — ambiguous or malformed")
    cx = counterexamples[0]
    if not isinstance(cx.get("values"), dict):
        raise ReplayUnknown("witness input values missing or malformed")
    return {
        "values": cx["values"],
        "provenance_classification": entry.get("witness_provenance_classification", "undeclared"),
        "defect_id": defect_id,
    }


def evaluate_retention(
    candidate_requires: str,
    candidate_params: list[str],
    candidate_types: dict[str, str],
    defect_id: str,
    root: Path,
) -> dict:
    """Evaluate whether the pinned baseline defect witness for defect_id is
    inside the candidate-admitted input region. Exact-set param match is
    mandatory; witness keys are never silently ignored or padded."""
    result = {
        "schema": SCHEMA,
        "defect_id": defect_id,
        "boundary": BOUNDARY,
    }
    try:
        witness = load_pinned_witness(root, defect_id)
    except NotEstablished as exc:
        result.update(verdict="not_established", reason=str(exc))
        return result
    except ReplayUnknown as exc:
        result.update(verdict="unknown", reason=str(exc))
        return result

    values = witness["values"]
    result["witness_provenance_classification"] = witness["provenance_classification"]

    witness_keys = set(values)
    param_keys = set(candidate_params)
    if witness_keys != param_keys:
        missing = sorted(param_keys - witness_keys)
        extra = sorted(witness_keys - param_keys)
        result.update(
            verdict="unknown",
            reason=f"witness keys do not exactly match candidate params; missing={missing} extra={extra}",
        )
        return result

    typed_values = {}
    for name in candidate_params:
        raw = values[name]
        ptype = candidate_types.get(name)
        # type metadata is mandatory for every candidate parameter — untyped
        # evaluation is never allowed to reach a verdict, fail closed
        if ptype is None:
            result.update(verdict="unknown", reason=f"param {name}: type metadata missing — evaluation without declared types is unsupported")
            return result
        if ptype != "bool" and ptype not in INTEGER_TYPES:
            result.update(verdict="unknown", reason=f"param {name}: unsupported type {ptype}")
            return result
        if isinstance(raw, bool):
            if ptype != "bool":
                result.update(verdict="unknown", reason=f"param {name}: boolean witness value for non-boolean type {ptype}")
                return result
            typed_values[name] = raw
        elif isinstance(raw, int):
            if ptype == "bool":
                result.update(verdict="unknown", reason=f"param {name}: integer witness value for boolean type — bool witnesses must be exactly true/false")
                return result
            lo, hi = INT_RANGES[ptype]
            if not (lo <= raw <= hi):
                result.update(verdict="unknown", reason=f"param {name}: witness value {raw} outside {ptype} range — overflow is unsupported, never silently wrapped")
                return result
            typed_values[name] = raw
        else:
            result.update(verdict="unknown", reason=f"param {name}: witness value of unsupported type {type(raw).__name__}")
            return result

    try:
        ast = _Parser(_tokenize(candidate_requires)).parse()
    except Unsupported as exc:
        result.update(verdict="unknown", reason=f"requires outside bounded fragment: {exc}")
        return result

    try:
        outcome = _eval(ast, typed_values)
    except Unsupported as exc:
        result.update(verdict="unknown", reason=f"requires outside bounded fragment: {exc}")
        return result
    except ReplayUnknown as exc:
        result.update(verdict="unknown", reason=str(exc))
        return result

    if not isinstance(outcome, bool):
        result.update(verdict="unknown", reason="requires expression did not evaluate to boolean — outside fragment")
        return result

    if outcome:
        result.update(verdict="retained", reason="pinned baseline defect witness is inside the candidate-admitted input region — retention evidence only, never resolution")
    else:
        result.update(verdict="excluded", reason="pinned baseline defect witness is outside the candidate-admitted input region — the candidate must never be counted as resolving the defect through this witness")
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="independent pinned baseline defect witness retention evaluator")
    parser.add_argument("--requires", required=True, help="candidate requires expression text")
    parser.add_argument("--params", required=True, help="comma-separated candidate parameter names")
    parser.add_argument("--types", default="{}", help="JSON object mapping parameter names to types")
    parser.add_argument("--defect", required=True, help="defect id, e.g. TS03-D09")
    parser.add_argument("--root", default=".", help="repository root containing proofs/")
    return parser


def main() -> int:
    args = build_parser().parse_args()

    try:
        types = json.loads(args.types)
    except json.JSONDecodeError:
        print(json.dumps({"schema": SCHEMA, "verdict": "not_established", "reason": "types argument is not valid JSON — no evaluation happened", "boundary": BOUNDARY}))
        return 2
    if not isinstance(types, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in types.items()):
        print(json.dumps({"schema": SCHEMA, "verdict": "not_established", "reason": "types mapping malformed — must be a JSON object of string parameter names to string types", "boundary": BOUNDARY}))
        return 2
    params = [p.strip() for p in args.params.split(",") if p.strip()]
    verdict = evaluate_retention(args.requires, params, types, args.defect, Path(args.root))
    print(json.dumps(verdict, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
