# Canonical layout spec — `mumei-demo.iteration2-classification/v1` and `/v2`

Status: canonical. Registry-bound in `schemas/registry.json` (two entries, one
spec — the versioning rules require per-version difference documentation).

## 1. Artifact identity

The classification vocabulary and decision-table surface used across
iteration-2 measurement artifacts — the controlled vocabulary binding outcome
classes to their decision-table positions.

## 2. Version differences (verbatim requirement)

- v1: initial vocabulary — resolution/retention classes without the
  `not_established` evidentiary-absence separation
- v2: adds the explicit `not_established` class and operational-failure
  separation — outcomes that cannot be evidenced are never coerced into
  failure or success classes (the honest-absence principle later generalized
  in the vacuity conditional witness semantics)
- v1 is frozen, never emitted again; v2 is the active vocabulary

## 3. Field semantics

- classification values are closed-set; validators fail closed on any value
  outside the vocabulary
- the decision table itself lives in the measurement machinery, not this
  artifact — the artifact binds vocabulary, never procedure

## 4. Binding and versioning notes

Multi-version families document differences explicitly per the registry
versioning rules; this spec is the template case.

### Changelog

- 2026-12-06: initial canonical spec
