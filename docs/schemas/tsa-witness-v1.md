# Canonical layout spec — `mumei-demo.tsa-witness/v1`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

RFC-3161 TSA witness metadata (`tsa-witness.json`), written by
`scripts/tsa_witness.py` alongside the token file (`tsa-witness.tsr`).

## 2. Layout

Exact keys: `schema`, `chain_head`, `tsa_url`, `token_file`, `produced_at`,
`gentime`, `token_sha256`.

- `schema` — exactly `mumei-demo.tsa-witness/v1`
- `chain_head` — the witnessed chain head digest
- `tsa_url` — timestamp authority endpoint
- `token_file` — exactly `tsa-witness.tsr`
- `produced_at` — UTC production timestamp; `gentime` — the TSA-signed
  gentime extracted from the token (the cryptographic time assertion)
- `token_sha256` — digest of the token bytes

## 3. Binding and versioning notes

Acquisition failure never fails the pipeline — the grade degrades explicitly
and the artifact is simply absent; an absent TSA witness is never rewritten
or fabricated. Test tokens are self-signed helpers, never production evidence.

## 4. Changelog

- v1 (2026-12-06): initial binding — schema registry batch D.
