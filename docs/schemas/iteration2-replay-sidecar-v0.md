# Canonical layout spec — `mumei-demo.iteration2-replay-sidecar/v0`

Status: canonical — historical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Round-3 replay sidecar manifest schema, superseded by
`mumei-demo.iteration2-replay-sidecar/v1` (q.v. — the canonical v1 spec
documents the current layout). v0 appears only in frozen round-3 evidence
(`evidence/iteration2/round3/replay_sidecar_manifest.json`); no round-4+
machinery emits it.

## 2. Binding and versioning notes

Supersession-not-rewrite: the frozen round-3 artifact keeps its original
schema literal permanently; consumers interpreting round-3 evidence read v0,
everything round-4+ reads v1. Artifact-resident literal — registered
declaratively (ARTIFACT_RESIDENT_SCHEMAS) since the script scan sees only
the current producer's v1 emission.

## 3. Changelog

- v0 (2026-12-06): initial binding — crosscheck gap resolution (consumer-pilot
  #263 honest inventory items), historical status recorded.
