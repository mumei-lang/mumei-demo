# Canonical layout spec — `mumei-demo.iteration2-generation-evidence/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

The generation lane's completion evidence — the machine-checkable declaration
that generation is complete for a round, with the workspace manifest, artifact
chain digests, and the trust boundary statement. Absence means generation is
incomplete and no candidates are evidence.

## 2. Layout

Top-level keys: `schema_version`, `completion_declaration`,
`workspace_manifest`, `row_artifact_chain`, `policy_document`,
`timestamped_commitment`, `access_log`, `trust_boundary`.

## 3. Field semantics

- `schema_version` is exactly `mumei-demo.iteration2-generation-evidence/v0`
- `completion_declaration` is verbatim contract text — consumers validate
  presence, never paraphrase
- `row_artifact_chain` binds the per-row artifact digests; the chain is the
  integrity surface for detecting post-generation artifact substitution
- `policy_document` embeds or references the policy bytes the generation ran
  under — the blind-boundary verification anchor

## 4. Binding and versioning notes

v0 is the first and only version.

### Changelog

- 2026-12-06: initial canonical spec, documenting the round-6 as-built layout
