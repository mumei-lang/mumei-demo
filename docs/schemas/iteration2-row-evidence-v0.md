# Canonical layout spec — `mumei-demo.iteration2-row-evidence/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Per-row evidence tree artifacts under `iteration2/row-evidence/<defect_id>/run<n>/`
in evidence bundles — the executor outputs, retention evaluations, and vacuity
artifacts supporting one measured row. Row evidence is the replay substrate:
the consumer recomputes classifications from these bytes, never trusts the
report transcription.

## 2. Layout

Directory-per-row layout; JSON artifacts carry `schema_version`
`mumei-demo.iteration2-row-evidence/v0` with per-row binding fields
(cohort key, artifact digests, verdicts).

## 3. Field semantics

- every artifact in the tree is digest-referenced from the bundle manifest;
  unreferenced bytes are not evidence
- executor outcome bytes are verbatim subprocess output — transcription or
  normalization is prohibited (exact replay byte-equality requirement)
- retention evaluation artifacts carry the `artifact_reason` field since the
  #692 hardening — a `not_established` verdict without a recorded reason is a
  structural inconsistency and fails closed

## 4. Binding and versioning notes

v0 is the first and only version.

### Changelog

- 2026-12-06: initial canonical spec, documenting the round-6 as-built layout
