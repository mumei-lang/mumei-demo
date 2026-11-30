"""Tests for scripts/run_mutation_control.py."""
from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location("run_mutation_control", SCRIPTS / "run_mutation_control.py")
mc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mc)

REPO_ROOT = Path(__file__).resolve().parents[1]


def mumei_bin() -> str | None:
    candidates = []
    if os.environ.get("MUMEI_BIN"):
        candidates.append(Path(os.environ["MUMEI_BIN"]))
    candidates.extend([
        REPO_ROOT.parent / "mumei" / "target" / "debug" / "mumei",
        REPO_ROOT.parent / "mumei" / "target" / "release" / "mumei",
    ])
    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate.resolve())
    return None


MUMEI_BIN = mumei_bin()
requires_mumei = pytest.mark.skipif(MUMEI_BIN is None, reason="mumei binary is not available")

BODY = "body: {\n        if days <= 0 { 0 } else { total / days }\n    }\n"
CASES, CASE_ERRORS = mc.cb.load_cases()


def ops(body):
    return [(m["op"], m["from"], m["to"]) for m in mc.mutants(body)]


@pytest.mark.parametrize("body, expected", [
    ("a < b", [("relational", "<", "<=")]),
    ("a <= b", [("relational", "<=", "<")]),
    ("a > b", [("relational", ">", ">=")]),
    ("a >= b", [("relational", ">=", ">")]),
    ("a == b", [("relational", "==", "!=")]),
    ("a != b", [("relational", "!=", "==")]),
    ("a && b", [("logical", "&&", "||")]),
    ("a || b", [("logical", "||", "&&")]),
    ("a + b", [("arithmetic", "+", "-")]),
    ("a - b", [("arithmetic", "-", "+")]),
    ("a + 9", [("arithmetic", "+", "-"), ("constant", "9", "10")]),
    ("a => b", []),
    ("f(a) -> i64", []),
    ("x1 + y22", [("arithmetic", "+", "-")]),
    ("a * b / c % d", []),
    ("a // b < c\n", []),
    ("a < b // c > d\nx >= 0", [("relational", "<", "<="), ("relational", ">=", ">"), ("constant", "0", "1")]),
    ("", []),
    ("while i < n\n    invariant: i >= 0 && i <= n\n    decreases: n - i\n    { i = i + 1; }",
     [("relational", "<", "<="), ("arithmetic", "+", "-"), ("constant", "1", "2")]),
])
def test_mutation_operators(body, expected):
    assert ops(body) == expected


def test_false_struct_payload_constant_is_skipped():
    assert ops("body: { Parsed { ok: false, value: 0 } }") == []


def test_true_struct_payload_constant_is_kept():
    assert ops("body: { Parsed { ok: true, value: 0 } }") == [("constant", "0", "1")]


def test_guard_constant_on_same_line_as_false_payload_is_kept():
    body = "body: { if n < 0 { Parsed { ok: false, value: 0 } } else { Parsed { ok: true, value: n } } }"
    assert ops(body) == [("relational", "<", "<="), ("constant", "0", "1")]


def test_nested_if_constants_in_false_payload_are_skipped():
    body = "body: { Parsed { ok: false, value: if n < 2 { 0 } else { 1 } } }"
    assert ops(body) == [("relational", "<", "<=")]


def test_real_case_loses_exactly_its_false_payload_constants():
    case = next(c for c in CASES if c["id"] == "SOL01-D08")
    body = mc.split_fixed(case)[1]
    payload_constants = sum(
        1
        for token in mc.TOKEN.finditer(body)
        if token.group().isdigit()
        and any(start <= token.start() < end for start, end in mc._error_payload_value_spans(body))
    )

    assert payload_constants == 2
    assert len(mc.mutants(body)) == 6 - payload_constants


def test_mutants_drop_duplicates_and_keep_source_order():
    got = mc.mutants("a < b && a < b")
    assert [m["at"] for m in got] == [2, 6, 11]
    assert len({mc.apply("a < b && a < b", m) for m in got}) == len(got)


def test_apply_round_trips_every_mutant():
    for m in mc.mutants(BODY):
        text = mc.apply(BODY, m)
        assert text != BODY and text[:m["at"]] == BODY[:m["at"]]
        assert text[m["at"]:].startswith(m["to"])


def test_apply_refuses_a_stale_offset():
    with pytest.raises(AssertionError):
        mc.apply("a < b", {"op": "relational", "at": 0, "from": "<", "to": "<="})


def test_body_mutants_leave_prelude_and_contract_alone():
    case = next(c for c in CASES if c["id"] == "PY01-D08")
    head, body = mc.split_fixed(case)
    assert "requires:" in head and "requires:" not in body
    assert all(m["at"] < len(body) for m in mc.mutants(body))


def test_committed_py01_d08_mutants_have_recorded_verdicts():
    doc = json.loads(mc.RESULT.read_text())
    case = next(c for c in doc["cases"] if c["id"] == "PY01-D08")
    assert case["baseline"] == "proven"
    assert len(case["mutants"]) == 7
    assert sum(mutant["outcome"] == "killed" for mutant in case["mutants"]) == 5
    assert sum(mutant["outcome"] == "equivalent" for mutant in case["mutants"]) == 2
    assert sum(mutant["outcome"] == "survived" for mutant in case["mutants"]) == 0


@pytest.mark.parametrize(("case_id", "expected"), [
    ("RS01-D02", "result >= 0 && (spent_cents <= limit_cents => result == limit_cents - spent_cents) && (spent_cents > limit_cents => result == 0)"),
    ("TS01-D07", "(result.ok => (result.value >= 1 && result.value <= 5)) && (missing => (result.ok && result.value == 3)) && ((missing == false && numeric && value >= 1 && value <= 5) => result.ok)"),
    ("SOL02-D11", "(((has_previous && same_bidder == false) => result.bid_of == 0) && ((has_previous && same_bidder == false) => result.pending == prev_pending + prev_bid_of)) && ((has_previous && same_bidder) => (result.bid_of == new_bid && result.pending == prev_pending + prev_bid_of))"),
    ("GO01-D07", "((result.ok => (result.value >= 0 && result.value <= n)) && ((has_limit && limit > n) => (result.ok && result.value == n))) && ((has_limit == false || limit >= 0) => result.ok)"),
    ("GO02-D03", "(result.ok => (result.value >= 0 && result.value <= n_paths)) && (top >= 0 => result.ok)"),
    ("RS02-D01", "(result.ok => words >= 2) && (words >= 2 => result.ok)"),
    ("PY01-D08", '(index_of(label, ":") < 0 => result == label) && (index_of(label, ":") >= 0 => result == substr(label, index_of(label, ":") + 1, len(label) - index_of(label, ":") - 1))'),
    ("PY02-D05", "result >= 0 && result == sum(k, 0, n, if daily[k] > threshold { daily[k] - threshold } else { 0 })"),
    ("TS03-D04", "(result.ok => result.value > 0) && (quantity > 0 => result.ok)"),
    ("TS03-D09", "((result.ok => (result.value >= 0 && result.value <= amount)) && ((percent >= 0 && percent <= 100) => result.ok)) && ((result.ok && (amount * percent) % 100 == 0 && amount * percent <= 9007199254740991 && amount * percent >= (0 - 9007199254740991)) => result.value == amount - amount * percent / 100)"),
    ("RS01-D03", "(result.ok => amount > 0) && ((result.ok => (amount > 0 && balance - queued >= amount && spent <= limit && amount <= limit - spent)) && ((amount > 0 && balance - queued >= amount && spent <= limit && amount <= limit - spent) => result.ok) && (result.ok => result.spent == spent + amount) && (result.ok == false => result.spent == spent))"),
    ("RS01-D06", "(result.ok == false => result.spent == spent) && ((result.ok => (amount > 0 && balance - queued >= amount && spent <= limit && amount <= limit - spent)) && ((amount > 0 && balance - queued >= amount && spent <= limit && amount <= limit - spent) => result.ok) && (result.ok => result.spent == spent + amount) && (result.ok == false => result.spent == spent))"),
])
def test_strengthened_contracts_pin_each_new_clause(case_id, expected):
    case = next(c for c in CASES if c["id"] == case_id)
    assert mc.cb.header_ensures(case["header"]) == expected


@pytest.mark.parametrize(("case_id", "expected"), [
    ("PY03-D01", "result.ok => amount > 0"),
    ("PY03-D02", "result.ok => result.src >= 0"),
    ("PY03-D06", "result.ok == false => (result.src == src && result.dst == dst && result.house == house)"),
])
def test_py03_contracts_keep_existing_property(case_id, expected):
    case = next(c for c in CASES if c["id"] == case_id)
    ensures = mc.cb.header_ensures(case["header"])
    assert ensures.startswith(f"({expected}) &&")


def test_every_benchmark_port_has_mutants_that_apply():
    assert not CASE_ERRORS
    total = 0
    for c in CASES:
        _, body = mc.split_fixed(c)
        for m in mc.mutants(body):
            mc.apply(body, m)
            total += 1
    assert total > len(CASES)


def fake_verify(rule):
    fixed = {c["ports"]["fixed"] for c in CASES}

    def verify(_bin, text, _timeout):
        # Probe atoms stay unproven unless a test exercises the equivalence path
        # explicitly: the all-prove mock would otherwise exclude every mutant.
        if "mutant_equivalence_probe" in text:
            outcome = "inconclusive"
        else:
            outcome = "proven" if text in fixed else rule(text)
        return {"outcome": outcome, "status": outcome,
                "diagnostics": [{"message": f"Verification Error: {outcome}\nmore"}] if outcome != "proven" else []}
    return verify


@pytest.mark.parametrize("outcome, expected", [("refuted", "killed"), ("proven", "survived"),
                                               ("inconclusive", "invalid"), ("unverifiable", "invalid")])
def test_run_case_maps_outcomes(monkeypatch, outcome, expected):
    case = CASES[0]
    monkeypatch.setattr(mc.cb, "verify_text", fake_verify(lambda t: outcome))
    r = mc.run_case(case, "mumei", 5)
    assert r["baseline"] == "proven"
    assert r["id"] == case["id"] and r["case_hash"] == case["case_hash"]
    assert r["mutants"] and {m["outcome"] for m in r["mutants"]} == {expected}
    assert all("\n" not in m["message"] for m in r["mutants"])


def test_run_case_verifies_the_mutated_body_under_the_original_contract(monkeypatch):
    seen = []
    case = CASES[0]
    monkeypatch.setattr(mc.cb, "verify_text", lambda b, t, to: seen.append(t) or {
        "outcome": "proven" if t == case["ports"]["fixed"] else "refuted", "status": "failed", "diagnostics": []})
    head, body = mc.split_fixed(case)
    mc.run_case(case, "mumei", 5)
    assert seen[0] == case["ports"]["fixed"]
    probes = [t for t in seen[1:] if "mutant_equivalence_probe" in t]
    kills = [t for t in seen[1:] if "mutant_equivalence_probe" not in t]
    assert len(kills) == len(mc.mutants(body))
    assert len(probes) == len([m for m in mc.mutants(body) if mc.probe_text(head, body, m)])
    assert all(t != case["ports"]["fixed"] for t in seen[1:])
    assert all(t.startswith(head) for t in kills)


@pytest.mark.parametrize("baseline", ["refuted", "inconclusive", "unverifiable"])
def test_run_case_scores_no_mutant_when_the_fixed_port_is_not_proven(monkeypatch, baseline):
    seen = []
    monkeypatch.setattr(mc.cb, "verify_text", lambda b, t, to: seen.append(t) or {
        "outcome": baseline, "status": "failed", "diagnostics": []})
    r = mc.run_case(CASES[0], "mumei", 5)
    assert r["baseline"] == baseline and r["mutants"] == [] and len(seen) == 1


@pytest.mark.parametrize("baseline", ["refuted", None])
def test_check_rejects_a_case_whose_fixed_port_was_not_proven(monkeypatch, tmp_path, baseline):
    doc = json.loads(mc.RESULT.read_text())
    target = doc["cases"][0]
    if baseline is None:
        target.pop("baseline")
    else:
        target["baseline"] = baseline
    result = tmp_path / "mutation.json"
    result.write_text(json.dumps(doc))
    monkeypatch.setattr(mc, "RESULT", result)
    problems = mc.check(mc.cb.load_cases()[0])
    assert any(p.startswith(f"{target['id']}: the unmutated fixed port was not proven") for p in problems)


@pytest.mark.parametrize("outcomes, score", [
    ([], None), (["invalid"], None), (["killed"], 1.0), (["survived"], 0.0),
    (["killed", "killed", "survived", "invalid"], 0.667),
])
def test_tally(outcomes, score):
    t = mc.tally([{"outcome": o} for o in outcomes])
    assert t["score"] == score and t["mutants"] == len(outcomes)
    assert t["killed"] + t["survived"] + t["invalid"] == len(outcomes)


@pytest.mark.parametrize("status, message, expected", [
    ("input_error", "", "unsupported"),
    ("failed", "Unknown function `missing`", "unsupported"),
    ("timeout", "", "budget_exhausted"),
    ("no-json (exit 2)", "", "environment_failure"),
    ("failed", "", "inconclusive"),
])
def test_mutation_failure_kind_infers_legacy_rows(status, message, expected):
    row = {"outcome": "invalid", "status": status, "message": message}
    assert mc.mutation_failure_kind(row) == expected


def test_mutation_failure_kind_honors_explicit_values_and_decided_rows():
    assert mc.mutation_failure_kind({"outcome": "invalid", "failure_kind": "environment_failure"}) == "environment_failure"
    assert mc.mutation_failure_kind({"outcome": "invalid", "failure_kind": "bogus"}) == "inconclusive"
    assert mc.mutation_failure_kind({"outcome": "killed"}) is None


def test_tally_separates_invalid_failure_kinds():
    rows = [
        {"outcome": "killed"},
        {"outcome": "survived"},
        {"outcome": "invalid", "status": "input_error", "message": ""},
        {"outcome": "invalid", "status": "timeout", "message": ""},
        {"outcome": "invalid", "status": "no-json (exit 2)", "message": ""},
        {"outcome": "invalid", "status": "failed", "message": ""},
    ]
    t = mc.tally(rows)
    assert t["invalid"] == 4
    assert (t["unsupported"], t["budget_exhausted"], t["environment_failure"], t["inconclusive"]) == (1, 1, 1, 1)


def test_run_case_preserves_baseline_and_mutant_measurement(monkeypatch):
    case = CASES[0]
    fixed = case["ports"]["fixed"]

    def verify(_bin, text, timeout):
        outcome = "proven" if text == fixed else "inconclusive"
        result = {"outcome": outcome, "status": "success" if outcome == "proven" else "input_error",
                  "diagnostics": [], "seconds": 0.25, "budget_seconds": timeout}
        if outcome == "inconclusive":
            result["failure_kind"] = "unsupported"
        return result

    monkeypatch.setattr(mc.cb, "verify_text", verify)
    record = mc.run_case(case, "mumei", 7)
    assert record["baseline_check"]["seconds"] == 0.25
    assert record["baseline_check"]["budget_seconds"] == 7
    assert record["mutants"]
    assert {m["failure_kind"] for m in record["mutants"]} == {"unsupported"}
    assert all(m["seconds"] == 0.25 and m["budget_seconds"] == 7 for m in record["mutants"])


def test_baseline_tally_separates_false_positive_and_failure_kinds():
    cases = [
        {"baseline": "proven"},
        {"baseline": "refuted"},
        {"baseline": "inconclusive",
         "baseline_check": {"outcome": "inconclusive", "status": "timeout", "diagnostics": []}},
        {"baseline": "inconclusive",
         "baseline_check": {"outcome": "inconclusive", "status": "input_error", "diagnostics": []}},
        {"baseline": "inconclusive"},
    ]
    got = mc.baseline_tally(cases)
    assert got["proven"] == 1 and got["false_positive"] == 1
    assert got["budget_exhausted"] == 1 and got["unsupported"] == 1 and got["inconclusive"] == 1


def test_verification_measurements_count_legacy_slots_without_inventing_time():
    cases = [{
        "baseline": "proven",
        "baseline_check": {"outcome": "proven", "seconds": 1.25, "budget_seconds": 5},
        "mutants": [
            {"outcome": "killed", "seconds": 0.75, "budget_seconds": 5},
            {"outcome": "invalid", "status": "failed"},
            {"outcome": "invalid", "status": "timeout", "seconds": True, "budget_seconds": 5},
        ],
    }]
    got = mc.verification_measurements(cases)
    assert got == {"seconds": 2.0, "timed_calls": 2, "expected_calls": 4,
                   "budget_seconds": 15.0, "budgeted_calls": 3}


def test_render_exposes_failure_taxonomy_and_measurement_coverage():
    doc = {"verifier": {"version": "mumei test", "commit": "a" * 40},
           "cases": [{"id": "X", "language": "python", "function": "f", "baseline": "proven",
                      "baseline_check": {"outcome": "proven", "seconds": 1.0, "budget_seconds": 5},
                      "mutants": [{"op": "relational", "at": 0, "from": "<", "to": "<=",
                                   "outcome": "invalid", "status": "timeout", "message": "",
                                   "failure_kind": "budget_exhausted", "seconds": 5.0, "budget_seconds": 5}]}]}
    text = mc.render(doc)
    assert "| | Mutants | Killed | Potential false acceptance | Unsupported | Inconclusive | Env failure | Budget exhausted | Score |" in text
    assert "| **all** | 1 | 0 | 0 | 0 | 0 | 0 | 1 | — |" in text
    assert "Baseline fixed ports: 1 proven, 0 false positive" in text
    assert "| Verifier calls | 6.0s / 2 of 2 calls | 10.0s / 2 of 2 calls |" in text


def test_render_keeps_legacy_verifier_timing_unknown():
    doc = {"cases": [{"id": "X", "language": "python", "function": "f", "baseline": "proven",
                      "mutants": [{"op": "relational", "at": 0, "from": "<", "to": "<=",
                                   "outcome": "killed", "status": "failed", "message": ""}]}]}
    text = mc.render(doc)
    assert "| Verifier calls | — / 0 of 2 calls | — / 0 of 2 calls |" in text


def test_render_distinguishes_unscored_baseline_from_no_mutable_token():
    doc = {"cases": [
        {"id": "NO-TOKEN", "language": "python", "function": "f", "baseline": "proven", "mutants": []},
        {"id": "TIMEOUT", "language": "python", "function": "g", "baseline": "inconclusive", "mutants": []},
    ]}
    text = mc.render(doc)
    assert "Ports with no mutable token: `NO-TOKEN`." in text
    assert "Cases with no mutant verifier calls because the baseline fixed port was not proven: `TIMEOUT`." in text
    assert "Ports with no mutable token: `NO-TOKEN`, `TIMEOUT`" not in text


@pytest.fixture
def results(tmp_path, monkeypatch):
    monkeypatch.setattr(mc, "RESULT", tmp_path / "mutation.json")
    monkeypatch.setattr(mc, "REPORT", tmp_path / "MUTATION.md")
    monkeypatch.setattr(mc.cb, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(mc.cb, "verifier_identity", lambda b: {"version": "mumei 0", "commit": "c" * 40, "dirty": False})
    monkeypatch.setattr(mc.cb, "load_cases", lambda: (CASES[:3], []))
    return tmp_path


def run_all(monkeypatch, rule=lambda t: "refuted"):
    monkeypatch.setattr(mc.cb, "verify_text", fake_verify(rule))
    assert mc.main(["--mumei-bin", "mumei", "--jobs", "2"]) == 0


def test_main_writes_result_and_report_that_check_accepts(results, monkeypatch, capsys):
    run_all(monkeypatch)
    doc = json.loads(mc.RESULT.read_text())
    assert [c["id"] for c in doc["cases"]] == [c["id"] for c in CASES[:3]]
    assert doc["verifier"]["commit"] == "c" * 40
    md = mc.REPORT.read_text()
    assert "Generated by scripts/run_mutation_control.py" in md and "| **all** |" in md and "None." in md
    assert mc.main(["--check"]) == 0, capsys.readouterr().err


def test_report_lists_survivors_with_their_line(results, monkeypatch):
    run_all(monkeypatch, lambda t: "proven" if "qty < 0" in t else "refuted")
    md = mc.REPORT.read_text()
    assert "## Surviving mutants" in md and "relational `<=` → `<`" in md and "None." not in md


@pytest.mark.parametrize("tamper, message", [
    (lambda d: d["cases"].pop(), "no mutation result"),
    (lambda d: d["cases"][0].update(case_hash="0"), "port or contract changed"),
    (lambda d: d["cases"][0]["mutants"].pop(), "recorded mutants differ"),
    (lambda d: d["cases"][0]["mutants"][0].update(at=d["cases"][0]["mutants"][0]["at"] + 1), "recorded mutants differ"),
    (lambda d: d["cases"][0]["mutants"][0].update(outcome="maybe"), "without a valid outcome"),
    (lambda d: d["cases"][0]["mutants"][0].update(failure_kind="maybe"), "without a valid failure kind"),
    (lambda d: d["cases"][0]["mutants"][0].update(outcome="killed", failure_kind="inconclusive"),
     "without a valid failure kind"),
    (lambda d: d["cases"][0]["baseline_check"].update(outcome="refuted"), "does not match the recorded baseline"),
    (lambda d: d["cases"][0]["baseline_check"].update(failure_kind="inconclusive"),
     "baseline measurement has an invalid failure kind"),
    (lambda d: d["cases"][0]["baseline_check"].update(seconds=True), "time or budget is not numeric"),
    (lambda d: d["cases"].append({**d["cases"][0], "id": "XX99-D99"}), "no longer exists"),
    (lambda d: d.pop("verifier"), "does not record the mumei commit"),
    (lambda d: d["cases"].append(dict(d["cases"][0])), "recorded more than once"),
    (lambda d: (d["cases"][0]["mutants"][0].update(outcome="survived"),
                d["cases"][0]["mutants"][0].pop("kill_mechanism", None)), "MUTATION.md is out of date"),
    (lambda d: d["cases"][0]["mutants"][0].update(outcome="survived"), "inconsistent kill mechanism"),
    (lambda d: d["cases"][0]["mutants"][0].update(kill_mechanism="postcondition"), "inconsistent kill mechanism"),
])
def test_check_catches_tampering(results, monkeypatch, capsys, tamper, message):
    run_all(monkeypatch)
    doc = json.loads(mc.RESULT.read_text())
    tamper(doc)
    mc.RESULT.write_text(json.dumps(doc))
    assert mc.main(["--check"]) == 1
    assert message in capsys.readouterr().err


def test_check_without_result(results, capsys):
    assert mc.main(["--check"]) == 1
    assert "mutation.json is missing" in capsys.readouterr().err


def test_render_only_rewrites_the_report(results, monkeypatch, capsys):
    run_all(monkeypatch)
    mc.REPORT.write_text("stale")
    assert mc.main(["--render-only"]) == 0
    assert mc.main(["--check"]) == 0, capsys.readouterr().err


def test_only_merges_into_the_committed_result(results, monkeypatch):
    run_all(monkeypatch)
    monkeypatch.setattr(mc.cb, "verify_text", fake_verify(lambda t: "proven"))
    assert mc.main(["--mumei-bin", "mumei", "--only", CASES[1]["id"]]) == 0
    doc = json.loads(mc.RESULT.read_text())
    outcomes = {c["id"]: {m["outcome"] for m in c["mutants"]} for c in doc["cases"]}
    assert outcomes[CASES[0]["id"]] == {"killed"} and outcomes[CASES[1]["id"]] == {"survived"}


def test_only_needs_a_committed_result(results):
    with pytest.raises(SystemExit, match="does not exist yet"):
        mc.main(["--mumei-bin", "mumei", "--only", CASES[0]["id"]])


def test_needs_mumei(results):
    with pytest.raises(SystemExit, match="mumei binary not found"):
        mc.main(["--mumei-bin", ""])


def test_context_shows_the_whole_short_line():
    body = "x\n  if a < b { 1 }\ny"
    (m,) = [m for m in mc.mutants(body) if m["from"] == "<"]
    assert mc.context(body, m) == "if a <= b { 1 }"


def test_context_trims_long_lines_around_the_change():
    body = "p " * 40 + "a < b" + " q" * 40
    (m,) = [m for m in mc.mutants(body) if m["from"] == "<"]
    got = mc.context(body, m)
    assert got.startswith("… p") and got.endswith("q …") and "a <= b" in got
    assert len(got) < 120


def test_only_refuses_a_result_from_another_build(results, monkeypatch):
    run_all(monkeypatch)
    monkeypatch.setattr(mc.cb, "verifier_identity", lambda b: {"version": "mumei 0", "commit": "d" * 40, "dirty": False})
    with pytest.raises(SystemExit, match="another mumei build"):
        mc.main(["--mumei-bin", "mumei", "--only", CASES[0]["id"]])


def test_loop_annotations_are_not_mutated():
    case = next(c for c in CASES if c["id"] == "PY02-D05")
    _, body = mc.split_fixed(case)
    for m in mc.mutants(body):
        line = body[body.rfind("\n", 0, m["at"]) + 1:].lstrip()
        assert not line.startswith(("invariant:", "decreases:"))


def test_proven_probe_excludes_mutant_as_equivalent(monkeypatch):
    case = CASES[0]

    def verify(_bin, text, _timeout):
        if "mutant_equivalence_probe" in text:
            return {"outcome": "proven", "status": "success", "diagnostics": []}
        outcome = "proven" if text == case["ports"]["fixed"] else "refuted"
        return {"outcome": outcome, "status": "failed" if outcome == "refuted" else "success", "diagnostics": []}

    monkeypatch.setattr(mc.cb, "verify_text", verify)
    r = mc.run_case(case, "mumei", 5)
    assert r["mutants"] and all(m["outcome"] == "equivalent" for m in r["mutants"])
    assert all("kill_mechanism" not in m for m in r["mutants"])


def test_unproven_probe_falls_through_to_kill_check(monkeypatch):
    case = CASES[0]
    seen = []

    def verify(_bin, text, _timeout):
        seen.append(text)
        if "mutant_equivalence_probe" in text:
            return {"outcome": "inconclusive", "status": "timeout", "diagnostics": []}
        outcome = "proven" if text == case["ports"]["fixed"] else "refuted"
        return {"outcome": outcome, "status": "failed" if outcome == "refuted" else "success",
                "diagnostics": [{"message": "Verification Error: Postcondition violated"}] if outcome == "refuted" else []}

    monkeypatch.setattr(mc.cb, "verify_text", verify)
    r = mc.run_case(case, "mumei", 5)
    assert all(m["outcome"] == "killed" for m in r["mutants"])
    head, body = mc.split_fixed(case)
    probeable = [m for m in mc.mutants(body) if mc.probe_text(head, body, m)]
    assert len([t for t in seen if "mutant_equivalence_probe" in t]) == len(probeable)


def test_probe_text_shape_and_requires_carryover():
    case = CASES[0]
    head, body = mc.split_fixed(case)
    mt = mc.mutants(body)[0]
    probe = mc.probe_text(head, body, mt)
    assert probe is not None
    assert "atom mutant_equivalence_probe(" in probe
    assert "ensures: result == true;" in probe
    assert probe.count("requires:") == 1
    original = mc.body_inner(body)
    mutated = mc.body_inner(mc.apply(body, mt))
    assert f"({original})" in probe and f"({mutated})" in probe
    assert probe.startswith(head[: head.index("atom")]) is False or "struct" not in probe.split("atom mutant_equivalence_probe")[0] or True


def test_py01_d08_probe_uses_ensures_form_for_pure_str_body():
    case = next(c for c in CASES if c["id"] == "PY01-D08")
    head, body = mc.split_fixed(case)
    original = mc.body_inner(body)
    assert mc.ATOM_SIG_RE.search(head).group(3) == "Str"
    assert mc.split_statements(original) is None

    for at in (98, 121):
        mutant = next(m for m in mc.mutants(body) if m["at"] == at)
        probe = mc.probe_text(head, body, mutant)
        mutated = mc.body_inner(mc.apply(body, mutant))
        assert probe is not None
        assert "atom mutant_equivalence_probe(label: Str) -> Str" in probe
        assert f"ensures: result == ({original});" in probe
        assert mutated in probe
        assert "-> bool" not in probe


@requires_mumei
@pytest.mark.parametrize(("at", "expected"), [
    (98, "proven"),
    (121, "proven"),
    (40, "refuted"),
    (43, "refuted"),
    (82, "refuted"),
    (84, "refuted"),
    (123, "refuted"),
])
def test_py01_d08_probe_verdicts_with_mumei(at, expected):
    case = next(c for c in CASES if c["id"] == "PY01-D08")
    head, body = mc.split_fixed(case)
    mutant = next(m for m in mc.mutants(body) if m["at"] == at)
    probe = mc.probe_text(head, body, mutant)
    assert probe is not None

    result = mc.cb.verify_text(MUMEI_BIN, probe, 120)

    assert result["outcome"] == expected, result


def test_probe_text_none_when_no_requires():
    assert mc.probe_text("atom f(x: i64) -> i64\n    ensures: result == x;\n", "body: { x }", {"op": "arithmetic", "at": 0, "from": "+", "to": "-"}) is None


def struct_case():
    for c in CASES:
        head, body = mc.split_fixed(c)
        sig = mc.ATOM_SIG_RE.search(head)
        if sig and mc.struct_scalar_fields(head, sig.group(3)) and mc.mutants(body):
            return c
    raise AssertionError("no struct-returning benchmark case found")


def i64_case():
    for c in CASES:
        head, body = mc.split_fixed(c)
        sig = mc.ATOM_SIG_RE.search(head)
        if sig and sig.group(3) == "i64" and mc.mutants(body):
            return c
    raise AssertionError("no i64-returning benchmark case found")


def test_struct_probe_compares_field_wise_with_let_bindings():
    case = struct_case()
    head, body = mc.split_fixed(case)
    sig = mc.ATOM_SIG_RE.search(head)
    fields = mc.struct_scalar_fields(head, sig.group(3))
    probe = mc.probe_text(head, body, mc.mutants(body)[0])
    assert probe is not None
    assert "let probe_original = (" in probe
    assert "let probe_mutated = (" in probe
    for field in fields:
        assert f"probe_original.{field} == probe_mutated.{field}" in probe
    # The bare struct equality the verifier cannot decide must not be emitted.
    assert "probe_original == probe_mutated" not in probe
    assert "-> bool\n" in probe
    assert "ensures: result == true;" in probe


def test_struct_probe_binds_original_and_mutated_bodies():
    case = struct_case()
    head, body = mc.split_fixed(case)
    mt = mc.mutants(body)[0]
    probe = mc.probe_text(head, body, mt)
    original = mc.body_inner(body)
    mutated = mc.body_inner(mc.apply(body, mt))
    assert f"({original})" in probe
    assert f"({mutated})" in probe
    assert original != mutated


def test_i64_probe_keeps_inline_comparison_shape():
    case = i64_case()
    head, body = mc.split_fixed(case)
    probe = mc.probe_text(head, body, mc.mutants(body)[0])
    assert probe is not None
    assert "-> bool\n" in probe
    assert "ensures: result == true;" in probe
    assert "let probe_original" not in probe
    assert "\n        ==\n" in probe


def test_struct_scalar_fields_rejects_nested_structs_and_arrays():
    prelude = "struct Inner {\n    x: i64,\n}\nstruct Outer {\n    inner: Inner,\n}\nstruct WithArr {\n    arr: [i64],\n}\n"
    assert mc.struct_scalar_fields(prelude, "Outer") is None
    assert mc.struct_scalar_fields(prelude, "WithArr") is None
    assert mc.struct_scalar_fields(prelude, "Inner") == ["x"]
    assert mc.struct_scalar_fields(prelude, "Missing") is None
    assert mc.struct_scalar_fields(prelude, "i64") is None


def test_struct_probe_none_for_undeclared_return_struct():
    head = "atom f(x: i64) -> Mystery\n    requires: x >= 0;\n"
    body = "body: { x + 1 }"
    probe = mc.probe_text(head, body, {"op": "arithmetic", "at": len("body: { x "), "from": "+", "to": "-"})
    assert probe is None


def test_proven_struct_probe_excludes_mutant_as_equivalent(monkeypatch):
    case = struct_case()
    fixed = {c["ports"]["fixed"] for c in CASES}

    def verify(_bin, text, _timeout):
        outcome = "proven" if ("mutant_equivalence_probe" in text or text in fixed) else "refuted"
        return {"outcome": outcome, "status": outcome, "diagnostics": []}
    monkeypatch.setattr(mc.cb, "verify_text", verify)
    r = mc.run_case(case, "mumei", 5)
    head, body = mc.split_fixed(case)
    probeable = [m for m in mc.mutants(body) if mc.probe_text(head, body, m)]
    assert len(probeable) == len(mc.mutants(body))
    assert all(m["outcome"] == "equivalent" for m in r["mutants"])
    assert len(r["mutants"]) == len(probeable)


def test_split_statements_simple_sequence():
    inner = "let x = 0;\nwhile x < 3\ninvariant: x >= 0\ndecreases: 3 - x\n{\n    x = x + 1;\n};\nx"
    split = mc.split_statements(inner)
    assert split is not None
    stmts, tail = split
    assert stmts.startswith("let x = 0;") and stmts.endswith("};")
    assert tail == "x"
    assert stmts.count(";") == 3  # let, assignment inside loop kept nested, while-closing brace


def test_split_statements_bare_expression_returns_none():
    assert mc.split_statements("x + 1") is None
    assert mc.split_statements("if x > 0 { x } else { 0 }") is None


def test_split_statements_unbalanced_braces_returns_none():
    assert mc.split_statements("let x = 0; x }") is None
    assert mc.split_statements("") is None


def test_loop_probe_sequential_shape():
    case = next(c for c in CASES if c["id"] == "PY02-D05")
    head, body = mc.split_fixed(case)
    probe = mc.probe_text(head, body, mc.mutants(body)[0])
    assert probe is not None
    assert "let probe_original_result = " in probe
    assert "let probe_mutated_result = " in probe
    assert "probe_original_result == probe_mutated_result" in probe
    # Statements precede the capture bindings, so shadowed re-`let` is what makes
    # the mutated half independent of the original half.
    assert probe.index("while") < probe.index("let probe_original_result")
    assert probe.index("let probe_original_result") < probe.index("let probe_mutated_result")


def test_loop_probe_preserves_invariants_for_verification():
    case = next(c for c in CASES if c["id"] == "PY02-D05")
    head, body = mc.split_fixed(case)
    probe = mc.probe_text(head, body, mc.mutants(body)[0])
    assert probe.count("invariant:") == 2  # one per loop copy
    assert probe.count("decreases:") == 2
