# Pre-registration: defect-directed mutation operators (#549)

**Committed before any bucket-separation evaluation.** This document fixes the
operator set, cohort selection, caps, and timeouts in advance. None of these
parameters were tuned against known false-acceptance labels; they are derived
from the benchmark defect taxonomy (`specimens/*/*/DEFECTS.json` categories and
CWE tags) and the token-level structure of the reference port bodies.

## Operator design — taxonomy-mapped

The first-order operators in `run_mutation_control.py` (relational strength
swap, equality flip, `&&`/`||` flip, `+`/`-` swap, constant +1) probe generic
operator-level perturbations. The false-acceptance defects in the benchmark
taxonomy are dominated by *omission* shapes: missing-precondition (CWE-20),
out-of-bounds from unvalidated indices (CWE-129/125), off-by-one (CWE-193),
integer-underflow (CWE-191), division-by-zero (CWE-369). The defect-directed
operators are therefore omission- and boundary-shaped, not operator-swap-shaped:

| id | operator | transform | taxonomy source |
|---|---|---|---|
| D1 | `guard-drop-disjunct` | `A \|\| B` → `A` and → `B` (each simple-comparison disjunct dropped once) | missing-precondition CWE-20, out-of-bounds CWE-129: the planted defects are missing validation branches; dropping a guard disjunct is exactly weakness-by-omission in the implementation direction |
| D2 | `guard-drop-conjunct` | `A && B` → `A` and → `B` | missing-authentication/authorization CWE-306/862: conjunctive guard omission |
| D3 | `boundary-decrement` | integer constants −1 | off-by-one CWE-193 in the direction first-order (+1) does not probe |
| D4 | `zero-inject` | integer constants → 0 | division-by-zero CWE-369, boundary-collapse: zero is the canonical boundary value in the taxonomy |

Operator constraints (pre-registered):
- operands of guard-drop must be simple comparisons (`x <op> y` with scalar
  operands) — composite expressions are never rewritten; if no match exists,
  the operator yields no mutant and that is recorded as incomplete coverage,
  never as a kill;
- proof annotations (`//` comments, `=>`, `->` regions) and error-payload
  constants are excluded, same as first-order;
- no-op and duplicate mutants are dropped.

## Cohort selection — pre-registered, denominator-visible

- **every** false-acceptance case in the digest-pinned benchmark (5 cases —
  small enough for complete coverage, and they are the measurement target);
- both_right: deterministic sample of the first 10 sorted ids;
- false_positive: deterministic sample of the first 5 sorted ids;
- inconclusive: every case (5–6, small bucket).
- Selection is by sorted id within bucket — never by whether a case is known
  to separate. Coverage shortfall vs the full 71-case corpus is explicit in
  the report.

## Caps and timeouts — pre-registered

- per-case mutant cap: 24 (defect-directed operators yield fewer mutants than
  first-order; the cap exists for pathological bodies, and hitting it is
  recorded as truncated coverage);
- verify timeout: 30s per mutant (first-order measurement used 60s; ports are
  small and 30s is generous — fixed in advance, not tuned);
- parallel verification workers: 8 (runtime only, no measurement semantics);
- invalid/timeout mutants count in neither killed nor survived denominators.

## Honest-result commitment

If no separation appears, the report says so and does not mutate harder. If
separation appears, the recommendation is an independent validation slice —
never a generator change in this PR. The measurement is sensitivity evidence
only: never semantic equivalence, correctness, extraction fidelity, business
adequacy, or a CI gate.
