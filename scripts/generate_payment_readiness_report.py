#!/usr/bin/env python3
"""Generate the payment-ledger readiness report (mumei-demo#539).

Deterministic producer-side packaging of the lane's existing evidence into a
single machine-readable readiness report. No LLM execution, no approval
fabrication, no semantic-equivalence claims.

Honesty invariants:

- every consumed artifact is digest-bound; missing/stale/unresolvable inputs
  fail closed as not_ready/not_established, never silently pass
- ``ready_for_human_review`` means reviewer-ready packaging ONLY: required
  evidence inputs resolve and every unresolved item is explicitly classified.
  It is never approval, correctness, production adequacy, or business adequacy
- open business decisions (rounding policy, remainder ownership, overdraft
  legality, fee treatment) stay visible as open — never converted into
  approval or adequacy evidence, never hidden to look cleaner
- finite host observations are finite observations — never semantic equivalence
- absent evidence classes are reported as not_established, never as coverage
- created_at is the content-creation date of this deterministic derivation,
  pinned so byte-reproducible regeneration is possible
- --check mode verifies the committed artifact reproduces exactly; writes nothing
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from run_decision_rehearsal import accepted_without_formalization

ROOT = Path(__file__).resolve().parents[1]
LANE = ROOT / "scenarios" / "real_migration_payment_ledger"
OUTPUT = LANE / "readiness_report.json"

CREATED_AT = "2026-12-03"
SCHEMA = "mumei-demo.payment-readiness/v0"

INPUTS = {
    "requirements": "scenarios/real_migration_payment_ledger/requirements.json",
    "validation_reqlinked": "scenarios/real_migration_payment_ledger/spec_validation_current_reqlinked.json",
    "refinement_candidates": "scenarios/real_migration_payment_ledger/spec_refinement_candidates.json",
    "mutation_controls": "scenarios/real_migration_payment_ledger/mutation_controls.json",
    "traceability": "scenarios/real_migration_payment_ledger/agent_traceability.json",
}

BOUNDARY = (
    "readiness packaging only — ready_for_human_review means required evidence inputs resolve and every "
    "unresolved item is explicitly classified; it is never approval, correctness, production adequacy, "
    "business adequacy, or semantic equivalence. Open business decisions remain open and reviewer-visible. "
    "Finite host observations are bounded evidence, never host semantic equivalence."
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()



def _pin_is_wellformed(pin) -> bool:
    return isinstance(pin, str) and len(pin) == 64 and all(c in "0123456789abcdef" for c in pin)


def _structural_crosscheck(requirements_doc: dict, traceability_doc: dict) -> list[str]:
    """Fail-closed structural agreement between requirements.json rows and the
    traceability mirror rows: every non-rejected requirement must appear with
    matching status and text; no traceability row may reference an unknown
    requirement. Rejected (out-of-scope) rows are legitimately absent from
    traceability — there is nothing to link."""
    problems: list[str] = []
    reqs = requirements_doc.get("requirements") or []
    trace_reqs = traceability_doc.get("requirements") or []
    req_by_id = {r.get("id"): r for r in reqs}
    trace_ids: list[str] = []
    for tr in trace_reqs:
        tid = tr.get("requirement_id") or ""
        trace_ids.append(tid)
        rid = tid.removeprefix("REQ-")
        source = req_by_id.get(rid)
        if source is None:
            problems.append(f"traceability row {tid} references no requirement in requirements.json — structural mismatch")
            continue
        if source.get("status") == "rejected":
            problems.append(f"traceability row {tid} mirrors a rejected requirement — unexpected structural presence")
        if tr.get("status") != source.get("status"):
            problems.append(f"traceability row {tid} status {tr.get('status')!r} != requirements.json {source.get('status')!r}")
        if (tr.get("extracted_text") or "").strip() != (source.get("requirement") or "").strip():
            problems.append(f"traceability row {tid} extracted_text diverges from requirements.json requirement text")
    mirrored = {t.removeprefix("REQ-") for t in trace_ids}
    for r in reqs:
        if r.get("status") == "rejected":
            continue
        if r.get("id") not in mirrored:
            problems.append(f"non-rejected requirement {r.get('id')} has no traceability mirror row — structural gap")
    return problems

def build_report() -> tuple[dict, list[str]]:
    """Build the readiness report. Returns (report, input_problems)."""
    problems: list[str] = []
    loaded: dict[str, dict] = {}
    input_refs: dict[str, dict] = {}
    for key, rel in INPUTS.items():
        path = ROOT / rel
        if not path.is_file():
            problems.append(f"required input missing: {rel} — readiness fails closed, nothing fabricated")
            input_refs[key] = {"path": rel, "sha256": None, "resolved": False}
            continue
        try:
            loaded[key] = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            problems.append(f"required input {rel} is not parseable: {exc} — fail closed")
            input_refs[key] = {"path": rel, "sha256": None, "resolved": False}
            continue
        input_refs[key] = {"path": rel, "sha256": _sha256(path), "resolved": True}

    if problems:
        return {
            "schema": SCHEMA,
            "created_at": CREATED_AT,
            "lane": "real_migration_payment_ledger",
            "readiness": "not_established",
            "inputs": input_refs,
            "input_problems": problems,
            "boundary": BOUNDARY,
        }, problems

    requirements_doc = loaded["requirements"]
    validation = loaded["validation_reqlinked"]
    candidates_doc = loaded["refinement_candidates"]
    mutation = loaded["mutation_controls"]

    # --- chain-consistency staleness: the consumed artifacts must form a
    # consistent digest chain, or the report packages stale evidence
    chain_problems: list[str] = []

    cand_input = (candidates_doc.get("inputs") or {}).get("validation") or {}
    cand_pin = cand_input.get("sha256")
    if not _pin_is_wellformed(cand_pin):
        chain_problems.append(
            "refinement candidates carry no well-formed sha256 pin for their validation input — "
            "chain integrity cannot be established, fail closed"
        )
    elif cand_pin != input_refs["validation_reqlinked"]["sha256"]:
        chain_problems.append(
            "refinement candidates were derived from a DIFFERENT validation artifact than the one packaged — "
            "stale evidence chain, fail closed"
        )
    prov_inputs = (validation.get("validation_provenance") or {}).get("inputs") or {}
    trace_pin = (prov_inputs.get("traceability") or {}).get("sha256")
    if not _pin_is_wellformed(trace_pin):
        chain_problems.append(
            "reqlinked validation carries no well-formed sha256 pin for its traceability input — "
            "chain integrity cannot be established, fail closed"
        )
    elif trace_pin != input_refs["traceability"]["sha256"]:
        chain_problems.append(
            "reqlinked validation pins a different traceability digest than the packaged traceability — stale chain"
        )
    # --- root link: traceability must digest-pin the requirements.json it
    # mirrors, and structurally agree with it — otherwise editing
    # requirements.json would leave stale traceability undetected
    traceability_doc = loaded["traceability"]
    trace_prov = traceability_doc.get("provenance") or {}
    req_pin = trace_prov.get("requirements_sha256")
    if not _pin_is_wellformed(req_pin):
        chain_problems.append(
            "traceability carries no well-formed requirements_sha256 pin — the requirements→traceability "
            "root link cannot be established, fail closed"
        )
    elif req_pin != input_refs["requirements"]["sha256"]:
        chain_problems.append(
            "traceability pins a DIFFERENT requirements digest than the packaged requirements — stale root link, fail closed"
        )
    structural_problems = _structural_crosscheck(requirements_doc, traceability_doc)
    chain_problems.extend(structural_problems)

    if chain_problems:
        return {
            "schema": SCHEMA,
            "created_at": CREATED_AT,
            "lane": "real_migration_payment_ledger",
            "readiness": "not_ready",
            "inputs": input_refs,
            "input_problems": chain_problems,
            "boundary": BOUNDARY,
        }, chain_problems

    # --- requirement classification: every atomic requirement, digest-bound provenance
    lane_requirements = []
    unclassified = []
    open_business_decisions = []
    unformalized_limitations = []
    for req in requirements_doc.get("requirements") or []:
        status = req.get("status")
        entry = {
            "requirement_id": req.get("id"),
            "classification": status,
            "requirement": req.get("requirement"),
            "approval_state": "unreviewed",
            "provenance": "producer-declared requirements.json — mirrored, never consumer-established",
        }
        lane_requirements.append(entry)
        if status not in {"formalized", "unformalized", "rejected", "needs_review"}:
            unclassified.append(req.get("id"))
        if status == "needs_review":
            open_business_decisions.append({
                "requirement_id": req.get("id"),
                "classification": status,
                "requirement": req.get("requirement"),
                "decision": req.get("decision"),
                "business_decision": req.get("business_decision"),
                "rationale": req.get("rationale"),
                "note": "OPEN business decision — reviewer-visible, never approval or adequacy evidence",
            })
        if status == "unformalized":
            unformalized_limitations.append({
                "requirement_id": req.get("id"),
                "classification": status,
                "requirement": req.get("requirement"),
                "decision": req.get("decision"),
                "business_decision": req.get("business_decision"),
                "rationale": req.get("rationale"),
                "note": (
                    "human accept recorded; no formalization or clause-level evidence — never approval or adequacy evidence"
                    if accepted_without_formalization(req) else
                    "unformalized modeling limitation — bounded-domain restriction, not a business decision; never approval or adequacy evidence"
                ),
            })

    # --- evidence separation
    atoms = validation.get("atoms") or []
    atom_statuses = {}
    for atom in atoms:
        atom_statuses[atom.get("status", "?")] = atom_statuses.get(atom.get("status", "?"), 0) + 1
    req_rollups: dict[str, int] = {}
    for r in validation.get("requirements") or []:
        roll = r.get("validation_rollup", "?")
        req_rollups[roll] = req_rollups.get(roll, 0) + 1

    observations = requirements_doc.get("host_observations")
    finite_observation = {
        "status": "present" if observations else "not_established",
        "note": (
            "finite host observations are bounded input-output evidence over enumerated cases — "
            "never host semantic equivalence, which remains unestablished"
        ),
    }

    mutations = mutation.get("mutations") or []
    sensitivity: dict[str, int] = {}
    accepted_controls: list[str] = []
    inconsistent_controls: list[str] = []
    for row in mutations:
        sens = row.get("sensitivity") or "unclassified"
        sensitivity[sens] = sensitivity.get(sens, 0) + 1
        consistent_accepted = row.get("expected") == "accepted" and sens == "insensitive"
        consistent_rejected = row.get("expected") == "rejected" and sens == "rejecting"
        if consistent_accepted:
            accepted_controls.append(row.get("id"))
        if not (consistent_accepted or consistent_rejected):
            inconsistent_controls.append(row.get("id"))
    mutation_evidence = {
        "status": "present" if mutations else "not_established",
        "total_controls": len(mutations),
        "rejecting_controls": sensitivity.get("rejecting", 0),
        "insensitive_controls": sensitivity.get("insensitive", 0),
        "unclassified_controls": sensitivity.get("unclassified", 0),
        "accepted_control_ids": accepted_controls,
        "inconsistent_control_ids": inconsistent_controls,
        "inconsistent_control_note": (
            "no inconsistent rows" if not inconsistent_controls else
            f"rows with expected/sensitivity mismatch ({', '.join(inconsistent_controls)}) — surfacing as inconsistent, never silently reclassified"
        ),
        "accepted_control_caution": (
            f"{len(accepted_controls)} control(s) ({', '.join(accepted_controls) or 'none'}) are INSENSITIVE — "
            "mutations the contract does not reject; an accepted control is a recorded observation about "
            "contract separation power, never correctness evidence, and reviewer attention is required"
        ),
        "note": "mutation controls are weak/strong contract separation evidence over the fixture — not proof of correctness",
    }

    candidates = candidates_doc.get("candidates") or []
    refinement_evidence = {
        "status": "present" if isinstance(candidates, list) else "not_established",
        "candidate_count": len(candidates),
        "note": "empty candidate list is explicit absence of evidence-backed signals, not proof no issues exist; candidates are unreviewed review prompts",
    }

    # --- traceability coverage: make linked-clause coverage reviewer-visible
    trace_rows = traceability_doc.get("requirements") or []
    coverage_per_requirement = []
    coverage_by_status: dict[str, dict] = {}
    unlinked_open_or_unformalized: list[str] = []
    for tr in trace_rows:
        clauses = tr.get("linked_clauses") or []
        entry = {
            "requirement_id": tr.get("requirement_id"),
            "status": tr.get("status"),
            "linked_clause_count": len(clauses),
            "linked_clause_refs": [
                {"atom": c.get("atom"), "clause_type": c.get("clause_type")} for c in clauses
            ],
            "approval_state": (tr.get("approval") or {}).get("state"),
        }
        coverage_per_requirement.append(entry)
        bucket = coverage_by_status.setdefault(tr.get("status") or "unknown", {"count": 0, "linked": 0, "unlinked": 0})
        bucket["count"] += 1
        if clauses:
            bucket["linked"] += 1
        else:
            bucket["unlinked"] += 1
            if tr.get("status") in {"needs_review", "unformalized"}:
                unlinked_open_or_unformalized.append(tr.get("requirement_id"))
    traceability_coverage = {
        "per_requirement": coverage_per_requirement,
        "coverage_by_status": coverage_by_status,
        "unlinked_open_or_unformalized": unlinked_open_or_unformalized,
        "unlinked_open_or_unformalized_count": len(unlinked_open_or_unformalized),
        "note": (
            "linked-clause coverage is a structural fact about the curated traceability mirror — "
            "zero linked clauses on an open or unformalized row means there is no clause-level evidence "
            "for that requirement; this is never approval, correctness, or adequacy evidence"
        ),
    }

    separation = {
        "verified": {
            "valid_atoms": atom_statuses.get("valid", 0),
            "valid_requirement_rollups": req_rollups.get("valid", 0),
            "note": "internally validated arithmetic/specification evidence — internal consistency, never correctness",
        },
        "refuted": {
            "invalid_atoms": atom_statuses.get("invalid", 0),
            "note": "no refuted evidence present" if not atom_statuses.get("invalid") else "refuted evidence present — inspect",
        },
        "unverifiable_not_established": {
            "unknown_atoms": atom_statuses.get("unknown", 0) + atom_statuses.get("not_checkable", 0),
            "not_established_requirement_rollups": req_rollups.get("not_established", 0),
            "warning_atoms": atom_statuses.get("warning", 0),
        },
        "assumed_finite_observation": finite_observation,
        "spec_refinement_open_decisions": {
            "open_decision_count": len(open_business_decisions),
            "unformalized_modeling_limitation_count": len(unformalized_limitations),
            "refinement_candidates": refinement_evidence,
        },
    }

    # --- readiness derivation: every unresolved item explicitly classified,
    # all inputs resolved, and no unclassified requirement
    ready = not unclassified
    readiness = "ready_for_human_review" if ready else "not_ready"
    readiness_note = (
        "all required evidence inputs resolve digest-exact and every atomic requirement carries an explicit "
        "classification — the bundle is complete enough for a human reviewer to inspect the open decisions "
        "and trust boundaries. This is reviewer-ready packaging only, never approval."
        if ready else
        f"unclassified requirements present: {unclassified} — the bundle is not reviewer-ready"
    )

    report = {
        "schema": SCHEMA,
        "created_at": CREATED_AT,
        "lane": "real_migration_payment_ledger",
        "readiness": readiness,
        "readiness_note": readiness_note,
        "inputs": input_refs,
        "requirements": lane_requirements,
        "open_business_decisions": open_business_decisions,
        "unformalized_modeling_limitations": unformalized_limitations,
        "evidence_separation": separation,
        "mutation_evidence": mutation_evidence,
        "traceability_coverage": traceability_coverage,
        "semantic_equivalence": "not_established — finite observations never upgrade to semantic equivalence",
        "approval": "none — no human review recorded; every approval_state is unreviewed mirrored metadata",
        "boundary": BOUNDARY,
    }
    return report, []


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify the committed artifact reproduces exactly; write nothing")
    return parser


def main() -> int:
    args = build_parser().parse_args()

    report, problems = build_report()
    canonical = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.check:
        if not OUTPUT.exists():
            print("readiness check: FAIL — readiness_report.json missing, run the generator")
            return 1
        if OUTPUT.read_text(encoding="utf-8") != canonical:
            print("readiness check: FAIL — readiness_report.json is stale, regenerate")
            return 1
        print("readiness check: clean")
        return 0
    OUTPUT.write_text(canonical, encoding="utf-8")
    print(f"readiness report written: {report['readiness']} ({len(report.get('requirements') or [])} requirements, "
          f"{len(report.get('open_business_decisions') or [])} open decisions visible)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
