# Loop-body equivalence probe extension

2026-11-30. Extends the mumei-proven equivalent-mutant exclusion (#395, struct extension #401) to loop bodies. The #395/#401 probe embedded both bodies as parenthesized expressions — but statement sequences (`let`/`while` chunks) are not valid mumei expressions, so every loop-case probe failed with a syntax error and fell through unprobed.

## Method

Statement sequences are split at top-level semicolons and re-emitted as sequential chunks inside the probe body: original statements run first and their final value is captured (`let probe_original_result = …`), then mutated statements re-run with fresh `let` bindings — re-declaration of the same names is legal shadowing in mumei bodies, verified empirically — and the two results are compared. Everything else is unchanged: exclusion remains **proof-only**, any unproven probe falls through to the kill check.

## Effect measurement

The 6 cases with statement-sequence bodies (PY02-D05, SOL01-D01, SOL02-D02, SOL03-D05, TS01-D12, TS03-D05) re-run with the artifact-pinned verifier (`6ab07bb4`) and merged via `--only`:

| metric | before | after |
|---|---:|---:|
| killed | 156 | **156** (invariant exact) |
| survived | 164 | 161 |
| proven-equivalent | 21 | **24** |
| score | 156/320 (48.7%) | 156/317 (49.2%) |

Newly proven-equivalent: TS01-D12 `>`→`>=` (×2) and TS03-D05 `<`→`<=` — again exactly the clamp-boundary mutants the independent oracle classification in #387 predicted (`<`/`<=` where both branches agree at equality), a third exact cross-validation of the two independent mechanisms.

## Honest limitations

- **Loop proofs depend on invariant strength.** PY02-D05's hand-argued equivalent (`daily[i] > threshold`→`>=`, where both branches add the same value at equality) still does not prove: the committed invariants only bound the accumulator (`extra >= …`), they do not characterize it exactly, so the post-loop equality `probe_original_result == probe_mutated_result` is out of reach. Closing this needs exact sum-characterizing invariants — now expressible via the #1566 `sum` builtin, but synthesizing them inside the probe is a research step, not a mechanical one. This residue is documented, not hidden: those mutants stay in the scored pool.
- Statement splitting is syntactic (brace-depth scanning); unusual shapes yield no probe and fall through.
