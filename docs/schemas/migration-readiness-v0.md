# Canonical layout spec — `mumei-demo.migration-readiness/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Migration readiness report per lane, written by
`scripts/generate_migration_readiness_report.py`.

## 2. Layout

Exact top-level keys: `schema`, `created_at`, `lane`, `readiness`,
`readiness_note`, `inputs`, `requirements`, `open_business_decisions`,
`unformalized_modeling_limitations`, `assumed_modeling_premises`,
`evidence_separation`, `mutation_evidence`, `traceability_coverage`,
`semantic_equivalence`, `approval`, `boundary`.

- `schema` — exactly `mumei-demo.migration-readiness/v0`
- `inputs` — digested references to the five required inputs (requirements,
  validation_reqlinked, refinement_candidates, mutation_controls,
  traceability); a missing input fails closed — readiness is never
  fabricated from partial inputs
- `semantic_equivalence` — verbatim constant "not_established — finite
  observations never upgrade to semantic equivalence"
- `approval` — verbatim constant "none — no human review recorded; every
  approval_state is unreviewed mirrored metadata"
- `boundary` — the pinned BOUNDARY honesty string

## 3. Binding and versioning notes

`approval` and `semantic_equivalence` are constants by construction: any
report carrying a different value is not a valid instance. Readiness never
asserts approval, correctness, or semantic equivalence.

## 4. Changelog

- v0 (2026-12-06): initial binding — schema registry batch D.
