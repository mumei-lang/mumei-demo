# Canonical layout spec — measurement machinery family

Status: canonical. Registry-bound in `schemas/registry.json`. One document
binding `mumei-demo.machine-tv-bench/v1`, `mumei-demo.machine-tv-run-diff/v1`,
`mumei-demo.native-boundary-replay/v1`, `mumei-demo.lean-dual-check-recheck/v1`,
`mumei-demo.llm-contract-mutation-survival/v0`,
`mumei-demo.defect-directed-mutation-sensitivity/v0`.

## 1. Artifact identities

- `machine-tv-bench/v1` — machine test-vector benchmark report (key
  `schema_version`), consumed by the run-diff comparator
- `machine-tv-run-diff/v1` — run-over-run diff written by
  `scripts/compare_machine_tv_runs.py`; inputs failing the bench schema or
  case-list shape raise rather than diffing garbage
- `native-boundary-replay/v1` — native boundary replay artifact written by
  `scripts/run_boundary_replay.py`
- `lean-dual-check-recheck/v1` — Lean dual-check recheck written by
  `scripts/recheck_lean_dual_checks.py` (key `schema_version`)
- `llm-contract-mutation-survival/v0` — mutation survival measurement written
  by `scripts/measure_llm_contract_mutation_survival.py`
- `defect-directed-mutation-sensitivity/v0` — defect-directed sensitivity
  measurement written by `scripts/measure_defect_directed_mutation.py`

## 2. Shared fail-closed measurement contract

Both mutation measurements share the honesty vocabulary verbatim:

- malformed input is never clean: unreadable/malformed benchmark outcomes
  yield `status` exactly `not_established` with a machine-readable `reason`
- flipped or malformed outcome labels fail closed — a measurement that
  cannot trust its input labels never reports survival/sensitivity rates

## 3. Binding and versioning notes

Diff tooling validates input schemas exactly before comparing — a diff over
schema-violating inputs is never produced. Measurements in this family are
finite evidence over benchmark rows, never semantic-equivalence claims.

## 4. Changelog

- 2026-12-06: initial binding — schema registry batch D.
