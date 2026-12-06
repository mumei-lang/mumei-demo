# Canonical layout spec — `mumei-demo.human-decision-application/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Record of applying an ingested human decision to copied lanes only, produced
by `scripts/apply_ingested_decision.py`. The machinery is identical to what a
real qualifying event would use — the only difference is the provenance of
the pinned event record, which the artifact carries honestly (test-fixture vs
retrieval-recorded).

## 2. Field semantics

- application mutates copied lanes only; lane digests before and after are
  recorded and any real-lane byte change fails closed
- requirement row spans inside the requirements array are located with a real
  JSON parser (string-safe) — never regex over structure; absent or ambiguous
  rows fail closed
- a human-external record is not accepted on the rehearsal path: closing any
  real row requires a separate concrete human decision event

## 3. Binding and versioning notes

Application records are evidence of mechanical application, never of decision
validity — the ingestion validator's verdict travels with the pinned event,
not with this artifact.

### Changelog

- 2026-12-06: initial canonical spec
