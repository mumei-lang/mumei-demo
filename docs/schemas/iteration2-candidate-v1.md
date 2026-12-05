# Canonical layout spec — `mumei-demo.iteration2-candidate/v1`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

One adopted generation candidate for one corpus row — the atomic input to
measurement: the model-authored replacement specification bounded by the
generation policy. Emitted per row as `candidates/<defect_id>/run<n>.json`
in generation workspaces and evidence bundles.

## 2. Layout

Top-level keys: `schema_version`, `atom`, `requires`, `ensures`, `params`,
`types`, `struct_defs`, `policy_id`, `provenance`.

## 3. Field semantics

- `schema_version` is exactly `mumei-demo.iteration2-candidate/v1`
- `ensures`/`requires` are the candidate specification text — the measurement
  target; copy-tier analysis compares these bytes against baseline and
  exemplar references per the semantic-copy canonical spec
- `policy_id` binds the generation policy digest (`policy.json`); candidates
  emitted under different policies are never comparable as same-condition
  observations
- `provenance` records generation-role lineage verbatim; it is integrity
  metadata, never a quality signal

## 4. Binding and versioning notes

Candidate bytes define candidate identity — `cand-<sha256[:16]>` per the
candidate-ID stability design (#705); the id is derivable, not embedded, in
v1. v0 is frozen (pre-policy-binding layout), never emitted again.

### Changelog

- 2026-12-06: initial canonical spec, documenting the round-6 as-built layout
