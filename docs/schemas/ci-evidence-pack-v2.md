# Canonical layout spec — `mumei-demo.ci-evidence-pack/v2`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

CI evidence pack manifest, written by `scripts/build_ci_evidence_pack.py` and
independently verified by `scripts/verify_ci_evidence_pack.py`.

## 2. Layout

Top-level keys include exactly: `schema`, `mode`, `inputs`, `artifacts`,
`artifact_paths`, `artifact_roles`, `evidence_boundary_by_role`,
`evidence_roles`, `evidence_boundary` (and further pack metadata keys as
constructed — consumers validate the boundary-sensitive subset exactly).

- `schema` — exactly `mumei-demo.ci-evidence-pack/v2`
- `mode` — exactly `{audit: deterministic_no_llm, fixture: reference_source,
  llm_credentials: explicitly_empty_for_audit_child}` — the no-LLM
  determinism declaration
- `inputs` — digested input rows (`source`, `reference_contract`,
  `workflow_template`, `audit_baseline_input`), each `path` + `sha256`
- `artifacts` — sha256-digested artifact rows; `artifact_paths` the ordered
  path list; `artifact_roles` the role assignment;
  `evidence_boundary_by_role` the verbatim per-role honesty boundaries;
  `evidence_roles` presence/absence status per role
- `evidence_boundary` — list of verbatim boundary lines that must include
  "not host-code semantic equivalence proof" and "No artifact in this pack
  establishes Python/.mm semantic equivalence."

## 3. Binding and versioning notes

Artifact bytes are hashed, never reinterpreted; the pack declares what it
does not establish in `evidence_boundary` and the consumer enforces those
exclusions verbatim. Migration support conditional paths are role-aware
(`migration_supported`), never silently absent.

## 4. Changelog

- v2 (2026-12-06): initial binding — schema registry batch C.
