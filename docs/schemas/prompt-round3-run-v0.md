# `mumei-demo.prompt-round3-run/v0`

Schema for the manifest produced by `scripts/run_prompt_round3.py`. The manifest
is execution evidence for the pre-registered prompt-round-3 contract benchmark.
It is not a correctness, adequacy, semantic-equivalence, approval, productivity,
or outcome-quality claim.

## Output layout

The output directory is write-once evidence storage. It contains:

- `manifest.json` — mutable run control plane, rewritten only to append run
  progress or final completion state
- `preflight/metadata.json` and, when permitted,
  `preflight/response-body.bin` — pre-measurement provider probe evidence under
  `mumei-demo.openrouter-preflight/v0`
- `rounds/roundNN/attemptM/armA/artifact.json` and the same for `armB` —
  byte-for-byte copies of the generated contract benchmark result artifact
- `rounds/roundNN/attemptM/arm*/stdout.bin` and `stderr.bin` — process output
  bytes when non-empty

Failed attempt evidence remains in its attempt directory. A retried round uses
a new attempt directory; partial failed-round bytes are never mixed into the
retried artifact.

## Required manifest fields

- `schema` — exactly `mumei-demo.prompt-round3-run/v0`
- `started_at`, `completed_at` — UTC ISO-8601 timestamps; completion is `null`
  while running
- `status` — `running`, `not_started`, or `completed`
- `not_started_reason` — short non-secret reason when measurement did not start,
  otherwise `null`
- `model` — `openai/gpt-6-luna`
- `endpoint_host` — endpoint hostname only
- `temperature` — `0`
- `strict_generation_temperature` — `true` for runs with the strict generation
  client; absent in historical round-3 evidence
- `llm_api_key_set`, `openai_api_key_set` — boolean presence only, never key
  values
- `configuration` — mumei-demo commit, tracked dirty bit, fixed case count,
  corpus digest, and case ids
- `verifier` — verifier version/commit/dirty bit where available, binary path
  and sha256, and best-effort Z3 library path/sha256/version fields
- `expected_prompt_hashes` — arm A round-2 control hash and arm B round-3
  intervention hash
- `preflight` — exit code, metadata digest/length, optional response body
  digest/length, and boolean provider-probe success
- `rounds` — ten round entries in a started measurement, each with status
  `measured` or `not_measured`. Each attempt preserves return code, error type,
  artifact digest/length/path, process-log digest/length/path values,
  validation problems, per-arm operational-failure bits, and whether the whole
  round was an operational failure
- `metrics` — raw per-round defect-acceptance and both_right counts computed
  from vendored artifact bytes; these are convenience copies, not replacements
  for consumer recomputation

## Operational boundary

The measurement does not start when the tracked source checkout is dirty, the
corpus count differs from the pre-registration, the verifier binary is missing,
not executable, or lacks a Mumei version identity, provider preflight does not
return HTTP 200, or that preflight cannot honor pinned temperature 0. At most
two attempts are recorded for a round: the initial attempt and the one
permitted whole-round retry. Malformed model content, weak
contracts, refutations, timeouts, and unfavorable complete rows are measurement
outcomes.
Missing/unparseable/nonconformant artifacts, nonzero runner exits, missing
generation usage evidence, verifier startup failures, or missing case result
objects are operational failures.

For strict runs, the client sends numeric temperature `0` on every generation
attempt, including retries, and reports an operational error if the provider
rejects the parameter rather than resending without it. A measured case must
carry numeric `usage.request_temperature: 0` in the arm artifact. This is
client-side request evidence, not a provider wire capture.
Strict generation does not follow redirects that could discard the request
body or change the pinned endpoint.

## Confidentiality boundary

Provider key values must never appear in the manifest, artifact copies, logs,
schema documentation, or test fixtures. The manifest records only whether each
supported key environment variable was set. Provider response ids are evidence
references, not credentials.
