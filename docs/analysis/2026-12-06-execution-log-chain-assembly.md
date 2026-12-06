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
2. **Round 7 lanes: metadata linkage closes, but artifact bytes are absent from git.** Lane directories contain digest manifests only — generation prompts, drafts, and candidate bytes were never vendored (round7 measured copy-tier/semantic-copy lanes). Byte-level reverification is impossible for these artifacts; this portion remains honestly `not_established` until/unless original bytes are recoverable — and they are not recoverable through any verified channel known at assembly time.
3. **Unrecoverable-by-design fields**: LLM request/response ids were never captured in any round; per-event timestamps exist only as producer-declared completion timestamps. These are structural properties of the original capture, disclosed as null markers in the assembly output.

## Honest limitations

- assembly is post-hoc normalization, not original capture; it creates no new linkage information, only machine-checkable form
- round7 byte absence is disclosed, not repaired
- closure at candidate-manifest granularity means per-row measurement linkage relies on manifest-level access records — see per-event references in the machine-readable artifact
- chain-of-custody linkage says nothing about correctness or measurement truth
