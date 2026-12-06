# Canonical layout spec — `mumei-demo.guarddrop-validation-decision/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Guarddrop validation decision join, written by
`scripts/join_guarddrop_decision.py`. Joins the full-cohort measurement, the
label-blind audit input, and the equivalence audit into a validation
decision — with structural pipeline ordering enforced.

## 2. Layout and validation semantics

Constructed keys: `schema`, `status`, and on failure `reason`.

The pipeline ordering is structural: measurement, audit input, audit, join.
Every join input is schema-checked fail-closed:

- audit input must be exactly `mumei-demo.guarddrop-audit-input/v0`
- measurement must be exactly `mumei-demo.guarddrop-full-cohort-measurement/v0`
- audit must be exactly `mumei-demo.guarddrop-equivalence-audit/v0` and must
  declare `label_blind` exactly true
- label blindness is structural: any `outcome_bucket`/`outcome_label` key
  inside the audit-input artifact, or any `outcome_bucket` text inside the
  audit artifact, violates blindness and the join fails closed with a
  verbatim reason — never a silent join over leaked labels

## 3. Binding and versioning notes

A `not_established` join carries the machine-readable reason verbatim; the
join never fabricates a decision from missing or label-contaminated inputs.

## 4. Changelog

- v0 (2026-12-06): initial binding — schema registry batch D.
