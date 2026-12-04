#!/usr/bin/env python3
"""Validate the first real-migration golden-path fixture."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.producer_edge_metadata import crosscheck_producer_metadata, validate_emitted_taxonomy_version  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "scenarios" / "real_migration_ymd2ord"
REQUIREMENTS = FIXTURE / "requirements.json"
MM = FIXTURE / "mumei" / "ymd2ord.mm"
STATUSES = {"formalized", "unformalized", "rejected", "assumed", "needs_review"}


def is_leap(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def host_reference(year: int, month: int, day: int) -> int:
    epochordinal = 719163
    y = year - 1
    days_before_year = y * 365 + y // 4 - y // 100 + y // 400 + 1 - epochordinal
    days_before_month = (-1, 0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)[month]
    return days_before_year + days_before_month + int(month > 2 and is_leap(year)) + day - 1


def validate(payload: dict) -> list[str]:
    errors: list[str] = []
    if payload.get("schema") != "mumei-demo.requirement-traceability-slice/v0":
        errors.append("unexpected schema")
    rows = payload.get("requirements", [])
    if [row.get("id") for row in rows] != [f"R{i}" for i in range(1, 12)]:
        errors.append("R1-R11 must be present exactly once and in order")
    for row in rows:
        if row.get("status") not in STATUSES:
            errors.append(f"{row.get('id')}: invalid status {row.get('status')}")
        if not row.get("rationale"):
            errors.append(f"{row.get('id')}: missing rationale")
    for observation in payload.get("host_observations", []):
        year, month, day = observation["input"]
        actual = host_reference(year, month, day)
        if actual != observation["output"]:
            errors.append(f"host observation {observation['input']}: expected {observation['output']}, reference computed {actual}")
    if "not host semantic-equivalence proof" not in payload.get("evidence_boundary", ""):
        errors.append("evidence boundary must exclude host semantic-equivalence proof")
    decisions = payload.get("domain_decisions", [])
    if [decision.get("requirement_id") for decision in decisions] != ["R2", "R3", "R11"]:
        errors.append("domain decisions must cover R2, R3, and R11 exactly once and in order")
    for decision in decisions:
        if decision.get("contract_treatment") != "caller_assumption":
            errors.append(f"{decision.get('requirement_id')}: contract treatment must be explicit caller_assumption")
        if not decision.get("host_evidence") or not decision.get("rationale"):
            errors.append(f"{decision.get('requirement_id')}: missing host evidence or rationale")
    if not any(decision.get("refinement") == "deliberate_refinement" for decision in decisions):
        errors.append("at least one domain decision must be marked deliberate_refinement")
    required_boundaries = {
        "epoch",
        "pre_epoch",
        "month_rollover",
        "leap_year",
        "non_leap_year",
        "century_leap",
        "century_non_leap",
        "adjacent_monotonicity",
    }
    boundary_rows = payload.get("boundary_checks", [])
    boundary_categories = {row.get("category") for row in boundary_rows}
    if boundary_categories != required_boundaries:
        errors.append("boundary checks must cover epoch, pre-epoch, month rollover, leap/non-leap, century leap rules, and adjacent monotonicity")
    observations = {tuple(row["input"]): row["output"] for row in payload.get("host_observations", [])}
    for row in boundary_rows:
        for key in row.get("observations", []):
            if tuple(key) not in observations:
                errors.append(f"boundary check {row.get('category')} references missing host observation {key}")
    for before, after in [((1970, 1, 1), (1970, 1, 2)), ((1971, 2, 28), (1971, 3, 1)), ((1972, 2, 29), (1972, 3, 1)), ((2000, 2, 29), (2000, 3, 1))]:
        if before in observations and after in observations and observations[after] - observations[before] != 1:
            errors.append(f"adjacent observations {before}->{after} are not monotonic by one")
    return errors


# What the producer may honestly claim for each artifact, per the pack's own
# evidence role. The mutation matrix genuinely is finite sensitivity evidence
# (mutations are rerun through real verification in tests); the remaining
# artifacts are pinned bytes. Keys must cover every artifact id in
# evidence/pack.json — the drift test in test_real_migration_ymd2ord.py pins this.
EXPECTED_PRODUCER_CLASSES = {
    "requirements_artifact": "content_identity",
    "verified_contract": "content_identity",
    "fixture_documentation": "content_identity",
    "generated_weak_true_true_provenance": "content_identity",
    "mutation_control_matrix": "finite_observation",
    "agent_spec_quality_producer": "content_identity",
    "epoch_refinement_before_traceability": "content_identity",
    "agent_fixture_traceability": "content_identity",
    "agent_traceability_after_epoch_refinement": "content_identity",
    "epoch_ordinal_refinement_review": "content_identity",
    "spec_validation_before_epoch_refinement": "content_identity",
    "spec_validation_after_epoch_refinement": "content_identity",
    "spec_validation_after_epoch_refinement_reqlinked": "content_identity",
    "spec_refinement_candidates": "content_identity",
    "readiness_report": "content_identity",
}

# decision-packet edges (mumei-demo#546) are derived mechanically from open
# requirement rows — the same source of truth the pack integration uses — so
# every packet edge is expected to claim exactly content_identity, never
# stronger, and a row closing must drop both the edge and the expectation.
try:
    _reqs = json.loads((FIXTURE / "requirements.json").read_text(encoding="utf-8"))
    for _row in _reqs.get("requirements", []):
        if _row.get("status") in ("needs_review", "unformalized"):
            EXPECTED_PRODUCER_CLASSES[f"decision_packet_{_row['id']}"] = "content_identity"
except (OSError, json.JSONDecodeError, KeyError):
    pass  # unreadable requirements surface as their own validation errors downstream


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    payload = json.loads(REQUIREMENTS.read_text(encoding="utf-8"))
    errors = validate(payload)
    mm = MM.read_text(encoding="utf-8")
    if "requires: true" in mm or "ensures: true" in mm:
        errors.append("agent-drafted .mm must not use weak true/true contracts")
    if "ymd2ord_epoch_day" not in mm:
        errors.append("agent-drafted .mm is missing ymd2ord_epoch_day")
    weak = (FIXTURE / "generated_weak_true_true.mm").read_text(encoding="utf-8")
    if "requires: true" not in weak or "ensures: true" not in weak:
        errors.append("generated provenance artifact must retain the original weak true/true contract")
    metadata_errors, metadata_notes = crosscheck_producer_metadata(
        FIXTURE / "evidence" / "pack.json", EXPECTED_PRODUCER_CLASSES
    )
    errors.extend(metadata_errors)
    errors.extend(validate_emitted_taxonomy_version(FIXTURE / "evidence" / "pack.json"))
    result = {
        "schema": "mumei-demo.ymd2ord-golden-path-check/v0",
        "candidate": payload["candidate"],
        "status": "pass" if not errors else "fail",
        "errors": errors,
        "evidence_boundary": payload["evidence_boundary"],
        "metadata_notes": metadata_notes,
    }
    text = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
