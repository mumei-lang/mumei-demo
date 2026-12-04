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
artifact_reference, artifact_sha256, cohort_scope, access_phase}` and
deliberately **no timestamps**. Timestamps in logs are producer-declared
precision theater — unverifiable either way — so the schema omits them; any
timestamp key is an exact-keys violation.

`access_phase` is one of `pre_measurement / measurement / post_measurement`.
This is what makes real measurement logically possible at all: measuring the
held_out cohort *requires* reading held_out artifacts, so a blanket
held_out-entry prohibition would make measurement impossible. The fail-closed
trigger is scoped precisely: a single `pre_measurement` entry with
`held_out` (or `all`) scope forbids held_out evidence — measurement-phase and
post-measurement access are legitimate. The phase is producer-declared like
everything else in the log; honesty is enforced structurally because a false
measurement-phase declaration is a permanent signed artifact, and this is
pinned in `trust_boundary`.

Two consistency requirements close the remaining holes: an empty log combined
with non-empty `cohorts_measured` is a contradiction (measurement necessarily
accesses cohort artifacts), and every measured cohort must be covered by at
least one measurement-phase entry scoped to it or to `all`.

Completeness of the log is a producer declaration — omitted accesses are
undetectable. This is the residual trust assumption, pinned in
`trust_boundary`.

### 5. trigger_verbatim exact-match semantics

`trigger_verbatim` must be a byte-for-byte member of the frozen plan's
`post_outcome_invalidation.rules` array — only the pinned array shape is read;
legacy single-rule objects or stray strings elsewhere in plan bytes are never
collected. Paraphrases, summaries, or invented triggers are rejected. This is
exact byte membership, not semantic equivalence — the consumer re-collects the
same strings from plan bytes.

### 6. Cross-validation binds bytes, not claims

Cross-validation first requires the frozen plan itself to be schema-valid
under `validate_plan_v2` — binding evidence to a schema-invalid plan is
meaningless, and an embedded `plan_digest` that disagrees with the canonical
digest already fails there.

When `invalidation_occurred` is true, the declared digest set must **exactly
equal** the sha256 set of bundle byte-strings that parse as shape-valid
invalidation records binding the plan digest with exact-rule triggers. Random
files whose bytes merely hash to a declared digest never count; undeclared
valid records in the bundle fail the exact match. Every record's
`evidence_reference` — whether passed directly or discovered in the bundle —
must be present in the bundle bytes and its sha256 must match the raw bytes:
a digest pin without byte presence is meaningless.

The false declaration is symmetrically strict: any shape-valid plan-bound
record discovered in the bundle bytes contradicts `invalidation_occurred:
false` — scanning only explicitly passed records is insufficient. And because
pre-measurement `held_out`/`all` access is itself one of the frozen plan's
invalidation triggers, a manifest whose access log contains such an entry must
either declare no invalidation falsely (rejected) or carry a valid record
quoting the exact held_out access rule — the trigger cannot be silently
ignored.

### 7. Executor coherence across plan and manifest

The frozen plan's `measurement_executor` is the pinned identity of the binary
that may produce outcomes. Cross-validation enforces it exactly: a
`pinned_binary` plan requires the manifest to declare `pin_status: pinned`
with `binary_sha256`, `source_commit` and `binary_version` byte-identical to
the plan's `binary_sha256`/`source_commit`/`version` (field names differ
deliberately between the schemas; the bytes must not). An honest unpinned
manifest declaration cannot satisfy a pinned plan — it fails closed rather
than degrading the pin silently. A `synthetic_no_measurement` plan admits no
completion manifest at all: no measurement exists, so there is nothing to
complete. Record-only validation is unaffected — invalidation records are
shape/digest evidence independent of measurement existence.

### 8. CLI boundary notes (producer-side only)

The `--record` CLI paths inject record bytes into the cross-validation bundle
map under `record:<path>` keys. This is a producer-side convenience wiring;
the consumer lane derives its own bundle mapping from the bundle pin manifest
and never trusts producer-side file arrangement. Record digests in
`invalidation_declaration` always commit to the **raw bytes** of the record
file as-is — never re-serialized canonical JSON — so digest verification is a
pure byte identity check independent of any canonicalization rules.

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
