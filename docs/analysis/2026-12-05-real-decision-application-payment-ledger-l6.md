# Real human decision application — payment_ledger L6 (accept)

Date: 2026-12-05. Row: L6 of `scenarios/real_migration_payment_ledger`. Decision: **accept**.
A business/domain decision record only — never approval, correctness, adequacy,
or semantic-equivalence evidence.

## Chain

1. **Retrieval (live, out of CI)**: `scripts/retrieve_decision_event.py` pinned
   https://github.com/mumei-lang/mumei-demo/issues/584#issuecomment-7427241958 as a
   retrieval-recorded external-event record
   (`proofs/human-decision-application/payment-ledger-l6/external-event.retrieval-recorded.json`).
2. **Offline validation**: `scripts/ingest_human_decision.py` — status `validated` against
   the pinned authorized-actor policy, the exact L6 packet bytes, and the closed decision
   vocabulary. Open rows at validation time: L3/L5/L6/P6 (P7 already decided).
3. **Copied-lane application**: `scripts/apply_ingested_decision.py` — measured successful
   re-validation FIRST (unified pass gate), then the byte-exact transition: L6
   `needs_review` → `formalized` plus canonical DECIDED rewording of `business_decision`.
4. **Byte-exact landing**: real lane `requirements.json` is a byte copy of
   `requirements.after.json` — regression-pinned (time-scoped, migrates to chain-reversal
   form when the next byte-changing decision lands).
5. **Sequential-application ordering evidence**: `readiness_diff.before_open_rows` contains
   P6 (still open after its zero-byte defer) but not P1/L2/P7 — proof the application ran
   on the post-P7 lane state, never on stale input.
6. **Cascade regeneration** in the validated ordering (traceability mirror → reqlinked
   validation → refinement candidates → decision packets → readiness → pack non-packet
   re-pin → packet-edge integration): readiness stays `ready_for_human_review` with exactly
   1 open business decision (P6); pack artifact count 14 → 13; coverage formalized 10 → 11
   rows — L6 was an *unlinked* open row like P7 (9 linked, 2 unlinked); needs_review 2 → 1.
7. **Packet retirement**: `decision_packets/L6.json|.md` removed; bytes preserved in
   `proofs/human-decision-application/payment-ledger-l6/decision-packet.consumed.json|.md`.
   Re-application of the same event record fails closed — regression-pinned.

## Chain verification now spans four landings

The generalized `_reverse_application` primitive verifies the chain cryptographically:
reversing L6's then P7's then L2's enumerated exact field changes on current lane bytes
byte-equals the P1 after-state. Each landing's input state is pinned by the next
landing's after-state — a hidden edit anywhere in the chain breaks the reversal.
P6's defer is absent from the chain by design (zero lane bytes, defer machinery v1).

## Lane position note (recorded honestly)

This application was produced on the post-P7 branch state because P7 had not yet merged
when the L6 application ran — the three decision comments arrived the same day and the
orchestrator directed all three applications in one lane. Application ordering within the
evidence is therefore L6-after-P7, and this PR must merge after the P7 PR (or be rebased)
for the lane byte-history to match the evidence chain. The alternative — independent
application from pre-P7 main — would have produced evidence contradicting the merge order,
so the sequential branch was chosen and is recorded here.

## Test-suite state migration

- `test_business_decision_rows_stay_needs_review` — L6 dropped from the laundering-guard
  set (P6 alone remains); L6 pinned formalized with the recorded-decision justification.
- traceability mirror pins — REQ-L6 formalized; approval remains `unreviewed`.
- OPEN-row count 2 → 1; pack artifact count 14 → 13; positive-control packet floor 6 → 5
  (five retirements: R11, P1, L2, P7, L6 — none erased).
- readiness coverage pins — formalized 11 rows (9 linked, 2 unlinked), needs_review 1 row;
  `unlinked_open_or_unformalized` drops REQ-L6.
- `test_only_p1_row_changed_from_pre_relabel_baseline_v1` — L6's canonical row digest
  re-pinned; pre-event digest superseded, never erased.
- The P7 byte-equality pin migrated to chain-reversal form — the third time the design
  comment's prediction executed exactly as written.

## Boundaries

The decision is a business/domain decision record only. The verifier's `success` status is
finite verifier output, never correctness evidence. Retrieval-recorded provenance is
producer-declared: offline validation verifies internal consistency and authorization
policy, never the event's existence. The L6 accept validates the spec as-written —
`spec_unchanged` is true; no spec edit occurred.

## 2026-12-10 digest-pin remediation

This addendum pins the raw application artifacts already referenced above. It
does not change the historical date, decision, chain, or conclusions in this
report.

| Raw artifact | SHA-256 | Byte length |
|---|---|---:|
| `proofs/human-decision-application/payment-ledger-l6/application.json` | `9c245c745987bf4c5616e9b2ec47603faa04d35ec756d8cc8bf5dcd888b7d2e5` | 3761 |
| `proofs/human-decision-application/payment-ledger-l6/external-event.retrieval-recorded.json` | `c48ebfbda0ae14edfc8dabee9b3e5ab05f6f734621df88c58f4c0a986263d82b` | 1405 |
| `proofs/human-decision-application/payment-ledger-l6/requirements.after.json` | `fd9b145d7099558f40f929c5731c680b49b272138e1289481c059ff1198458c9` | 7810 |
| `proofs/human-decision-application/payment-ledger-l6/decision-packet.consumed.json` | `71e3dce4a007038d7fd0d345be397a650e9c4f49e70a05d8e6edb332e1ba0773` | 3565 |
| `proofs/human-decision-application/payment-ledger-l6/decision-packet.consumed.md` | `00f4b0ce3011aae395dbabfdebabfc991df4c8c7ea7448b7be67d0055e240ec7` | 3094 |
