# Real human-decision application — payment_ledger L2 (mumei-demo#575/#565)

Date: 2026-12-04. Third real qualifying structured human decision applied to a
real migration lane — the second `accept` in payment_ledger, applied
**sequentially after the P1 application** (#578) on the post-P1 lane state.

## What happened

1. **Retrieval (live, out of CI)**: `scripts/retrieve_decision_event.py`
   fetched https://github.com/mumei-lang/mumei-demo/issues/575#issuecomment-7412894255
   through the read-only GitHub API path and pinned it as a
   `retrieval-recorded` external-event record
   (`proofs/human-decision-application/payment-ledger-l2/external-event.retrieval-recorded.json`,
   comment body sha256 `04433172a553233dc928e17fa289a2511bf88a493430169d0b08f3c486c375b8`).
2. **Offline validation**: the ingestion machinery validated the record
   against the pinned authorized-actor policy (actor `AkiraTamai`), the exact
   L2 packet bytes, and the closed decision vocabulary (`v0`, `accept`,
   `affected_rows: []`).
3. **Copied-lane application**: `apply_ingested_decision` — with the #578
   unified pass gate — verified the copied spec FIRST (measured, verifier
   success) and only then applied the byte-exact transition: L2 `needs_review`
   → `formalized` plus canonical honest rewording of the pre-decision
   `business_decision` field. L2 carries no `decision` key, so exactly two
   row field changes are enumerated in `row_field_changes`; the document-level
   `evidence_boundary` needed no further change (already scoped by the P1
   application) — `document_field_changes` is honestly empty.
4. **Byte-exact landing**: the real lane `requirements.json` is a byte copy of
   `requirements.after.json` — pinned by regression test.
5. **Sequential-application ordering evidence**: the artifact's
   `readiness_diff.before_open_rows` no longer contains P1 — proof the L2
   application ran on the post-P1 state, never on a stale pre-P1 lane.
6. **Cascade regeneration** in the validated ordering (traceability mirror →
   reqlinked validation → refinement candidates → decision packets →
   readiness → pack non-packet re-pin → packet-edge integration): readiness
   now `ready_for_human_review` with 3 open business decisions (P6/P7/L6);
   pack artifact count 16 → 15 with all digests current; coverage formalized
   8 → 9 rows (all linked), needs_review 4 → 3 rows with linked dropping
   1 → 0 — L2 was the last linked open row.

## What is different from P1

- **Smaller diff surface**: L2's row lacks the `decision` content key P1 had —
  only `business_decision` needed rewording. The machinery's per-field no-op
  behavior (absent field → no change, never key invention) is exercised for
  the first time on a real decision.
- **No boundary rescoping**: `evidence_boundary` was already scoped to
  remaining open rows by the P1 application; the machinery correctly leaves it
  byte-identical. `document_field_changes: []` is the honest record of that.
- **Lane-state chaining**: this is the first sequential application — the
  machinery consumed the post-P1 lane as input, demonstrating that successive
  decisions compose without either one invalidating the other's evidence.

## Test-suite state migration

- `test_business_decision_rows_stay_needs_review` — L2 dropped from the
  laundering-guard set (P6/P7/L6 remain); L2 pinned formalized with the
  recorded-decision justification.
- traceability mirror pins — REQ-L2 formalized; approval state remains
  `unreviewed` whether decided or not (decision mirroring never upgrades
  approval).
- OPEN-row count 4 → 3; pack artifact count 16 → 15; positive-control packet
  floor 8 → 7 (three same-day retirements: R11, P1, L2 — none erased).
- readiness coverage pins formalized 9/9 linked, needs_review 3 rows 0 linked.
- `test_only_p1_row_changed_from_pre_relabel_baseline_v1` — L2's canonical row
  digest re-pinned to post-decision content with history documented (the
  pre-event digest is superseded, never erased).
- Byte-equality pin design correction: the P1 byte-exactness regression
  (`after == real lane`) was inherently time-scoped and broke the moment the
  lane advanced — a design flaw in the original pin, honestly recorded. The
  durable form is chain verification: reversing L2's enumerated exact field
  changes on the current lane bytes must reproduce P1's after-state
  byte-exactly, cryptographically verifying both landings at once. The L2
  byte-equality pin is time-scoped by construction and must migrate to the
  chain form when the next decision lands.
- New `TestL2PostDecisionState` regression class: byte-exact landing, packet
  retirement + byte preservation, re-application fail-closed ("decision packet
  absent", no artifact written), non-approval wording, field-change
  enumeration, sequential-ordering evidence.

## Boundary

Application evidence for a copied lane — even a verified human decision is a
business/domain decision record only: never approval, correctness, production
or business adequacy, or semantic-equivalence evidence. The decision never
upgrades approval states; the traceability mirror's approval states remain
uniformly `unreviewed`. P6/P7/L6 remain open business decisions; nothing
about them changes here.

## 2026-12-10 digest-pin remediation

This addendum pins the raw application artifacts already referenced above. It
does not change the historical date, decision, chain, or conclusions in this
report.

| Raw artifact | SHA-256 | Byte length |
|---|---|---:|
| `proofs/human-decision-application/payment-ledger-l2/application.json` | `53a7e1e567017c384c8c6edae4338c54599d5f9d62f07f7f1097a8313add373e` | 3752 |
| `proofs/human-decision-application/payment-ledger-l2/external-event.retrieval-recorded.json` | `4d5f43ae81920d3200d318be07fefa284e19df941ce01a35b8d0c40bd8b325a0` | 1370 |
| `proofs/human-decision-application/payment-ledger-l2/requirements.after.json` | `41f559a429f5569dc38a5cc36bb3862d6e660211ddb97a1cacf41e62ff6a0e9e` | 7744 |
| `proofs/human-decision-application/payment-ledger-l2/decision-packet.consumed.json` | `f7fe8a33e057ce35c0c33abd00a4a5f8bc0e9b745ad1da329bd4a458fd35bd72` | 3634 |
| `proofs/human-decision-application/payment-ledger-l2/decision-packet.consumed.md` | `b7a1982c44aa73703fe47ae37cdf2446811a10c9e5f16faaf64f95c5d9735dce` | 3163 |
