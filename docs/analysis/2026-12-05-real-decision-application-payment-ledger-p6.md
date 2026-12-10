# Real human decision application — payment_ledger P6 (defer)

Date: 2026-12-05. Row: P6 of `scenarios/real_migration_payment_ledger`. Decision: **defer**.
A business/domain decision record only — never approval, correctness, adequacy,
or semantic-equivalence evidence.

## Chain

1. **Retrieval (live, out of CI)**: `scripts/retrieve_decision_event.py` pinned
   https://github.com/mumei-lang/mumei-demo/issues/582#issuecomment-7427227671 as a
   retrieval-recorded external-event record
   (`proofs/human-decision-application/payment-ledger-p6/external-event.retrieval-recorded.json`).
   Retrieval metadata is recorded, not trusted — offline validation judges everything else.
2. **Offline validation**: `scripts/ingest_human_decision.py` validated the pinned record
   against the authorized-actor policy, the exact P6 packet bytes, and the closed decision
   vocabulary — status `validated`. Open rows at validation time: L3/L5/L6/P6/P7.
3. **Copied-lane application**: `scripts/apply_ingested_decision.py` produced
   `application.json` with measured successful re-validation (`verifier_status: success`)
   before any effect recording — the unified pass gate (no decision effect without
   measured+success verification) held.

## What a defer is — and what it is not

A defer is the *absence* of a status decision. By the defer machinery v1 design
(`docs/analysis/2026-12-04-defer-decision-machinery-v1.md`):

- **Zero lane bytes change.** `requirements.after.json` byte-equals the untouched lane
  (regression-pinned). No hidden mutation: the defer record lives in the application
  artifact, never in readiness inputs.
- **The packet is retained open.** `decision_packets/P6.json` stays in place; a future
  accept/reject/narrow_domain/reformulate decision remains possible. Re-ingestion of the
  same event does not fail closed on packet absence because nothing was consumed.
- **No cascade regeneration exists to run.** Cascade inputs did not change, so
  regenerating them would be churn over identical bytes — stated explicitly per the v1 design.
- **Readiness still shows P6 open** for future decisions.

## Boundaries

The decision is a business/domain decision record only. The verifier's `success` status is
finite verifier output, never correctness evidence. Retrieval-recorded provenance is
producer-declared: offline validation verifies internal consistency and authorization
policy, never the event's existence.

## 2026-12-10 digest-pin remediation

This addendum pins the raw application artifacts already referenced above. It
does not change the historical date, decision, chain, or conclusions in this
report. No `decision-packet.consumed` artifact exists for this defer row, so the
table pins the raw artifacts present.

| Raw artifact | SHA-256 | Byte length |
|---|---|---:|
| `proofs/human-decision-application/payment-ledger-p6/application.json` | `571385aaf8381433d4d9f3af26f8bb66864aad1744e7c2ffb7de042d91979e42` | 9314 |
| `proofs/human-decision-application/payment-ledger-p6/external-event.retrieval-recorded.json` | `174f70b077947363534e6d9573ffceea1a7e7c391fe5842f389fbf35a9e7beea` | 1423 |
| `proofs/human-decision-application/payment-ledger-p6/requirements.after.json` | `41f559a429f5569dc38a5cc36bb3862d6e660211ddb97a1cacf41e62ff6a0e9e` | 7744 |
