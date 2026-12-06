# Canonical layout spec — `mumei-demo.chain-evidence/v4`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Producer metadata document of a chain-evidence directory, written by
`scripts/run_chain_evidence.py` as `chain-evidence.json` and independently
verified by `scripts/verify_chain_evidence.py`.

## 2. Layout

Exact top-level keys: `schema_version`, `producer`, `artifacts`, `claims`,
`links_not_established`.

- `schema_version` — exactly `mumei-demo.chain-evidence/v4` (note: the key is
  `schema_version`, not `schema` — producer-bound, never renamed in place)
- `producer` — object carrying the verifier version identity
- `artifacts` — map of relative artifact path to sha256 digest, including
  witness artifacts (sigsum/tsa metadata+proof files) when present
- `claims` — exactly the keys `source_sha256`, `certificate_hash`,
  `bundle_certificate_hash`, `build_id`, `chain_head`
- `links_not_established` — verbatim honest-boundary vocabulary listing the
  joins this evidence does not establish; never silent omission

## 3. Binding and versioning notes

The artifact binds artifact digests and claims; it never asserts the links in
`links_not_established` — those remain producer-declared until independently
verified by the consumer checker (schema `mumei-demo.chain-evidence-check/v7`).

### Changelog

- 2026-12-06: initial canonical spec
