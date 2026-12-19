# Canonical layout spec — semantic-gap control family v1

Status: canonical. Registry-bound in `schemas/registry.json` for:

- `mumei-demo.semantic-gap-control-manifest/v1`
- `mumei-demo.reviewer-comprehension-rubric/v1`
- `mumei-demo.semantic-gap-controls/v1`

## 1. Artifact identity

This family defines the adapter-level semantic-gap negative-control suite used by the `semantic_gap_controls` scenario. The suite demonstrates that selected semantic-gap classes can be represented and surfaced mechanically in demo evidence before all verifier-side detectors exist end to end.

The report is control evidence only. It is not verifier output, not a proof object, not a semantic-equivalence proof, not a termination proof, and not a progress proof.

## 2. Control manifest layout

`mumei-demo.semantic-gap-control-manifest/v1` has top-level keys:

- `schema_version` — exact schema string;
- `reviewer_comprehension_rubric` — strict relative fixture path;
- `controls` — non-empty array of control entries.

Each control entry carries:

- `id` — unique stable identifier;
- `title` — human-reviewable title;
- `gap_kind` — semantic-gap class;
- `evaluator` — deterministic evaluator name;
- `fixture` — strict relative fixture path beneath the scenario fixture directory; traversal and symlink components fail closed;
- `expected_detection_surface` — the exact surface the control is intended to exercise;
- `boundary` — honesty boundary for that control.

The evaluator-to-surface binding is closed. A manifest that names a different surface for an evaluator fails closed, because control registration must not silently weaken the intended detection surface. Unsupported top-level or per-control fields also fail closed rather than being ignored as schema drift.

## 3. Reviewer comprehension rubric layout

`mumei-demo.reviewer-comprehension-rubric/v1` has top-level keys `schema_version` and `dimensions`. Each dimension carries `id`, `question`, `expected_answer`, and `scoring`.

The required dimension ids are:

- `assurance_status_vocabulary`;
- `claim_target_layer`;
- `termination_progress`;
- `trust_boundary`;
- `evidence_freshness`.

Dimension ids must be unique. Unsupported per-dimension fields fail closed; additional dimensions beyond the required set may be added when they use the same four-field shape. The rubric is evaluation scaffolding for reviewer comprehension. It is not a substitute for machine checking.

## 4. Report layout

`mumei-demo.semantic-gap-controls/v1` has top-level keys:

- `schema_version` — exact schema string;
- `boundary` — adapter-level honesty boundary;
- `controls` — per-control results;
- `summary` — counts for `total`, `detected`, `not_detected`, and `not_established`;
- `reviewer_comprehension` — rubric registration metadata and digest;
- `three_layer_specification_scenario` — design-document registration metadata and digest.

Each control result carries the control identity, `expected_detection_surface`, closed status (`detected` or `not_detected` in v1), a deterministic detection evidence object, fixture path, fixture sha256, and per-control boundary. Evidence objects may contain digests, counts, labels, statuses, and bounded structural facts needed for consumer recheck. They must not contain secrets or execute fixture text.

## 5. Field semantics and honesty boundary

Consumers fail closed on duplicate JSON object keys and non-finite numeric values rather than silently accepting ambiguous input.

`detected` means only that the deterministic control evaluator surfaced the planted semantic-gap representation. It does not mean the production verifier, compiler, translator, or Lean bridge detects that class end to end.

Contract comparisons in v1 use lexical whitespace normalization only. A mismatch is review evidence that a representation or obligation differs; it is not a proof of semantic inequivalence. A match is not semantic equivalence.

Finite replay entries are observations inside their declared bounded profile. They are never deductive proof outside that profile. Hash equality is a freshness or identity check, not correctness evidence. Resource exhaustion and missing normal-progress witnesses must remain distinct from partial correctness.

## 6. Binding and versioning notes

v1 is the first version. Any widening of output surfaces, status vocabulary, evaluator bindings, or trust claims requires a schema review and versioned change.

### Changelog

- 2026-12-19: initial canonical spec
