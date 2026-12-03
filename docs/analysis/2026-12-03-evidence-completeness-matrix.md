# Evidence completeness matrix

completeness inventory only: a missing cell is not_established, never a lane failure; producer-declared evidence never counts as independent; finite observation never implies semantic equivalence; historical reconstruction is never contemporaneous

| dimension | ymd2ord | easter3 | payment_ledger |
|---|---|---|---|
| contract_verification | established_finite | established_finite | established_finite |
| requirement_traceability | producer_declared | producer_declared | producer_declared |
| specification_validation | established_finite | established_finite | established_finite |
| validation_transitions | historical_reconstruction (historical) | not_established | not_established |
| refinement_candidates | producer_declared | producer_declared | producer_declared |
| edge_classification_metadata | producer_declared | producer_declared | producer_declared |
| finite_host_observations | established_finite | established_finite | established_finite |
| consumer_recheck | established_independent | established_independent | established_independent |
| business_approval | not_established | not_established | not_established |
| translation_validation | not_established | not_established | not_established |
| declared_boundaries | unsupported | unsupported | unsupported |

## Cell details

### ymd2ord
- **contract_verification** [established_finite] 1 agent-drafted contract(s) verified by real solver runs in the lane test suite — finite verification evidence, not semantic correctness of intent
- **requirement_traceability** [producer_declared] traceability linkage present (agent_authored_fixture provenance) — declared linkage, never independent evidence of adequacy
- **specification_validation** [established_finite] contemporaneous validation of current spec: atom statuses ['valid']; requirement roll-up present (post-hoc regeneration with curated traceability — never contemporaneous evidence): 6 not_established, 5 valid of 11; the before-spec validation is historical reconstruction — never contemporaneous evidence
- **validation_transitions** [historical_reconstruction] atom transition comparison established {'unchanged': 3} — internal specification-quality evidence only; before-side is reconstruction, not contemporaneous
- **refinement_candidates** [producer_declared] deterministic refinement-candidate artifact present (0 candidates) — unreviewed review prompts only, never approval/adoption/correctness evidence; empty is explicit absence, not resolved warnings; derived from post-hoc reqlinked validation, so never contemporaneous
- **edge_classification_metadata** [producer_declared] producer_classification metadata present — drift-detection input only, never upgrades itself to independent evidence
- **finite_host_observations** [established_finite] 13 host observations verified against real fixture executions — finite evidence, never semantic equivalence
- **consumer_recheck** [established_independent] independent consumer re-check exists in mumei-audit-consumer-pilot for this lane — digest verification, boundary validation, and (ymd2ord) live transition recomputation
- **business_approval** [not_established] business decisions open: needs_review ['R11'], unformalized ['R7', 'R10'] — unreviewed is never approval
- **translation_validation** [not_established] no machine-TV or translation-validation artifact in this lane — absence of evidence, no expansion for its own sake
- **declared_boundaries** [unsupported] producer/consumer boundary statements declared as prose — honest scope declaration (structured never-established list absent)

### easter3
- **contract_verification** [established_finite] 1 agent-drafted contract(s) verified by real solver runs in the lane test suite — finite verification evidence, not semantic correctness of intent
- **requirement_traceability** [producer_declared] traceability linkage present (agent_authored_fixture provenance) — declared linkage, never independent evidence of adequacy
- **specification_validation** [established_finite] contemporaneous validation of current spec: atom statuses ['warning']; requirement roll-up present (post-hoc regeneration with curated traceability — never contemporaneous evidence): 9 not_established, 3 warning of 12
- **validation_transitions** [not_established] validation transitions: no artifact present — absence of evidence, not evidence of absence
- **refinement_candidates** [producer_declared] deterministic refinement-candidate artifact present (1 candidates) — unreviewed review prompts only, never approval/adoption/correctness evidence; empty is explicit absence, not resolved warnings; derived from post-hoc reqlinked validation, so never contemporaneous
- **edge_classification_metadata** [producer_declared] producer_classification metadata present — drift-detection input only, never upgrades itself to independent evidence
- **finite_host_observations** [established_finite] 14 host observations verified against real fixture executions — finite evidence, never semantic equivalence
- **consumer_recheck** [established_independent] independent consumer re-check exists in mumei-audit-consumer-pilot for this lane — digest verification, boundary validation, and (ymd2ord) live transition recomputation
- **business_approval** [not_established] business decisions open: needs_review ['R2'], unformalized [] — unreviewed is never approval
- **translation_validation** [not_established] no machine-TV or translation-validation artifact in this lane — absence of evidence, no expansion for its own sake
- **declared_boundaries** [unsupported] producer/consumer boundary statements declared as prose — honest scope declaration (structured never-established list absent)

### payment_ledger
- **contract_verification** [established_finite] 1 agent-drafted contract(s) verified by real solver runs in the lane test suite — finite verification evidence, not semantic correctness of intent
- **requirement_traceability** [producer_declared] traceability linkage present (agent_authored_fixture provenance) — declared linkage, never independent evidence of adequacy
- **specification_validation** [established_finite] contemporaneous validation of current spec: atom statuses ['valid']; requirement roll-up present (post-hoc regeneration with curated traceability — never contemporaneous evidence): 5 not_established, 9 valid of 14
- **validation_transitions** [not_established] validation transitions: no artifact present — absence of evidence, not evidence of absence
- **refinement_candidates** [producer_declared] deterministic refinement-candidate artifact present (0 candidates) — unreviewed review prompts only, never approval/adoption/correctness evidence; empty is explicit absence, not resolved warnings; derived from post-hoc reqlinked validation, so never contemporaneous
- **edge_classification_metadata** [producer_declared] producer_classification metadata present — drift-detection input only, never upgrades itself to independent evidence
- **finite_host_observations** [established_finite] 9 host observations verified against real fixture executions — finite evidence, never semantic equivalence
- **consumer_recheck** [established_independent] independent consumer re-check exists in mumei-audit-consumer-pilot for this lane — digest verification, boundary validation, and (ymd2ord) live transition recomputation
- **business_approval** [not_established] business decisions open: needs_review ['P1', 'P6', 'P7', 'L2', 'L6'], unformalized ['L3', 'L5'] — unreviewed is never approval
- **translation_validation** [not_established] no machine-TV or translation-validation artifact in this lane — absence of evidence, no expansion for its own sake
- **declared_boundaries** [unsupported] explicit never-established boundaries declared: 6 edges (evidence of absence, honest scope declaration)

## Narrowest missing instrumentation per not_established cell

| lane | cell | narrowest justified instrumentation |
|---|---|---|
| ~~easter3 requirement_traceability~~ | closed 2026-12-03 | reviewer-curated `agent_traceability.json` authored against easter3.mm — producer-declared linkage only; R2 stays needs_review/unreviewed, no unformalized or ambiguous links fabricated |
| ~~easter3/payment specification_validation~~ | closed 2026-12-03 | contemporaneous `spec_validation_current.json` now emitted in both lanes with existing `validate-spec-artifact` tooling — internal-consistency evidence only, never approval/adequacy/extraction fidelity/false-acceptance detection |
| payment_ledger | validation_transitions | not justified yet: no refinement has occurred in this lane, so there is no before/after pair to compare — instrumentation without a refinement event would manufacture evidence |
| easter3 | validation_transitions | same — no refinement event exists; honest absence |
| all lanes | business_approval | human decision records for the open `needs_review` rows (ymd2ord R11; payment P6/P7/L2/L6). No tooling can substitute; the matrix correctly keeps these open |
| all lanes | translation_validation | not justified yet: no machine-TV artifact exists for these lanes, and expanding machine-TV coverage for its own sake is an explicit non-goal |

## Reading rules

- `established_independent` appears only for consumer re-checks, whose independence is structural (separate repository, no producer script execution).
- `established_finite` never implies semantic equivalence — the finite/semantic boundary is exactly what the declared `unsupported` boundaries record.
- `producer_declared` is not a weakness but a precise classification: curated traceability and edge-classification metadata are inputs whose value is drift detection, not independent verification.
- `historical_reconstruction` caps the validation-transitions cell: the before-spec validation was reconstructed from pinned clause text, so the comparison can never be contemporaneous evidence even though the comparison run itself is current.
- No cell in this matrix was weakened, reinterpreted, or improved for appearance; regeneration is deterministic from the artifacts via `scripts/evidence_completeness_matrix.py`.
- The easter3 validation reports atom status `warning` — the matrix records it honestly rather than laundering it into `valid`; the warnings are internal-consistency findings to triage, never a lane failure.
- validation_transitions stays `not_established` for easter3/payment: no refinement event has occurred in those lanes, so emitting transition evidence would manufacture a comparison that does not exist.
