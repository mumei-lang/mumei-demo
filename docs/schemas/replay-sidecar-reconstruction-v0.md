# Canonical layout spec — replay-sidecar reconstruction v0

Status: canonical. Registry-bound in `schemas/registry.json`. One document
binding exactly one schema literal found in the current producer/consumer
machinery: `mumei-demo.replay-sidecar-reconstruction/v0` in
`scripts/reconstruct_replay_sidecar.py`.

This document records current post-#887/#889/#893/#895/#896 behavior exactly.
It is not a normative redesign. Weaknesses, asymmetric validation, non-canonical
encoding, truthfulness boundaries, and operational states are disclosed rather
than hidden. Historical evidence bytes and historical reconstruction reports
are not rewritten by this specification.

## 1. Surfaces and trust boundary

There are three distinct surfaces:

1. **Input closure and reconstruction** in
   `scripts/reconstruct_replay_sidecar.py::close_round`: reads a round-local
   `replay_sidecar_manifest.json`, round-local `report.*.json` measurement
   reports, port input files, optional local z3 runtime bytes, and an
   operator-supplied executor; re-executes row inputs; writes one
   reconstruction report.
2. **Producer output layout** of the reconstruction report itself. The report
   carries schema `mumei-demo.replay-sidecar-reconstruction/v0`. There is no
   standalone repository validator that accepts or rejects this report as an
   input artifact. Conformance is producer-output layout plus byte-pinned
   regression tests, not an independently enforced acceptance contract.
3. **CLI operational contract** in `main`: argument parsing, stdout JSON, exit
   status, and conversion of write-path exceptions to `write_refused`.

The input manifest does **not** itself carry this schema string and is not a
closed-world schema artifact. Undocumented extra keys in the manifest root,
`binding`, `executor`, individual port objects, recorded reports, recorded
rows, and executor output objects are tolerated unless a consumed key violates
the closure rules below. There is therefore no runtime undocumented-key
rejection surface to pin honestly. The exact-key cross-checks in the schema
registry tests apply only to the documented canonical full report shape as a
documentation-plus-test cross-check; they are not a claim that the runtime
contains a general report validator.

Replay exactness evidence only: a `compared` closure means only that the
re-execution verdicts completed and matched recorded row expectations under
this finite reconstruction contract. It is never correctness, measurement
truth, semantic equivalence, adequacy, defect absence, approval, or production
acceptance evidence.

## 2. Dynamic input filesystem closure

All dynamic input files are classified before any byte read. Direct symlinks,
symlinked parent components, non-directory parent components and non-regular
files are invalid even when their target bytes would be byte-identical to a
pinned input. Contaminated paths are never opened. A genuinely absent file is
distinct from contamination. Metadata or permission failures are input/validation
problems, never `write_refused` vocabulary.

The same rule applies to the round directory, manifest, recorded reports,
port `buggy.mm`/`fixed.mm` files, z3 library, and executor, with surface-specific
status consequences documented below. FIFOs, sockets, devices and directories
are rejected before open, so reading them cannot block indefinitely. This is
pre-planted-contamination closure only; an active same-directory attacker
racing the check is outside the trusted-computing boundary.

`port_path_in_producer_repo` must already be a strict normalized POSIX relative
path: non-empty, no absolute/drive/tilde prefix, no backslash or NUL, no empty,
`.` or `..` component, and `posixpath.normpath` must be a no-op. It is never
repaired or normalized by the consumer.

## 3. Strict JSON input closure

The manifest, every recorded report, executor stdout, and the generated report
round-trip check use the same strict parser rules:

- input bytes must decode as UTF-8
- duplicate object keys are rejected at any depth
- `NaN`, `Infinity` and `-Infinity` literals are rejected
- numeric literals that overflow to non-finite values, including `1e999` and
  `-1e999`, are rejected
- finite numbers such as `1e308` remain valid
- malformed JSON is rejected

Manifest strict-parse or shape failure becomes a controlled invalid
reconstruction report and rc1, not an uncaught traceback. Recorded-report
strict-parse or shape failure is also controlled invalid. Executor stdout
failure is row-level `not_established` evidence rather than a CLI crash.

Executor stdout has one exact non-obvious special case: empty stdout bytes are
converted to the empty object `{}` before strict parsing (`proc.stdout or
b"{}"`). Empty stdout is therefore **not** reported as malformed JSON. It is
treated as an executed process whose object has no usable `status`, yielding
verdict `not_established`. This is exact current behavior, not a claim that
empty output is a valid executor artifact.

Executor output objects are otherwise only shape-closed at the top level:
the parsed value must be an object. The `status` value is read without type
validation; only exact `success` maps to verdict `proven`, exact `failed`
maps to `refuted`, and every other/missing/non-string value maps to
`not_established`. Additional executor output keys are tolerated. The process
exit code is retained only in the internal replay result and is not serialized
in the reconstruction report; it does not override the JSON `status`. In
particular the current implementation does not reject a nonzero exit carrying a
self-consistent success object. Executor stderr is captured by the subprocess
but otherwise ignored and not serialized. The executor is therefore an
operator-supplied trust input, not independent proof.

## 4. Manifest input layout and validation

The manifest path is fixed as `<round_dir>/replay_sidecar_manifest.json`.
Its strict parsed root must be an object. Validation is consumption-driven,
not closed-world:

- optional `binding`, when present, must be an object
- optional `binding.frozen_plan_digest`, when present, must be a string
- optional `executor`, when present, must be an object
- optional `executor.sha256`, when present, must be a string
- required `ports` must be present, an object, and non-empty; an empty object
  is invalid because vacuous replay closure is forbidden
- each `ports` value must be an object
- each port's `port_path_in_producer_repo` must satisfy the strict relpath
  closure in §2
- each port's `buggy_mm_sha256` and `fixed_mm_sha256` must be lowercase
  64-hex SHA-256 text

No key beyond these consumed keys is rejected. `ports` row keys are used as
opaque strings; the manifest does not enforce the `rows[id=...,run=N]` source
syntax directly. Manifest validation failure writes a controlled invalid
report. A missing manifest is different: it writes a small `not_established`
report and returns rc1.

## 5. Recorded measurement-row input closure

Recorded measurement rows are read from every round-local path whose name
matches `report.*.json`, sorted by path. Symlinked, non-regular, unreadable or
otherwise contaminated matches are validation problems, never silently skipped.
Each report must strict-parse to an object with a `rows` list. Every row in
that array must be an object with a `baseline_label_reference` object. That
object must carry:

- string `artifact_row_reference`
- string `buggy_outcome`
- string `fixed_outcome`

Type confusion in these fields is a controlled validation problem. Since
post-#896, the two outcome strings are additionally closed exactly to the
iteration-2 measurement vocabulary shared with
`validate_iteration2_v2_schemas.BASELINE_OUTCOMES`:

- `proven`
- `refuted`
- `inconclusive`

`not_established` is an operational/replay state, not a measurement outcome,
and is invalid as recorded input. Arbitrary strings, empty strings, wrongly
capitalized strings, null and non-strings are all rejected. This closure is
load-bearing: without it, a timeout or unknown executor status yielding
replay verdict `not_established` could equality-match a recorded
`not_established` string and be counted as reproduction despite no concrete
evidence.

`artifact_row_reference` must exactly match
`rows[id=ID,run=N]`, where `N` is decimal digits and `ID` is any nonempty text
not containing comma or `]`; the parsed sidecar row id is `ID/runN`.
Coverage validation is exact in the recorded-to-sidecar direction before any
row replay:

- malformed or unparseable `artifact_row_reference` is invalid
- duplicate parsed row id is invalid even when duplicates are identical,
  because row identity would be ambiguous
- a recorded row with no sidecar port is invalid
- malformed rows and coverage problems are controlled validation problems,
  never silently dropped

If no `report.*.json` file exists, there is no recorded-row input-validation
problem. Reconstruction simply has zero rows to compare and ends coverage-
incomplete/`not_established` whenever sidecar ports exist.

The opposite direction is intentionally different: a sidecar port with no
recorded measurement row is not an input-validation problem. It makes closure
incomplete/`not_established`, never a successful comparison. The exact report
field `replay_coverage.port_rows_without_recorded_report_row` is a set
difference between all sidecar port rows and rows actually attempted. Despite
its name, it also includes ports skipped by `--rows` filtering and every port
when replay never starts (for example because the executor is absent); it is
not a proof that each listed row was absent from all recorded reports. This
naming/observability weakness is exact current behavior.

## 6. z3, port and executor verification surfaces

If `<repo>/z3-runtime` exists, the file `<repo>/z3-runtime/lib/libz3.so` is
closed-read and its SHA-256 compared to the official pinned digest
`a39c876972b15a059ebe005885e7cc419951cf17ce41a615585ce097cc2c1aa4` for
Z3Prover/z3 release `z3-4.14.1` asset `z3-4.14.1-x64-glibc-2.35.zip` member
`bin/libz3.so`. A digest mismatch or input contamination is z3 `diverged` or
`invalid` and makes final closure `fail_closed`. A missing z3 runtime or z3
library is `not_established` and does not by itself fail closure: current
closure accepts z3 status `verified` or `not_established`. This asymmetry is
exact current behavior.

Each port input file is closed-read and digest-compared against its manifest
pin. Missing files are reported as missing and invalid/contaminated/unreadable
files as invalid; either prevents that port row from being verified. Verified
port bytes are required for final `compared` closure.

The executor path is closed-read before hashing or invocation. An invalid or
unreadable executor is controlled invalid input. A missing executor is not an
input-validation problem: the full report records `actual_sha256: null`,
`byte_identity: rebuilt_non_identical`, performs no row replay, and ends
`not_established`. The nested `executor.pin_sha256` is the producer constant
below, not the optional manifest `executor.sha256`; the latter is copied only
to top-level `executor_pin_sha256`. `executor.path` is the operator-supplied
path string without canonicalization. Even when present, the executor digest is
informational rather than an admission gate: `byte_identity` is `match` only
when the bytes equal pinned digest
`b2bc9b01808087994dac7b1642237d6a32d21aa291e4bfaabb4ce01c9f5bfe7f`, otherwise
`rebuilt_non_identical`, but either form may be executed. This is a trust
boundary, not independent executor proof.

## 7. Replay verdict and row classification semantics

For every unfiltered exactly-covered row, each variant `buggy` and `fixed` is
handled independently:

- missing/invalid/unreadable `.mm` input yields variant status
  `not_established` before executor invocation
- executor timeout or invocation failure yields replay status
  `not_established`
- strict-JSON failure or non-object executor output yields replay status
  `not_established`
- otherwise replay status is `executed`; executor `verify_status` `success`
  maps to verdict `proven`, `failed` maps to `refuted`, and every other value
  maps to `not_established`

Post-#895 row classification is evidence-priority exact:

- `reproduced` only when both variants' verdicts exactly equal their recorded
  expectations
- `diverged` only when at least one variant was actually executed, yielded a
  concrete `proven` or `refuted` verdict, and that verdict differs from its
  recorded expectation
- mixed `not_established` plus executed-match, with no concrete executed
  mismatch, is row-level `not_established`
- both variants `not_established` is row-level `not_established`

`replay_summary` counters exactly count these row statuses; their sum equals
`replay_coverage.rows_replayed` and the number of `replay_rows` entries for
the rows actually attempted.

Post-#896 `inconclusive` remains a legal recorded measurement outcome, but
verdict-level replay cannot yield `inconclusive`: the verdict mapper produces
only `proven`, `refuted` or `not_established`. Consequently an `inconclusive`
recorded row can never be `reproduced` under the current verdict-level
contract. A concrete executor verdict becomes evidence of divergence, while a
timeout/unknown/non-decisive executor result stays `not_established`. This is
an honest fail-closed boundary, not vacuous success.

## 8. Full reconstruction report layout

The full report is emitted when processing reaches replay assembly, including
when final closure is `not_established` or `fail_closed`. Its top-level keys
are exactly these, in insertion order:

1. `round`
2. `schema` — exactly `mumei-demo.replay-sidecar-reconstruction/v0`
3. `boundary` — exactly `replay exactness evidence only`
4. `frozen_plan_digest` — copied optional manifest binding value, or `null`
5. `executor_pin_sha256` — copied optional manifest executor value, or `null`
6. `z3_runtime`
7. `ports`
8. `executor`
9. `replay_rows`
10. `replay_summary`
11. `replay_coverage`
12. `witness_verification`
13. `closure_status`
14. `closure_detail`

`z3_runtime` is one of the exact status shapes:

- missing runtime/library: keys `status`, `reason`; status `not_established`
- invalid input: keys `status`, `problem`; status `invalid`
- digest-compared input: keys `status`, `expected_sha256`, `actual_sha256`,
  `public_channel`; status `verified` or `diverged`

`ports` has exactly `rows` and `summary`. `ports.summary` has exactly
`verified_rows`, `diverged_or_missing_rows`, `total`. Each port row has
`status`, `port_path`, `checks`; checks for `buggy.mm` and `fixed.mm` are
status-dependent objects using `missing`, `invalid`, `verified`, or
`diverged` as described in §6. Exact check shapes are: missing input
`{status}`; invalid/unreadable input `{status, problem}`; digest-compared input
`{status, pin, actual}`. `diverged_or_missing_rows` is exactly the sum of the
separate diverged/invalid and missing counters.

`executor` has exactly `path`, `pin_sha256`, `actual_sha256`,
`byte_identity`.

Each `replay_rows` value has exactly `expected`, `variants`, `status`.
`expected` has exactly `buggy`, `fixed`. `variants` has exactly `buggy`,
`fixed`. A variant rejected before executor invocation because its `.mm`
input was missing/invalid/unreadable carries exactly `status`, `reason`; a
variant submitted to the executor path carries exactly `replay`, `verdict`,
`expected`, `match` even when the replay result itself is timeout, invocation
failure, strict-JSON failure, or verdict `not_established`.

`ports.rows` is inserted in sorted sidecar row-key order because port
verification sorts manifest keys. `replay_rows` insertion order follows the
validated recorded-row input order after filtering; it is not sorted. The
`port_rows_without_recorded_report_row` list itself is sorted.

`replay_summary` has exactly `reproduced`, `diverged`, `not_established`.
`replay_coverage` has exactly `port_rows_total`, `rows_replayed`,
`port_rows_without_recorded_report_row`, `note`; the note is exactly
`rows absent from all report.*.json cohort files cannot be replay-compared; absence is disclosed, never silently dropped`.

`witness_verification` is exactly `status: not_implemented` with reason
`vacuity witness regeneration requires witness-capture semantics beyond verdict-level replay; deferred as honest boundary rather than partial silent implementation`.
No vacuity witness regeneration is claimed.

`closure_detail` has exactly `ports_complete`, `z3_status`,
`replay_divergences`, `note`; the note is exactly
`closure compares re-execution verdicts against recorded rows; it does not validate measurement correctness`.

Final closure is exactly:

- `fail_closed` when any replay row diverged, port verification had any
  diverged/missing row, or z3 status was neither `verified` nor
  `not_established`
- otherwise `not_established` when replay coverage incomplete or any replay
  row is `not_established`
- otherwise `compared`

The CLI returns rc0 only for `compared`; both `not_established` and
`fail_closed` return rc1 after writing the report. An empty manifest
`ports` object is invalid before full-report assembly; a missing executor,
zero replayed rows, executor timeout, partial replay and `--rows` filtering
never produce vacuous `compared`/rc0.

## 9. Early invalid, missing-manifest and controlled stdout shapes

Controlled invalid reports do not have one single key set because validation
can fail at different pipeline stages. The common exact keys are `round`,
`schema`, `boundary`, `status: invalid`, `problems`, and
`closure_status: fail_closed`. Fields already added before the failure remain
present; for example late recorded-row coverage failure can also include
`frozen_plan_digest`, `executor_pin_sha256`, `z3_runtime`, `ports`, and
`executor`. This stage-dependent shape is exact current behavior. Insertion
order remains deterministic: the initial `round`, `schema`, `boundary` keys,
then any pipeline fields already added in their normal order, then `status`,
`problems`, `closure_status`.

A missing manifest emits only `round`, `schema`, `boundary`,
`status: not_established`, and `reason: replay_sidecar_manifest.json absent`,
in that insertion order.

Normal completion stdout is a JSON object with exactly `round`,
`closure_status`, `replay_summary`, and `ports` (the ports summary only), in
insertion order, formatted with one-space indent by `print`. Controlled error
stdout has exactly `schema`, `boundary`, `round`, `status`, `problems`,
`closure_status`, in that insertion order.

`write_refused` is reserved for write-path refusal: a report target inside the
round directory or anywhere inside the repository `evidence` tree is rejected
before any write with controlled stdout and rc2; symlink/conflict/write I/O
exceptions caught by the CLI are also `write_refused` rc2. The CLI's exact
catch tuple is `SymlinkTargetRefused`, `OverwriteConflict`, `OSError`, and broad
`ValueError`; this means output strict-roundtrip `ValueError` is also mapped to
write refusal vocabulary. Input/read failures handled by the input closure must
not use that vocabulary. Direct library calls are not fully exception-closed on
the write path: `close_round` can propagate write helper exceptions to its
caller, while the CLI catches the documented exception tuple.

## 10. Read/write containment and output encoding

The report target is lexically rejected before any write when it is inside the
round evidence directory or inside the repository evidence tree. The check is
lexical absolute-path containment; it is a preflight, not a general output-root
admission contract. Ordering is exact: this target preflight runs before even
round-root containment/input validation, so when both are violated the
write-refusal outcome wins.

Bytes are written through write-once-or-identical semantics in `evidence_containment.write_bytes_once_or_identical`:
symlink target and symlink parent-component refusal, no differing overwrite,
identical regeneration accepted, atomic randomized-temp publication. The
script does not create missing report parent directories itself; the atomic
writer creates missing parent directories after symlink/parent preflight. This
machinery never writes into the evidence tree under the preflight contract.

Full and early report bytes are exactly UTF-8
`json.dumps(report, indent=2, allow_nan=False)` with no trailing newline.
`ensure_ascii` remains the default true, so non-ASCII text is `\uXXXX` escaped.
Keys are insertion ordered, not sorted. Before writing, those exact bytes are
re-parsed through the same strict JSON input parser; non-finite output is
refused by construction.

The pinned valid one-row baseline report remains exactly 2852 bytes with
SHA-256 `93b52341ed332701241e635f9703ee1ca7a70d56866e81d861f106a636ad2717`.
This pin covers the stable synthetic fixture in
`tests/test_reconstruct_replay_sidecar.py`, not a historical evidence artifact.
Because `executor.path` is serialized verbatim, the pin is tied to that test's
fixed executor path `/tmp/mumei-demo-replay-sidecar-test-executor` and fixture
values; changing the operator-supplied path necessarily changes report bytes.
Historical evidence bytes are outside this specification's write surface.

## 11. CLI exact behavior

Required arguments: `--round`, `--executor`, `--report`. Optional:
`--repo` default `.`, `--rows` zero or more row ids, `--timeout` integer
default 120.

Relative `--round` values are joined under `--repo` using pathlib semantics;
an absolute `--round` remains absolute. `--rows` values are exact sidecar row
ids such as `GO03-D06/run1`; unknown filter values simply match no rows and are
not separately validated. Row timeout applies to each executor invocation.

Exit codes exactly:

- `0` — full report closure `compared`
- `1` — full report closure `not_established` or `fail_closed`, controlled
  invalid input/report, or missing manifest
- `2` — write-refusal path

Two controlled command failures do not write a reconstruction report at all:
a report target rejected by write preflight is stdout-only by design, and a
round directory outside the repository root produces controlled invalid stdout
without attempting the report write. Uncaught exceptions outside the controlled
input/write boundaries are not schema semantics and are not hidden by this
document.

## 12. Changelog

- 2026-12-13: initial binding for
  `mumei-demo.replay-sidecar-reconstruction/v0`, documenting post-#887 input
  containment/vacuous-closure hardening, post-#889 executor-output/read-error
  closure, post-#893 exact recorded-row coverage, post-#895 evidence-priority
  row classification, and post-#896 recorded measurement outcome vocabulary.
