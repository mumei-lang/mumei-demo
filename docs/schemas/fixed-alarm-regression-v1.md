# Canonical layout spec — `mumei-demo.fixed-alarm-regression/v1`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Fixed-alarm regression gate report, written by
`scripts/check_fixed_alarm_regression.py`. Counts legacy false alarms across
the specimen corpus against budget (`mumei-demo.fixed-alarm-budget/v2`).

## 2. Layout

Exact top-level keys: `schema`, `budget`, `total`, `rows`, `top_offenders`,
`history_comparison`, `decomposition_history_comparison`, `errors`, `status`.

- `schema` — exactly `mumei-demo.fixed-alarm-regression/v1`
- `budget` — the embedded fixed-alarm-budget object
- `total` — aggregate counts: `specimens`, `false_alarms`,
  `non_code_kind_counts` (per-kind decomposition), plus finding-count sums
- `rows` — per-specimen entries with exactly `specimen`, `path`,
  `false_alarms`, `code_evidence_false_alarms`, `non_code_kind_counts`,
  `findings`, `real`, `unreviewed`, `still_reported`
- `top_offenders` — at most 5 `public_row` entries (row minus `path`) with
  nonzero false alarms
- `history_comparison` / `decomposition_history_comparison` — comparisons
  against recorded history, null-shaped when no history exists
- `errors` — list of budget violation strings
- `status` — exactly `pass` or `fail` (lowercase)

## 3. Binding and versioning notes

`path` is producer-internal and stripped from public rows — consumers never
see checkout-local paths. Decomposition separates code-evidence false alarms
from non-code kinds so budget pressure is attributable per kind.

## 4. Changelog

- v1 (2026-12-06): initial binding — schema registry batch C.
