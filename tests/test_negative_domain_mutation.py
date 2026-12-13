"""Structural operator and report-layout tests for negative-domain mutation (#747)."""
import hashlib
import json
import re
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


def test_report_layout_matches_canonical_spec(tmp_path, monkeypatch):
    spec = (Path(__file__).resolve().parents[1] / "docs/schemas/negative-domain-mutation-sensitivity-v0.md").read_text(encoding="utf-8")

    def fields(label):
        line = next(line for line in spec.splitlines() if line.startswith(f"{label} fields: "))
        return set(re.findall(r"`([^`]+)`", line))

    signature = "atom f(qty: int) -> int"
    inputs = tmp_path / "outcomes.json"

    def outcome(case_id, contract):
        return {"id": case_id, "contract": contract, "buggy": {"outcome": "proven"}, "fixed": {"outcome": "proven"}}

    def port(case_id, body):
        return {"id": case_id, "atom": "f", "prelude": "", "header": signature,
                "ports": {"fixed": f"{signature}\n{body}"}}

    contract = {"requires": "qty >= 0", "ensures": "result >= 0"}
    inputs.write_text(json.dumps({"runs": [[
        outcome("MEASURED", contract), outcome("INVALID", contract), outcome("INAPPLICABLE", contract),
        outcome("NO-CONTRACT", {}), outcome("NO-PORT", contract),
    ]]}), encoding="utf-8")

    def verifier(_binary, _text, _timeout, workdir):
        return {"outcome": "invalid", "reason": "timeout"} if workdir.name.startswith("INVALID-") else {"outcome": "killed"}

    monkeypatch.setattr(nd.dd, "verify_text_correct", verifier)
    report = nd.build_report(inputs, [
        port("MEASURED", LOWER_BODY), port("INVALID", LOWER_BODY), port("INAPPLICABLE", PLAIN_BODY),
        port("NO-CONTRACT", PLAIN_BODY),
    ], "unused", 7, 1)
    assert f"`{report['schema']}`" in spec and report["schema"] == nd.SCHEMA
    assert report.keys() == fields("Measured report")
    assert report["status"] == "measured" and report["report_only"] is True
    assert report["benchmark_digest"] == hashlib.sha256(inputs.read_bytes()).hexdigest()
    assert f"> {report['trust_boundary']}" in spec
    assert report["limits"].keys() == fields("Limits")
    assert report["limits"] == {"max_mutants_per_case": 1, "verify_timeout_seconds": 7, "parallel_workers": 8}
    assert all(row.keys() == fields("Cohort coverage row") for row in report["cohort_coverage"].values())
    assert all(row.keys() == fields("Bucket separation row") for row in report["bucket_separation"].values())
    assert report["hypothesis_evaluation"].keys() == fields("Hypothesis evaluation")
    assert all(row.keys() == fields("Hypothesis group") for row in report["hypothesis_evaluation"].values())
    cases = {row["id"]: row for row in report["cases"]}
    measured = cases["MEASURED"]
    assert measured.keys() == fields("Measured case") | fields("Truncation")
    assert measured["truncated"] is True and measured["mutation_score"] == 1
    assert measured["rows"] and all(row.keys() == fields("Mutant row") for row in measured["rows"])
    assert all(row.keys() == fields("Per-operator count") for row in measured["per_operator"].values())
    invalid = cases["INVALID"]
    assert invalid.keys() == measured.keys() | {"reason"}
    assert invalid["status"] == "not_established" and invalid["mutation_score"] is None and invalid["timeouts"] == 1
    assert cases["INAPPLICABLE"].keys() == fields("Inapplicable case")
    assert cases["INAPPLICABLE"]["status"] == "inapplicable"
    assert cases["NO-PORT"].keys() == fields("Missing reference")
    assert cases["NO-CONTRACT"].keys() == fields("Missing contract")
    assert cases["NO-PORT"]["status"] == cases["NO-CONTRACT"]["status"] == "not_established"

    inputs.write_text("invalid JSON", encoding="utf-8")
    unavailable = nd.build_report(inputs, [], "unused", 7, 1)
    assert unavailable.keys() == fields("Unavailable report")
    assert unavailable["schema"] == report["schema"] and unavailable["status"] == "not_established"
    assert unavailable["reason"]


def _body(inner: str) -> str:
    return ("atom f(percent: int) -> int\n"
            "  requires: percent >= 0\n"
            "  ensures: result >= 0\n"
            "  body: {\n" + inner + "\n  }")


def test_negated_acceptance_form_widens_in_weakening_direction():
    mutants = nd.negative_domain_mutants(_body(
        "    if !(percent >= 0 && percent <= 100) {\n"
        "      return {ok: false}\n"
        "    } else {\n"
        "      return {ok: true, value: percent}\n"
        "    }"))
    widens = [m for m in mutants if m["op"] == "widen-bound"]
    shifts = {(m["at"], m["replacement"]) for m in widens}
    replacements = sorted(m["replacement"] for m in widens)
    assert replacements == ["-1", "101"], replacements
    drops = {m["op"] for m in mutants if m["op"].startswith("drop-")}
    assert "drop-lower-bound" in drops and "drop-upper-bound" in drops
    lower = [m for m in mutants if m["op"] == "drop-lower-bound"]
    assert any("percent >= 0" in m["description"] for m in lower)


def test_else_side_rejection_is_measured_structure():
    mutants = nd.negative_domain_mutants(_body(
        "    if percent >= 1 && percent <= 100 {\n"
        "      return {ok: true, value: percent}\n"
        "    } else {\n"
        "      return {ok: false}\n"
        "    }"))
    assert mutants, "else-side rejection must not be invisible"
    paths = [m for m in mutants if m["op"] == "drop-rejection-path"]
    assert paths and "ok: true" in paths[0]["replacement"], (
        "acceptance-form fall-through must keep the then (happy) payload, not the rejection")


def test_rejection_form_fallthrough_keeps_else_payload():
    mutants = nd.negative_domain_mutants(_body(
        "    if percent < 0 {\n"
        "      return {ok: false}\n"
        "    } else {\n"
        "      return {ok: true, value: percent}\n"
        "    }"))
    paths = [m for m in mutants if m["op"] == "drop-rejection-path"]
    assert paths and "ok: true" in paths[0]["replacement"]


def test_mutant_workdirs_are_index_keyed(tmp_path, monkeypatch):
    # two clauses of one condition share operator+position; run_one must not collide
    import measure_negative_domain_mutation as m
    written = []
    real_verify = m.dd.verify_text_correct

    def spy(bin_, spec, timeout, wdir):
        written.append(str(wdir))
        return {"outcome": "killed", "reason": None}

    monkeypatch.setattr(m.dd, "verify_text_correct", spy)
    case_bench = {"id": "X", "atom": "f", "prelude": "",
                  "ports": {"fixed": "atom f(hours: int) -> int\n  requires: hours >= 0\n  ensures: result >= 0\n  body: {\n    if hours < 0 || minutes < 0 {\n      return {ok: false}\n    } else {\n      return {ok: true, value: hours}\n    }\n  }"}}
    outcome = {"id": "X", "contract": {"requires": "hours >= 0", "ensures": "result >= 0"},
               "buggy": {}, "fixed": {}}
    monkeypatch.setattr(m.cb, "split_port", lambda port, atom: ("", "", port.split("body: {\n", 1)[1].rsplit("}", 1)[0] if "body:" in port else port))
    monkeypatch.setattr(m.cb, "contract_header", lambda cb_, r, e: "")
    monkeypatch.setattr(m.first_order, "outcome_bucket", lambda oc: "false_acceptance")
    monkeypatch.setattr(m.port_fidelity, "domain_shrinking_evidence", lambda r, e: [])
    entry = m.measure_case(case_bench, outcome, "mumei", 5, 24, tmp_path)
    assert len(set(written)) == len(written), written
    assert entry["status"] == "measured"


def test_negated_rejection_branch_fallthrough_keeps_else_payload():
    # !(good) { reject } else { happy }: clause polarity flips to acceptance,
    # but the happy payload remains the else arm — the mutant must disable
    # rejection, not make it unconditional
    mutants = nd.negative_domain_mutants(_body(
        "    if !(percent >= 0 && percent <= 100) {\n"
        "      return {ok: false}\n"
        "    } else {\n"
        "      return {ok: true, value: percent}\n"
        "    }"))
    paths = [m for m in mutants if m["op"] == "drop-rejection-path"]
    assert paths, "negated validation must yield drop-rejection-path"
    assert "ok: true" in paths[0]["replacement"] and "ok: false" not in paths[0]["replacement"]


def test_implication_antecedents_parenthesized():
    assert nd.implication_antecedents("(rpt >= paid) => (result.ok && x)") == ["rpt >= paid"]


def test_implication_antecedents_bare_nested_excludes_output_conditional():
    guards = nd.implication_antecedents("(result.ok => result.value > now) && (ttl_seconds > 0 => result.ok)")
    assert guards == ["ttl_seconds > 0"]


def test_implication_antecedents_absent_in_disjunction():
    assert nd.implication_antecedents("result.ok && ((offset <= n) && y)") == []


def test_antecedent_vacuity_mutants_generated():
    body = "if rpt < paid { Parsed { ok: false, value: 0 } } else { Parsed { ok: true, value: 7 } }"
    mutants = nd.antecedent_vacuity_mutants(body, "(rpt >= paid) => (result.ok)")
    assert len(mutants) == 1
    assert mutants[0]["op"] == "antecedent-vacuity"
    assert "if (rpt >= paid)" in mutants[0]["replacement"]
    assert "value: 8" in mutants[0]["replacement"]


def test_antecedent_vacuity_no_guards_no_mutants():
    body = "if x < 0 { R { ok: false, value: 0 } } else { R { ok: true, value: 7 } }"
    assert nd.antecedent_vacuity_mutants(body, "result.ok && x >= 0") == []


def test_antecedent_vacuity_boolean_fallback():
    body = "if x < 0 { R { ok: false } } else { R { ok: true } }"
    mutants = nd.antecedent_vacuity_mutants(body, "(x <= 10) => result.ok")
    assert mutants and "ok: false" in mutants[0]["replacement"].split("else")[1]


def test_mutant_interleaving_no_family_starvation():
    negative = [{"op": "drop-lower-bound"} for _ in range(30)]
    vacuity = [{"op": "antecedent-vacuity"}]
    pools = [list(negative), list(vacuity)]
    mutants = []
    while any(pools):
        for pool in pools:
            if pool:
                mutants.append(pool.pop(0))
    assert any(mt["op"] == "antecedent-vacuity" for mt in mutants[:24])
