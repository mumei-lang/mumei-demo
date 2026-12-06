# Canonical layout spec — `mumei-demo.sigsum-witness/v1`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Sigsum witness acquisition metadata (`sigsum-witness.json`), written by
`scripts/sigsum_witness.py` alongside the proof file (`sigsum-proof.txt`).

## 2. Layout

Exact keys: `schema`, `chain_head`, `log_url`, `log_keyhash`,
`submitter_keyhash`, `submitter_public_key`, `proof_file`,
`collection_status`, `submitted_at`.

- `schema` — exactly `mumei-demo.sigsum-witness/v1`
- `chain_head` — the witnessed chain head digest
- `log_url` / `log_keyhash` — target sigsum log identity
- `submitter_keyhash` / `submitter_public_key` — submitter identity
- `proof_file` — exactly `sigsum-proof.txt` when `collection_status` is
  `complete`, otherwise null — absence of the proof is explicit, never silent
- `collection_status` — witness collection outcome vocabulary
- `submitted_at` — UTC submission timestamp

## 3. Binding and versioning notes

The witness binds a chain head to public transparency-log presence; it never
asserts the correctness of the witnessed content. The expected-digest
registry is line-based text, idempotent under re-submission.

## 4. Changelog

- v1 (2026-12-06): initial binding — schema registry batch D.
