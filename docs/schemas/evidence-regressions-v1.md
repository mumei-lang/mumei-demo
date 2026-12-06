# Canonical layout spec — `mumei-demo.evidence-regressions/v1`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Synthetic artifact-mutation regression suite summary, written by
`scripts/check_evidence_regressions.py` (`run_suite`). Validates that the
evidence validation machinery fails closed on each synthetic mutation case.

## 2. Layout

Exact top-level keys at construction: `schema`, `kind`, `status`, `cases`.

- `schema` — exactly `mumei-demo.evidence-regressions/v1`
- `kind` — exactly `synthetic_artifact_mutations`
- `status` — `FAIL` at construction; rewritten to `PASS` only when every
  case matches its expected mutation outcome
- `cases` — per-case entries recording the mutation case name and the
  actual-vs-expected validation outcome; a case expectation pair is
  (overall_status, evidence_summary.status), e.g. `unchanged` expects
  (PASS, satisfied), mutations expect (FAIL, incomplete) with declared
  exceptions (`existing_failure`, `kind_pinned`, `kind_per_dependency`,
  `hash_pinned` keep evidence satisfied)

## 3. Binding and versioning notes

The regression output directory must be empty and disjoint from the input
report tree; the relocated baseline must itself validate before mutation —
a suite that cannot reproduce its own baseline is invalid, never a pass.

## 4. Changelog

- v1 (2026-12-06): initial binding — schema registry batch C.
