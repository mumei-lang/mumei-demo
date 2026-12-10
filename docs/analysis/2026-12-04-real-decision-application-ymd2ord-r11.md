# Real human-decision application — ymd2ord R11 narrow_domain (mumei-demo#572)

Date: 2026-12-04.

## What happened so far

1. **Retrieval (live, out of CI)**: `scripts/retrieve_decision_event.py` fetched
   https://github.com/mumei-lang/mumei-demo/issues/572#issuecomment-7412885618
   and pinned it as retrieval-recorded evidence
   (`proofs/human-decision-application/ymd2ord-r11/external-event.retrieval-recorded.json`).
   Producer-declared acquisition evidence only — never external truth.
2. **Offline validation + copied-lane application**: `apply_ingested_decision`
   validated actor policy/packet bytes/command v1 exact shape and applied the
   narrow_domain decision on a COPY. Result: **confirmatory narrow** — the
   added constraint `year >= 1970` is already an exact top-level conjunct of
   the existing requires (`year >= 1970 && year <= 9999`); no edit applied,
   never double-strengthened. Revalidation measured+success (finite verifier
   output only) → R11 `needs_review` → `formalized`.
3. **Real-lane application**: requirements.json R11 status mirrored; consumed
   packet retired (bytes preserved in proofs/human-decision-application/ymd2ord-r11/);
   cascade regenerated clean: traceability mirror (digest + status only) →
   reqlinked validation → refinement candidates → readiness report
   (ready_for_human_review) → pack re-pinning → decision-packet edge integration.
   All generator `--check` modes clean.

## Chain compatibility correction (orchestrator-reviewed design)

The epoch refinement chain validator originally read the LIVE
`agent_traceability.json` as the epoch review's after artifact — a design
defect: the live traceability legitimately evolves through later decision
applications, so any post-epoch decision fails the epoch chain closed even
when completely honest. Correction, per orchestrator direction:

1. Historical artifacts are NEVER rewritten — `epoch_ordinal_refinement_review.json`
   and the before-epoch artifact are byte-untouched.
2. Pre-decision traceability bytes were restored exactly from git history into
   the additive frozen artifact `agent_traceability_after_epoch_refinement.json`
   (freeze provenance recorded in `frozen_copy_provenance`; not a review event).
   The epoch validator now binds review after-snapshots to the frozen bytes.
3. New `decision_application_chain_extension` validation: the divergence
   between frozen post-epoch bytes and the live traceability must be EXACTLY
   the recorded R11 narrow_domain application — the R11 status flip
   (needs_review -> formalized) plus the requirements digest re-pin matching
   the application's requirements.after.json bytes, nothing else. Hidden
   status/linkage edits, command inconsistency, missing extension evidence,
   wrong digests, stale packets, and absent revalidation success all fail
   closed. A divergence the evidence cannot explain is never downgraded to
   not_established.
4. Test-suite state migration: machinery regression fixtures converted from
   R11 to R10 (remaining live open-row packet surface); committed-state pins
   migrated to post-decision reality; pack content-identity re-pinning
   extended to the frozen artifact; trust-report taxonomy extended for the
   new artifact kind.

## Boundary

The decision is a business/domain decision record only — never correctness,
adequacy, approval, or semantic-equivalence evidence. Confirmatory narrowing
establishes only that the constraint already existed verbatim; it strengthens
nothing. Revalidation is finite verifier output, never correctness evidence.

## Correction — byte-exact frozen artifact (review iteration)

The initial freeze embedded `frozen_copy_provenance` inside the frozen artifact and re-encoded the JSON, so the bytes diverged from the pre-decision traceability (`9b71c9b8…df9d6`) — fatal for digest-pinned chain evidence. Corrected per review: the frozen artifact is now a true byte-exact copy of the pre-decision blob, and the freeze provenance (source lineage, digest pin, honesty boundary) lives in a separate manifest `agent_traceability_after_epoch_refinement.provenance.json`. The chain-extension validator fail-closed checks sha256(frozen bytes) == pinned digest before any divergence analysis — encoding drift, added keys, or semantic-only equality cannot pass. Negative tests cover byte mismatch, absent manifest, and tampered pin.

## 2026-12-10 digest-pin remediation

This addendum pins the raw application artifacts already referenced above. It
does not change the historical date, decision, chain, or conclusions in this
report.

| Raw artifact | SHA-256 | Byte length |
|---|---|---:|
| `proofs/human-decision-application/ymd2ord-r11/application.json` | `3bac9e74868272d42dcf330f81dcc88c8cf31835d626ccf9be1e401b98528591` | 6114 |
| `proofs/human-decision-application/ymd2ord-r11/external-event.retrieval-recorded.json` | `d15fbe6104f74c819468a3fa34c0a97856f12a30cbc9dfdfa9c325438524075a` | 1543 |
| `proofs/human-decision-application/ymd2ord-r11/requirements.after.json` | `929fc72bcb4b63e3968a89735554f34595c23a0d6368849cf6ee75d3db8bdfb6` | 9079 |
| `proofs/human-decision-application/ymd2ord-r11/decision-packet.consumed.json` | `3f472099e326fe1638f5f530fce05c4ac21694c2f374c2efcf832a6d1b2c5efd` | 3566 |
| `proofs/human-decision-application/ymd2ord-r11/decision-packet.consumed.md` | `28dc3632018e2091b86f7eaf496162325a4de262dc097f62f0fbf9558e35dd12` | 3095 |
