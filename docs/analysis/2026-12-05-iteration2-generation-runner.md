# Iteration-2 candidate generation runner

Date: 2026-12-05. Lane: task 55 — producer-side generation machinery.
Mock providers only in CI: no real LLM call, no real candidates, no real
generation. Real LLM adapters may exist in future but are never executed by
the CLI (`--mock` is mandatory).

## Uniform-blind input discipline

Generation inputs are exactly the policy allowlist: original benchmark defect
metadata, baseline contract text, reference port signatures, defect-agnostic
strengthening principles. The benchmark artifact carries outcome-bearing
fields (`buggy_outcome`, `fixed_outcome`, `vacuity_control_outcome`,
`vacuity_flag`, `classification`-adjacent data); `sanitize_case_metadata` uses
an explicit **allowlist** — the ten schema-known input keys pass, the five
schema-known outcome keys are recognized-and-stripped, and any other key
(including future outcome-bearing keys like `baseline_buggy_outcome_verbatim`
or `post_replacement_buggy_outcome`) fails the case closed. Nested param
objects are constrained to their declared `{name, type}` shape; other nested
free-form objects are rejected. The runner never reads the
iteration-1 measurement report, never reads iteration-2 plans, cohort
assignments, decision tables, or any prior measurement artifact. The frozen
corpus row set pinned in `CORPUS_ROWS` is defect-selection metadata (the 26
iteration-1 corpus rows), never outcome data; exact coverage is enforced
against the freeze plan downstream, never assumed here.

## Untrusted draft pipeline

LLM output is untrusted draft bytes. `adopt_draft` gates every draft through:
secret-material scan (rejected drafts are never written anywhere), JSON parse,
`iteration2-candidate/v1` exact-keys shape validation, recursive secret scan,
float scan. Only passing drafts are normalized (canonical JSON: sorted keys,
UTF-8, no floats) and written. Any rejection makes the whole run incomplete —
partial candidate sets never ship as a manifest.

## Deterministic artifact reference scheme (pinned)

Candidate references follow `artifact://candidates/{id}/run{run}.json` —
compatible with the measurement executor's location-addressed
`artifact://<relative-path>` resolution against the candidate root, and with
consumer bundle artifact references. Byte reuse across rows is never forced;
when identical bytes occur, entries share sha256 but keep distinct cohort_key
entries, recorded honestly in the manifest.

## Candidate type correspondence

`types` keys must exactly equal `params` names, and each type must equal the
param declaration type — substitution and witness-retention evaluation depend
on this exact correspondence. Mismatched, missing, or extra type entries are
rejected at the deterministic gate.

## Prompt/draft digest chain

Every row writes deterministic-path evidence before adoption:
`generation/prompts/{id}/run{run}.txt` (always) and
`generation/drafts/{id}/run{run}.json` (only after the secret scan passes —
secret-bearing drafts are never written anywhere). The evidence package's
`row_artifact_chain` array binds each cohort key to its
prompt/draft/candidate reference+digest tuple, so the relationship between
raw provider output and the normalized candidate bytes is inspectable per row.
Draft and candidate digests may legitimately differ (normalization) or
coincide (already-canonical drafts).

## Emitted artifacts

- candidate artifacts `candidates/<id>/run<run>.json` (26 rows)
- candidate manifest `candidates/manifest.json` — schema
  `mumei-demo.iteration2-candidate-manifest/v0`, validated before shipping
- policy document `policy.json` — schema
  `mumei-demo.iteration2-generation-policy/v0`, self-validated
- evidence package `evidence.json` — schema
  `mumei-demo.iteration2-generation-evidence/v0`; workspace manifest covers
  every written file with repo-relative paths, sha256 and byte_count; the
  policy digest pin binds the raw policy bytes (CLI cross-check passes);
  `timestamped_commitment` stays null (optional future strengthening per the
  external-dependency decision)

## Boundaries

- Candidates are untested draft contracts. Generation says nothing about
  candidate quality, contract adequacy, or measurement outcomes.
- Workspace manifest completeness, access log completeness, and declared
  timestamps remain producer declarations — never machine-verified.
- The synthetic end-to-end test proves layout compatibility with the
  executor's artifact resolution only; it is not measurement evidence.
- Secret scanning is phrasing-limited; it is a floor, never a proof of
  secret-free output.

## Real generation adapter lane (prompt template + OpenRouter adapter)

### Versioned prompt template artifact

`scripts/iteration2_prompt_template_v1.txt` is the real, versioned prompt
template — replacing the former descriptive-text digest pin. The policy pin
`llm_identity.prompt_template_sha256` is the sha256 of the template FILE
bytes: any template edit (even whitespace) changes the pin, so a stale policy
never matches a mutated template. The template instructs contract-fields-only
output (`atom/params/types/struct_defs/requires/ensures`), explicitly
prohibits metadata keys (`schema_version`/`policy_id`/`provenance`), and
mandates the exact string `FAIL` when a well-formed contract cannot be
produced. Only sanitized case metadata and defect-agnostic strengthening
principles are interpolated — outcome data never enters the prompt surface.
Mock providers parse the identical rendered template format
(`CASE_METADATA_JSON_BEGIN/END` markers), so mock and real adapters exercise
the same prompt surface.

### OpenRouter-compatible adapter

`OpenRouterProvider` is explicit opt-in only (`--openrouter-model`), never
executed by tests/CI against a live endpoint — unit tests inject a mock
transport. Boundary rules:

- API key from environment exclusively (`LLM_API_KEY`, fallback
  `OPENROUTER_API_KEY`); never accepted as a CLI argument, never written to
  logs/evidence/errors/artifacts — error messages carry HTTP status codes and
  exception category names only, never request/response bodies
- non-200 status, malformed response, empty content, transport failure: all
  fail closed via `ProviderError`; the runner records a per-row rejection and
  the generation run goes `incomplete` — partial candidate sets never ship
- only the response content bytes leave the adapter; headers/usage/metadata
  are discarded at the boundary
- adapter `provenance_class` is `producer_declared` (pipeline-passed trust
  class), identical to mock — `synthetic` remains reserved for hand-authored
  fixtures

The LLM output boundary is unchanged: draft bytes are untrusted, only
contract fields are adopted, metadata is mechanically rendered by the runner.
