# Mutation contract strengthening batch 2: go/rust inventory and the GO02-D01 negative result

2026-11-30. Follow-up to [2026-11-30-mutation-contract-strengthening.md](2026-11-30-mutation-contract-strengthening.md) (batch 1, PY01-D08). Task: inventory the remaining weak-contract survivors across all specimens and strengthen in one batch those whose survival is caused by contract weakness. **Result: no specimen qualified. The deliverable is the inventory plus a measured negative result.** No contract, port, or artifact changed.

## 1. Method

Survivor positions in `mutation.json` are byte offsets into the atom *body* (the contract text is never mutated). Classification requires reading the exact token at each offset — the batch-1 lesson applies: a `0` at a clamp *comparison* (`idx < 0`) is a different mutant from a `0` in the clamp *result* (`{ 0 }`), with opposite killability.

## 2. GO02-D01: strengthening experiment — measured zero kills

`percentileAt` (15/26 survivors, the largest single-case survivor count) looked like the strongest candidate: the requirement says "always reads an existing sample", yet the committed ensures only models the empty case (`n == 0 => result == 0`). Strengthening candidate faithful to the requirement:

```
ensures: (n == 0 => result == 0) && (n > 0 => (0 <= result && result < n));
```

Measured with the mutation harness machinery (mumei develop binary, exact survivor offsets re-applied):

- the strengthened contract is **proven** for the fixed body (both clauses discharged)
- survivors re-verified against the strengthened contract: **0 of 15 killed — every survivor still verifies**

Why the strengthening is vacuous against these mutants: the body clamps the index expression into `[0, n-1]` on both sides *inside the formula region the mutants hit*. All 15 survivors are:

- arithmetic/constant mutations inside the percentile formula (`+`/`-`, `100`→`101`, `99`→`100`, `1`→`2`): produce a wrong-but-in-range index because both clamps are intact. The requirement does not pin the exact percentile index, so these are **requirement-strength ceiling** — same category as the PY03 transfer family.
- relational/constant mutations at clamp *boundary comparisons* (`<`→`<=` in `idx < 0`, `0`→`1` in `idx < 0`): at the boundary value the clamped and unclamped paths return the same index, so several are **true equivalent mutants**.

Mutations of the clamp *result* constants (e.g. floor `{ 0 }` → `{ 1 }`) *are* refuted — but already under the old contract, because they violate `pick`'s precondition at the call site. The range clause adds no kill the precondition mechanism does not already deliver.

Conclusion: GO02-D01's survivor count overstates contract weakness; the case is at its requirement ceiling with an admixture of equivalent mutants.

## 3. Remaining go/rust cases: structural ceiling

The other high-survivor cases share the one-directional implication shape already classified as ceiling for the python transfer family:

| Case | Ensures shape | Why guard/ arithmetic mutants survive |
|---|---|---|
| GO01-D02 `restockHandler` (5) | `result.ok => (result.stock >= stock && ...)` | guard tightening (`<=`→`<`) rejects more inputs — vacuously satisfies any `ok => P` |
| GO01-D03 `releaseHandler` (5) | same family | same; arithmetic in success path changes amounts no requirement mentions |
| GO01-D07 `reportHandler` (5) | same family | same |
| RS01-D03 / RS01-D06 `request_transfer` (8/9) | `result.ok == false => result.spent == spent` | failure-path-only property: mutants that *succeed* differently or tighten guards never violate `!ok => Q` |
| RS02-D05 `incr` (5) | `result.ok => in-i32-range` | guard tightening refuses valid inputs; `ok => P` says nothing about refusal correctness |
| PY02-D08, PY03-D05, PY03-D01/D02/D06 | classified in batch-1 §1.2/§5 | ceiling, unchanged |

Making these killable requires asserting *when* the operation must succeed (an equality or a guard-equivalence contract), which the benchmark's one-contract/one-requirement design rules out — same conclusion as batch 1 for the transfer family.

## 4. What would actually move the score

Contract strengthening is exhausted as a lever at the current requirement set. The remaining levers, in order of measured promise:

1. **Equivalent-mutant elimination in the harness** (not the contracts): clamp-boundary mutants of the `<`/`<=` and comparison-zero form are provably equivalent for clamped arithmetic patterns. Detecting and excluding them (or reporting them separately) raises the *meaningful* kill rate without touching any specimen. This is a harness change, small-medium, and does not distort the benchmark because equivalence is machine-checkable per mutant.
2. **Requirement enrichment**: only if the benchmark requirements themselves are allowed to grow (e.g. pinning exact index/arithmetic semantics), which is a specimen-design decision, not a contract bug fix.

## 5. Honest limitations

- Per-mutant verification was exact for GO02-D01 (all 15 survivors re-run). The §3 classifications are structural readings of the ensures shape plus survivor operator patterns, verified per-case in batch 1 for the transfer family but not re-run mutant-by-mutant here; the implication-shape argument is mechanical and does not depend on individual offsets.
- The mutation score 156/341 (45.7%) therefore stands as the requirement-faithful ceiling for the current corpus, with the caveat that an unknown share of the 185 survivors are harness-equivalent mutants rather than genuine contract gaps.
