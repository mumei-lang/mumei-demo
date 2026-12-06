# Pre-registration: negative-domain mutation operators (design only)

Date: 2026-12-06
Status: **pre-registered design — implementation is a follow-up round, not
this document**. Written before any implementation or measurement so the
operators can never be tuned against known outcomes.

## Motivation

The defect-directed mutation slice
([2026-12-04-defect-directed-mutation-sensitivity.md](2026-12-04-defect-directed-mutation-sensitivity.md),
superseded cohort coverage in
[2026-12-06-defect-directed-mutation-sensitivity-remeasurement.md](2026-12-06-defect-directed-mutation-sensitivity-remeasurement.md))
measures within-domain contract sensitivity: mutations perturb the function
body inside the contracted input region. The false-acceptance root-cause
analysis
([2026-12-06-false-acceptance-rootcause.md](2026-12-06-false-acceptance-rootcause.md))
showed the recurring blind spot is the complement: behavior OUTSIDE the
domain the contract chooses to cover. A mutation family measuring that
blind spot does not exist.

## Operator family (pre-registered, fixed before implementation)

Boundary-validation mutations, applied to the fixed reference ports only:

1. **drop-lower-bound**: remove a `>=`/`>` lower-bound validation branch
   (e.g. negative-input rejection) from the reference port body.
2. **drop-upper-bound**: remove a `<=`/`<` upper-bound validation branch.
3. **widen-bound**: relax a numeric bound constant by one unit
   (`<= 100` to `<= 101`).
4. **drop-rejection-path**: remove an explicit error/rejection return for
   out-of-domain input, falling through to the happy path.

Operators are applied only where the reference body textually contains a
matching validation structure; cases without the structure are skipped and
counted as inapplicable, never as killed or survived.

## Measurement semantics (fixed before implementation)

- A mutant is **killed** when verification of the mutated port against the
  digest-pinned contract fails; **survived** when it verifies; **invalid**
  on extraction/timeout/operational error, counted in neither denominator.
- Cohorts: the same four benchmark outcome buckets as the original slice
  (both_right / false_acceptance / false_positive / inconclusive), same
  digest-pinned outcome labels as input, never recomputed.
- Hypothesis registered in advance: contracts with domain-shrinking
  evidence rows should show LOWER kill rates for boundary mutations in the
  excluded region than contracts without such rows. If observed, this is
  finite sensitivity evidence for the evidence rows' discriminating power;
  if not observed, the rows' consumer value is weaker than the negative
  control suggests — either outcome is reportable, neither is a failure.
- Same honesty vocabulary as the original slice: finite mutation survival
  is contract-sensitivity evidence only — never semantic equivalence,
  correctness, extraction fidelity, business adequacy, or a CI gate.

## Non-goals

- no implementation in this round; no measurement numbers exist or are
  implied here
- no changes to the original first-order or defect-directed slices — this
  is an additive family, superseding nothing
- no prompt/generation changes — out of scope, as established
