# Tier A converse acceptance: TS01-D07 and TS03-D09

Date: 2026-11-30. Base: `main` at `24249f1` (after #408). Verifier: Mumei `0.7.1`, develop `f3f4721`.

This analysis records the P0 + Tier A batch. Only the ported contract headers for TS01-D07 and TS03-D09 changed; the planted bodies are byte-identical. No Tier B case, specimen, or `contract.json` file was changed.

## 1. Mutation result

| Snapshot | Killed | Survived | Equivalent | Total | Score |
|---|---:|---:|---:|---:|---:|
| Main baseline | 164 | 153 | 28 | 345 | 164/317 = 51.7% |
| P0 | 164 | 151 | 30 | 345 | 164/315 = 52.1% |
| P0 + Tier A | 170 | 145 | 30 | 345 | 170/315 = 54.0% |

The killed set at P0 is unchanged from main. Tier A adds exactly six kills, all survived-to-killed:

| Case | Mutant | Outcome |
|---|---|---|
| TS01-D07 | relational @97, `<`→`<=` | survived → killed |
| TS01-D07 | constant @99, `1`→`2` | survived → killed |
| TS01-D07 | relational @110, `>`→`>=` | survived → killed |
| TS03-D09 | relational @29, `>=`→`>` | survived → killed |
| TS03-D09 | constant @32, `0`→`1` | survived → killed |
| TS03-D09 | relational @45, `<=`→`<` | survived → killed |

No other mutant outcome changed against P0. The two P0 equivalences at PY01-D08 @98 and @121 remain equivalent.

| Language | Killed | Survived | Equivalent | Total | Score |
|---|---:|---:|---:|---:|---:|
| Go | 27 | 18 | 15 | 60 | 27/45 = 60.0% |
| Python | 33 | 53 | 5 | 91 | 33/86 = 38.4% |
| Rust | 26 | 34 | 4 | 64 | 26/60 = 43.3% |
| Solidity | 24 | 31 | 0 | 55 | 24/55 = 43.6% |
| TypeScript | 60 | 9 | 6 | 75 | 60/69 = 87.0% |
| **Overall** | **170** | **145** | **30** | **345** | **170/315 = 54.0%** |

Evidence: [`mutation.json`](../../proofs/mutation.json) and [`MUTATION.md`](../../proofs/MUTATION.md).

## 2. Measured native boundary evidence

The TypeScript boundary driver dispatches TS01-D07 to `board.ts` and TS03-D09 to `pricing.ts` in the fixed tree. Exceptions from `applyDiscount` are represented as `{ok: false, value: 0}`.

Every row below was run through native boundary replay with the strengthened ensures; all **13/13** classify as `admits`.

| Case | Input | Native result | Classification |
|---|---|---|---|
| TS01-D07 | missing priority | `{ok: true, value: 3}` | admits |
| TS01-D07 | value 0 | `{ok: false, value: 0}` | admits |
| TS01-D07 | value 1 | `{ok: true, value: 1}` | admits |
| TS01-D07 | value 3 | `{ok: true, value: 3}` | admits |
| TS01-D07 | value 5 | `{ok: true, value: 5}` | admits |
| TS01-D07 | value 6 | `{ok: false, value: 0}` | admits |
| TS01-D07 | non-numeric value 3 | `{ok: false, value: 0}` | admits |
| TS03-D09 | amount 1000, percent -1 | `{ok: false, value: 0}` | admits |
| TS03-D09 | amount 1000, percent 0 | `{ok: true, value: 1000}` | admits |
| TS03-D09 | amount 1000, percent 1 | `{ok: true, value: 990}` | admits |
| TS03-D09 | amount 1000, percent 50 | `{ok: true, value: 500}` | admits |
| TS03-D09 | amount 1000, percent 100 | `{ok: true, value: 0}` | admits |
| TS03-D09 | amount 1000, percent 101 | `{ok: false, value: 0}` | admits |

The full boundary replay reports **32 inputs, 32 passing, 0 failing**; see [`BOUNDARY_REPLAY.md`](../../proofs/BOUNDARY_REPLAY.md).

## 3. E1–E5 assessment

The criteria are from [the P1 converse-acceptance pilot, §3](2026-11-30-p1-converse-acceptance-pilot.md#3-exclusion-criteria-for-a-batch).

| Criterion | TS01-D07 | TS03-D09 |
|---|---|---|
| **E1 — domain named in the requirement** | Pass. The requirement says an accepted priority is a number from 1 to 5 and that a missing priority defaults to 3. | Pass. The requirement names the discount range as 0% through 100%. |
| **E2 — native-consistent, measured at boundaries** | Pass. Values 0, 1, 3, 5, 6, missing, and non-numeric were measured; all native results admit the clause. | Pass. Percentages -1, 0, 1, 50, 100, and 101 at amount 1000 were measured; all native results admit the clause. |
| **E3 — not a safety guard** | Pass. This is the business-valid priority domain, not a conservative safety limit where over-rejection is acceptable. | Pass. This is the business-valid discount domain, not a conservative safety limit where over-rejection is acceptable. |
| **E4 — no “only” or “either-or” wording** | Pass. The requirement does not use either form to leave rejection open. | Pass. The requirement does not use either form to leave rejection open. |
| **E5 — no extra arithmetic** | Pass. The added converse uses only the stated range comparisons and missing-value condition. | Pass. The added converse uses only the stated percentage-range comparisons. |

## 4. Pending LLM resampling

The pending-resample manifest grows from **54 rows in 6 cases** to **63 rows in 7 cases**. TS01-D07 was already present, so its case hash is updated in place; TS03-D09 is added. Each listed case covers `llm`, `llm-contract`, and `mumei-llm`, runs 1–3. These rows were not re-sampled; no substitute model was used. See [`contract_bench_pending_resample.json`](../../proofs/contract_bench_pending_resample.json).

## 5. Scope and verdicts

The trusted verifier reports buggy-refuted/fixed-proven for both Tier A cases. Across the 71-case Mumei arm, re-verification produced no verdict changes against P0. Tier B was untouched in this Tier A batch; the subsequent four-case Tier B batch is recorded in the [Tier B analysis](2026-11-30-tier-b-converse-acceptance.md).
