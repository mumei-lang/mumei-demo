# Requirement-linked validation regeneration — mumei-demo#521

Date: 2026-12-04. Scope: evidence-completeness integration for the real migration
lanes. This document records why the integration is additive regeneration rather
than replacement, what was regenerated, and what stays open.

## The gap

The lane validation artifacts (`spec_validation_current.json` /
`spec_validation_after_epoch_refinement.json`) were generated standalone, before
the reviewer-curated traceability artifacts existed as validation inputs. Every
atom therefore carries `traceability.status = not_linked` and no requirement
roll-up exists, even though mumei-agent's `validate-spec-artifact` has supported
`--traceability-json` roll-up since the traceability slice landed.

## Decision: additive regeneration, not replacement

The issue offered two honest options: additive artifacts with explicit provenance,
or exact replacement justified as re-measurement of unchanged bytes. This slice
implements **additive regeneration**:

- The original artifacts were emitted *contemporaneously* with the lanes they
  document — their provenance says `contemporaneous`, and that claim is about a
  moment in time. Replacing them with a December-4 regeneration wearing a
  contemporaneous label would fabricate contemporaneity; editing the provenance
  of a committed, digest-pinned artifact would rewrite the historical record the
  pack pins. Neither is acceptable, so the originals stay byte-identical.
- The reqlinked artifacts are new files (`*_reqlinked.json`) whose
  `validation_provenance.kind` is `regeneration_with_traceability`. The
  provenance block pins every input by sha256 — the spec bytes, the
  traceability artifact, and the untouched original validation artifact — so a
  consumer can verify exactly what was re-measured and confirm the original was
  not altered.
- The spec bytes did not change between original emission and regeneration; the
  only new input is the reviewer-curated traceability that was missing. Solver
  and deterministic evidence was freshly recomputed by the mumei-agent
  validation implementation (`python -m agent validate-spec-artifact`) — no
  status is hand-authored, copied from the original, or upgraded.

This is the recommended default from the issue, and it is strictly more honest
than replacement here because the originals document contemporaneity, which a
regeneration cannot reproduce.

## What regeneration produced

| lane | artifact | requirements roll-up |
| --- | --- | --- |
| easter3 | `spec_validation_current_reqlinked.json` | 3 warning, 9 not_established of 12 |
| payment-ledger | `spec_validation_current_reqlinked.json` | 9 valid, 5 not_established of 14 |
| ymd2ord | `spec_validation_after_epoch_refinement_reqlinked.json` | 5 valid, 6 not_established of 11 |

Honesty properties visible in the roll-ups:

- requirements with no linked clauses stay `not_established` — unformalized or
  assumed intent never silently passes;
- the easter3 vacuity warning is preserved exactly: all three formally linked
  requirements roll up as `warning`, matching the documented triage in
  `2026-12-03-easter3-validation-warning-triage.md` — nothing was tuned away;
- payment-ledger and ymd2ord linked requirements roll up `valid` only because
  their linked atoms genuinely validated clean — same atoms, same evidence as
  the originals, which the tests pin byte-for-byte outside the traceability
  keys;
- approval states in the roll-up are echoed from the reviewer-curated input,
  never inferred or upgraded — `needs_review`/`unreviewed` rows keep their
  state regardless of validation outcome.

## The ymd2ord before-epoch gap — permanent

The before-epoch validation artifact was a historical reconstruction run against
`/tmp/ymdwork/ymd2ord_before_reconstruction.mm` — a scratch path that was never
retained in the repository. The before-spec bytes are unrecoverable:

- reconstructing them from the validation artifact's clause text could not be
  byte-verified, so any "regeneration" would fabricate its input;
- the honest outcome is that the before-epoch validation stays `not_linked`
  forever, and the refinement-review comparison keeps its existing
  reconstruction caveats.

This is a data-retention lesson, not just a gap: any validation artifact whose
spec input is not pinned in the repository is non-regenerable evidence. Future
lanes should commit the exact spec bytes each validation epoch measured, even
for superseded epochs.

## Consumer-facing honesty

Requirement-linked validation remains **internal-consistency evidence only** —
it says nothing about approval, business adequacy, extraction fidelity,
correctness, or semantic equivalence. In the edge taxonomy it is
`content_identity` bytes plus producer-side recomputation; the pack entries
carry exactly that classification, and the consumer-pilot adoption is a separate
slice (consumer validation integration is explicitly out of scope here).

## Reproducibility

`scripts/generate_reqlinked_validation.py` regenerates all three artifacts and
repins the pack digests; `--check` verifies that committed artifacts reproduce
exactly from the pinned inputs given the sibling mumei-agent and mumei
toolchain. The output is byte-deterministic (no timestamps); evidence freshness
is bounded by the toolchain pinned in CI.
