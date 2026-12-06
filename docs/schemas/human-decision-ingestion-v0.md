# Canonical layout spec — `mumei-demo.human-decision-ingestion/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Offline ingestion record produced by `scripts/ingest_human_decision.py` when
consuming a pinned external decision event (`mumei-demo.external-decision-event/v0`).
The ingestion validator — never the retrieval machinery — judges decision
validity, actor authority, and target selection.

## 2. Field semantics

- the actor must be in the pinned authorized-actor policy
  (`mumei-demo.decision-actor-policy/v0`); bot/agent accounts are rejected even
  if allowlisted by mistake — GitHub comment ability is not decision authority
- exactly one well-formed command block carries a decision; duplicate keys in
  any parsed object fail closed
- ingestion validates against open rows: both `needs_review` and
  `unformalized` statuses are legitimate decision targets

## 3. Binding and versioning notes

An ingestion record is producer-declared evidence about a pinned external
event — it never upgrades the decision beyond a business/domain decision
record, and the approval-laundering vocabulary scan applies to its surface.

### Changelog

- 2026-12-06: initial canonical spec
