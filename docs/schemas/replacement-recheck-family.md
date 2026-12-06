# Canonical layout spec — replacement-recheck family

Status: canonical. Registry-bound in `schemas/registry.json`. One document
binding `mumei-demo.replacement-recheck-classification/v1`,
`mumei-demo.replacement-recheck-pin/v0`,
`mumei-demo.replacement-implementation-recheck/v0`.

## 1. Artifact identities

All three are written/consumed inside `scripts/measure_replacement_recheck.py`.

## 2. Layouts

### replacement-recheck-classification/v1 (classification freeze)

Exact keys: `schema`, `false_acceptance_resolution`,
`over_strengthening_indicator`, `regression`, `not_established` — the frozen
decision table in prose form. Verbatim entries:

- false_acceptance_resolution: "baseline FA row AND post buggy refuted AND
  post fixed proven AND vacuity control pass"
- over_strengthening_indicator: "post buggy refuted AND post fixed not
  proven"
- regression: "baseline correct-behavior row whose post outcomes degrade"
- not_established: "missing/no replacement, digest mismatch, solver
  operational failure, control failure, or neither-FA-nor-correct baseline;
  never hidden from the denominator"

### replacement-recheck-pin/v0 (PINNED_SOURCE.json)

Vendored-input provenance pin. `producer_repo` must be exactly
`mumei-lang/mumei-agent`; `producer_commit` exactly 40 lowercase hex.
Missing/unparseable/mismatched pins fail closed — no evidence of which
producer bytes were consumed means no measurement.

### replacement-implementation-recheck/v0 (measurement report)

Keys include `schema`, `measurement_integrity`, `problems`,
`status_meaning`, `producer_commit_consumed`, `classification_freeze`,
`frozen_cohort_keys` (primary/auxiliary), `pins`, `aggregation`, `rows`,
`boundary`. `status_meaning` verbatim: "measurement_integrity is integrity
of the measurement pipeline only — pre-registered pins recorded,
denominators frozen, inputs digest-bound. It is never a semantic outcome
claim: a pass does not mean any false acceptance was resolved."

## 3. Binding and versioning notes

NEVER_ESTABLISHED vocabulary (verbatim): live defect detection,
original-language implementation correctness, specification adequacy,
approval, semantic equivalence — the measurement never claims any of these.

## 4. Changelog

- 2026-12-06: initial binding — schema registry batch D.
