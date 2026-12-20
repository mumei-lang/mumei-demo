"""Tests for the opt-in environment premise scenario contract."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_scenario_contracts as contracts  # noqa: E402
from scenario_evidence import EvidenceError, resolve_environment_premises  # noqa: E402

PILOT = ROOT / "scenarios" / "io_behavioral_refinement"
LEDGER_NAME = "environment-premise-ledger.json"


@pytest.fixture
def ledger(tmp_path):
    path = tmp_path / LEDGER_NAME
    path.write_bytes((PILOT / LEDGER_NAME).read_bytes())
    return path


def test_one_scenario_opts_in_and_resolves_distinct_statuses():
    opted_in = [
        path for path in contracts.SCENARIO_FILES
        if "environment_premise_ids" in json.loads(path.read_text(encoding="utf-8"))
    ]
    assert opted_in == [PILOT / "scenario.json"]
    assert contracts._check_file(opted_in[0]) == []
    scenario = json.loads(opted_in[0].read_text(encoding="utf-8"))
    rows = resolve_environment_premises(scenario, PILOT)
    assert [row["id"] for row in rows] == scenario["environment_premise_ids"]
    assert [row["status"] for row in rows] == ["assumed", "tested"]


def test_scenario_contract_check_reports_unknown_id(tmp_path, monkeypatch, ledger):
    monkeypatch.setattr(contracts, "REPO_ROOT", tmp_path)
    path = tmp_path / "scenario.json"
    path.write_text('{"environment_premise_ids": ["no-such-id"]}', encoding="utf-8")
    assert contracts._check_file(path) == [
        "scenario.json: environment premise references: environment_premise_ids[0]: unknown premise ID"
    ]


@pytest.mark.parametrize(
    "invalid_json",
    [
        '{"environment_premise_ids": [], "environment_premise_ids": []}',
        '{"environment_premise_ids": [], "unused": NaN}',
        '{"environment_premise_ids": [], "unused": Infinity}',
        '{"environment_premise_ids": [], "unused": -Infinity}',
    ],
)
def test_scenario_contract_rejects_invalid_json(tmp_path, monkeypatch, invalid_json):
    monkeypatch.setattr(contracts, "REPO_ROOT", tmp_path)
    path = tmp_path / "scenario.json"
    path.write_text(invalid_json, encoding="utf-8")
    assert contracts._check_file(path) == ["scenario.json: missing or invalid JSON artifact"]


@pytest.mark.parametrize(
    ("refs", "message"),
    [
        (["IO.fixed-input-stream"], "unknown premise ID"),
        (["io.fixed-input-stream", "io.fixed-input-stream"], "duplicate environment premise reference"),
        ({"id": "io.fixed-input-stream"}, "list of nonempty identifiers"),
        ([0], "list of nonempty identifiers"),
        (["  "], "list of nonempty identifiers"),
        (None, "list of nonempty identifiers"),
    ],
)
def test_bad_references(ledger, refs, message):
    with pytest.raises(EvidenceError, match=message):
        resolve_environment_premises({"environment_premise_ids": refs}, ledger.parent)


@pytest.mark.parametrize(
    "field", ["id", "statement", "breaker", "status", "invalidation_impact", "scope", "dependent_evidence_refs"],
)
def test_missing_ledger_fields(ledger, field):
    data = json.loads(ledger.read_text(encoding="utf-8"))
    del data["premises"][0][field]
    ledger.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(EvidenceError, match=r"invalid environment premise ledger \(required\)"):
        resolve_environment_premises({"environment_premise_ids": ["io.fixed-input-stream"]}, ledger.parent)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("id", "io.fixed-input-stream", "duplicate environment premise ID"),
        ("status", "proved", r"invalid environment premise ledger \(enum\)"),
    ],
)
def test_damaged_ledger(ledger, field, value, message):
    data = json.loads(ledger.read_text(encoding="utf-8"))
    data["premises"][0][field] = value
    ledger.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(EvidenceError, match=message):
        resolve_environment_premises({"environment_premise_ids": ["io.fixed-input-stream"]}, ledger.parent)


def test_opt_in_requires_ledger_but_legacy_scenarios_do_not(tmp_path):
    assert resolve_environment_premises({}, tmp_path) == []
    with pytest.raises(EvidenceError, match="missing or invalid JSON artifact"):
        resolve_environment_premises({"environment_premise_ids": []}, tmp_path)


def test_ledger_rejects_duplicate_json_keys(ledger):
    data = ledger.read_text(encoding="utf-8").replace('"status": "assumed"', '"status": "assumed", "status": "tested"')
    ledger.write_text(data, encoding="utf-8")
    with pytest.raises(EvidenceError, match="missing or invalid JSON artifact"):
        resolve_environment_premises({"environment_premise_ids": []}, ledger.parent)


def test_empty_ledger_has_no_resolvable_ids(ledger):
    data = json.loads(ledger.read_text(encoding="utf-8"))
    data["premises"] = []
    ledger.write_text(json.dumps(data), encoding="utf-8")
    assert resolve_environment_premises({"environment_premise_ids": []}, ledger.parent) == []
    with pytest.raises(EvidenceError, match="unknown premise ID"):
        resolve_environment_premises({"environment_premise_ids": ["io.fixed-input-stream"]}, ledger.parent)


def test_ledger_symlink_cannot_escape_scenario_folder(ledger):
    folder = ledger.parent / "scenario"
    folder.mkdir()
    (folder / LEDGER_NAME).symlink_to(ledger)
    with pytest.raises(EvidenceError, match="invalid artifact path"):
        resolve_environment_premises({"environment_premise_ids": []}, folder)
