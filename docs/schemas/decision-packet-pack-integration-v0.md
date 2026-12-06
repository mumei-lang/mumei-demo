# Canonical layout spec — `mumei-demo.decision-packet-pack-integration/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Integration report of decision packet edges into lane evidence packs,
produced by `scripts/integrate_decision_packet_edges.py` — the merge result
with status `pass`/`fail` and verbatim problems.

## 2. Layout

Exact keys: `schema`, `status`, `problems`, `boundary`.

- `status` — exactly `pass` when zero problems, `fail` otherwise
- `boundary` — verbatim honest boundary: decision packet edges are
  review-preparation evidence only — never approval, adequacy, correctness,
  resolution, or requirement-status evidence; requirement rows and business
  approval not_established are unchanged; no human decision is fabricated or
  implied

## 3. Field semantics

Classification surfaces are checked as they exist on disk, never against a
regenerated ideal — checking against regeneration would be vacuous. A stale
pack is a problem reported, never silently regenerated away.

### Changelog

- 2026-12-06: initial canonical spec
