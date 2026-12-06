# Pre-registration: prompt round 2 — refined anti-shrinking guidance with requirement-derived requires framing (2026-12-06)

Status: PRE-REGISTERED before implementation and before any measurement of
this round. Content frozen at merge; amendments apply to future rounds only.

## Rationale (fixed before measurement)

The multi-round comparison (#773) established: the first anti-shrinking
prompt reduces raw false acceptance (mean 3.8 → 2.0/71, replication interval
[1.2, 2.4]) but breaks the both_right guardrail (regression 2.6 > 2). The
mechanism classification (#775) attributed both effects:

- residual fa: implication-shifted domain exclusion — exclusion pressure
  relocated from `requires` into ensures antecedents
- regression: callee-precondition failure — `requires: true` strips caller
  guarantees, so fixed-body internal calls cannot discharge callee
  preconditions; the cost is compositional, not semantic over-constraint

Round 2 tests whether a refined prompt can hold the fa reduction while
removing the compositional regression.

## Arm definitions (fixed)

- Arm A (control): the strengthened round-1 prompt exactly as measured in
  #773 — content hash `e372d5f9471d9762`. Unchanged bytes.
- Arm B (intervention): arm A text plus exactly two additions:
  1. Correctness promises must not be conditionalized away for inputs the
     requirement covers: an `ensures` implication whose antecedent excludes
     inputs the written requirement does not itself exclude is the same
     defect as a shrinking `requires`, in a different position.
  2. `requires` must carry exactly the guarantees the requirement itself
     states callers have — requirement-derived, never invented, never
     narrower, and never broader than the requirement. When the requirement
     is silent, `requires` is `true`, and the contract must still be written
     so that the implementation's own internal calls can be verified.

The exact final prompt text is part of the implementation PR and is hashed;
the hash is recorded in the results doc. No other prompt component changes.

## Procedure (fixed — identical to #768 unless stated)

- N = 5 rounds per arm, interleaved ABABABABAB, arm A first within each
  round, arms concurrent within a round, never across rounds.
- Same 71-case corpus, same harness, same verifier, same model
  (`openai/gpt-6-luna` via OpenRouter, temperature 0).
- One disclosed retry per case-round for infra failure only; non-convergence
  is honest `not_measured`, never silent exclusion.
- Primary statistic: bootstrap percentile interval (10,000 resamples, seed 0)
  over round-paired differences of raw false acceptance.
- Guardrail: mean both_right regression ≤ 2 cases vs arm A baseline —
  unchanged from #773 so rounds are comparable.
- New secondary measurement, fixed here before measurement: the
  antecedent-vacuity mutation discriminator (#777) is run offline against
  each round's generated contracts, and per-arm vacuity-mutant survival is
  reported as mechanistic evidence for whether implication-shifted exclusion
  moved — never as a substitute for the primary outcome.

## Reading rules (fixed)

1. Primary question: does arm B reduce raw fa below arm A with interval
   excluding 0, AND hold the guardrail — that is success.
2. fa reduction with guardrail broken again: MIXED, same as #773 — the
   compositional cost hypothesis is wrong or the fix insufficient.
3. No fa reduction with guardrail held: the refinement removed the mechanism
   that made round 1 work — also informative, reported as-is.
4. Neither: inconclusive, no further prompt rounds without a new mechanism
   hypothesis.

Measurement starts only after this pre-registration merges. No procedure
changes once the first run starts.
