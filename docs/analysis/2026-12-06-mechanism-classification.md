# Mechanism classification: residual false acceptance and both_right regression (2026-12-06)

Docs-only analysis of the vendored multi-round artifacts
([measurement](2026-12-06-multiround-prompt-comparison.md), mumei-demo#773).
No new LLM measurement. Every classification below cites the replication-run
artifacts pinned in that doc; inference vs direct evidence is marked per row.

## 1. Residual false acceptance in the strengthened arm (replication)

| case | rounds fa | requires | mechanism classification |
| --- | --- | --- | --- |
| PY03-D05 | 5/5 | boundary-only (`offset >= 0 && limit >= 0`) or `true` | **implication-shifted domain exclusion** — direct evidence: the ensures conditionalizes correctness (`(offset >= 0 && limit >= 0) => …` / `offset <= n && …` antecedents), so the defect region is vacuous even when requires does not shrink it |
| PY04-D10 | 2/5 | `true` | **guarded-ensures exclusion** — direct evidence: `(ttl_seconds > 0) => …` is the entire contract; outside the guard nothing is constrained |
| SOL03-D02 | 3/5 | `true` | **param-param guarded exclusion** — `rpt >= paid` antecedent; the guard relation is between two parameters, structurally invisible to the constant-bound lint (documented boundary) |

**Mechanism synthesis (inference, consistent across all rows)**: the
anti-shrinking guidance successfully stopped requires-side shrinking — but
the same exclusion pressure relocated into the ensures antecedents. The
contract no longer excludes inputs up front; it conditionalizes the promise
instead, and the defect region survives as vacuous coverage. This is the
same weakness in a new syntactic position, which is why raw false acceptance
fell (fewer inputs reach vacuity cheaply) but did not reach ≤ 1/71.

## 2. both_right regression cases (replication, arm A both_right → arm B not)

Direct evidence from fixed-side verifier diagnostics in the artifacts:

| mechanism class | cases | evidence |
| --- | --- | --- |
| **callee-precondition failure** — `requires: true` strips caller guarantees, so the fixed body's internal calls can no longer establish the callee's precondition ("Call to 'pick': precondition (requires) not satisfied at call site") | GO02-D01, GO02-D02?, RS01-D05, RS03-D01, TS03-D05, SOL01-D07? — the five confirmed by diagnostics: GO02-D01, RS01-D05, RS03-D01, TS03-D05 (+TS02-D05-adjacent rows) | direct: diagnostic message verbatim in artifact rows |
| **over-specified / mis-encoded ensures** — "Postcondition (ensures) is not satisfied" with constraints stricter or different from the requirement (e.g. TS02-D05's `now / 86400 == created_at / 86400` encoding) | TS02-D05, TS01-D01, PY01-D08, SOL02-D11 | direct: diagnostic message; the mis-encoding claim is inference from the ensures text |
| **nonlinear arithmetic encoding** — RS03-D01's requires became `row * cols + col < rows * cols`, multiplying variables | RS03-D01 (overlaps class 1) | inference from contract text; solver-hardness claim is inference, not measured |

Regression-count reflection: the pre-registered guardrail (mean regression
≤ 2) broke at 2.6. The dominant mechanism is the first class — it is not
over-constraint of inputs but a **verification-structure consequence**: the
guidance told the model not to assume what callers guarantee, so callee
preconditions lost their discharge path. The cost is real (fixed-side
provability) but its mechanism is compositional, not semantic.

## 3. Intervention candidates and expected guardrail impact

Ordered by expected value; each needs its own pre-registered round — none is
adopted here.

1. **lint extension to implication-shifted exclusion** — flag ensures whose
   correctness-relevant clauses sit only inside implication antecedents that
   exclude input regions the requirement does not. Guardrail impact: none —
   it is inspection, not generation. Does not move raw fa, moves only the
   secondary metric; does not fix generation.
2. **prompt refinement round 2** — keep anti-shrinking guidance but add:
   correctness promises must not be conditionalized away for inputs the
   requirement covers, AND callee-precondition discharge requires the
   requires clause to carry the guarantees callers actually have under the
   requirement (frame requires as requirement-derived, not invented).
   Guardrail impact: directly targets regression class 1 — the expected
   both_right cost should shrink; risk of re-opening requires-side shrinking
   is real and must be measured, never assumed.
3. **mutation operators for antecedent-vacuity** — negative-control mutants
   that break behavior inside the antecedent-excluded region; a contract
   whose ensures only conditionalizes cannot kill them, making the vacuity
   mechanically visible. Guardrail impact: none (measurement machinery).
4. **nonlinear-encoding lint** — flag contracts whose requires/ensures
   multiply two input variables, as solver-hardness risk evidence.
   Guardrail impact: none directly; paired with candidate 2 it separates
   encoding-cost from specification-cost in future rounds.

Recommended next step: candidate 2 as the next pre-registered prompt round
(same N = 5 two-arm design), with candidate 3 built first so the round
measures antecedent-vacuity discrimination at the same time.
