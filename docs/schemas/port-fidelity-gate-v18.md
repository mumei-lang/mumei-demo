# Canonical layout spec — `mumei-demo.port-fidelity-gate/v18`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Port fidelity gate decision embedded per candidate row, written by
`scripts/run_contract_bench.py` (`fidelity_gate` key on result rows).

## 2. Layout

Exact keys: `schema`, `detector_version`, `variant`, `decision`,
`lint_findings`, `blocking_lint_findings`, `semantic_replay`,
`output_equivalence`, `output_policy_hash`.

- `schema` — exactly `mumei-demo.port-fidelity-gate/v18`
- `detector_version` — verbatim `fidelity.DETECTOR_VERSION` pin
- `variant` — `fixed` or `buggy`
- `decision` — exactly `blocked` or `accepted`
- `lint_findings` / `blocking_lint_findings` — detector findings; blocking
  subset causes `blocked`
- `semantic_replay` / `output_equivalence` — embedded sub-evidence objects
  consumed by the coverage report (`mumei-demo.output-equivalence-coverage/v1`)
- `output_policy_hash` — verbatim `fidelity.output_policy_hash()` pin binding
  the decision to the exact output policy revision

## 3. Binding and versioning notes

The v-numbered lineage (v18) reflects detector/policy evolution: each
incompatible decision-semantics change bumped the version rather than
mutating in place. Consumers must treat the gate as fail-closed: absent or
malformed gates never count as acceptance.

## 4. Changelog

- v18 (2026-12-06): initial binding — schema registry batch C.
