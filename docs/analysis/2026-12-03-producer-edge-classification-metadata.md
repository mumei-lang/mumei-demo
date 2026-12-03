# Producer-side per-edge classification metadata: minimal design and prototype

Date: 2026-12-03
Issue: mumei-demo#476
Inputs: evidence edge taxonomy (`scripts/evidence_edges.py`), consumer pilot re-check harnesses
(mumei-audit-consumer-pilot #34, #38).

## Design premise change

#476 deferred this question until a second consumer of the trust report schema existed.
The consumer pilot now exists, so the stability requirements are clearer: the consumer-pinned
taxonomy is load-bearing and must not weaken. This slice is therefore deliberately minimal —
a design plus a prototype on one pack — not a schema migration.

## Design

**Producer metadata is declarative input, never evidence.** When a producer artifact carries
a `producer_classification` field, the field itself is `producer_declared` by construction:
it is the producer's own claim about its artifact. It can never upgrade, weaken, or replace
the consumer-pinned classification of any edge. Consumers that do not implement the cross-check
are unaffected; consumers that do implement it treat the metadata purely as claims to validate.

**What it buys.** Drift detection becomes semantic rather than only structural: today a consumer
detects that a link name changed; with producer metadata it can also detect that the producer
*intended* a different evidence strength than the consumer establishes — which is exactly the
overclaim failure mode the taxonomy exists to prevent. It also makes producer intent explicit
at authoring time: writing the classification down forces the producer to confront what its
own artifacts actually are.

**Mismatch semantics (the cross-check verdicts):**

| producer claim vs consumer expectation | verdict | severity |
|---|---|---|
| same class | agree | pass |
| producer claims a strictly weaker class | agree_conservative | pass — an honest conservative producer is not a defect |
| producer claims a strictly stronger class | producer_overclaim | fail — the producer overclaims its own evidence |
| producer uses a class outside the consumer-pinned vocabulary | unsupported | fail — unknown vocabulary fails closed |
| artifact carries no producer_classification | not_established | pass with note — metadata is optional in the prototype; its absence is never silent evidence either way |

Strength ordering for the prototype: `semantic_equality` > `translation_validation` >
`finite_observation` > `content_identity` > `producer_declared` > `assumed_correspondence`.
`unsupported` and `not_established` are terminal absence classes, not strengths.

## Prototype scope and honest limits

The prototype lands on the easter3 pack only: each artifact carries `producer_classification`,
and `scripts/check_easter3_golden_path.py` cross-checks the claims against the prototype
expectations using the mismatch matrix above. This is a reference implementation of the
cross-check, producer-repo-side; consumer-pilot adoption of the cross-check is a separate
decision for that repository, and this slice does not touch consumer independence.

What this slice does not do: no schema version bump (the field is additive and optional), no
changes to `scripts/evidence_edges.py` vocabulary, no core/agent emission changes (that is the
eventual home of this metadata per the issue, and it is a separate schema question), no
requirement that any consumer consume the metadata.
