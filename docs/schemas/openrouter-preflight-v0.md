# `mumei-demo.openrouter-preflight/v0`

Schema for the metadata produced by `scripts/capture_openrouter_preflight.py`.
The capture is pre-measurement operational evidence only. It never proves model
quality, correctness, adequacy, semantic equivalence, approval, or outcome
quality.

## Files

A capture directory contains:

- `metadata.json` — the JSON object described here
- `response-body.bin` — the exact body bytes of the final HTTP response when
  capture is allowed; intermediate compatibility-rejection response bodies are
  not retained

Both files are write-once for one capture directory. The script refuses to
overwrite either file. `response-body.bin` is withheld when the provider key is
echoed in the response body; this fail-closed event is recorded in metadata.

## Required metadata fields

- `schema` — exactly `mumei-demo.openrouter-preflight/v0`
- `captured_at` — UTC ISO-8601 capture start time
- `base_url_host` — hostname of the OpenAI-compatible endpoint; no userinfo,
  query, or fragment
- `model` — probed model identifier
- `llm_api_key_set` — boolean presence of `LLM_API_KEY`, never its value
- `openai_api_key_set` — boolean presence of `OPENAI_API_KEY`, never its value
- `status` — integer HTTP status, or `null` when no HTTP response was received
- `ok` — boolean; true only for HTTP 200 without secret echo
- `response_body_sha256` — sha256 of exact `response-body.bin` bytes, or `null`
- `response_body_bytes` — exact byte length, or 0 when absent/withheld
- `llm_response_id` — response body top-level `id` when present, else `null`
- `llm_request_id` — response header `x-request-id` when present, else `null`
- `response_headers` — object containing only these non-credential fields when
  present: `content-type`, `date`, `server`, `x-request-id`, `cf-ray`
- `attempts` — number of HTTP attempts in the preflight, including at most the
  initial request plus compatibility retries for `max_tokens` and `temperature`
- `compatibility_dropped` — ordered list of legacy request fields dropped after
  HTTP 400 parameter rejection (`max_tokens`, `temperature`), matching the
  measurement harness compatibility behavior
- `error` — short error classification, or `null`

## Confidentiality boundary

Request headers are never written. Provider key values must never appear in
metadata, `response-body.bin`, logs, or test fixtures. If key bytes are echoed
by the provider response, the body is not written and the capture exits as a
fail-closed operational failure.

## Measurement boundary

HTTP 200 means only that the provider completed the minimal probe at capture
time. It does not establish later availability, historical preflights, or any
generation outcome. Pre-registered rounds must pin the metadata and raw body
sha256 digests in their results report.
