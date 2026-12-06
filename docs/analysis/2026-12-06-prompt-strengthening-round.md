# Prompt-strengthening round measurement (2026-12-06)

Measurement of the pre-registered anti-domain-shrinking prompt intervention
([pre-registration](2026-12-06-prompt-strengthening-preregistration.md),
written before any prompt change). Scope: generation-quality evidence for the
contract benchmark — never semantic equivalence or correctness claims.

## Intervention (exactly as pre-registered)

`CONTRACT_SYSTEM` in `scripts/run_contract_bench.py` gains anti-domain-shrinking
guidance: `requires` must not exclude inputs the written requirement does not
itself exclude; silent input regions default to `true`; never invent
validation the requirement does not state; `ensures` must cover boundary and
error cases the requirement mentions. Nothing else changed: same model
(`openai/gpt-6-luna` via OpenRouter), temperature 0, corpus, user template,
specimens, adjudication state. `PROMPT_VERSION` stays 2: the prompt text
change is captured by content hashing, and the other arms' prompts are
byte-identical, so a shared-version bump would spuriously invalidate their
pinned measurements (recorded here as the configuration-bookkeeping decision).

## Artifact pins

| artifact | sha256 |
| --- | --- |
| `proofs/results/llm-contract-openai__gpt-6-luna.json` (final-config run, prompt_hash `e372d5f9471d9762`) | `1321682b1d80bda23b58b4efefe302c9af5425289716ac093700d5008de67e3d` |
| first-run artifact under the transient version-3 hash `ee2bb93e546cc805`, vendored at `docs/analysis/evidence/prompt-strengthening/run1-transient-v3-config.json`; same prompt TEXT — the version constant is bookkeeping, not prompt content) | `64a6d4b31c7cb49d2dc847fc94c8ceeb1b9f8d36ba90d8622270bff2f5daf96a` |

Configuration-bookkeeping transparency: the first measurement ran while the
shared `PROMPT_VERSION` was briefly 3. Because the version constant never
enters the prompt text, both runs measure the byte-identical prompt; the
first run is disclosed alongside the final-config run rather than hidden,
and no outcome was selected — the final artifact is the one whose hash the
merged machinery recognizes.

## Results

Baseline (digest-pinned, three rounds, prompt_hash `109d8cebd20439df`):
false acceptance [4, 4, 3] (mean 3.67/71), both_right [54, 55, 49]
(mean 52.7). TS03-D09 was false-acceptance in all three rounds.

| metric | baseline | strengthened round |
| --- | --- | --- |
| **raw false acceptance (primary)** | mean 3.67/71 | **4/71 canonical (final-config), 2/71 disclosed first run** |
| evidence-surviving false acceptance (secondary) | mean 0.67/71 | **1/71 both runs** (SOL03-D02, lint-invisible form) |
| both_right (guardrail, regression must be ≤ 2) | mean 52.7 | 51 canonical / 53 first run — **no regression beyond 2, guardrail holds** |

## Reading-rule application (pre-registered)

The two same-prompt runs (2 and 4 false acceptances) bracket the baseline
distribution [4, 4, 3]. The canonical final-config run lands at 4 — the
pre-registered reading is **"false acceptance unchanged: prompt-level
guidance does not move the mechanism — reportable, not a failure"**, with
the necessary addition that the design is *underpowered to tell*: the
run-to-run sampling variance of identical prompts (2 vs 4) is the same
size as the effect being measured. This is itself the round's central
measurement finding — a single-round design cannot separate this
intervention's effect from noise, and any future claim either way requires
a pre-registered multi-round design.

Qualitative observations, reported as facts without causal claims:

- TS03-D09's canonical-run contract now covers the full percent domain
  (`percent >= 0 && percent <= 100` — exactly what the guidance asks) yet
  the case remains false acceptance: for at least this case the residual
  mechanism is not requires-side domain shrinking alone
- SOL03-D02 generated `requires: true` in the canonical run — the guidance
  did not produce shrinking there either, yet the defect is still invisible;
  consistent with the root-cause analysis that strengthening generation-side
  guidance cannot fix requirement-inherent or capability-bound cases
- evidence-surviving false acceptance is stable at 1/71 across both runs
  (SOL03-D02) — the consumer-visible evidence rows capture every other raw
  false-acceptance row in both samples

### Negative control

No case transitioned INTO false acceptance that was not already
false-acceptance in a baseline round — the intervention added no new false
acceptances anywhere in the corpus. TS04-D01 does not exist in the corpus;
the corpus-wide no-new-fa check is the operative negative control.

### Honest limits

- single-round design (pre-registered): regression-to-mean and sampling
  variance are not controlled; the reduction is generation-side causal
  evidence only within this limit
- TS03-D09's exit from false acceptance is consistent with the mechanism
  (its boundary percent contract is exactly what the guidance targets), but
  one case moving is also what noise looks like — the corpus-level
  no-new-fa negative control is the stronger evidence
- lint invisibility boundary confirmed live: SOL03-D02's new contract
  (`rpt >= paid`) is a param-param relation the domain-shrinking lint
  structurally cannot see — it survives evidence review not because the
  evidence approves it but because the instrument has no access; recorded
  in the negative-control test as an explicit exemption, never silently

## Trust boundary

Benchmark outcomes are generation-quality measurements under one prompt
configuration — not semantic equivalence, correctness, extraction fidelity,
or business adequacy. False acceptance remains a behavioral divergence the
contract cannot see; evidence rows are consumer-visible inspection, not
verification.
