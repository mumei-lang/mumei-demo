# Canonical layout spec — `mumei-demo.chain-evidence-check/v7`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Independent consumer-side verification report for a chain-evidence directory,
produced by `scripts/verify_chain_evidence.py`. This is the verifier's own
output schema — the check result, not the evidence under check (which is
`mumei-demo.chain-evidence/v4`).

## 2. Verification scope

The checker independently replays: required artifact presence, digest
recomputation against the producer's artifact map, chain folding, witness
artifact validation (github-actions-run publication keys exactly `kind`,
`repository`, `run_id`, `run_attempt`, `commit_sha`, `workflow`, `server_url`),
sigsum/tsa witness verification, and bench/bundle joins. Witness weaknesses
are honestly enumerated (retention-limited, force-push-limited, no fork
resistance) — never upgraded beyond their evidence class.

## 3. Binding and versioning notes

Version v7 is the active check schema; the check tightens over time as new
links become verifiable — tightenings are recorded in the version history,
never silent. A check report never asserts approval, correctness, adequacy,
or semantic equivalence of the verified content.

### Changelog

- 2026-12-06: initial canonical spec
