# Real human-decision application — payment_ledger P1 (mumei-demo#570/#565)

Date: 2026-12-04. Second real qualifying structured human decision applied to
a real migration lane, end-to-end through the retrieval→validation→application
machinery — the first `accept` decision in the payment_ledger lane, and the
first decision applied to a lane whose requirement rows carry richer
pre-decision content (`decision`/`business_decision` fields) than easter3.

## What happened

1. **Retrieval (live, out of CI)**: `scripts/retrieve_decision_event.py`
   fetched https://github.com/mumei-lang/mumei-demo/issues/570#issuecomment-7412877348
   through the read-only GitHub API path and pinned it as a
   `retrieval-recorded` external-event record
   (`proofs/human-decision-application/payment-ledger-p1/external-event.retrieval-recorded.json`,
   comment body sha256 `f3d9351a4238258586cbd597646f0210e36738f4c53773254f00d7f73d761ea5`).
2. **Offline validation**: the ingestion machinery validated the record
   against the pinned authorized-actor policy (actor `AkiraTamai`), the exact
   packet bytes, and the closed decision vocabulary (`v0` schema, decision
   `accept`, `affected_rows: []`).
3. **Copied-lane application**: `apply_ingested_decision` produced the exact
   lane diff on a copy: P1 `needs_review` → `formalized`; re-validation of the
   byte-identical spec measured `success` (finite verifier output, never
   correctness evidence; single-file `spec_sha256`/`spec_unchanged` preserved
   for the consumer digest-binding contract); readiness diff
   `before_open_rows=[L2,L3,L5,L6,P1,P6,P7]` → `after_open_rows=[L2,L3,L5,L6,P6,P7]`.
4. **Real-lane application**: this PR applies that validated diff to the real
   lane as an explicit reviewable commit, including an honest update of the
   row's `decision`/`business_decision` content fields (see below),
   regenerates the evidence cascade (traceability mirror → reqlinked
   validation → refinement candidates → decision packets → readiness report →
   evidence pack re-pinning), retires the consumed packet, and updates
   pre-decision state pins in the test suite.

## Row-content update — a new surface vs easter3 (machinery-generated, byte-exact)

Unlike easter3 rows (keys `id/rationale/requirement/status` only), the
payment_ledger P1 row carries `decision` and `business_decision` content
fields that described the pre-decision state verbatim. Leaving them unchanged
post-decision would be a stale contradiction — the row would claim the
decision is still open while its status says formalized.

**First-attempt defect (orchestrator review, honestly recorded)**: the initial
application updated those fields as a manual post-application edit in the real
lane only — the copied-lane `requirements.after.json` still carried the
pre-decision pending/unendorsed wording, so the application evidence did not
represent the final landing and `refinement_actions` hid the content edit.
That is exactly the hidden-post-application-edit shape the evidence chain
exists to prevent. The application was redone end-to-end:

1. The machinery (`apply_decided_row_transition`) now generates the complete
   final state inside the copied lane itself: byte-exact row-span surgery
   (JSON-parser-located, never regex over structure) that flips the status and
   canonically rewords any pre-decision `decision`/`business_decision` fields:

   - `decision`: `"human decision accept per <event-url> — business/domain
     decision record only; never correctness, adequacy, approval, or
     semantic-equivalence evidence"`
   - `business_decision`: `"DECIDED — human decision accept recorded;
     business/domain decision record only, adequacy never established"`

   No approval-assertion vocabulary enters either field (pinned by
   `test_decided_row_carries_no_approval_vocabulary`); no `decision_provenance`
   key is written anywhere (the key was dropped from the accept/reject path
   entirely — it was always stripped before landing anyway, so writing it made
   the copy a non-final state by construction).
2. The document-level `evidence_boundary` marker sentence "no recorded human
   decision exists" — true pre-decision — is mechanically scoped to "for the
   rows still recorded open/pending" in the same pass.
3. Every field change is enumerated machine-trackably: structured
   `row_field_changes`/`document_field_changes` (exact before/after pairs) in
   the application artifact plus human-readable `refinement_actions` entries.
4. `requirements.after.json` is the byte-exact final state: the real lane
   landing is a byte copy of it, pinned by
   `test_after_artifact_byte_identical_to_real_lane`. The lane file is a
   mixed-format hand-written document (indent-2 top level, compact rows) that
   no single `json.dumps` configuration round-trips — which is why the
   transition uses byte-span surgery instead of re-serialization.

## What the evidence establishes — and what it does not

- The retrieval record establishes only that at retrieval time the GitHub API
  returned these bytes for this endpoint. It is **producer-declared,
  retrieval-recorded evidence** — never independent verification of the
  external event, never proof of external truth or authority beyond the
  pinned actor policy.
- The decision is a **business/domain decision record**: a human decided to
  formalize P1 as written. It is **never** correctness, adequacy, approval,
  or semantic-equivalence evidence.
- Re-validation is a finite verifier output over a byte-identical spec copy —
  never correctness evidence. The spec was not edited by this decision
  (`accept` validates the spec as-written), so `spec_unchanged` is true.

## Design events surfacing during application (honestly recorded)

1. **Cascade ordering matters**: the regeneration order is requirements →
   traceability mirror → reqlinked validation → refinement candidates →
   decision packets → readiness report → evidence pack re-pinning. Packets
   digest-bind the validation/candidates artifacts, and readiness digest-pins
   its inputs, so running them out of order leaves stale pins that fail
   closed (correctly, but noisily). The pack's packet-content edges and the
   four content edges (`requirements_artifact`, `curated_traceability`,
   `spec_refinement_candidates`, `readiness_report`) were re-pinned
   byte-minimally after the final regeneration.
2. **Packet retirement**: the consumed P1 packet was removed from
   `decision_packets/` (bytes preserved in
   `proofs/human-decision-application/payment-ledger-p1/decision-packet.consumed.json`).
   Verified post-application: re-application of the same event record fails
   closed with "decision packet absent" and writes no artifact — pinned in
   `TestP1PostDecisionState::test_reapplication_fails_closed_on_retired_packet`.
3. **Test-suite state migration** (mirrors the easter3 migration):
   - `test_p1_decision_is_agent_proposed_v1` — migrated from the pre-decision
     pin to the post-decision honest shape (formalized, DECIDED, no approval
     vocabulary, adequacy never established).
   - `test_open_decision_rows_unendorsed_pattern_v1` — OPEN row count 5 → 4
     (P6/P7/L2/L6 remain).
   - `test_pack_digests_are_current` — pack artifact count 17 → 16 (consumed
     packet edge dropped).
   - readiness coverage pins — formalized 7 → 8 (all linked), needs_review
     5 → 4 rows / 2 → 1 linked; the unlinked remainder list is unchanged
     (`L3/L5/L6/P6/P7` — P1 was already linked pre-decision).
   - positive-control packet count floor 10 → 9 across all lanes.
   - `test_unformalized_rows_have_no_formalization` — the
     `agent_proposed_unendorsed` pin moved from P1 to P6 (still open).
   - `test_only_p1_row_changed_from_pre_relabel_baseline_v1` — the
     evidence_boundary digest pin migrated to the post-application scoped
     wording (the unscoped claim became false when the decision was recorded).
   - two intent-traceability tests hard-coded `formalized` as a contradiction
     /tamper value — decision-state-dependent and broken the moment P1 was
     legitimately formalized. Both now derive the contradiction dynamically
     from the row's true status, so no future decision can break them the
     same way. This was a defect in my own #577 test design: contradiction
     fixtures must never hard-code a status a real decision can legitimately
     produce.
4. **Verifier path disclosure**: the application artifact records the exact
   verifier binary path and sha256 used for re-validation, matching the
   merged easter3 precedent — machine-local paths in `proofs/` application
   evidence are honest provenance (the binary identity is part of the
   measurement), distinct from generated lane artifacts where machine paths
   are banned.

## Round-3 corrections (orchestrator review: pass-gate ordering)

The round-2 machinery applied the accept/reject transition BEFORE running
re-validation — a verifier failure, unparseable output, or absent spec could
still close a row, violating the fail-closed contract that status transitions
require measured+success re-validation. Fixed by unifying the pass gate across
all four decided-status decisions (accept/reject/narrow_domain/reformulate):
the verifier runs first and the byte-exact transition is applied only on
measured success; otherwise the row stays open with the honest reason in
refinement_actions and a before==after readiness diff. Negative coverage:
verifier-failure/unparseable/reject-failure fixtures leave the after bytes
byte-identical to the untouched lane (no hidden transition), and the failure
is denominator-visible in the artifact. Action wording corrected: "edited
spec re-validated" only when spec bytes actually changed — accept/reject and
confirmatory narrow honestly say "copied spec re-validated". The P1 final
bytes are unchanged by this fix (its re-validation was measured success).

## Round-2 corrections (orchestrator review of the first draft PR)

1. Copied-lane application evidence now IS the complete final landing
   state — byte-exact, machine-trackable, no hidden post-application edits.
2. The accept/reject path no longer writes `decision_provenance` into copied
   rows at all: the key was invariably stripped before landing (laundering
   guard), so writing it made every copy a non-final state by construction.
   Provenance binding lives in the evidence chain artifacts, unchanged.
3. Narrow/reformulate pass-gate transitions use the same byte-exact
   transition machinery, so future spec-editing decisions land byte-exactly
   too. Their existing regression suites pass unchanged.

## Consumer impact

The consumer digest-binding contract (consumer-pilot#115) re-computes
`revalidation["spec_sha256"]`/`spec_unchanged` — preserved top-level for this
single-file application. Multi-row or spec-editing decisions in this lane
(L2/L6/P6/P7 remain open) will exercise different paths and are out of scope
here. consumer-pilot re-check of this applied chain is a separate
cross-boundary lane, not part of this PR.

## Boundary

Application evidence for a copied lane — even a verified human decision is a
business/domain decision record only: never approval, correctness, production
or business adequacy, or semantic-equivalence evidence. The decision never
upgrades approval states; the traceability mirror's approval states remain
uniformly `unreviewed`.

## 2026-12-10 digest-pin remediation

This addendum pins the raw application artifacts already referenced above. It
does not change the historical date, decision, chain, or conclusions in this
report.

| Raw artifact | SHA-256 | Byte length |
|---|---|---:|
| `proofs/human-decision-application/payment-ledger-p1/application.json` | `d649e5981f9887a2cc1b7c327cc4a7bbc3424f3bc1dcc77273aba3b26254f7e8` | 5145 |
| `proofs/human-decision-application/payment-ledger-p1/external-event.retrieval-recorded.json` | `131b3e56da608af4a88feed1a2b4c33dede8208bfc02b63f4019c61bc46127d7` | 1337 |
| `proofs/human-decision-application/payment-ledger-p1/requirements.after.json` | `ae862974c5659c41bdcf107247cd2a68b178b7be7a2978e277862a3dfd447e8a` | 7714 |
| `proofs/human-decision-application/payment-ledger-p1/decision-packet.consumed.json` | `5a6678358e52ad15f899def413617f6b982499543e29c90bad9ef0ff9b18db55` | 3520 |
| `proofs/human-decision-application/payment-ledger-p1/decision-packet.consumed.md` | `dd2fb436d118be08b99e75b930a31833d2bb54899bdcdac87a752499857bcd1a` | 3049 |
