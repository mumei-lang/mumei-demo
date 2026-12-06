# Canonical layout spec — `mumei-demo.decision-actor-policy/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

The pinned authorized-decision-actor policy at `policy/authorized_decision_actors.json`,
consumed fail-closed by `scripts/ingest_human_decision.py`. Malformed policy
fails closed — ingestion is impossible without a well-formed policy.

## 2. Layout

Exact keys: `schema` (exactly `mumei-demo.decision-actor-policy/v0`) and
`authorized_actors` (a list of actor identity entries).

## 3. Field semantics

- membership in the policy is necessary for decision authority; it is never
  sufficient — bot/agent accounts are rejected even if allowlisted by mistake
- the policy is producer-pinned but consumer-enforced: ingestion validates
  the actor against the pinned policy bytes, never against a mutable source

### Changelog

- 2026-12-06: initial canonical spec
