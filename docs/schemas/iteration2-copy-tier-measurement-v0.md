# Canonical layout spec — `mumei-demo.iteration2-copy-tier-measurement/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Machine-computed copy-tier measurement over adopted candidates — M4
(baseline-copy tiers) and M5 (exemplar-copy-shaped) quantitative copy
measurement, emitted by `scripts/measure_iteration2_copy_tiers.py`. Distinct
from the semantic-copy measurement (`iteration2-semantic-copy-measurement/v0`,
canonical spec at `docs/iteration2/semantic_copy_canonical_spec.md`); the two
measurements are both required and never merged.

## 2. Layout

`schema_version`, tier `counts`, per-row tier assignments. Tiers:
`baseline-copy-byte-identical`, `baseline-copy-normalized`,
`exemplar-copy-shaped`, `other` — first match wins.

## 3. Field semantics

- byte-identical means exact byte equality with the comparison target's
  ensures; normalized means equality after whitespace removal (removal, never
  folding — per the semantic-copy canonical spec)
- round-6 epistemic boundary: under R3 copy-prohibition guidance the tiers
  measure instruction compliance, not naturalistic copy tendency — comparisons
  across the R3 boundary must carry the epistemic cost verbatim
- counts are measurement facts; the analysis-level interpretation (trend
  claims) lives in round reports, never in this artifact

## 4. Binding and versioning notes

v0 is the first and only version.

### Changelog

- 2026-12-06: initial canonical spec
