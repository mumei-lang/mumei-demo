# Canonical layout spec — lane evidence pack family v0

Status: canonical. Registry-bound in `schemas/registry.json`. One document
binding `mumei-demo.easter3-evidence-pack/v0` and
`mumei-demo.payment-ledger-evidence-pack/v0`.

## 1. Artifact identity

Committed lane evidence packs (`scenarios/real_migration_*/evidence/pack.json`).
Artifact-resident literals: the packs are committed scenario evidence, so the
schema strings live in artifact bytes and lane tests rather than in producer
scripts — the registry's script scan cannot discover them, and they are
registered declaratively (see the builder's ARTIFACT_RESIDENT_SCHEMAS).

## 2. Layout

Shared keys across the family: `schema`, `artifacts`, `candidate`,
`producer_metadata_note`, plus lane-specific boundary keys.

- `schema` — exactly the lane's literal, never interchangeable
- `artifacts` — digested artifact rows the pack carries
- `candidate` — the candidate the evidence is about
- `producer_metadata_note` / `producer_metadata_taxonomy_version` —
  producer metadata declarations (payment-ledger carries the taxonomy
  version; easter3 carries `producer_boundary` /
  `consumer_recheck_boundary` instead) — boundary keys are verbatim honesty
  boundaries separating producer-declared content from what a consumer
  recheck can establish
- `never_established` — explicit null/vocabulary where present: the pack
  never silently omits what it does not establish

## 3. Binding and versioning notes

The packs are finite lane evidence — never semantic equivalence, approval,
correctness, or adequacy. The lane golden-path checks pin producer classes
(`EXPECTED_PRODUCER_CLASSES` in the payment-ledger check) so a pack whose
producer provenance drifts fails the lane check.

## 4. Changelog

- v0 (2026-12-06): initial binding — crosscheck gap resolution (consumer-pilot
  #263 honest inventory items).
