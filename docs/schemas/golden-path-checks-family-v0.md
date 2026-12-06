# Canonical layout spec — golden-path check family v0

Status: canonical. Registry-bound in `schemas/registry.json`. One document
binding the structurally uniform golden-path lane checks:
`mumei-demo.payment-ledger-golden-path-check/v0`,
`mumei-demo.easter3-golden-path-check/v0`,
`mumei-demo.ymd2ord-golden-path-check/v0`.

## 1. Artifact identity

Per-lane golden-path consistency check reports, written by
`scripts/check_payment_ledger_golden_path.py`,
`scripts/check_easter3_golden_path.py`,
`scripts/check_ymd2ord_golden_path.py`.

## 2. Shared layout contract

- `schema` — exactly the lane's schema literal, never interchangeable across
  lanes
- `status` — exactly `pass` or `fail` (lowercase); `errors` — the violation
  strings; a report with errors is never `pass`
- `checks` — mechanical check counts (requirement rows, host observations,
  pack artifacts), with business rows needing review surfaced explicitly
  (`business_rows_needs_review` in payment-ledger)
- `evidence_boundary` — verbatim honesty boundary; payment-ledger's is
  exactly: "Finite consistency checks over pinned fixture rows. Not host
  semantic-equivalence proof, not business-domain adequacy, not production
  payment correctness."

## 3. Binding and versioning notes

Requirement rows are validated exactly (e.g. easter3: R1–R11 present exactly
once and in order; statuses closed-set; rationale mandatory). The checks are
finite consistency evidence — never semantic-equivalence, adequacy, or
correctness proof. Requirement traceability slices consumed must be exactly
`mumei-demo.requirement-traceability-slice/v0`.

## 4. Changelog

- v0 (2026-12-06): initial binding — schema registry batch D.
