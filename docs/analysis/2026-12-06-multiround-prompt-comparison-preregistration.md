# Pre-registration: multi-round prompt comparison (2026-12-06)

Status: **pre-registered — written before any multi-round measurement**.
This document fixes the design, sample size, execution order, metrics, and
reading rules of a two-arm prompt comparison. It exists because the
single-round strengthening round showed run-to-run sampling variance the
size of the measured effect; no procedure in this document may change once
measurement starts.

## Question

Does the anti-domain-shrinking `CONTRACT_SYSTEM` guidance (merged in the
prompt-strengthening round) reduce raw false acceptance compared to the
pre-strengthening baseline prompt, beyond what sampling variance explains?

## Arms (fixed)

- **arm A — baseline prompt**: the `CONTRACT_SYSTEM` text exactly as pinned
  at the merge commit of mumei-demo#743 (pre-strengthening), run from a
  worktree at that commit. Identified by that commit's
  `prompt_hash("llm-contract")` = `109d8cebd20439df`
- **arm B — strengthened prompt**: the current `CONTRACT_SYSTEM` with
  anti-shrinking guidance, run from a worktree at the merge commit of the
  prompt-strengthening round. Identified by `e372d5f9471d9762`

Both arms run the identical harness version for everything except the
contract system prompt text: same model (`openai/gpt-6-luna` via OpenRouter),
temperature 0, corpus, user template, verifier binary. Because the harness
outside the prompt is version-identical by construction, arm attribution is
prompt-text-only.

## Sample size (fixed before measurement)

**N = 5 rounds per arm** (10 total runs of 71 cases each). Power rationale,
computed from observed data before registration: baseline rounds varied
[4, 4, 3] and same-prompt strengthened runs varied {2, 4}, implying per-run
standard deviation of roughly 0.5–1.0 false-acceptance cases. With N = 5,
the standard error of each arm's mean is at most ≈ 0.45, so a mean
difference of ≈ 1.3 cases or larger is outside the overlapping noise band;
smaller effects will be reported as indistinguishable, honestly. N = 5 is
the floor the orchestration directive set and the power calculation does
not require more for the effect sizes at stake; N is fixed, never extended
after seeing outcomes.

## Execution order (fixed)

Rounds are interleaved A B A B … for rounds 1–5, arm A first. Within each
run the harness's fixed case order is unchanged. Runs of the two arms in
the same round may execute concurrently in separate worktrees; rounds are
never reordered, repeated, or discarded after outcomes are visible. A run
that fails operationally (transport failure, tool outage) is recorded as
failed and the round is missing-data, never silently re-run into existence:
exactly one retry of an operationally failed round is permitted, disclosed
with its retry count, and a second operational failure records the round as
not_measured.

## Metrics (fixed)

- **primary**: per-round raw false acceptance counts per arm; report the
  per-arm mean difference with a bootstrap percentile interval (10,000
  resamples, seed 0) over the paired-by-round-index differences
- **secondary**: evidence-surviving false acceptance per round
  (consumer-rejectable rows removed via the domain-shrinking evidence lint)
- **guardrail**: per-round both_right counts per arm; a mean regression
  beyond 2 in arm B vs arm A means the intervention trades failure modes

## Reading rules (fixed)

- primary interval excludes 0 in the direction of reduction AND guardrail
  holds: intervention supported at this design's power
- primary interval includes 0: the intervention's effect is
  indistinguishable from sampling variance at N = 5 — reportable, not a
  failure; no conclusion either way
- primary interval excludes 0 in the direction of increase: intervention
  backfired; report as-is
- guardrail broken regardless of primary: mixed outcome, both reported,
  never a success claim

## Non-goals

No specimen, adjudication, harness, or verifier changes; no lane pooling;
no re-adjudication of outcomes. The measurement ends after N = 5 rounds per
arm regardless of what the data shows.

## Results recording

The outcome of this round is recorded in
`docs/analysis/2026-12-06-multiround-prompt-comparison.md` (to be created
with raw artifact sha256 pins) and summarized to mumei#1651 for the
exit-target judgment.
