# Canonical layout spec — ymd2ord evidence family v0

Status: canonical. Registry-bound in `schemas/registry.json`. One document
binding `mumei-demo.ymd2ord-consumer-recheck/v0`,
`mumei-demo.ymd2ord-evidence-pack/v0`,
`mumei-demo.ymd2ord-agent-spec-quality/v0`,
`mumei-demo.ymd2ord-mutation-controls/v0`,
`mumei-demo.easter3-mutation-controls/v0`,
`mumei-demo.ymd2ord-r7-formalization-candidate/v0`,
`mumei-demo.ymd2ord-r7-formalization-application/v0`,
`mumei-demo.ymd2ord-r10-formalization-candidate/v0`, and
`mumei-demo.ymd2ord-r10-formalization-application/v0`.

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
  contract" — absence is never fabricated evidence. When requirement
  traceability contains links to atoms outside `ymd2ord.mm`, the artifact
  carries `traceability_scope` and validates only the matching atom subset;
  REQ-R7's adjacent-date coverage and REQ-R10's bool-boundary coverage are
  explicitly delegated to their scoped validation artifacts rather than
  fabricated as dangling-link verdicts
- `ymd2ord-mutation-controls/v0` / `easter3-mutation-controls/v0` —
  mutation-control artifacts consumed by the migration readiness report
  (`scripts/generate_migration_readiness_report.py`, required input
  `mutation_controls`)
- `ymd2ord-r7-formalization-candidate/v0` — the historical unapplied R7
  formalization candidate, digest-binding the consumed decision packet and
  accept application to the exact two-input `adjacent_epoch_day`
  requires/ensures clauses, contract bytes, dependency bytes, and
  proof-certificate bytes. Its `candidate_unapplied` state and boundary text
  are evidence about the candidate at emission: the consumed human-decision
  packet schema has no `linked_clauses` member and those historical bytes are
  immutable, so the exact future linked clauses are carried in the candidate's
  `proposed_traceability_row`. Finite input observations and hash equality are
  not the formalization basis; the linked certificate records symbolic solver
  verification inside the bounded Mumei model, and the candidate separately
  digest-binds the R4 `ymd2ord_epoch_day` proof certificate as imported
  ordinal-contract evidence without treating that dependency evidence as proof
  of adjacency by itself.
- `ymd2ord-r7-formalization-application/v0` — the disclosed application of
  those exact candidate clauses to the live R7/REQ-R7 rows. The artifact pins
  strict byte copies of requirements/traceability before and after, requires
  exact correspondence with `proposed_traceability_row.linked_clauses`, and
  binds the scoped validation chain. The primary ymd2ord requirement-linked
  validation artifact explicitly scopes REQ-R7 out because
  `adjacent_epoch_day` is outside `ymd2ord.mm`; the supplementary
  `spec_validation_r7_adjacent_reqlinked.json` artifact validates exactly the
  matching REQ-R7/adjacent atom subset after regenerating the ordinal
  dependency proof from pinned contract bytes in a temporary copy. When a
  later application advances live traceability, these pinned validation
  artifacts remain evidence about the exact post-R7 application byte-state;
  regeneration uses that frozen input state rather than rewriting them into
  later-chain artifacts. Row promotion is fail-closed: digest
  mismatch, missing scoped validation support, a non-valid REQ-R7 roll-up, or
  undisclosed post-epoch divergence invalidates the application. The artifact
  also records the read-only consumer recheck method and certificate recheck
  surface so consumers do not need producer cooperation to repeat the check.
  `formalized`
  remains a row-state/evidence-chain classification only — never approval,
  production acceptance, host-language equivalence, extraction fidelity,
  correctness of the requirement itself, or business adequacy. Finite
  observations and digest equality support the chain but are never sufficient
  formalization evidence by themselves.

- `ymd2ord-r10-formalization-candidate/v0` — the unapplied R10 formalization
  candidate for the Python bool-input boundary. Its contract and certificate
  live under the candidate-only `r10_candidate/` area rather than the live
  `mumei/` input surface, so an unapplied candidate cannot perturb existing
  decision-application revalidation. It digest-binds the consumed
  R10 decision packet and accept application, exact proposed clauses for
  `bool_to_i64`, `int_like_to_i64`, and `ymd2ord_int_like_epoch_day`, the
  boundary contract and proof certificate, and the imported ordinal contract
  and proof certificate. The consumed packet schema has no `linked_clauses`
  member and historical packet bytes are immutable, so exact future linkage is
  carried only in `proposed_traceability_row.linked_clauses`; live
  requirements/traceability rows remain `unformalized` with empty
  `linked_clauses` in that historical candidate slice. Candidate validation uses
  `spec_validation_r10_bool_boundary_candidate.json`, deliberately not a
  `*_reqlinked.json` live supplementary shard because no live linkage exists.
  The validation input is the candidate-scoped proposed row only, and the
  one-way digest binding avoids a circular candidate/artifact byte reference.
  `is_bool` tags are bounded-model input representations, never proof of host
  Python type dispatch; finite observations and hash equality are never the
  formalization basis; host type-dispatch equivalence, implementation approval,
  production acceptance, and business adequacy remain out of scope.

- `ymd2ord-r10-formalization-application/v0` — the disclosed application of
  the exact R10 candidate clauses to the live R10/REQ-R10 rows. The artifact
  pins strict byte copies of requirements/traceability before and after,
  requires exact correspondence with
  `proposed_traceability_row.linked_clauses`, and binds the candidate-scoped
  validation artifact plus boundary/dependency contract and certificate
  digests. Because the consumed packet schema has no `linked_clauses` member
  and its historical bytes are immutable, exact linkage comes only from the
  digest-bound proposed candidate row; the validation artifact validates that
  exact candidate-scoped proposed REQ-R10 row rather than masquerading as a
  pre-existing live reqlinked shard. Its machine-readable
  `historical_traceability_input_binding` is the strict consumer rule for the
  immutable R7-era validation artifacts: `inputs.traceability.path` is only a
  logical input name, while `inputs.traceability.sha256` pins exact
  validation-time bytes at the disclosed R7-after/R10-before byte-state path.
  Consumers must resolve that digest through the byte-exact continuity chain;
  path-only or current-live-byte interpretation is invalid. Row promotion is fail-closed: candidate
  digest mismatch, clause mismatch, missing validation support, a non-valid
  roll-up, before/after byte mismatch, or undisclosed post-epoch divergence
  invalidates the application. `formalized` remains a row-state/evidence-chain
  classification only — never approval, production acceptance, host-language
  equivalence, host Python type-dispatch equivalence, extraction fidelity,
  correctness of the requirement itself, or business adequacy. Finite
  observations and digest equality support the chain but are never sufficient
  formalization evidence by themselves.

## 2. Binding and versioning notes

Curated traceability fixtures carry explicit curated provenance; their
absence degrades to needs_review, never fabrication. Degraded artifacts are
first-class honest evidence states — consumers must read `not_established`
as unavailability, never as evidence for or against.

## 3. Changelog

- v0 (2026-12-06): initial binding — schema registry batch D.
- v0 (2026-12-19): added the unapplied R7 formalization candidate binding.
- v0 (2026-12-20): added the disclosed R7 formalization application and scoped adjacent validation binding.
- v0 (2026-12-20): added the unapplied R10 bool-boundary formalization candidate and candidate-scoped validation binding.
- v0 (2026-12-20): added the disclosed R10 bool-boundary formalization application binding.
