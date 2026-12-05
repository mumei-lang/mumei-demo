# Canonical layout spec — `mumei-demo.iteration2-evaluation-plan/v2`

Status: canonical. Registry-bound in `schemas/registry.json`. Versioning rules
per `docs/analysis/2026-12-06-schema-registry-design.md`.

## 1. Artifact identity

The frozen evaluation plan emitted by `scripts/generate_iteration2_freeze_plan.py`
— the immutable measurement contract for one iteration-2 round: cohort
composition, baseline label bindings, classification decision-table reference,
executor pin, negative controls, vacuity control declaration. The plan digest
(`plan_digest`) is the round's primary reproducibility pin.

## 2. Layout

Top-level keys: `schema_version`, `cohorts`, `classification`,
`candidate_generation`, `measurement_executor`, `negative_controls`,
`vacuity_control`, `digest_manifest`, `baseline_composition` (per cohort),
`declared_iteration1_visible_rows`, `admission_vocabulary_boundary`,
`arithmetic_semantics_assumption`, `post_outcome_invalidation`, `plan_digest`.

`cohorts` is an object keyed by cohort name (`training`, `confirmatory`,
`held_out`, `auxiliary`), each entry carrying: `keys` (row key list),
`role`, `selection_rule`, `denominators`, `baseline_labels`,
`baseline_labels_binding`, `baseline_composition`.

## 3. Field semantics

- `schema_version` is exactly the string `mumei-demo.iteration2-evaluation-plan/v2`
- `plan_digest` binds the plan bytes; measurement manifests reference it, and
  any plan/regeneration divergence is a fail-closed integrity event
- cohort `keys` are corpus positions `(id, run)` — never candidate identities
  (candidate-ID stability design, #705)
- v2 differs from v1 by the v2-schema validation surface; both versions are
  permanent siblings — v1 is frozen, never emitted again

## 4. Binding and versioning notes

The plan is immutable once frozen for a round — mid-round modification is
prohibited by the pre-registration protocol. A new round emits a new plan;
the schema version does not change unless the layout changes incompatibly.

### Changelog

- 2026-12-06: initial canonical spec, documenting the round-6 as-built layout


## Changelog

- 2026-12-06: compatible optional addition — top-level `lane` key ("protection" or "naturalistic", closed set) records split-lanes identity for round-7+ plans. Absent in rounds 1-6 plans; validation treats it as optional-when-present. Schema string unchanged per versioning rules.
