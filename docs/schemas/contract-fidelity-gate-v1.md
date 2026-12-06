# Canonical layout spec — `mumei-demo.contract-fidelity-gate/v1`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Generated-contract fidelity gate embedded per result row, written by
`scripts/run_contract_bench.py` when a generated contract row is proven.

## 2. Layout

Exact keys: `schema`, `decision`, `source`, `lint_findings`, `vacuity`.

- `schema` — exactly `mumei-demo.contract-fidelity-gate/v1`
- `decision` — exactly `blocked` at construction (the gate exists to record
  the block; acceptance is the absence of this artifact)
- `source` — exactly `generated_contract`
- `lint_findings` — detector findings on the generated contract
- `vacuity` — verbatim vacuity observation from the verification output

## 3. Binding and versioning notes

Distinct from `port-fidelity-gate/v18`: this gate applies to generated
contracts (source `generated_contract`), not ported candidates — the two
gate schemas are never interchangeable in consumer validation.

## 4. Changelog

- v1 (2026-12-06): initial binding — schema registry batch C.
