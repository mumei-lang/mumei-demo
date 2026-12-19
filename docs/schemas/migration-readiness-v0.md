# Canonical layout spec — `mumei-demo.migration-readiness/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Migration readiness report per lane, written by
`scripts/generate_migration_readiness_report.py`.

## 2. Layout

Exact top-level keys: `schema`, `created_at`, `lane`, `readiness`,
`readiness_note`, `inputs`, `requirements`, `open_business_decisions`,
`unformalized_modeling_limitations`, `assumed_modeling_premises`,
`evidence_separation`, `mutation_evidence`, `traceability_coverage`,
`decision_classification_coverage`, `slice_evidence`,
`semantic_equivalence`, `approval`, `boundary`.

- `schema` — exactly `mumei-demo.migration-readiness/v0`
- `inputs` — digested references to the five required inputs (requirements,
  validation_reqlinked, refinement_candidates, mutation_controls,
  traceability); a missing input fails closed — readiness is never
  fabricated from partial inputs. When a disclosed formalization chain has
  advanced the live traceability head, a scoped validation artifact may pin
  exact historical chain-state input bytes only when the strict consumer
  binding in the R10 application evidence makes the interpretation
  machine-readable: the artifact's `path` is a logical input name, its
  `sha256` pins exact validation-time input bytes at the disclosed byte-state
  path, and digest-pinned byte-exact before/after continuity artifacts connect
  that historical state to the live head. Path-only or current-live-byte
  interpretation, a missing byte-state binding, or a continuity/digest
  mismatch is stale-chain evidence and fails closed
- `semantic_equivalence` — verbatim constant "not_established — finite
  observations never upgrade to semantic equivalence"
- `approval` — verbatim constant "none — no human review recorded; every
  approval_state is unreviewed mirrored metadata"
- `boundary` — the pinned BOUNDARY honesty string

## 3. Binding and versioning notes

`approval` and `semantic_equivalence` are constants by construction: any
report carrying a different value is not a valid instance. Readiness never
asserts approval, correctness, or semantic equivalence.

- `traceability_coverage` — per-requirement linkage coverage; every zero-link
  row carries an explicit `unlink_classification` from the closed vocabulary
  (`rejected_out_of_scope_by_design`, `modeling_premise_no_clause_locus`,
  `open_decision_packet_governed`, `formalized_residual_linkage_gap`,
  `unclassified_unlink_state`) — unlinked rows are never silently unexplained
- `decision_classification_coverage` — coverage accounting: every requirement
  carries either a decision packet (open rows) or a closed-vocabulary status
  classification; uncovered rows surface explicitly, never hidden
- `slice_evidence` — digest-binding packaging of proof-certificate and vacuity
  witness artifacts when present in the lane; `not_established` is honest
  absence. Digest-binding only — consumer re-check lives in the lane's
  verify_*_evidence.py, never producer re-verification

## 4. Changelog

- v0 (2026-12-06): initial binding — schema registry batch D.
- v0 additive (2026-12-06): golden-path slice closure — added
  `decision_classification_coverage` and `slice_evidence` top-level keys and
  the `unlink_classification` per-row field. Diff/reason/justification:
  the readiness report previously left zero-link rows without machine-readable
  explanation and did not reflect certificate/vacuity evidence packaging;
  the addition is purely additive explicit classification (nothing removed,
  no classification upgraded). Approval state: producer-authored, unreviewed —
  consumer re-derivation pins evolve through the consumer-pilot lane's
  fail-closed re-pin protocol.
- v0 clarification (2026-12-20): documented the disclosed-chain exception for
  scoped validation input pins. No top-level key or classification changed;
  historical validation bytes may be resolved through byte-exact formalization
  before/after continuity rather than requiring the advanced live head to
  rewind. A mismatch without that continuity remains stale-chain evidence.
- v0 clarification (2026-12-20): made the strict consumer interpretation
  explicit. Historical validation artifacts remain byte-immutable; the R10
  application evidence carries the machine-readable byte-state binding, and
  readiness must reject path-only/live-byte interpretation, missing binding,
  missing byte-state bytes, or continuity mismatch as stale-chain evidence.
