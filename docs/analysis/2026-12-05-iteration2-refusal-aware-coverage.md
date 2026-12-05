# Refusal-aware exact coverage — schema amendment and consumer specification

Date: 2026-12-05. Status: machinery amendment, pre-registered in
mumei-demo#621 commitment 2 before any round-2 outcome observation.

## Motivation

The generation prompt contracts a verbatim `FAIL` escape hatch: a model that
cannot produce a compliant contract declares refusal by emitting the exact
token. Before this amendment, a refused row was observably indistinguishable
from a parse failure inside the generation runner, and — critically — the
fail-closed shipping rule ("partial candidate sets never ship") meant one
refusal killed the entire generation run. Coverage machinery had no
accounting category for refusal: a row either had a candidate or the run was
incomplete. This amendment makes refusal a first-class accounting category
across the whole chain without relaxing exact coverage anywhere.

## Accounting invariant

Every corpus row is accounted in exactly one of two disjoint categories:

- **adopted** — a candidate artifact exists, pinned in the candidate manifest
- **generation_refused** — the model declared verbatim `FAIL`; no candidate
  exists, and none is ever fabricated

`adopted ∪ refused` must equal the corpus row set exactly, and the two sets
must be disjoint. Coverage is never relaxed — the accounting categories are
extended instead. Unknown gaps remain fail-closed everywhere.

## Schema amendments

All amendments are pre-outcome machinery changes. Round-1 frozen artifacts are
never re-validated by these validators (no CI path re-checks them), so strict
shape extension is safe; every previously valid document shape that round-2
machinery emits remains internally consistent.

### `mumei-demo.iteration2-generation-refusals/v0` (new artifact)

First-class refusal evidence, always emitted by the generation runner — even
when empty, so "zero refusals" and "artifact missing" are never ambiguous:

```
{"schema_version": "mumei-demo.iteration2-generation-refusals/v0",
 "entries": [{"cohort_key": {"id": ..., "run": ...},
              "fail_bytes_sha256": ..., "byte_count": ...,
              "rejection_record": "model declared FAIL — ..."}]}
```

The FAIL response bytes themselves are never persisted as drafts; only their
digest and byte count enter the record. The `rejection_record` is the verbatim
model-refusal rejection string, distinguishing refusal from parse failure
(format non-compliance) and guard rejection — the three rejection categories
are observably distinct.

### Candidate manifest v0 (pure widening)

`entries` may now be empty — coherent only under refusal-aware accounting
(every row refused). Every previously valid manifest remains valid
byte-identically.

### Freeze handoff v0 (strict extension)

New required key `refusals: {reference, sha256, byte_count}` pinning the
refusals artifact bytes. Handoff validation additionally enforces disjointness:
a row both adopted and refused fails closed.

### Plan v2 `candidate_generation` (strict extension)

Two new keys:

- `refusals` — pin of the refusals artifact (`null` only for synthetic dry-run
  legacy plans)
- `refused_rows` — the frozen accounting keys, embedded in the plan itself so
  every downstream consumer (measurement, cross-validation, packaging,
  consumer) can exact-account refusals from the plan alone. Empty array is
  valid and means zero refusals, exactly accounted.

### Measurement report v1 `aggregation` (strict extension)

New required key `generation_refused`: array of cohort keys, the per-cohort
refusal statistic. Refused rows are never measured, never carry a
classification, never enter `rows_measured` or any correct_behavior_retained /
regression denominator, and are never folded into `not_established` — they are
their own statistic. Cross-validation (`validate_report_against_plan`)
subtracts plan-declared refused keys from coverage expectations and requires
the report aggregation to exactly account them; fabricated or omitted refusal
accounting fails closed.

## Measurement semantics

Measurement verifies the refusals artifact bytes against the frozen plan pin
(digest + byte_count) and cross-checks that artifact keys equal the plan's
`refused_rows` exactly. Any divergence — missing artifact, digest mismatch,
key divergence — is measurement-incomplete, never reconciled. Refused rows
skip every measurement step (no candidate exists to measure).

## Packaging semantics

The refusals artifact is first-class bundle content: packaged at its
workspace-relative path with digest verification against the frozen plan pin.
Missing or tampered refusal evidence fails packaging closed.

## Consumer-facing specification

Consumers of iteration-2 bundles must:

1. Read `candidate_generation.refused_rows` from the frozen plan as the
   authoritative refusal accounting — the refusals artifact is the
   digest-pinned evidence behind it.
2. Never expect measurement rows for refused keys; their absence is exactly
   accounted, never silent.
3. Exclude refused rows from every measurement-derived denominator
   (correct-behavior retention, regression, false-acceptance resolution) —
   they are a generation-phase outcome, not a measurement outcome.
4. Report `generation_refused` as its own statistic, distinct from
   `not_established`: refusal is the model's declared inability to produce a
   compliant contract, not a measurement failure.
5. Treat any measured row overlapping a refused key as evidence of tampering.

## Boundary

This amendment changes accounting machinery only. It does not change what
counts as a refusal (verbatim trimmed `FAIL` only — fenced or decorated output
remains a parse failure), does not relax any coverage requirement, does not
weigh refusals as evidence for or against replacement correctness, and does
not claim anything about why a model refuses. An all-refused generation
produces no measurable candidates and halts downstream by construction.
