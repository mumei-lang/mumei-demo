# Canonical layout spec — `mumei-demo.iteration2-invalidation-record/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

The post-outcome invalidation record — machine-checkable documentation of any
measurement outcome invalidated after the fact (pre-registered invalidation
rules only, never post-hoc rationalization). Empty invalidation records are
the expected common case and are themselves evidence.

## 2. Layout

`schema_version`, invalidation entries binding row keys, verbatim reasons, and
the pre-registration rule invoked.

## 3. Field semantics

- invalidation is legitimate only under pre-registered rules declared in the
  evaluation plan's `post_outcome_invalidation` section — any entry not
  traceable to a pre-registered rule is a measurement integrity defect
- entries never delete outcomes: the invalidated outcome remains in the
  measurement report with the invalidation record superseding it
  (supersession-not-rewrite applied to outcomes)
- absence of entries is recorded explicitly — consumers distinguish
  "no invalidations" from "no invalidation record"

## 4. Binding and versioning notes

v0 is the first and only version.

### Changelog

- 2026-12-06: initial canonical spec
