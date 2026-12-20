# Canonical layout spec — `mumei-demo.human-decision-application/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Record of applying an ingested human decision to copied lanes only, produced
by `scripts/apply_ingested_decision.py`. The machinery is identical to what a
real qualifying event would use — the only difference is the provenance of
the pinned event record, which the artifact carries honestly (test-fixture vs
retrieval-recorded).

## 2. Field semantics

- application mutates copied lanes only; lane digests before and after are
  recorded and any real-lane byte change fails closed
- requirement row spans inside the requirements array are located with a real
  JSON parser (string-safe) — never regex over structure; absent or ambiguous
  rows fail closed
- a human-external record is not accepted on the rehearsal path: closing any
  real row requires a separate concrete human decision event
- accept transitions are validation-chain aware: fake or syntactically
  non-empty `linked_clauses` never by themselves make a copied row
  `formalized`. Honest absence of formalization support can still land as
  `unformalized`; malformed, stale, contradictory, or ambiguous support fails
  closed. Any `formalized` transition requires the exact support contract in
  `docs/schemas/formalization-support-v0.md` and occurs only after measured
  successful revalidation
- copied-lane revalidation never validates merely the first globbed `.mm`
  file. One live `.mm` file is unambiguous; multiple files require the exact
  digest-bound validation-evidence declaration described by the formalization
  support schema, otherwise revalidation is `not_established` and no
  decided-status transition is applied
- verification runs in a throwaway measurement copy. Hidden post-copy additions,
  removals, or modifications outside the intended requirements/spec-edit surface
  fail closed rather than being silently carried into application evidence
- measured revalidation `per_file` entries carry exact keys `spec_file`,
  `verifier_status`, `verifier_reported_status`, `exit_code`, and
  `spec_sha256`; a nonzero process exit is measured failure even if stdout
  reports `success`, while unparseable output remains `not_established`
- `formalization_gate.traceability_sha256` pins the exact traceability bytes
  whose target-row `linked_clauses` were compared with valid support; absence
  of the file is recorded as `null` and valid formalization fails closed
- `formalization_gate` has exact keys `status`, `support`,
  `traceability_sha256`, `consumer_recheck`, and `boundary`. It records the
  assessment status (`not_applicable` for non-accept decisions), a bounded canonical
  digest reference to valid support (never an echo of unbounded producer
  clause/boundary text), and the non-authority boundary. The support reference
  has exact keys `schema`, `lane`, `requirement_id`,
  `traceability_requirement_id`, `sha256`, and `canonicalization`; the digest
  is over canonical JSON with sorted keys, compact comma/colon separators,
  `ensure_ascii=false`, and UTF-8 encoding. When valid support is present,
  `consumer_recheck` records the machine-readable `mumei_verify_cert` passed
  status, exact certificate-to-contract digest pairs, `read_only: true`, and
  `producer_text_executed: false`; it is `null` for honest absent support or
  non-accept decisions. Its exact keys are `method`, `status`,
  `read_only`, `producer_text_executed`, and `certificates`; each certificate
  entry has exactly `path`, `sha256`, `contract_path`, and `contract_sha256`.
  Invalid support
  produces `not_established` problems rather than this artifact. This key is
  a compatible optional addition under the schema-registry additive-change
  rule: no existing key is removed or reinterpreted and consumers written to
  the current spec must tolerate presence and absence. Historical artifacts
  without it used the legacy shallow formalization gate and must not be
  reinterpreted as validation-chain-aware. Consumers pinned to the
  pre-addition exact-closed shape must reject the additive artifact shape as
  unsupported rather than silently ignore the key;
  consumers requiring the hardened gate must treat absence as not established

## 3. Binding and versioning notes

Application records are evidence of mechanical application, never of decision
validity — the ingestion validator's verdict travels with the pinned event,
not with this artifact.

### Changelog

- 2026-12-06: initial canonical spec
- 2026-12-20: compatible optional output addition and semantic hardening —
  documented validation-chain-aware formalization gating, exact multiple-`.mm`
  disambiguation, post-revalidation transitions, hidden-copy-mutation
  fail-closed behavior, and the additive-field consumer posture for
  mumei-demo#966. No schema version bump because no existing key is removed;
  hardened meaning is established only by `formalization_gate`, never by
  reinterpreting historical artifacts that lack it.
