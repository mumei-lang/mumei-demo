"""Tests for native boundary replay construction, classification, and evidence checks."""

import copy
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))
spec = importlib.util.spec_from_file_location(
    "run_boundary_replay", REPO_ROOT / "scripts" / "run_boundary_replay.py")
br = importlib.util.module_from_spec(spec)
sys.modules["run_boundary_replay"] = br
spec.loader.exec_module(br)


@pytest.fixture(scope="module")
def cases():
    loaded, errors = br.rb.load_cases()
    assert not errors
    return loaded


@pytest.fixture(scope="module")
def d08(cases):
    return next(case for case in cases if case["id"] == "PY01-D08")


@pytest.fixture(scope="module")
def boundary(d08):
    return br.load_boundaries([d08], "PY01-D08")


@pytest.fixture(scope="module")
def committed():
    return json.loads(br.RESULT_PATH.read_text())


def test_synthetic_text_pins_inputs_and_replaces_the_body(d08):
    values = {"label": "p1:p2"}
    free = br.build_free_result_text(d08, values)
    constant = br.build_constant_result_text(d08, values, "p2")

    assert "atom subcategory(label: Str, native_result: Str)" in free
    assert 'requires: (true) && label == "p1:p2";' in free
    assert 'ensures: (index_of(label, ":") < 0 => result == label)' in free
    assert "body: {\n        native_result\n    }" in free
    assert "native_result" not in constant
    assert "atom subcategory(label: Str)" in constant
    assert 'body: {\n        "p2"\n    }' in constant


@pytest.mark.parametrize(
    "free, model, constant, expected",
    [
        ("proven", 7, None, "unconstrained"),
        ("refuted", None, None, "unrepresentable"),
        ("refuted", 7, "proven", "admits"),
        ("refuted", 7, "refuted", "contradicts"),
        ("inconclusive", 7, None, "inconclusive"),
    ],
)
def test_classifies_all_boundary_row_kinds(free, model, constant, expected):
    row = {
        "free_result": {"outcome": free},
        "native": {"model_result": model, "observed": "native"},
    }
    if constant is not None:
        row["constant_result"] = {"outcome": constant}
    assert br.classify_row(row) == expected


def test_candidate_that_truncates_a_second_colon_contradicts_n3(monkeypatch, boundary, tmp_path):
    entry = copy.deepcopy(boundary[0])
    entry["inputs"] = [next(item for item in entry["inputs"] if item["name"] == "n3")]
    monkeypatch.setattr(br.rb, "fixed_tree", lambda *args, **kwargs: tmp_path)
    monkeypatch.setattr(br, "run_native_model", lambda *args, **kwargs: {
        "model_result": "p2:p3",
        "observed": "subcategory('p1:p2:p3') -> 'p2:p3'",
    })
    seen = []

    def verify(_mumei_bin, text, _timeout):
        seen.append(text)
        return {"outcome": "refuted", "status": "failed"}

    monkeypatch.setattr(br.rb, "verify_text", verify)
    rows = br.run_boundaries([entry], "mumei", 10, 'result == "p2"')

    assert len(rows) == 1
    assert rows[0]["classification"] == "contradicts"
    assert rows[0]["native"]["model_result"] == "p2:p3"
    assert len(seen) == 2 and 'result == "p2"' in seen[0]
    assert "native_result: Str" in seen[0]


def test_adopted_first_colon_contract_admits_n3_native_result(monkeypatch, boundary, tmp_path):
    entry = copy.deepcopy(boundary[0])
    entry["inputs"] = [next(item for item in entry["inputs"] if item["name"] == "n3")]
    monkeypatch.setattr(br.rb, "fixed_tree", lambda *args, **kwargs: tmp_path)
    monkeypatch.setattr(br, "run_native_model", lambda *args, **kwargs: {
        "model_result": "p2:p3",
        "observed": "subcategory('p1:p2:p3') -> 'p2:p3'",
    })
    seen = []

    def verify(_mumei_bin, text, _timeout):
        seen.append(text)
        return {"outcome": "refuted" if "native_result: Str" in text else "proven",
                "status": "failed" if "native_result: Str" in text else "success"}

    monkeypatch.setattr(br.rb, "verify_text", verify)
    rows = br.run_boundaries([entry], "mumei", 10)

    assert rows[0]["classification"] == "admits"
    assert rows[0]["ensures"] == br.rb.header_ensures(entry["case"]["header"])
    assert rows[0]["constant_result"]["outcome"] == "proven"
    assert len(seen) == 2


def test_check_detects_stale_case_hash(committed, boundary):
    doc = copy.deepcopy(committed)
    doc["case_hashes"]["PY01-D08"] = "stale"
    assert any("case changed" in problem for problem in br.check(doc, boundary))


def test_check_detects_stale_boundary_json(committed, boundary, tmp_path):
    changed_path = tmp_path / "boundary.json"
    changed_path.write_bytes(boundary[0]["path"].read_bytes() + b"\n")
    changed = [dict(boundary[0], path=changed_path)]
    assert any("boundary.json changed" in problem for problem in br.check(committed, changed))


def test_check_detects_stale_driver(committed, boundary, monkeypatch):
    monkeypatch.setattr(br, "drivers_hash", lambda: "stale")
    assert any("boundary drivers changed" in problem for problem in br.check(committed, boundary))


def test_check_detects_stale_markdown(committed, boundary, monkeypatch, tmp_path):
    stale_markdown = tmp_path / "BOUNDARY_REPLAY.md"
    stale_markdown.write_text("stale\n")
    monkeypatch.setattr(br, "MARKDOWN_PATH", stale_markdown)
    assert any("BOUNDARY_REPLAY.md is out of date" in problem for problem in br.check(committed, boundary))


def test_check_rejects_failing_rows(committed, boundary):
    doc = copy.deepcopy(committed)
    next(row for row in doc["rows"] if row["case"] == "PY01-D08")["classification"] = "unrepresentable"
    problems = br.check(doc, boundary)
    assert any("stored classification does not follow" in problem for problem in problems)
    assert any("failing boundary classification" in problem for problem in problems)


def test_recorded_d08_rows_admit_all_boundaries(committed):
    rows = {row["input"]: row["classification"] for row in committed["rows"] if row["case"] == "PY01-D08"}
    assert rows == {"n1": "admits", "n2": "admits", "n3": "admits", "empty_suffix": "admits"}


def test_committed_rows_include_current_boundary_cases(committed):
    case_ids = (
        "RS01-D02", "RS01-D03", "RS01-D06", "TS01-D07", "GO01-D07", "GO02-D03", "RS02-D01",
        "SOL02-D11", "PY01-D08", "PY02-D05", "TS03-D04", "TS03-D09",
        "PY02-D08", "PY03-D05", "PY04-D10", "RS02-D05", "RS03-D04", "SOL03-D02",
        "SOL01-D05", "SOL01-D06", "SOL02-D06", "SOL02-D07", "SOL03-D03",
    )
    rows = {case: {row["input"]: row["classification"] for row in committed["rows"] if row["case"] == case}
            for case in case_ids}
    assert {case: len(values) for case, values in rows.items()} == {
        "RS01-D02": 4, "RS01-D03": 10, "RS01-D06": 10, "TS01-D07": 7, "GO01-D07": 6,
        "GO02-D03": 5, "RS02-D01": 4,
        "SOL02-D11": 3, "PY01-D08": 4, "PY02-D05": 3, "TS03-D04": 4, "TS03-D09": 9,
        "PY02-D08": 7, "PY03-D05": 6, "PY04-D10": 3, "RS02-D05": 4, "RS03-D04": 6, "SOL03-D02": 6,
        "SOL01-D05": 3, "SOL01-D06": 5, "SOL02-D06": 4, "SOL02-D07": 6, "SOL03-D03": 6,
    }
    assert all(kind in br.PASS_KINDS for values in rows.values() for kind in values.values())


def test_p1x_wave1_boundary_rows_are_native_and_admitted(committed):
    expected = {
        "PY02-D08": {"zero_duration", "negative_hours_zero_minutes", "one_minute", "one_hour", "maximum_tokens",
                     "hour_token_too_wide", "minute_token_too_wide"},
        "PY03-D05": {"zero_offset_zero_limit", "offset_zero_limit_one", "offset_at_end",
                     "offset_past_end", "very_large_offset_and_limit", "negative_limit_rejected"},
        "PY04-D10": {"zero_ttl", "one_second_ttl", "positive_ttl_at_i64_max"},
        "RS02-D05": {"sum_i32_max", "sum_i32_min", "sum_above_i32_max", "sum_below_i32_min"},
        "RS03-D04": {"product_i32_max", "product_i32_min", "product_i32_min_nontrivial",
                     "product_above_i32_max", "product_below_i32_min", "zero_factor"},
        "SOL03-D02": {"rpt_equals_paid", "rpt_one_above_paid", "rpt_one_below_paid"},
    }
    rows = {case: [row for row in committed["rows"] if row["case"] == case] for case in expected}
    for case, names in expected.items():
        selected = [row for row in rows[case] if row["input"] in names]
        assert {row["input"] for row in selected} == names
        assert all(row["classification"] == "admits" for row in selected)
        assert all(row["native"]["model_result"] is not None for row in selected)


def test_transfer_boundary_setup_is_forwarded_outside_model_values(cases, monkeypatch, tmp_path):
    case = next(case for case in cases if case["id"] == "PY03-D01")
    entry = br.load_boundaries(cases, case["id"])[0]
    source_closed = next(item for item in entry["inputs"] if item["name"] == "source_closed")
    seen = {}

    def run_driver(_language, _specimen, _tree, requests, **_kwargs):
        seen["request"] = requests[0]
        return {case["id"]: {
            "case": case["id"],
            "model_result": {"ok": False, "src": 1000, "dst": 500, "house": 100},
            "observed": "transfer raised",
        }}

    monkeypatch.setattr(br.nr, "run_native_driver", run_driver)
    result = br.run_native_model(case, tmp_path, source_closed, 30)

    assert set(source_closed["values"]) == {"src", "dst", "house", "dst_exists", "distinct_open", "amount"}
    assert seen["request"]["setup"] == {"src_closed": True}
    assert result["model_result"] == {"ok": False, "src": 1000, "dst": 500, "house": 100}


def test_tier_a_typescript_boundary_inputs(cases):
    ts01 = br.load_boundaries(cases, "TS01-D07")[0]["inputs"]
    ts01_values = {tuple(item["values"][key] for key in ("missing", "numeric", "value"))
                   for item in ts01}
    assert ts01_values == (
        {(False, True, value) for value in (0, 1, 3, 5, 6)}
        | {(True, False, 0), (False, False, 3)}
    )

    ts03 = br.load_boundaries(cases, "TS03-D09")[0]["inputs"]
    assert {item["values"]["percent"] for item in ts03} == {-1, 0, 1, 50, 100, 101}
    assert all(item["values"]["amount"] == 1000 for item in ts03
               if item["name"] not in {"safe_integer_edge", "over_safe_integer_edge"})
    assert next(item["values"]["amount"] for item in ts03 if item["name"] == "safe_integer_edge") == 90071992547409
    assert next(item["values"]["amount"] for item in ts03 if item["name"] == "over_safe_integer_edge") == 90071992547410


def test_tier_b_boundary_inputs(cases):
    go01 = br.load_boundaries(cases, "GO01-D07")[0]["inputs"]
    assert {(item["values"]["n"], item["values"]["has_limit"], item["values"]["limit"])
            for item in go01} == {
        (5, False, 0), (5, True, -1), (5, True, 0), (5, True, 1), (5, True, 5), (5, True, 6),
    }

    go02 = br.load_boundaries(cases, "GO02-D03")[0]["inputs"]
    assert {item["values"]["top"] for item in go02} == {-1, 0, 1, 3, 4}
    assert all(item["values"]["n_paths"] == 3 for item in go02)

    rust = br.load_boundaries(cases, "RS02-D01")[0]["inputs"]
    assert {item["values"]["words"] for item in rust} == {0, 1, 2, 3}

    ts03 = br.load_boundaries(cases, "TS03-D04")[0]["inputs"]
    assert {item["values"]["quantity"] for item in ts03} == {-1, 0, 1, 2}


def test_rs01_transfer_boundary_inputs(cases):
    for case_id in ("RS01-D03", "RS01-D06"):
        inputs = br.load_boundaries(cases, case_id)[0]["inputs"]
        by_name = {item["name"]: item["values"] for item in inputs}
        assert set(by_name) == {
            "negative_amount", "zero_amount", "one_cent", "balance_exact", "balance_short",
            "limit_exact", "limit_exceeded", "spent_over_limit", "queued_balance", "large_limit",
        }
        assert {by_name[name]["amount"] for name in ("negative_amount", "zero_amount", "one_cent")} == {-1, 0, 1}
        assert by_name["balance_exact"]["balance"] - by_name["balance_exact"]["queued"] == by_name["balance_exact"]["amount"]
        assert by_name["balance_short"]["balance"] - by_name["balance_short"]["queued"] == by_name["balance_short"]["amount"] - 1
        assert by_name["limit_exact"]["spent"] + by_name["limit_exact"]["amount"] == by_name["limit_exact"]["limit"]
        assert by_name["limit_exceeded"]["spent"] + by_name["limit_exceeded"]["amount"] == by_name["limit_exceeded"]["limit"] + 1
        assert by_name["spent_over_limit"]["spent"] > by_name["spent_over_limit"]["limit"]
        assert by_name["queued_balance"]["queued"] > 0
        assert by_name["large_limit"]["limit"] > 1_000_000_000


def test_python_driver_on_fixed_tree_reports_native_string_results(d08):
    tree = br.rb.fixed_tree(
        br.rb.SPECIMENS_ROOT / d08["language"] / d08["specimen"], {})
    requests = [
        {"case": "PY01-D08", "values": {"label": "p1:p2:p3"}},
        {"case": "PY01-D08", "values": {"label": "p1:p2"}},
        {"case": "PY01-D08", "values": {"label": "p1:"}},
    ]
    proc = subprocess.run(
        [sys.executable, str(br.DRIVER_DIR / "python.py"), str(tree)],
        input="".join(json.dumps(request) + "\n" for request in requests),
        text=True,
        capture_output=True,
        cwd=tree,
        check=True,
    )
    rows = [json.loads(line) for line in proc.stdout.splitlines()]
    assert [row["model_result"] for row in rows] == ["p2:p3", "p2", ""]
    assert "p2:p3" in rows[0]["observed"]
    assert "-> 'p2'" in rows[1]["observed"]


def test_python_boundary_driver_on_fixed_tree_reports_exact_overtime(cases):
    case = next(case for case in cases if case["id"] == "PY02-D05")
    tree = br.rb.fixed_tree(
        br.rb.SPECIMENS_ROOT / case["language"] / case["specimen"], {})
    request = {"case": "PY02-D05", "values": {"daily": [5, 1, 7], "n": 3, "threshold": 3}}
    proc = subprocess.run(
        [sys.executable, str(br.DRIVER_DIR / "python.py"), str(tree)],
        input=json.dumps(request) + "\n",
        text=True,
        capture_output=True,
        cwd=tree,
        check=True,
    )
    row = json.loads(proc.stdout)
    assert row["model_result"] == 6
    assert "overtime_minutes" in row["observed"]


def test_struct_result_synthetic_text_and_model_validation(cases):
    case = next(case for case in cases if case["id"] == "TS01-D07")
    values = {"missing": True, "numeric": False, "value": 0}
    free = br.build_free_result_text(case, values)
    constant = br.build_constant_result_text(case, values, {"ok": True, "value": 3})
    assert "native_ok: bool, native_value: i64" in free
    assert "Parsed { ok: native_ok, value: native_value }" in free
    assert "Parsed { ok: true, value: 3 }" in constant
    with pytest.raises(ValueError, match="must be exactly"):
        br.validate_model_result(case, {"ok": True, "value": 3, "extra": 1})
    with pytest.raises(ValueError, match="must be a boolean"):
        br.validate_model_result(case, {"ok": 1, "value": 3})
    with pytest.raises(ValueError, match="must be an i64"):
        br.validate_model_result(case, {"ok": True, "value": True})


def test_python_unbounded_integer_boundary_result_is_expressed_arithmetically(cases):
    case = next(case for case in cases if case["id"] == "PY04-D10")
    model_result = {"ok": True, "value": 9223372036854775808}
    br.validate_model_result(case, model_result)
    text = br.build_constant_result_text(
        case,
        {"now": 9223372036854775807, "ttl_seconds": 1},
        model_result,
    )
    assert "value: 9223372036854775807 + 1" in text


def test_non_python_unbounded_integer_boundary_result_is_rejected(cases):
    case = next(case for case in cases if case["id"] == "RS02-D05")
    with pytest.raises(ValueError, match=r"model_result\.value must be an i64"):
        br.validate_model_result(case, {"ok": True, "value": 9223372036854775808})


def test_i64_min_boundary_input_uses_safe_arithmetic_literal(cases):
    case = next(case for case in cases if case["id"] == "RS01-D12")
    assert br.mm_literal(-(2**63)) == "((0 - 9223372036854775807) - 1)"
    text = br.build_free_result_text(
        case, {"balance": -(2**63), "cents": 1, "account_exists": True})
    assert "balance == ((0 - 9223372036854775807) - 1)" in text


def test_str_result_uses_safe_mumei_literal():
    header = "atom echo(value: Str) -> Str\n    requires: true;\n    ensures: result == value;\n    "
    case = {"atom": "echo", "prelude": "", "header": header,
            "ports": {"fixed": header + "body: { value }\n"}}
    free = br.build_free_result_text(case, {"value": "B"})
    constant = br.build_constant_result_text(case, {"value": "B"}, "B")
    assert "native_result: Str" in free
    assert 'body: {\n        "B"\n    }' in constant


def test_struct_str_field_uses_safe_literal_and_validation():
    prelude = "struct Payload {\n    label: Str,\n    ok: bool\n}\n"
    header = "atom parse(value: Str) -> Payload\n    requires: true;\n    ensures: result.ok;\n    "
    case = {"atom": "parse", "prelude": prelude, "header": header,
            "ports": {"fixed": prelude + header + "body: { Payload { label: value, ok: true } }\n"}}
    free = br.build_free_result_text(case, {"value": "B"})
    constant = br.build_constant_result_text(case, {"value": "B"}, {"label": "P1", "ok": True})
    assert "native_label: Str, native_ok: bool" in free
    assert 'Payload { label: native_label, ok: native_ok }' in free
    assert 'Payload { label: "P1", ok: true }' in constant
    with pytest.raises(ValueError, match="model_result.label must be a string"):
        br.validate_model_result(case, {"label": 1, "ok": True})


@pytest.mark.parametrize("case_id, tool, input_name, expected", [
    ("RS01-D02", "cargo", "over", 0),
    ("TS01-D07", "node", "missing", {"ok": True, "value": 3}),
    ("GO01-D07", "go", "large", {"ok": True, "value": 5}),
    ("GO02-D03", "go", "large", {"ok": True, "value": 3}),
    ("RS02-D01", "cargo", "one_word", {"ok": False, "value": 0}),
    ("RS02-D01", "cargo", "two_words", {"ok": True, "value": 1}),
    ("TS03-D04", "node", "negative", {"ok": False, "value": 0}),
    ("TS03-D04", "node", "one", {"ok": True, "value": 1}),
    ("SOL02-D11", "forge", "outbid", {"bid_of": 0, "pending": 1}),
])
def test_language_boundary_driver_on_fixed_tree(cases, case_id, tool, input_name, expected):
    available = shutil.which(tool)
    if tool == "go":
        available = available or (Path.home() / ".local" / "go" / "bin" / "go").is_file()
    if not available:
        pytest.skip(f"{tool} is unavailable")
    case = next(case for case in cases if case["id"] == case_id)
    boundary = br.load_boundaries([case], case_id)[0]
    item = next(item for item in boundary["inputs"] if item["name"] == input_name)
    cache = {}
    tree = br.rb.fixed_tree(br.rb.SPECIMENS_ROOT / case["language"] / case["specimen"], cache)
    result = br.run_native_model(case, tree, item, 300)
    assert result["model_result"] == expected
