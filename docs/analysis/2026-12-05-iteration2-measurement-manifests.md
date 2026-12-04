# Iteration-2 measurement manifests — design and trust assumptions

Date: 2026-12-05
Status: design + producer-side validation machinery (no real measurement outcomes, no freeze execution, no candidates)

## Purpose

Two schemas cover the operational boundary of a real iteration-2 measurement:

- `mumei-demo.iteration2-measurement-manifest/v0` — measurement completion + artifact access manifest
- `mumei-demo.iteration2-invalidation-record/v0` — post-outcome invalidation record

Producer machinery in `scripts/validate_iteration2_measurement_manifests.py`
validates shapes, digest pins, and cross-bindings against the frozen plan. The
consumer lane independently re-checks the same bytes; nothing here is evidence
by itself.

## Core design decisions

### 1. "Absence proves nothing" — declarations live inside the manifest

A missing invalidation record file is indistinguishable from a lost file, a
half-written bundle, or evidence destruction. Therefore the *only* legitimate
evidence that no invalidation occurred is the explicit declaration inside a
valid measurement manifest:

```
invalidation_declaration = { invalidation_occurred: false, record_digests: [] }
```

`invalidation_occurred: false` requires empty `record_digests`; `true` requires
non-empty digests, each of which must match the sha256 of record bytes present
in the bundle. A valid record coexisting with a `false` declaration is a
contradiction and fails closed.

Symmetrically, absence of the manifest itself means measurement is *not
complete* and no outcomes are evidence — pinned verbatim in
`completion_declaration`.

### 2. Wholesale demotion — invalidation is never partial

Following the frozen #586 principle: when invalidation occurs, the plan and all
bound outcomes demote wholesale to `not_established`. This is structural, not
procedural:

- `trigger_scope` records **where the trigger was detected** (which cohorts) —
  it is a detection-position record, never an effect scope.
- `invalidation_effect` is the single pinned value `entire_measurement`. Any
  other value is schema-invalid. Row-granularity keys in `trigger_scope` are
  rejected by exact-keys validation.
- `salvage_performed` must be `false`. Partial salvage is structurally
  unrepresentable.

Consequences for consumers: a single shape-valid invalidation record binding a
plan digest demotes **every** outcome bound to that plan digest — across all
cohorts — to `not_established`. Report bytes may (and should) remain in the
bundle as preserved evidence; requiring their absence would make honest
retention indistinguishable from evidence destruction. The bytes are checkable
for internal consistency but never become verified. Multiple records are
permitted but carry no additional meaning — the second record changes nothing,
so protocol notes recommend aborting measurement after the first.

### 3. Single executor identity

`executor_identity` represents exactly one executor. `pin_status` is either:

- `pinned` — `binary_sha256` must be a valid sha256 of the executing binary, or
- `unpinned` — `binary_sha256` must be null and the pin declaration must be the
  verbatim honest string stating outcomes are executor-identity-unverifiable.

Mixed executors are unrepresentable: there is no shape for a second binary. A
measurement that used more than one executor cannot issue a valid manifest,
which means measurement-not-complete, which means no evidence. The pinned
declaration only binds bytes — whether the pinned binary is the *right* binary
remains a trust assumption.

### 4. Access log without timestamps

`artifact_access_log` entries carry exact keys `{script_identity,
artifact_reference, artifact_sha256, cohort_scope}` and deliberately **no
timestamps**. Timestamps in logs are producer-declared precision theater —
unverifiable either way — so the schema omits them; any timestamp key is an
exact-keys violation.

`cohort_scope` is one of `training / confirmatory / held_out / auxiliary /
all`. A single `held_out` (or `all`) entry is a timestamp-independent
fail-closed trigger: held_out evidence is never admissible once any such entry
exists, and protocol treats it as a post-outcome invalidation trigger.
Completeness of the log is a producer declaration — omitted accesses are
undetectable. This is the residual trust assumption, pinned in
`trust_boundary`.

### 5. trigger_verbatim exact-match semantics

`trigger_verbatim` must be a byte-for-byte member of the frozen plan's
`post_outcome_invalidation` rule strings (collected recursively from the plan
structure, whether the single `{rule: str}` form or a list of entries).
Paraphrases, summaries, or invented triggers are rejected by cross-validation.
This is exact byte membership, not semantic equivalence — the consumer
re-collects the same strings from plan bytes.

## Trust boundary summary (verbatim-pinned in both schemas)

- `actor_identity` and `declared_timestamp` are producer declarations, never
  machine-verified.
- Digest chains verify byte integrity only — never the truth of a declaration,
  the time, or the identity.
- Access log omissions are undetectable.
- Hiding a fired trigger by falsely declaring `invalidation_occurred: false`
  is structurally undetectable — the machinery makes the lie explicit and
  singular, but cannot prevent it. The honest mitigation is role separation:
  the manifest issuer and the consumer re-checker are different actors, and the
  declaration exists as a permanent signed artifact.

## What this machinery never does

- Never generates candidates, never executes measurement, never observes or
  adjusts outcomes.
- Never treats synthetic fixtures as real evidence.
- Never verifies semantic correctness of the executor binary — only byte
  identity when pinned.
