# Canonical layout spec — `mumei-demo.iteration2-generation-freeze-handoff/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

The generation→measurement boundary artifact — the mechanical handoff binding
the frozen candidate manifest digest, byte counts, and policy identity so the
measurement lane can verify it measures exactly what generation froze, nothing
else. The freeze stop-point verification (exact coverage, digest equality) keys
off this artifact.

## 2. Layout

Top-level keys: `schema_version`, `manifest_reference`, `manifest_digest`,
`byte_count`, `refusals`, `policy_document`, `policy_id`, `provenance_class`.

## 3. Field semantics

- `schema_version` is exactly `mumei-demo.iteration2-generation-freeze-handoff/v0`
- `manifest_digest` must equal the digest of the frozen candidate manifest
  bytes in the evidence bundle; divergence is a fail-closed integrity event
- `byte_count` binds tarball or workspace byte sizes as transmitted — the
  upload/download integrity verification surface (L5 lesson)
- `provenance_class` records the generation-role lineage class verbatim
  (role-mixing integrity note surface)

## 4. Binding and versioning notes

v0 is the first and only version.

### Changelog

- 2026-12-06: initial canonical spec, documenting the round-6 as-built layout
