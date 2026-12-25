# Lane D raw evidence

[`lane_d_results.json`](lane_d_results.json) is the no-LLM run of the
six-pair [practical-program corpus](../../../lane_d/README.md). It records
input identities, toolchain, per-variant audit and extraction transcripts,
direct verifier transcripts and module text, and the separate metric
summaries. Its `toolchain.started_at_utc` is the measurement timestamp
(2026-12-25 UTC); the directory is the evidence package label.

From this directory: `sha256sum -c SHA256SUMS`.
See the [measurement report](../../analysis/2026-12-26-lane-d-practical-field.md)
for reproduction and interpretation.
