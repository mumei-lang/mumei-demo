# Lane C schema v2 live LLM request-ID provenance validation

Date: 2026-12-11. Scope: one-specimen operational provenance validation under the
merged schema-v2 pre-registration
`2026-12-11-lane-c-schema-v2-provenance-validation-preregistration.md`. This is
not a Lane C detection or extraction remeasurement.

## Result

The validation completed in one attempt. The primary JSON provenance sidecar was
exact-schema valid, digest-bound from `coverage.json`, and consistent with the
positive usage lower bound. Final OpenAI-compatible **response IDs were captured
for all observed successful audit calls**. **Request IDs were not observed in
any success event**; under the pre-registered absence/presence rule this remains
`unresolved_provider_or_capture`, not proof of either provider non-emission or a
capture defect. The schema-v2 null-only capture-state reading was
`all_null_absent` in both sidecars: every observed success event recorded state
`absent`, source `none`, and an empty canonical header-name row.

| reading | JSON sidecar (primary) | markdown sidecar (secondary diagnostic) |
|---|---|---|
| total events | 2 | 2 |
| success events | 2 | 2 |
| error events | 0 | 0 |
| `response_id` present | 2/2 | 2/2 |
| distinct non-null `response_id` | 2 | 2 |
| `request_id` present | 0/2 | 0/2 |
| distinct non-null `request_id` | 0 | 0 |
| both identifiers present | 0/2 | 0/2 |
| response-ID classification | capture observed for all captured successful calls in this invocation | capture observed for all captured successful calls in this invocation |
| request-ID classification | `unresolved_provider_or_capture` | `unresolved_provider_or_capture` |
| null-only capture-state reading | `all_null_absent` | `all_null_absent` |
| success `request_id_capture_state` counts | `unobserved`: 0, `absent`: 2, `unambiguous`: 0, `conflict`: 0, `invalid`: 0 | `unobserved`: 0, `absent`: 2, `unambiguous`: 0, `conflict`: 0, `invalid`: 0 |
| success `request_id_source` counts | `response_header`: 0, `sdk_fallback`: 0, `none`: 2 | `response_header`: 0, `sdk_fallback`: 0, `none`: 2 |
| success `request_id_header_names` row counts | `[]`: 2, `[x-request-id]`: 0, `[request-id]`: 0, `[x-request-id, request-id]`: 0 | `[]`: 2, `[x-request-id]`: 0, `[request-id]`: 0, `[x-request-id, request-id]`: 0 |
| error `request_id_capture_state` counts | `unobserved`: 0, `absent`: 0, `unambiguous`: 0, `conflict`: 0, `invalid`: 0 | `unobserved`: 0, `absent`: 0, `unambiguous`: 0, `conflict`: 0, `invalid`: 0 |
| error `request_id_source` counts | `response_header`: 0, `sdk_fallback`: 0, `none`: 0 | `response_header`: 0, `sdk_fallback`: 0, `none`: 0 |
| error `request_id_header_names` row counts | `[]`: 0, `[x-request-id]`: 0, `[request-id]`: 0, `[x-request-id, request-id]`: 0 | `[]`: 0, `[x-request-id]`: 0, `[request-id]`: 0, `[x-request-id, request-id]`: 0 |

The successful artifact set contained exactly the two pre-registered sidecars,
`llm-provenance.jsonl` and `llm-provenance.markdown.jsonl`; there were no fixed
variant artifacts because the pinned specimen has no fixed variant. Their
`run_id` values were distinct. Each sidecar had exactly one `run_start`, exactly
one `run_end`, an `event_count` matching its two events, success sequences 1 and
2, schema `mumei-agent.llm-provenance/v2` in every row, and no validation
problems under the pinned `mumei-agent` provenance validator.

`audit.json` recorded `llm_usage.calls = 2`. The corresponding JSON sidecar had
`event_count = 2` and two successful events, satisfying the merged fail-closed
lower-bound rule. The markdown sidecar also had two successful events, but this
remains a secondary diagnostic only: markdown has no machine-readable usage
object and this validation does not prove per-invocation markdown capture
completeness.

The preflight was HTTP 200 with `ok: true` and no dropped compatibility fields.
Its metadata recorded a non-null `llm_response_id` and a null `llm_request_id`.
That null metadata field is not evidence of provider emission or non-emission
because the preflight capture is filtered metadata rather than raw header
evidence. This is context only: the preflight uses a different client/request
shape and is not evidence about the audit calls. The recorded ordering was
preflight capture at 2026-12-11T06:43:27.604880Z, cache-policy recording
at 2026-12-11T06:43:57.526423Z, and specimen invocation start at
2026-12-11T06:44:20Z.

## Schema-v2 interpretation boundary

The pinned schema-v2 implementation reads both `x-request-id` and `request-id`
for final response-header capture. Therefore the null result in this run is not
evidence of the pre-change x-only header-name mismatch. It is still **not**
evidence that the provider omitted request IDs.

For the observed success events, `absent` is a capture-path fact: a final
response-header mapping reached the recorder and contained neither allowlisted
request-ID header name. This narrows the v1-era ambiguity by separating these
events from `unobserved`, `conflict`, and `invalid` outcomes in the pinned
capture path. It does not prove provider non-emission, complete wire visibility,
or universal provider behavior. Raw response headers are not vendored wholesale,
capture is not complete logical-call or wire-level coverage, and invocation
shapes outside the capture path may exist.

`request_id_source = none` means only that no usable request-ID source was
recorded for those events. `request_id_header_names = []` records the canonical
allowlisted names implicated in the capture state, not wholesale response
headers. These fields are operational capture-path metadata, not wire truth,
correctness evidence, or causal-attribution evidence.

## Evidence boundary

Provenance sidecars are operational metadata only. They are not correctness,
defect-absence, finding-truth/falsity, approval, adequacy,
semantic-equivalence, or production-acceptance evidence. LLM-lane findings
remain hypothesis evidence and are not verified results. This report does not
measure or claim detection quality, extraction quality, provider determinism,
cost/performance, semantic equivalence, or production readiness. Temperature 0
was a fixed request parameter, not proof of deterministic provider behavior.

Identifier presence means only that the captured final response objects in this
run carried those values. It does not prove complete logical-call capture,
wire-level completeness, correctness, or causal attribution. Identifier absence
remains unresolved as described above.

## Execution pins

| input | value |
|---|---|
| mumei-demo commit | `a6b10a8d5369f830b2e61e3be2fe7392ce031d4d` |
| mumei-agent commit | `4bd93e39687621f74a34ffe72ec00b2a803249f3` |
| mumei commit | `becfff7bcabd343dc3539afed9efd8711ab5917d` |
| mumei version | `mumei 0.7.4` |
| mumei binary sha256 | `cea02126aaf1edb4c77cfe6bf259a3d2cf0be8ac5363bff2b61b655ec89e8947` |
| specimen | `specimens/python/py-05-intutils` |
| `specimens` root tree | `6ebe36c3635beb11acf69a4aceaf9dd73a084ea2` |
| specimen subtree | `71cc7316e3bdf35a07ba47cb3c701a0a32a0e512` |
| model / endpoint host | `openai/gpt-6-luna` / `openrouter.ai` |
| temperature | 0 |
| cache policy | `MUMEI_SPEC_CACHE_DIR` explicitly empty; schema v4; no cache reuse |
| retry policy | max 2 attempts; first successful attempt is final |
| attempts consumed | 1 |
| invocation outcome | exit code 0 in 24.4 seconds; empty stderr; failure signature null |
| pre-invocation gates | scratch worktree clean at the pinned mumei-demo commit; preflight output directory initially absent; Lane C round directory initially absent; no `.env` in the pinned mumei-agent checkout |
| provenance capture schema | `mumei-agent.llm-provenance/v2` |
| provenance binding schema | `mumei-demo.lane-c-llm-provenance-binding/v1` |

No explicit provider HTTP 4xx/5xx, provider authentication/billing error,
provider-side failure object, or `no LLM calls recorded` signature was recorded
in the invocation or audit artifacts. The validation was therefore not void.
No attempt was discarded or repeated after success. No artifact was redacted in
this run; raw response headers were outside the pre-registered artifact schema
and were not vendored. Universal provider behavior, provider transport retry
internals, and per-call wire completeness remain outside this measurement.

## Capture limitations preserved

The sidecars themselves declare capture scope
`openai_compatible_chat_completions_final_response` and coverage
`agent_config_create_client_only`, with these limitations preserved verbatim:

1. sdk-internal retry attempts are collapsed into the final success or error event
2. injected clients, direct OpenAI construction outside AgentConfig.create_client, MCP sampling, successful streaming completions, alternate SDK accessors, and subprocesses are outside this capture path
3. concurrent independent audit invocations in one Python process are outside this capture path
4. programmatic capture in long-running processes uses an unbounded in-memory buffer unless the caller manages the recorder lifecycle
5. unrelated non-audit factory clients in the same Python process during an active audit window cannot be distinguished from audit calls
6. capture-disabled factory clients constructed before the active audit window and reused during it are outside this capture path
7. source-file, callsite, cache-hit, logical-call, transport-attempt, commit/config-digest, process, and thread attribution are not captured by this minimum slice

These limitations are part of the result. In particular, cache hits, logical
call identity, transport retry attempts, process/thread attribution, direct or
injected clients, streaming success, subprocesses, alternate/raw accessors, and
out-of-factory clients are outside this minimum capture path. Header capture is
final-response-only; conflicting or malformed request-ID header values fail
closed to null; schema-v2 capture-state/source attribution is capture-path
metadata rather than wire truth; wholesale response headers are not vendored;
and SDK-internal retry collapse plus transport-attempt non-attribution remain
limitations.

## Digest pins

Paths are relative to `docs/analysis/evidence/lane-c-provenance-live-schema-v2-2026-12-11/`.
Each row pins sha256 and byte length.

| artifact | bytes | sha256 |
|---|---:|---|
| `artifacts/specimens/python/py-05-intutils/audit.json` | 11836 | `b6442ab457150c3b377199b66d85e9ee203543d2869a5f33f3e7fc089082425d` |
| `artifacts/specimens/python/py-05-intutils/audit.md` | 1567 | `e25c50b92caee8d22114da924d3f930d097e1601681f285fe8f579743609253d` |
| `artifacts/specimens/python/py-05-intutils/coverage.json` | 2607 | `d72eb2521fbeffb99f9bfee6e6c13e1acac27d6a190752293de35749e4dcbee0` |
| `artifacts/specimens/python/py-05-intutils/llm-provenance.jsonl` | 2464 | `7bf54b00890168af93dac09e7b1ac7497da3155f875ab9fc006e7b66b0a7829e` |
| `artifacts/specimens/python/py-05-intutils/llm-provenance.markdown.jsonl` | 2464 | `ccc1bff6994fb6bec24ef707b5f76c9aabfcc01fb73455890508c35d9885e9b9` |
| `cache-policy.json` | 650 | `20a42b46c81450bf2befeee8a4614d57cebff7961aa2cc9378dde21694e3559b` |
| `invocations/specimens/python/py-05-intutils/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/python/py-05-intutils/attempt-01.stdout` | 99 | `b48e74bb92701f38a24dfc319bf297ea292ec8b8efb305618992bb367888ce25` |
| `invocations/specimens/python/py-05-intutils/attempts.jsonl` | 388 | `0b77aad8b209a2399fdad0daea0929728aa9deede53b56aa72d83077b92ddca7` |
| `preflight/metadata.json` | 712 | `d6ff126b8a3f5e24bbd429def07820d4b3a03bd3f31e8cb402f3d10173f3dd37` |
| `preflight/response-body.bin` | 822 | `a4b7de88221dfb34355cdfd470903d4fc364ae82d99e2e6cfec869024149dbdc` |
| `run.json` | 1359 | `b704d1dad3792e36ca73b2204db8d5efb1232a1892132f3e13a60146de43dd1e` |

Evidence PR merge patch digest, added after merge because a PR cannot contain
its own merge digest:

- `patch_digest_input = git diff --binary --full-index c3f14e943cfecc9f356f01009e0f5de8484e8fc3^1 c3f14e943cfecc9f356f01009e0f5de8484e8fc3`
- sha256 `f058849e17e960b5f78ca0babe535c68e56d2aec228d59b38088306bf45924e9`,
  61163 bytes, git blob `0ffe961c3de35748904b753de094f378669b42d2`

## Validation notes

The provenance sidecars were independently parsed from the vendored bytes and
validated with the pinned `mumei-agent` `validate_jsonl_bytes` implementation;
both validators returned no problems. The provenance binding in
`coverage.json` was checked against the vendored sidecar bytes and byte lengths.
The evidence tree was scanned for the configured provider key value, for
OpenRouter-shaped key strings, and for local checkout paths; none was present.
No request headers or secret values were recorded.
