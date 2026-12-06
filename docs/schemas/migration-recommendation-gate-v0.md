# Canonical layout spec — `mumei-demo.migration-recommendation-gate/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Migration recommendation gate instance, validated by
`scripts/validate_migration_recommendation_gate.py` (`validate_gate_instance`)
returning exact-conformance problems.

## 2. Validation semantics (consumer contract)

- `evidence_root` cross-checking: every pinned `round_manifest_sha256` is
  verified against the committed evidence bytes the artifact reference
  resolves to — pin tampering or stale pins fail closed, never silently pass
- `current_machinery_revision` staleness: a non-T-manual tier whose latest
  round was measured under a different machinery revision is stale evidence;
  the decision table degrades stale evidence to T-manual, so anything else
  is non-conformant

## 3. Binding and versioning notes

The gate binds recommendations to pinned, current evidence: neither pin
drift nor machinery drift can quietly sustain a recommendation tier.

## 4. Changelog

- v0 (2026-12-06): initial binding — schema registry batch D.
