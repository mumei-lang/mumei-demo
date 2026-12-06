# Canonical layout spec — `mumei-demo.chain-head-publication/v1`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Consumer-controlled append-only ledger entry recording the publication of an
execution chain head, written by `scripts/publish_execution_chain_head.py`
and consumed by `scripts/check_execution_chain_continuity.py`. Because the
ledger is consumer-controlled, a producer rewriting history cannot erase past
publications.

## 2. Layout

JSONL ledger, one entry per line. Exact keys per entry:

- `schema` — exactly `mumei-demo.chain-head-publication/v1`
- `chain_head` — the published head digest
- `records` — integer record count at publication time
- `published_at` — UTC ISO-8601 timestamp
- `lane` — optional lane name; entries are filtered by lane when present

## 3. Continuity semantics

A presented chain is continuous when its head descends from the latest
published head (descendant continuation) or equals it exactly (no new
verifications since publication); anything else means the lane's history was
rolled back or regenerated — exactly the wholesale-regeneration class a
witnessless chain cannot catch on its own. Publication refuses inconsistent
chains fail-closed.

### Changelog

- 2026-12-06: initial canonical spec
