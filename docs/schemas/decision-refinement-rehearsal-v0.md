# Canonical layout spec — `mumei-demo.decision-refinement-rehearsal/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Rehearsal record of the decision-refinement machinery
(`scripts/run_decision_rehearsal.py`): narrow-domain and reformulate decision
paths exercised on copied lanes with rehearsal labels, lane digests before
and after, failing closed if any real-lane byte changes.

## 2. Field semantics

- rehearsal records are explicitly labeled rehearsal evidence — a
  human-external record is never accepted on this path
- open decision targets are both `needs_review` and `unformalized` rows —
  treating unformalized rows as closed would silently reject legitimate
  decisions
- ingestion of a real decision uses the same machinery minus the rehearsal
  labels, and that path requires a separate concrete human decision event by
  design

### Changelog

- 2026-12-06: initial canonical spec
