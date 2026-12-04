# Iteration-2 generation policy / evidence package format

Date: 2026-12-05. Lane: task 52 — producer-side machinery only. No real
generation, no real candidates, no LLM execution. Implements the adopted
task-50 design with one approved deviation: sigsum/TSA timestamped commitment
is an **optional** future strengthening (user-decided external-dependency
block), never required; v0 keeps workspace manifest / access log / declared
timestamps as honestly-labelled producer declarations.

## Schemas

### `mumei-demo.iteration2-generation-policy/v0`

Machine-readable generation policy document, pinned into the freeze plan via
`candidate_generation.policy_document {reference, sha256}` (#593). Exact keys:

- `inputs_allowlist` — verbatim required entries: original benchmark defect
  metadata, baseline contract text, reference port signatures, defect-agnostic
  strengthening principles. Cohort assignments are structurally prohibited as
  inputs.
- `forbidden_inputs` — verbatim required entries: iteration-1 outcome fields
  for any row, iteration-2 evaluation plan or cohort assignments, decision
  table contents or classification feedback, any prior measurement artifacts.
- `uniform_blind_declaration` — pinned verbatim: no iteration-1 outcome
  knowledge is used for any row, including visible/training rows. Uniform-blind
  is strictly stronger than the binary-visibility floor; visibility
  partitioning is trivially satisfied.
- `cohort_independence_declaration` — pinned verbatim: candidates are generated
  per defect-row without consulting cohort assignment.
- `llm_identity` — provider/model/prompt_template_sha256/decode_parameters
  (canonicalization-safe scalars only; no floats anywhere in the document).
- `output_artifact_rule` — pins artifact_format
  `mumei-demo.iteration2-candidate/v1`, sha256, per-row artifacts true.
- `candidate_artifact_format` — exactly `mumei-demo.iteration2-candidate/v1`.
- `llm_output_boundary` — pinned verbatim untrusted-draft-bytes boundary.

Secret-looking keys/values fail closed: a generation policy never needs
credentials in evidence form.

### `mumei-demo.iteration2-generation-evidence/v0`

Evidence package emitted by the generation session. Exact keys:

- `policy_document {reference, sha256}` — digest-pinned policy binding.
- `workspace_manifest` — array of `{path, sha256, byte_count}`; repo-relative
  paths only, absolute paths and `..` traversal rejected, duplicates rejected.
- `access_log` — array of `{artifact_reference, artifact_sha256,
  declared_purpose}`; references/purposes indicating iteration-2 outcome or
  cohort-assignment access fail closed.
- `completion_declaration` — declared_timestamp (never machine-verified),
  candidate_manifest_digest, actor_identity.
- `row_artifact_chain` — per-row array binding each cohort key to its
  prompt/draft/candidate reference+sha256 tuple (added in the task-55 review
  round; the digest chain between raw provider output and normalized candidate
  bytes is inspectable per row).
- `trust_boundary` — pinned verbatim producer-declaration boundary.
- `timestamped_commitment` — null or `{kind, reference, note}`; kinds
  sigsum/tsa/other. Presence is NEVER a verified-authenticity claim in this
  lane — consumer re-verification is a separate concern, and notes claiming
  verified authenticity are rejected.

## Relationship to candidate artifact format and manifest v0

The candidate manifest schema `mumei-demo.iteration2-candidate-manifest/v0` is
unchanged: it binds entries by reference/sha256/byte_count and never inspects
artifact content. The per-candidate artifact shape
`mumei-demo.iteration2-candidate/v1`
(`proofs/replacement_recheck/iteration2_candidate.schema.json`) is pinned
**through the policy document**, not through the manifest schema — the policy's
`output_artifact_rule.artifact_format` and `candidate_artifact_format` fields
fix the format, keeping the manifest schema stable while making the format
machine-checkable from frozen evidence.

## Digest chain semantics

`evidence.policy_document.sha256` pins the **raw bytes of the policy file**
(sha256 of the exact bytes, never canonical re-serialization — consistent with
the candidate-manifest raw-bytes semantics of #593). When the CLI receives both
`--policy` and `--evidence` it always cross-checks the pin against the policy
file bytes; mismatch fails closed, including whitespace-only differences.

## Detection limits (honest boundary)

Two evasion gaps are structurally undetectable and must never be presented as
closed:

1. **Allowlist/forbidden contradiction detection is phrasing-limited.** The
   contradiction guard rejects clear verbatim and near-verbatim phrasings of
   forbidden concepts (iteration-1 outcomes, measurement artifacts, decision
   table, classification feedback, iteration-2 evaluation plan/cohort
   assignments) in the inputs allowlist. Paraphrase evasion ("past benchmark
   results", "how rows were split") is undetectable — the guard is a floor,
   never a proof of consistent declaration.
2. **Access-log forbidden-access detection is naming-limited.** Iteration-2
   outcome or cohort-assignment access is detected by reference/purpose text
   only; a neutrally-named artifact reference evades detection entirely, and
   access log omissions are undetectable in principle. Completeness remains a
   producer declaration pinned in the trust boundary.

## Outcome-blindness position

The digest chain ordering (generation → manifest → freeze → measurement)
structurally excludes iteration-2 outcomes from generation inputs. The residual
contamination channel — informal pre-measurement tuning loops — is not
machine-eliminable: workspace manifest completeness, access log completeness,
and declared timestamps remain producer declarations, pinned verbatim in the
trust boundary. Timestamped commitments (sigsum/TSA) may strengthen this in
future but are optional in v0 per the external-dependency decision.
