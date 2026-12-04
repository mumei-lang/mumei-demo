# Migration readiness reporting for easter3/ymd2ord — design and judgment log

mumei-demo#548. Adds deterministic `readiness_report.json` artifacts to the
easter3 and ymd2ord migration lanes, closing the gap where only payment-ledger
had explicit readiness packaging. Absence of a readiness report must never read
as either readiness or non-readiness; these artifacts make the lane-local trust
boundary explicit and digest-bound.

## Schema/generator generalization decision (recommended option taken)

The payment-ledger generator (`generate_payment_readiness_report.py`) is
byte-pinned consumer-side: mumei-audit-consumer-pilot vendors its output
byte-for-byte and pins the schema string `mumei-demo.payment-readiness/v0`.
Generalizing that script in place — even additively — risks churn on a pinned
artifact and forces a consumer re-vendor for zero consumer benefit.

The recommended and implemented path: a separate lane-generic generator
`generate_migration_readiness_report.py` with schema
`mumei-demo.migration-readiness/v0`, re-deriving the readiness semantics against
these lanes' evidence rather than blind-copying. Payment-ledger bytes, schema,
and behavior are untouched — verified by `test_payment_lane_untouched` running
the payment `--check` in the migration test suite.

Semantic differences that are deliberate, not drift:

1. **`assumed` classification.** easter3 carries 3 assumed rows (R1/R3/R7) and
   ymd2ord 1 (R1) — finite-observation-backed modeling premises the payment
   lane never had. The payment classification vocabulary
   {formalized, unformalized, rejected, needs_review} would have classified
   these lanes' rows as unclassified → permanently not_ready for a structural
   reason unrelated to honesty. `assumed` joins the explicit classification
   set and surfaces in `assumed_modeling_premises` with the honest note:
   backed at most by finite observation, never by proof.

2. **Rejected-row mirror tolerance.** Payment's structural crosscheck flags
   ANY traceability row mirroring a rejected requirement as "unexpected
   structural presence". easter3/ymd2ord traceability mirrors every row
   including rejected ones — the files declare "statuses mirror
   requirements.json exactly". A consistent rejected mirror is additive
   completeness, not drift. What stays fail-closed is INCONSISTENCY: any
   status/text disagreement between mirror and requirements.json. Blind-copying
   the payment rule would have made honest lanes permanently not_ready.

3. **Lane-specific input layout.** ymd2ord validates through the post-epoch
   reqlinked artifact (`spec_validation_after_epoch_refinement_reqlinked.json`),
   not `spec_validation_current_reqlinked.json`. The per-lane input config makes
   the difference explicit rather than pretending uniformity.

## The root-link cascade — what adding one pin forced

easter3/ymd2ord traceability files lacked the `requirements_sha256` root-link
pin payment carries. Without it, editing requirements.json would leave stale
traceability undetected — exactly the laundering the chain exists to prevent.
Adding the pin (one additive line per file, zero formatting churn) cascaded
through the digest chain, which is the chain working as designed:

```
traceability bytes change
  → reqlinked validation pin on traceability stale
    → regenerate_reqlinked_validation (fresh solver re-measurement, no hand edits)
      → refinement candidates pin on validation stale
        → regenerate_refinement_candidates
          → decision packet digest_bound_references stale
            → generate_decision_packets + integrate_decision_packet_edges
              → pack.json base entries (traceability/candidates) re-pinned mechanically
                → readiness reports generated last, pinning the settled chain
```

Judgment call documented: the candidates and traceability pack entries are
re-pinned mechanically in this PR — no regeneration tool owns those entries
today (unlike reqlinked validation and decision packets, which re-pin their
own). The re-pin is mechanical digest rebinding of content_identity edges, not
evidence fabrication; the semantic chain validation lives in the readiness
generator and the consumer rechecks. A follow-up could teach
generate_refinement_candidates to re-pin its own pack entry the way
generate_reqlinked_validation does.

## Boundary preservation

- `ready_for_human_review` means reviewer-ready packaging ONLY: inputs resolve
  digest-exact and every requirement carries explicit classification. Never
  approval, correctness, production adequacy, or business adequacy.
- open business decisions stay visible as open (`open_business_decisions`);
  every needs_review row must appear — a test asserts exact-set equality
  against requirements.json so rows cannot be hidden to look cleaner.
- unformalized rows surface as modeling limitations, distinct from business
  decisions.
- mutation evidence is separation-power observation only; insensitive
  (accepted) controls surface as cautions with the explicit text "never
  correctness evidence".
- finite host observations are bounded; `semantic_equivalence` is pinned to
  the string `not_established — finite observations never upgrade to semantic
  equivalence`.
- approval vocabulary in the readiness surface is rejected by test
  (`test_no_approval_shaped_vocabulary_in_readiness`).

## Negative test coverage (56 tests)

- missing input (both lanes) → not_established
- malformed input (4 artifact classes × both lanes, parametric) → not_established
- stale chain: candidates pin drift, traceability root-link drift, missing root
  pin → not_ready
- unclassified status (approval-shaped `approved` status) with full chain
  repair → not_ready through the classification path, not masked by chain
  failures (non-vacuous isolation via `repair_chain_pins`)
- status divergence between requirements and mirror with chain repair →
  structural detection
- open-decision hiding is impossible by exact-set assertion; unformalized and
  assumed rows asserted visible
- insensitive mutation controls: caution text present, correctness claim absent;
  fixture non-vacuity anchored (both lanes have insensitive controls)
- deterministic byte reproduction, --check clean, tampered copy detected
- positive controls: both lanes validate clean end-to-end as
  ready_for_human_review; payment --check stays green; payment schema not
  reused; payment lane absent from the migration generator

## What this never establishes

Approval, correctness, adequacy, semantic equivalence, production readiness,
or any human decision. The reports are deterministic packaging over
producer-declared artifacts — consumer-side independent verification remains
the consumer-pilot lanes' job, and nothing here weakens what those lanes
re-check.
