# Canonical layout spec — `mumei-demo.output-equivalence-coverage/v1`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Output-equivalence oracle coverage report, written by
`scripts/report_output_equivalence_coverage.py` over recorded benchmark rows.

## 2. Layout

Exact top-level keys: `schema`, `rows`, `helper_inventory`.

- `schema` — exactly `mumei-demo.output-equivalence-coverage/v1`
- `rows` — per-(variant, run) entries with exactly `variant` (`fixed` |
  `buggy`), `run` (1-based index), `rows` (row count), `counts` (bucket
  counts), `examples` (bucket to record ids), `opaque` (record ids with
  opaque atom calls), `helper_counts`, `helper_examples`, `methods`
- `helper_inventory` — helper definitions map from
  `helper_definitions()`

Bucket vocabulary (from `bucket()`): `matched`, `diverged`,
`valid_domain_agreement` (reason `helper_body_valid_domain_matched`),
`boundary_only` (reason `abstraction_boundary_only`), `timeout`,
`operational`, `unavailable` (key prefix), `other_inconclusive`.

## 3. Binding and versioning notes

The rendered markdown carries the verbatim honesty boundary:
`bounded_finite_agreement` is concrete input/state or committed
success/error-boundary interaction evidence only — never universal output
equality; `not_applicable_not_proven` means the raw candidate was not
verification-accepted so the oracle was not needed for acceptance.

## 4. Changelog

- v1 (2026-12-06): initial binding — schema registry batch C.
