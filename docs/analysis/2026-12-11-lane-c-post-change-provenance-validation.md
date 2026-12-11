# Lane C post-change live LLM request-ID provenance validation

Date: 2026-12-11. Scope: one-specimen operational provenance validation under the
merged post-change pre-registration
`2026-12-11-lane-c-post-change-provenance-validation-preregistration.md`. This is
not a Lane C detection or extraction remeasurement.

## Result

The validation completed in one attempt. The primary JSON provenance sidecar was
exact-schema valid, digest-bound from `coverage.json`, and consistent with the
positive usage lower bound. Final OpenAI-compatible **response IDs were captured for all
observed successful audit calls**. **Request IDs were not observed in any success
event**; under the pre-registered rule this is `unresolved_provider_or_capture`,
not proof of either provider non-emission or a capture defect.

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
Its metadata recorded a non-null `llm_response_id` and a null `llm_request_id`.
That null metadata field is not evidence of provider emission or non-emission
because the preflight capture is filtered metadata rather than raw header
evidence. This is context only: the preflight uses a different client/request
shape and is not evidence about the audit calls.

## Post-change interpretation boundary

The pinned post-change implementation is not structurally limited to the SDK's
`x-request-id`-only property: its source reads both `x-request-id` and
`request-id` for final response-header capture. Therefore the null result in
this run is not evidence of the pre-change x-only header-name mismatch. It is
still **not** evidence that the provider omitted request IDs. The cause remains
unresolved among provider non-emission, conflicting or malformed emitted values
failing closed to null, incomplete logical-call or wire capture, and invocation
shapes outside the capture path.

The v1 sidecar schema has one `request_id` field and does not attribute whether
a non-null value would have come through the `x-request-id` SDK fallback, an
`x-request-id` header observed by the hook, or a `request-id` header observed by
the hook. Raw response headers are not vendored, so an emitted but conflicting
or malformed header that failed closed to null cannot be distinguished from
provider non-emission in the schema v1 sidecar bytes. This run therefore does
not prove which capture subpath executed, does not prove hook execution, and
does not establish wire-level visibility.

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
| mumei-demo commit | `fa660b35894748fbd1cd483896fd1cf95d38ccc2` |
| mumei-agent commit | `b0cd42a6d65469e655913cb3bcdac06797dd3d0c` |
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
| invocation outcome | exit code 0 in 34.5 seconds; empty stderr; failure signature null |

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
closed to null; schema v1 has no header-source or capture-subpath attribution;
and SDK-internal retry collapse plus transport-attempt non-attribution remain
limitations.

## Digest pins

Paths are relative to `docs/analysis/evidence/lane-c-provenance-live-post-change-2026-12-11/`.
Each row pins sha256 and byte length.

| artifact | bytes | sha256 |
|---|---:|---|
| `artifacts/specimens/python/py-05-intutils/audit.json` | 11836 | `486f1bc687c423dca2776cb8f541511bd410e5ac96259df9f415f295fb83534f` |
| `artifacts/specimens/python/py-05-intutils/audit.md` | 1567 | `83bdb607dd329271625209c6133e71c2cdf92afeae1fc3973f253a58a3d3937d` |
| `artifacts/specimens/python/py-05-intutils/coverage.json` | 2503 | `6395a9fc8ac3b5ba82cd1a3279867ca624cadca7189274efe17458dde24e88ac` |
| `artifacts/specimens/python/py-05-intutils/llm-provenance.jsonl` | 2280 | `6e06939fce89fcaf9acba3c0a9d3682f881bcaa227ba6d03e4d87d716800d712` |
| `artifacts/specimens/python/py-05-intutils/llm-provenance.markdown.jsonl` | 2280 | `e8935af6b61e00855ea915b2533eaf2957732be90fadbd15683d72bb53d5c24e` |
| `cache-policy.json` | 650 | `c6098b29fdd8b0a0567346e0e86af2b34d9578c329facf118df68da30548e0a8` |
| `invocations/specimens/python/py-05-intutils/attempt-01.stderr` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `invocations/specimens/python/py-05-intutils/attempt-01.stdout` | 99 | `b48e74bb92701f38a24dfc319bf297ea292ec8b8efb305618992bb367888ce25` |
| `invocations/specimens/python/py-05-intutils/attempts.jsonl` | 388 | `8be280bcc343c773de2e43fed57710881e029fdfda734331eac5366c3be476c5` |
| `preflight/metadata.json` | 712 | `4929419178af45d60b439235204f77eb9f7203cada25cd763a3f353c5b0027bf` |
| `preflight/response-body.bin` | 822 | `5e25b718117c4c7569d6f7287bc21d65fba68b6260a4c3526b5184cef8de1b91` |
| `run.json` | 1285 | `c6549de7f52234f3c2a853b489ef5a1676c8e1ddfdf484bfe00333723e6ec04e` |

Evidence PR merge patch digest, added after merge because a PR cannot contain
its own merge digest:

- `patch_digest_input = git diff --binary --full-index 2371c95364e99ff4dbf0d0e63f77d028e7b66f4b^1 2371c95364e99ff4dbf0d0e63f77d028e7b66f4b`
- sha256 `275eee1a9ed4b2ee6a19e45895c78b214aa6807f92f8173d140ffc42639b1257`,
  57941 bytes, git blob `ded3f63439a548e2bc8e5e6ce0c5c1d7593d1669`

## Validation notes

The provenance sidecars were independently parsed from the vendored bytes and
validated with the pinned `mumei-agent` `validate_jsonl_bytes` implementation;
both validators returned no problems. The provenance binding in
`coverage.json` was checked against the vendored sidecar bytes and byte lengths.
The evidence tree was scanned for the configured provider key value, for
OpenRouter-shaped key strings, and for local checkout paths; none was present.
No request headers or secret values were recorded.
