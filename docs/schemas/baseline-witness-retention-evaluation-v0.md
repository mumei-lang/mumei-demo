# Canonical layout spec — `mumei-demo.baseline-witness-retention-evaluation/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Per-row baseline witness retention evaluations — whether the baseline defect
witness input remains within the candidate-admitted input region after
replacement. Auxiliary evidence only: retention never enters the
classification decision table.

## 2. Layout

`schema_version`, verdict, provenance classification, `artifact_reason`,
replay diagnostics binding.

## 3. Field semantics

- verdict closed-set: `retained` / `excluded` / `unknown`
- `excluded` is a structural property (witness outside candidate-admitted
  region) — legitimate, never a defect; `unknown` records replay
  inconclusiveness with the verbatim reason
- since the #692 hardening: an unreadable witness manifest fails measurement
  closed at preflight — a `not_established` evaluation without a recorded
  `artifact_reason` is a structural inconsistency, never a valid emission
- retention is auxiliary evidence: consumers must verify it never influences
  classification outcomes

## 4. Binding and versioning notes

v0 is the first and only version.

### Changelog

- 2026-12-06: initial canonical spec
