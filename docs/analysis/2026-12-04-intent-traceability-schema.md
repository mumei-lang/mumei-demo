# Intent traceability schema v0 — digest-bound golden-path linkage

## Purpose

`mumei-demo.intent-traceability/v0` makes the real-migration golden path
walkable end to end: requirement row -> linked spec atoms/clauses ->
validation evidence -> decision packet refs -> machine formalization state ->
unformalized remainder. It is a read-only reconstruction over EXISTING lane
artifacts — no new evidence is created, no gap is hidden, nothing is
fabricated. Where a source is absent, the artifact says so explicitly.

## Gap analysis (why this is not a duplicate)

Existing artifacts each cover a fragment: `agent_traceability.json` links
requirements to clauses but carries no decision or remainder view;
`spec_validation_*_reqlinked.json` rolls up validation per requirement but
not decision state; `readiness_report.json` packages review readiness but is
not digest-bound per row; decision packets prepare single rows. Nothing let
a consumer walk requirement -> atom -> evidence -> decision -> remainder in
one digest-pinned shape. This schema closes exactly that gap — a linkage
artifact, not new evidence.

## Design decisions

- machine_status mirrors `requirements.json` exactly. It is a machine
  classification state — never a human or business status, and the artifact
  says so in its boundary text. No approval/correctness/adequacy/semantic
  -equivalence vocabulary is ever promoted.
- Rows whose status falls outside the canonical remainder vocabulary
  (formalized/unformalized/rejected/needs_review) — e.g. easter3's `assumed`
  — are NOT silently reclassified: they land in `not_established` with the
  exact status preserved on the row.
- The unformalized remainder is always enumerated. `coverage_honesty` states
  the machine-state ratio with an explicit note that it is never a coverage,
  adequacy, or completeness claim.
- Reqlinked validation document discovery: lanes historically name it
  differently (`spec_validation_current_reqlinked.json` vs
  `spec_validation_after_epoch_refinement_reqlinked.json`). The builder
  requires exactly one `spec_validation*_reqlinked.json` per lane — zero
  degrades validation linkage to not_established honestly, multiple fail
  closed as ambiguous.
- Source contradictions fail closed at build time: traceability status
  disagreeing with requirements.json, or validation linked_atoms
  contradicting traceability clause atoms, produce no artifact.
- The builder never writes into the lane: output paths inside the lane
  directory are refused. Generated artifacts must never be hand-edited —
  the validator detects staleness by exact comparison against a fresh
  rebuild of current lane bytes.
- Decision references are digest refs to exact packet bytes only. A packet's
  existence is never a decision; a decision is never approval or correctness
  evidence.

## Validation contract

`validate_artifact` independently re-checks: exact schema, required keys,
input digests match current lane bytes, remainder classifications partition
the row set exactly, and full agreement with a fresh rebuild. Tampered
digests, hidden remainder rows, inflated coverage states, stale rows, and
lane mismatches all fail — covered by negative tests.
