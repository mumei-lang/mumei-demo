#!/usr/bin/env python3
"""Validate the payment/ledger migration golden-path fixture deterministically.

Deterministic: no network, no LLM, no sibling-checkout dependency. The host
observation rows are checked for internal consistency with Python arithmetic —
the same semantics the host fixture implements — which is a finite consistency
check, never host semantic-equivalence proof.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.producer_edge_metadata import crosscheck_producer_metadata, validate_emitted_taxonomy_version  # noqa: E402
from run_decision_rehearsal import accepted_without_formalization, is_open_row  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "scenarios" / "real_migration_payment_ledger"
REQUIREMENTS = FIXTURE / "requirements.json"
STATUSES = {"formalized", "unformalized", "rejected", "assumed", "needs_review"}
# L2 left this set via the 2026-12-04 human decision accept (mumei-demo#575),
# P7 via the 2026-12-05 accept (mumei-demo#583) and L6 via the 2026-12-05 accept
# (mumei-demo#584) — all retrieval-recorded external events, recorded
# business/domain decisions, never laundering; their decided states are pinned
# separately below
BUSINESS_NEEDS_REVIEW = set()
DECIDED_ROWS = {"P1": "formalized", "L2": "formalized", "P7": "formalized", "L6": "formalized",
                "P6": "rejected", "L3": "rejected", "L5": "unformalized"}
SCHEMA = "mumei-demo.payment-ledger-golden-path-check/v0"


def host_reference(function: str, inputs: dict):
    """Recompute the fixture arithmetic in pure Python (host semantics)."""
    if function == "split_cents":
        return inputs["amount_cents"] // inputs["recipient_count"]
    if function == "fee_cents":
        return inputs["amount_cents"] * inputs["basis_points"] // 10_000
    if function == "payout_summary":
        fee = inputs["amount_cents"] * inputs["fee_basis_points"] // 10_000
        distributable = inputs["amount_cents"] - fee
        share = distributable // inputs["recipient_count"]
        return {
            "fee_cents": fee,
            "share_cents": share,
            "remainder_cents": distributable - share * inputs["recipient_count"],
        }
    raise ValueError(f"unknown function {function}")


# What the producer may honestly claim per artifact. The mutation matrix is
# finite sensitivity evidence (rows are rerun through real verification in
# tests); everything else is pinned bytes. Keys must cover every artifact id
# in evidence/pack.json — the drift test pins this.
EXPECTED_PRODUCER_CLASSES = {
    "requirements_artifact": "content_identity",
    "verified_contract": "content_identity",
    "fixture_documentation": "content_identity",
    "template_split_cents_provenance": "content_identity",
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
        if is_open_row(_row):
            EXPECTED_PRODUCER_CLASSES[f"decision_packet_{_row['id']}"] = "content_identity"
except (OSError, json.JSONDecodeError, KeyError):
    pass  # unreadable requirements surface as their own validation errors downstream


def validate() -> tuple[dict, list[str]]:
    errors: list[str] = []
    payload = json.loads(REQUIREMENTS.read_text(encoding="utf-8"))
    if payload.get("schema") != "mumei-demo.requirement-traceability-slice/v0":
        errors.append("unexpected requirements schema")
    rows = payload.get("requirements", [])
    statuses = {row.get("id"): row.get("status") for row in rows}
    for row in rows:
        if row.get("status") not in STATUSES:
            errors.append(f"{row.get('id')}: invalid status {row.get('status')}")
        if not row.get("rationale"):
            errors.append(f"{row.get('id')}: missing rationale")
    # business-decision rows must stay visibly needs_review — laundering check
    for rid in BUSINESS_NEEDS_REVIEW:
        if statuses.get(rid) != "needs_review":
            errors.append(f"business-decision row {rid} laundered to {statuses.get(rid)!r} — must stay needs_review")
    # decided rows must stay at their decision-recorded status — reverting or
    # re-deciding a closed row is tampering, never a silent edit
    for rid, expected in DECIDED_ROWS.items():
        if statuses.get(rid) != expected:
            errors.append(f"decided row {rid} diverges from decision-recorded status {expected!r} (saw {statuses.get(rid)!r}) — tampering check")
    if not any(r.get("id") == "L5" and accepted_without_formalization(r) for r in rows):
        errors.append("L5: recorded accept without formalization is missing")
    for rid in ("X1", "X2", "X3", "X4"):
        if statuses.get(rid) != "rejected":
            errors.append(f"unsupported edge {rid} must stay rejected")
    if "not host semantic-equivalence proof" not in payload.get("evidence_boundary", ""):
        errors.append("evidence boundary must exclude host semantic-equivalence proof")
    for observation in payload.get("host_observations", []):
        spec = dict(observation["input"])
        function = spec.pop("function")
        actual = host_reference(function, spec)
        if actual != observation["output"]:
            errors.append(f"host observation {function}{spec}: recorded {observation['output']}, reference computed {actual}")
    # pack digest integrity
    pack = json.loads((FIXTURE / "evidence" / "pack.json").read_text(encoding="utf-8"))
    for artifact in pack.get("artifacts", []):
        path = ROOT / artifact["path"]
        if not path.is_file():
            errors.append(f"pack artifact missing: {artifact['id']}")
            continue
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != artifact["sha256"]:
            errors.append(f"pack artifact digest mismatch: {artifact['id']}")
    boundaries = set(pack.get("never_established", []))
    for required in ("host_semantic_equivalence", "business_domain_adequacy", "production_payment_behavior"):
        if required not in boundaries:
            errors.append(f"pack never_established boundary missing: {required}")
    # provenance-only template must not be adoption evidence
    template = next((a for a in pack.get("artifacts", []) if a.get("role") == "provenance_only"), None)
    if template is None:
        errors.append("provenance-only template artifact missing from pack")
    elif template.get("adoption_evidence") is not False:
        errors.append("provenance-only template incorrectly marked as adoption evidence")
    metadata_errors, _early_notes = crosscheck_producer_metadata(
        FIXTURE / "evidence" / "pack.json", EXPECTED_PRODUCER_CLASSES
    )
    errors.extend(metadata_errors)
    errors.extend(validate_emitted_taxonomy_version(FIXTURE / "evidence" / "pack.json"))
    report = {
        "schema": SCHEMA,
        "status": "pass" if not errors else "fail",
        "errors": errors,
        "checks": {
            "requirement_rows": len(rows),
            "business_rows_needs_review": sorted(BUSINESS_NEEDS_REVIEW),
            "host_observations": len(payload.get("host_observations", [])),
            "pack_artifacts": len(pack.get("artifacts", [])),
        },
        "evidence_boundary": (
            "Finite consistency checks over pinned fixture rows. Not host semantic-equivalence "
            "proof, not business-domain adequacy, not production payment correctness."
        ),
    }
    report["metadata_notes"] = _early_notes
    return report, errors


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", help="write the JSON report to this path")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    report, errors = validate()
    text = json.dumps(report, indent=2)
    if args.output:
        Path(args.output).write_text(text + "\n", encoding="utf-8")
    print(f"payment-ledger golden-path check: {report['status']}")
    for error in errors:
        print(f"  error: {error}", file=sys.stderr)
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
