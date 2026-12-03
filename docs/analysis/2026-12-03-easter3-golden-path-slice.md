# easter3 golden-path slice: implementation evidence and boundaries

Date: 2026-12-03
Issue: mumei-demo#489
Candidate selection: `docs/analysis/2026-12-03-replacement-second-candidate.md`

## What landed

`scenarios/real_migration_easter3/` carries the second real migration
golden-path first slice: R1-R12 requirement decomposition, a reviewed
non-vacuous contract `mumei/easter3.mm`, mutation controls M1-M7, an
evidence pack, and `scripts/check_easter3_golden_path.py` with CI-visible
tests. The contract verifies with the real `mumei` binary.

## Decisions that needed judgment, and their rationale

**One packed atom rather than two.** The host returns one
`datetime.date`; two independent atoms for month and day could not
express the cross-component invariant (March dates are 22-31, April
dates are 1-25) because neither atom's contract can reference the
other's output. Packing as `month * 100 + day` lets a single contract
carry the envelope invariant — which is the slice's only genuinely
non-vacuous spec content. The packing is recorded as deliberate
refinement R7, not as host fidelity.

**The range envelope is the spec, not the arithmetic.** The ensures
clauses say nothing about how the computus is computed; they pin the
observable contract (month in {3,4}; the day envelope). During drafting,
an incorrect day range (`result >= 22`) was rejected by Z3 with a
counterexample — the solver engagement evidence that the verification
is real, since April dates legitimately have small day numbers. The
corrected envelope verified clean, including through the non-linear
`(h/28) * (...)` epact correction.

**Exhaustive in-domain concordance.** The checker's distinctive evidence
is a full sweep: the contract arithmetic is simulated under truncated
division semantics for every year in `[1583, 4099]` and compared against
the floored host reference. Zero divergence. This is stronger than the
first golden path's finite observations, and it is *still* not host
semantic equivalence: the host domain is all integers, and the
concordance says nothing outside `[1583, 4099]`. Notably, analysis of
operand signs showed every division/modulo operand is non-negative for
all positive years — so the floored/truncated divergence risk lives
entirely in negative-year territory, which is classified out of domain
and never silently tested.

**No generated weak artifact exists.** The deterministic no-LLM audit of
the pinned `easter.py` emitted *zero* migration candidates — the
pipeline did not propose this function for migration at all. This is
recorded as extraction-difficulty provenance (the audit's evidence
boundary is extraction, not review), and there is deliberately no
`generated_weak_true_true.mm` in this fixture because there is nothing
honest to pin. If a future audit does emit a skeleton, it must enter as
provenance-only with weak true/true bytes intact.

## Mutation controls

M1-M6 are rejecting sensitivity controls over epact constants, the
golden-number divisor, boundary divisors and the weekday correction.
M7 is the explicitly classified accepted fidelity gap: widening the year
domain downward to 1000 still verifies, because the range invariants
happen to hold across positive years more broadly — the documented
validity boundary is a caller assumption the contract cannot enforce
against the host. The tests pin both directions: rejecting mutations
must break verification or host concordance, and M7 must match its
documented insensitive classification or the matrix is stale.

## What this slice did not establish

- Host semantic equivalence — nothing here claims it, at any strength.
- Business/calendrical adequacy — the computus correctness *as Easter* is
  a published-algorithm assumption, not verified content.
- Consumer re-check — the evidence pack is digest-pinned for it, but the
  independent consumer harness is the next slice's work.
- Behavior for methods 1/2, the `ValueError` path, non-integer inputs,
  or any year outside `[1583, 4099]`.
