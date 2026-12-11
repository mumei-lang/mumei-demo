# `mumei-demo.lane-c-llm-provenance-binding/v1`

Schema for the optional `llm_provenance` object in a Lane C with-LLM
`coverage.json` when the captured sidecars use
`mumei-agent.llm-provenance/v2`. The object digest-binds the mumei-agent LLM
provenance JSONL sidecars produced by the separate JSON and markdown audit
invocations.

This is operational chain-of-custody metadata only. It never proves correctness,
semantic equivalence, defect absence, approval, adequacy, production acceptance,
or that an LLM finding is true or false.

`mumei-demo.lane-c-llm-provenance-binding/v0` remains the only valid binding
schema for historical and new `mumei-agent.llm-provenance/v1` sidecars. A v2
capture must not be represented as a v0 binding.

## Sidecar files

For each specimen output root `audit/with-llm/`, provenance capture writes:

- `llm-provenance.jsonl` — sidecar for the `--format json` audit invocation
- `llm-provenance.markdown.jsonl` — sidecar for the `--format markdown` audit invocation

When `fixed/audit.json` exists for the fixed-variant audit, the same two files
are required under `fixed/`:

- `fixed/llm-provenance.jsonl`
- `fixed/llm-provenance.markdown.jsonl`

Each sidecar must independently conform to `mumei-agent.llm-provenance/v2` and
to mumei-agent's closed-world validator. The Lane C binding does not redefine
that row schema.

## `coverage.json.llm_provenance`

Exact top-level key set:

- `schema` — exactly `mumei-demo.lane-c-llm-provenance-binding/v1`
- `capture_schema` — exactly `mumei-agent.llm-provenance/v2`
- `evidence_boundary` — exactly `operational provenance only; not correctness, defect absence, finding truth or falsity, approval, adequacy, semantic-equivalence, or production-acceptance evidence`
- `artifacts` — list of digest bindings, one per required sidecar

Each `artifacts` row has exact key set:

- `output` — one of `audit.json`, `audit.md`, `fixed/audit.json`, `fixed/audit.md`
- `path` — output-root-relative sidecar path using `/` separators
- `sha256` — lowercase hex sha256 of the exact sidecar bytes
- `bytes` — exact sidecar byte length
- `run_id` — the sidecar's `run_start.run_id`
- `event_count` — the sidecar's `run_end.event_count`

The output set must exactly match the required sidecars for that output root:
two rows when no fixed variant exists, four rows when it does. No extra output
rows are permitted.

`coverage.json.meta.llm_provenance_capture` must be exactly `true`, and
`coverage.json.meta.llm_provenance_capture_schema` must be exactly
`mumei-agent.llm-provenance/v2`. Missing or contradictory metadata is
contradictory evidence and fails closed.

## Capture-state boundary

Schema v2 adds request-ID capture-state attribution to each event:
`unobserved`, `absent`, `unambiguous`, `conflict`, or `invalid`, together with
the bounded capture source (`response_header`, `sdk_fallback`, or `none`) and
the fixed allowlisted header names observed for that event.

These fields are capture-path facts only. In particular, `unobserved` means no
final response-header mapping reached the recorder, and `absent` means an
observed mapping contained neither allowlisted request-ID header name. Neither
state proves provider emission, provider non-emission, complete wire visibility,
or universal provider behavior. The binding does not vendor wholesale response
headers and therefore cannot, by itself, distinguish every wire-level cause of
a null request ID.

## Capture sufficiency boundary

For `audit.json` and `fixed/audit.json`, the corresponding audit report carries
machine-readable `llm_usage.calls`. That field counts only responses for which
the provider returned usage data, so it is not a complete logical-call count and
exact equality with provenance events is not a valid completeness proof. It is
still a fail-closed lower bound: when the count is positive, the matching JSON
sidecar must have `event_count` at least that large and must contain at least one
`status: success` event. A syntactically valid zero-event or error-only sidecar
is therefore not accepted as provenance for a successful usage-reporting JSON
audit.

Markdown audit output has no corresponding machine-readable usage object in this
schema version. Markdown sidecars are schema- and digest-validated, but this
binding does not prove per-invocation capture completeness. Cache hits, direct or
injected clients, callers outside the central factory, successful streaming
accessors, and other limitations pinned by `mumei-agent.llm-provenance/v2` can
legitimately reduce capture coverage. The binding is operational provenance, not
proof that every provider interaction was captured.

## Rescore and output lifecycle

A fresh audit run removes stale generated sidecar paths before invoking the
runner, including when capture is off, so an old sidecar cannot be mistaken for
part of a new no-capture run. `--rescore` never creates provenance evidence;
when the committed coverage already carries `llm_provenance`, the CLI rescore
re-runs mumei-agent's closed-world validator on each required sidecar and
preserves the binding only if recomputed digest/run-id/event-count binding bytes
match exactly. Missing, invalid, mixed-schema or tampered sidecars fail the
rescore closed. Capture metadata and the binding must either both be present or
both be absent; mixed shapes are contradictory evidence and fail closed.

## Runner dependency

The minimum upstream implementation is mumei-agent merge commit
`4bd93e39687621f74a34ffe72ec00b2a803249f3` (`#1731`) on `develop`, or a
descendant/cherry-pick that preserves `--llm-provenance-output`,
`--llm-provenance-schema-version 2`, the exact `validate_jsonl_bytes` verifier,
and the closed-world v2 capture-state semantics. The Lane C driver checks that
both the measured mumei-demo runner checkout and the upstream mumei-agent
checkout expose the required schema-v2 interfaces before allowing provider
spend, and fails closed if they are absent.

## Failure policy

A Lane C round that records `llm_provenance_capture` in its protocol fails the
attempt closed when a required sidecar is missing, malformed, inconsistent with
the mumei-agent validator, mixed between capture schema versions, or
inconsistent with its digest binding. Such an attempt is not vendored as
measured round evidence.

## Confidentiality boundary

Sidecars record provider response/request identifiers, bounded operational
metadata, the bounded capture source, and the fixed allowlisted header names
only. They must never contain prompts, completions, provider error bodies,
wholesale or unselected response headers, cookies, authorization material, API
keys, or environment dumps. A validated request ID can originate from an
allowlisted response header, but the sidecar does not record the header mapping
wholesale. Lane C artifact vendoring still scans every sidecar byte as text
before publication.
