# Human Decision Backlog (`#565`) & T7 C2 External Reviewer Distribution Kit

- **Date**: 2026-12-09
- **Tracking issue**: `mumei-lang/mumei-demo#565`
- **T7 C2 preregistration**: `docs/analysis/2026-12-08-oss-audit-and-human-review-t7c2-preregistration.md` (`mumei-demo#802`)
- **T7 C2 CLI**: `scripts/t7c2_blinded_packets.py` (`mumei-demo#803`)
- **Boundary**: This kit prepares human review only. It does **not** record, fabricate, or imply any human approval, rejection, adequacy, or T7 C2 measurement (`t7_c2_status` remains `not-measurable` until real external human verdict sheets are scored).

## 1. Remaining Open `#565` Human-Decision Packets (5 Rows)

Previously recorded application proofs already exist under `proofs/human-decision-application/` for `easter3-r2`, `ymd2ord-r11`, `payment-ledger-p1`, `payment-ledger-l2`, `payment-ledger-p7` (`#583`), and `payment-ledger-l6` (`#584`).

The **5 remaining open rows** on disk are pinned below (stale packet digests fail closed via `tests/test_human_decision_reviewer_kit.py`):

| Lane | Row | Current Status | Recommendation (advisory only) | Decision Surface | Packet Path | Packet SHA-256 |
|---|---|---|---|---|---|---|
| `real_migration_payment_ledger` | `P6` | `needs_review` | `defer` (applied) | `mumei-demo#582` | `scenarios/real_migration_payment_ledger/decision_packets/P6.json` | `a5c269bf56dcb7400f9ae1bac81dcc62a0c87afc554691b1df235cb5261c932d` |
| `real_migration_payment_ledger` | `L3` | `unformalized` | `defer` (applied) | `mumei-demo#808` | `scenarios/real_migration_payment_ledger/decision_packets/L3.json` | `20ab15eeb2b73a7214bb0241109f97f6d2b6384aee25d4fc2e22c986443ec0ad` |
| `real_migration_payment_ledger` | `L5` | `unformalized` | `defer` (applied) | `mumei-demo#809` | `scenarios/real_migration_payment_ledger/decision_packets/L5.json` | `976a2190d7caaade5ffb3a6f423ff676f37c5c316374bd3898e224c4d3500eff` |
| `real_migration_ymd2ord` | `R7` | `unformalized` | `defer` (applied) | `mumei-demo#810` | `scenarios/real_migration_ymd2ord/decision_packets/R7.json` | `ba7a91403613298ce4cd5a6ba02d1f05e2f8e574774e118f189c09f29e32839e` |
| `real_migration_ymd2ord` | `R10` | `unformalized` | `defer` (applied) | `mumei-demo#811` | `scenarios/real_migration_ymd2ord/decision_packets/R10.json` | `1afedf740a260665bd7f6430df83de3ad64a5dce9e201ca1b64c8091ac196252` |

### Blank Structured Decision Template (for Human Posting)

To settle an open row, a human reviewer posts **only** the raw JSON object below (no Markdown fences or surrounding text) on the row's public GitHub issue (`#582`, `#808`–`#811`). For `narrow_domain`, use `mumei-demo.human-decision-command/v1` with an explicit `domain_restriction` object (`atom`, `clause_type`, `parameter`, `added_constraint`):

```json
{
  "schema": "mumei-demo.human-decision-command/v0",
  "lane": "<real_migration_payment_ledger|real_migration_ymd2ord>",
  "requirement_id": "<P6|L3|L5|R7|R10>",
  "decision": "<accept|reject|narrow_domain|defer|reformulate>",
  "affected_rows": [],
  "rationale": "<human reviewer rationale>"
}
```

## 2. T7 C2 Blinded Human-Review Distribution Runbook

1. **Coordinator generates blinded bundle from a private external cohort** (minimum 10 distinct cases covering `missing_assumption`, `weakening`, and `implementation_bug`, each carrying a Z3-backed strength report):

   ```bash
   python3 scripts/t7c2_blinded_packets.py generate \
     --cohort-file /private/path/t7c2_cohort.json \
     --out-dir /private/path/t7c2_bundle \
     --answer-key-out /private/path/t7c2_answer_key.json \
     --salt v075-external-cohort-1
   ```

2. **Distribute ONLY reviewer-safe files** to each independent human reviewer (minimum 2 reviewers, never synthetic/AI identifiers):
   - Send: `packets/*.json` + a fresh copy of `verdict_sheet_template.json` (one per reviewer, renamed e.g. `verdicts_reviewer_a.json`, `verdicts_reviewer_b.json`).
   - **Sequester (NEVER send to reviewers)**: `/private/path/t7c2_answer_key.json` and `/private/path/t7c2_cohort.json`.
   - Allowed reviewer verdicts per packet: `approve_spec_change`, `reject_spec_change`, `fix_implementation`, `needs_more_context`.

3. **Coordinator scores completed human verdict sheets independently** (fail-closed on manifest/answer-key digest mismatch, synthetic reviewer IDs, or rehearsal cohorts):

   ```bash
   python3 scripts/t7c2_blinded_packets.py score \
     --manifest /private/path/t7c2_bundle/packets_manifest.json \
     --answer-key /private/path/t7c2_answer_key.json \
     --verdicts /private/path/verdicts_reviewer_a.json \
                /private/path/verdicts_reviewer_b.json \
     --output /private/path/t7c2_score_report.json
   ```

## 3. Digest Pins

| Artifact | SHA-256 |
|---|---|
| `scenarios/real_migration_payment_ledger/decision_packets/P6.json` | `a5c269bf56dcb7400f9ae1bac81dcc62a0c87afc554691b1df235cb5261c932d` |
| `scenarios/real_migration_payment_ledger/decision_packets/L3.json` | `20ab15eeb2b73a7214bb0241109f97f6d2b6384aee25d4fc2e22c986443ec0ad` |
| `scenarios/real_migration_payment_ledger/decision_packets/L5.json` | `976a2190d7caaade5ffb3a6f423ff676f37c5c316374bd3898e224c4d3500eff` |
| `scenarios/real_migration_ymd2ord/decision_packets/R7.json` | `ba7a91403613298ce4cd5a6ba02d1f05e2f8e574774e118f189c09f29e32839e` |
| `scenarios/real_migration_ymd2ord/decision_packets/R10.json` | `1afedf740a260665bd7f6430df83de3ad64a5dce9e201ca1b64c8091ac196252` |
