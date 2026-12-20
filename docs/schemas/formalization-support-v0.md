# Canonical layout spec — `mumei-demo.formalization-support/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Validation-chain support contract carried under a decision packet's
`formalization.validation_chain_support` field and consumed by
`scripts/formalization_support.py`. The contract is a narrow copied-lane
formalization gate: it binds exact candidate, contract, validation, and
certificate bytes so a syntactic `linked_clauses` list can never by itself
justify a `formalized` transition.

The support contract is not a standalone approval artifact. It is producer-
supplied candidate metadata whose value is only that every material reference
is machine-readable, digest-bound, internally consistent, and independently
recheckable by a consumer from the pinned bytes.

## 2. Layout

Exact top-level keys: `schema`, `lane`, `requirement_id`,
`traceability_requirement_id`, `application_state`, `candidate_artifact`,
`proposed_linked_clauses`, `contract_artifacts`, `validation_artifact`,
`proof_certificate`, `consumer_recheck`, `boundary`.

- `schema` — exactly `mumei-demo.formalization-support/v0`
- `lane`, `requirement_id`, and `traceability_requirement_id` — exact lane
  and row identity; cross-lane or cross-row support fails closed
- `application_state` — exactly `unapplied` for an open-row transition
- `candidate_artifact` — exact `path`/`sha256` reference to the unapplied
  formalization candidate; every direct artifact reference in this support
  contract must remain inside the declared lane tree without symlink-scope
  escapes. The candidate must use
  a versioned `mumei-demo.*formalization-candidate/v*` schema, declare
  `state: candidate_unapplied`, and carry the same lane/row identity and the
  same proposed clauses
- `proposed_linked_clauses` — non-empty clause objects with exact `atom`,
  `clause_text`, `clause_type`, and `role` fields. They must byte-for-byte
  equal the candidate's `proposed_traceability_row.linked_clauses` and the
  target traceability row's current `linked_clauses`; duplicates, missing text,
  unknown clause types, clause mismatch, and fake clause text fail closed.
  Existing row links are candidate extraction input, not endorsement: they may
  coexist with an `unformalized` row before decision application, and equality
  with those links is necessary only because the shallow gate historically
  treated that row as its input evidence
- `contract_artifacts` — non-empty exact digest-bound `.mm` artifact set.
  Every linked atom must occur unambiguously in this set, and each linked
  clause's whitespace-normalized text must exactly match the `requires` or
  `ensures` clause of that atom in the digest-bound `.mm` bytes. Every
  contract artifact must also be digest-bound in the candidate's
  `formal_artifacts`
- `validation_artifact` — exact artifact digest plus schema, target
  requirement, required roll-up, and expected traceability scope. The artifact
  isolate exactly one requirements row, which must be the target row with
  `validation_rollup: valid`, `traceability_status: formalized`, honest
  `approval_state: unreviewed`, and linked atoms exactly covering the support
  clause atoms; the requirements summary must agree with that isolated scope.
  Each linked atom
  entry must be unambiguous, valid, linked to exactly the target row, and carry
  check evidence whose checks are valid with no findings. Its provenance must
  digest-bind the spec input as one of the declared contract artifacts and
  must declare an exact target-row-only scope with
  `live_traceability_used: false`; scope violations fail closed
- `proof_certificate` — exactly `required: true` with exact certificate
  `path`/`sha256`. Unavailable certificate evidence is invalid formalization
  support, never honest absence; use no support object for an unformalized
  accept instead. The certificate must record `all_verified: true` and every
  linked atom as `verified`, and each linked requires/ensures field must match
  the proposed clause modulo whitespace. The validation artifact provenance
  must pin the same bytes
- `consumer_recheck` — exact machine-readable certificate-recheck contract:
  `method: mumei_verify_cert`, `read_only: true`,
  `producer_text_executed: false`, and a certificate reference set exactly
  matching the candidate's certificate artifacts. Each certificate reference
  has exact `role`, `path`, `sha256`, `contract_path`, and `contract_sha256`
  fields; the contract pair must itself be one of the digest-bound contract
  artifacts. Each referenced certificate must exist at the pinned digest,
  parse as a certificate, record `all_verified: true`, have every recorded
  atom `verified` rather than trusted/assumed, and be pinned in
  validation-artifact provenance. Before a valid formalized transition, the
  copied-lane machinery reruns `mumei verify-cert` for every declared pair in
  a throwaway flat directory containing the exact declared contract and
  certificate set; nonzero exit or missing exact all-verified output fails
  closed. `read_only` means the lane and pinned input artifacts are never
  written; any verifier-local writes are confined to the throwaway directory
- `boundary` — explicit non-promotion language. It must state that the support
  is not approval, production acceptance, host equivalence, business adequacy,
  or semantic-equivalence evidence

The layout is closed: missing or additional keys are malformed evidence, not
honest absence. Unlike the optional packet/application surfaces that carry
it, this support object has no additive-extension allowance inside v0; any
future field addition, removal, or semantic reinterpretation requires a new
schema version. Producer self-certification strings such as independent
verification claims, sign-off, production-readiness, or trusted-evidence
assertions fail closed wherever they appear in the support object.

## 3. Absence, ambiguity, and fail-closed semantics

A packet with `formalization.state: absent` carries honest absence only when
no support object is present. For compatibility with historical packet shape,
`agent_proposed_unendorsed` without `validation_chain_support` is also honest
absence and may still complete as an **unformalized** accept after measured
successful revalidation. Once a support object is present, malformed,
unavailable, stale, contradictory, or incomplete support is invalid evidence
and fails closed; it is never collapsed into absence.

Validation-chain support establishes only the narrow mechanical gate for a
copied-lane `formalized` transition. Finite verifier output, digest equality,
producer text, or certificate presence alone is not formalization evidence.
Nothing in this schema asserts human approval, implementation correctness,
production acceptance, business adequacy, host-language type-dispatch
equivalence, extraction fidelity, or semantic equivalence.

## 4. Copied-lane `.mm` selection

When a copied lane contains exactly one live `.mm` file, that file is the
unambiguous revalidation input. When it contains multiple `.mm` files, the
packet must digest-bind exactly one present `validation_evidence` artifact,
and that artifact's provenance must digest-bind exactly one lane `.mm` spec
input matching `spec_source.path`. This is the exact declared singleton
artifact set: the machinery never infers additional specs and never partially
validates a multi-reference declaration. Missing references, multiple references,
stale digests, malformed artifacts, absent spec inputs, or disagreement
between `spec_source` and provenance are ambiguous and fail closed. Symlinked
validation-evidence or spec paths are lane-scope escapes and also fail closed.
The first glob result is never validation evidence.

## 5. Changelog

- v0 (2026-12-20): initial binding for issue mumei-demo#966 — validation-chain
  aware copied-lane formalization support and exact multiple-`.mm`
  disambiguation.
