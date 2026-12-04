# Iteration-2 v2 freeze/report schema design

Date: 2026-12-05. Lane: producer-side freeze/report schema machinery (task 38).
Status: schema + validator machinery only. **No real candidate cohorts, no real
measurement outcomes, no vendored evidence bytes were generated or observed.**
Every fixture is synthetic and carries an explicit synthetic marker.

## Schemas

- `mumei-demo.iteration2-evaluation-plan/v2` — pre-registration freeze plan.
  v1 (`validate_iteration2_evaluation_plan.py`) is untouched; v2 is a separate
  schema family in `scripts/validate_iteration2_v2_schemas.py`.
- `mumei-demo.iteration2-measurement-report/v1` — measurement report bound to a
  frozen plan by `evaluation_plan_digest`.

## Adversarial checklist coverage (67 review)

1. **Machine-applicable decision table.** Conditions are schema'd tokens, never
   free prose: boolean guards (`true`/`false`/`any`), post outcomes
   (`refuted`/`not_refuted`/`any`, `proven`/`not_proven`/`any`). `refuted` is a
   definite negative verdict; `not proven` is its complement including
   inconclusive/unknown/timeout — the tokens are disjoint by construction.
   `validate_report_against_plan` re-applies the frozen table to each report
   row's measurement position and requires exact classification agreement.
   Correct-baseline retention semantics: `correct_behavior_retained` requires
   post buggy REFUTED and post fixed PROVEN — the replacement must still
   separate the defect. Anything less is `regression`; retention is never a
   weaker notion. Baseline classification inputs are the frozen primary
   booleans pinned in plan labels, NEVER re-derived from outcome pairs: the
   real corpus semantics are FA = baseline proved BOTH buggy and fixed
   (separation failure), correct = refuted buggy and proven fixed. Report rows
   carry `is_false_acceptance`/`is_correct_behavior` as verbatim pinned
   booleans, exact-matched against frozen plan labels in cross-validation.
   Baseline `false_acceptance`/`correct_behavior` are mutually exclusive in
   cohort labels. The validator exhaustively checks oracle conformance over the
   full input state space.
2. **Baseline labels artifact binding.** Each cohort carries
   `baseline_labels_binding` = artifact schema + reference + sha256 + per-key
   row mapping. Producer-declared labels without a digest-bound artifact
   reference are invalid.
3. **Report exact-keys allowlist + merged scan.** Rows are exact-key
   allowlisted; only `post_replacement_buggy_outcome` /
   `post_replacement_fixed_outcome` carry post outcomes. The recursive merged
   scan runs on rows AND aggregation bytes regardless of shape-check outcome.
   `validate_report_against_plan` enforces exact cohort key coverage and
   denominator recomputation.
4. **Witness evidence binding.** `retained`/`excluded` verdicts require
   `artifact_schema == mumei-demo.baseline-witness-retention-evaluation/v0`
   verbatim plus sha256 plus the retention evaluator identity. A v0 vacuity
   replay artifact cited as retention evidence is rejected. Provenance
   `undeclared` never yields `retained`/`excluded` — it is unknown-family and
   never feeds resolution denominators. Caller hand-written verdicts without
   the evaluator artifact digest are invalid.
5. **Visibility floor.** Declared visible rows must be a subset of the training
   cohort (conservative: anything visible is training-only, never
   confirmatory); held_out must never contain visible rows. That pre-evaluation
   artifacts never reference held-out keys is a **trust assumption**, stated
   here honestly — the schema cannot prove a negative about artifact content
   outside the digested plan bytes. A `none` visibility declaration is not
   represented as verified: visible rows are machine-verifiable cohort keys,
   and empty rows with binary visibility simply means nothing was declared
   visible — never proof of non-observation.
6. **Provenance schema pin.** `candidate_generation.provenance.class` is
   required and enum-pinned (`producer_declared`/`replay_captured`/
   `hand_picked`/`undeclared`/`synthetic`). Reports carry an explicit boolean
   `synthetic` marker; synthetic reports are never real cohort evidence.
7. **not_established precedence.** Rules carry a mechanical `role`:
   `guard` (must classify not_established), `decision`, `catchall` (exactly
   one, last precedence, empty conditions, classification not_established).
   Oracle conformance is exhaustively verified.
8. **Canonicalization.** `digest_manifest.canonicalization_spec` pins portable
   implementation-independent rules verbatim (UTF-8, recursive lexicographic
   key ordering, compact separators, minimal decimal integers, no floats,
   plan_digest excluded). The digest covers the entire plan content.
9. **Arithmetic semantics.** `arithmetic_semantics_assumption` is a required
   plan key that must honestly state the witness replay arithmetic semantics
   (intermediate overflow, bitvector width) is **unpinned** in this schema
   lane — cited artifacts carry their own evaluation semantics as a boundary
   assumption.

## Hardening (blocking review round 2)

- CLI cross-validation is wired: `--plan` + `--report` always runs
  `validate_report_against_plan` (cohort exact coverage, classification
  re-application, baseline label exactness, row-mapping binding).
- Report baseline labels are exact-matched against frozen plan labels;
  `artifact_row_reference` must match `baseline_labels_binding.row_mapping`;
  contradiction with explicit `is_false_acceptance`/`is_correct_behavior` is
  rejected.
- Provenance classes are the verbatim #589 evaluator classes
  (`mumei_counterexample_on_buggy`, `hand_picked`, `undeclared`) plus the
  separate `synthetic` fixture marker — never merged.
- Evaluator identity is an exact pinned string; prefix/suffix spoofing fails.
- Floats are recursively rejected (canonicalization prohibits them); duplicate
  JSON object keys are rejected at load time — canonical digests never depend
  on silent overwrite semantics.

## Not established / open

- Bitvector width and intermediate-overflow semantics of witness replay are
  unpinned (item 9) — resolving them belongs to the evaluator lanes, not here.
- Real verifier binary identity pinning (which mumei binary produced a witness)
  is out of scope for the schema lane; artifact digests bind bytes, not the
  producing binary.
- The held-out non-reference property of pre-evaluation artifacts is a trust
  assumption, not a machine proof (item 5).
- Validators never execute solver or binary artifacts; digest equality is byte
  identity, never truth of content.
- **Artifact binding in this lane is schema/sha256 shape binding only.** Exact
  correspondence between a cited artifact's bytes, its recomputed digest, and
  its declared verdict is NOT established here — that requires an independent
  consumer-side re-check lane (recomputing digests from actual bytes and
  re-verifying verdicts), which is mandatory separately and does not exist in
  this lane. Nothing here claims that level of exactness.

## v2 refinement round 3 (in-place schema fix — pre-freeze rationale)

This schema is refined **in place** as `v2` rather than versioned to `v3` because
no real freeze has ever been executed against it: pre-registration means the
schema may evolve freely until the first real measurement freeze binds evidence
to it. Multiplying schema versions before any evidence exists would only
fragment the validation surface without protecting any frozen artifact. Once a
real freeze occurs, any further schema change requires a new version.

Two gaps closed in this round:

1. **Provenance vocabulary separation.** Candidate generation provenance and
   baseline witness retention provenance are different domains and now use
   disjoint validator constants:
   - `WITNESS_PROVENANCE_CLASSES` — verbatim from the merged #589 evaluator
     (`mumei_counterexample_on_buggy`, `hand_picked`, `undeclared`, `synthetic`);
     valid only in `baseline_witness_retention.witness_provenance_classification`.
   - `CANDIDATE_PROVENANCE_CLASSES` — `synthetic` (explicit fixture marker) and
     `producer_declared` (real candidates); valid only in
     `candidate_generation.provenance.class`.
   `producer_declared` candidates must carry
   `trust_basis: "producer_declaration_only_not_machine_verified"` verbatim —
   declared provenance is never presented as verified. Cross-contamination in
   either direction is rejected by enum membership. `synthetic` exists in both
   vocabularies as the fixture marker only and never conflates roles.

2. **Machine-readable cohort composition.** Each cohort carries
   `baseline_composition` with exactly five non-negative integer facts:
   `false_acceptance_rows`, `correct_behavior_rows`,
   `false_acceptance_distinct_defects`, `correct_behavior_distinct_defects`,
   `unclassified_rows`. The validator recomputes every fact from the pinned
   `baseline_labels` and rejects any mismatch — composition facts are
   machine-consistent, never producer-adjusted. Consumers recompute structural
   measurability directly from these facts: a cohort whose
   `false_acceptance_distinct_defects` is zero can never measure
   `false_acceptance_resolution`, however the measurement is executed. This is
   deliberately chosen over producer-declared `measurable_classifications`:
   declared measurability could be laundered, pinned composition facts cannot.

Weakening check: decision table precedence semantics, frozen boolean verbatim
comparison, artifact shape binding, canonicalization, retention/vacuity
vocabulary separation, and all round-2 hardening are unchanged.
