# `mumei-demo.lane-c-cache-policy/v0`

Schema for a Lane C `cache-policy.json` operational evidence file. The file
records whether the mumei-agent spec cache was explicitly disabled for a
measured invocation and which implementation/config blobs governed that cache
behavior.

This is producer-generated operational metadata only. It is not independent
proof of process inheritance, runtime correctness, measurement truth, provider
behavior, extraction quality, defect absence, adequacy, approval, semantic
equivalence, or production acceptance.

## Closed-world shapes

Two exact key sets are valid because the schema name was already used for the
round5 amended artifact before registration. No other keys are permitted.

Common required keys:

- `schema` — exactly `mumei-demo.lane-c-cache-policy/v0`
- `recorded_at` — UTC ISO-8601 recording time
- `mumei_demo_commit` — full lowercase hex commit of the measured mumei-demo
  checkout
- `mumei_agent_commit` — full lowercase hex commit of the pinned mumei-agent
  checkout
- `mumei_spec_cache_dir_present` — boolean; whether `MUMEI_SPEC_CACHE_DIR` was
  present in the operator environment
- `mumei_spec_cache_dir_empty` — boolean; whether its value was the empty
  string
- `cache_disabled_by_empty_value` — boolean; whether the pinned mumei-agent
  implementation treats that empty value as cache-disabled
- `load_dotenv_override_true_absent` — boolean; whether the pinned mumei-agent
  configuration path lacks a `load_dotenv(..., override=True)` call that would
  override the explicit process environment
- `code_to_spec_blob` — full lowercase hex git blob of pinned
  `agent/code_to_spec.py`
- `config_blob` — full lowercase hex git blob of pinned `agent/config.py`
- `spec_cache_schema_version` — integer cache schema version read from the
  pinned implementation

The current closed-world shape additionally requires exactly:

- `dotenv_absent_in_mumei_agent_checkout` — boolean; whether no `.env` file was
  present in the pinned mumei-agent checkout
- `resolved_model_endpoint_match` — boolean; whether the resolved model and
  endpoint matched the pre-registered measurement pins

The legacy round5 amended shape instead requires exactly:

- `post_amendment_regeneration` — non-empty string explaining that the artifact
  was regenerated after the round5 pre-registration amendment and before the
  first specimen invocation

A file containing both variant keys, neither variant key, or any additional key
is malformed for this schema version.

## Confidentiality boundary

The file records booleans, commit/blob identifiers, schema versions, timestamps,
and a short regeneration explanation only. It must never contain API keys,
secret values, environment dumps, request headers, response headers, prompts,
completions, or provider error bodies. Presence of a key is represented only as
a boolean, never by value.

## Measurement boundary

A true cache-disabled row is evidence about the recorded operator-visible
environment and pinned implementation shape at recording time. It does not
prove behavior of unrelated processes, later invocations, provider behavior, or
cache correctness.
