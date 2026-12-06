# Pre-registration: contract-generation prompt strengthening round (design only)

Date: 2026-12-06
Status: **pre-registered — written before any prompt change or measurement**.
The prompt diff does not exist yet at registration time; this document fixes
the intervention class, measurement protocol, and reading rules so the round
can never be tuned against observed outcomes.

## Motivation

The false-acceptance root-cause analysis
([2026-12-06-false-acceptance-rootcause.md](2026-12-06-false-acceptance-rootcause.md))
established that all recurring false-acceptance cases are domain-shrinking
weak contracts: generated `requires` clauses exclude exactly the input region
where the planted defect manifests. The proofs are correct on the contracted
domain; the failure is generation-side. The negative-domain mutation
measurement
([2026-12-06-negative-domain-mutation-measurement.md](2026-12-06-negative-domain-mutation-measurement.md))
corroborates: false-acceptance contracts survive boundary-validation
mutations at 78% vs 0–31% elsewhere. Prompt strengthening is the first
generation-side intervention. It was explicitly out of scope for all prior
rounds; this round is its pre-registered introduction.

## Intervention class (fixed before implementation)

Exactly one change: the contract-generation system prompt
(`CONTRACT_SYSTEM` in `scripts/run_contract_bench.py`, llm-contract arm)
gains explicit guidance against domain shrinking — instructing that
`requires` must not exclude inputs the written requirement does not itself
exclude, and that caller-unconstrained inputs default to `true` rather than
invented validation assumptions. No other generation-path change: same
model (`openai/gpt-6-luna`), same temperature (0), same corpus, same user
template structure, same machinery. `prompt_hash` will change — that change
IS the intervention, and this round is the only measurement licensed to
read across it.

## Measurement protocol (fixed before implementation)

- corpus: the same digest-pinned 71-case contract benchmark; specimens and
  outcome-label derivation rules unchanged
- arms: `llm-contract` re-measured with the strengthened prompt; the
  reference `mumei` arm is prompt-independent and is re-verified only if the
  cross-arm consistency gate requires it
- adjudication: no new adjudication rulings; finding review state unchanged
- primary metric: **raw false acceptance** per the exit-target
  interpretation decision (recorded in the negative-domain measurement doc
  and mumei#1651)
- secondary metric: **evidence-surviving false acceptance** (rows remaining
  consumer-acceptable after domain-shrinking evidence review)
- guardrail metric: **both_right count must not regress by more than 2**
  vs the digest-pinned current measurement — stronger anti-shrinking
  guidance could push generation toward over-tight `ensures` or refusal;
  a regression beyond 2 means the intervention trades one failure mode for
  another and is reportable as such, never silently
- negative control: TS04-D01-style specimens whose defect is not
  boundary-shaped should show no false-acceptance change attributable to
  the intervention; the mutation-sensitivity negative-domain slice may be
  re-run against the new contracts as discriminating-power evidence

## Pre-registered reading rules

- false acceptance ↓ AND both_right regression ≤ 2: intervention supported;
  the reduction is generation-side causal evidence within this single-round
  design (no repeated rounds — regression-to-mean and sampling variance are
  acknowledged limits, stated in the report)
- false acceptance unchanged: prompt-level guidance does not move the
  mechanism — the shrinking is either requirement-inherent or
  model-capability-bound; reportable, not a failure
- false acceptance ↓ AND both_right regression > 2: mixed — the
  intervention trades domain-shrinking for over-constraint; report both,
  never claim success
- false acceptance ↑: intervention backfired; report as-is

## Non-goals

- no specimen/planted-defect changes; no adjudication changes
- no machinery semantic changes beyond the prompt text
- no repeated-round statistics — single round, honestly framed
- no claim of correctness/adequacy/semantic equivalence from any outcome
