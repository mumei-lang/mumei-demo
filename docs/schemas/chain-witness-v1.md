# Canonical layout spec — `mumei-demo.chain-witness/v1`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

W2 weak external witness binding a chain head to a GitHub Actions run
identity, written by `scripts/run_chain_evidence.py` as `witness.json` only
inside a GitHub Actions run. Outside CI no witness is produced and the
time-authenticity grade degrades — never fails.

## 2. Layout

Exact keys: `schema`, `chain_head`, `produced_at`, `publication`.

- `schema` — exactly `mumei-demo.chain-witness/v1`
- `chain_head` — the chain head digest being witnessed
- `produced_at` — UTC timestamp of witness production
- `publication` — exactly the keys `kind` (exactly `github-actions-run`),
  `repository`, `run_id`, `run_attempt`, `commit_sha`, `workflow`, `server_url`

## 3. Binding and versioning notes

The binding is externally confirmable because GitHub records runs
server-side; honest limits (retention expiry, force-push, run deletion) are
documented in `docs/CLOCK_AUTHENTICITY_POLICY.md` and never erased by the
schema. The witness binds the chain head to a run — it witnesses existence
and timing, never correctness of the chain content.

### Changelog

- 2026-12-06: initial canonical spec
