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

### 2.1 Author a private cohort seed

The coordinator (or a separate adjudicator who will **not** review the packets) authors a private seed file conforming to `mumei-demo.t7c2-cohort-seed/v0` (`docs/schemas/t7c2-cohort-family-v0.md`). Production cohorts require at least 10 distinct cases covering `missing_assumption`, `weakening`, and `implementation_bug`.

The seed contains human reference adjudications and before/after contracts only. It must **not** contain `strength_relation`, `auto_provisional_eligible`, or `z3_strength_report`; those are derived from the real sibling `mumei-agent` Z3 implementation. Required per-case keys are:

```text
case_key, category, expected_verdict, atom, domain_context, source_snippet,
before_contract, after_contract, failure_classification, counterexample_summary,
reference_rationale
```

Optional key: `strength_summary`. Keep `/private/path/t7c2_seed.json` outside any directory that will be distributed to reviewers, and store it owner-only (for example `chmod 600 /private/path/t7c2_seed.json` on POSIX). Generated answer-key and built-cohort files are written with owner-only permissions by the tool.

### 2.2 Build Z3 evidence and generate the blinded bundle

From the `mumei-demo` checkout, with a sibling `mumei-agent` checkout and its `.venv` prepared (`uv sync --extra test` in `../mumei-agent` if needed). The sibling checkout must have a pinnable HEAD and no tracked uncommitted modifications; otherwise the builder fails closed instead of misattributing evidence to HEAD:

```bash
python3 scripts/t7c2_blinded_packets.py generate-from-seed \
  --seed-file /private/path/t7c2_seed.json \
  --out-dir /private/path/t7c2_bundle \
  --answer-key-out /private/path/t7c2_answer_key.json \
  --cohort-out /private/path/t7c2_built_cohort.json \
  --salt <private-random-hex-salt>
```

This one command:

1. validates the seed fail-closed;
2. runs real `mumei-agent compare_atom_specs` Z3 comparisons for every case;
3. rejects `not_checkable`, malformed, or mechanically inconsistent evidence;
4. writes the private Z3-backed cohort (`mumei-demo.t7c2-cohort/v0`);
5. writes reviewer-blinded packets sorted by blinded packet ID;
6. pins the exact built-cohort SHA-256 in `packets_manifest.json` as `cohort_file_sha256`.


Use a freshly generated random lowercase hex salt of at least 32 characters for each real cohort (for example, record the output of `openssl rand -hex 16` in the coordinator's private notes and substitute it above). The salt is not a credential, but it must not be shared with reviewers because packet IDs are deterministic digests of `salt:case_key`; the answer key records the salt used for the generated bundle.

If the sibling checkout is elsewhere or the venv interpreter is not auto-detected, add:

```bash
  --mumei-agent-repo /path/to/mumei-agent \
  --mumei-agent-python /path/to/mumei-agent/.venv/bin/python
```

`MUMEI_AGENT_PYTHON` may also point at the venv interpreter. Use `--z3-timeout-ms` only when a cohort-specific solver budget is intentionally chosen; the default is 2000 ms per case.

To build the private cohort without generating packets (for adjudicator inspection before distribution):

```bash
python3 scripts/t7c2_blinded_packets.py build-cohort \
  --seed-file /private/path/t7c2_seed.json \
  --output /private/path/t7c2_built_cohort.json
```

For an already-built private cohort, packet generation remains available as:

```bash
python3 scripts/t7c2_blinded_packets.py generate \
  --cohort-file /private/path/t7c2_built_cohort.json \
  --out-dir /private/path/t7c2_bundle \
  --answer-key-out /private/path/t7c2_answer_key.json \
  --salt <private-random-hex-salt>
```

### 2.3 Package reviewer-safe distribution deterministically

Do not zip `packets/*.json` by hand. Validate and package the generated bundle fail-closed, with the private answer key supplied explicitly when it is outside the bundle directory:

```bash
python3 scripts/package_blinded_reviewer_distribution.py package \
  --workflow t7c2 \
  --input-dir /private/path/t7c2_bundle \
  --answer-key /private/path/t7c2_answer_key.json \
  --output-zip /private/path/t7c2_reviewer_distribution.zip \
  --report-out /private/path/t7c2_reviewer_distribution_report.json \
  --private-inventory-out /private/path/t7c2_private_digest_inventory.json \
  --private-artifact /private/path/t7c2_seed.json \
  --private-artifact /private/path/t7c2_built_cohort.json
```

The zip contains only `packets/<packet-id>.json` and `verdict_sheet_template.json` with fixed metadata and canonical ordering. The report pins zip SHA-256, byte length, file count, and per-member digests. The inventory contains only excluded private-artifact digests/byte lengths, never private bytes. `--allow-rehearsal` exists only for synthetic fixture validation and must not be used for measurement distribution.

### 2.4 Distribute ONLY reviewer-safe files

Send each independent human reviewer (never synthetic/AI identifiers; at least one reviewer per packet, and use two or more when inter-rater agreement is desired):

- the validated reviewer distribution zip, whose digest is pinned in the package report
- one fresh copy of `verdict_sheet_template.json`, renamed e.g. `verdicts_reviewer_a.json`, `verdicts_reviewer_b.json`

**Sequester (NEVER send to reviewers)**:

- `/private/path/t7c2_seed.json`
- `/private/path/t7c2_built_cohort.json`
- `/private/path/t7c2_answer_key.json`

Allowed reviewer verdicts per packet: `approve_spec_change`, `reject_spec_change`, `fix_implementation`, `needs_more_context`. Each reviewer must explicitly set both `reviewer_is_independent_human` and `not_packet_author_attestation` to `true` in their returned sheet; the template ships both as `false` so attestations cannot be inherited by accident.

### 2.5 Score completed human verdict sheets

Score independently returned sheets fail-closed (manifest/answer-key digest mismatch, synthetic reviewer IDs, rehearsal cohorts, missing Z3 evidence, or under-sized coverage all stay `not-measurable`):

```bash
python3 scripts/t7c2_blinded_packets.py score \
  --manifest /private/path/t7c2_bundle/packets_manifest.json \
  --answer-key /private/path/t7c2_answer_key.json \
  --verdicts /private/path/verdicts_reviewer_a.json \
              /private/path/verdicts_reviewer_b.json \
  --output /private/path/t7c2_score_report.json
```

The score report is measurement evidence only when it is derived from real independent human verdict sheets. Packet generation alone never changes T7 C2 from `not-measurable`.

## 3. Digest Pins

| Artifact | SHA-256 |
|---|---|
| `scenarios/real_migration_payment_ledger/decision_packets/P6.json` | `a5c269bf56dcb7400f9ae1bac81dcc62a0c87afc554691b1df235cb5261c932d` |
| `scenarios/real_migration_payment_ledger/decision_packets/L3.json` | `20ab15eeb2b73a7214bb0241109f97f6d2b6384aee25d4fc2e22c986443ec0ad` |
| `scenarios/real_migration_payment_ledger/decision_packets/L5.json` | `976a2190d7caaade5ffb3a6f423ff676f37c5c316374bd3898e224c4d3500eff` |
| `scenarios/real_migration_ymd2ord/decision_packets/R7.json` | `ba7a91403613298ce4cd5a6ba02d1f05e2f8e574774e118f189c09f29e32839e` |
| `scenarios/real_migration_ymd2ord/decision_packets/R10.json` | `1afedf740a260665bd7f6430df83de3ad64a5dce9e201ca1b64c8091ac196252` |
