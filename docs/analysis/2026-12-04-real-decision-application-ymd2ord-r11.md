# Real human-decision application — ymd2ord R11 narrow_domain (mumei-demo#572)

Date: 2026-12-04. Work-in-progress checkpoint — test-suite migration incomplete.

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

## Incomplete: test-suite state migration

Pre-decision state pins across the test suite (R11 open, packet present,
vacuity/rehearsal fixtures using the R11 packet surface) fail post-decision —
the same migration #567 performed for easter3. 73 failures at checkpoint time,
all in the expected coupled surface. No machinery defect identified so far.

## Boundary

The decision is a business/domain decision record only — never correctness,
adequacy, approval, or semantic-equivalence evidence. Confirmatory narrowing
establishes only that the constraint already existed verbatim; it strengthens
nothing. Revalidation is finite verifier output, never correctness evidence.
