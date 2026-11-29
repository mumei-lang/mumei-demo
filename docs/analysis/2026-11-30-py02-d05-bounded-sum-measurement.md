# PY02-D05 bounded-sum mutation measurement

Date: 2026-11-30. This measurement tests whether bounded `sum` specifications, added in [mumei #1566](https://github.com/mumei-lang/mumei/pull/1566), close the PY02-D05 contract gap identified in [mumei #1549](https://github.com/mumei-lang/mumei/issues/1549): the `let extra = 0` → `1` mutant survived a lower-bound-only ensures clause. The earlier [mutation-score analysis](2026-11-29-mutation-score-analysis.md) identified exact array-fold equality as the missing specification capability.

This is a measurement-only report. No contract, planted defect, specimen, or committed proof/result artifact was changed for the experiment; all strengthened ports and generated results remained in a detached `mumei-demo` scratch worktree. No LLM arm was run.

## 1. Contract used in the scratch experiment

Both ports used the following precondition and postcondition:

```text
requires: len(daily) == n && n >= 1;
ensures: result >= 0 && result == sum(k, 0, n, if daily[k] > threshold { daily[k] - threshold } else { 0 });
```

The fixed port used this loop invariant:

```text
i >= 0 && i <= n && extra >= 0 && extra == sum(k, 0, i, if daily[k] > threshold { daily[k] - threshold } else { 0 })
```

The buggy port used a matching invariant for its unchanged loop beginning at `i = 1`:

```text
i >= 1 && i <= n && extra >= 0 && extra == sum(k, 1, i, if daily[k] > threshold { daily[k] - threshold } else { 0 })
```

The bounded fold is half-open: `sum(k, lo, hi, e)` adds `e` for `k ∈ [lo, hi)`, with an empty sum equal to zero.

## 2. Full mutation-lane baseline

The committed mutation artifact names mumei `6ab07bb4c98e`; the full unmodified-port run used mumei `c8bd12ec5e0f6808ecca0010871095c16f7509d0` (the origin/develop commit containing #1566). The lane covered 71 cases and 341 mutants.

| Scope | Mutants | Killed | Survived | Proven-equivalent | Invalid | Score |
|---|---:|---:|---:|---:|---:|---:|
| Overall, committed artifact (`6ab07bb4c98e`) | 341 | 156 | 168 | 17 | 0 | 156/324 (48.1%) |
| Overall, fresh baseline (`c8bd12ec`) | 341 | 156 | 168 | 17 | 0 | 156/324 (48.1%) |
| Python, committed artifact (`6ab07bb4c98e`) | 87 | 29 | 58 | 0 | 0 | 29/87 (33.3%) |
| Python, fresh baseline (`c8bd12ec`) | 87 | 29 | 58 | 0 | 0 | 29/87 (33.3%) |

The score denominator excludes the 17 mutants that the control proves equivalent. The full outcome diff found **no changes**: zero changed baseline verdicts and zero changed mutant outcomes between `6ab07bb4c98e` and `c8bd12ec`.

PY02-D05's unmodified-port baseline was proven, with these nine mutant outcomes:

| Mutation | Outcome | Kill mechanism |
|---|---|---|
| Initialize `extra` to 1 | Survived | — |
| Initialize `i` to 1 | Killed | Loop invariant, fails initially |
| Change loop guard `<` to `<=` | Killed | Runtime safety, possible out-of-bounds access |
| Change accumulator `+` to `-` | Killed | Loop invariant, not preserved |
| Change `daily[i] > threshold` to `>=` | Survived | — |
| Change `daily[i] - threshold` to `daily[i] + threshold` | Killed | Loop invariant, not preserved |
| Change the `else` value from 0 to 1 | Survived | — |
| Change the index increment `i + 1` to `i - 1` | Killed | Loop invariant, not preserved |
| Change the index increment literal 1 to 2 | Killed | Loop invariant, not preserved |

## 3. Strengthened mutation-lane result

With the scratch contracts above and the same `c8bd12ec` verifier, the PY02-D05-only rerun produced:

| Scope | Mutants | Killed | Survived | Proven-equivalent | Invalid | Score | Change from baseline |
|---|---:|---:|---:|---:|---:|---:|---:|
| Overall | 341 | 158 | 166 | 17 | 0 | 158/324 (48.8%) | +2 kills, +0.7 percentage points |
| Python | 87 | 31 | 56 | 0 | 0 | 31/87 (35.6%) | +2 kills, +2.3 percentage points |
| PY02-D05 | 9 | 8 | 1 | 0 | 0 | 8/9 (88.9%) | +2 kills |

| Mutation | Outcome | Kill mechanism |
|---|---|---|
| Initialize `extra` to 1 | Killed | Loop invariant, fails initially |
| Initialize `i` to 1 | Killed | Loop invariant, fails initially |
| Change loop guard `<` to `<=` | Killed | Runtime safety, possible out-of-bounds access |
| Change accumulator `+` to `-` | Killed | Loop invariant, not preserved |
| Change `daily[i] > threshold` to `>=` | Survived | — |
| Change `daily[i] - threshold` to `daily[i] + threshold` | Killed | Loop invariant, not preserved |
| Change the `else` value from 0 to 1 | Killed | Loop invariant, not preserved |
| Change the index increment `i + 1` to `i - 1` | Killed | Loop invariant, not preserved |
| Change the index increment literal 1 to 2 | Killed | Loop invariant, not preserved |

The `>` → `>=` mutant remains a **survivor**, not a machine-classified `proven-equivalent` result, so it remains in the scored denominator. It is mathematically equivalent for this expression: when `daily[i] == threshold`, the contribution is zero under either guard. The mutation-control run did not exclude it via its equivalence probe.

## 4. Reference-port verification

Each reference port was verified from a fresh input directory with the `c8bd12ec` binary.

| Port/check | Result |
|---|---|
| Fixed port | Verified; both `result >= 0` and the bounded-sum equality were proved |
| Fixed port with `--enable-vacuity-check` | Verified; vacuity check passed (10 tested, 10 killed, 0 survived) |
| Buggy port, starting at `i = 1` | Failed specifically at the bounded-sum postcondition; `result >= 0` was proved |

The buggy-port counterexample was `daily = [13506]`, `n = 1`, `threshold = 13505`, with `extra = 0`, `i = 1`, and `result = 0`. The required sum is `1`, so the equality fails. Mumei marked the counterexample fidelity approximate; directly importing the native buggy `timesheet.overtime_minutes` reproduced the same behavior: result 0 versus contract sum 1.

## 5. Native agreement

The fixed native function was copied to the scratch directory and changed there only to iterate over the full `daily_minutes` list rather than `daily_minutes[1:]`.

| Check | Inputs | Result |
|---|---|---:|
| Fixed native `overtime_minutes` versus `sum(max(d - t, 0) for d in daily)` | 1,000 seeded random cases (`seed=20261130`); `n ∈ [1,8]`, daily minutes and threshold in `[-5,20]` | 0 mismatches |

The sampled values are far from i64 overflow. In these runs Mumei's default encoding lowers i64 terms to Int; bounded folds themselves are Int-only, so this measurement does not establish machine-i64 overflow behavior. The precondition does not require nonnegative daily minutes, and the random sample included negative values; both implementations agreed with the stated formula for those inputs. If negative minutes are outside the intended domain, that restriction should be made explicit in a future contract.

## 6. Why the strengthened contract is not committed

Changing the contract changes the case hash and invalidates the existing certification evidence across four arms. `run_contract_bench.py --only` also pins a partial rerun to the verifier recorded in the existing artifact (`663efd3`), so it cannot update only PY02-D05 with the sum-capable `c8bd12ec` verifier. Re-certifying the 71-case corpus across those arms would require roughly 430 LLM calls, in addition to refreshing the other hash-keyed evidence. This experiment therefore changes neither the committed contract nor any committed proof or result.

**Recommended follow-up:** schedule a full re-certification batch on a sum-capable verifier, refresh every case-hash-keyed artifact, and only then consider committing the stronger PY02-D05 contract.
