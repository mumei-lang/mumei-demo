# Lane D opt-in LLM arm with automatic .mm generation raw evidence

[`lane_d_auto_mm_results.json`](lane_d_auto_mm_results.json) is the opt-in
LLM arm with `--llm-generate` on the six-pair
[practical-program corpus](../../../lane_d/README.md) using
`openai/gpt-6-luna` via `https://openrouter.ai/api/v1` at temperature `0.0`
with spec caching disabled. It records input identities, toolchain pins,
1-completion preflight metadata, per-variant audit and `extract-spec`
transcripts, per-variant `llm_usage` counts, direct verifier transcripts, and
separate generation and discrimination metrics.

[`auto_mm/generated/`](auto_mm/generated/) contains the ten emitted `.mm`
files as recorded by the runner. No transplanted files were produced: none
of the four in-profile source variants supplied transplantable contracts.

[`preflight/metadata.json`](preflight/metadata.json) and
[`preflight/response-body.bin`](preflight/response-body.bin) record the
1-completion OpenRouter preflight check executed immediately before the
measurement. No API key or credential value is recorded in any file.

From this directory: `sha256sum -c SHA256SUMS`.
See the [measurement report](../../analysis/2026-12-26-lane-d-auto-mm.md)
for reproduction and interpretation.
