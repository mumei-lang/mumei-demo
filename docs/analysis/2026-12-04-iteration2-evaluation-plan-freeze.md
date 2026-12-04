# Iteration-2 replacement measurement: evaluation-plan freeze machinery

Date: 2026-12-04. This document covers only the validation machinery added in mumei-demo. No iteration-2 candidates were generated, no replacement measurement was executed, and the merged iteration-1 measurement report was not changed.

## Boundary

The machinery validates whether an evaluation plan is frozen completely enough for a later outcome report to bind to it. It does **not** judge candidate semantic adequacy, does **not** claim that a retained replay witness makes separation possible, and does **not** make a control failure into resolution evidence. A later report can bind a plan through `evaluation_plan_digest`; binding proves only that the report claims the same canonical plan bytes, not that the plan was semantically appropriate.

## Frozen surface

`proofs/replacement_recheck/iteration2_evaluation_plan.schema.json` documents the versioned plan surface, and `scripts/validate_iteration2_evaluation_plan.py` implements the fail-closed validator without non-stdlib dependencies. A plan must pin:

- schema version and candidate generation policy id
- candidate bytes manifest digest/reference and producer provenance
- exact `training`, `confirmatory`, `held_out`, and `auxiliary` cohort keys
- baseline outcome labels verbatim per key
- row-level and distinct-defect-level denominators
- the complete classification decision table and `not_established` rules
- the merged-outcome-field prohibition
- vacuity/control procedure, with control failure fixed as `not_established` and resolution promotion prohibited
- canonicalization and digest-manifest rules
- negative controls
- post-outcome invalidation conditions

The canonical plan digest is SHA-256 over UTF-8 JSON with sorted keys, compact separators, and the optional embedded `plan_digest` field excluded. This lets a checked-in plan carry a digest that the validator recomputes and rejects when stale or inconsistent. It does not authenticate authorship or prove that the plan was frozen before outcomes; those process claims need independent evidence.

## Why distinct-defect denominators are required

The iteration-1 primary cohort had 26 rows, but its three false-acceptance rows were all runs of `TS03-D09`: one distinct defect, not three independent defect families. The 23 correct rows covered nine distinct defects. A row-level denominator remains useful for deterministic accounting, but reporting only rows would overstate independence. Iteration-2 plans therefore must freeze both denominators before outcomes exist.

## Anti-tuning boundary

Known false-acceptance rows may inform a future generation policy only when that use is declared before candidate evaluation. Once any outcome is observed, changing candidate rules, cohort membership, classification, controls, or denominators invalidates the evaluation claim. The corrected rule can be evaluated only as a newly frozen iteration, preferably on outcome-blind held-out rows or first-run candidates.

Held-out rows are not defect-blind: the reference ports were hand-written with knowledge of defects. They can support outcome-blind confirmatory measurement, never live defect detection or defect-independent adequacy.

## Outcome-blind admission skeleton

`proofs/replacement_recheck/iteration2_candidate.schema.json` documents the candidate shape, and `admission_record` validates only that shape and records a caller-supplied pre-execution replay-witness diagnostic as `retained`, `excluded`, or `unknown`. Required candidate fields are `atom`, `params` with name/type pairs, a `types` mapping that exactly matches those parameter names and types, `struct_defs`, `requires`, `ensures`, `provenance`, and `policy_id`. Unknown fields fail closed.

The witness diagnostic is intentionally narrow and caller-supplied in this skeleton; the validator records it as unverified pre-execution diagnostic evidence rather than establishing it:

- `retained` means only that a pinned baseline replay witness is inside the candidate-admitted input region under whatever pre-registered checker a future implementation uses
- `excluded` means the candidate cannot resolve that baseline defect witness and must not be counted as resolving it
- `unknown` means no witness claim is established
- even `retained` never claims separation power, correctness, adequacy, or detection

The current skeleton records the diagnostic but deliberately does not evaluate contract expressions, because expression evaluation and semantic adequacy are separate implementation problems.

## Direct requires-witness design blocker

The recommended future vacuity control is a direct requires-satisfiability witness: a concrete counterexample to an `ensures:false` control is, when independently replayable against the `requires` clause, evidence that the requires region is non-empty. This is stronger and more honest than using buggy refutation as a proxy. It still establishes only non-emptiness of the requires region; it never establishes adequacy, separation, correctness, or resolution.

The blocker is the current CLI output surface: `mumei verify --json` diagnostics do not expose the counterexample/witness field needed by mumei-demo, even though mumei-core has counterexample raising and validation machinery internally. Implementing this honestly may require a mumei output-surface change or a pinned structured artifact that exposes replayable witness values. Until then, control-dependent rows must remain `not_established` when no independent witness exists. Control failure must never be promoted to resolution.

## Negative controls implemented

Tests cover malformed and unknown schema, unknown/extra shape, cohort overlap, empty or inconsistent denominators, baseline-label coverage mismatch, merged outcome fields outside verbatim baseline labels, undefined or incomplete classification rows, control-failure promotion, unsafe digest-manifest paths, malformed digests, plan-digest mismatch, report binding mismatch, missing or mismatched candidate fields, malformed or duplicate params, candidate/plan policy mismatch, caller-supplied witness evidence misclassification, invalid witness status or basis, duplicate JSON object keys, non-finite JSON numbers, and deterministic outputs.

## Recommended minimal next implementation slice

1. Use the validator to freeze an actual iteration-2 plan only after candidate policy, cohort split, and decision table are independently agreed.
2. Add a pinned replay-witness evaluator that can classify `retained`/`excluded` without reading measurement outcomes.
3. Resolve the direct requires-witness output-surface blocker in the owning repository before relying on improved vacuity controls.
4. Add independent outcome-blind defect rows before making any confirmatory claim; the current cohort diversity is insufficient for broad false-acceptance conclusions.
