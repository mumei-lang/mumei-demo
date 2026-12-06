# Canonical layout spec — iteration-2 machinery family

Status: canonical. Registry-bound in `schemas/registry.json`. One document
binding `mumei-demo.replay-witness-evaluation/v0`,
`mumei-demo.replay-witness-evaluation/v1`,
`mumei-demo.iteration2-candidate-admission/v1`,
`mumei-demo.iteration2-round7-corpus-authoring/v0`.

## 1. Artifact identities and layouts

### replay-witness-evaluation/v0 and /v1

Written by `scripts/replay_requires_witness.py`. Keys: `schema`, `atom`,
`plan_digest`, `control_spec_sha256`, `extraction` (witness stripped),
`boundary`, `outcome_blind`, plus `verdict`/`reason` when not established.

- `outcome_blind` verbatim: "inputs are candidate bytes, the optional plan
  digest, and the control witness only — measurement outcomes/reports are
  never read"
- extraction failure ⇒ `verdict` exactly `not_established` with reason
- v1 adds auxiliary `witness_raw_values` (conditional: required-when-
  extracted, never fabricated when extraction fails) — both versions are
  honest schema declarations; consumers accept either per conditional
  semantics (#672/#702)

### iteration2-candidate-admission/v1

Admission schema version constant in
`scripts/validate_iteration2_evaluation_plan.py` — candidate admission
validates against exact schema literals with canonicalization
`json-utf8-sort-keys-compact-excluding-plan_digest`.

### iteration2-round7-corpus-authoring/v0

Round-7 corpus extension authoring report. Keys: `schema`, `method`,
`authored_count`, `rows` (each `id`, `run`, `base_run`, `requires_sha256`,
`ensures_sha256`, `verification` exactly `canonical-conjunct-set-equality`).
`method` verbatim records: surface-only conjunct restructuring — run6
reversed conjunct order bare, run7 original order single-parenthesized;
canonical conjunct-set equality verified fail-closed; byte-distinctness
from every existing run verified fail-closed; outcomes copied verbatim from
the base run; scope confirmatory/auxiliary defects only per pre-registration
#713 power-first extension C1. Byte-identical surface forms are refused
fail-closed.

## 2. Changelog

- 2026-12-06: initial binding — schema registry batch D.
