# T1-I4: migration-recommendation gate — re-evaluation and supersession cadence

Date: 2026-12-05. Operational documentation for the gate artifact introduced
in `2026-12-05-t1-iteration2-verdict-gate-design.md` (increments I1–I3:
schema and first instance, template doc wiring, regression tests). This
document is the cadence contract:
when the gate instance is re-authored, who authors it, and how review happens.
It changes no schema, no instance, and no machinery.

## The rule

**A gate instance is never edited in place.** When the evidence it pins is
corrected, extended, or outdated, a *new* instance is authored with a new
`gate_instance_id`, its `supersedes` field naming the instance it replaces.
The superseded file remains in the repository as history. This mirrors the
measurement program's own supersession-not-rewrite rule: evidence corrections
supersede, never rewrite, and superseded digests are recorded verbatim.

## Trigger conditions

Re-evaluation is event-driven, never scheduled. Exactly four events trigger
authoring a new instance:

1. **A measurement round closes** — both consumer lanes verified, commitment
   recorded. The new round's verdict must be incorporated; the new instance
   pins its manifest digest, machinery revision, and outcome distribution
   verbatim alongside the still-valid historical rounds.
2. **A round invalidation is declared** — a previously consumer-verified round
   is found defective (evidence tampering, pre-registration violation,
   machinery defect discovered post hoc). Per the decision table, round
   invalidation degrades the gate to `T-manual` regardless of what the
   remaining rounds show, until a replacement round closes.
3. **Machinery revision advance** — the generation/freeze/measurement
   machinery moves past the revision the latest pinned round was measured
   under. The evidence is now stale by definition; the validator's
   stale-evidence check (`--current-machinery-revision`) rejects any
   non-`T-manual` tier. The honest response is a new instance at `T-manual`
   citing the staleness — never silently carrying the old tier forward. Note
   this does not require a new measurement round to have run: staleness alone
   forces the degradation.
4. **A defect in the instance itself** — a pin error, an incoherent rationale,
   a boundary-text violation discovered in review. Corrected by supersession
   with the defect recorded verbatim in the new instance's rationale.

Non-triggers, explicitly: a calendar interval elapsing, a tier being
inconvenient for a demo or a consumer pilot, a user asking for a higher tier.
The tier is what the evidence says; it is never negotiated.

## Who authors

The instance is a **hand-written judgment artifact** — deliberately never
auto-computed. The author is the operator of the measurement program (today:
the mumei-demo maintainers running the iteration-2 rounds), because authoring
requires exactly the judgment the schema cannot express: whether the outcome
distribution supports the tier, how the rationale honestly scopes the claim,
and whether the payment-vertical structural-similarity observation still
holds.

Automation is limited to validation: `validate_migration_recommendation_gate.py`
checks exact-keys conformance, pin/evidence byte coherence, tier coherence,
stale-evidence degradation, and supersession consistency. It never writes or
proposes an instance. This split is deliberate — over-automation of a
judgment artifact is explicitly out of scope in the T1 design.

## How review happens

A new instance lands as its own pull request containing exactly:

- the new `migration-recommendation-gate.json` (replacing the template copy —
  the starter template carries the *current* instance, history lives in the
  measurement evidence chain);
- the rationale diff in the PR description: what triggered re-evaluation
  (which of the four events), what changed in the tier and why, the verbatim
  outcome distributions relied on;
- confirmation that the validator passes with `--evidence-root` and
  `--current-machinery-revision` both supplied — the full fail-closed
  configuration, not the blind default.

Review checks, in order:

1. **Pin discipline** — every digest in the instance matches the committed
   evidence bytes (machine-checked; a reviewer verifies the check actually
   ran, not just that CI is green).
2. **Tier coherence** — the declared tier is consistent with the pinned
   latest-round outcomes per the decision table (machine-checked), and the
   human rationale does not overclaim beyond it (human judgment).
3. **Boundary text intact** — the instance still carries the recommendation-
   taxonomy-only boundary; any softening of the boundary text is a rejection
   ground by itself.
4. **Supersession chain** — `supersedes` names the correct predecessor; the
   predecessor file is untouched.

## What consumers see

The starter template carries one file: the current instance. A consumer who
vendored the template earlier holds a stale copy — this is expected and
honest: the gate explicitly does not predict per-codebase outcomes, so a
stale tier is never silently misleading about *their* code. The consumer
journey documentation (`MIGRATION_REVIEW.md` section 0) directs reviewers to
treat an unrecognized or surprising instance as a prompt to read the current
evidence, not as a reason to skip review.

## Honest limits

The cadence cannot guarantee timeliness: between a machinery advance and the
authoring of the degrading instance, the template may carry a tier the
evidence no longer supports. The mitigation is the validator's
stale-evidence check — review procedure requires running it with
`--current-machinery-revision` supplied, making staleness loud rather than
silent at review time — plus this document's rule that the degradation
instance is a small, fast PR needing no new measurement. The cadence also cannot prevent a
future operator from abandoning the rule; it can only make abandonment
visible, because every instance is pinned, superseded publicly, and
machine-checked.
