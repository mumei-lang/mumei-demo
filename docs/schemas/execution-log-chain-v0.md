# Canonical layout spec — execution-log-chain v0

Status: canonical. Registry-bound in `schemas/registry.json`. One document
binding `mumei-demo.execution-log-chain/v0`, produced by
`scripts/assemble_execution_log_chain.py`.

This document records the current implementation exactly, including crash
hazards, containment gaps, and non-canonical output behavior. Nothing here
turns an unenforced property into a requirement, and no weakness is hidden.
All hazard claims below were confirmed by independent probe execution on
synthetic fixtures (never real evidence); probe outputs are reproduced in
the cross-check tests in `tests/test_schema_registry.py`.

## 1. Validation surfaces and trust boundary

There is exactly **one** surface: producer output construction in
`assemble_round`. **No validator for this schema exists anywhere in the
repository** — no script parses an execution-log-chain artifact and accepts
or rejects it. Conformance is therefore producer-output layout only; there
is no independently enforced acceptance contract, no strict-JSON closure on
output consumption, and no schema enforcement of any kind on read. The
artifact is additive chain-of-custody linkage evidence: it is never
correctness, measurement truth, approval, or semantic-equivalence evidence,
and the artifact says so in its own `boundary` string.

The artifact is post-hoc additive assembly: it normalizes linkage that
already exists across `generation_evidence.json`, `measurement_manifest.json`
and `freeze_handoff.json` inside one round directory. It never rewrites
historical outputs and never fabricates uncaptured data — fields never
recorded at origin are explicit null/absent markers with `_status` strings.

## 2. Artifact layout — producer exact

Top level has exactly these keys, in this insertion order (the output is
**not** key-sorted — see §4):

- `schema` — exactly `mumei-demo.execution-log-chain/v0`
- `round` — the round directory's final path component (`round_dir.name`),
  not a full path
- `assembly_notice` — exactly
  `post-hoc additive assembly — normalizes pre-existing artifact references; never rewrites history; fields never captured at origin are explicit null/absent markers`
- `boundary` — exactly
  `chain-of-custody linkage evidence only — not correctness, measurement truth, approval, or semantic-equivalence evidence`
- `events` — list of event objects in emission order (freeze first, then
  generation, then measurement; see below)
- `generation_to_measurement_closure` — object with exactly the keys
  `candidate_digests_total` (int), `referenced_in_measurement` (int),
  `rows` (list), `note` (exact constant string:
  `closure is at candidate-manifest granularity when measurement access logs reference the manifest rather than per-row candidates; per-row absence here does not alone prove chain breakage — see event references`)
- `warnings` — list of strings; the only two producible warnings are
  `freeze_handoff.json absent` and `measurement_manifest.json absent`
  (note: a missing `generation_evidence.json` produces **no warning** —
  generation events are simply absent. This asymmetry is exact current
  behavior)
- `summary` — object with exactly the keys `events_total` (int),
  `byte_reverification_mismatches` (int), `byte_reverification_absent` (int)

Every event object has at least these keys:

- `event_seq` — 1-based sequential integer in emission order
- `event_type` — one of exactly: `freeze_handoff`, `generation_completion`,
  `generation_row_chain`, `measurement_completion`,
  `measurement_artifact_access`
- `actor` — copied from the source document without validation; may be
  `null` or any JSON type present at origin (the schema imposes no string
  constraint — an integer or object actor would pass through; none occurs
  in practice)
- `timestamp` — always `null`
- `timestamp_status` — `not_captured_at_origin` for freeze/row/access
  events; `producer_declared` for completion events (which then also carry
  `declared_timestamp` copied from the producer declaration, unvalidated)
- `references` — list of reference entries

Reference entries are copies of the input reference fields
(`artifact_reference`, `artifact_sha256`, optional `role` for generation
rows) — missing input keys become explicit `null` values rather than
absent keys. When `--verify-bytes` is passed **and** the entry carries a
non-null `artifact_sha256`, each entry additionally carries
`byte_reverification` with exactly one of:

- `match` — the resolved file exists and its SHA-256 equals the recorded
  digest
- `MISMATCH` — the resolved file exists but hashes differently (also the
  CLI's exit-1 trigger, aggregated in `summary`)
- `bytes_absent_from_round_dir` — no file resolves at the reference path

Without `--verify-bytes`, or when `artifact_sha256` is null, no
`byte_reverification` key is emitted at all.

Per-event-type extra keys, exactly:

- `freeze_handoff`: `policy_id` (copied, unvalidated)
- `generation_completion`: `declared_timestamp`,
  `candidate_manifest_digest` (both copied, unvalidated),
  `timestamp_status` overridden to `producer_declared`
- `generation_row_chain`: `cohort_key` (copied verbatim, any JSON type),
  `llm_request_id` always `null`, `llm_request_id_status` always
  `never_captured_unrecoverable`; references carry `role` values exactly
  `prompt`, `draft`, `candidate` in that order
- `measurement_completion`: `declared_timestamp`, `executor_identity`
  (copied verbatim), `timestamp_status` overridden to `producer_declared`
- `measurement_artifact_access`: `access_phase`, `cohort_scope` (copied,
  unvalidated); actor is `script_identity` if present, else the manifest
  actor

Closure rows have exactly the keys `candidate_sha256` and
`referenced_in_measurement_access` (boolean) — note the row key carries
the `_access` suffix while the aggregate closure count key is
`referenced_in_measurement` without it; the asymmetry is exact current
behavior. Rows are sorted by digest; the digest set is deduplicated
through a set, so duplicate candidate digests across generation rows
collapse to one closure row.

## 3. Input parsing hazards — exact current behavior, probe-confirmed

The input documents (`generation_evidence.json`, `measurement_manifest.json`,
`freeze_handoff.json`) are parsed with plain `json.loads` — **no strict
JSON closure of any kind on input**:

- duplicate object keys are tolerated, last-wins (probe: two
  `actor_identity` keys yield the second value)
- `NaN`/`Infinity`/`-Infinity` literals parse successfully to non-finite
  floats; there is no `parse_constant` rejection
- there is no depth, size, or type validation of any input field

Type-confusion crash hazards, probe-confirmed:

- a truthy non-dict `completion_declaration` in `generation_evidence.json`
  crashes the assembly with an uncaught `AttributeError` naming the type
  (probe: a string value crashes with `'str' object has no attribute
  'get'`; integer chain entries and non-list `row_artifact_chain` values
  crash identically) — the generation path has **no** isinstance guard.
  Note the `or {}` fallback: falsy values (`null`, `0`, `""`, `[]`) do
  **not** crash — they are silently treated as an empty declaration.
  This truthy/falsy asymmetry is exact current behavior
- the measurement path **does** guard: a string-form
  `completion_declaration` in `measurement_manifest.json` is handled
  (`isinstance(comp, dict)` check) and yields `declared_timestamp: null`
  with no crash. This guard asymmetry between the two paths is exact
  current behavior
- a non-list `row_artifact_chain` crashes with `AttributeError` — a
  string value iterates character-wise into per-character `.get` crashes;
  a non-dict chain entry (integer) crashes identically

Missing input files do **not** crash: absent `freeze_handoff.json` or
`measurement_manifest.json` produce warnings; absent
`generation_evidence.json` silently produces no generation events.

## 4. Output encoding — non-canonical, exact current behavior

Output bytes are `json.dumps(result, indent=2).encode("utf-8")` with all
defaults: keys are **not sorted** (insertion order), there is **no
trailing newline**, and `ensure_ascii` defaults to true so all non-ASCII
text is `\uXXXX`-escaped in output bytes. This is not the canonical
encoding used by the other evidence families in this repository, and
nothing canonicalizes or validates the artifact afterward. Unicode in
input fields round-trips semantically but not byte-wise; lone surrogates
in input strings parse without rejection (`json.loads` accepts the
`\ud800` escape form) and are re-escaped into output without error because
`ensure_ascii=True` never encodes them directly.

## 5. Filesystem behavior — containment and its gaps, probe-confirmed

**Write side is contained**: output is written through
`evidence_containment.write_bytes_once_or_identical` — write-once-or-identical,
atomic randomized-temp write, symlink target and symlink parent-component
refusal, differing-overwrite refusal, identical-regeneration tolerance.
The script passes no containment root argument; containment of the output
location itself is the caller's responsibility, not the script's.

**Read side has no containment** — probe-confirmed exact behavior:

- reference resolution is `round_dir / ref` with no traversal check: a
  reference of `../secret.txt` resolves outside the round directory and
  the file is read and re-hashed, producing `byte_reverification: match`
  (probe-confirmed). Only the digest comparison result is exposed — file
  bytes never enter the artifact — but the read itself crosses the round
  boundary. This is a containment gap in the current implementation, not
  a schema guarantee
- `artifact://` stripping is a **global string replace**, not prefix
  removal: `artifact://x/artifact://y` resolves to relative path `x/y`
  (probe-confirmed). Embedded occurrences are stripped too
- symlinks in the round directory are followed silently for
  reverification reads (probe-confirmed: a symlinked file re-hashes to
  `match`)
- resolution uses `Path.exists()`, so dangling symlinks and unreadable
  files degrade to `bytes_absent_from_round_dir` rather than errors

## 6. CLI behavior exact

`--round` and `--out` are required; `--verify-bytes` is a flag. Stdout is a
single-line JSON object (sorted keys not guaranteed — produced by
`json.dumps` of a dict literal in insertion order) with keys `round`,
`events_total`, `byte_reverification_mismatches`,
`byte_reverification_absent`, and `closure` (the closure object minus its
`rows`). Exit code is exactly `1` when
`byte_reverification_mismatches > 0`, else `0` — mismatches are a
chain-integrity failure signal, not a verdict on any artifact's truth.
Missing input files, warnings, closure misses, and absent-bytes
reverifications do **not** affect the exit code.

## 7. Changelog

- 2026-12-13: initial binding for the execution-log-chain schema family.
