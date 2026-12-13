# `mumei-demo.prompt-round3-analysis/v0`

Schema for the analysis produced by `scripts/report_prompt_round3.py` from a
`mumei-demo.prompt-round3-run/v0` evidence directory. The analysis is a
generation-quality measurement report only. It never establishes correctness,
semantic equivalence, extraction fidelity, adequacy, approval, productivity, or
outcome quality.

## Output layout

The output directory is write-once analysis storage. It contains:

- `analysis.json` — the machine-readable object described here
- `YYYY-MM-DD-prompt-round3-results.md` — the human-readable pre-registered results report dated from the measurement completion timestamp
- `measurement/...` — byte-for-byte copies of every pinned input artifact,
  preflight file, process log, and the measurement manifest, preserving
  measurement-relative paths
- `mutation/roundNN-armA.json` and the same for `armB` — offline
  antecedent-vacuity mutation reports, present for measured rounds when mutation
  analysis is enabled
- `mutation/roundNN-arm*.json.stderr.bin` — non-empty mutation process stderr
  bytes when produced

`analysis.json` and the Markdown report are generated from artifact bytes whose
sha256 and byte length have first been checked against the measurement manifest.
The copies are digest-checked after writing. Manifest convenience metrics are not
trusted as inputs to the recomputation.

## Required analysis fields

- `schema` — exactly `mumei-demo.prompt-round3-analysis/v0`
- `generated_at` — UTC ISO-8601 generation time
- `measurement_completed_at`, `measurement_completed_date` — completion timestamp
  copied from the manifest and its ISO date used in the report filename
- `status` — `complete` when all ten paired rounds are measured and mutation analysis is performed, `incomplete_measurement` when paired rounds are missing, or `mutation_skipped_explicitly_incomplete` when the measurement is complete but the development-only skip flag was used
- `model` — `openai/gpt-6-luna`
- `endpoint_host` — endpoint hostname only
- `temperature` — `0`
- `strict_generation_temperature` — `true` when declared in the manifest and
  every measured case row has validated numeric `usage.request_temperature: 0`;
  absent in historical analysis without strict generation evidence
- `configuration` — copied measurement source configuration, including commit,
  corpus digest, case count, and case ids
- `verifier` — copied verifier identity and digest evidence
- `expected_prompt_hashes` — arm A round-2 control hash and arm B round-3
  intervention hash
- `input_pins` — sha256 and exact byte length of the measurement manifest,
  preflight metadata and raw response bytes, every preserved round artifact including failed attempts, and every non-empty process-log artifact
- `mutation_report` — `performed` or `skipped_explicitly_incomplete`
- `mutation_verifier` — verifier binary path/digest and resolved Z3 path/digest/version used for offline mutation analysis, or `null` when skipped
- `mutation_pins` — sha256 and exact byte length of generated mutation reports
  and any non-empty stderr bytes
- `rounds` — measured paired rounds with per-arm artifact pins, recomputed raw
  false-acceptance/both_right counts, positive guarded-ensures case incidence,
  and antecedent-vacuity survived/killed/invalid totals when mutation analysis
  is performed
- `measurement_round_statuses` — per-round measured/not-measured status and attempt count from the measurement manifest
- `primary` — per-round series, means, paired arm A minus arm B differences,
  bootstrap interval, and guardrail regression
- `reading_rule` — the fixed reading-rule code and booleans for exit target,
  guardrail, reduction support, and increase where applicable
- `boundaries` — explicit non-claims for generation quality, mechanistic
  mutation evidence, and syntactic incidence

## Statistical definition

The paired difference for each measured round is arm A raw false acceptance
minus arm B raw false acceptance. The bootstrap percentile interval uses 10,000
resamples with `random.Random(0)`. Each resample has the same size as the
measured paired-round population and is drawn with replacement by repeated
`choice` calls. The interval endpoints are linear-interpolated 2.5% and 97.5%
percentiles of the sorted resample means. This implementation reproduces the
round-2 pinned interval `[-0.4, 2.0]` for differences `[-1, 1, 3, 1, 0]`.

The guardrail regression is mean arm A `both_right` minus mean arm B
`both_right`; positive values are regressions. The exit target is arm B mean raw
false-acceptance count at most 1.0 out of the 71 cases per round (written
`1.0/71` in the pre-registration). Inferential reading rules are
`not_established_incomplete_measurement` unless all ten pre-registered paired
rounds are measured.

## Mutation-evidence boundary

Offline mutation reports are run only when the current tracked checkout exactly
matches the measurement commit and is clean. The mutation verifier binary sha256
must exactly match the measurement verifier pin; when the measurement resolved a
Z3 library digest, the currently resolved library sha256 must exactly match it as
well. This binds the corpus, mutation implementation, verifier bytes, and solver
bytes used for mechanistic analysis to the measured configuration. The reports
are mechanistic evidence only. `invalid` or timed-out mutants are not
kills and cannot rescue, upgrade, downgrade, or replace the primary outcome.

`--skip-mutation` exists for development and partial validation only. An output
produced with it explicitly records `skipped_explicitly_incomplete` and is not a
complete final round-3 measurement report.

## Confidentiality boundary

Provider key values must never appear in analysis output, generated Markdown,
mutation reports, logs, schema documentation, or test fixtures. Provider
response ids are evidence references, not credentials. The analyzer reads only
already-captured artifacts and never performs provider network access.
