# Canonical layout spec — `mumei-demo.execution-chain-head/v1`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Zero-cost rollback/truncation control pin for an execution chain, written at
evidence-pack creation time by `scripts/build_ci_evidence_pack.py` as
`execution-chain-head.json`. The pin travels as a closed-world exception
beside the log it pins.

## 2. Layout

Exact keys:

- `schema` — exactly `mumei-demo.execution-chain-head/v1`
- `records` — integer count of chain records folded at pinning time
- `chain_head` — the chain head digest recomputed over the presented log

## 3. Verification semantics

Consumers recompute the head from the presented log; a mismatch against the
pin means the log was truncated or rolled back after sealing — without the
pin, a prefix of an honest chain is indistinguishable from a complete shorter
chain. The pin file is additive-optional for backwards compatibility with
pre-pinning packs, but a present pin that mismatches is always fatal.

### Changelog

- 2026-12-06: initial canonical spec
