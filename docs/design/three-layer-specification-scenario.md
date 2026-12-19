# Three-layer specification scenario: bounded integer square root

Status: Horizon 1 design draft and implementation-slice decomposition. This document defines a future scenario; it does not claim that the scenario or its proofs already exist.

## Purpose

The scenario demonstrates how one understandable correctness statement can move through three layers without silently changing meaning:

1. a mathematical ideal specification;
2. an executable reference implementation;
3. an optimized implementation.

The educational goal is not speed. It is to make reviewers answer, for every artifact, which layer is checked, which assumptions carry the claim, which behavior is only observed, and what remains unchecked or unsupported.

## Topic

Use integer square root over a bounded unsigned machine-integer domain. The optimized implementation is binary search; the reference implementation is a monotone linear scan. The domain is intentionally bounded so resource bounds, overflow behavior, and finite replay boundaries are explicit rather than implicit.

## Mathematical ideal specification

For input `x` in the declared domain `0 <= x <= MAX`, the ideal result `r` is the unique integer satisfying:

- `r * r <= x`;
- `(r + 1) * r` is outside the machine range, or `x < (r + 1) * (r + 1)`.

The ideal specification is mathematical and total over the declared domain. It does not depend on a particular search strategy, execution time, memory use, or implementation representation. The exceptional case is outside-domain input: it is rejected by contract rather than assigned a numerical meaning.

Initial non-goals:

- no claim about real-valued square roots;
- no unbounded-machine-integer claim unless the chosen numeric model states it explicitly;
- no termination proof imported merely because a finite test suite terminates.

## Executable reference implementation

The reference implementation is a linear scan from `0` upward. Its purpose is readability and auditability, not performance.

Required relationships:

- the reference implementation refines the mathematical ideal specification for every input in the declared domain;
- out-of-domain input is rejected before arithmetic that could overflow;
- every arithmetic operation used in the comparison either has a checked overflow contract or is rewritten into a comparison form whose safety invariant is explicit;
- the implementation exposes a small observer surface sufficient to record normal termination, rejection, resource exhaustion, and postcondition outcome separately.

The reference implementation is executable evidence only where execution actually occurred. A finite replay artifact must state its input profile and must not be promoted into deductive correctness evidence.

## Optimized implementation

The optimized implementation is binary search. Its purpose is to represent a realistic implementation whose internal invariant is less obvious than the reference scan.

Required relationships:

- the optimized implementation refines the same mathematical ideal specification over the same declared domain;
- the refinement edge from reference to optimized implementation is explicit and independently checked where the toolchain supports it;
- loop progress is represented separately from partial correctness;
- integer widening, truncation, overflow checks, and resource bounds are named assumptions or checked obligations rather than hidden implementation details;
- no benchmark result is treated as correctness evidence.

If the optimized proof is incomplete, the report must say so directly. A successful reference implementation does not transfer correctness to the optimized implementation without a checked edge.

## Error, non-determinism, and resource constraints

The scenario distinguishes these outcomes in machine-readable artifacts:

- input rejection outside the declared domain;
- normal termination with a result satisfying the postcondition;
- normal termination with a postcondition violation;
- panic, abort, timeout, memory exhaustion, or another resource failure;
- proof failure, proof vacuity, unreachable success-path cover, or missing progress witness.

There is intentionally no non-deterministic input generation in the first slice. If later versions add random or adversarial probes, their seeds, generators, and bounded profiles must be replayable.

Resource constraints for the first slice:

- linear scan iteration count is bounded by the declared input domain;
- binary search iteration count is bounded by an explicit bit-width or interval-size measure;
- execution evidence records whether normal termination happened and never treats resource exhaustion as a successful progress witness.

## Assurance vocabulary

Every artifact labels claims as one of:

- `checked`: a deterministic checker accepted the exact claim at the stated layer and boundary;
- `assumed`: the claim is an explicit premise, not a verified result;
- `unchecked`: the claim is meaningful but no current evidence establishes it;
- `unsupported`: the artifact or vocabulary cannot express the claim honestly.

The Claim Book summary must include what is not proven. In particular, finite replay, hash equality, external-tool exit status, and agent-generated proof text are not proof without independent checking.

## Minimal implementation slice

The first implementable slice is deliberately small:

1. Add fixtures for a bounded domain such as `0 <= x <= 2^16 - 1`.
2. Write the mathematical postcondition once in machine-readable form and reuse it as the named anchor for both implementations.
3. Implement only the linear-scan reference in Mumei with explicit input rejection and overflow-safe comparison obligations.
4. Record one positive in-domain execution, one boundary execution, and one rejected out-of-domain execution as observations, not proof.
5. Add a binary-search optimized implementation skeleton with its refinement edge initially labeled `unchecked`.
6. Add one negative control where the optimized implementation uses an off-by-one bound while the edge is falsely marked checked; the expected detection surface is the transformation-edge or canonical-contract comparison.
7. Add Claim Book rows that separately answer partial correctness, termination/progress, resource behavior, freshness, and trust boundary for each layer.

Completion of this slice means the scenario can explain the full three-layer design even while the optimized refinement proof remains `unchecked`. It does not require completing a Lean proof or a production compiler-correctness argument.

## Reviewer-comprehension evaluation

The scenario reuses `scenarios/semantic_gap_controls/fixtures/reviewer_comprehension_rubric.json`. A reviewer passes only when they can correctly identify:

- which claims are checked, assumed, unchecked, or unsupported;
- whether an artifact talks about the mathematical specification, reference implementation, optimized implementation, or executable observation;
- whether termination/progress is established separately from partial correctness;
- which trust boundary accepted the evidence;
- whether dependency and toolchain freshness has been rechecked by the consumer.

## Relation to semantic-gap negative controls

`semantic_gap_controls` is the adapter-level control suite for the evidence surfaces this scenario needs. The future square-root scenario should consume real verifier outputs where available, but it must preserve the same negative controls so later evidence-format regressions remain detectable even before all verifier-side semantic-gap detection exists end to end.
