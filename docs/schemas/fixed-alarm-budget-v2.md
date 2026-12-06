# Canonical layout spec — `mumei-demo.fixed-alarm-budget/v2`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Fixed-alarm budget declaration, `specimens/scoreboard/fixed_alarm_budget.json`,
consumed by `scripts/check_fixed_alarm_regression.py`.

## 2. Layout

Exact top-level keys: `schema`, `mode`, `max_false_alarms`,
`max_code_evidence_false_alarms`, `max_non_code_findings_by_kind`,
`max_unreviewed`, `min_specimens`, `notes`.

- `schema` — exactly `mumei-demo.fixed-alarm-budget/v2`
- `mode` — audit mode the budget was pinned under (e.g. `no_llm`)
- `max_false_alarms` — legacy all-kind count retained for backcompat
- `max_code_evidence_false_alarms` — budget for code-evidence kinds; only
  `verification_violations` are budgeted as code evidence
- `max_non_code_findings_by_kind` — per-kind budgets; kinds absent have a
  zero budget, and raw finding kinds are budgeted individually without
  assigning them one shared semantic
- `max_unreviewed`, `min_specimens` — corpus shape guards
- `notes` — verbatim pinning provenance and the budget discipline rule:
  lower only after a fresh audited reduction; never raise to hide a
  regression

## 3. Binding and versioning notes

The v1-to-v2 transition separated code-evidence false alarms from per-kind
non-code budgets — an incompatible layout change, correctly version-bumped.

## 4. Changelog

- v2 (2026-12-06): initial binding — schema registry batch C.
