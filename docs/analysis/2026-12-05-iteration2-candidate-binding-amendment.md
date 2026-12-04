# Iteration-2 candidate binding + executor identity schema amendment

Date: 2026-12-05. Lane: v2 schema amendment (task 44). In-place amendment of the
merged v2 schema family — justified because no real freeze exists yet. No real
candidates, no real iteration-2 outcomes, no freeze execution.

## Amendments

1. **Canonical candidate manifest** `mumei-demo.iteration2-candidate-manifest/v0`:
   entries `{cohort_key, artifact_reference, sha256, byte_count}` with exact
   cohort-key coverage. Identical bytes may be reused across runs;
   duplicate/missing/extra keys are rejected.
2. **Report row `candidate_artifact`** `{reference, sha256}` — machine-readable
   binding of what was measured; `validate_report_rows_against_manifest`
   enforces exact match with the manifest entry per cohort key.
3. **Generation policy document pin** `{reference, sha256}` — required for
   producer_declared/real, null for synthetic dry-run; a bare policy_id string
   is insufficient.
4. **`measurement_executor` conditional shape**: `synthetic_no_measurement`
   (exact singleton shape, never disguises a real executor) or `pinned_binary`
   (source_commit/binary_sha256/version mandatory).
5. **`post_outcome_invalidation.rules`** — verbatim rules array (no duplicates,
   four required triggers pinned) replacing the single rule string, so
   invalidation records can reference exact rules.
6. **Generator**: validates canonical manifest documents (schema, exact cohort
   coverage, canonical digest consistency, byte_count sum consistency) and
   accepts `--executor-identity`; default remains synthetic_no_measurement —
   generator output is never a freeze execution.

## Review-blocking refinements (independent re-review)

1. Executor identity is mandatory and coherence-bound: synthetic provenance requires
   synthetic_no_measurement plus null policy_document; producer_declared requires
   pinned_binary plus a pinned policy document. source_commit is exact 40-char hex.
2. `post_outcome_invalidation` is exact-keys `{rules}` — no extra keys.
3. A candidate manifest pin without the canonical manifest document is prohibited;
   only synthetic dry-run may omit it. The generator fails closed.
4. `candidate_bytes.manifest_digest`/`byte_count` pin the raw manifest artifact bytes
   (matching the consumer re-check lane); canonical re-serialization is schema
   validation only, never the digest basis. Entry sha256/byte_count pin individual
   candidate artifacts.
5. The independent validator CLI cross-checks exact coverage between the union of
   plan cohort keys and the manifest (`validate_plan_manifest_coverage`).

## Boundaries

Digest pinning binds bytes, never truth of content. Candidate honesty and the
executor's actual behavior remain producer-declared until an independent
consumer re-check lane recomputes digests and verdicts from real bytes.
