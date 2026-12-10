# Lane C live LLM provenance validation

Date: 2026-12-11. Scope: one-specimen operational provenance validation under the
merged pre-registration `2026-12-11-lane-c-provenance-live-validation-preregistration.md`.
This is not a Lane C detection or extraction remeasurement.

## Result

The validation completed in one attempt. The primary JSON provenance sidecar was
schema-valid, digest-bound from `coverage.json`, and consistent with the positive
usage lower bound. Final OpenAI-compatible **response IDs were captured for all
observed successful audit calls**. **Request IDs were not observed in any success
event**; under the pre-registered rule this is `unresolved_provider_or_capture`,
not proof of either provider non-emission or a capture defect.

| reading | JSON sidecar (primary) | markdown sidecar (secondary diagnostic) |
|---|---|---|
| success events | 2 | 2 |
| error events | 0 | 0 |
| `response_id` present | 2/2 | 2/2 |
| distinct non-null `response_id` | 2 | 2 |
| `request_id` present | 0/2 | 0/2 |
| distinct non-null `request_id` | 0 | 0 |
| both identifiers present | 0/2 | 0/2 |
| response-ID classification | capture observed for all captured successful calls in this invocation | capture observed for all captured successful calls in this invocation |
| request-ID classification | `unresolved_provider_or_capture` | `unresolved_provider_or_capture` |

The successful artifact set contained exactly the two pre-registered sidecars,
`llm-provenance.jsonl` and `llm-provenance.markdown.jsonl`; there were no fixed
variant artifacts because the pinned specimen has no fixed variant. Their
`run_id` values were distinct. Each sidecar had exactly one `run_start`, exactly
one `run_end`, an `event_count` matching its two events, success sequences 1 and
2, and no validation problems under the pinned `mumei-agent` provenance
validator.

`audit.json` recorded `llm_usage.calls = 2`. The corresponding JSON sidecar had
`event_count = 2` and two successful events, satisfying the merged fail-closed
lower-bound rule. The markdown sidecar also had two successful events, but this
remains a secondary diagnostic only: markdown has no machine-readable usage
object and this validation does not prove per-invocation markdown capture
completeness.

The preflight was HTTP 200 with `ok: true` and no dropped compatibility fields.
It had a non-null response ID and a null request ID. This is context only: the
preflight uses a different client/request shape and is not evidence about the
audit calls.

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
remains unresolved between provider non-emission, SDK exposure behavior, and
capture-path limitations.

## Execution pins

| input | value |
|---|---|
| mumei-demo commit | `074197fad537421a519148d80d2f5c9298f8894e` |
| mumei-agent commit | `f939d7c355d072ac2da17d4380669636275639c5` |
| mumei commit | `becfff7bcabd343dc3539afed9efd8711ab5917d` |
| mumei version | `mumei 0.7.4` |
| mumei binary sha256 | `1822e995d0973c678f636dd843b5cef6fc22ad75e21200fca0bc41cd8a863148` |
| specimen | `specimens/python/py-05-intutils` |
| `specimens` root tree | `6ebe36c3635beb11acf69a4aceaf9dd73a084ea2` |
| specimen subtree | `71cc7316e3bdf35a07ba47cb3c701a0a32a0e512` |
| model / endpoint host | `openai/gpt-6-luna` / `openrouter.ai` |
| temperature | 0 |
| cache policy | `MUMEI_SPEC_CACHE_DIR` explicitly empty; schema v4; no cache reuse |
| retry policy | max 2 attempts; first successful attempt is final |
| attempts consumed | 1 |
| invocation outcome | exit code 0 in 27.7 seconds; empty stderr |

No explicit provider HTTP 4xx/5xx, provider authentication/billing error,
provider-side failure object, or `no LLM calls recorded` signature was recorded
in the invocation or audit artifacts. The validation was therefore not void.
No attempt was discarded or repeated after success.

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
injected clients, streaming success, subprocesses, and out-of-factory clients
are outside this minimum capture path.

## Digest pins

Paths are relative to `docs/analysis/evidence/lane-c-provenance-live-2026-12-11/`.
Each row pins sha256 and byte length.

| artifact | bytes | sha256 |
|---|---:|---|
| `artifacts/specimens/python/py-05-intutils/audit.json` | 11836 | `93a149937c490c753fc912450b6c7ef0216f172506c8da2ea8144d815ac66657` |
| `artifacts/specimens/python/py-05-intutils/audit.md` | 1567 | `e25c50b92caee8d22114da924d3f930d097e1601681f285fe8f579743609253d` |
| `artifacts/specimens/python/py-05-intutils/coverage.json` | 2503 | `5884cc3b0dd1d228aec573a4e8541ff3be1ab3c08e602e9bc578c68b52a98553` |
| `artifacts/specimens/python/py-05-intutils/llm-provenance.jsonl` | 2280 | `6319c4908c0b813a324d35152ed9cd4d699221dc3269426859f1e6606583fa9e` |
| `artifacts/specimens/python/py-05-intutils/llm-provenance.markdown.jsonl` | 2280 | `6ddda7c517159216a16faf4c43cab87adcaca0a55d7293820caa67e292ce50ea` |
| `cache-policy.json` | 650 | `2f509716185751c71ff17e484b8ff823efa8af9607108c364113148711674d30` |
| `invocations/specimens/python/py-05-intutils/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/python/py-05-intutils/attempt-01.stdout` | 99 | `b48e74bb92701f38a24dfc319bf297ea292ec8b8efb305618992bb367888ce25` |
| `invocations/specimens/python/py-05-intutils/attempts.jsonl` | 388 | `2d57dcb497233e57600d5d0d22befa133c6c64590b6a36cb14b62e972eaffdba` |
| `preflight/metadata.json` | 712 | `3c45030f0b4a825023556481dbe384e211ac7df84ddd18d4ae3d67ef8227e316` |
| `preflight/response-body.bin` | 822 | `976a57958f3ccc470663e70fd1dbe6935042703b27f30f7b4a58cc4e45945b79` |
| `run.json` | 1285 | `017cc816bacc5d92eea2d56fff2f62555a0ccceeefd3b3875d7dd1679c92f450` |

Evidence PR merge patch digest, added after merge because a PR cannot contain
its own merge digest:

- `patch_digest_input = git diff --binary --full-index 67697e2925ef3d05bcc1cdeed5c91b5c7b7d36c9^1 67697e2925ef3d05bcc1cdeed5c91b5c7b7d36c9`
- sha256 `a00ea7d6041fe26183b1624a4e42b3eb88a9648b648e4537774002be29c7ac7e`,
  53637 bytes, git blob `b634b038e656a80f7967b637e1969fce0b81516e`

## Validation notes

The provenance sidecars were independently parsed from the vendored bytes and
validated with the pinned `mumei-agent` `validate_jsonl_bytes` implementation;
both validators returned no problems. The provenance binding in
`coverage.json` was checked against the vendored sidecar bytes and byte lengths.
The evidence tree was scanned for the configured provider key value and for
OpenRouter-shaped key strings; neither was present. No request headers or secret
values were recorded.
