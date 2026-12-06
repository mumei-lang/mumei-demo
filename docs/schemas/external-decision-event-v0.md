# Canonical layout spec — `mumei-demo.external-decision-event/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Pinned record of a live-retrieved external decision event (a GitHub issue
comment or PR review), produced by `scripts/retrieve_decision_event.py` —
read-only retrieval machinery binding API bytes honestly for offline
ingestion.

## 2. Field semantics

- RETRIEVAL ONLY: the producing machinery never judges decision validity,
  actor authority, or target selection — that is the offline ingestion
  validator's job
- a retrieval record is NOT proof of external truth: it records that at
  retrieval time the API returned these bytes for this endpoint; downstream
  consumers keep classifying the chain as retrieval-recorded,
  producer-declared evidence — never independent verification
- no secrets in any output: authentication is delegated to the `gh` CLI or
  the caller's environment; token values never enter arguments, stdout, or
  artifacts
- deterministic normalization: the record is byte-stable for the same API
  bytes except for the operational retrieval timestamp

### Changelog

- 2026-12-06: initial canonical spec
