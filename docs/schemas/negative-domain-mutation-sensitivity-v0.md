# Canonical layout spec — `mumei-demo.negative-domain-mutation-sensitivity/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Report envelope

`scripts/measure_negative_domain_mutation.py` emits this report from recorded
benchmark outcomes and measurements of the fixed reference ports. The
`schema` is exactly `mumei-demo.negative-domain-mutation-sensitivity/v0`.

Measured report fields: `schema`, `status`, `report_only`, `benchmark_digest`, `preregistration`, `operators`, `limits`, `cohort_coverage`, `trust_boundary`, `bucket_separation`, `hypothesis_evaluation`, `cases`.

The assembled envelope carries `status: "measured"` and
`report_only: true` even if no individual case produced a score.
`benchmark_digest` is the lowercase SHA-256 of the input outcome file's
raw bytes. `preregistration` is
`docs/analysis/2026-12-06-negative-domain-mutation-operators-preregistration.md`.
`operators` lists, in order, `drop-lower-bound`, `drop-upper-bound`,
`widen-bound`, `drop-rejection-path`, and `antecedent-vacuity`.

Limits fields: `max_mutants_per_case`, `verify_timeout_seconds`, `parallel_workers`.

The cap and timeout carry the supplied settings (CLI defaults 24 and 30
seconds); `parallel_workers` is 8. The emitted boundary is:

> finite mutation survival is contract-sensitivity evidence only — not semantic equivalence, correctness, extraction fidelity, business adequacy, or a CI gate; benchmark outcome labels are digest-pinned inputs, never recomputed or re-judged; invalid/timeout mutants count in neither denominator; cases without validation structure are inapplicable, never kills

Unavailable report fields: `schema`, `status`, `reason`.

The unavailable envelope sets `status: "not_established"` and carries a
diagnostic string, not counts or scores. This covers handled input read or
JSON syntax failures, rejected outcome structures, and CLI case-load
diagnostics. The structure checks do not validate every outcome value:
unknown or missing individual labels map to the `not_established` bucket.
No outcome is re-judged. These envelopes are data, not exit-code verdicts.
The normal report path writes indented UTF-8 JSON with a trailing newline
to stdout and, when requested, to the output file. CLI case-load
diagnostics are printed to stdout only.

## 2. Cohort and case layouts

The first recorded run supplies case IDs. With recognized outcome values,
recorded buggy/fixed pairs map to `both_right` (refuted/proven),
`false_acceptance` (proven/proven), `false_positive` (refuted/refuted),
or `inconclusive` (other pairs). Cohort selection uses sorted IDs per bucket:
all false-acceptance and inconclusive cases, up to 10 both-right cases and
5 false-positive cases, and no not-established cases. Output cases are in
sorted ID order. `cohort_coverage` maps each observed bucket to:

Cohort coverage row fields: `bucket_total`, `selected`, `coverage_note`.

`coverage_note` is null for full coverage and a sampling note otherwise.

Missing reference fields: `id`, `outcome_bucket`, `status`, `reason`.
Missing contract fields: `id`, `status`, `reason`.
Inapplicable case fields: `id`, `outcome_bucket`, `domain_shrinking_rows`, `status`, `reason`.
Measured case fields: `id`, `outcome_bucket`, `domain_shrinking_rows`, `vacuity_control`, `status`, `killed`, `survived`, `invalid`, `timeouts`, `mutation_score`, `per_operator`, `rows`.
Truncation fields: `coverage_note`, `truncated`.
Mutant row fields: `op`, `mutant`, `outcome`, `reason`.
Per-operator count fields: `killed`, `survived`, `invalid`.

Missing references or contract clauses produce case-level `not_established`.
No derived mutants produces `inapplicable`, never a kill. When mutants are
evaluated, rows retain the interleaved operator order up to the per-case cap.
Each row carries a description, an outcome from `killed`, `survived`,
`invalid`, and a diagnostic reason or null. Timeouts are invalid and also
counted separately. `mutation_score` is killed divided by killed plus
survived; with no valid denominator it is null and the evaluated case adds
`reason` and sets `status: "not_established"`. Truncation adds a coverage
note and `truncated: true`; otherwise both fields are absent.
`domain_shrinking_rows` is a count, and `vacuity_control` mirrors the
recorded value or defaults to `not_established` when absent.

## 3. Aggregates and consumer scope

Bucket separation row fields: `cases`, `measured`, `inapplicable`, `killed`, `survived`, `invalid`, `mean_mutation_score`.
Hypothesis evaluation fields: `with_domain_shrinking_rows`, `without_domain_shrinking_rows`.
Hypothesis group fields: `measured_cases`, `mean_mutation_score`.

`bucket_separation` groups output cases by their bucket, falling back to
`not_established` for rows without one. Both aggregate means use measured
case scores only and are null when there are none. Hypothesis groups compare
measured cases with and without domain-shrinking rows; the comparison does
not determine success or failure.

The audit consumer pilot's `scripts/validate_antecedent_vacuity_recheck.py`
checks the schema and literal `report_only: true` of five byte-pinned
Arm B reports. It reads case `id`, `outcome_bucket`, and
`per_operator["antecedent-vacuity"]` counters to recompute selected case
claims and the set of both-right survivors; missing operator rows are
treated as zero for that recount. The pilot's
`scripts/validate_independent_reverification_edge_reduction.py` also checks
the pinned Round 2 reconstruction reports for both arms: schema,
`status: "measured"`, `report_only: true`, expected `benchmark_digest`,
and the exact limits object (24 mutants, 30 seconds, 8 workers). It sums
the antecedent-vacuity operator counters over `cases`, defaulting missing
counters to zero, and records differences from the originally reported
totals rather than requiring those totals to match.

Neither recheck enforces every layout field (for example, the
`trust_boundary` string, other operators, individual mutant rows,
cohort coverage, and hypothesis aggregates). Neither replays mutations,
certifies benchmark labels, or establishes correctness, semantic equivalence,
human approval, or production acceptance.

## 4. Changelog

- Dedicated v0 layout pin replaces the generic measurement-family reference;
  no producer output or behavior change.
