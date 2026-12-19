# Canonical layout spec — ymd2ord evidence family v0

Status: canonical. Registry-bound in `schemas/registry.json`. One document
binding `mumei-demo.ymd2ord-consumer-recheck/v0`,
`mumei-demo.ymd2ord-evidence-pack/v0`,
`mumei-demo.ymd2ord-agent-spec-quality/v0`,
`mumei-demo.ymd2ord-mutation-controls/v0`,
`mumei-demo.easter3-mutation-controls/v0`,
`mumei-demo.ymd2ord-r7-formalization-candidate/v0`.

## 1. Artifact identities

- `ymd2ord-consumer-recheck/v0` — consumer-side independent recheck, written
  by `scripts/verify_ymd2ord_evidence.py` (SCHEMA constant at line 21)
- `ymd2ord-evidence-pack/v0` — the lane evidence pack the recheck consumes
- `ymd2ord-agent-spec-quality/v0` — agent specification-quality evidence,
  written by `scripts/agent_spec_quality_ymd2ord.py`; when the sibling
  mumei-agent checkout, the verifier binary, or the fidelity modules are
  unavailable the artifact degrades honestly: `status` exactly
  `not_established` with a machine-readable `reason` and the verbatim
  boundary "agent specification-quality evidence is unavailable in this
  environment; its absence must not be read as evidence for or against the
  contract" — absence is never fabricated evidence
- `ymd2ord-mutation-controls/v0` / `easter3-mutation-controls/v0` —
  mutation-control artifacts consumed by the migration readiness report
  (`scripts/generate_migration_readiness_report.py`, required input
  `mutation_controls`)
- `ymd2ord-r7-formalization-candidate/v0` — the unapplied R7 formalization
  candidate, digest-binding the consumed decision packet and accept application
  to the exact two-input `adjacent_epoch_day` requires/ensures clauses,
  contract bytes, dependency bytes, and proof-certificate bytes. The candidate
  is evidence for a later decision application only: it never itself applies
  the live row-state transition, approval, host equivalence, or production
  acceptance. Because the consumed human-decision packet schema has no
  `linked_clauses` member and its bytes are immutable, the exact future linked
  clauses are carried in the candidate's `proposed_traceability_row` while live
  traceability linkage intentionally stays empty until the separate application
  PR. This is not only packet immutability: the canonical requirement-linked
  validation artifact currently validates only `ymd2ord.mm`, while
  `adjacent_epoch_day` lives in the separate importing `adjacent_date.mm`, and
  the post-epoch hidden-edit validator has no disclosed linkage-amendment lane.
  The later application must therefore apply the links together with
  validation-chain support rather than silently editing live traceability.
  Finite input observations and hash equality are not the formalization
  basis; the linked certificate records symbolic solver verification inside the
  bounded Mumei model, and the candidate separately digest-binds the R4
  `ymd2ord_epoch_day` proof certificate as imported ordinal-contract evidence
  without treating that dependency evidence as proof of adjacency by itself.

## 2. Binding and versioning notes

Curated traceability fixtures carry explicit curated provenance; their
absence degrades to needs_review, never fabrication. Degraded artifacts are
first-class honest evidence states — consumers must read `not_established`
as unavailability, never as evidence for or against.

## 3. Changelog

- v0 (2026-12-06): initial binding — schema registry batch D.
- v0 (2026-12-19): added the unapplied R7 formalization candidate binding.
