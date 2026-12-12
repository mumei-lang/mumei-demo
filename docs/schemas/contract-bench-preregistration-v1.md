# contract-bench-preregistration v1

Schema id: `mumei-demo.contract-bench-preregistration/v1`

Pre-registration document schema for additional contract-benchmark measurements.
This is machinery and template only: the schema describes what must be fixed
before measurement execution. It does not execute anything, does not select
positive-control targets, and no measurement has been run against it.

## State machine

- `template` — cohort content-pinned, hypothesis and harness pins may be empty/null.
  `created_at_utc` must be null.
- `frozen` — all pins filled; `created_at_utc` must be a real ISO-UTC calendar
  timestamp. After freezing, the document bytes are immutable; corrections happen
  only through a transparent pre-execution amendment recorded outside the frozen
  document.

## Machine-checked invariants (validator-enforced, strict fail-closed)

- strict JSON: duplicate object keys and non-finite constants are rejected
- exact key sets at every level (root, hypothesis, cohort, entries, arms,
  intervention, harness_pins, execution_rules, artifact_closure, boundary,
  amendment_rules)
- cohort content-hash pinning: entries are the recursive file listing of the
  corpus directory, strictly sorted by POSIX relpath, each pinned by
  relpath/bytes/sha256; `corpus_digest` is the sha256 of the canonical entry
  list; when a corpus directory is supplied the validator rescans it and any
  content/membership drift fails validation; symlinks and unsafe relpaths are
  rejected
- arms: at least two, exactly one `control`, unique non-empty `arm_id` values;
  intervention artifact relpath/digest are null together or both present with
  the digest verified against the pinned file; frozen treatment arms require a
  pinned artifact
- operational failure vs measurement outcome separation: both vocabularies are
  fixed module constants and must match exactly; they are disjoint;
  `not_measured` is a measurement outcome state, never an operational failure
- whole-round retry ceiling: `whole_round_retry_max` is an int in `[0, 1]`;
  the terminal state after the retry budget is exactly `not_measured`
- `reclassification_prohibited` and `outcome_extension_prohibited` must be true:
  no reclassifying observed outcomes, no extending rounds after seeing outcomes
- correctness/adequacy non-promotion boundary: `non_promotion_statements` must
  be exactly the fixed statement list; `provider_determinism_assumed` must be
  false; the human-adjudication rule text must match exactly
  (`pending_independent_human` is never machine-substituted)
- artifact closure: vendoring rule exact text, preflight probe required, digest
  pin table required with pin fields exactly `[path, bytes, sha256]`, capture
  state attribution required
- amendment rules: pre-execution only, outcome-independent, frozen bytes immutable
- harness pins in frozen state: commit hex40, verifier binary sha256 hex64,
  non-empty model/endpoint/z3/mumei versions, temperature a number in `[0, 2]`;
  the API key rule records presence only — a key value in any artifact is a
  violation of repository secret rules and this schema carries no field for it

## Boundary

This schema does not establish detection quality, correctness, adequacy,
production acceptance or any measurement result. It exists so that a future
measurement's protocol is fixed before execution and machine-verifiable.
