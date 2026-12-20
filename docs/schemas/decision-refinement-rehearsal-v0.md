# Canonical layout spec — `mumei-demo.decision-refinement-rehearsal/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Rehearsal record of the decision-refinement machinery
(`scripts/run_decision_rehearsal.py`): narrow-domain and reformulate decision
paths exercised on copied lanes with rehearsal labels, lane digests before
and after, failing closed if any real-lane byte changes.

## 2. Field semantics

- rehearsal records are explicitly labeled rehearsal evidence — a
  human-external record is never accepted on this path
- open decision targets are both `needs_review` and `unformalized` rows —
  treating unformalized rows as closed would silently reject legitimate
  decisions
- ingestion of a real decision uses the same machinery minus the rehearsal
  labels, and that path requires a separate concrete human decision event by
  design

## 3. Validation-chain-aware rehearsal gate

Rehearsal accepts use the same narrow formalization classification as copied
human-decision application: fake `linked_clauses` alone never produce a
`formalized` row, honest absence may produce only an unformalized rehearsal
accept, malformed or contradictory support fails closed, multiple `.mm` files
require exact digest-bound validation-evidence disambiguation, and accept or
reject transitions are applied only after measured successful revalidation.
Verification runs in a throwaway measurement copy so verifier build artifacts
never enter the copied state lane. The synthetic rehearsal label remains
mandatory and never upgrades the result
to human approval or adoption evidence. Its `formalization_gate` output uses
`not_applicable` for non-accept decisions and otherwise uses
the same bounded canonical digest reference as application output.
`formalization_gate` has exact keys `status`, `support`, `traceability_sha256`,
`consumer_recheck`, and `boundary`.
`formalization_gate.traceability_sha256` pins the exact traceability bytes
whose target-row links were compared with valid support. The output does not
echo unbounded producer clause/boundary text into a new surface. Measured
revalidation `per_file` entries carry exact keys `spec_file`, `verifier_status`,
`verifier_reported_status`, `exit_code`, and `spec_sha256`; a nonzero process
exit is measured failure even if stdout reports `success`. When valid
support is present, `consumer_recheck` records the machine-readable
`mumei_verify_cert` passed status, exact certificate-to-contract digest pairs,
`read_only: true`, and `producer_text_executed: false`; it is `null` for
honest absent support or non-accept decisions. Its exact keys are `method`,
`status`, `read_only`, `producer_text_executed`, and `certificates`; each
certificate entry has exactly `path`, `sha256`, `contract_path`, and
`contract_sha256`. Like the application output, this is a compatible optional addition under the registry
additive-change rule; consumers written to the current spec must tolerate
presence and absence. Historical rehearsal artifacts without it used the
legacy shallow gate and must not be reinterpreted. Consumers pinned to the
pre-addition exact-closed shape must reject the additive shape rather than
silently ignore it, and hardened-gate consumers treat absence as not established.

### Changelog

- 2026-12-06: initial canonical spec
- 2026-12-20: compatible optional output addition — documented the
  validation-chain-aware rehearsal gate and additive-field consumer posture
  for mumei-demo#966. No schema version bump because no existing key is
  removed; hardened meaning is established only by `formalization_gate`.
