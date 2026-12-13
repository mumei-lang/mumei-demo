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
- `warnings` — list of strings. The producible warnings are exactly:
  `freeze_handoff.json absent`, `measurement_manifest.json absent`
  (note: a missing `generation_evidence.json` produces **no warning** —
  generation events are simply absent. This asymmetry is exact current
  behavior), plus the input-degradation warnings added by the execution-log
  hardening (#886): `<file> completion_declaration is not an object —
  declaration degraded to null fields` (both generation and measurement
  files), `generation_evidence.json row_artifact_chain is not a list — row
  chain events omitted`, `generation_evidence.json row_artifact_chain entry
  is not an object — entry omitted`, `measurement_manifest.json
  artifact_access_log is not a list — access events omitted` and
  `measurement_manifest.json artifact_access_log entry is not an object —
  entry omitted`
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
- `bytes_absent_from_round_dir` — the reference is contained but no file
  exists at the resolved path
- `reference_containment_rejected` — the reference failed closed-read
  containment (added by #886): a traversal or absolute escape, a
  non-strict relpath, a symlink target or symlinked parent component, a
  non-regular file, or a non-string reference value. In this case zero
  bytes are read — the reference is refused before any filesystem read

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
JSON closure of any kind on input** (this remains true after the #886
hardening; the strict-input closure is pending as
[mumei-demo#891](https://github.com/mumei-lang/mumei-demo/pull/891), not
yet merged at the time of writing):

- duplicate object keys are tolerated, last-wins (probe: two
  `actor_identity` keys yield the second value)
- `NaN`/`Infinity`/`-Infinity` literals parse successfully to non-finite
  floats; there is no `parse_constant` rejection
- malformed JSON bytes crash the assembly with an uncaught
  `json.JSONDecodeError` traceback (probe-confirmed)
- a top-level non-object document (list, string, number) crashes the
  assembly with an uncaught `AttributeError` naming the type
  (probe-confirmed: `'list' object has no attribute 'get'`)
- a top-level `null` document is silently misclassified as file-absent:
  `null` parses to `None`, which the truthiness check treats identically
  to a missing file. A present-but-null `generation_evidence.json`
  therefore produces no generation events and no warning, exactly as if
  the file were missing (probe-confirmed)
- there is no depth, size, or type validation of any other input field

Nested type confusion (post-#886 hardened, probe-confirmed): neither path
crashes anymore. The generation and measurement paths now guard
symmetrically — the pre-#886 guard asymmetry is closed:

- a truthy non-dict `completion_declaration` in either file produces the
  warning `<file> completion_declaration is not an object — declaration
  degraded to null fields` and the completion event is still emitted with
  `declared_timestamp: null`. A truthiness asymmetry remains in the
  *warning* behavior, exactly: falsy non-dict values (`null`, `0`, `""`)
  degrade to the same null-field declaration **silently** — no warning is
  emitted — because the guard is `if comp and not isinstance(comp, dict)`.
  Neither case crashes; only the warning emission differs
- a non-list `row_artifact_chain` produces
  `generation_evidence.json row_artifact_chain is not a list — row chain
  events omitted` and no row events; a non-dict chain entry produces
  `generation_evidence.json row_artifact_chain entry is not an object —
  entry omitted` and is skipped per-entry
- `measurement_manifest.json` `artifact_access_log` degrades with the
  analogous warnings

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

**Read side is closed under containment** (hardened by #886,
probe-confirmed exact behavior):

- reference resolution classifies each reference **before any byte is
  read**. A reference is refused — zero bytes read, `byte_reverification:
  reference_containment_rejected` — when it is a `../` traversal or
  absolute escape from the round directory, a non-strict relpath
  (`evidence_containment.strict_relpath` rejection), a symlink target or
  a path under a symlinked parent component, or a non-regular file.
  Non-string reference values (`null` handled by the absent path,
  integers/objects/lists) are rejected without any filesystem access.
  Only the digest comparison result is ever exposed — file bytes never
  enter the artifact
- `artifact://` stripping is **leading prefix removal only** (hardened
  from the pre-#886 global string replace): `artifact://x/y` resolves to
  relative path `x/y`, while an embedded occurrence such as
  `artifact://x/artifact://y` keeps the inner `artifact://` in the path
  and is then rejected as a non-strict relpath
  (`reference_containment_rejected`)
- symlinks are never followed: a symlinked file or symlinked parent
  component is refused before reading (`reference_containment_rejected`),
  even when the victim bytes would be identical
- a reference that is contained but simply missing degrades to
  `bytes_absent_from_round_dir` — ordinary absent-bytes semantics, not a
  rejection
- the round directory argument itself is caller-specified trusted input;
  its path is canonicalized once so containment closure applies to
  reference components inside it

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
- 2026-12-13: amended in place, same day, before first merge: updated to
  the post-#886 hardened behavior (read-side containment closure, nested
  type-confusion guards, `artifact://` prefix-only stripping,
  `reference_containment_rejected` vocabulary) with the remaining input
  strict-JSON gaps disclosed exactly (closure pending as #891).
