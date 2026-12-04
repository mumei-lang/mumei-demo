# LLM-written contract mutation survival — first bounded measurement (2026-12-03)

> **CORRECTION (2026-12-04, added in mumei-demo#553): the "no survival separation
> observed" conclusion of this document is not reliable evidence.** The verdict
> parser used for this measurement expects verifier status `"verified"`, but the
> verifier emits `"success"` for a surviving mutant — any survivor would have been
> classified as `invalid`, not `survived`. The recorded kills remain real kills,
> but the invalid counts (5 mutants) may include misclassified survivors, so the
> absence of survival in every bucket cannot be trusted. Corrected measurement:
> [2026-12-04-defect-directed-mutation-sensitivity.md](2026-12-04-defect-directed-mutation-sensitivity.md).
> `corrected_by: mumei-demo#553` — machine-readable caveat: treat every
> `survived: 0` aggregate in `proofs/mutation-survival/llm-contract-survival.json`
> as not_established rather than evidence of absence.


Report-only measurement for [mumei-demo#512](https://github.com/mumei-lang/mumei-demo/issues/512).
The mutation harness (`scripts/run_mutation_control.py`) previously covered reference
contracts only. `scripts/measure_llm_contract_mutation_survival.py` parameterizes the
measurement by contract source: LLM-written contracts from the digest-pinned benchmark
outcomes (`proofs/results/llm-contract-openai__gpt-6-luna.json`, sha256 recorded in the
artifact, never recomputed or re-judged) are placed on the reference port bodies, the
bodies are mutated with the same first-order operator set, and survival is measured
with the real mumei verifier.

## Result: no survival separation observed in this bounded slice

| outcome bucket | cases | mutants killed | mutants survived | invalid/timeout | mean score |
|---|---|---|---|---|---|
| both_right | 2 | 6 | 0 | 0 | 1.0 |
| false_acceptance | 2 | 6 | 0 | 3 | 1.0 |
| false_positive | 2 | 9 | 0 | 0 | 1.0 |
| inconclusive | 2 | 7 | 0 | 2 | 1.0 |

**Every measured mutant was killed in every outcome bucket — including the two
false-acceptance cases.** The honest reading is negative, not positive:

1. Mutation survival does **not** separate false-acceptance contracts from both-right
   contracts in this slice. A contract weak enough to accept the planted defect can
   still refute every first-order mutant of the *fixed* body, because defect acceptance
   and mutant survival are different weakness shapes: the false acceptances in this
   corpus arise from omissions around the specific defect path, while the mutants probe
   operator-level perturbations elsewhere in the body.
2. This measurement therefore cannot yet serve as a false-acceptance discriminator —
   and this report does not tune thresholds, mutate harder, or chase acceptance rates
   to manufacture separation. Slice size (8 cases, at most 6 mutants per case,
   60s verify timeout) is an explicit coverage limit, not a clean bill.
3. Three cases had invalid mutants (type errors or timeouts — five mutants in total),
   and two cases hit the per-case mutation cap; both kinds of incomplete coverage are
   recorded per case and invalid mutants count in neither the killed nor survived pool.

## Controls and boundaries

- Vacuity-control outcomes remain visible per case in the artifact
  (`vacuity_control` field) and stay distinct from survival rows.
- Weak/strong contract controls: the reference-contract mutation results in
  `proofs/MUTATION.md` are untouched; this measurement is additive and separate.
- Malformed benchmark input, missing contract source, missing reference ports, and
  all-invalid mutation coverage are explicit `not_established`, never clean
  (see the artifact `reason` fields and the negative-control tests).
- No outcome label was rewritten; the benchmark digest pins the input.
- Finite mutation survival is contract-sensitivity evidence only. It is not semantic
  equivalence, business adequacy, extraction fidelity, or proof of correctness, and
  it is not a gate.

## Follow-ups (not done here, out of scope for this slice)

- Wider coverage: full 71-case corpus and full mutant sets, runtime permitting.
- Defect-directed mutants: operators targeted at the defect region rather than
  first-order operator swaps may discriminate where generic mutants cannot — but any
  such extension must be pre-registered, not tuned against known false acceptances.
- Per-mechanism kill attribution for LLM-contract rows.
