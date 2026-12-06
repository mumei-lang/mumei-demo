# Canonical layout spec — `mumei-demo.requirement-traceability-slice/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Requirement traceability slice consumed by the golden-path lane checks
(`scripts/check_ymd2ord_golden_path.py` et al).

## 2. Layout and validation semantics

- `schema` — exactly `mumei-demo.requirement-traceability-slice/v0`; a
  different value is a hard error ("unexpected schema")
- `requirements` — requirement rows; validated exactly per lane (e.g. ids
  R1–R11 present exactly once and in order for easter3)
- each row: `id`, `status` closed-set, `rationale` mandatory — a row without
  rationale is invalid
- `host_observations` — finite host observation rows accompanying the
  requirements

## 3. Binding and versioning notes

The slice is finite consistency evidence consumed by lane checks; it never
asserts semantic equivalence or business adequacy.

## 4. Changelog

- v0 (2026-12-06): initial binding — schema registry batch D.
