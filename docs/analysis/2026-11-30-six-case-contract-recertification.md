# Six-case contract strengthening and re-certification

Date: 2026-11-30. Verifier: mumei `0.7.1` at develop `f3f4721`. This build includes [mumei #1559](https://github.com/mumei-lang/mumei/pull/1559) (requires-side trigger filtering) and [mumei #1567](https://github.com/mumei-lang/mumei/pull/1567) (body obligations fail closed on a solver `unknown`).

This batch commits two sets of contract changes:
- The four contract gaps from [the cross-language survivor classification](2026-11-30-cross-language-survivor-classification.md).
- The expressiveness results from [the spec-expressiveness feasibility doc](2026-11-30-spec-expressiveness-feasibility.md) and [the PY02-D05 bounded-sum measurement](2026-11-30-py02-d05-bounded-sum-measurement.md).

Planted defects under `specimens/` are unchanged. Only the fixed and buggy *ports* under `proofs/` carry the new contracts.

## 1. Contract changes

| Case | Requirement clause now encoded | Strengthened ensures (summary) |
|---|---|---|
| RS01-D02 | over the limit, the remainder is 0 | `spent <= limit => result == limit - spent`; `spent > limit => result == 0` |
| TS01-D07 | a missing rating defaults to 3 | `missing => ok && value == 3` |
| SOL02-D11 | an outbid bidder's bid moves to pending | `has_previous && !same_bidder => bid_of == 0 && pending == prev_pending + prev_bid_of` |
| GO01-D07 | a limit above `n` is capped at `n` | `has_limit && limit > n => ok && value == n` |
| PY01-D08 | the subcategory is everything after the first `:` | `Str` model with `index_of` / `substr` over every input. Replaces the integer `n == 2` clause from [#379](https://github.com/mumei-lang/mumei-demo/pull/379) |
| PY02-D05 | the result is the total overtime | `result == sum(k, 0, n, if daily[k] > threshold { daily[k] - threshold } else { 0 })`, with the matching prefix-sum loop invariant |

Modelling notes:

- **PY01-D08.** The buggy Python raises `IndexError` on a label without `:`.
  - The buggy port models the exception as a call to the prelude helper `split_second`. The helper's `requires` cannot hold in that case, so the defect is refuted rather than hidden.
  - The fixed port carries the same prelude, because the loader requires identical preludes, but its body never calls the helper.
  - On `'p1:p2:p3'` the contract now requires `'p2:p3'`, which matches native. This closes the n≥3 gap that #379 had to leave open.
- **PY02-D05.** This uses the bounded `sum` from mumei #1566 rather than a ghost prefix-sum array, so the port signature still matches the native function.
- **Neutral notes.** The notes of both cases were rewritten so that they no longer reveal to the blind LLM arm which variant is buggy.

**Native boundary check before adoption.** Every new clause went through [`run_boundary_replay.py`](../../scripts/run_boundary_replay.py), which confirms that the native fixed output is admitted on chosen boundary inputs. All 24 inputs pass.
- PY01-D08 n3 is now `admits`; it was `unconstrained` under the `n == 2` clause.
- The PY02-D05 inputs include a day exactly at the threshold and a negative minute value.

All six cases verify the same way on the trusted binary: buggy refuted, fixed proven.

## 2. Mutation score

Both columns use the same verifier binary and the same probe generator. The baseline is a fresh run of `run_mutation_control.py` on main `d6cec5f`.

| Scope | Before (main, fresh) | After | Δ killed |
|---|---:|---:|---:|
| **Overall** | 156 / 314 (49.7%) | **164 / 317 (51.7%)** | +8 |
| Proven-equivalent (excluded) | 27 | 28 | |
| Go | 26 / 45 (57.8%) | 27 / 45 (60.0%) | +1 |
| Python | 29 / 85 (34.1%) | 33 / 88 (37.5%) | +4 |
| Rust | 25 / 60 (41.7%) | 26 / 60 (43.3%) | +1 |
| Solidity | 23 / 55 (41.8%) | 24 / 55 (43.6%) | +1 |
| TypeScript | 53 / 69 (76.8%) | 54 / 69 (78.3%) | +1 |

There are 345 mutants: main's 341 plus 4, because PY01-D08's 3 mutants are replaced by 7 on the new body. 0 are invalid and 0 are inconclusive.

| Case | Before (killed/scored, eq) | After | Survived → killed (or → equivalent) |
|---|---:|---:|---|
| PY02-D05 | 6/9 | **8/8 (+1 eq)** | `extra = 0`→`1`; `else { 0 }`→`{ 1 }`; `>`→`>=` → **equivalent (machine-proven)** |
| PY01-D08 | 3/3 | 5/7 | new mutant set on the `Str` body |
| RS01-D02 | 1/2 (+1 eq) | 2/2 (+1 eq) | `0`→`1` |
| TS01-D07 | 3/8 | 4/8 | `3`→`4` |
| SOL02-D11 | 1/3 | 2/3 | `+`→`-` on `pending` |
| GO01-D07 | 0/4 (+1 eq) | 1/4 (+1 eq) | `&&`→`\|\|` |

**PY02-D05 `>`→`>=`.** A day equal to the threshold contributes 0 under either guard. The [#395 equivalence probe](2026-11-30-equivalent-mutant-elimination.md) now proves this ("mumei-proven semantic equivalence on the requires domain"), so the mutant leaves the denominator.
- Under main's contract, the same probe ran with the same requires and the same binary, but did not prove it.
- Probable reason (inference): the new loop invariant pins `extra` to the exact `sum`. The mutated loop preserves that invariant, so the two bodies become comparable. The old one-directional invariant left the loop result under-determined.

**Remaining survivors in the changed cases:**
- PY01-D08: the two `-`→`+` mutants in the `substr` length argument survive. `substr` clamps the length at the end of the string, so they are equivalent on every input. The probe does not prove them, so they stay in the denominator.
- The other cases: the survivors are the requirement-ceiling and payload classes already recorded in the classification doc.

**Committed main artifact vs fresh baseline.** Main's committed `proofs/mutation.json` reports 156 / 317 (49.2%). Re-running it on the same binary and generator turns three survivors into machine-proven equivalents:
- GO01-D07 `<`→`<=` @154
- GO02-D03 `<`→`<=` @128
- RS02-D01 `0`→`1` @96

The committed artifact predates the current probe generator; see [loop-equivalence probe extension](2026-11-30-loop-equivalence-probe-extension.md). In the 65 unchanged cases, these three are the only outcome differences between main's committed artifact and this batch.

**A probe-generator pitfall caught during the batch.** The first regeneration on this branch used the generator that came with [#388](https://github.com/mumei-lang/mumei-demo/pull/388)'s base. That generator wrapped statement sequences in parentheses, so three TS probes (TS01-D12 @95 and @131, TS03-D05 @101) failed with `input_error`. The failure showed up as equivalent → survived. Taking main's generator restored all three; they prove on both the main-era binary and develop. These flips were not caused by #1567.

## 3. Re-certified evidence

| Artifact | Result |
|---|---|
| Contract bench, Mumei arm (`--reverify`) | 71/71 cases: buggy refuted, fixed proven. 0 verdict changes |
| Contract bench, recorded `llm-contract` / `mumei-llm` outputs | re-checked against the new verifier; see §5 |
| Contract bench, LLM arms of the 6 changed cases | **not re-sampled**; see §5 |
| Native replay | 71/71 reference inputs agree (227 witnesses, 426 ports) |
| Boundary replay | 24/24 pass |
| Regression and output-equivalence coverage reports | regenerated; checks pass |
| Adversarial port corpus | 25/25 |
| Specimen check | 16 specimens, 171 defects (unchanged) |
| Machine-TV | stable across 2 repeats, 0 false acceptances. Pins updated for PY01-D08 and PY02-D05 (buggy and fixed) to `source_outside_profile`, because `Str` and bounded `sum` are outside the machine-TV source profile |
| Mutation lane | regenerated in full (§2) |

**Known limitation (PY01-D08 output equivalence).** The exact-reference self-comparison for PY01-D08 is inconclusive with `conflicting ownership of label`. This is a verifier limitation on `Str` values; the test pins it rather than skipping it.

## 4. Verifier findings from this line of work

- **mumei #1559.** An `if` inside a requires-side `forall` panicked the verifier with a Z3 null AST. Triggers that cannot be used as patterns are now filtered out.
- **mumei #1567 (soundness).** Twelve body-obligation checks rejected only on `Sat`, so a solver `unknown` counted as proven.
  - An earlier ghost-array PY02-D05 draft exposed this: two non-equivalent mutants ran to about 30 s and were reported `success`.
  - Fixed behaviour: `unknown` is retried once with the bounded `smt` tactic. If it is still `unknown`, the result is Inconclusive.
  - Effect on this batch: no mutant and no Mumei-arm row became inconclusive. The only inconclusive results are on re-checked LLM outputs (§5).

## 5. Limits and comparability

- **LLM arms not re-sampled.** The 6 changed cases have new case hashes, so their `llm`, `llm-contract` and `mumei-llm` records (3 runs each, 54 rows) need re-sampling.
  - No valid API key was available at the time: every stored key returned HTTP 401.
  - No substitute model was used, because that would change model provenance.
  - These 54 rows are listed in `proofs/contract_bench_pending_resample.json`, keyed by the current case hash. `run_contract_bench.py --check` tolerates exactly the listed stale rows and prints their count. It fails on any unlisted stale row, a hash mismatch (any further contract edit), or a listed row that has since been re-sampled. README and RESULTS show a not-re-sampled note while the manifest is non-empty.
  - They will be re-sampled (about 54 calls) once a key is available.
- **Recorded LLM outputs re-checked against the new verifier.**
  - Changed cases: the stale rows changed verdict. `llm-contract` PY01-D08 and PY02-D05 fixed became inconclusive; `mumei-llm` PY01-D08 became inconclusive and PY02-D05 fixed became refuted. These outputs were generated for the old contracts and are superseded by re-sampling.
  - Unchanged cases: one row changed. SOL03-D07 `mumei-llm` buggy, run 2, became inconclusive because a loop has no `decreases`. This is a verifier-version difference, not a solver `unknown`.
- **The README and RESULTS LLM-arm summaries include those stale re-checks.** Two `mumei + LLM` figures move because of them: `mumei + LLM` drops from 59 to 57 of 71 and its false positives rise from 0 to 1 (PY02-D05 fixed refuted); `mumei + LLM contract` drops from 58 to 56. Re-sampling the 6 changed cases will replace these figures, so they are not a measurement of the new contracts.
- **Verifier changed for every arm.** All arms move to `f3f4721`. The Mumei arm shows no verdict drift.
- **The equivalence probe is conservative.** The 28 exclusions are a lower bound on true equivalents; for example, the two PY01-D08 `substr` mutants are equivalent but remain in the denominator.
