# Canonical layout spec — misc machinery family

Status: canonical. Registry-bound in `schemas/registry.json`. One document
binding `mumei-demo.intent-fidelity-adversarial/v1`,
`mumei-demo.intent-fidelity-adversarial-result/v1`,
`mumei-demo.output-equivalence-policy/v1`,
`mumei-demo.port-prompt-ablation/v1`, `mumei-demo.scenario-evidence/v1`,
`mumei-demo.independent-model/v1`, `mumei-demo.golden-path-live-llm-lane/v0`,
`mumei-demo.charter-baseline-review/v1`, `mumei-demo.schema-registry/v0`.

## 1. Artifact identities

- `intent-fidelity-adversarial/v1` + `intent-fidelity-adversarial-result/v1`
  — adversarial port corpus definition and per-corpus result, written/checked
  by `scripts/check_adversarial_port_corpus.py`
- `output-equivalence-policy/v1` — the output-equivalence policy whose hash
  pins port-fidelity-gate decisions (`scripts/port_fidelity.py`,
  `output_policy_hash`)
- `port-prompt-ablation/v1` — prompt ablation measurement written by
  `scripts/run_port_prompt_ablation.py`
- `scenario-evidence/v1` — scenario evidence artifact written by
  `scripts/scenario_evidence.py`
- `independent-model/v1` — independent model evidence written by
  `scripts/record_model_evidence.py`/`scripts/scenario_evidence.py`
- `golden-path-live-llm-lane/v0` — live-LLM golden-path lane artifact written
  by `scripts/run_golden_path_live_llm.py`
- `charter-baseline-review/v1` — charter baseline review artifact written by
  `scripts/review_charter_baseline.py`
- `schema-registry/v0` — the schema registry's own schema: the registry
  artifact (`schemas/registry.json`) written by
  `scripts/build_schema_registry.py` with keys `schema`, `phase`, `entries`;
  deterministic output (sorted, digest-stable), CI drift gate enforced

## 2. Binding and versioning notes

Every artifact in this family follows the repository-wide honesty contract:
finite evidence is never semantic equivalence, approval, correctness, or
adequacy; degraded states are explicit, never fabricated.

## 3. Changelog

- 2026-12-06: initial binding — schema registry batch D.
