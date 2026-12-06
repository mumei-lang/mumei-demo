# Canonical layout spec — `mumei-demo.iteration2-measurement-report/v1`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

The per-cohort measurement outcome report emitted by
`scripts/measure_iteration2.py` (`report.<cohort>.json`) — the primary
measured-evidence artifact of an iteration-2 round: per-row classifications
with outcome evidence, witness retention, vacuity control evidence, and
operational failure declarations.

## 2. Layout

Top-level keys: `schema_version`, `cohort`, `evaluation_plan_digest`,
`aggregation`, `rows`, `synthetic`. Each row carries: `cohort_key`,
`classification`, `baseline_label_reference`,
`post_replacement_buggy_outcome`, `post_replacement_fixed_outcome`,
`baseline_witness_retention`, `vacuity_control_evidence`,
`candidate_artifact`, `evidence_artifacts`, `operational_failure`.

## 3. Field semantics

- `schema_version` is exactly `mumei-demo.iteration2-measurement-report/v1`
- `classification` uses the decision-table vocabulary exactly —
  `false_acceptance_resolution` / `not_resolved` / `not_established` /
  `correct_behavior_retained` / `regression`; vocabulary drift is a
  fail-closed integrity event
- `operational_failure` null means none; non-null rows are first-class
  statistics excluded from outcome denominators, never silently dropped
- `baseline_witness_retention` carries verdict `retained`/`excluded`/`unknown`
  with provenance classification; since the round-5 incident hardening (#692),
  an unreadable witness manifest fails measurement closed — retention is
  auxiliary evidence and never enters the classification decision table
- `synthetic` marks fixture-generated rows; production measurement rows are
  never synthetic

## 4. Binding and versioning notes

v1 rows bind `evaluation_plan_digest`; a report whose plan digest diverges
from the round's frozen plan is invalid. v0 is frozen (pre-v2-schema
validation surface), never emitted again.

### Changelog

- 2026-12-06: initial canonical spec, documenting the round-6 as-built layout
- 2026-12-06: compatible optional addition — row field `candidate_id`
  (`cand-<first 16 lowercase hex of candidate_artifact.sha256>`), the content
  identity axis of the candidate-ID stability design
  (docs/analysis/2026-12-06-candidate-id-stability-design.md). Consumers must
  tolerate presence and absence alike; when present it must exactly match the
  row's candidate artifact digest. No version bump per the schema versioning
  rules for additive optional fields
