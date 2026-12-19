#!/usr/bin/env python3
"""Generate migration readiness reports for the easter3/ymd2ord lanes (mumei-demo#548).

Deterministic producer-side packaging of each lane's existing evidence into a
single machine-readable readiness report. No LLM execution, no approval
fabrication, no semantic-equivalence claims.

Relationship to the payment-ledger generator: the payment lane's schema and
byte output are digest-pinned consumer-side (mumei-audit-consumer-pilot) and
must never churn, so this is a deliberately separate script with a
lane-generic schema — the semantics are re-derived against these lanes'
evidence, not blindly copied. Differences that matter:

- these lanes carry `assumed` requirement rows (finite-observation-backed
  modeling assumptions) — an explicit classification the payment vocabulary
  did not need
- input artifact names differ per lane (e.g. ymd2ord validates through the
  post-epoch-refinement reqlinked artifact)
- the boundary text is lane-generic

Honesty invariants:

- every consumed artifact is digest-bound; missing/stale/unresolvable inputs
  fail closed as not_ready/not_established, never silently pass
- ``ready_for_human_review`` means reviewer-ready packaging ONLY: required
  evidence inputs resolve and every unresolved item is explicitly classified.
  It is never approval, correctness, production adequacy, or business adequacy
- open business decisions stay visible as open — never converted into
  approval or adequacy evidence, never hidden to look cleaner
- finite host observations are finite observations — never semantic equivalence
- absent evidence classes are reported as not_established, never as coverage
- mutation controls are separation-power observations only; insensitive
  (accepted) controls surface as cautions, never correctness evidence
- created_at is the content-creation date of this deterministic derivation,
  pinned so byte-reproducible regeneration is possible
- --check mode verifies the committed artifacts reproduce exactly; writes nothing

Structural shape floor (fail-closed, never a traceback): every input must be a
top-level object; every expected list must be a list; every row must be an
object; requirements must be non-empty with unique string ids, a status and
requirement text per row; validation atoms and rollups, traceability mirror
rows and mutation rows must be lists of objects; the refinement-candidates
artifact must carry a candidates list — an absent or malformed key is never
"present with zero", only an explicit empty list is honest absence. Input artifact schemas are pinned exactly
(mutation-control schemas per lane) — a stale or migrated schema is never the
evidence being packaged. Approval-state surfaces anywhere in any input
(``approval_state`` keys, ``approval.state`` objects) must be exactly
``unreviewed`` when present — absence is honest because it claims nothing, but
a present approval-shaped state contradicts the top-level approval boundary no
matter which artifact carries it, mirrored or not. Valid-JSON malformed shapes
degrade readiness to not_established with explicit problems.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from check_ymd2ord_r10_formalization_application import APPLICATION_SCHEMA as R10_APPLICATION_SCHEMA
from run_decision_rehearsal import is_open_row, recorded_accept_decision

ROOT = Path(__file__).resolve().parents[1]

CREATED_AT = "2026-12-04"
SCHEMA = "mumei-demo.migration-readiness/v0"

# per-lane input layout — the evidence chain differs per lane and the config
# makes that explicit rather than pretending uniformity
LANES = {
    "real_migration_easter3": {
        "validation_reqlinked": "spec_validation_current_reqlinked.json",
    },
    "real_migration_ymd2ord": {
        "validation_reqlinked": "spec_validation_after_epoch_refinement_reqlinked.json",
    },
}

VALID_CLASSIFICATIONS = {"formalized", "needs_review", "unformalized", "rejected", "assumed"}

# input artifact schema pins — readiness packages "evidence of this artifact
# kind", so a stale or migrated schema is never the evidence being packaged.
# mutation-control schemas are lane-specific by design and pinned per lane.
INPUT_SCHEMAS = {
    "requirements": "mumei-demo.requirement-traceability-slice/v0",
    "validation_reqlinked": "mumei-agent.spec-validation/v1",
    "refinement_candidates": "mumei-agent.spec-refinement-candidates/v1",
    "traceability": "mumei-agent.requirement-traceability/v1",
}
MUTATION_SCHEMAS = {
    "real_migration_easter3": "mumei-demo.easter3-mutation-controls/v0",
    "real_migration_ymd2ord": "mumei-demo.ymd2ord-mutation-controls/v0",
}


# approval/decision-shaped key tokens for the normalized recursive scan —
# substring-in-segment matching, same discipline as the packet scanner:
# approvalState, humanApproval, approved_by, finaldecision all launder through
# exact-key matching but never through this scan
APPROVAL_SHAPED_KEY_TOKENS = (
    "approval", "approved", "accepted", "rejected", "decided", "adopted",
    "decision", "outcome", "verdict", "resolution", "signoff", "endorsed",
)
# canonical keys that legitimately carry a token segment: approval/approval_state
# are the validated surfaces themselves; domain_decisions is requirements
# metadata describing the decision DOMAIN (contract treatment, host evidence) —
# it encodes no approval state, so it is allowlisted by exact key identity. A
# requirements-row `decision` key is allowed only when it exactly matches the
# recorded human-accept marker; that marker is explicitly a business/domain
# decision record, and a later disclosed formalization application may change
# row status without rewriting the historical marker.
SCAN_ALLOWLIST = {"approval", "approval_state", "domain_decisions"}


def key_segments(key: str) -> list[str]:
    import re as _re
    snake = _re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", key).lower()
    return [s for s in _re.split(r"[^a-z0-9]+", snake) if s]


def scan_approval_states(node: object, path: str, label: str, problems: list[str]) -> None:
    """Approval-state surfaces anywhere in any input, normalized recursive scan:

    (a) canonical approval_state keys and approval.state objects must be exactly
    'unreviewed' when present — absence is honest because it claims nothing;
    (b) any OTHER key whose normalized segments contain an approval-shaped
    token (approvalState, humanApproval, approved, approved_by, nested variants)
    fails closed on presence alone — no externally inspectable human review
    event exists, so approval-shaped content never enters the readiness package;
    (c) a malformed approval surface (approval key whose value is not an object
    carrying a state string) fails closed — shape confusion is not an escape hatch.
    """
    if isinstance(node, dict):
        for key, value in node.items():
            if not isinstance(key, str):
                scan_approval_states(value, path, label, problems)
                continue
            where = f"{path}.{key}" if path else key
            canonical = key in SCAN_ALLOWLIST or (
                key == "decision" and label == "input requirements"
                and re.fullmatch(r"requirements\[\d+\]", path) is not None
                and recorded_accept_decision(node)
            )
            if key == "approval_state":
                if value != "unreviewed":
                    problems.append(f"{label}: approval_state at {where} is {value!r} — present approval states must be exactly 'unreviewed'; absence-only or unreviewed, never approval-shaped")
            elif key == "approval":
                if not isinstance(value, dict) or not isinstance(value.get("state"), str):
                    problems.append(f"{label}: approval surface at {where} is malformed — a non-object or stateless approval key never launders approval content")
                elif value.get("state") != "unreviewed":
                    problems.append(f"{label}: approval.state at {where} is {value.get('state')!r} — present approval states must be exactly 'unreviewed'")
            elif not canonical:
                segments = key_segments(key)
                if any(token in seg for seg in segments for token in APPROVAL_SHAPED_KEY_TOKENS):
                    problems.append(f"{label}: approval/decision-shaped key {key!r} at {where} — nesting, casing, or affixes never launder an approval surface into readiness packaging")
            scan_approval_states(value, where, label, problems)
    elif isinstance(node, list):
        for index, item in enumerate(node):
            scan_approval_states(item, f"{path}[{index}]", label, problems)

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


def _valid_historical_traceability_binding(application_doc: dict, trace_pin: str, validation_ref: dict, live_sha256: str) -> bool:
    """Strict consumer interpretation for ymd2ord's historical validation input.

    The historical validation artifacts are immutable. Their traceability ``path``
    is only the logical input name; the digest is valid only when the R10
    application evidence explicitly binds it to the disclosed byte-state artifact.
    Without that machine-readable binding, a consumer must treat the reference as
    ambiguous rather than silently choosing path-only or live-byte semantics.
    """
    chain = application_doc.get("validation_chain") if isinstance(application_doc, dict) else None
    binding = (chain or {}).get("historical_traceability_input_binding") if isinstance(chain, dict) else None
    if not isinstance(binding, dict):
        return False
    logical_path = "scenarios/real_migration_ymd2ord/agent_traceability.json"
    byte_state_path = "proofs/human-decision-application/ymd2ord-r7-formalization/traceability.after.json"
    continuity = binding.get("chain_continuity")
    note = str(binding.get("note", ""))
    affected = binding.get("affected_validation_artifacts")
    matching_artifact = False
    if isinstance(affected, list):
        for entry in affected:
            if not isinstance(entry, dict):
                continue
            if set(entry) != {"path", "sha256", "traceability_input_path", "traceability_input_sha256"}:
                continue
            if (
                entry.get("path") == validation_ref.get("path")
                and entry.get("sha256") == validation_ref.get("sha256")
                and entry.get("traceability_input_path") == logical_path
                and entry.get("traceability_input_sha256") == trace_pin
            ):
                matching_artifact = True
    return (
        binding.get("binding_version") == "v0"
        and binding.get("path_semantics") == "logical_input_name"
        and binding.get("sha256_semantics") == "exact_validation_time_input_bytes"
        and binding.get("byte_state_resolution") == "disclosed_formalization_chain_state"
        and binding.get("byte_state_path") == byte_state_path
        and binding.get("byte_state_sha256") == trace_pin
        and binding.get("logical_path") == logical_path
        and binding.get("live_traceability_sha256") == live_sha256
        and isinstance(continuity, dict)
        and continuity.get("r7_after_equals_r10_before") is True
        and continuity.get("r10_after_equals_live_traceability") is True
        and "path-only or live-byte interpretation is invalid" in note
        and matching_artifact
    )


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
        # deliberate adaptation from the payment-ledger crosscheck: payment
        # flags ANY mirrored rejected row as unexpected, because there rejected
        # rows are never mirrored. easter3/ymd2ord traceability mirrors every
        # row including rejected ones — a consistent rejected mirror is additive
        # completeness, not drift. What stays fail-closed is INCONSISTENCY: a
        # mirror whose status or text disagrees with requirements.json.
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


def build_report(lane: str) -> tuple[dict, list[str]]:
    """Build one lane's readiness report. Returns (report, input_problems)."""
    lane_dir = ROOT / "scenarios" / lane
    output_inputs = {
        "requirements": f"scenarios/{lane}/requirements.json",
        "validation_reqlinked": f"scenarios/{lane}/{LANES[lane]['validation_reqlinked']}",
        "refinement_candidates": f"scenarios/{lane}/spec_refinement_candidates.json",
        "mutation_controls": f"scenarios/{lane}/mutation_controls.json",
        "traceability": f"scenarios/{lane}/agent_traceability.json",
    }
    problems: list[str] = []
    loaded: dict[str, dict] = {}
    input_refs: dict[str, dict] = {}
    for key, rel in output_inputs.items():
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
            "lane": lane,
            "readiness": "not_established",
            "inputs": input_refs,
            "input_problems": problems,
            "boundary": BOUNDARY,
        }, problems

    # --- structural shape validation: valid JSON with a malformed shape must
    # fail closed as a report problem, never crash with a traceback and never
    # vacuously package zero rows as readiness. the shape floor is explicit:
    # every input is a top-level object; every expected list is a list; every
    # row is an object; requirements rows carry unique ids and a status.
    shape_problems: list[str] = []
    for key, doc in loaded.items():
        if not isinstance(doc, dict):
            shape_problems.append(f"input {key} is valid JSON but not an object — malformed evidence never fails open")
    if shape_problems:
        return {
            "schema": SCHEMA,
            "created_at": CREATED_AT,
            "lane": lane,
            "readiness": "not_established",
            "inputs": input_refs,
            "input_problems": shape_problems,
            "boundary": BOUNDARY,
        }, shape_problems

    requirements_doc = loaded["requirements"]
    validation = loaded["validation_reqlinked"]
    candidates_doc = loaded["refinement_candidates"]
    mutation = loaded["mutation_controls"]
    traceability_doc_pre = loaded["traceability"]

    req_rows = requirements_doc.get("requirements")
    if not isinstance(req_rows, list):
        shape_problems.append("requirements.requirements is not a list — malformed trusted input fails closed")
    elif not req_rows:
        shape_problems.append("requirements.requirements is empty — zero rows can never be packaged as readiness; absence of requirements is not readiness")
    else:
        seen_ids: set[str] = set()
        for row in req_rows:
            if not isinstance(row, dict):
                shape_problems.append("requirements row is not an object — malformed row never counts as classified")
                continue
            rid = row.get("id")
            if not isinstance(rid, str) or not rid:
                shape_problems.append("requirements row missing a string id — unidentifiable rows never classify")
                continue
            if rid in seen_ids:
                shape_problems.append(f"requirements id {rid!r} duplicated — exactly-once identity is mandatory")
            seen_ids.add(rid)
            if not isinstance(row.get("status"), str) or not row.get("status"):
                shape_problems.append(f"requirements row {rid} missing a status — statusless rows are unclassifiable, fail closed")
            if not isinstance(row.get("requirement"), str):
                shape_problems.append(f"requirements row {rid} missing requirement text — textless rows never classify")
    atoms_rows = validation.get("atoms")
    if not isinstance(atoms_rows, list) or any(not isinstance(a, dict) for a in atoms_rows):
        shape_problems.append("validation atoms must be a list of objects — malformed validation evidence never counts")
    elif not atoms_rows:
        # an empty atoms list is not zero validated atoms — it is the absence
        # of validation evidence itself. packaging it as readiness with
        # valid_atoms:0 would be vacuous: nothing was ever checked, so nothing
        # about internal consistency is established. absence fails closed.
        shape_problems.append("validation atoms list is empty — absent validation evidence is never vacuous readiness; nothing checked means nothing established")
    val_reqs = validation.get("requirements")
    if val_reqs is not None and (not isinstance(val_reqs, list) or any(not isinstance(r, dict) for r in val_reqs)):
        shape_problems.append("validation requirement rollups must be a list of objects when present")
    trace_rows_shape = traceability_doc_pre.get("requirements")
    if not isinstance(trace_rows_shape, list) or any(not isinstance(r, dict) for r in trace_rows_shape):
        shape_problems.append("traceability requirements must be a list of objects — malformed mirror never validates")
    else:
        for row in trace_rows_shape:
            approval = row.get("approval")
            state = approval.get("state") if isinstance(approval, dict) else None
            # no externally inspectable human review event exists for these lanes,
            # so exactly `unreviewed` is the only honest state. an approval-shaped
            # state mirrored into a READY report would contradict the top-level
            # approval boundary — fail closed, never launder through mirroring.
            if state != "unreviewed":
                shape_problems.append(
                    f"traceability row {row.get('requirement_id', '?')} approval state {state!r} — only exactly 'unreviewed' is honest without a recorded human review event; approval-shaped states never mirror into readiness"
                )
            clauses = row.get("linked_clauses")
            if not isinstance(clauses, list) or any(not isinstance(c, dict) for c in clauses):
                shape_problems.append(f"traceability row {row.get('requirement_id', '?')} linked_clauses must be a list of objects — malformed clause links never count toward coverage")
    mut_rows = mutation.get("mutations")
    if not isinstance(mut_rows, list) or any(not isinstance(m, dict) for m in mut_rows):
        shape_problems.append("mutation controls must be a list of objects — malformed mutation evidence never counts as separation observation")
    # schema exactness: a wrong or missing schema means this is not the artifact
    # kind readiness claims to package
    for key, expected in INPUT_SCHEMAS.items():
        actual = loaded[key].get("schema")
        if actual != expected:
            shape_problems.append(f"input {key} schema {actual!r} — must be exactly {expected!r}; a stale or migrated schema is never the evidence being packaged")
    mutation_schema = loaded["mutation_controls"].get("schema")
    if mutation_schema != MUTATION_SCHEMAS[lane]:
        shape_problems.append(f"input mutation_controls schema {mutation_schema!r} — must be exactly {MUTATION_SCHEMAS[lane]!r} for this lane")

    # approval states wherever they structurally appear, across every input
    for key, doc in loaded.items():
        scan_approval_states(doc, "", f"input {key}", shape_problems)

    # chain-provenance object shapes: the digest binding can only be verified
    # against object-shaped provenance. a non-empty list, string, int or null
    # in these positions is a malformed shape, not a stale chain — never crash
    # and never skip binding validation
    val_prov = validation.get("validation_provenance")
    if not isinstance(val_prov, dict):
        shape_problems.append("validation_provenance must be an object — malformed chain root never verifies a binding")
    elif not isinstance(val_prov.get("inputs"), dict):
        shape_problems.append("validation_provenance.inputs must be an object — malformed chain inputs never verify a binding")
    trace_prov_shape = traceability_doc_pre.get("provenance")
    if not isinstance(trace_prov_shape, dict):
        shape_problems.append("traceability.provenance must be an object — malformed chain root never verifies a binding")
    cand_inputs = candidates_doc.get("inputs")
    if not isinstance(cand_inputs, dict):
        shape_problems.append("refinement_candidates.inputs must be an object — malformed chain inputs never verify a binding")

    # candidates key absent or malformed is never 'present with zero':
    # only an explicit empty list is honest absence of signals
    if "candidates" not in candidates_doc:
        shape_problems.append("refinement candidates artifact lacks the candidates key — absent structure is not an empty list, fail closed")
    elif not isinstance(candidates_doc.get("candidates"), list):
        shape_problems.append("refinement candidates is not a list — malformed candidate evidence never counts as present")

    if shape_problems:
        return {
            "schema": SCHEMA,
            "created_at": CREATED_AT,
            "lane": lane,
            "readiness": "not_established",
            "inputs": input_refs,
            "input_problems": shape_problems,
            "boundary": BOUNDARY,
        }, shape_problems

    # --- chain-consistency staleness: the consumed artifacts must form a
    # consistent digest chain, or the report packages stale evidence
    chain_problems: list[str] = []

    if lane == "real_migration_ymd2ord":
        proofs = ROOT / "proofs" / "human-decision-application"
        r10_application = proofs / "ymd2ord-r10-formalization" / "application.json"
        r10_after = proofs / "ymd2ord-r10-formalization" / "traceability.after.json"
        live_trace = lane_dir / "agent_traceability.json"
        if r10_application.is_file():
            if not r10_after.is_file():
                chain_problems.append("R10 application evidence exists but its traceability after-bytes are missing — live head cannot be validated")
            elif live_trace.read_bytes() != r10_after.read_bytes():
                chain_problems.append("live traceability diverges from the disclosed R10 after-bytes — rollback or hidden head edit fails closed")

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
        # The ymd2ord R7 validation artifacts are pinned historical evidence:
        # their traceability input is the exact post-R7/pre-R10 chain state.
        # Once the disclosed R10 application advances the live head, equality
        # with the live traceability file is no longer the right digest test.
        # Accept the historical pin only when byte-exact chain continuity
        # R7-after == R10-before and R10-after == live is independently present.
        historical_chain_pin = False
        if lane == "real_migration_ymd2ord":
            proofs = ROOT / "proofs" / "human-decision-application"
            r7_after = proofs / "ymd2ord-r7-formalization" / "traceability.after.json"
            r10_before = proofs / "ymd2ord-r10-formalization" / "traceability.before.json"
            r10_after = proofs / "ymd2ord-r10-formalization" / "traceability.after.json"
            r10_application = proofs / "ymd2ord-r10-formalization" / "application.json"
            r7_requirements_after = proofs / "ymd2ord-r7-formalization" / "requirements.after.json"
            r10_requirements_before = proofs / "ymd2ord-r10-formalization" / "requirements.before.json"
            r10_requirements_after = proofs / "ymd2ord-r10-formalization" / "requirements.after.json"
            live_trace = lane_dir / "agent_traceability.json"
            live_requirements = lane_dir / "requirements.json"
            required_chain_files = (
                r7_after, r10_before, r10_after, r10_application,
                r7_requirements_after, r10_requirements_before, r10_requirements_after,
                live_trace, live_requirements,
            )
            if all(path.is_file() for path in required_chain_files):
                try:
                    application_doc = json.loads(r10_application.read_text(encoding="utf-8"))
                except (json.JSONDecodeError, UnicodeDecodeError):
                    application_doc = None
                historical_chain_pin = (
                    isinstance(application_doc, dict)
                    and application_doc.get("schema") == R10_APPLICATION_SCHEMA
                    and _valid_historical_traceability_binding(application_doc, trace_pin, input_refs["validation_reqlinked"], _sha256(live_trace))
                    and ((((application_doc.get("applied_changes") or {}).get("traceability") or {}).get("before") or {}).get("sha256") == _sha256(r10_before))
                    and ((((application_doc.get("applied_changes") or {}).get("traceability") or {}).get("after") or {}).get("sha256") == _sha256(r10_after))
                    and ((((application_doc.get("applied_changes") or {}).get("requirements") or {}).get("before") or {}).get("sha256") == _sha256(r10_requirements_before))
                    and ((((application_doc.get("applied_changes") or {}).get("requirements") or {}).get("after") or {}).get("sha256") == _sha256(r10_requirements_after))
                    and _sha256(r7_after) == trace_pin
                    and r10_before.read_bytes() == r7_after.read_bytes()
                    and live_trace.read_bytes() == r10_after.read_bytes()
                    and r10_requirements_before.read_bytes() == r7_requirements_after.read_bytes()
                    and live_requirements.read_bytes() == r10_requirements_after.read_bytes()
                )
        if not historical_chain_pin:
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
            "lane": lane,
            "readiness": "not_ready",
            "inputs": input_refs,
            "input_problems": chain_problems,
            "boundary": BOUNDARY,
        }, chain_problems

    # --- requirement classification: every atomic requirement, digest-bound provenance.
    # `assumed` rows are finite-observation-backed modeling assumptions — an explicit
    # classification, never hidden and never upgraded toward correctness.
    lane_requirements = []
    unclassified = []
    open_business_decisions = []
    unformalized_limitations = []
    assumed_rows = []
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
        if status not in VALID_CLASSIFICATIONS:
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
                "note": "unformalized modeling limitation — bounded-domain restriction, not a business decision; never approval or adequacy evidence",
            })
        if status == "assumed":
            assumed_rows.append({
                "requirement_id": req.get("id"),
                "classification": status,
                "requirement": req.get("requirement"),
                "rationale": req.get("rationale"),
                "note": "assumed modeling premise — backed at most by finite observation, never by proof; reviewer-visible, never correctness evidence",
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
    # closed-vocabulary classification of zero-link rows — linkage edits are
    # decision-machinery-gated (frozen epoch artifacts fail closed on undisclosed
    # divergence), so unlinked rows are never silently left unexplained and never
    # upgraded: each carries an explicit machine-readable reason class.
    UNLINK_CLASSES = {
        "rejected": "rejected_out_of_scope_by_design",
        "assumed": "modeling_premise_no_clause_locus",
        "needs_review": "open_decision_packet_governed",
        "unformalized": "open_decision_packet_governed",
        "formalized": "formalized_residual_linkage_gap",
    }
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
        if not clauses:
            entry["unlink_classification"] = UNLINK_CLASSES.get(
                tr.get("status") or "", "unclassified_unlink_state"
            )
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
        "unlink_classification_note": (
            "every zero-link row carries an explicit unlink_classification from a closed vocabulary: "
            "rejected_out_of_scope_by_design (linkage meaningless for rejected rows), "
            "modeling_premise_no_clause_locus (assumptions about the host domain are never contract clauses), "
            "open_decision_packet_governed (open rows are governed by their decision packets), "
            "formalized_residual_linkage_gap (a formalized row whose linkage curation is decision-machinery-gated "
            "and not yet applied — a recorded residual gap, never hidden, never correctness evidence)"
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
            "assumed_modeling_premise_count": len(assumed_rows),
            "refinement_candidates": refinement_evidence,
        },
    }

    # --- readiness derivation: every unresolved item explicitly classified,
    # all inputs resolved, and no unclassified requirement
    ready = not unclassified
    readiness = "ready_for_human_review" if ready else "not_ready"
    chain_state_note = (
        " Where a disclosed formalization chain has advanced the live head, scoped validation artifacts "
        "may pin exact historical chain-state bytes only when byte-exact before/after continuity is present."
        if lane == "real_migration_ymd2ord" else ""
    )
    readiness_note = (
        "all required evidence inputs resolve digest-exact and every atomic requirement carries an explicit "
        "classification — the bundle is complete enough for a human reviewer to inspect the open decisions "
        f"and trust boundaries.{chain_state_note} This is reviewer-ready packaging only, never approval."
        if ready else
        f"unclassified requirements present: {unclassified} — the bundle is not reviewer-ready"
    )

    # --- golden-path slice evidence: digest-bind proof-certificate and vacuity
    # witness artifacts when present in the lane. Presence here is digest-binding
    # packaging only — the producer never re-verifies them; consumer re-check lives
    # in the lane's verify_*_evidence.py. Absence is honest not_established, never
    # a failure of the lane and never fabricated coverage.
    slice_evidence: dict[str, dict] = {}
    cert_paths = sorted((lane_dir / "mumei").glob("*.proof.json"))
    if cert_paths:
        slice_evidence["proof_certificate"] = {
            "status": "present",
            "artifacts": [
                {"path": str(p.relative_to(ROOT)), "sha256": _sha256(p)} for p in cert_paths
            ],
            "note": "digest-binding packaging only — certificate verification is consumer re-check evidence, never producer re-verification or correctness",
        }
    else:
        slice_evidence["proof_certificate"] = {
            "status": "not_established",
            "note": "no proof-certificate artifact in this lane — honest absence, never fabricated coverage",
        }
    vacuity_path = lane_dir / "vacuity_witnesses.json"
    if vacuity_path.is_file():
        slice_evidence["vacuity_witnesses"] = {
            "status": "present",
            "artifacts": [{"path": str(vacuity_path.relative_to(ROOT)), "sha256": _sha256(vacuity_path)}],
            "note": "digest-binding packaging only — witness re-evaluation is consumer re-check evidence; finite non-vacuity indication, never correctness",
        }
    else:
        slice_evidence["vacuity_witnesses"] = {
            "status": "not_established",
            "note": "no vacuity witness artifact in this lane — honest absence, never fabricated coverage",
        }

    # --- decision classification coverage: every requirement row must carry
    # either a decision packet (open rows) or a closed-vocabulary status
    # classification; vacuous coverage is prohibited and uncovered rows surface
    # explicitly. This is coverage accounting only — never approval or adequacy.
    packets_dir = lane_dir / "decision_packets"
    packet_rows = {p.stem for p in packets_dir.glob("*.json")} if packets_dir.is_dir() else set()
    packet_governed: list[str] = []
    status_classified: list[str] = []
    uncovered: list[str] = []
    for req in requirements_doc.get("requirements") or []:
        rid = req.get("id")
        status = req.get("status")
        if is_open_row(req) and rid in packet_rows:
            packet_governed.append(rid)
        elif status in VALID_CLASSIFICATIONS:
            status_classified.append(rid)
        else:
            uncovered.append(rid)
    decision_classification_coverage = {
        "requirements_total": len(requirements_doc.get("requirements") or []),
        "packet_governed_open_rows": sorted(packet_governed),
        "closed_vocabulary_classified_rows": sorted(status_classified),
        "uncovered_rows": sorted(uncovered),
        "note": (
            "every requirement carries either a decision packet (open rows) or a closed-vocabulary "
            "status classification — vacuous classifications prohibited; uncovered rows are never hidden. "
            "Coverage accounting only, never approval, correctness, or adequacy evidence"
        ),
    }

    report = {
        "schema": SCHEMA,
        "created_at": CREATED_AT,
        "lane": lane,
        "readiness": readiness,
        "readiness_note": readiness_note,
        "inputs": input_refs,
        "requirements": lane_requirements,
        "open_business_decisions": open_business_decisions,
        "unformalized_modeling_limitations": unformalized_limitations,
        "assumed_modeling_premises": assumed_rows,
        "evidence_separation": separation,
        "mutation_evidence": mutation_evidence,
        "traceability_coverage": traceability_coverage,
        "decision_classification_coverage": decision_classification_coverage,
        "slice_evidence": slice_evidence,
        "semantic_equivalence": "not_established — finite observations never upgrade to semantic equivalence",
        "approval": "none — no human review recorded; every approval_state is unreviewed mirrored metadata",
        "boundary": BOUNDARY,
    }
    return report, []


def canonical(report: dict) -> str:
    return json.dumps(report, indent=2, sort_keys=True) + "\n"


PACK_NOTE = (
    "deterministic readiness packaging over digest-pinned lane evidence — ready_for_human_review is "
    "reviewer-ready packaging only, never approval/correctness/adequacy; open business decisions stay visible"
)


def pack_entry_digest(report_bytes: bytes) -> str:
    return hashlib.sha256(report_bytes).hexdigest()


def update_pack_entry(lane: str, report_bytes: bytes) -> None:
    """The generator owns its pack edge: every regeneration re-pins the
    readiness_report entry, or upstream cascades would leave the pack
    structurally stale. Insert-or-update, minimal byte diff — wholesale
    reformatting would churn the digests consumers pin."""
    lane_dir = ROOT / "scenarios" / lane
    pack_path = lane_dir / "evidence" / "pack.json"
    if not pack_path.exists():
        return
    pack = json.loads(pack_path.read_text(encoding="utf-8"))
    artifacts = [a for a in pack.get("artifacts", []) if a.get("id") != "readiness_report"]
    artifacts.append({
        "id": "readiness_report",
        "path": f"scenarios/{lane}/readiness_report.json",
        "sha256": pack_entry_digest(report_bytes),
        "edge_class": "content_identity",
        "producer_classification": "content_identity",
        "producer_metadata_note": PACK_NOTE,
    })
    pack["artifacts"] = artifacts
    pack_path.write_text(json.dumps(pack, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")


def check_pack_entry(lane: str) -> list[str]:
    """--check also verifies the committed pack pins the committed report —
    a stale pack edge is the same laundering class as a stale report."""
    lane_dir = ROOT / "scenarios" / lane
    pack_path = lane_dir / "evidence" / "pack.json"
    report_path = lane_dir / "readiness_report.json"
    if not pack_path.exists() or not report_path.exists():
        return []
    pack = json.loads(pack_path.read_text(encoding="utf-8"))
    # the pack is itself committed evidence: a valid-JSON malformed shape is a
    # problem, never a traceback — malformed evidence fails closed everywhere
    if not isinstance(pack, dict):
        return [f"{lane}: pack.json top level must be an object — malformed pack evidence never verifies"]
    artifacts = pack.get("artifacts")
    if not isinstance(artifacts, list):
        return [f"{lane}: pack artifacts must be a list — malformed pack evidence never verifies"]
    if any(not isinstance(a, dict) for a in artifacts):
        return [f"{lane}: pack artifact entries must be objects — malformed pack evidence never verifies"]
    entries = [a for a in artifacts if a.get("id") == "readiness_report"]
    if len(entries) != 1:
        return [f"{lane}: pack must pin readiness_report exactly once"]
    actual = hashlib.sha256(report_path.read_bytes()).hexdigest()
    if entries[0].get("sha256") != actual:
        return [f"{lane}: pack readiness_report edge is stale — regenerate"]
    return []


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify the committed artifacts reproduce exactly; write nothing")
    parser.add_argument("--lane", choices=sorted(LANES), help="restrict to one lane (default: both)")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    lane_names = [args.lane] if args.lane else sorted(LANES)
    failures = 0
    for lane in lane_names:
        output = ROOT / "scenarios" / lane / "readiness_report.json"
        report, _problems = build_report(lane)
        canon = canonical(report)
        if args.check:
            if not output.exists():
                print(f"readiness check: FAIL — {lane}/readiness_report.json missing, run the generator")
                failures += 1
                continue
            if output.read_text(encoding="utf-8") != canon:
                print(f"readiness check: FAIL — {lane}/readiness_report.json is stale, regenerate")
                failures += 1
                continue
            pack_problems = check_pack_entry(lane)
            if pack_problems:
                for prob in pack_problems:
                    print(f"readiness check: FAIL — {prob}")
                failures += 1
                continue
            print(f"readiness check: clean ({lane})")
        else:
            output.write_text(canon, encoding="utf-8")
            update_pack_entry(lane, canon.encode("utf-8"))
            print(f"readiness report written: {lane} — {report['readiness']} "
                  f"({len(report.get('requirements') or [])} requirements, "
                  f"{len(report.get('open_business_decisions') or [])} open decisions visible)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
