# Canonical layout spec — `mumei-demo.evidence-completeness-matrix/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Evidence completeness matrix for the real-migration lanes, written by
`scripts/evidence_completeness_matrix.py`. Report-only inventory: a missing
cell is `not_established`, never a lane failure.

## 2. Layout

Exact top-level keys: `schema`, `report_only`, `trust_boundary`, `dimensions`,
`lanes`.

- `schema` — exactly `mumei-demo.evidence-completeness-matrix/v0` (note: the
  key is `schema`, not `schema_version` — producer-bound, never renamed in place)
- `report_only` — exactly `true`
- `trust_boundary` — verbatim string: "completeness inventory only: a missing
  cell is not_established, never a lane failure; producer-declared evidence
  never counts as independent; finite observation never implies semantic
  equivalence; historical reconstruction is never contemporaneous"
- `dimensions` — the ordered dimension list: `contract_verification`,
  `requirement_traceability`, `specification_validation`,
  `validation_transitions`, `refinement_candidates`,
  `edge_classification_metadata`, `finite_host_observations`,
  `translation_validation`, `declared_boundaries`
- `lanes` — map of lane name (`ymd2ord`, `easter3`, `payment_ledger`) to a
  map of dimension to cell. Each cell has exactly `status`,
  `contemporaneity`, `independence`, `detail`. `status` is closed-set:
  `established_independent`, `established_finite`, `producer_declared`,
  `historical_reconstruction`, `assumed`, `not_established`, `unsupported`

## 3. Binding and versioning notes

Every cell rule is mechanical (presence, schema, pinned labels) — never
reinterpretation. Missing artifacts yield `not_established` with the verbatim
detail suffix "no artifact present — absence of evidence, not evidence of
absence".

## 4. Changelog

- v0 (2026-12-06): initial binding — schema registry batch C.
