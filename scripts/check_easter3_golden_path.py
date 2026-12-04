#!/usr/bin/env python3
"""Validate the easter3 real-migration golden-path fixture."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "scenarios" / "real_migration_easter3"
REQUIREMENTS = FIXTURE / "requirements.json"
MM = FIXTURE / "mumei" / "easter3.mm"
STATUSES = {"formalized", "unformalized", "rejected", "assumed", "needs_review"}


def host_reference(year: int) -> int:
    """Host-semantics reference: Python floored division/modulo."""
    g = year % 19
    c = year // 100
    h = (c - c // 4 - (8 * c + 13) // 25 + 19 * g + 15) % 30
    i = h - (h // 28) * (1 - (h // 28) * (29 // (h + 1)) * ((21 - g) // 11))
    j = (year + year // 4 + i + 2 - c + c // 4) % 7
    p = i - j
    d = 1 + (p + 27 + (p + 6) // 40) % 31
    m = 3 + (p + 26) // 30
    return m * 100 + d


def tdiv(a: int, b: int) -> int:
    """Truncated integer division, matching mumei semantics."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


def tmod(a: int, b: int) -> int:
    return a - tdiv(a, b) * b


def contract_simulation(year: int) -> int:
    """Contract-semantics simulation: truncated division/modulo throughout."""
    g = tmod(year, 19)
    c = tdiv(year, 100)
    h = tmod(c - tdiv(c, 4) - tdiv(8 * c + 13, 25) + 19 * g + 15, 30)
    i = h - tdiv(h, 28) * (1 - tdiv(h, 28) * tdiv(29, h + 1) * tdiv(21 - g, 11))
    j = tmod(year + tdiv(year, 4) + i + 2 - c + tdiv(c, 4), 7)
    p = i - j
    d = 1 + tmod(p + 27 + tdiv(p + 6, 40), 31)
    m = 3 + tdiv(p + 26, 30)
    return m * 100 + d


def exhaustive_domain_concordance() -> list[int]:
    """Compare truncated-semantics simulation with floored host reference for every
    year in the contract domain. Divergence would mean the floored/truncated
    equivalence assumption is wrong somewhere in-domain."""
    return [y for y in range(1583, 4100) if contract_simulation(y) != host_reference(y)]


def validate(payload: dict) -> list[str]:
    errors: list[str] = []
    if payload.get("schema") != "mumei-demo.requirement-traceability-slice/v0":
        errors.append("unexpected schema")
    rows = payload.get("requirements", [])
    if [row.get("id") for row in rows] != [f"R{i}" for i in range(1, 13)]:
        errors.append("R1-R12 must be present exactly once and in order")
    for row in rows:
        if row.get("status") not in STATUSES:
            errors.append(f"{row.get('id')}: invalid status {row.get('status')}")
        if not row.get("rationale"):
            errors.append(f"{row.get('id')}: missing rationale")
    for observation in payload.get("host_observations", []):
        (year,) = observation["input"]
        actual = host_reference(year)
        if actual != observation["output"]:
            errors.append(f"host observation {observation['input']}: expected {observation['output']}, reference computed {actual}")
    if "not host semantic-equivalence proof" not in payload.get("evidence_boundary", ""):
        errors.append("evidence boundary must exclude host semantic-equivalence proof")
    decisions = payload.get("domain_decisions", [])
    if [decision.get("requirement_id") for decision in decisions] != ["R2", "R3", "R7"]:
        errors.append("domain decisions must cover R2, R3, and R7 exactly once and in order")
    for decision in decisions:
        if decision.get("contract_treatment") != "caller_assumption":
            errors.append(f"{decision.get('requirement_id')}: contract treatment must be explicit caller_assumption")
        if decision.get("refinement") != "deliberate_refinement":
            errors.append(f"{decision.get('requirement_id')}: refinement must be explicit deliberate_refinement")
    required_boundaries = {
        "march22_extreme",
        "april25_extreme",
        "century_transition",
        "leap_year",
        "non_leap_year",
        "domain_lower_edge",
        "domain_upper_edge",
    }
    boundary_rows = payload.get("boundary_checks", [])
    if {row.get("category") for row in boundary_rows} != required_boundaries:
        errors.append("boundary checks must cover both extremes, century transitions, leap/non-leap, and both domain edges")
    observations = {tuple(row["input"]): row["output"] for row in payload.get("host_observations", [])}
    for row in boundary_rows:
        for key in row.get("observations", []):
            if tuple(key) not in observations:
                errors.append(f"boundary check {row.get('category')} references missing host observation {key}")
    extreme_rows = {row["category"]: row for row in boundary_rows}
    for key in extreme_rows["march22_extreme"]["observations"]:
        if observations[tuple(key)] != 322:
            errors.append("march22 extreme observation must be the packed value 322")
    for key in extreme_rows["april25_extreme"]["observations"]:
        if observations[tuple(key)] != 425:
            errors.append("april25 extreme observation must be the packed value 425")
    out_of_domain = payload.get("out_of_domain_classification", {})
    for key in ("pre_1583", "post_4099", "negative_years"):
        if key not in out_of_domain:
            errors.append(f"out-of-domain input class {key} must be explicitly classified")
    divergence = exhaustive_domain_concordance()
    if divergence:
        errors.append(f"truncated/floored concordance diverges in-domain at years {divergence[:5]}")
    return errors



# Producer classification strength ordering for cross-checking producer metadata.
# Higher index means stronger evidence claim. unsupported/not_established are
# terminal absence classes, not strengths.
STRENGTH_ORDER = [
    "assumed_correspondence",
    "producer_declared",
    "content_identity",
    "finite_observation",
    "translation_validation",
    "semantic_equality",
]

KNOWN_CLASSES = set(STRENGTH_ORDER) | {"unsupported", "not_established"}

# What the producer may honestly claim for each artifact, per the pack's own
# evidence role. The mutation matrix genuinely is finite sensitivity evidence
# (mutations are rerun through real verification in tests); the remaining
# artifacts are pinned bytes.
EXPECTED_PRODUCER_CLASSES = {
    "requirements_artifact": "content_identity",
    "verified_contract": "content_identity",
    "fixture_documentation": "content_identity",
    "mutation_control_matrix": "finite_observation",
    "curated_traceability": "content_identity",
    "spec_validation_current": "content_identity",
    "spec_validation_current_reqlinked": "content_identity",
    "spec_refinement_candidates": "content_identity",
    "readiness_report": "content_identity",
}

# decision-packet edges (mumei-demo#546) are derived mechanically from open
# requirement rows — the same source of truth the pack integration uses — so
# the exact-coverage test stays honest: every packet edge is expected to claim
# exactly content_identity, never stronger, and a row closing must drop both
# the edge and the expectation.
try:
    _reqs = json.loads((FIXTURE / "requirements.json").read_text(encoding="utf-8"))
    for _row in _reqs.get("requirements", []):
        if _row.get("status") in ("needs_review", "unformalized"):
            EXPECTED_PRODUCER_CLASSES[f"decision_packet_{_row['id']}"] = "content_identity"
except (OSError, json.JSONDecodeError, KeyError):
    pass  # unreadable requirements surface as their own validation errors downstream


def crosscheck_producer_metadata(pack_path):
    """Cross-check producer_classification claims against prototype expectations.

    Producer metadata is producer_declared input only: it can never upgrade or
    replace consumer-pinned edge classifications. Verdicts follow the mismatch
    matrix in docs/analysis/2026-12-03-producer-edge-classification-metadata.md.
    """
    errors = []
    notes = []
    try:
        pack = json.loads(pack_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, FileNotFoundError) as exc:
        return [f"pack unreadable for metadata cross-check: {exc}"], notes
    for artifact in pack.get("artifacts", []):
        artifact_id = artifact.get("id")
        expected = EXPECTED_PRODUCER_CLASSES.get(artifact_id)
        if expected is None and isinstance(artifact_id, str) and artifact_id.startswith("decision_packet_"):
            # packet edges pin bytes like every other content edge — the honest
            # producer claim is content_identity, never stronger; their
            # review-preparation role lives in evidence_role, not in the
            # classification strength claim
            expected = "content_identity"
        claim = artifact.get("producer_classification")
        if claim is None:
            notes.append(f"{artifact_id}: no producer_classification — metadata optional, absence is not_established")
            continue
        if claim not in KNOWN_CLASSES:
            errors.append(f"{artifact_id}: producer_classification '{claim}' is outside the pinned vocabulary — unsupported, failing closed")
            continue
        if claim in ("unsupported", "not_established"):
            errors.append(f"{artifact_id}: terminal absence class '{claim}' is not a meaningful producer claim for a committed artifact")
            continue
        if expected is None:
            notes.append(f"{artifact_id}: no expectation defined — claim recorded but not cross-checked")
            continue
        if claim == expected:
            continue
        if STRENGTH_ORDER.index(claim) < STRENGTH_ORDER.index(expected):
            notes.append(f"{artifact_id}: producer claims weaker class '{claim}' than expected '{expected}' — agree_conservative")
        else:
            errors.append(f"{artifact_id}: producer_overclaim — claims '{claim}', stronger than honest expectation '{expected}'")
    return errors, notes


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
    if "easter3_month_day" not in mm:
        errors.append("agent-drafted .mm is missing easter3_month_day")
    pack_path = FIXTURE / "evidence" / "pack.json"
    metadata_errors, metadata_notes = crosscheck_producer_metadata(pack_path)
    errors.extend(metadata_errors)
    result = {
        "schema": "mumei-demo.easter3-golden-path-check/v0",
        "candidate": payload["candidate"],
        "status": "pass" if not errors else "fail",
        "errors": errors,
        "metadata_notes": metadata_notes,
        "evidence_boundary": payload["evidence_boundary"],
    }
    text = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
