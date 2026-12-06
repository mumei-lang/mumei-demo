# Canonical layout spec — `mumei-demo.record-checks/v1`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Finite record-scenario implementation observations, written by
`scripts/record_scenario.py` per variant.

## 2. Layout

Exact top-level keys at construction: `schema`, `status`, `cases`,
`failed_cases`, `scope`; `variant` is added before writing.

- `schema` — exactly `mumei-demo.record-checks/v1`
- `status` — exactly `passed` or `failed`
- `cases` — per-case observation rows
- `failed_cases` — count of failed cases
- `scope` — verbatim string "finite implementation observations, not proof"
- `variant` — the trusted-harness-selected variant (never proposal JSON —
  variant selection belongs to the trusted test harness)

## 3. Binding and versioning notes

The writer verifies write-read round-trip equality ("saved observations do
not match") — a record that cannot be read back byte-identical is never
evidence.

## 4. Changelog

- v1 (2026-12-06): initial binding — schema registry batch C.
