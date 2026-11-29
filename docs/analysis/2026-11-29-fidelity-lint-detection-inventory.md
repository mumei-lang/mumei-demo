# Fidelity lint detection inventory — recorded false acceptance and fixed-port precision

Date: 2026-11-29. Method: deterministic re-measurement with `port_fidelity.lint_findings` over the committed `proofs/results/mumei-llm-openai__gpt-6-luna.json` rows; no LLM calls.

## Detection recall on the 26 recorded false-acceptance case-runs

Every recorded buggy-but-verifier-proven body already triggers at least one lint finding — **detection recall is 26/26, no misses**:

| Case | Findings per run |
| --- | --- |
| GO01-D04 | added_guard, missing_modeled_operation, silent_repair (run3) |
| GO02-D03 | added_guard, success_flag_rewrite |
| PY02-D04 | added_guard, success_flag_rewrite |
| PY03-D05 | success_flag_rewrite only |
| PY04-D11 | added_guard |
| RS03-D03 | added_guard, success_flag_rewrite |
| RS03-D04 | added_guard, success_flag_rewrite |
| SOL01-D03 | silent_repair |
| SOL03-D07 | self_call |
| TS01-D03 | added_guard |
| TS01-D07 | added_guard |
| TS02-D11 | added_guard |

The adversarial corpus pin also passes 25/25 (`scripts/check_adversarial_port_corpus.py`).

## Precision on correct fixed ports — the real gap

The same detectors fire on **63 of 213 (30%) correct fixed-port case-runs**:

| Finding kind | Fixed-port fires |
| --- | ---: |
| success_flag_rewrite | 40 |
| removed_guard | 20 |
| added_guard | 14 |
| guard_folding | 1 |

This is why `added_guard`/`removed_guard`/`success_flag_rewrite` are non-blocking warnings that replay/output-comparison evidence can override: as blocking rules they would reject a third of all correct ports. The count-based guard heuristic and the flag-write pattern heuristic cannot currently distinguish a faithful translation that restructures control flow from a fidelity-losing repair.

## Implication

Detection *recall* on both corpora is already complete, so no new detection rules are justified by measured misses — adding them would be speculative. The measurable strengthening direction is *precision*: narrowing the guard/success-flag heuristics so they stop firing on correct ports (fixed-port fires 63 → low) while keeping recall on the false-acceptance corpus (26/26), which is the precondition for any of them becoming blocking evidence rather than overridable warnings.
