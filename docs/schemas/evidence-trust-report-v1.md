# Canonical layout spec — `mumei-demo.evidence-trust-report/v1`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Evidence trust report classifying verifier link/replay edges by trust class,
written by `scripts/build_trust_report.py`.

## 2. Layout

Exact top-level keys: `schema_version`, `ok`, `taxonomy_problems`, `edges`,
`edges_not_established`, `by_class`, `producer_declared_accepted`,
`established_but_not_independent`.

- `schema_version` — exactly `mumei-demo.evidence-trust-report/v1`
- `ok` — verbatim verifier overall flag, never recomputed
- `taxonomy_problems` — drift failures: verifier links missing from the
  taxonomy or taxonomy entries the verifier did not run. Drift refuses
  classification rather than silently dropping or inventing edges.
  `witness_external` absence offline is not drift (online-only edge)
- `edges` — each with `name`, `edge_class`, `established`, `independent`,
  `detail`; replay edges are named `replay:<name>`
- `edges_not_established` — classified gaps from `links_not_established`
- `by_class` — per-edge-class counts `established`/`failed`/`not_established`
- `producer_declared_accepted` — whether producer-declared edges were
  accepted (explicit opt-in flag, never default)
- `established_but_not_independent` — names of established edges whose class
  is producer-declared or assumed-correspondence: trust reliance is surfaced,
  never hidden inside the aggregate

## 3. Binding and versioning notes

The report never upgrades an edge class: an edge established only via
producer declaration stays visibly non-independent in
`established_but_not_independent` regardless of acceptance flags.

## 4. Changelog

- v1 (2026-12-06): initial binding — schema registry batch C.
