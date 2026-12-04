# Defect-directed mutation sensitivity of LLM-written contracts (2026-12-04)

Report-only measurement for [mumei-demo#549](https://github.com/mumei-lang/mumei-demo/issues/549).
Operators, cohort, caps and timeouts were pre-registered in
[2026-12-04-defect-directed-mutation-preregistration.md](2026-12-04-defect-directed-mutation-preregistration.md)
**before any bucket-separation evaluation** — the pre-registration commit precedes
the measurement commit in this PR's history. Artifact:
`proofs/mutation-survival/defect-directed-sensitivity.json` (report-only;
regenerate with `python3 scripts/measure_defect_directed_mutation.py --mumei-bin <path-to-mumei> --output proofs/mutation-survival/defect-directed-sensitivity.json`).

## Result: no aggregate separation — one per-mechanism hypothesis survives scrutiny

| outcome bucket | cases | measured | killed | survived | invalid | mean score |
|---|---|---|---|---|---|---|
| both_right | 10 | 9 | 23 | 9 | 0 | 0.80 |
| false_acceptance | 5 | 5 | 5 | 10 | 0 | 0.46 |
| false_positive | 5 | 4 | 21 | 0 | 0 | 1.00 |
| inconclusive | 5 | 1 | 4 | 0 | 0 | 1.00 |

The aggregate does **not** separate: false-acceptance contracts score lower on
average, but both_right cases include GO02-D03 at 0.00, GO02-D01 at 0.67 and
GO03-D06 at 0.50 — survival is not false-acceptance-specific. `boundary-decrement`
and `zero-inject` survivors appear in both buckets; those operators do not
discriminate. This report does not tune operators or mutate harder to manufacture
separation.

### Per-mechanism attribution (killed/survived/invalid)

| operator | both_right | false_acceptance | false_positive | inconclusive |
|---|---|---|---|---|
| guard-drop-disjunct | 0/0/0 | 0/2/0 | 4/0/0 | 0/0/0 |
| guard-drop-conjunct | 0/0/0 | 0/2/0 | 0/0/0 | 0/0/0 |
| boundary-decrement | 19/7/0 | 3/5/0 | 12/0/0 | 4/0/0 |
| zero-inject | 4/2/0 | 2/1/0 | 5/0/0 | 0/0/0 |

Every guard-drop survivor in the measured cohort is in a false-acceptance case
(PY03-D05 ×2, TS03-D09 ×2), and every guard-drop mutant in false_positive cases
was killed. Guard-drop mutants are only derivable where the port body has simple
comparison chains, so many cases contribute no rows — cohort coverage is honest
about this. This is a **hypothesis, not a conclusion**: 4 surviving instances in
5 false-acceptance cases and a 10-case both_right sample with zero derivable
guard-drop mutants in the surviving positions is far too small to generalize.

### Reading the false-acceptance detail

- PY03-D05 (0.00) and TS03-D09 (0.29): guard-drop mutants — which delete exactly
  the validation branch whose omission is the planted defect shape — survive
  under the LLM contract. Weakness-by-omission is observable here.
- SOL03-D02 and TS03-D05 (both 1.00): the contracts refute every derivable
  mutant. False acceptance in these cases arises from a shape the pre-registered
  operators do not probe; widening operators to chase them would violate the
  no-tuning commitment, so this stays a stated coverage limitation.

### Verdict-parsing correction — affects the first measurement

The verifier's success status is `"success"`, not `"verified"`. The first-order
harness's verdict parser expects `"verified"`, so any surviving mutant in
`#512/#513` would have been classified as invalid rather than survived. The
first measurement's kills remain real kills, but its invalid counts (5 mutants)
may include misclassified survivors — its "no survival in any bucket" claim is
therefore not reliable evidence of absence. This measurement uses corrected
parsing (`verify_text_correct`), validated against real verifier output for both
kill and survival shapes.

### Coverage limits (explicit, never clean)

- cohort: 25 of 71 cases — false_acceptance complete (5/5), both_right 10/49,
  false_positive 5/12, inconclusive 5/5 (complete bucket), all by sorted id, never outcome-informed;
- several cases (GO03-D07, SOL01-D06) yield no defect-directed mutants — recorded
  `not_established`, never counted as kills;
- rust-port cases produce only invalid mutants (type errors) — invalid rows are
  in neither denominator;
- no case hit the 24-mutant cap; the cap exists but was never active.

## Go/no-go recommendation

**Conditional go for an independent validation slice — not a generator change.**
The guard-drop survival pattern is the first observed signal that defect-directed
mutation evidence can expose weakness-by-omission in LLM-written contracts. Before
any use, it needs a separate pre-registered validation slice: full-cohort
guard-drop coverage (all 71 cases), equivalent-mutant auditing of surviving rows
(some survivors may be contract-equivalent mutants, which is contract-insensitivity
evidence rather than contract weakness), and a fixed decision rule registered in
advance. Aggregate mutation score should **not** be used as a false-acceptance
discriminator — the overlap is real.

## Boundaries

Sensitivity evidence only — never semantic equivalence, correctness, extraction
fidelity, business adequacy, or a CI gate. Benchmark outcome labels are
digest-pinned inputs, never re-judged. Vacuity controls remain visible per case
in the artifact. No outcome label, operator, threshold, timeout, or case selection
was adjusted after seeing separation.
