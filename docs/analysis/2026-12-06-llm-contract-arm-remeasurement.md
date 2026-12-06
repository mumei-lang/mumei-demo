# Contract benchmark `mumei + LLM contract` arm re-measurement

Date: 2026-12-06
Scope: re-measurement of the roadmap Phase 2 exit-criteria arm "mumei + LLM
contract" (false acceptance target ≤1/71) with the current verifier. The
previous measurement (2026-11-30, 4–5/71 false acceptance) predates the
contract-strengthening series and was the only prior data point.

## Measurement pins (reproducibility)

- Core: mumei `fb5b4652fe9f80d6159bcbdb1fe71e654f8c31b3` (develop HEAD,
  `mumei 0.7.3`), Z3 4.14.1, Linux x86_64
- Model: `openai/gpt-6-luna` via OpenRouter; key never written or printed
- Command:
  `python3 scripts/run_contract_bench.py --arm llm-contract --runs 3 --jobs 2 --mumei-bin <abs path to mumei>`
  (the binary path must be absolute — verification runs in an isolated cwd
  and a relative path fails closed as verifier-startup environment failure)
- prompt_hash `109d8cebd20439df` — **unchanged from the baseline**, so the
  generation machinery (prompts/templates) is identical; the measured delta
  is verifier-side strengthening plus generation sampling variance. The LLM
  is nondeterministic across runs; per-run variance is part of the honest
  measurement surface
- Baseline preserved: pre-run bytes of
  `proofs/results/llm-contract-openai__gpt-6-luna.json` remain in git history
  (recorded_at 2026-11-30T09:07:28+00:00); the new outcomes replace them as
  a versioned artifact, never a silent rewrite
- environment_failure 0, errors 0 in all three new runs; no "requests
  failed" warning

## Headline comparison (per 71-case run)

| metric per run | baseline 2026-11-30 | re-measured 2026-12-06 |
| --- | --- | --- |
| false acceptance (buggy proven) | 5 / 4 / 4 (mean 4.33) | **4 / 4 / 3 (mean 3.67)** |
| buggy refuted | 61 / 61 / 62 | **66 / 65 / 60** |
| fixed proven | 55 / 55 / 55 | 58 / 59 / 53 |
| buggy inconclusive | 5 / 6 / 5 | 1 / 2 / 8 |

**Exit target ≤1/71 is NOT met.** False acceptance improved modestly
(4.33 → 3.67 mean per run) but remains 3–4/71. Buggy-refutation coverage
improved (61–62 → 60–66). Run 2 carries 8 buggy + 8 fixed inconclusive rows
whose failure kind is `unsupported/input_error` — LLM-generated contracts
using constructs the verifier rejects at input. That is generation-quality
measurement content, not environmental contamination; transport failures
would surface as `environment_failure`, of which there are zero.

## False-acceptance case analysis

Cases buggy-proven in any run (count of 3 runs):

| case | baseline | current |
| --- | --- | --- |
| TS03-D09 | 3/3 | 3/3 |
| PY03-D05 | 3/3 | 2/3 |
| PY04-D10 | 3/3 | 2/3 |
| SOL03-D02 | 3/3 | 1/3 |
| TS03-D05 | 1/3 | 2/3 |
| RS01-D12 | 0/3 | 1/3 |

The same defect identities dominate both measurements — these are persistent
systematic contract-weakness cases, not run-to-run noise, though frequency
dropped for three of the five recurring cases. One new appearance
(RS01-D12, 1/3 runs) has no baseline occurrence; whether it is a regression
or sampling variance cannot be separated at 3 runs and is recorded honestly
as unresolved. No baseline false-acceptance case is fully cleared (present
in baseline, absent in all current runs).

## Mutation-survival supplementary slice

`scripts/measure_llm_contract_mutation_survival.py` (bounded deterministic
slice, report-only) re-run against the new pinned outcomes with the current
verifier: all 3 measured cases (GO01-D02, PY03-D05, PY02-D04) show mutation
score 1.0 (6/6, 4/4, 3/3 defect-adjacent mutants killed, 0 survived). Finite
sensitivity evidence only — never semantic equivalence or correctness; the
mutation operators are narrower than the planted defects, so a 1.0 mutation
score does not contradict the same case appearing in false acceptance.

## Honest limitations

- 3 runs is the protocol's sample size; run-to-run variance of ±1 false
  acceptance is within sampling noise, so the 4.33 → 3.67 delta is
  directional, not statistically established
- the arm measures contracts written without knowledge of the defects
  against reference ports — it is not a detection result and says nothing
  about business adequacy or semantic equivalence
- inconclusive rows reduce measured coverage rather than counting either
  way; run 2's 8 input-error generations are a generation-quality signal
  worth its own investigation, not noise to be silently dropped
- cost: the run consumed OpenRouter budget shared with the parallel Lane C
  measurement; exact per-arm cost is not separately metered by the harness

## Cross-arm consistency (amendment, same measurement window)

The harness `--check` enforces that `llm-contract` and `mumei-llm` results are
verified with the same build as the `mumei` reference arm. The reference arm
was still pinned at mumei 0.7.1 (`f3f4721`), so after the llm-contract
re-measurement on 0.7.3 the check failed closed — by design, not a defect.
Resolution, both deterministic and LLM-free:

- `--arm mumei` re-verified on the current build: **71/71 buggy refuted AND
  fixed proven, 0 false acceptance, 0 inconclusive** — the reference contract
  corpus is perfect on 0.7.3, as it was on 0.7.1
- `--reverify --arm mumei-llm` re-verified 213 recorded rows (the recorded
  LLM-generated ports are inputs, not regenerated — no new LLM sampling) with
  mumei 0.7.3; `--check` then reports **71 cases, 0 problems**

This makes all arms consistent on verifier 0.7.3 `fb5b4652`. The mumei-llm arm
numbers now reflect the current verifier against previously-recorded ports;
that is a verifier-consistency artifact, not new generation evidence.

## Raw artifact digest pins (added 2026-12-06, follow-up)

Consumer re-verification flagged the missing doc-to-artifact digest binding as
an evidence-chain gap (`not_established`); this section closes it. sha256 of
the raw artifacts exactly as committed at the merge of this measurement:

- `proofs/results/llm-contract-openai__gpt-6-luna.json`:
  `4a1ab7f39ea0e8632dc61d8da00d24af6eb6296dca34f6be2d1b8654355fbd50`
- `proofs/results/mumei.json` (reference arm, re-verified same window):
  `b7bb9a402c493eb080c6f2525b33e6608641e7ac5b57306645e6c0ad4e2a4294`
- `proofs/results/mumei-llm-openai__gpt-6-luna.json` (reverify, no regeneration):
  `9e85c372c6f0ebcc78b9e24248f1bfe30c7eb773714b9f3dbaaf211806da04ac`
- `proofs/mutation-survival/defect-directed-sensitivity.json`:
  `88faf727ad6e1cfc1e27d04e0d488b9204061796462e3f0307123cae88a7fd58`
- `proofs/mutation-survival/llm-contract-survival.json` (supplementary slice):
  `0d4eed5550e2e1f8ccc411c1d8d56f689a8cadbc32a35272ad2b1e51d781e6b4`

All numbers in this document derive only from these artifacts; a consumer can
recompute every figure without any producer cooperation.
