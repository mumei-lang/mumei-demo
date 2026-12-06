# Domain-shrinking evidence lint: implementation and first measurement

Date: 2026-12-06
Implements the mitigation design of
[2026-12-06-false-acceptance-rootcause.md](2026-12-06-false-acceptance-rootcause.md):
consumer-visible evidence rows for domain-shrinking contract structures in the
contract bench harness.

## What was built

`port_fidelity.domain_shrinking_evidence(requires, ensures)` — conservative
syntactic evidence extraction, two kinds:

- `domain_shrinking_precondition`: numeric parameter bounds in `requires`
  (forward `x >= 0` and reversed `0 < x` forms), with the excluded input
  region spelled out and `rejection_specified_in_ensures` recording whether
  an implication of the shape `guard => !result.ok` covers the parameter.
  A leading `!result.ok || …` disjunction is partial correctness and never
  counts as rejection specification — that distinction was the one soundness
  fix during development, caught by the negative control.
- `guarded_ensures_exclusion`: ensures conjuncts `(guard) => consequence`
  constrain outcomes only inside the guard; rows record the unconstrained
  complement and whether the consequence is positive `result.ok`.

Emission is additive: `apply_contract_fidelity_gate` attaches
`out["domain_evidence"]` alongside the existing `contract_lint_findings`.
**The gate itself is unchanged** — gate decisions key only on the original
lint findings and vacuity exactly as before; evidence rows are never gate
inputs, and pinned historical results validate byte-identically
(`--check`: 71 cases, 0 problems). Absence of rows in older artifacts is
honest absence, not zero.

## Negative control on pinned outcomes

Every buggy-proven row of the six dominant false-acceptance cases in the
pinned 2026-12-06 outcomes is flagged: **11/11 false-acceptance rows across
all three runs are consumer-rejectable via the evidence rows** (per-run
4/4, 4/4, 3/3). Test `test_negative_control_pinned_false_acceptance_rows_all_flag`
pins this.

**Circularity caveat, stated plainly**: the extractor was designed against
these same six cases. The negative control confirms mechanism capture, not
predictive power. Honest validation requires the next re-measurement with
fresh generation samples — if future false acceptance rows are also flagged
at high rate, the evidence rows are doing consumer work; if not, new
weakness structures exist and must be analyzed on their own evidence.

## The exit-criterion interpretation problem (explicit)

The roadmap exit target is false acceptance ≤1/71. The lint does NOT
strengthen contracts and does NOT change verifier outcomes — false
acceptance as measured may be unchanged by this work. What changes is
consumer power: a consumer reading the evidence rows can reject 11/11 of
the current false-acceptance evidence instead of accepting it. Whether the
exit criterion means "raw false acceptance ≤1/71" or "false acceptance
surviving consumer-visible evidence review ≤1/71" is a roadmap-level
question this document does not decide; the honest recording is that these
are different targets and the first is generation-quality-bound, not
verifier-bound. The secondary metric for the next re-measurement is:
**consumer-rejectable false acceptance rate** — count of buggy-proven rows
flagged by domain evidence, reported alongside raw false acceptance, never
merged into it.

## Known extractor limits (honest absence)

- param-to-param bounds (`rpt >= paid` in SOL03-D02) are invisible; rows for
  that case flag through its other numeric bounds. Arithmetic expression
  bounds (`page * per_page < n`) are likewise invisible.
- all extraction is syntactic; a sufficiently unusual contract shape
  produces no rows, which reads as absence — never as evidence of strength.

## Raw artifact digest pins

- `proofs/results/llm-contract-openai__gpt-6-luna.json`:
  `4a1ab7f39ea0e8632dc61d8da00d24af6eb6296dca34f6be2d1b8654355fbd50`
  (secondary-metric derivation input; recomputable by any consumer)
