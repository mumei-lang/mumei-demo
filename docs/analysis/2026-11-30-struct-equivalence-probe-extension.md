# Struct-return equivalence probe extension

2026-11-30. Extends the mumei-proven equivalent-mutant exclusion from [#395](https://github.com/mumei-lang/mumei-demo/pull/395) to struct-returning atoms. The #395 probe compared bodies with bare `==`, which mumei cannot decide for struct values, so every struct-returning mutant fell through to the kill check unprobed. The exclusion was explicitly a lower bound; this change closes most of that gap.

## Method

The probe atom now compares struct results field by field: the mutated and original bodies are bound to locals and each scalar field is compared with `==` (`probe_original.ok == probe_mutated.ok && probe_original.value == probe_mutated.value` for `Parsed`). Field types are read from the struct declaration in the port prelude. Structs with non-scalar fields (nested structs, arrays) or no declaration in scope yield no probe and fall through, exactly like any other unproven probe. The honesty invariant is unchanged: **exclusion is proof-only** — mumei itself must verify the probe's `ensures: result == true` over the whole requires domain, and anything short of a proof (refuted, inconclusive, unsupported) falls through to the normal kill check.

## Effect measurement

All 30 struct-returning cases with mutants were re-run with the identical verifier build the committed artifact was recorded with (`6ab07bb4`, matching the artifact's pin discipline) and merged via `--only`:

| metric | before | after |
|---|---:|---:|
| mutants | 341 | 341 |
| killed | 156 | **156** |
| survived | 168 | 164 |
| proven-equivalent (excluded) | 17 | **21** |
| score | 156/324 (48.1%) | 156/320 (48.7%) |

The conservation invariant holds exactly: **killed count unchanged at 156** — no killable mutant is hidden by exclusion, because exclusion requires a proof and everything else stays in the pool.

The four newly proven-equivalent mutants:

| case | mutation | why equivalent |
|---|---|---|
| PY02-D08 | `hours * 60` → `* 61` in the reject guard | `hours * 61 + minutes <= 0` and `hours * 60 + minutes <= 0` coincide for non-negative inputs |
| PY03-D05 | `offset > n` → `>=` | both branches agree at `offset == n` |
| RS01-D03 | `>` → `>=` at the clamp | both branches agree at equality |
| RS01-D06 | `>` → `>=` at the clamp | both branches agree at equality |

## Cross-validation with the independent classification

These four are exactly the mutants the independent output-equivalence-oracle classification in `2026-11-30-cross-language-survivor-classification.md` (#387) flagged as true equivalents in this group — including both Python `matched` rows the oracle found. Two independent mechanisms (the fidelity gate's solver output-compare oracle and the mumei probe proof) agree on the same set, strengthening confidence in both. Remaining oracle-`matched` mutants the probe does not yet prove are loop-body cases (the probe embeds loop bodies as expressions; solver support there is partial) — the exclusion is still a lower bound, now a tighter one.

## Notes

- Scalar-returning probes are unchanged in shape and coverage.
- `run_mutation_control.py --check` passes; `proofs/REGRESSION.md` regenerated (156/320, 49%).
