"""Unit tests for the negative-domain mutation operator family (#747).

Structural operator behavior only — no outcome labels anywhere near these
tests, matching the pre-registration."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import measure_negative_domain_mutation as nd  # noqa: E402

LOWER_BODY = "body: {\n  if qty <= 0 { Stock { ok: false, stock: stock } } else { Stock { ok: true, stock: stock + qty } }\n}"
UPPER_BODY = "body: {\n  if amount > 1000 { R { ok: false, value: 0 } } else { R { ok: true, value: amount } }\n}"
MULTI_BODY = "body: {\n  if packs <= 0 || per_pack <= 0 { S { ok: false, stock: s } } else { S { ok: true, stock: s + packs } }\n}"
PLAIN_BODY = "body: {\n  x + y\n}"
HAPPY_ONLY = "body: {\n  if x > 0 { S { ok: true, stock: x } } else { S { ok: true, stock: 0 } }\n}"
NONCOMPARISON_BODY = "body: {\n  if !valid { S { ok: false, stock: s } } else { S { ok: true, stock: s } }\n}"


def apply(body, mutant):
    return body[:mutant["at"]] + mutant["replacement"] + body[mutant["end"]:]


def test_scan_if_else_parses_nested_branches():
    body = MULTI_BODY
    r = nd.scan_if_else(body, body.find("if"))
    assert r["cond"] == "packs <= 0 || per_pack <= 0"
    assert "ok: false" in r["then"]
    assert "ok: true" in r["else"]


def test_validation_branches_require_rejection_payload():
    assert nd.validation_branches(HAPPY_ONLY) == []
    assert len(nd.validation_branches(LOWER_BODY)) == 1


def test_no_validation_structure_is_inapplicable():
    assert nd.negative_domain_mutants(PLAIN_BODY) == []


def test_lower_bound_operators_present_with_correct_direction():
    muts = nd.negative_domain_mutants(LOWER_BODY)
    ops = {m["op"] for m in muts}
    assert {"drop-lower-bound", "widen-bound", "drop-rejection-path"} <= ops
    widen = next(m for m in muts if m["op"] == "widen-bound")
    assert widen["replacement"] == "-1"  # weaker rejection: <= 0 becomes <= -1
    assert "drop-upper-bound" not in ops


def test_upper_bound_operators():
    muts = nd.negative_domain_mutants(UPPER_BODY)
    ops = {m["op"] for m in muts}
    assert "drop-upper-bound" in ops
    assert "drop-lower-bound" not in ops
    widen = next(m for m in muts if m["op"] == "widen-bound")
    assert widen["replacement"] == "1001"  # weaker rejection: > 1000 becomes > 1001


def test_single_clause_drop_falls_through_to_happy_path():
    muts = nd.negative_domain_mutants(LOWER_BODY)
    drop = next(m for m in muts if m["op"] == "drop-lower-bound")
    text = apply(LOWER_BODY, drop)
    assert "if qty <= 0" not in text
    assert "ok: true" in text


def test_multi_clause_drop_removes_clause_and_connective():
    muts = nd.negative_domain_mutants(MULTI_BODY)
    drops = [m for m in muts if m["op"] == "drop-lower-bound"]
    texts = {apply(MULTI_BODY, m) for m in drops}
    assert any("if  per_pack <= 0 " in t or "per_pack <= 0" in t.split("||")[0] for t in texts)
    for t in texts:
        assert "||" not in t.split("{")[1] or t.count("||") == 0


def test_drop_rejection_path_removes_whole_branch():
    muts = nd.negative_domain_mutants(UPPER_BODY)
    drop = next(m for m in muts if m["op"] == "drop-rejection-path")
    text = apply(UPPER_BODY, drop)
    assert "ok: false" not in text
    assert "ok: true" in text


def test_operator_collision_keeps_per_family_rows():
    # single-clause bound validation: removing the clause IS removing the
    # rejection path — both families must keep their rows (no silent swallow)
    muts = nd.negative_domain_mutants(LOWER_BODY)
    ops = [m["op"] for m in muts]
    assert "drop-lower-bound" in ops and "drop-rejection-path" in ops


def test_noncomparison_rejection_gets_only_drop_rejection_path():
    muts = nd.negative_domain_mutants(NONCOMPARISON_BODY)
    ops = {m["op"] for m in muts}
    assert ops == {"drop-rejection-path"}


def test_mutants_never_include_identity():
    for body in (LOWER_BODY, UPPER_BODY, MULTI_BODY):
        for m in nd.negative_domain_mutants(body):
            assert apply(body, m) != body


def test_report_shape_fail_closed_on_malformed(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"runs": "not-a-list"}))
    report = nd.build_report(bad, [], "mumei", 1, 1)
    assert report["status"] == "not_established"
    assert "malformed" in report["reason"]
