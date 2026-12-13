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
- `warnings` — list of strings. The producible warnings are exactly the
  input-file degradation warnings (`<file>` ranges over
  `generation_evidence.json`, `measurement_manifest.json` and
  `freeze_handoff.json` symmetrically — all three files share one strict
  load path, so a missing or degraded `generation_evidence.json` warns
  exactly like the others):
  `<file> absent` (file missing — ordinary absent semantics),
  `<file> unreadable — events omitted` (read failure after closure, e.g.
  permission-denied),
  `<file> is not valid strict json — events omitted (<detail>)` where
  `<detail>` names the strict violation (duplicate object key, malformed
  JSON, invalid UTF-8, non-finite constant, float overflow),
  `<file> top-level is not an object — events omitted` (including a
  top-level `null` — never misclassified as absent),
  `<file> is present but empty — no usable declarations; events omitted`,
  `<file> read refused — containment closure, zero bytes read — events
  omitted (<detail>)` (symlink, symlinked parent component, non-regular
  file, or unstat-able path — see §5),
  plus the nested-field degradation warnings added by the execution-log
  hardening (#886): `<file> completion_declaration is not an object —
  declaration degraded to null fields` (both generation and measurement
  files), `generation_evidence.json row_artifact_chain is not a list — row
  chain events omitted`, `generation_evidence.json row_artifact_chain entry
  is not an object — entry omitted`, `measurement_manifest.json
  artifact_access_log is not a list — access events omitted` and
  `measurement_manifest.json artifact_access_log entry is not an object —
  entry omitted`, plus the closure-exclusion warnings added by the
  truthiness hardening (#897): `generation_evidence.json row_artifact_chain
  entry candidate_sha256 is not a non-empty string — excluded from closure`
  and `measurement_manifest.json artifact_access_log entry artifact_sha256
  is not a non-empty string — excluded from closure`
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
- `digest_invalid_not_verified` — the recorded digest is present and
  non-null but is not a non-empty string (empty string, integer, boolean,
  list, object, float): malformed input is never silently omitted by a
  truthiness test, and it is never verified. The marker counts as neither
  a mismatch nor absent-bytes in `summary` (added by #897)

Without `--verify-bytes`, or when `artifact_sha256` is absent or null, no
`byte_reverification` key is emitted at all. The distinction is exact:
absent/null is ordinary not-recorded semantics with no key; a present
non-null invalid value degrades to the explicit marker. Only a non-empty
string digest participates in byte reverification.

Two exact boundary qualifications apply to the vocabulary above:

- **Reference classification happens before existence.** A null or empty
  string `artifact_reference` is classified `bytes_absent_from_round_dir`
  by explicit early return — the same bucket as a contained-but-missing
  file, never `reference_containment_rejected` (a non-string non-null
  reference value, by contrast, IS a containment rejection). An empty
  string therefore reads as "bytes absent", not as a strict-relpath
  violation, and the artifact cannot distinguish it from a reference to a
  genuinely missing file.
- **The vocabulary applies only when the read is attempted and
  completes.** A contained regular file that exists but cannot be read
  (e.g. permission-denied after the containment closure passes) is not
  classified by any of the five values: the assembly crashes with an
  uncaught `PermissionError`, the CLI exits 1 with a traceback on stderr
  and writes no artifact. This read-error crash boundary is current exact
  behavior — the reference byte-reverification path, unlike the top-level
  evidence-file loader, has no controlled degradation for unreadable
  input.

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
  unvalidated); actor is the row's `script_identity` copied verbatim —
  any JSON type including falsy values such as `""`, `0` or `false` —
  whenever the key is present and non-null; only an absent or null
  `script_identity` falls back to the manifest actor (presence semantics
  hardened by #897: a recorded empty-string identity is never silently
  re-attributed to the manifest actor)

Closure rows have exactly the keys `candidate_sha256` and
`referenced_in_measurement_access` (boolean) — note the row key carries
the `_access` suffix while the aggregate closure count key is
`referenced_in_measurement` without it; the asymmetry is exact current
behavior. Rows are sorted by digest; the digest set is deduplicated
through a set, so duplicate candidate digests across generation rows
collapse to one closure row.

Only non-empty string digests participate in closure (type validation
hardened by #897, probe-confirmed): on either side, an absent or null
digest is simply not recorded (silent, ordinary semantics), while a
present non-null digest that is not a non-empty string — an unhashable
list or object, an integer, boolean, float, or the empty string — is
excluded with the explicit `… is not a non-empty string — excluded from
closure` warning. Type validation runs ahead of set membership and the
`sorted()` closure ordering, so unhashable or mixed-type digests can never
crash the assembly with an uncaught `TypeError` or traceback. A malformed
digest never contributes to closure success: it cannot manufacture a
`referenced_in_measurement` hit even when both sides carry byte-identical
malformed values, because both sides exclude it.

## 3. Input parsing — strict closure, exact current behavior, probe-confirmed

The input documents (`generation_evidence.json`, `measurement_manifest.json`,
`freeze_handoff.json`) are loaded through one shared strict path
(`load_top_object`, hardened by #891) with **full strict-JSON closure** —
the pre-#891 gaps (duplicate-key tolerance, non-finite literals, uncaught
tracebacks, null misclassified as absent) are closed:

- duplicate object keys are **rejected** at any depth: the parse fails and
  the file degrades to `<file> is not valid strict json — events omitted
  (duplicate object key '<key>')` with all of that file's events omitted
  (probe-confirmed: two `actor_identity` keys reject; neither value is
  used)
- `NaN`/`Infinity`/`-Infinity` literals are rejected by a `parse_constant`
  hook; float overflow to non-finite (`1e999`, `-1e999`) is rejected by a
  `parse_float` hook — both degrade with the strict-json warning.
  `1e308` and other finite floats parse and are accepted normally
- malformed JSON bytes and invalid UTF-8 degrade with the strict-json
  warning — there is no uncaught `json.JSONDecodeError` traceback on any
  input path (probe-confirmed)
- a top-level non-object document (list, string, number, bool, `null`)
  degrades to `<file> top-level is not an object — events omitted` with
  no traceback — and a top-level `null` is **never** misclassified as
  file-absent anymore (the pre-#891 silent-misclassification gap is
  closed; `null` produces the not-an-object warning, distinct from the
  `<file> absent` warning of a genuinely missing file)
- a present-but-empty object `{}` degrades to `<file> is present but
  empty — no usable declarations; events omitted`: no completion/handoff
  events are fabricated from an input that declares nothing, so empty
  input can never produce null-field completion events carrying
  `producer_declared` provenance semantics (probe-confirmed: empty
  `measurement_manifest.json` yields this warning and zero measurement
  events, never `warnings: []`)
- there is no depth, size, or type validation of any other input field;
  consequently a deeply nested but well-formed JSON input (probe-confirmed
  at depth ~20000) exceeds the Python interpreter recursion limit and the
  parse crashes the assembly with an uncaught `RecursionError` — this is
  not a controlled strict-loader malformed-input rejection but a genuine
  crash boundary, with CLI traceback and no artifact written
  beyond the above

Nested type confusion (hardened by #886, unchanged since, probe-confirmed):
neither path crashes. The generation and measurement paths guard
symmetrically:

- a truthy non-dict `completion_declaration` in either file produces the
  warning `<file> completion_declaration is not an object — declaration
  degraded to null fields` and the completion event is still emitted with
  `declared_timestamp: null` — in the measurement path the null is exact:
  the degraded declaration never inherits the legacy top-level
  `declared_timestamp` field, because re-attributing a different field's
  value to the malformed declaration would falsify it (hardened by #897;
  probe-confirmed: string-form completion plus a top-level timestamp
  yields `declared_timestamp: null`, never the top-level value).
  Falsy non-dict values (`null`, `0`, `false`, `""`) and an absent key
  produce no warning — the guard is `if comp and not isinstance(comp,
  dict)` — and here the two paths differ exactly: the generation path
  always degrades to null fields (there is no generation top-level
  timestamp fallback), while the measurement path copies the legacy
  top-level `declared_timestamp` when no declaration object exists at
  all — the pre-hardening producer layout genuinely declared timestamps
  at the top level, so the fallback is a truthful copy in exactly the
  no-declaration case. Neither case crashes
- `row_artifact_chain` degrades under a **truthiness guard**, exactly: the
  guard is `if raw_chain and not isinstance(raw_chain, list)`, so a
  *truthy* non-list value (e.g. a non-empty string, a non-empty object, a
  nonzero number, `1.5`) produces `generation_evidence.json
  row_artifact_chain is not a list — row chain events omitted` and no row
  events, while a *falsy* malformed value (`null`, `0`, `false`, `""`,
  `{}`, `0.0`) is silently treated as absent — no warning, no row events,
  indistinguishable from a key that was never present. This asymmetry is
  exact current behavior, not a presence/type distinction: the artifact
  cannot tell `0`/`false`/`""`/`{}`/`null` apart from absent. A valid list
  (`[]` included) produces no warning. A non-dict chain *entry* inside a
  list produces `generation_evidence.json row_artifact_chain entry is not
  an object — entry omitted` and is skipped per-entry (probe matrix
  cross-checked and pinned in
  `tests/test_assemble_execution_log_chain.py`; falsy: absent/null/0/false/
  ""/{}/0.0 silent, truthy non-list: warning)
- `measurement_manifest.json` `artifact_access_log` degrades with the
  analogous warnings under the identical truthiness boundary

Missing input files do **not** crash and do not fabricate: each absent
file produces its `<file> absent` warning (all three symmetrically) and
contributes no events. Unreadable files (e.g. permission-denied after the
containment closure passes) degrade to `<file> unreadable — events
omitted`. Valid baseline output bytes are unchanged by the #891 input
hardening — every behavioral difference is confined to degraded-input
edges (probe-confirmed byte-identity on a fully valid round).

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

The **top-level evidence files themselves** (`generation_evidence.json`,
`measurement_manifest.json`, `freeze_handoff.json`) are read under the
same closed containment since #891, before any byte is read
(probe-confirmed):

- a symlink at the evidence-file path — including a broken symlink or a
  symlink-to-symlink hop chain — is refused with zero bytes read and
  degrades to `<file> read refused — containment closure, zero bytes read
  — events omitted (…)`; victim bytes never enter the artifact and the
  victim file is never opened (so even a byte-identical victim is not
  read). A broken symlink is contamination and is **never** misclassified
  as absent
- a symlinked parent component anywhere in the path is refused likewise;
  the canonicalized round-root closure applies inside the round directory
  without false positives from a legitimately symlinked invocation path
- a non-regular file at the evidence path (FIFO, socket, device,
  directory) is refused before open — the read cannot block, so a FIFO
  can never hang the assembly (probe-confirmed: the CLI completes
  promptly with the controlled refusal warning)
- a genuinely missing file degrades to `<file> absent` — ordinary absent
  semantics, distinct from every contamination refusal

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

Write timing is exact current behavior: the CLI writes the output artifact
first and only then exits 1 on byte mismatches — an exit-1 run still leaves
a freshly written artifact on disk. The exit code signals mismatch; it does
not suppress output.

## 7. Changelog

- 2026-12-13: initial binding for the execution-log-chain schema family.
- 2026-12-13: amended in place, same day, before first merge: updated to
  the post-#886 hardened behavior (read-side containment closure, nested
  type-confusion guards, `artifact://` prefix-only stripping,
  `reference_containment_rejected` vocabulary) with the remaining input
  strict-JSON gaps disclosed exactly (closure pending as #891).
- 2026-12-13: amended in place, same day, before first merge: updated to
  the post-#891 final hardened behavior — strict-JSON input closure on all
  three evidence files (duplicate-key/NaN/Infinity/±1e999 rejection,
  `1e308` acceptance, no tracebacks), top-level non-object controlled
  degradation, present-empty `{}` truthful omission, symlink/broken-symlink/
  hop-chain and non-regular-file read containment with zero bytes read,
  absent-warning symmetry across all three files. Valid baseline output
  bytes are unchanged; only degraded-input edges changed.
- 2026-12-13: amended in place, same day, before first merge: updated to
  the post-#897 truthiness/copy-semantics hardening — presence-based
  `artifact_sha256` verification with the explicit
  `digest_invalid_not_verified` degraded marker, verbatim-copy
  `script_identity` presence semantics, measurement degraded-declaration
  null-timestamp exactness with the legacy top-level fallback confined to
  the no-declaration case, and closure digest type validation ahead of set
  membership/ordering with explicit exclusion warnings. Valid baseline
  output bytes remain unchanged; only malformed-input edges changed.
