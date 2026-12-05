# Schema registry phase 2 — spec authoring digestion plan + CI drift gate

Status: implementation plan per the phase-2 design. Phase 1 merged in
[#704](https://github.com/mumei-lang/mumei-demo/pull/704); design doc
`2026-12-06-schema-registry-design.md`.

## Delivered in this batch

1. **CI drift gate**: `integration.yml` runs `build_schema_registry.py --check`
   — any producer script emitting a schema literal not in the registry (or a
   registry edit inconsistent with the scanned literals) fails the lane.
   New schemas are impossible to introduce silently; they must be registered
   in the same commit that introduces them.
2. **First consumer-critical layout spec**:
   `docs/schemas/iteration2-replay-sidecar-v1.md` — canonicalizes the round-6
   conditional witness semantics (required-when-extracted triple-state) as the
   definitive formulation. Registry-bound by path+digest.

## Spec authoring prioritization (91 remaining entries)

Ordered by consumer contract criticality, never by convenience:

### Batch A — iteration-2 measurement chain (highest: consumer verifies these every round)

- iteration2-evaluation-plan/v1, /v2
- iteration2-measurement-report/v1
- iteration2-measurement-manifest/v0
- iteration2-row-evidence/v0
- iteration2-candidate/v1, iteration2-candidate-manifest/v0, iteration2-candidate-admission/v1
- iteration2-generation-evidence/v0, generation-policy/v0, generation-refusals/v0, generation-freeze-handoff/v0
- iteration2-classification/v1, /v2
- iteration2-copy-tier-measurement/v0
- iteration2-round6-corpus-authoring/v0
- iteration2-invalidation-record/v0
- baseline-defect-witnesses/v0, baseline-witness-retention-evaluation/v0

### Batch B — golden path / decision chain

- execution-chain-head/v1, chain-evidence/v4, chain-evidence-check/v7, chain-witness/v1, chain-head-publication/v1
- human-decision-command/v0/v1/v2, human-decision-packet/v0, human-decision-ingestion/v0, human-decision-application/v0
- decision-packet-pack-integration/v0, decision-actor-policy/v0, decision-refinement-rehearsal/v0, external-decision-event/v0

### Batch C — audit/evidence machinery

- evidence-completeness-matrix/v0, evidence-regressions/v1, evidence-trust-report/v1, ci-evidence-pack/v2
- fixed-alarm-regression/v1, fixed-alarm-budget/v2, output-equivalence-coverage/v1, record-checks/v1
- contract-fidelity-gate/v1, port-fidelity-gate/v18, reference-verification/v1

### Batch D — everything else (long tail, lowest consumer coupling)

- guarddrop family, machine-tv family, native-boundary-replay, lean-dual-check,
  llm-contract-mutation-survival, ymd2ord/easter3 golden-path checks, independent-model,
  intent-fidelity/traceability family, replacement-recheck family, defect-directed-mutation-sensitivity

## Authoring rules (verbatim)

- specs document the layout **as-built** — phase 2 is descriptive, never
  normative; layout defects discovered during authoring are recorded in the
  spec's notes, never silently fixed in the same commit
- template: the replay-sidecar spec structure (artifact identity / layout /
  field semantics / binding+versioning / changelog)
- multi-version families (human-decision-command v0/v1/v2) get one spec per
  version with explicit difference sections
- batch completion is measured by registry null-count: 91 → batch sizes as
  above; each batch is its own PR (one concern per PR)

## Honest cost statement

Batch A is ~16 specs and the bulk of consumer value; batches B–D are
inventory completeness. The drift gate already delivers the primary
enforcement value (no silent schema introduction) independent of spec
authoring progress — spec authoring and enforcement are deliberately
decoupled so neither blocks the other.
