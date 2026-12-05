# Canonical layout spec — `mumei-demo.iteration2-round6-corpus-authoring/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

The round-6 corpus extension authoring record emitted by
`scripts/author_iteration2_round6_corpus_extension.py` — the machine-checkable
documentation of how the 30 new run4/run5 surface-variant cases were authored:
syntactic restructuring transforms, canonical conjunct-set equality
verification, byte-distinctness fail-closed verification.

## 2. Layout

`schema_version`, per-case authoring records binding source case, transform
applied, verification results, and outcome provenance.

## 3. Field semantics

- `schema_version` is exactly `mumei-demo.iteration2-round6-corpus-authoring/v0`
- authoring transforms are surface variants only — requires/ensures
  parenthesization and conjunct reordering; semantic mutation is prohibited
  and verified absent by canonical conjunct-set equality
- baseline outcomes are copied verbatim from vendored benchmark bytes —
  authored cases never re-measure baseline outcomes
- byte-distinctness against all pre-existing runs is fail-closed verified
  (the TS04-D01 run4 collision lesson — a transform that reproduces existing
  bytes is an authoring defect, never a deduplication opportunity)

## 4. Binding and versioning notes

Round-scoped authoring artifact: future corpus extensions emit analogous
artifacts under their own round-scoped schema ids or a generalized version —
either way the versioning rules apply.

### Changelog

- 2026-12-06: initial canonical spec
