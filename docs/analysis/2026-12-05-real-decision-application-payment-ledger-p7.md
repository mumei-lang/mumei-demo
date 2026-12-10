# Real human decision application — payment_ledger P7 (accept)

Date: 2026-12-05. Row: P7 of `scenarios/real_migration_payment_ledger`. Decision: **accept**.
A business/domain decision record only — never approval, correctness, adequacy,
or semantic-equivalence evidence.

## Chain

1. **Retrieval (live, out of CI)**: `scripts/retrieve_decision_event.py` pinned
   https://github.com/mumei-lang/mumei-demo/issues/583#issuecomment-7427235370 as a
   retrieval-recorded external-event record
   (`proofs/human-decision-application/payment-ledger-p7/external-event.retrieval-recorded.json`).
2. **Offline validation**: `scripts/ingest_human_decision.py` — status `validated` against
   the pinned authorized-actor policy, the exact P7 packet bytes, and the closed decision
   vocabulary. Open rows at validation time: L3/L5/L6/P6/P7.
3. **Copied-lane application**: `scripts/apply_ingested_decision.py` — measured successful
   re-validation FIRST (unified pass gate), then the byte-exact transition: P7
   `needs_review` → `formalized` plus canonical DECIDED rewording of `business_decision`.
   P7 carries no `decision` key, so exactly two row field changes are enumerated.
4. **Byte-exact landing**: real lane `requirements.json` is a byte copy of
   `requirements.after.json` — regression-pinned (time-scoped; migrates to chain-reversal
   form when the next byte-changing decision lands, as the L2 pin did).
5. **Sequential-application ordering evidence**: `readiness_diff.before_open_rows` contains
   P6 (still open after its zero-byte defer) but not P1/L2 — proof the application ran on
   the post-L2/post-P6-defer lane state, never on stale input.
6. **Cascade regeneration** in the validated ordering (traceability mirror → reqlinked
   validation → refinement candidates → decision packets → readiness → pack non-packet
   re-pin → packet-edge integration): readiness stays `ready_for_human_review` with 2 open
   business decisions (P6/L6); pack artifact count 15 → 14 (consumed P7 packet edge dropped);
   coverage formalized 9 → 10 rows — P7 was an *unlinked* open row, so formalized gains one
   unlinked row (9 linked, 1 unlinked); needs_review 3 → 2 rows.
7. **Packet retirement**: `decision_packets/P7.json|.md` removed from the lane; bytes preserved
   in `proofs/human-decision-application/payment-ledger-p7/decision-packet.consumed.json|.md`.
   Re-application of the same event record fails closed with "decision packet absent" —
   regression-pinned.

## Interaction with the P6 defer (recorded honestly)

P6 was deferred earlier the same day. A defer changes zero lane bytes by design, so it is
**absent from the chain-reversal invariant** (reversing P7 then L2 on current lane bytes
byte-equals the P1 after-state — P6 has no bytes to reverse). The defer's only lane-visible
effect is P6 remaining open, which the ordering evidence pins explicitly.

## Design event surfacing during application (honestly recorded)

- **Traceability mirror is curated input, not regenerated output**: `agent_traceability.json`
  is an agent-authored fixture whose per-row statuses mirror `requirements.json` exactly.
  The mirror update (REQ-P7 `needs_review` → `formalized` plus the `requirements_sha256`
  provenance pin) is a byte-minimal curated edit that precedes regeneration;
  `build_intent_traceability.py` then cross-checks mirror/requirements agreement fail-closed.
  This mirrors how P1/L2 landed; it is recorded here so the step is never mistaken for a
  hidden edit.
- **Ordering dependency inside the cascade**: readiness derivation reads the mirror's
  root-link pin, so running readiness before landing the mirror update fails closed with
  stale-chain problems. The validated ordering above is required, not optional.

## Test-suite state migration

- `test_business_decision_rows_stay_needs_review` — P7 dropped from the laundering-guard
  set (P6/L6 remain); P7 pinned formalized with the recorded-decision justification.
- traceability mirror pins — REQ-P7 formalized; approval state remains `unreviewed`
  whether decided or not (decision mirroring never upgrades approval).
- OPEN-row count 3 → 2; pack artifact count 15 → 14; positive-control packet floor 7 → 6
  (four retirements: R11, P1, L2, P7 — none erased).
- readiness coverage pins — formalized 10 rows (9 linked, 1 unlinked), needs_review 2 rows;
  `unlinked_open_or_unformalized` drops REQ-P7.
- `test_only_p1_row_changed_from_pre_relabel_baseline_v1` — P7's canonical row digest
  re-pinned to post-decision content; the pre-event digest is superseded, never erased.
- `TestL2PostDecisionState.test_l2_after_artifact_byte_identical_to_real_lane` — migrated
  to the chain-reversal form exactly as its design comment predicted; the generalized
  `_reverse_application` primitive now verifies the three-landing chain P1→L2→P7.

## Boundaries

The decision is a business/domain decision record only. The verifier's `success` status is
finite verifier output, never correctness evidence. Retrieval-recorded provenance is
producer-declared: offline validation verifies internal consistency and authorization
policy, never the event's existence. The P7 accept validates the spec as-written —
`spec_unchanged` is true; no spec edit occurred.

## 2026-12-10 digest-pin remediation

This addendum pins the raw application artifacts already referenced above. It
does not change the historical date, decision, chain, or conclusions in this
report.

| Raw artifact | SHA-256 | Byte length |
|---|---|---:|
| `proofs/human-decision-application/payment-ledger-p7/application.json` | `082eccbb1f9679ccc2434f27d5fda8d450e279be2989a3e6e8379c61a8606887` | 3761 |
| `proofs/human-decision-application/payment-ledger-p7/external-event.retrieval-recorded.json` | `76520472ef3e45485ebe8e9d5f97e4da6d41b6da413a200e992bcabf81648042` | 1373 |
| `proofs/human-decision-application/payment-ledger-p7/requirements.after.json` | `a8263e8496e00893b8727ec3616ed8542888a897ef8b914a30cd15f62e5edb2e` | 7789 |
| `proofs/human-decision-application/payment-ledger-p7/decision-packet.consumed.json` | `220bf26df8f884359d0147698fb04de1025295d7842400a64b8903d352ade3f3` | 3601 |
| `proofs/human-decision-application/payment-ledger-p7/decision-packet.consumed.md` | `d89dcbe315033c0a9668f32b9b9f1d5ef969776b8bd90a5c7b40a98e1920a0f9` | 3130 |
