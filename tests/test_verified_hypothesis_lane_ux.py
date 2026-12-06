"""Recompute the published audit lane comparison without Agent or network access."""

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

import pytest

ANALYSIS = Path(__file__).resolve().parents[1] / "docs" / "analysis"
STEM = "2026-12-06-verified-hypothesis-lane-ux"
ARTIFACTS = ANALYSIS / STEM
LANES = ("deterministic", "llm")
TIERS = (
    "verified_defect_evidence",
    "llm_hypothesis",
    "spec_refinement_candidate",
    "spec_quality",
    "unsupported_extraction",
    "environment",
)
BY_TIER = "mumei:evidence_tier"


def load(path):
    return json.loads((ARTIFACTS / path).read_bytes())


def reported_results():
    report = (ANALYSIS / f"{STEM}-evidence.md").read_text()
    section = report.split("## Observed results\n", 1)[1].split("\n## ", 1)[0]
    rows = {}
    for line in section.splitlines():
        cells = line.split("|")[1:-1]
        if len(cells) != 3:
            continue
        name, *values = (cell.strip() for cell in cells)
        if values[-1].isdigit():
            assert name not in rows
            rows[name] = tuple(int(value) for value in values)
    return rows


def lane_observations(lane):
    audit = load(f"{lane}/audit.json")
    sarif = load(f"{lane}/audit.sarif")["runs"][0]
    harness = load(f"{lane}/harness.json")
    validation = load(f"{lane}/validation.json")
    exits = load(f"{lane}/exit.json")

    by_tier = Counter(row["evidence_tier"] for row in audit["findings"])
    assert by_tier.keys() <= set(TIERS)
    assert audit["finding_summary"]["by_tier"] == {tier: by_tier[tier] for tier in TIERS}
    sarif_counts = Counter(row["properties"][BY_TIER] for row in sarif["results"])
    assert sarif_counts == sarif["properties"]["mumei:evidence_tier_counts"]
    sarif_errors = Counter(
        row["properties"][BY_TIER] for row in sarif["results"] if row["level"] == "error"
    )
    assert exits["audit"] == harness["cli_exit"] == harness["gate_exit_codes"]["refuted"]
    assert validation["status"] == "validated"
    assert validation["report_count"] == 1

    return {
        **{f"JSON `{tier}`": by_tier[tier] for tier in TIERS},
        "SARIF error / `verified_defect_evidence`": sarif_errors["verified_defect_evidence"],
        "SARIF error / `llm_hypothesis`": sarif_errors["llm_hypothesis"],
        "CLI exit, `--fail-on refuted`": exits["audit"],
        "Same-result `high-confidence` gate": harness["gate_exit_codes"]["high-confidence"],
        "Same-result `never` gate": harness["gate_exit_codes"]["never"],
        "`validate-audit-tiers` exit": exits["validation"],
        "Validator problems": len(validation["problems"]),
    }


def test_report_counts_reconcile_with_independent_lane_artifacts():
    deterministic, llm = map(lane_observations, LANES)
    assert deterministic.keys() == llm.keys()
    assert reported_results() == {
        row: (value, llm[row]) for row, value in deterministic.items()
    }


@pytest.mark.parametrize(("lane", "tier"), tuple(zip(LANES, TIERS[:2], strict=True)))
def test_same_sarif_severity_does_not_promote_hypothesis(lane, tier):
    audit = load(f"{lane}/audit.json")
    code, = (row for row in audit["findings"] if row["category"] == "code")
    assert code["verification_basis"] == "z3"
    assert code["evidence_tier"] == tier
    assert audit["spec_extraction_llm"] is (lane == "llm")
    if lane == "llm":
        assert not any(row["evidence_tier"] == "verified_defect_evidence" for row in audit["findings"])
    sarif, = load(f"{lane}/audit.sarif")["runs"][0]["results"]
    assert sarif["level"] == "error"
    assert sarif["properties"][BY_TIER] == tier


def test_human_output_is_identical_but_json_embedded_text_distinguishes_tiers():
    deterministic, llm = [(ARTIFACTS / lane / "human.txt").read_bytes() for lane in LANES]
    assert deterministic == llm
    assert b"verification_status: `refuted`" in llm
    assert all(tier.encode() not in llm for tier in TIERS)
    assert "evidence_tiers: spec_refinement_candidate=1 verified_defect_evidence=1" in (
        load("deterministic/audit.json")["report"]
    )
    assert "evidence_tiers: llm_hypothesis=1 spec_refinement_candidate=1" in (
        load("llm/audit.json")["report"]
    )


def test_recorded_sdk_call_behavior_is_separate_by_lane():
    assert load("deterministic/harness.json")["sdk_calls"] == []
    calls = load("llm/harness.json")["sdk_calls"]
    assert len(calls) == load("llm/audit.json")["llm_usage"]["calls"] == 2
    for call in calls:
        assert call["status"] == "returned"
        assert type(call["temperature"]) is int
        assert call["temperature"] == 0


@pytest.mark.parametrize("lane", LANES)
def test_diagnostic_streams_are_retained_and_empty(lane):
    for stream in ("audit.stdout", "audit.stderr", "validation.stderr"):
        assert (ARTIFACTS / lane / stream).read_bytes() == b""


@pytest.mark.parametrize("lane", LANES)
def test_published_reports_redact_absolute_workspace_paths(lane):
    for name in ("audit.json", "human.txt"):
        data = (ARTIFACTS / lane / name).read_bytes()
        assert b"<workspace>/tiny_ledger.py" in data
        assert not re.search(rb"(?:/home/|/Users/|/tmp/|\b[A-Za-z]:(?:/|\\\\))", data)


def test_exact_capture_digests_and_published_prefixes():
    pins = load("pins.json")
    report = (ANALYSIS / f"{STEM}-evidence.md").read_text()
    section = report.split("## Digest pins\n", 1)[1]
    assert set(pins) == {"run_lane.py", "tiny_ledger.py"} | {
        path.relative_to(ARTIFACTS).as_posix() for lane in LANES
        for path in (ARTIFACTS / lane).iterdir()
    }
    for path, pin in pins.items():
        data = (ARTIFACTS / path).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        blob = hashlib.sha1(f"blob {len(data)}\0".encode() + data, usedforsecurity=False).hexdigest()
        assert pin == {"sha256": digest, "bytes": len(data), "git_blob_sha": blob}
        assert f"| `{path}` | `{digest[:16]}` | {len(data)} | `{blob[:16]}` |" in section
        assert digest not in report
