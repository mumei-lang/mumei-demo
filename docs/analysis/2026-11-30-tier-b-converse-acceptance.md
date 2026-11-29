# Tier B converse acceptance: four-case batch

Date: 2026-11-30. Base: `aa43065` (after #409). Verifier: Mumei `0.7.1`, develop `f3f4721`.

This batch adds converse acceptance clauses to the ported headers for GO01-D07, GO02-D03, RS02-D01, and TS03-D04. The planted bodies are unchanged. No `specimens/` or `contract.json` files were edited.

## 1. Scratch verdicts and native-boundary gate

On scratch copies at `aa43065`, the trusted verifier reported **fixed proven / buggy refuted** for each of the four cases. The clauses killed exactly the seven expected survivors: GO01-D07 @38 and @40; GO02-D03 @23 and @25; RS02-D01 @25 and @27; and TS03-D04 @31.

The native-boundary gate was run **before** editing the contracts. All 19 specified rows admitted the strengthened ensures:

| Case | Input | Native result | Classification |
|---|---|---|---|
| GO01-D07 | no limit; `n=5` | `{ok: true, value: 5}` | admits |
| GO01-D07 | limit `-1`; `n=5` | `{ok: false, value: 0}` | admits |
| GO01-D07 | limit `0`; `n=5` | `{ok: true, value: 0}` | admits |
| GO01-D07 | limit `1`; `n=5` | `{ok: true, value: 1}` | admits |
| GO01-D07 | limit `5`; `n=5` | `{ok: true, value: 5}` | admits |
| GO01-D07 | limit `6`; `n=5` | `{ok: true, value: 5}` | admits |
| GO02-D03 | `n_paths=3`, top `-1` | `{ok: false, value: 0}` | admits |
| GO02-D03 | `n_paths=3`, top `0` | `{ok: true, value: 0}` | admits |
| GO02-D03 | `n_paths=3`, top `1` | `{ok: true, value: 1}` | admits |
| GO02-D03 | `n_paths=3`, top `3` | `{ok: true, value: 3}` | admits |
| GO02-D03 | `n_paths=3`, top `4` | `{ok: true, value: 3}` | admits |
| RS02-D01 | 0 words | `{ok: false, value: 0}` | admits |
| RS02-D01 | 1 word | `{ok: false, value: 0}` | admits |
| RS02-D01 | 2 words | `{ok: true, value: 1}` | admits |
| RS02-D01 | 3 words | `{ok: true, value: 1}` | admits |
| TS03-D04 | quantity `-1` | `{ok: false, value: 0}` | admits |
| TS03-D04 | quantity `0` | `{ok: false, value: 0}` | admits |
| TS03-D04 | quantity `1` | `{ok: true, value: 1}` | admits |
| TS03-D04 | quantity `2` | `{ok: true, value: 2}` | admits |

The replay drivers model the fixed native trees: GO02-D03 maps the `run()` rejection for negative `-top` to `ok: false` and counts the emitted paths; RS02-D01 invokes `read_request` with a local request line; TS03-D04 dispatches to `parseItem` in `pricing.ts` and maps a throw to `ok: false`. See the fixtures and generated [`boundary_replay.json`](../../proofs/boundary_replay.json). The complete boundary replay reports **46/46 passing**.

## 2. E1–E5 assessment

The criteria below are from [the P1 converse-acceptance pilot, §3](2026-11-30-p1-converse-acceptance-pilot.md#3-exclusion-criteria-for-a-batch).

| Candidate | E1 — domain named | E2 — native-consistent | E3 — not a safety guard | E4 — no “only” / “either-or” | E5 — no extra arithmetic | Decision |
|---|---|---|---|---|---|---|
| GO01-D07 | Pass: the requirement says a negative limit is rejected. | Pass: all six native boundary rows above admit the clause. | Pass: this is the stated limit-validity condition, not a conservative safety bound. | Pass: neither form leaves rejection open. | Pass: the clause adds no arithmetic. | Applied: `((has_limit == false || limit >= 0) => result.ok)` |
| GO02-D03 | Pass: the requirement says a negative `-top` is rejected. | Pass: all five native boundary rows above admit the clause. | Pass: this is the stated option-validity condition, not a conservative safety bound. | Pass: neither form leaves rejection open. | Pass: the clause adds no arithmetic. | Applied: `(top >= 0 => result.ok)` |
| RS02-D01 | Pass: the requirement says fewer than two words is rejected. | Pass: all four native boundary rows above admit the clause. | Pass: this is the request-validity condition, not a conservative safety bound. | Pass: neither form leaves rejection open. | Pass: the clause adds no arithmetic. | Applied: `(words >= 2 => result.ok)` |
| TS03-D04 | Pass: the requirement states that accepted line items have positive quantity. | Pass: all four native boundary rows above admit the clause. | Pass: this is the stated business-validity condition, not a conservative safety bound. | Pass: neither form leaves rejection open. | Pass: the clause adds no arithmetic. | Applied: `(quantity > 0 => result.ok)` |
| PY03-D05 | **Fail:** the requirement names no rejection condition for the offset window. | Not measured; excluded at E1. | Not assessed after E1 failed. | Not assessed after E1 failed. | Not assessed after E1 failed. | Excluded; unchanged. |
| RS01-D07 | Pass: the requirement identifies queued transfers. | Not measured; excluded at E3. | **Fail:** “cannot be closed” is a prohibition, not an acceptance condition to converse. | Not assessed after E3 failed. | Not assessed after E3 failed. | Excluded; unchanged. |

Thus **7 of the “≤ 12” Tier B guard-survivor mutants are applied** by these four clauses. The other five remain untouched: four in PY03-D05 and one in RS01-D07.

## 3. Mutation result and conservation

| Snapshot | Killed | Survived | Equivalent | Total | Score |
|---|---:|---:|---:|---:|---:|
| P0 + Tier A | 170 | 145 | 30 | 345 | 170/315 = 54.0% |
| P0 + Tier A + Tier B | 177 | 138 | 30 | 345 | 177/315 = 56.2% |

All 345 mutant identities are conserved, with no additions or removals. The killed set grows by exactly the seven expected survivors:

| Case | Mutant | Outcome |
|---|---|---|
| GO01-D07 | relational @38, `<`→`<=` | survived → killed |
| GO01-D07 | constant @40, `0`→`1` | survived → killed |
| GO02-D03 | relational @23, `<`→`<=` | survived → killed |
| GO02-D03 | constant @25, `0`→`1` | survived → killed |
| RS02-D01 | relational @25, `<`→`<=` | survived → killed |
| RS02-D01 | constant @27, `2`→`3` | survived → killed |
| TS03-D04 | constant @31, `0`→`1` | survived → killed |

No other outcome changed against the P0 + Tier A snapshot. The baseline snapshot is `/home/ubuntu/recert-logs/tier-b-aa43065-baseline/mutation.json`; regenerated evidence is [`mutation.json`](../../proofs/mutation.json) and [`MUTATION.md`](../../proofs/MUTATION.md).

| Language | Killed | Survived | Equivalent | Total | Score |
|---|---:|---:|---:|---:|---:|
| Go | 31 | 14 | 15 | 60 | 31/45 = 68.9% |
| Python | 33 | 53 | 5 | 91 | 33/86 = 38.4% |
| Rust | 28 | 32 | 4 | 64 | 28/60 = 46.7% |
| Solidity | 24 | 31 | 0 | 55 | 24/55 = 43.6% |
| TypeScript | 61 | 8 | 6 | 75 | 61/69 = 88.4% |
| **Overall** | **177** | **138** | **30** | **345** | **177/315 = 56.2%** |

## 4. Re-certification and pending LLM resampling

Re-verification used Mumei `0.7.1` at `f3f4721`, with no LLM sampling: **497 recorded rows** were reverified across the `mumei`, `llm-contract`, and `mumei-llm` arms. The 71-case Mumei arm has no verdict changes against the baseline; each target case remains buggy-refuted / fixed-proven.

The pending-resample manifest grows from **63 rows in 7 cases** to **90 rows in 10 cases**. GO01-D07's hash was updated in place; GO02-D03, RS02-D01, and TS03-D04 were added. Each entry lists `llm`, `llm-contract`, and `mumei-llm`, runs 1–3. These LLM arms were not re-sampled; no substitute model was used. See [`contract_bench_pending_resample.json`](../../proofs/contract_bench_pending_resample.json).

Other regenerated evidence: native replay agrees on **71/71** reference inputs (227 witnesses and 426 ports); adversarial corpus **25/25**; specimen check **16 specimens / 171 defects**; machine-TV stability **71/71** with no outcome transitions, diagnostic changes, or false acceptances and matching toolchain identity. Machine-TV pins were unchanged. README and RESULTS were rendered from the manifest.
