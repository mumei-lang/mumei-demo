# Execution-chain lane runbook

Continuous-lane production wiring for the Phase A execution chain: `.github/workflows/execution-chain-lane.yml` (weekly + manual dispatch).

## What the lane does

1. Checks out the committed lane state (`execution-chain-lane/execution-log.jsonl`, `ledger.jsonl`).
2. **Continuity-gates before extending**: the committed chain must be a continuation of the newest published head (or exactly it). A regeneration or rollback fails the run before any new entries are added.
3. Extends the chain with real `mumei verify` runs in a scratch workspace seeded from the committed log.
4. Consumer-verifies the extended chain (`check_execution_chain.py` — never the producer's own verify-chain), continuity-checks again, publishes the new head to the ledger, and commits both state files back.
5. Uploads log + ledger + lane cost as artifacts.

## Measured cost

Lane verification wall time: ~62 ms for 3 verify runs on the reference probe (~20 ms per verify including log append). Chain verification ~1 ms per 50 entries, continuity check and ledger operations sub-millisecond. **The lane cost is dominated by the mumei build**, which is cargo-cached; the chain operations are noise. The weekly cadence keeps total cost negligible.

## Operational caveats — read before relying on the lane

- **Witnessless limit**: the lane detects history edits, rollback, and wholesale regeneration *relative to the committed ledger* — because continuity is checked against publication history the producer cannot rewrite without rewriting git history. What it does not machine-block: rewriting log and ledger together in a single commit (visible in git history, reviewer responsibility), or full regeneration by whoever controls the repository. That residual class is Phase B/C territory; see `docs/analysis/2026-11-30-execution-chain-phase-a-value.md`.
- Timestamps in chain entries are producer-declared; ordering is the only temporal guarantee (clock-authenticity policy).
- Chain integrity says nothing about input correctness — it proves the recorded verifications happened in order and unedited, not that the right thing was verified.
- If the continuity gate fails, do not re-seed the lane silently: investigate as a potential tampering event first, then re-initialize only with a documented genesis publication.
