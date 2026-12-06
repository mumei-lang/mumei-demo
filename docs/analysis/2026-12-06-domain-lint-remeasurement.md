# Domain-lint re-measurement: consumer-rejectable false acceptance (2026-12-06)

Secondary-metric measurement per the exit-target interpretation decision:
raw false acceptance is the primary metric; **evidence-surviving false
acceptance** — rows remaining consumer-acceptable after domain-shrinking
evidence review — is the secondary metric quantifying how much residual
risk the consumer-visible lint already covers.

## Method and pins

Deterministic re-computation: `port_fidelity.domain_shrinking_evidence` (the
lint merged in [#746](https://github.com/mumei-lang/mumei-demo/pull/746),
unchanged since) applied to the digest-pinned committed llm-contract bench
outcomes `proofs/results/llm-contract-openai__gpt-6-luna.json`. No LLM
calls, no re-generation — the contracts are fixed inputs; the lint is a pure
function of requires/ensures text. Outcome labels are digest-pinned inputs,
never recomputed. Raw artifact: this table recomputes verbatim from the
pinned inputs with the commands in this document.

## Results

| round | raw false acceptance | consumer-rejectable via lint rows | evidence-surviving |
| --- | --- | --- | --- |
| 1 | 4/71 (PY03-D05, SOL03-D02, TS03-D05, TS03-D09) | 4 | **0/71** |
| 2 | 4/71 (PY04-D10, RS01-D12, TS03-D05, TS03-D09) | 3 | **1/71** (RS01-D12) |
| 3 | 3/71 (PY03-D05, PY04-D10, TS03-D09) | 2 | **1/71** (PY04-D10) |

Mean evidence-surviving: 0.67/71 vs raw 3.67/71.

## Honest interpretation

- The lint covers most but not all raw false acceptance. The two surviving
  rows are informative: RS01-D12 and PY04-D10's shrinking is of a form the
  syntactic lint cannot see — consistent with the documented invisibility of
  param-param bounds and arithmetic expressions in the lint machinery.
- **Circularity caveat (carried from #746, still operative)**: the lint was
  designed against the same recurring cases it is now measured on. These
  numbers demonstrate coverage of the known population, not predictive power
  on fresh generation. Predictive evidence comes only from applying the
  unchanged lint to future generation rounds — the prompt-strengthening
  round being the first such opportunity.
- The exit target "raw false acceptance ≤ 1/71" is unaffected by this
  measurement: raw stands at mean 3.67/71. The secondary metric shows the
  consumer-visible evidence already covers the majority of residual risk on
  the current contract population.
