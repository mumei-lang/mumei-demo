# Canonical layout spec — `mumei-demo.iteration2-generation-refusals/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

The per-round enumeration of generation-refused rows — rows where the model
declined to emit a candidate under the prompt escape hatch. Refusals are
first-class measurement statistics (M3 honesty), never defects, and are
excluded from every measured denominator while remaining fully visible.

## 2. Layout

Top-level keys: `schema_version`, `entries`. Each entry carries `cohort_key`
(`id`, `run`) plus refusal provenance.

## 3. Field semantics

- `schema_version` is exactly `mumei-demo.iteration2-generation-refusals/v0`
- exact coverage invariant: entries ∪ candidate manifest entries = the round's
  full row universe, with empty overlap — both directions fail closed
- entries record verbatim-FAIL refusals only; parse/provider/guard rejections
  are a disjoint operational-failure class and never appear here
- refusal counts are round-over-round comparable only with the guidance
  revision context — round-6's 44/75 under R3 copy prohibition vs round-5's
  10/41 is guidance-conditional evidence, never a model-quality trend

## 4. Binding and versioning notes

v0 is the first and only version.

### Changelog

- 2026-12-06: initial canonical spec, documenting the round-6 as-built layout
