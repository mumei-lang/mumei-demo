#!/usr/bin/env python3
"""Migration-recommendation gate artifact validator — strict schema, fail-closed.

The gate artifact (``mumei-demo.migration-recommendation-gate/v0``) is a
hand-written judgment artifact that pins consumer-verified iteration-2 round
verdicts verbatim and derives a recommendation tier for golden-path stage S4
(contract candidate generation). It is never auto-computed, never a runtime
filter, and never a correctness/adequacy/approval/semantic-equivalence claim.
Corrections supersede the whole artifact — fields are never edited in place.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

GATE_SCHEMA = "mumei-demo.migration-recommendation-gate/v0"
TIERS = {"T-alloc", "T-caution", "T-manual"}

GATE_KEYS = {
    "schema", "gate_instance_id", "tier", "decision_table_version",
    "evidence_rounds", "tier_rationale", "payment_vertical_scope",
    "boundary", "supersedes", "authored_at",
}
ROUND_KEYS = {
    "round_id", "round_manifest_reference", "round_manifest_sha256",
    "machinery_revision", "consumer_verified", "outcome_distribution",
    "pre_registration_issue",
}
OUTCOME_KEYS = {
    "rows_measured", "correct_behavior_retained", "regression",
    "false_acceptance_resolution", "not_established", "generation_refused",
}
HEX64 = re.compile(r"[0-9a-f]{64}")
HEX40 = re.compile(r"[0-9a-f]{40}")


def _exact_keys(obj: object, required: set, path: str, problems: list[str]) -> bool:
    if not isinstance(obj, dict):
        problems.append(f"{path}: must be an object")
        return False
    keys = set(obj)
    if keys != required:
        problems.append(f"{path}: exact keys required — missing={sorted(required - keys)} extra={sorted(keys - required)}")
        return False
    return True


def _bool(obj: dict, key: str, path: str, problems: list[str]) -> None:
    if not isinstance(obj.get(key), bool):
        problems.append(f"{path}.{key}: must be a boolean")


def _int_or_null(obj: dict, key: str, path: str, problems: list[str]) -> None:
    value = obj.get(key)
    if value is not None and (not isinstance(value, int) or isinstance(value, bool)):
        problems.append(f"{path}.{key}: must be an integer or null")


def validate_gate_instance(doc: object) -> list[str]:
    """Validate a gate instance. Returns problems — empty means exact-conformant."""
    problems: list[str] = []
    if not _exact_keys(doc, GATE_KEYS, "gate", problems):
        return problems
    assert isinstance(doc, dict)
    if doc["schema"] != GATE_SCHEMA:
        problems.append(f"gate.schema: must be exactly {GATE_SCHEMA}")
    if doc["tier"] not in TIERS:
        problems.append(f"gate.tier: must be one of {sorted(TIERS)}")
    for key in ("gate_instance_id", "decision_table_version", "tier_rationale", "payment_vertical_scope", "boundary", "authored_at"):
        if not isinstance(doc.get(key), str) or not doc[key].strip():
            problems.append(f"gate.{key}: must be a non-empty string")
    if doc["supersedes"] is not None and not isinstance(doc["supersedes"], str):
        problems.append("gate.supersedes: null or a superseded gate_instance_id string")
    rounds = doc.get("evidence_rounds")
    if not isinstance(rounds, list) or not rounds:
        problems.append("gate.evidence_rounds: must be a non-empty array")
        return problems
    latest_measured = None
    for index, rnd in enumerate(rounds):
        path = f"gate.evidence_rounds[{index}]"
        if not _exact_keys(rnd, ROUND_KEYS, path, problems):
            continue
        if not isinstance(rnd["round_id"], str) or not rnd["round_id"]:
            problems.append(f"{path}.round_id: must be a non-empty string")
        if not isinstance(rnd["round_manifest_reference"], str) or not rnd["round_manifest_reference"].startswith("artifact://"):
            problems.append(f"{path}.round_manifest_reference: must be an artifact:// reference")
        if not HEX64.fullmatch(rnd["round_manifest_sha256"] or ""):
            problems.append(f"{path}.round_manifest_sha256: must be a lowercase sha256 hex digest")
        if not HEX40.fullmatch(rnd["machinery_revision"] or ""):
            problems.append(f"{path}.machinery_revision: must be a full lowercase sha1 commit")
        if rnd["consumer_verified"] is not True:
            problems.append(f"{path}.consumer_verified: must be exactly true — unverified round evidence must never gate a recommendation")
        if not isinstance(rnd["pre_registration_issue"], str) or not rnd["pre_registration_issue"].startswith("https://"):
            problems.append(f"{path}.pre_registration_issue: must be an https issue URL")
        outcome = rnd["outcome_distribution"]
        if _exact_keys(outcome, OUTCOME_KEYS, f"{path}.outcome_distribution", problems):
            for okey in sorted(OUTCOME_KEYS):
                _int_or_null(outcome, okey, f"{path}.outcome_distribution", problems)
            if isinstance(outcome.get("rows_measured"), int) and outcome["rows_measured"] >= 0:
                latest_measured = outcome
    # tier coherence: mechanical consistency between the pinned latest-round
    # evidence and the declared tier — the judgment is human, but incoherent
    # combinations are schema-level contradictions and must fail closed.
    if latest_measured is not None and not problems:
        regression = latest_measured.get("regression") or 0
        resolution = latest_measured.get("false_acceptance_resolution") or 0
        if doc["tier"] == "T-alloc" and regression > 0:
            problems.append("gate.tier T-alloc incoherent: latest round carries regression rows — T-alloc requires zero regression")
        if doc["tier"] == "T-alloc" and resolution < 1:
            problems.append("gate.tier T-alloc incoherent: resolution path never measured in latest round")
    return problems


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: validate_migration_recommendation_gate.py <gate-instance.json>", file=sys.stderr)
        return 2
    try:
        doc = json.loads(Path(sys.argv[1]).read_bytes())
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        print(f"inconformant: artifact unreadable or malformed JSON: {exc}")
        return 1
    problems = validate_gate_instance(doc)
    if problems:
        print("inconformant:")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    print("conformant: migration-recommendation-gate/v0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
