# LLM-arm re-sample of the 90 pending rows (10 cases)

The contract changes in #405, #409 and #410 changed the case hash of ten contract-bench cases. Their LLM arms could not be re-sampled at the time (every available key returned HTTP 401), so the 90 affected rows were listed in `proofs/contract_bench_pending_resample.json` and README/RESULTS showed a "not re-sampled" note. This change re-samples those rows and deletes the manifest.

## Provenance

| Item | Value |
|---|---|
| Cases | GO01-D07, GO02-D03, PY01-D08, PY02-D05, RS01-D02, RS02-D01, SOL02-D11, TS01-D07, TS03-D04, TS03-D09 |
| Arms × runs | `llm`, `llm-contract`, `mumei-llm` × runs 1–3 (seed = run number) = 90 rows |
| Model | `openai/gpt-6-luna`, the model recorded in the committed results |
| Endpoint | OpenRouter (`https://openrouter.ai/api/v1`), the same provider as the original baseline (see `docs/BENCHMARKS.md`) |
| Prompts | Unchanged. `--only` merging refuses a result whose `prompt_hash` differs, so the new rows use the same prompts as the other 61 cases. |
| Verifier | mumei 0.7.1 `f3f4721`, the same build that recorded the committed results (`--only` refuses another build) |
| Substitute models | None. No local or alternative model was used. |

Command (key from the environment, never printed):

```sh
LLM_BASE_URL=https://openrouter.ai/api/v1 LLM_MODEL=openai/gpt-6-luna \
  python3 scripts/run_contract_bench.py --arm llm --arm llm-contract --arm mumei-llm \
  --only <case> ... --runs 3 --mumei-bin <mumei f3f4721>
```

## Procedure

1. Pilot: TS03-D04 only (9 rows). It took 67 s. Only TS03-D04 rows changed, with no request errors. `--check` then failed exactly on the nine re-sampled rows still listed in the manifest, which is the designed behaviour.
2. Full run: the remaining 9 cases (81 rows). It took 240 s with no request errors. In all three result files, only rows of the ten listed cases changed.
3. The manifest was deleted, because every listed row was re-sampled. `--render-only` regenerated README/RESULTS without the "not re-sampled" note. `--check` reports 71 cases and 0 problems.

## Cost and time

- Wall time: 5 min 7 s in total (67 s for the pilot, 240 s for the full run).
- `llm-contract` records per-row usage: 30 rows, $0.0112, 184.3 s of model time. `llm` and `mumei-llm` do not record per-row usage.
- The OpenRouter usage counter for the key read $0.0526 after the run. This is an upper bound for all 90 rows, because the key was issued the same day.

## Re-sampled outcomes (buggy/fixed per run; ref = refuted, pro = proven, inc = inconclusive)

| Case | llm | llm-contract | mumei-llm (raw, before the fidelity gate) |
|---|---|---|---|
| GO01-D07 | ref/ref, ref/pro, ref/pro | ref/pro ×3 | ref/pro ×3 |
| GO02-D03 | ref/ref, ref/pro, ref/pro | ref/pro, ref/pro, inc/inc (input_error) | pro/pro ×3 |
| PY01-D08 | ref/pro ×3 | ref/pro ×3 | ref/pro ×3 |
| PY02-D05 | ref/pro ×3 | inc/inc ×3 | inc/inc ×3 |
| RS01-D02 | ref/pro ×3 | inc/pro, ref/pro, ref/pro | ref/pro ×3 |
| RS02-D01 | ref/ref ×3 | ref/pro ×3 | ref/pro ×3 |
| SOL02-D11 | ref/pro ×3 | ref/ref ×3 | ref/pro ×3 |
| TS01-D07 | ref/pro ×3 | ref/pro, inc/inc, ref/pro | pro/pro ×3 |
| TS03-D04 | ref/ref, ref/ref, ref/pro | ref/pro ×3 | ref/pro ×3 |
| TS03-D09 | ref/pro ×3 | pro/pro ×3 | ref/pro ×3 |

Notes:

- **mumei-llm buggy `proven` on GO02-D03 and TS01-D07 (3/3 each).** These are raw verifier proofs of LLM-written buggy ports. GO02-D03 was already 3/3 before the re-sample. TS01-D07 rose from 1/3, because its fixed contract now has the converse acceptance clause, so a port that adds the missing guard (silent repair) proves. The fidelity gate keeps both out of acceptance, and the arm's post-gate false acceptance is 0.
- **llm-contract TS03-D09 buggy `proven` (3/3)** was already 3/3 before the re-sample. The model-written contract does not capture the requirement. It remains a false acceptance of the arm.
- **PY02-D05 is `inconclusive` in both mumei-checked LLM arms.** The model ports and contracts do not discharge the bounded-sum obligation within the timeout. This is fail-closed (#1567), not a proof.
- **The `llm` arm rejects the fixed version of RS02-D01 (3/3) and TS03-D04 (2/3).** It does so with witnesses outside the modelled requirement, such as a body-size limit and a 32-bit target. This is the LLM-only arm's usual false-positive pattern.

## Effect on headline figures

| Arm | Both right before | Both right after | False acceptance after | False positive after |
|---|---:|---:|---:|---:|
| LLM only | 66 (65–66) | 65 (62–66) | 0 (0–1) | 5 (5–9) |
| mumei + LLM | 57 (56–57) | 58 (57–58) | 0 | 0 |
| mumei + LLM contract | 56 (56–57) | 56 (55–57) | 2 (1–3) | 10 (9–10) |

The "before" figures mixed stale rechecks of old-hash rows. The "after" figures are the first in which every LLM row matches its current case hash. The mumei reference arm (71/71) and the mutation lane are unaffected.

## Derived evidence

`proofs/native_replay.json` was regenerated, because it hashes the LLM result files. All 71 reference records are identical apart from timings. Witness and port records changed only for the ten re-sampled cases:

| | Before | After |
|---|---:|---:|
| Witnesses (reproduced / not reproduced / unexpressible) | 25 / 2 / 6 | 27 / 6 / 4 |
| Ports (behaviour changed / inconclusive / matches) | 7 / 9 / 44 | 8 / 2 / 50 |

The extra "not reproduced" witnesses are the `llm` arm's rejections of fixed RS02-D01 (3) and TS03-D04 (2). Running them natively confirms that they are false positives. `proofs/REGRESSION.md` and `proofs/OUTPUT_EQUIVALENCE_COVERAGE.md` were regenerated from the new results.

## P2 transfer re-sample (45 rows)

The #421/#422 transfer changes made five additional case hashes stale. Re-sampled `llm`, `llm-contract` and `mumei-llm`, runs/seeds 1–3, for PY03-D01/D02/D06 and RS01-D03/D06. Only those 45 result rows changed. The model (`openai/gpt-6-luna`), OpenRouter endpoint, prompts, and Mumei verifier (`0.7.1`, `f3f4721`, clean) match the earlier run.

| Arm | Both right before | Both right after | Median delta |
|---|---:|---:|---:|
| LLM only | 65 (62–66) | 62 (59–64) | −3 |
| mumei + LLM | 58 (57–58) | 58 (55–58) | 0 |
| mumei + LLM contract | 56 (55–57) | 55 (55–56) | −1 |

The before figures include stale re-checks of the P2 rows; after includes their current hashes. The pilot (PY03-D01, 9 rows) took 116.69 s; the remaining 36 rows took 157.56 s, 274.25 s total wall time.

| Arm | Result rows | Recorded cost | Model seconds | Prompt / completion tokens |
|---|---:|---:|---:|---:|
| LLM only | 15 | $0.014871 | 215.99 | 50,436 / 24,858 |
| mumei + LLM | 15 | $0.017290 | 244.66 | 51,762 / 29,567 |
| mumei + LLM contract | 15 | $0.003446 | 95.96 | 6,234 / 5,645 |
| **Total** | **45** | **$0.035607** | **556.61** | **108,432 / 60,070** |

The OpenRouter `/key` usage counter was $0.052610 before sampling. An immediate post-run read returned $0.083712; a later read returned $0.08821747, a $0.03560747 delta—within $0.00000047 of the $0.035607 sum of per-row cost metadata.

Notable arm behavior: the LLM-only arm rejected eight of nine fixed PY03 runs. Two LLM-contract rows returned malformed contracts (PY03-D01 run 2 and RS01-D06 run 1), producing `input_error`/inconclusive verifier results; these were model outputs, not request failures. The mumei + LLM arm raw-proved buggy RS01-D03 and RS01-D06 in run 3, but the fidelity gate blocked both after native replay/output comparison found divergence.

Five new witnesses were not reproduced natively:

| Case | Run | Variant | Witness | Native observation |
|---|---:|---|---|---|
| PY03-D01 | 1 | fixed | `src=100, dst=10, house=10, amount=50`, destination is `HOUSE_ID` | Transfer succeeds; balances become src 25, house 35, dst 60 |
| PY03-D02 | 2 | fixed | `src=100, dst=10, house=10, amount=20`, destination is the house account | Transfer succeeds; balances become src 55, house 35, dst 30 |
| PY03-D06 | 1 | fixed | `src=1000, dst=100, house=100, amount=100`, destination is `HOUSE_ID` | Transfer succeeds; balances become src 875, house 125, dst 200 |
| PY03-D06 | 2 | buggy | `src=10, dst=0, house=0, amount=1` | Transfer succeeds; balances become src −16, house 25, dst 1 |
| PY03-D06 | 3 | buggy | `src=100, dst=0, house=0, amount=100` | Transfer succeeds; balances become src −25, house 25, dst 100 |

Native replay still agrees on all 71 references; after removing timing fields, every reference record is unchanged. `proofs/native_replay.json`, `proofs/REPLAY.md`, `proofs/REGRESSION.md`, and `proofs/OUTPUT_EQUIVALENCE_COVERAGE.md` were regenerated.
