# Execution-chain lane state

Continuous verification lane state for the witnessing-lite execution-chain
workflow (`.github/workflows/execution-chain-lane.yml`).

- `execution-log.jsonl` — the running Phase A chain produced by repeated
  `mumei verify` runs in this workspace. Append-only; the workflow commits the
  extended log back to the repository.
- `ledger.jsonl` — consumer-controlled publication ledger
  (`mumei-demo.chain-head-publication/v1` entries). Each workflow run
  continuity-checks the chain against the newest published head before
  appending, then publishes the new head.

Operational caveat (witnessless limit): this detects history edits and
rollback/regeneration **relative to the committed ledger** — rewriting both
the log and the ledger in a single commit is visible in git history but not
machine-blocked; wholesale regeneration with full git-history control remains
out of scope (Phase B/C territory). See
`docs/analysis/2026-11-30-execution-chain-phase-a-value.md`.
