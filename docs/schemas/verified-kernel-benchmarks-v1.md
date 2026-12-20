# Verified kernel benchmarks raw result v1

`mumei-demo.verified-kernel-benchmarks/v1` is a closed record for the
[bounded i64 benchmark series](../analysis/2026-12-20-high-performance-verified-benchmarks.md).
The [JSON Schema](../../schemas/verified-kernel-benchmarks-v1.schema.json)
describes its structure. The consumer checker additionally requires exact
ordered workload reproduction and canonical serialization.

- `mode` is `fixture` (Python models; no proof, native run or timing), or
  `live` (Mumei verify and native measurements).
- `source_sha256` binds the exact versioned `kernels.mm` and `driver.c`
  bytes by lowercase SHA-256.
- `rows` is kernel-major (`sum_odds`, then `interval_count`) and ordered by
  increasing scale (16, 256, 4096). Every row contains six exact
  `inputs` triples `[n, start, end]`, six `ideal` outputs and exactly two
  `arms`: `optimized` and `baseline`. Each arm records the six `outputs`
  in input order; the checker independently recomputes the workload and outputs.
- Each arm has `batch_ns` set to null in fixture mode or seven positive
  signed-64-bit-range integer nanosecond observations in sample order in
  live mode. `calls_per_batch` is null in fixture mode or 6144 in live mode.
- `live` is null in fixture mode. In live mode it contains platform/tool
  version labels, raw Mumei binary and executable SHA-256, and the two
  named `unsat` source-verification outcomes. These identify recorded
  producer observations; the consumer does not authenticate the native
  executable or infer proof from metadata.

Acceptance starts with a separately supplied SHA-256 of the raw artifact
bytes. The accepted encoding is UTF-8 JSON with sorted keys, two-space
indentation and a final LF, as emitted by the runner. Duplicate keys,
floating-point/nonfinite values, additional fields and alternate encodings
are rejected.
