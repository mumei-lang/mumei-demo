# Canonical layout spec — Starlette positive-control adjudication family v0

Status: canonical. Registry-bound in `schemas/registry.json`. One document
binding `mumei-demo.starlette-positive-control-adjudication-packet/v0`,
`mumei-demo.starlette-positive-control-adjudication/v0`, and
`mumei-demo.starlette-positive-control-adjudication-validation/v0`.

This document records the current implementation exactly. It does not turn
unenforced properties into requirements, and it does not hide places where a
surface is weaker than another surface. Where a refactor of the validator's
shared extraction machinery is in flight, the behaviors recorded here are the
enforcement semantics, not the code organization: byte-identical behavior is
the requirement, so this document remains exact across such a refactor.

## 1. Validation surfaces and trust boundary

There are three distinct surfaces:

1. **Producer output construction** in
   `scripts/starlette_positive_control_adjudication.py` (`build_packet`,
   `build_empty_template`) and the packet builder CLI
   `scripts/build_starlette_positive_control_adjudication_packet.py`:
   deterministic derivation of the reviewer packet and the empty adjudication
   template from the pinned merged measurement evidence under
   `proofs/oss_positive_control_starlette_form_limit`. The derivation is
   fail-closed: pinned input bytes are re-verified against the pre-registered
   target manifest before any row is derived, and a fingerprint/index mismatch
   between triage rows and audit findings raises rather than producing a
   packet.
2. **Strict artifact validation** in `validate_adjudication_document` and the
   validator CLI `scripts/validate_starlette_positive_control_adjudication.py`:
   exact-key, closed-vocabulary, evidence-binding validation of completed
   adjudication artifacts. This is the only surface that enforces the closed
   key sets, the decision vocabulary, the row binding, and the adjudicator
   independence declarations.
3. **Closeout recomputation** in
   `scripts/build_starlette_positive_control_closeout_report.py`: recomputes
   status over pinned bytes, invokes the validator for any supplied
   adjudication artifact, and never scores an invalid artifact. The closeout
   report is a derived operational artifact outside this schema family.

There is no standalone validator for
`mumei-demo.starlette-positive-control-adjudication-packet/v0` in the current
implementation. Its layout below is producer-output layout; conformance is
checked only by deterministic regeneration (the committed packet must
regenerate byte-identically), not by an independently enforced acceptance
contract. Likewise there is no standalone validator for the validation report
schema `mumei-demo.starlette-positive-control-adjudication-validation/v0`: it
is the validator's own output shape, not an acceptance contract.

Validity of an adjudication artifact means schema/shape/binding soundness
only. It is never a claim that any verdict is true, never detection success,
correctness, adequacy, exploitability, or production acceptance evidence.

## 2. Adjudication packet layout — `mumei-demo.starlette-positive-control-adjudication-packet/v0`

Producer-generated packet top level has exactly these keys:

- `schema` — exactly `mumei-demo.starlette-positive-control-adjudication-packet/v0`
- `cohort` — exactly `starlette-form-limit-positive-control-2026-12-11`
- `generated_from` — object with exactly these keys:
  - `target_manifest_sha256`, `run_manifest_sha256`, `triage_verdicts_sha256`
    — lowercase 64-hex SHA-256 of the current pinned evidence bytes, computed
    at generation time
  - `audit_json_sha256` — object with exactly the keys
    `starlette_form_vulnerable` and `starlette_form_patched`, each a lowercase
    64-hex digest of the corresponding pinned audit bytes
- `boundary` — exactly the producer constant
  `human-review packet derived deterministically from pinned measurement evidence; machine findings are not confirmed true positives; operational bucket assignments are deterministic pre-adjudication classifications, not human truth; this packet does not establish detection success or failure, defect truth, exploitability, correctness, adequacy, or production acceptance`
- `adjudication_protocol` — object with exactly these keys:
  - `amendment` — exactly
    `docs/analysis/2026-12-12-starlette-positive-control-adjudication-amendment.md`
  - `independence_requirements` — exactly these four strings in order:
    `the adjudicator is a real human, never an automated reviewer, LLM-simulated identity, producer self-review, rehearsal verdict, or synthetic verdict sheet`,
    `the adjudicator did not produce the machine output`,
    `the adjudicator did not select the target`,
    `the adjudicator did not author the pinned audit implementation`
  - `method` — exactly
    `inspect the pinned source bytes and finding text; record per-finding rationale tied to pinned source lines; never edit raw audit outputs`
  - `machine_findings_visible` — exactly `true` (this workflow does not blind
    the machine findings themselves)
- `scope` — object with exactly these keys:
  - `required_row_ids` — list of row ids whose `adjudication_scope` is
    `required`: rows that are positive-control candidates or whose triage
    bucket is `unadjudicated_machine_finding` or
    `positive_control_candidate_unconfirmed`
  - `optional_row_ids` — list of the remaining row ids
  - `explanation` — exactly the producer text
    `required rows are unadjudicated machine findings and any positive-control candidates: the pre-registered noise endpoint and any detection endpoint cannot advance without independent human adjudication of these rows. optional rows are deterministic operational classifications (unsupported_or_inconclusive, environment_or_budget_failure); reviewing them is permitted but not required for any endpoint, and their pre-registered operational bucket is not a truth claim. There is no requirement to adjudicate every row.`
- `rows` — list of packet row objects in triage row order
- `source_files` — list of exactly four objects, one per pinned input file in
  the fixed order vulnerable `formparsers.py`, vulnerable `requests.py`,
  patched `formparsers.py`, patched `requests.py`, each with exactly the keys
  `artifact_path`, `run_side`, `sha256`, `bytes`, `text` — the full decoded
  UTF-8 text of the pinned input is embedded in the packet

Each packet row has exactly these keys:

- `row_id` — exactly `<run_id>/<finding_index>`
- `run_id` — `starlette_form_vulnerable` or `starlette_form_patched`
- `run_side` — `vulnerable` or `patched` respectively
- `finding_index` — zero-based integer index into the run's audit `findings`
- `fingerprint` — the triage row's fingerprint, verified at generation time
  to equal the audit finding's fingerprint (mismatch raises, fail-closed)
- `file_artifact_path` — the artifact-relative pinned input path the finding
  maps to, or `null` when the producer-side source path does not map to any
  pinned input
- `input_file_sha256` — digest of that pinned input, or `null`
- `function` — always `null`
- `function_note` — exactly
  `machine findings do not bind a function identifier; the message text is the only machine-supplied locator beyond file/line`
- `line` — the finding line integer, or `null` when absent or not an
  `int`. Because Python `bool` is an `int` subclass, a boolean `line` value in
  the audit would pass through rather than normalize to `null`; no pinned
  finding carries one, and this is exact current behavior
- `source_snippet` — object with keys `start_line`, `end_line`, `lines` when
  the finding binds a lined pinned input: up to 3 lines of context each side,
  clamped to the file; otherwise `null`
- `category`, `severity`, `confidence`, `evidence_tier`, `verification_basis`,
  `machine_triage_bucket` — copied from the audit finding without validation
- `bucket` — the triage row's operational bucket
- `candidate_match` — boolean from the triage row
- `adjudication_scope` — `required` or `optional` per the scope rule above
- `message` — the audit finding message text

The packet generation joins triage rows to audit findings fail-closed: an
unknown `run_id`, an out-of-range `finding_index`, a fingerprint mismatch, or
a duplicate `row_id` each raise before any output is written. Before the join,
every pinned input file is re-hashed against the pre-registered target
manifest (both digest and byte count); any difference aborts generation.

## 3. Adjudication sheet layout — `mumei-demo.starlette-positive-control-adjudication/v0`

The same schema covers the generated empty template and the completed human
adjudication artifact. The strict validator enforces exactly one key set for
both.

Top level has exactly these keys — no more, no fewer; a mismatch is reported
and validation stops at that point without further checks:

- `schema` — exactly `mumei-demo.starlette-positive-control-adjudication/v0`
- `cohort` — exactly `starlette-form-limit-positive-control-2026-12-11`
- `amendment` — exactly
  `docs/analysis/2026-12-12-starlette-positive-control-adjudication-amendment.md`
- `target_manifest_sha256` — must equal the SHA-256 of the **current** pinned
  `target_manifest.json` bytes under the evidence root: a live binding to
  present evidence, not a historical artifact pin. If the pinned evidence
  were replaced, a previously valid sheet would stop validating
- `triage_verdicts_sha256` — same live-binding rule for `triage_verdicts.json`
- `adjudicator` — `null` in the empty template; a pseudonymous identifier
  string when any row is decided
- `adjudicated_at_utc` — `null` in the empty template; a real-calendar
  ISO-8601 UTC timestamp when any row is decided
- `independence_declarations` — object with exactly the keys
  `not_machine_output_producer`, `not_target_selector`,
  `not_audit_implementation_author`; all `null` in the empty template
- `conflict_of_interest` — `null` or a string
- `boundary` — exactly the producer constant
  `independent human adjudication record for the pinned Starlette positive-control cohort; valid only when the adjudicator is a real independent human who did not produce the machine output, did not select the target, and did not author the pinned audit implementation; decisions classify machine findings under the pre-registered taxonomy and are never correctness, adequacy, production-acceptance, or complete-noise-surface evidence`;
  the validator enforces byte-exact equality with this literal
- `rows` — list of row objects

Each row has exactly these keys — a key-set mismatch on a row is a validation
problem and the remaining checks for that row are skipped:

- `row_id` — must be a string binding a pinned machine finding row
  (`<run_id>/<finding_index>`); a non-string `row_id` is a validation
  problem and the remaining checks for that row are skipped
- `run_id` — must be a string; `finding_index` — must be exactly
  type `int` (booleans and floats rejected); both must equal the pinned
  binding exactly
- `fingerprint` — must equal the pinned audit finding fingerprint exactly
- `decision` — a string, exactly one of the closed decision vocabulary:
  `pending`, `positive_control_true_positive`,
  `positive_control_candidate_refuted`, `unrelated_true_defect`,
  `false_positive`. A non-string decision or one outside the vocabulary is
  a validation problem and the remaining checks for that row are skipped
- `rationale` — must be a string on every row (pending or decided); may be
  empty only while the decision is `pending`
- `source_lines` — must be a list whose items are all positive integers
  (non-boolean integers each at least 1) on **every** row, pending or
  decided: `[true]`, `[0]`, `[-1]`, `[1.0]` are validation problems even
  while the row is `pending`. The list may be empty only while the decision
  is `pending`

Row-set closure: the row ids in the sheet must exactly equal the set of
pinned machine finding rows — missing and extra ids are both validation
problems, reported together. Duplicate row ids are validation problems.

Candidate decision binding is exact and bidirectional:

- `positive_control_true_positive` and `positive_control_candidate_refuted`
  are valid only on rows whose pinned `candidate_match` is true
- `unrelated_true_defect` and `false_positive` are invalid on rows whose
  pinned `candidate_match` is true
- `pending` is always valid and skips the decided-row requirements listed
  below — but the unconditional per-row type constraints above (including
  the `source_lines` positive-integer constraint) are checked for pending
  rows too

For every non-pending row:

- `rationale` must be a string that is non-empty after whitespace stripping
- `source_lines` must additionally be non-empty, and every line must be
  within the pinned source file's line range `1..<line count>` for the file
  the finding binds. A decided row whose finding binds no pinned input file
  is a validation problem regardless of line values

When at least one row is decided:

- `adjudicator` must be a string non-empty after whitespace stripping, and
  must not match the automated-identity scan (below)
- `adjudicated_at_utc` must match
  `^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z$` **and** parse as a real
  calendar date/time — impossible values such as `2026-99-99T99:99:99Z` are
  rejected even though they match the regex shape
- every independence declaration must be exactly boolean `true`; integer `1`
  and other truthy values are not accepted
- `conflict_of_interest` must be `null` or a string

When no row is decided (the template state):

- `adjudicator` must be `null` and `adjudicated_at_utc` must be `null` —
  a template carrying either is a validation problem
- `independence_declarations` values and `conflict_of_interest` are not
  constrained in this branch beyond the exact key-set requirement: the
  validator does not check them when nothing is decided. This asymmetry is
  exact current behavior

The automated-identity scan is pseudonym hygiene only — it is not semantic
verification of humanity. The identifier is case-folded and split on the regex
`[^a-z0-9]+` — note this is **ASCII** alphanumeric only: non-ASCII letters
(accented, CJK, Cyrillic) act as separators rather than word characters, so an
entirely non-ASCII pseudonym yields zero words and trivially passes the scan.
This is exact current behavior, not a schema guarantee. A word exactly equal to
one of `ai`, `auto`, `bot`, `claude`, `devin`, `gpt`, `llm`, `machine`,
`model`, `synthetic` rejects the identifier. Additionally, a word containing
any of `agent`, `auto`, `automated`, `automation`, `bot`, `claude`,
`copilot`, `devin`, `gpt`, `llm`, `machine`, `model`, `robot`, `synthetic`
as a substring rejects it, so compound forms like `automated-reviewer` fail
closed. The short ambiguous token `ai` is exact-word-only: ordinary
pseudonyms containing the letters `ai` inside a longer word are accepted.

### Completeness classification

`adjudication_completeness` is a scope-aware operational classification,
never a truth claim, and is computed only for artifacts that already validate:

- `pending_independent_human` — every row decision is `pending` (vacuously
  true for an empty row list; for the pinned cohort the evidence carries
  findings so a valid artifact's row list is never empty, but the classifier
  itself imposes no such floor)
- `complete` — every required-scope row carries a non-`pending` decision;
  optional rows never block completeness
- `partial` — otherwise

## 4. Validation report layout — `mumei-demo.starlette-positive-control-adjudication-validation/v0`

The validator's output object has exactly these keys:

- `schema` — exactly
  `mumei-demo.starlette-positive-control-adjudication-validation/v0`
- `artifact` — the path string as passed to the validator
- `outcome` — `valid` or `invalid`
- `completeness` — the completeness classification, or `null` whenever the
  outcome is `invalid`
- `problems` — list of human-readable problem strings; empty when valid
- `boundary` — exactly
  `schema/binding validation only; never a claim that any adjudication verdict is true, never detection success, correctness, adequacy, or production acceptance evidence`

The validator CLI prints this object as JSON with sorted keys and exits 0
exactly when the outcome is `valid`, 1 otherwise. Early exits bypassing
document validation, under the zero-read input closure hardened post-merge:
a path with a symlink component anywhere — final or parent, alive or
broken — is invalid with the symlink-component problem only and is never
opened (a broken symlink is contamination, never misclassified as absent);
a genuinely absent path is invalid with the absent problem only; a present
non-regular path (FIFO, socket, device, directory) is invalid with the
not-a-regular-file problem only, distinct from absent, and is never opened
so a FIFO cannot block the read; a strict-JSON parse failure is invalid
with the parse problem only. The validator also accepts optional read-once
sheet bytes: when supplied, those exact bytes — never a re-read of the
mutable path — are parsed and scored, so a caller can close the
byte-identity invariant across validation and completeness scoring.
Validation-time reads of the pinned machine evidence are themselves
containment-closed: a symlinked, non-regular, or pin-diverging machine
artifact degrades to a controlled `pinned evidence read failure` invalid
outcome — never an uncaught traceback and never a pass. Pinned evidence
shape is closed the same way: a valid-JSON artifact of the wrong top-level
shape (`target_manifest.json`, triage verdicts, or audit objects as `null`,
list, string, or number) is a controlled shape violation — never an
uncaught `AttributeError` — and a target manifest whose pin obligations are
empty (missing/empty `targets`, or targets with no file entries) is refused
as a vacuous pin obligation, so an empty-object manifest can never erase
mutation detection: input mutation fails identically whether the manifest
is valid or empty. Triage `rows` missing, null, non-list, or containing
non-object entries is likewise a controlled shape violation. Member-level
type closure is exact (shared with werkzeug via the common module, merged
in #898): within a triage row, `run_id` must be a string, `finding_index`
an int (bool excluded), `fingerprint` a 64-hex string, `bucket` a string,
and `candidate_match` a boolean; audit `findings` must be a list and each
entry an object; each manifest file entry must carry a non-empty string
`path`, a 64-hex `sha256`, and a non-negative int `bytes` — nested
malformed typed content is a controlled shape violation on every surface,
never an uncaught `KeyError`/`TypeError`/`AttributeError`. The pin
obligation is an exact set: the manifest run set must equal the
pre-registered runs exactly (a whole-run omission or an unexpected run is
rejected), and within each run the pinned file paths must equal the target
config's input files exactly — a partial omission (one file entry dropped)
is a missing pin obligation failure even with no input mutation, so
mutation detection can never be erased entry-by-entry; unexpected entries
outside the pre-registered input set are controlled rejections. Duplicate
file entries collapse in the path-set comparison: a digest-identical
duplicate is redundant but harmless (no obligation erased), while a
duplicate carrying a divergent digest still fails closed through
byte-mismatch detection.
After successful parsing, the machine-artifact aliasing checks run regardless
of any validation problems already collected: the artifact's resolved path
must not equal any pinned evidence artifact or any pinned input file —
an adjudication artifact must never overwrite or alias machine artifacts.
Because the check sits behind strict-JSON parsing, the pinned-input half is
unreachable in practice: the pinned inputs are Python source, never valid
JSON, so submitting one fails at the parse stage before the aliasing
comparison. The pinned machine artifacts are JSON and do reach it. This is
exact current behavior.

## 5. Scored-artifact boundary and provenance honesty

Only a `mumei-demo.starlette-positive-control-adjudication/v0` sheet is a
scored human judgment artifact in this workflow. Machine findings, triage
buckets, and `candidate_match` bits are deterministic pre-adjudication
classifications — inputs to review, never adjudications. The packet is
reviewer material. The validation report is a derived validation artifact.
Nothing in this family promotes machine output to confirmed status,
production acceptance, or human approval.

The current validator does not require or verify any I1 provenance, channel
evidence, identity proof, or humanity proof. The adjudicator is a
self-declared pseudonym gated only by the hygiene scan above; the
independence declarations are self-attestation booleans. `complete` means
only that required rows carry decisions under the vocabulary rules — not that
a real independent human made them. This is exact current behavior and must
not be hidden; any provenance binding is future work outside this document.

## 6. Encoding, strict JSON, Unicode, and byte identity

Producer canonical bytes are UTF-8 JSON with keys sorted,
`ensure_ascii=false`, two-space indentation, and one trailing newline. The
packet builder writes packet and template in this form. Canonical encoding is
producer-write behavior: the validator parses the artifact as strict JSON and
compares the digest fields inside the document, but it never pins, hashes, or
compares the artifact's own bytes — there is no byte-identity or
canonical-form requirement on the adjudication artifact itself, and nothing
pins the artifact's input bytes anywhere in this family. This is exact
current behavior.

The strict JSON loader rejects duplicate object keys (at any depth) and the
nonstandard constants `NaN`, `Infinity`, `-Infinity` (via `parse_constant`).
It also installs a `parse_float` overflow hook: a numeric literal whose
value overflows to a non-finite float — `1e999`, `-1e999` — is a strict
parse failure (`numeric literal overflows to non-finite`), so non-finite
floats can never enter validation at any position, typed or unchecked.
Finite float literals such as `1e308` parse normally; no schema in this
family carries a float field, so a finite float can only sit in an
unchecked position regardless. Integer literals parse as
arbitrary-precision integers up to Python's default integer-string digit
limit (currently 4300 digits); longer literals are parser errors. This is
exact current behavior, not a schema guarantee.

The loader performs no lone-surrogate rejection. A lone surrogate in a string
field does not crash validation because the validator never re-encodes the
document; the report is printed with `ensure_ascii` defaulting to true so
report rendering cannot fail either. The producer side is different:
canonical byte generation uses `ensure_ascii=false`, so a surrogate introduced
into producer-copied fields would break generation with `UnicodeEncodeError`
— but no producer field is copied from adjudicator input, so this is not
currently reachable. This is exact current behavior.

All SHA-256 values are lowercase 64-character hex. The live digest binding
compares hex strings computed over the current pinned evidence bytes; there
is no `SHA256_RE` lexical pre-check inside `validate_adjudication_document`
because the comparison is direct equality against freshly computed digests —
a malformed digest string simply never matches.

## 7. Write and containment boundary

Packet and template outputs are write-once-or-identical artifacts: the
builder refuses to overwrite differing existing bytes, tolerates identical
regeneration, writes through atomic randomized-temp replacement that never
follows symlinks, and refuses symlink targets or symlink parent components.
The output directory must satisfy output containment: no symlink path
component, never inside the closed evidence root, never containing it. The
builder refuses to run when any of the five pinned evidence artifacts is
missing or a symlink. The closed evidence root is never modified by any
tool in this family — packet generation, validation, and closeout read it
but write only outside it.

The validator reads the adjudication artifact only after the zero-read
closure passes (symlink components and non-regular targets rejected before
open); it has no input byte-size cap. Once generated, packet and template
integrity inside the closeout flow is pinned by digest recomputation, not
by write protection. The closeout builder reads every pinned evidence
artifact through the same containment closure — symlinked, non-regular,
malformed, duplicate-key, or pin-diverging machine evidence is a controlled
failure with no report written, never an uncaught traceback — and reads the
supplied adjudication sheet exactly once per invocation: validation,
completeness scoring, and the report's digest pin all consume those same
read-once bytes (verify bytes == scoring bytes == pinned bytes), and the
sheet's sha256 and byte count are pinned in the report whenever a sheet is
supplied.

The execution report builder applies a shape closure limited to an
explicit enumerated member set — this is not a closure of every
wrong-shape valid JSON input. Exactly these are controlled shape
violations with no report written (never an uncaught
AttributeError/TypeError traceback): wrong-top-level-shape audits,
manifests, or triage inputs (non-object, or missing/wrong-typed required
top-level members); non-object entries in audit `findings`, triage
`rows`, or run-manifest `runs`; missing or wrong-typed
`extraction_summary` (object with string `status` and integer
`full_count`/`partial_count`/`failed_count`), `errors` (list), or
`file_results` (list of objects) in either audit; and a run-manifest
toolchain object that is not the exact echo of the target-manifest
toolchain object.

Residual boundary, stated honestly: canonical evidence-shape violations
outside that enumerated set can still produce an rc0 builder output
carrying the measurement-complete header claim. As of this binding,
examples verified by independent probe include audit
`verification_status` null or absent, `file_results` row
`verification_status` null or `function_verification` wrong-typed,
triage row `bucket`/`candidate_match` null or wrong-typed, and run row
`exit_code` null or `duration_seconds` wrong-typed. Such evidence is
rejected by the canonical evidence validator
(`scripts/validate_starlette_positive_control_evidence.py`) as invalid
or not-established, and the report builder does not duplicate that full
schema validation — an rc0 report is not evidence of canonical evidence
validity, and the evidence gate remains the validator, not the report.

## 8. Changelog

- 2026-12-13: narrowed to exact current behavior — the execution-report shape closure is an enumerated member set, not a closure of all wrong-shape valid JSON; canonical-invalid evidence outside that set (audit/file-result `verification_status`, triage `bucket`/`candidate_match`, run `exit_code`/`duration_seconds` wrong types) can still produce rc0 builder output and is rejected by the canonical evidence validator instead. The earlier phrasing implying a universal wrong-shape closure is withdrawn.
- 2026-12-13: updated to final exact behavior — execution-report nested member-level shape closure (audit findings entries, extraction_summary/errors/file_results member types, triage/run row object validation) controlled with no traceback and no vacuous measurement-complete report recorded.
- 2026-12-13: updated to post-hardening exact behavior — member-level nested shape closure (triage row/audit finding typed members, shared with werkzeug via the common module), exact pin-set closure (run-set equality, partial/run-level omission and unexpected entries controlled; duplicate entries exact semantics documented), and execution-report input shape closure with exact-echo verification (wrong-shape audits/manifests never produce a measurement-complete report) recorded.
- 2026-12-13: updated to post-hardening exact behavior — pinned-evidence shape closure (wrong-top-level-shape controlled violation, vacuous pin obligation refusal, triage rows shape validation) and execution-report enumeration containment (symlinked parent/final/broken/non-regular tree entries controlled, never silent digest-pin row omission) recorded.
- 2026-12-13: updated to post-hardening exact behavior — validator zero-read input closure (final/parent/broken symlink and non-regular refusal before open, absent distinct), read-once sheet byte identity, containment-closed pinned-evidence reads in validation and closeout, controlled strict-JSON/containment failures without tracebacks, and closeout adjudication-sheet sha256/byte-count pinning recorded.
- 2026-12-13: updated to post-hardening exact behavior — strict JSON float-overflow rejection and pending-row `source_lines` positive-integer constraint recorded.
- 2026-12-13: initial binding for the adjudication packet, adjudication
  sheet, and validation report family.
