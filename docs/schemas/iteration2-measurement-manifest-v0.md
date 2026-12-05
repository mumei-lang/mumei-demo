# Canonical layout spec — `mumei-demo.iteration2-measurement-manifest/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

The measurement completion manifest emitted by `scripts/measure_iteration2.py`
— the machine-checkable declaration that measurement is complete for the
cohorts it names. Absence of this manifest means measurement is not complete
and no outcomes are evidence (verbatim completion declaration semantics).

## 2. Layout

Top-level keys: `schema_version`, `evaluation_plan_digest`,
`executor_identity`, `cohorts_measured`, `completion_declaration`,
`invalidation_declaration`, `actor_identity`, `artifact_access_log`,
`declared_timestamp`, `trust_boundary`.

## 3. Field semantics

- `schema_version` is exactly `mumei-demo.iteration2-measurement-manifest/v0`
- `evaluation_plan_digest` must equal the frozen plan digest; divergence is a
  fail-closed integrity event
- `executor_identity.binary_sha256` pins the executor bytes; the pin
  declaration states the binary identity is pinned by digest, never by path
- `cohorts_measured` enumerates exactly the cohorts with measured evidence;
  cohorts with zero adopted rows (all-refused) are absent — their absence is
  honest evidence of nothing-to-measure, never an omission defect
- `completion_declaration` is verbatim contract text; consumers validate
  presence, not paraphrase

## 4. Binding and versioning notes

v0 is the first and only version. Compatible additions may keep v0 with a
changelog entry here.

### Changelog

- 2026-12-06: initial canonical spec, documenting the round-6 as-built layout
