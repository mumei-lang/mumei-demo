"""Tests for native boundary replay construction, classification, and evidence checks."""

import copy
import importlib.util
import json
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

N_GE_2 = "(n == 1 => result == label) && (n >= 2 => result == parts[1])"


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
    values = {"parts": [1, 2], "n": 2, "label": 1}
    free = br.build_free_result_text(d08, values)
    constant = br.build_constant_result_text(d08, values, 2)

    assert "atom subcategory(parts: [i64], n: i64, label: i64, native_result: i64)" in free
    assert "requires: (len(parts) == n && n >= 1" in free
    assert "len(parts) == 2" in free
    assert "parts[0] == 1" in free and "parts[1] == 2" in free
    assert "n == 2" in free and "label == 1" in free
    assert "ensures: (n == 1 => result == label) && (n == 2 => result == parts[1]);" in free
    assert "body: {\n        native_result\n    }" in free
    assert "native_result" not in constant
    assert "atom subcategory(parts: [i64], n: i64, label: i64)" in constant
    assert "body: {\n        2\n    }" in constant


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


def test_candidate_n_ge_2_is_unrepresentable_at_n3(monkeypatch, d08, boundary, tmp_path):
    entry = copy.deepcopy(boundary[0])
    entry["inputs"] = [next(item for item in entry["inputs"] if item["name"] == "n3")]
    monkeypatch.setattr(br.rb, "fixed_tree", lambda *args, **kwargs: tmp_path)
    monkeypatch.setattr(br, "run_python_model", lambda *args, **kwargs: {
        "model_result": None,
        "observed": "subcategory('p1:p2:p3') -> 'p2:p3'",
    })
    seen = []

    def verify(_mumei_bin, text, _timeout):
        seen.append(text)
        return {"outcome": "refuted", "status": "failed"}

    monkeypatch.setattr(br.rb, "verify_text", verify)
    rows = br.run_boundaries([entry], "mumei", 10, N_GE_2)

    assert len(rows) == 1
    assert rows[0]["classification"] == "unrepresentable"
    assert rows[0]["native"]["model_result"] is None
    assert len(seen) == 1 and N_GE_2 in seen[0]
    assert "native_result: i64" in seen[0]


def test_adopted_n_eq_2_clause_is_unconstrained_at_n3(monkeypatch, boundary, tmp_path):
    entry = copy.deepcopy(boundary[0])
    entry["inputs"] = [next(item for item in entry["inputs"] if item["name"] == "n3")]
    monkeypatch.setattr(br.rb, "fixed_tree", lambda *args, **kwargs: tmp_path)
    monkeypatch.setattr(br, "run_python_model", lambda *args, **kwargs: {
        "model_result": None,
        "observed": "subcategory('p1:p2:p3') -> 'p2:p3'",
    })
    seen = []

    def verify(_mumei_bin, text, _timeout):
        seen.append(text)
        return {"outcome": "proven", "status": "success"}

    monkeypatch.setattr(br.rb, "verify_text", verify)
    rows = br.run_boundaries([entry], "mumei", 10)

    assert rows[0]["classification"] == "unconstrained"
    assert rows[0]["ensures"] == "(n == 1 => result == label) && (n == 2 => result == parts[1])"
    assert len(seen) == 1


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
    doc["rows"][0]["classification"] = "unrepresentable"
    problems = br.check(doc, boundary)
    assert any("stored classification does not follow" in problem for problem in problems)
    assert any("failing boundary classification" in problem for problem in problems)


def test_recorded_d08_rows_admit_n1_n2_and_leave_n3_unconstrained(committed):
    rows = {row["input"]: row["classification"] for row in committed["rows"] if row["case"] == "PY01-D08"}
    assert rows == {"n1": "admits", "n2": "admits", "n3": "unconstrained"}


def test_python_driver_on_fixed_tree_reports_n3_null_and_n2_two(d08):
    tree = br.rb.fixed_tree(
        br.rb.SPECIMENS_ROOT / d08["language"] / d08["specimen"], {})
    requests = [
        {"case": "PY01-D08", "values": {"parts": [1, 2, 3], "n": 3, "label": 1}},
        {"case": "PY01-D08", "values": {"parts": [1, 2], "n": 2, "label": 1}},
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
    assert [row["model_result"] for row in rows] == [None, 2]
    assert "p2:p3" in rows[0]["observed"]
    assert "-> 'p2'" in rows[1]["observed"]
