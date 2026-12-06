# Canonical layout spec — `mumei-demo.iteration2-candidate-registry/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Cumulative candidate registry for iteration-2 measurement, written by
`scripts/build_candidate_registry.py` as `evidence/iteration2/candidates_registry.json`.
Derived artifact: mechanically computed from the frozen per-round measurement
reports — additive-only, never modifies historical evidence. Implements the
two-axis identity model of `docs/analysis/2026-12-06-candidate-id-stability-design.md`.

## 2. Layout

Exact top-level keys: `schema_version`, `derivation`, `candidate_count`,
`candidates`.

- `schema_version` — exactly `mumei-demo.iteration2-candidate-registry/v0`
- `derivation` — object with exactly `method`, `identity_rule`,
  `rounds_included`. Carries no filesystem paths: environment-dependent
  strings would break byte-level determinism of a derived artifact
- `candidate_count` — integer, equals `len(candidates)`
- `candidates` — list of entries sorted by `candidate_id`, each with exactly:
  - `candidate_id` — `cand-` plus the first 16 lowercase hex of the
    candidate artifact sha256 (content identity)
  - `candidate_sha256` — the full digest; exactly one digest per id
    (truncated-identity collision must never silently merge — the builder
    aborts instead)
  - `first_seen_round` — round name (`round<N>`) of first appearance
  - `rounds_carried` — sorted round names in which any row carried this
    candidate
  - `rows_carried` — list of `{round, row_key, cohort}` records, plus
    `lane` exactly when the round carries lane identity (round-7+);
    `row_key` is the corpus position `<defect_id>/run<N>`

## 3. Binding and versioning notes

The registry separates the two identity axes: row keys are corpus positions
(repeat across rounds, never candidate identities); candidate ids are content
identities (stable across rounds by construction). Round-over-round
content-coincidence is machine-checkable from this artifact alone, without
re-hashing evidence trees.

Determinism rule: output is byte-identical across runs and machines for the
same evidence tree — sorted keys, no timestamps, no environment-dependent
paths. The drift test (`test_committed_registry_matches_derivation`) enforces
that the committed artifact equals a fresh derivation.

## 4. Changelog

- v0 (2026-12-06): initial binding — candidate-ID stability phase 1.
- 2026-12-06: compatible additive sections — `row_generation_accounting`
  (exact via committed refusals artifacts where present, honestly partial
  otherwise, source declared per scope) and `position_stability` (byte-level
  identity timelines per corpus position — never a semantic-equivalence
  claim). Phase 2; no version bump per additive-addition rules
