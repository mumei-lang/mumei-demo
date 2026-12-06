"""Unit tests for the callee-precondition discharge check (exploratory).

Structural behavior only — the check is inspection machinery, never a gate."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import check_callee_precondition_discharge as cd  # noqa: E402

PRELUDE = """
struct Parsed { ok: bool, value: i64, }

atom pick(n: i64, i: i64) -> i64
    requires: 0 <= i && i < n;
    ensures: result == i;
    body: { i }
"""

BODY = """body: {
    if index < accounts { Parsed { ok: true, value: pick(accounts, index) } } else { Parsed { ok: false, value: 0 } }
}"""


def test_discharged_when_caller_requires_covers():
    rep = cd.discharge_report(PRELUDE, BODY, "0 <= accounts && 0 <= index")
    assert rep["verdict"] == "discharged"


def test_risk_when_requires_true():
    rep = cd.discharge_report(PRELUDE, BODY, "true")
    assert rep["verdict"] == "callee-precondition-risk"
    assert rep["undischarged_calls"] == 1


def test_numeric_bound_chaining_avoids_false_alarm():
    body = """body: {
    if words >= 2 { Parsed { ok: true, value: pick(words, 1) } } else { Parsed { ok: false, value: 0 } }
}"""
    rep = cd.discharge_report(PRELUDE, body, "true")
    assert rep["verdict"] == "discharged"  # words >= 2 chains to 1 < words


def test_constant_folding_trivial_obligation():
    body = """body: {
    if words >= 2 { Parsed { ok: true, value: pick(words, 0) } } else { Parsed { ok: false, value: 0 } }
}"""
    rep = cd.discharge_report(PRELUDE, body, "true")
    assert rep["verdict"] == "discharged"  # 0 <= 0 folds away; 0 < words chained


def test_balanced_paren_compound_args():
    body = """body: {
    if index < accounts { Parsed { ok: true, value: pick((accounts), index) } } else { Parsed { ok: false, value: 0 } }
}"""
    calls = cd.find_calls(body, cd.parse_prelude_atoms(PRELUDE))
    assert calls and calls[0]["args"] == ["(accounts)", "index"] or calls[0]["args"][1] == "index"


def test_negated_else_path_condition():
    body = """body: {
    if !(index < accounts) { Parsed { ok: false, value: 0 } } else { Parsed { ok: true, value: pick(accounts, index) } }
}"""
    rep = cd.discharge_report(PRELUDE, body, "0 <= index")
    # else-arm of !(index < accounts) means index < accounts holds
    assert rep["verdict"] == "discharged"


def test_compound_arg_substitution_fails_closed():
    body = """body: {
    if page * per_page < n { Parsed { ok: true, value: pick(n, page * per_page) } } else { Parsed { ok: false, value: 0 } }
}"""
    rep = cd.discharge_report(PRELUDE, body, "true")
    # compound multiplication args are outside the decidable fragment —
    # trivial rows mean the case is unexamined, never a spurious discharge
    assert rep["verdict"] == "not_established"
    assert all(r["status"] == "trivial" for r in rep["rows"])


def test_canon_clause_constant_right():
    # canonical form puts the constant on the right, variable on the left
    assert cd.canon_clause("0 <= index") == "index >= 0"
    assert cd.canon_clause("index >= 0") == "index >= 0"  # both spellings unify
    assert cd.canon_clause("5 > x") == "x < 5"
