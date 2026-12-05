# Canonical layout spec — `mumei-demo.iteration2-candidate-manifest/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

The generation workspace's adopted-candidate index — the complete enumeration
of which candidate bytes occupy which corpus rows for one round, with
digests. Together with `refusals.json` it must exactly cover the round's row
universe (exact coverage invariant).

## 2. Layout

Top-level keys: `schema_version`, `entries`. Each entry carries `cohort_key`
(`id`, `run`), the candidate digest, and generation metadata.

## 3. Field semantics

- `schema_version` is exactly `mumei-demo.iteration2-candidate-manifest/v0`
- entries are keyed by corpus position, never by candidate identity — the
  same candidate bytes may occupy multiple rows; distinct-digest counting is
  a derived measurement fact (candidate-ID stability design, #705)
- exact coverage: entries ∪ refusals = all rows of the round's corpus plan;
  overlap must be empty; both directions fail closed in validation

## 4. Binding and versioning notes

v0 is the first and only version.

### Changelog

- 2026-12-06: initial canonical spec, documenting the round-6 as-built layout
