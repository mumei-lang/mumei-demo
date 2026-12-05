# Canonical layout spec — `mumei-demo.iteration2-generation-policy/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

The generation policy document binding one round's LLM generation to its
admissible inputs, output rules, and trust boundaries — pinned by digest
(`policy_id`) and referenced verbatim in pre-registrations. The policy digest
`56174328…` has been constant across rounds 1–6, making cross-round guidance
revisions explicit textual diffs within a stable contract frame.

## 2. Layout

Top-level keys: `policy_id`, `schema_version`, `inputs_allowlist`,
`forbidden_inputs`, `output_artifact_rule`, `candidate_artifact_format`,
`llm_identity`, `llm_output_boundary`, `cohort_independence_declaration`.

## 3. Field semantics

- `schema_version` is exactly `mumei-demo.iteration2-generation-policy/v0`
- `policy_id` is the sha256 of the policy bytes — candidates bind it verbatim;
  a candidate whose policy binding diverges from the round's pin is inadmissible
- `inputs_allowlist`/`forbidden_inputs` define the blind boundary: what the
  generation role may and may never see (measurement outcomes are forbidden
  inputs — mid-round guidance change prohibition enforcement surface)
- `llm_output_boundary` states the trust position of model output verbatim:
  untrusted data, never executed

## 4. Binding and versioning notes

v0 is the first and only version. Textual guidance revisions within the
contract frame (R1/R2/R3) do not bump the schema version — they are policy
content, and the layout is unchanged.

### Changelog

- 2026-12-06: initial canonical spec, documenting the rounds-1–6 as-built layout
- 2026-12-06: compatible addition — `guidance_variant` optional key recording
  the round-7 lane identity (`protection` carries the R3 copy prohibition
  verbatim, `naturalistic` omits it; closed-set, absent in pre-round-7
  policies). Compatible per the versioning rules: optional additive field,
  no existing field semantics altered
