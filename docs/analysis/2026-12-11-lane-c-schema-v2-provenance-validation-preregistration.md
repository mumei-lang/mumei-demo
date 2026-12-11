# Lane C schema v2 live LLM request-ID provenance validation pre-registration

Date: 2026-12-11. This document fixes the protocol of one minimal live audit-lane
provenance validation after the mumei-agent schema v2 capture-state attribution
and downstream Lane C binding support, before any specimen invocation runs
under this protocol. It is committed and merged
first; the execution evidence and report land in a separate PR afterwards. It
does not alter round-1 through round-5 Lane C records, the prior live provenance
validation, canonical `specimens/*/audit/with-llm/` artifacts, or the specimen
corpus.

## Question and claim boundary

`mumei-agent` #1731 added provenance schema v2 with bounded request-ID
capture-state/source attribution, and `mumei-demo` #841 added the downstream
runner and Lane C binding support for that schema. The pinned implementation
inspects final response headers for both `x-request-id` and `request-id` without
adding a raw-response control header or vendoring wholesale response headers.
This validation asks a narrow operational question about the schema v2 capture
path:

> In one live OpenRouter-backed Lane C audit of one fixed specimen, are final
> OpenAI-compatible response IDs and request IDs captured in the provenance
> sidecars, what request-ID capture-state/source distribution is recorded, and
> are those sidecars accepted by the merged closed-world Lane C binding checks?

This is not a detection, extraction-quality, correctness, semantic-equivalence,
defect-absence, approval, production-acceptance, provider-determinism, or
cost/performance measurement. LLM-lane findings remain hypothesis evidence and
are not verified results. Provenance sidecars are operational provenance only.
Presence or absence of provider identifiers is evidence about the observed
provider responses and capture path in this run only, not a proof that every
provider interaction was captured or that identifiers will be present in future
responses.

## Frozen inputs

| input | pin |
|---|---|
| mumei-demo | merge commit of this pre-registration PR, checked out as a scratch worktree; the report records the exact commit |
| specimen | exactly `specimens/python/py-05-intutils`; `specimens` root tree `6ebe36c3635beb11acf69a4aceaf9dd73a084ea2`; individual specimen subtree `71cc7316e3bdf35a07ba47cb3c701a0a32a0e512`; `DEFECTS.json` git blob `4d2757876cc7f7a6701dc7559aa8f83f20c0fcd2` |
| round driver | `scripts/lane_c_round.py` git blob `441aea37b0058aa53a11bd94154c7cbccdaedc87` |
| specimen runner | `scripts/run_specimen_audits.py` git blob `694f854b820565797fc7a2ab96d541a94e2efe2f` |
| preflight capture | `scripts/capture_openrouter_preflight.py` git blob `8edfcf3bfa12374ab9af3c1b4664790d18cf91d0` |
| provenance binding schema doc | `docs/schemas/lane-c-llm-provenance-binding-v1.md` git blob `6e61ecb623cf6e9b3d5ac3d605248d0469c12b97` |
| provenance capture implementation | `agent/llm_provenance.py` git blob `b75719493314da7bc2d16286a6f0560b79fa4bf1` at the pinned mumei-agent commit |
| capture client wrapper | `agent/config.py` git blob `c5314db2d71b3e00d7de42209432017a2f68caf2` at the pinned mumei-agent commit |
| mumei-agent | `4bd93e39687621f74a34ffe72ec00b2a803249f3` (`#1731` merge commit) in a clean checkout |
| mumei | `becfff7bcabd343dc3539afed9efd8711ab5917d` in a clean checkout, debug build, LLVM 17; the exact binary sha256 is recorded in `run.json` and the report |
| model | `openai/gpt-6-luna` via OpenRouter (`LLM_BASE_URL=https://openrouter.ai/api/v1`, `LLM_MODEL=openai/gpt-6-luna`) |
| temperature | `0`, set by the driver as `LLM_TEMPERATURE=0` (`--llm-temperature 0`) |
| key | `LLM_API_KEY` bound for the run only; `OPENAI_API_KEY` unset; only set/unset booleans may be recorded |
| adjudication | none; findings are not analyzed |

No specimen may be added or substituted. N is fixed at one specimen. If the
`specimens` root tree, the individual specimen subtree, either runner blob,
the preflight blob, the binding schema blob, either mumei-agent implementation
blob, or the mumei-agent pin differs at execution time, the validation must not
start.

## Cache policy

The validation runs with `MUMEI_SPEC_CACHE_DIR=` explicitly empty in the
environment of `scripts/lane_c_round.py`, so extraction cache use is disabled in
the same manner as Lane C round 5. At the pinned mumei-agent commit,
`agent/code_to_spec.py` must be git blob `c9b4d4adc080b63700c72724e2d28e41ab558106`
with `_SPEC_CACHE_SCHEMA_VERSION = 4`, and `agent/config.py` must be git blob
`c5314db2d71b3e00d7de42209432017a2f68caf2` with `load_dotenv()` not overriding an
explicitly exported empty value. Before the first specimen invocation, the
operator records `cache-policy.json` containing only booleans, the empty-state
fact, commit/blob identifiers, and the cache schema integer. No environment dump
or secret value is recorded. If any of these conditions is not true, the
validation must not start.

## Procedure

Before the specimen invocation, capture an OpenRouter preflight with the frozen
script, model, endpoint and temperature-compatible request shape. The validation
starts only when all of the following hold:

- the scratch worktree is clean at exactly the merge commit of this
  pre-registration PR;
- HTTP status is 200;
- `metadata.json` has `ok: true`;
- `compatibility_dropped` is empty;
- no provider key echo was detected;
- the preflight output directory did not already contain evidence files;
- the Lane C round directory did not already exist.

The preflight is not a specimen attempt. Its `metadata.json` and
`response-body.bin` are vendored in the evidence directory and digest-pinned. No
request headers or key material are recorded. Preflight identifier presence is
context only; it is not evidence about audit-call provenance.

Run mode, from the scratch worktree:

```
MUMEI_SPEC_CACHE_DIR= OPENAI_API_KEY= \
  LLM_BASE_URL=https://openrouter.ai/api/v1 \
  LLM_MODEL=openai/gpt-6-luna \
  python3 scripts/lane_c_round.py \
  --round-dir <this repo>/docs/analysis/evidence/lane-c-provenance-live-schema-v2-2026-12-11 \
  --worktree <scratch worktree> \
  --mumei-agent-repo <mumei-agent at 4bd93e39687621f74a34ffe72ec00b2a803249f3> \
  --mumei-repo <mumei at the pinned commit> \
  --mumei-bin <absolute trusted debug mumei binary built from that commit> \
  --max-attempts 2 --jobs 1 --timeout 900 --invocation-timeout 3900 \
  --llm-temperature 0 --llm-provenance --llm-provenance-schema-version 2 \
  specimens/python/py-05-intutils
```

`LLM_API_KEY` is supplied only as a process environment value by the operator;
it is never written into the command file, evidence, report, `.env`, or shell
history. `OPENAI_API_KEY=` is an explicit empty override, not a credential. The
same explicit non-secret `LLM_BASE_URL`/`LLM_MODEL` environment values are used
for the preflight. Because they are exported process values, a checkout `.env`
cannot replace them; even so, before the first specimen invocation the operator
verifies that the pinned mumei-agent checkout contains no `.env` file and that
the resolved non-secret settings are exactly the frozen model and endpoint host.
Only the values `openai/gpt-6-luna` and `openrouter.ai` may be recorded.

Pre-registered constants:

- retry cap: 2 attempts; 1 specimen in parallel; 900 s per audit call, 3900 s
  per runner invocation;
- provenance capture is ON; `--no-llm-provenance` is prohibited;
- provenance capture schema is fixed to version 2
  (`mumei-agent.llm-provenance/v2`) through `--llm-provenance-schema-version 2`;
  schema v1 capture is prohibited;
- an attempt succeeds only under the merged Lane C runner rules, including the
  positive-usage provenance lower bound and authoritative mumei-agent sidecar
  validation;
- the first successful attempt is the specimen's only data set; the specimen is
  never re-run after success, and no attempt is discarded;
- before every attempt the scratch output directory is removed;
- attempts are consumed whatever the failure cause;
- because N=1, a specimen that exhausts the cap makes the operational endpoint
  `not_measured`; no partial success claim is made.

Any explicit provider HTTP 4xx/5xx error recorded in an invocation log or audit
artifact, any provider authentication/billing error, any provider-wide failure,
or any `no LLM calls recorded` attempt voids the validation. For this N=1
validation, `provider-wide` means an explicit provider-side error object/status
or provider metadata in the response itself; a local timeout, local DNS failure,
or subprocess failure is not relabeled as provider-wide. A void validation is
not resumed or selectively continued; its report is a void record and any later
measurement requires a new pre-registration. Transport timeouts localized to
the specimen consume attempts under the normal retry rule and are not
automatically provider-wide failures.

Every invocation's exit code, timing, stdout and stderr is vendored under
`invocations/<specimen>/` with checkout paths redacted; the driver fails closed
if a provider key value appears in any log or artifact. Successful artifacts are
copied to `artifacts/<specimen>/`.

## Endpoints fixed in advance

### Primary endpoint: captured identifier coverage and capture-state distribution

For every vendored provenance sidecar in the successful artifact set, parse the
JSONL bytes with the pinned mumei-agent validator and report:

- total events, success events and error events;
- success events with non-null `response_id`;
- success events with non-null `request_id`;
- success events with both identifiers non-null;
- distinct non-null `response_id` count and distinct non-null `request_id` count;
- exact counts of `request_id_capture_state` values among success events:
  `unobserved`, `absent`, `unambiguous`, `conflict`, and `invalid`;
- exact counts of `request_id_source` values among success events:
  `response_header`, `sdk_fallback`, and `none`;
- exact counts of canonical `request_id_header_names` rows among success events;
- the same three capture-state/source/header-name count groups among error
  events, reported as diagnostic counts only;
- whether each sidecar has exactly one `run_start`, exactly one `run_end`, and a
  matching `event_count`.

The primary unit is fixed in advance as the JSON audit invocation sidecar
`llm-provenance.jsonl` for `audit.json`, read per sidecar rather than pooled.
Because `py-05-intutils` has no fixed variant, the successful artifact set must
contain exactly two sidecars: `llm-provenance.jsonl` and
`llm-provenance.markdown.jsonl`. Any additional, missing, or renamed sidecar is
an artifact-shape failure, not a discretionary exclusion.

For each sidecar independently, the response-ID reading rule is descriptive and
fixed in advance:

- success event count is zero: `no_success_events_observed`; this is outside the
  observed/partial/unresolved classification and is not evidence that the
  provider omitted identifiers;
- all observed success events have non-null `response_id`: response-ID capture
  is observed for the captured successful calls in that invocation;
- some but not all observed success events have non-null `response_id`: partial
  response-ID capture is observed in that invocation;
- at least one success event is observed and none has non-null `response_id`:
  `unresolved_provider_or_capture` for response-ID in that invocation.

The same four-way absence/presence coverage reading applies independently to
`request_id`. In addition, when at least one success event exists and none has
a non-null `request_id`, the null-only capture-state reading is fixed in
advance as exactly one of:

- `all_null_absent`: every success event has state `absent`;
- `all_null_unobserved`: every success event has state `unobserved`;
- `null_with_conflict_or_invalid`: at least one success event has state
  `conflict` or `invalid`;
- `mixed_null_states`: the remaining mixed combination of null-producing states.

This capture-state reading is descriptive metadata about the pinned capture
path. It does not replace the primary absence/presence coverage reading and is
never wire-truth evidence.

For in-scope captured successful factory chat-completion calls, a null
`request_id` under this schema v2 protocol is not evidence of the pre-change
x-only header-name mismatch, because the pinned implementation reads both
`x-request-id` and `request-id`. The schema v2 states narrow the operational
reading as follows, per observed event only:

- `absent` means a final response-header mapping reached the recorder and
  contained neither allowlisted request-ID header name;
- `unobserved` means no final response-header mapping reached the recorder;
- `conflict` means distinct conflicting allowlisted values were observed and
  failed closed to null;
- `invalid` means an observed allowlisted value failed the bounded validation
  and failed closed to null;
- `unambiguous` means exactly one validated allowlisted header value was
  captured through the response-header path.

`request_id_source` is bounded attribution only: `response_header` means the
captured value came from the validated final-response-header path,
`sdk_fallback` means the SDK-exposed fallback was used only because no final
header mapping reached the recorder, and `none` means no usable request-ID
source was recorded for that event. `request_id_header_names` records only the
canonical allowlisted names implicated in that capture state, not wholesale
response headers.

Even under `absent`, provider non-emission is not proven: raw response headers
are not vendored wholesale, capture is not complete logical-call or wire-level
coverage, and invocation shapes outside the capture path may exist. Even under
`unambiguous`, identifier presence does not prove complete logical-call capture,
wire-level completeness, correctness, or causal attribution.

The primary endpoint is the absence/presence reading of the JSON sidecar, with
its exact capture-state distribution reported as part of that endpoint. The
markdown sidecar is reported with the same per-sidecar rule as a secondary
diagnostic only, because markdown has no machine-readable usage object and no
per-invocation completeness proof. A pooled count of all events may be reported
only as a secondary raw aggregate and must not be used to choose the primary
classification.

Identifier non-observation is a measurement result, not automatically a capture
defect. The schema v2 capture-state fields may narrow which capture-path facts
were observed, but they do not prove provider emission, provider non-emission,
complete wire visibility, universal provider behavior, correctness, or causal
attribution.

### Secondary endpoints: binding and consistency

Report, independently from raw bytes:

1. the exact set of vendored provenance sidecars and their sha256/byte lengths;
2. whether `coverage.json.llm_provenance` is present, uses binding schema
   `mumei-demo.lane-c-llm-provenance-binding/v1` with capture schema
   `mumei-agent.llm-provenance/v2`, and digest-binds the same bytes;
3. whether `coverage.json.meta.llm_provenance_capture` is exactly true and
   `coverage.json.meta.llm_provenance_capture_schema` is exactly
   `mumei-agent.llm-provenance/v2`;
4. whether each JSON audit report's positive `llm_usage.calls` satisfies the
   merged lower-bound rule (`event_count >= calls` plus at least one successful
   event in the corresponding JSON sidecar);
5. whether the markdown sidecars contain any successful events, while preserving
   the documented boundary that markdown has no machine-readable per-invocation
   usage completeness proof;
6. distinctness of `run_id` values across sidecars;
7. capture limitations exactly as declared in the pinned schema;
8. invocation counts, failure signatures and retry consumption.

Detection counts, fixed-variant false alarms, extraction gaps, healing outcomes,
and audit finding truth are not endpoints and must not be headline results.

## Completeness and reporting rules

A complete operational validation has exactly one successful specimen artifact
set. If the specimen is `not_measured`, the report marks every endpoint
`not_measured`, keeps all invocation evidence visible, and makes no capture or
identifier claim beyond the observed failed attempts.

The report is `docs/analysis/YYYY-MM-DD-lane-c-schema-v2-provenance-validation.md`
with a dedicated digest-pin section covering `run.json`, preflight
`metadata.json` and `response-body.bin`, `cache-policy.json`, every vendored
`coverage.json`, `audit.json`, `audit.md`, provenance sidecar, invocation log and
`attempts.jsonl`. Each pin records sha256 and byte length. The canonical patch
digest of the evidence PR merge cannot be known inside that same PR; it is added
in a small post-merge digest amendment PR, in the same manner as the round-5
follow-up, and until then the report marks that digest `pending_post_merge`.

The report must state:

- that this was a one-specimen operational provenance validation, not a Lane C
  detection or extraction remeasurement;
- that provenance is operational metadata only and not correctness, defect
  absence, finding truth/falsity, approval, adequacy, semantic-equivalence, or
  production-acceptance evidence;
- that temperature 0 is a fixed request parameter, not proof of deterministic
  provider behavior;
- the exact mumei-demo, mumei-agent, mumei and binary pins;
- the per-sidecar response-ID/request-ID readings and null-only capture-state
  readings, using `unresolved_provider_or_capture` rather than treating
  identifier absence as a proven capture defect;
- all capture-path limitations, including cache-hit, direct-client,
  out-of-factory, streaming, subprocess, alternate/raw accessors,
  logical-call attribution, final-response-only header capture,
  conflicting/malformed request-ID fail-closed behavior, schema-v2
  capture-state/source attribution being capture-path metadata rather than
  wire truth, wholesale response headers not being vendored, SDK-internal retry
  collapse, and transport-attempt limitations;
- any provider, retry, incomplete-measurement, or artifact-redaction limitation.

No post hoc endpoint, specimen, retry-rule, or interpretation change is
permitted. If a needed protocol correction is discovered before the first
specimen invocation, this pre-registration must be amended in a reviewed PR
before measurement. If it is discovered after the first invocation, the
validation is void rather than redefined.
