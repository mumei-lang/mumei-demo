# Canonical layout spec — `mumei-demo.baseline-defect-witnesses/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

The baseline defect witness index — the binding from defect ids to their
baseline witness replay artifacts (input bytes, digests, provenance
classification). Baseline witness retention evaluation depends on this index;
the round-5 invocation incident demonstrated it must be machine-verifiable.

## 2. Layout

`schema_version`, `witnesses` entries carrying `defect_id`, `replay_path`,
`sha256`, and provenance classification.

## 3. Field semantics

- provenance classification is closed-set: `mumei_counterexample_on_buggy` /
  `hand_picked` — anything outside the pinned classes fails consumer
  validation closed
- `replay_path` is repo-relative; the witness-root must be the repository root
  (the round-5 path-doubling incident lesson — paths are interpreted relative
  to the repo root, never to the proofs subtree)
- witness input bytes are immutable within a corpus version — retention
  comparisons across rounds depend on byte stability

## 4. Binding and versioning notes

v0 is the first and only version.

### Changelog

- 2026-12-06: initial canonical spec
