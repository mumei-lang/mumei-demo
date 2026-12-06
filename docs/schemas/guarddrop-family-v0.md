# Canonical layout spec — guarddrop family v0 (`guarddrop-audit-input`, `guarddrop-equivalence-audit`, `guarddrop-full-cohort-measurement`)

Status: canonical. Registry-bound in `schemas/registry.json`. One document
binding three tightly-coupled schemas of the same pipeline.

## 1. Artifact identities

- `mumei-demo.guarddrop-full-cohort-measurement/v0` — full-cohort measurement
  input to the pipeline, written by measurement extraction
  (`scripts/extract_guarddrop_audit_input.py` chain)
- `mumei-demo.guarddrop-audit-input/v0` — label-blind audit input derived
  from the measurement; must never carry `outcome_bucket`/`outcome_label`
  keys (blindness is structural, not conventional)
- `mumei-demo.guarddrop-equivalence-audit/v0` — the label-blind equivalence
  audit, written by `scripts/audit_guarddrop_survivors.py`; must declare
  `label_blind` exactly true and must not carry bucket labels anywhere in
  its bytes

## 2. Binding and versioning notes

The three artifacts form an ordered pipeline — measurement, audit input,
audit, join (`guarddrop-validation-decision/v0`). The join schema-checks
each stage and enforces label blindness structurally: any label leak at any
stage fails the whole pipeline closed. The family exists to measure
guard-drop equivalence without the auditor seeing outcome labels — blindness
is the scientific validity condition, so it is machine-enforced rather than
documented-only.

## 3. Changelog

- v0 (2026-12-06): initial binding — schema registry batch D.
