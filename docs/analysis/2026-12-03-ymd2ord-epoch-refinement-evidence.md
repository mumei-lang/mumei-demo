# ymd2ord epoch ordinal refinement evidence

Date: 2026-12-03
Issue: mumei-demo#495
Related: mumei-demo#475, mumei-demo#491, mumei-agent#1497

## What is pinned

The first `_ymd2ord` migration slice contained a real specification refinement event: the initial draft of the R4 output contract encoded the epoch constant `719162`; the corrected contract uses `719163`. The correction was detected while checking ordinal arithmetic and finite host observations, most importantly that `1970-01-01` is epoch day zero in the reviewed model.

This slice preserves that correction as machine-checkable refinement evidence:

- `agent_traceability_before_epoch_refinement.json` — a retrospective reconstruction of the pre-correction R4 linkage.
- `agent_traceability.json` — the current reviewer-curated traceability artifact, now carrying revision 2 metadata for the correction.
- `epoch_ordinal_refinement_review.json` — a `mumei-agent.spec-refinement-review/v1` artifact covering every requirement id, with only REQ-R4 modified.

The pack digests pin all three files. The consumer re-check independently validates exact before/after linkage snapshots, coverage of all requirement ids, rationale presence for the conservative weakening flag, approval vocabulary, evidence references, and the refinement evidence boundary.

## Retrospective reconstruction boundary

The pre-correction traceability artifact did not exist when the erroneous `719162` draft was written. `agent_traceability_before_epoch_refinement.json` is therefore explicitly marked `reviewer-curated-retrospective-reconstruction`. It reconstructs only the clause-text delta needed to represent the correction; it is not a rewritten historical artifact and not approval evidence.

Artifact creation is not approval. The refinement entries remain `unreviewed` unless a human decision is explicitly recorded with an actor. This slice does not claim such approval.

## Why REQ-R4 is marked as weakening

The canonical refinement differ conservatively marks exact clause-text changes as potential weakening because it does not prove semantic strength ordering. In this instance the change is understood by reviewers as a correctness correction, not intentional weakening. The flag still requires a rationale; that is the desired fail-closed behavior. The rationale records the ordinal arithmetic and finite host observations that motivated the correction.

Finite host observations are finite evidence. They motivate and check this specification correction, but they do not establish whole-domain host semantic equivalence or business-domain adequacy. The existing shifted-epoch mutation control adds solver-side sensitivity evidence: reverting the corrected constant is rejected. That is still sensitivity evidence, not semantic equivalence.

## Difference from the valid-month fidelity gap

The epoch ordinal correction is a specification correction: the original constant did not express the intended epoch-day model, and the corrected clause replaced it.

The valid-month mutation row is different. Dropping the valid-month precondition still verifies because the total if-chain makes the implementation total over the modeled integer domain. That is an accepted fidelity gap in the current contract domain, not a corrected specification error. It remains mutation sensitivity evidence showing a boundary the contract does not enforce.

## Consumer negative controls

The consumer validation fails closed for:

- exact linkage-snapshot mismatches or typo'd clause links,
- silent requirement omission,
- missing rationale for the conservative weakening flag,
- approval-state misuse or actorless human review,
- hidden retrospective provenance,
- missing evidence references,
- weakened evidence-boundary text.

Passing this validation establishes only refinement-chain integrity over the pinned artifacts. It does not approve the refinement, prove host semantic equivalence, or establish business adequacy.
