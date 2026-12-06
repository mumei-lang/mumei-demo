# Execution-log chain assembly — validation results (rounds 4-7)

Date: 2026-12-06. Scope: chain-of-custody linkage evidence only; not correctness, measurement truth, approval, or semantic-equivalence evidence.

## What this is

Consumer-pilot decomposition (`2026-12-06-links-not-established-decomposition.md`) classifies the generation-to-measurement execution-log chain as "evidence missing, correctable" and instructs: publish raw execution-log bytes with explicit event ids, artifact paths, digests, timestamps, run identity — never backfill by rewriting historical outputs.

`scripts/assemble_execution_log_chain.py` performs **post-hoc additive assembly**: it normalizes linkage that already exists across `generation_evidence.json`, `measurement_manifest.json`, and `freeze_handoff.json` into a single machine-checkable chain artifact. Fields never captured at origin (LLM request/response ids, per-event timestamps) are emitted as explicit null/absent markers — they remain honestly `not_established` and cannot be backfilled.

## Validation results

| round/lane | events | byte mismatches | bytes absent | generation→measurement closure |
|---|---:|---:|---:|---|
| round4 | 176 | 0 | 0 | 28/28 candidate digests referenced |
| round5 | 161 | 0 | 0 | 27/27 |
| round6 | 161 | 0 | 0 | 31/31 |
| round7 naturalistic | 306 | 0 | 423 | 58/58 (metadata level) |
| round7 protection | 151 | 0 | 206 | 29/29 (metadata level) |

## Findings

1. **Rounds 4-6: the chain linkage already exists in the raw artifacts** — prompt→draft→candidate digest chains and measurement access logs cross-reference completely, and every referenced byte is present in git with matching digest (0 mismatches, 0 absences). What was missing was the normalized machine-checkable form; the closure is correctable exactly as the consumer decomposition predicted.
2. **Round 7 lanes: metadata linkage closes, but artifact bytes are absent from git.** ~~Lane directories contain digest manifests only — generation prompts, drafts, and candidate bytes were never vendored (round7 measured copy-tier/semantic-copy lanes). Byte-level reverification is impossible for these artifacts; this portion remains honestly `not_established` until/unless original bytes are recoverable — and they are not recoverable through any verified channel known at assembly time.~~ **SUPERSEDED — the bytes were recoverable through a verified channel and have been imported; see correction log entry 1 below.**
3. **Unrecoverable-by-design fields**: LLM request/response ids were never captured in any round; per-event timestamps exist only as producer-declared completion timestamps. These are structural properties of the original capture, disclosed as null markers in the assembly output.

## Honest limitations

- assembly is post-hoc normalization, not original capture; it creates no new linkage information, only machine-checkable form
- round7 byte absence is disclosed, not repaired
- closure at candidate-manifest granularity means per-row measurement linkage relies on manifest-level access records — see per-event references in the machine-readable artifact
- chain-of-custody linkage says nothing about correctness or measurement truth

## Correction log

### Entry 1 — 2026-12-06: round7 artifact bytes recovered and byte-level closure completed (consumer-pilot#320)

The original analysis claimed round7 prompt/draft/candidate bytes were never vendored and "not recoverable through any verified channel". **This was wrong.** The bytes existed all along in the consumer-pilot pinned bundle (`mumei-lang/mumei-audit-consumer-pilot`, `evidence/iteration2-real-bundles/round7/`), byte-verified independently by the consumer (423/423 naturalistic, 206/206 protection file-reference digest matches). The producer-side round directories simply never received the vendored copy — a distribution gap, not a capture gap.

Corrected state after import (committing PR):

- all byte-bearing directories (`generation/`, `candidates/`, `inputs/`, `iteration2/`) imported into `evidence/iteration2/round7/{naturalistic,protection}/` — 625 files
- producer-side digest verification of the imported bytes: every file-bearing reference in lane artifacts verifies with **zero missing, zero mismatch** (454 file references naturalistic / 268 protection — a superset count of the consumer's 423/206 because additional reference types are included)
- execution-log chain byte reverification re-run: `byte_reverification_absent` dropped from 423→**1** (naturalistic) and 206→**1** (protection); the single residual per lane is the `round7-freeze-input-sha256:<digest>` **synthetic commitment marker**, not a missing artifact file; mismatches remain 0
- replay closure: consumer exact-executor-replay already verified 60/60 naturalistic and 29/29 protection rows from byte-identical artifacts (consumer-pilot `consumer_verification/exact-executor-replay-result.json`, outcome=verified); the imported producer-side git bytes are digest-identical, so independent re-execution from mumei-demo git bytes is possible through the same verified path
- **permanent residual**: `llm_request_id` was never captured at generation time and remains an unrecoverable null-marker gap — this portion of the original analysis stands unchanged

Root cause of the error: the assembly-time channel survey covered producer-side distribution only and did not inventory the consumer-pilot pinned bundle as a verified byte channel. Verification artifacts: `evidence/iteration2/round7/byte_import_verification.json` and `evidence/iteration2/round7/chain_assembly/{naturalistic,protection}.chain.json`.

