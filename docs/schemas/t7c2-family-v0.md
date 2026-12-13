# Canonical layout spec — T7 C2 blinded review family v0

Status: canonical. Registry-bound in `schemas/registry.json`. One document
binding `mumei-demo.t7c2-blinded-packet/v0`,
`mumei-demo.t7c2-packets-manifest/v0`, `mumei-demo.t7c2-answer-key/v0`,
`mumei-demo.t7c2-reviewer-verdicts/v0`, and
`mumei-demo.t7c2-score-report/v0`.

This document records the current implementation exactly. It does not turn
unenforced properties into requirements, and it does not hide places where the
scorer is less strict than the distribution packager.

## 1. Validation surfaces and trust boundary

There are four distinct surfaces:

1. **Producer output construction** in `scripts/t7c2_blinded_packets.py`:
   deterministic object construction, digest pinning, canonical byte writing,
   and scoring-report generation.
2. **Closed-world pre-distribution validation** in
   `scripts/package_blinded_reviewer_distribution.py`: exact-key validation of
   packets, manifest, answer key, and the empty verdict template; exact input
   byte digest checks; reviewer-visible leakage scans; and closed input-tree
   validation. This is the only current surface that enforces the closed key
   sets for packets, manifest, answer key, and template rows.
3. **Scorer validation** in `score_reviewer_verdicts` and the `score` CLI:
   semantic validation of manifest, answer key, and completed verdict sheets
   sufficient for score computation. It is intentionally documented separately
   because it does **not** enforce exact object key sets and does **not** read
   the packet files named by the manifest.
4. **Wizard local shape validation** in `scripts/human_intake_wizard.py`:
   template-derived authoring/finish validation for completed verdict sheets.
   It enforces pristine-template immutability and several stricter row/reviewer
   rules, but its T7 validation scope is explicitly
   `local_shape_only_authoritative_validation_deferred`; it is not measurement
   authorization and does not replace scorer or packager validation.

There is no standalone validator for `mumei-demo.t7c2-score-report/v0` in the
current implementation. Its layout below is producer-output layout, not an
independently enforced acceptance contract.

None of these artifacts is a timestamped artifact family. None of the five
schemas has a timestamp field, and there is no timestamp lexical validation or
cross-artifact timestamp ordering rule. An undocumented timestamp field is
rejected by the packager's exact-key validation where that validation applies
and by wizard template-immutability validation when a pristine template is
available, but is ignored by the scorer when present as an extra key on scorer
inputs.

## 2. Blinded packet layout — `mumei-demo.t7c2-blinded-packet/v0`

Producer-generated packet top level has exactly these keys:

- `schema` — exactly `mumei-demo.t7c2-blinded-packet/v0`
- `packet_id` — blinded identifier of the form `pkt-<12 lowercase hex>`; the
  producer derives it as the first 12 lowercase hexadecimal digits of
  SHA-256 over UTF-8 bytes of `<salt>:<case_key>`
- `atom` — string
- `domain_context` — string
- `source_snippet` — string
- `before_contract` — string
- `after_contract` — string
- `failure_classification` — string
- `counterexample_summary` — string
- `strength_report` — object described below
- `allowed_verdicts` — exactly this list, in order:
  `approve_spec_change`, `reject_spec_change`, `fix_implementation`,
  `needs_more_context`
- `trust_boundary` — producer string stating that the packet is blinded
  human-review material only, with no ground-truth label, no auto-provisional
  hint, and no pre-filled approval

`strength_report` has required keys `provenance`, `strength_relation`, and
`summary`, plus optional key `z3_report`. No other keys are permitted.

- `provenance` is either `z3_compare_spec_strength` or
  `rehearsal_handwritten`.
- `summary` is reviewer-neutral text. Packager validation requires only a string;
  empty and whitespace-only strings are currently accepted.
- In a production packet (`rehearsal_only` false in the containing manifest),
  `provenance` must be `z3_compare_spec_strength`, `z3_report` must be a
  valid object, `strength_relation` must equal `z3_report.relation`, and
  `strength_relation` must be one of `monotone_strengthening`,
  `domain_narrowing_with_guard`, `equivalent`, `weakening`, or
  `incomparable`.
- In a rehearsal packet, the current packager does not validate the type or
  value of `strength_relation` beyond requiring the key to be present. This
  asymmetry is current behavior, not a recommendation.

A valid embedded `z3_report` is closed-world. It may contain only the
required keys below plus `reasons`; although `reasons` is not in the named
required-key constant, current validation also requires it to be present as a
list of strings:

- `solver_engine` — exactly `z3`
- `z3_version` — non-empty string after whitespace stripping
- `comparison_schema` — exactly `mumei-agent.spec-strength/v1`
- `relation` — one of the five strength relations listed above
- `weakening_detected`, `vacuity_detected`, `before_requires_satisfiable`,
  `after_requires_satisfiable`, `contract_satisfiable` — booleans
- `before_spec_sha256`, `after_spec_sha256`, `raw_report_sha256` — lowercase
  64-hex SHA-256 strings
- `reasons` — list of strings
- `checks` — object with exactly these ten keys, each boolean:
  `after_requires_satisfiable`, `after_contract_satisfiable`,
  `after_contract_realizable`, `before_requires_satisfiable`,
  `before_ensures_tautological`, `after_ensures_tautological`,
  `req_before_implies_after`, `req_after_implies_before`,
  `ens_after_implies_before_on_after_req`,
  `ens_before_implies_after_on_after_req`
- `interpretation_ceiling` — non-empty string after whitespace stripping

Reviewer-visible free text is spoiler-scanned case-insensitively. The exact
scan needles are `approve_spec_change`, `reject_spec_change`,
`fix_implementation`, `approve spec change`, `reject spec change`,
`fix implementation`, `expected_verdict`, `expected verdict`,
`correct verdict`, `right answer`, `negative control`, `negative-control`,
`auto_provisional`, `auto provisional`, `ground truth`, `ground-truth`,
`correct answer`, and `# bug`. The packager scans the seven packet text fields
and `strength_report.summary`; Z3 `reasons` and `interpretation_ceiling` are
scanned by the Z3 report validator. The scan is a guardrail, not proof of
neutral wording.

The packager requires exact packet keys, a string type for the seven packet
text fields (empty strings are currently accepted), a non-empty
`trust_boundary` string after whitespace stripping, equality between packet `packet_id` and the manifest
entry, the canonical packet relative path, and exact SHA-256 equality between
packet input bytes and the manifest entry digest. It validates
`trust_boundary` as non-empty text, not as the exact producer constant. It
also applies closed sensitive-key and private-string leakage scans to
reviewer-visible objects. The private-string scan is exact substring matching
over string values for the answer-key salt, each `case_key`, and each
`reference_rationale`, but only for values at least 8 characters long.
Category strings are deliberately not scanned as exact strings because packet
`failure_classification` may use overlapping domain vocabulary; the forbidden
`category` key remains structurally blocked.

Blinded packets must not contain ground truth. The exact forbidden key names
anywhere in reviewer-visible artifacts are `answer_key`, `answer-key`,
`api_key`, `auto_provisional_eligible`, `case_key`, `category`,
`c13_category`, `evidence_tier`, `expected_verdict`, `fingerprint`,
`ground_truth`, `is_negative_control`, `machine_positive_rows`, `password`,
`private_key`, `producer_triage`, `reference_rationale`, `salt`, `secret`,
`seed`, `token`, `triage`, and `verification_basis`. Keys are lowercased before
comparison. The packager also rejects keys matching the credential fragments
`api[_-]?key`, `access[_-]?key`, `password`, `private[_-]?key`, `secret`, or
`token` case-insensitively. Exact key validation is the primary control; text
scanning is defense in depth.

## 3. Packets manifest layout — `mumei-demo.t7c2-packets-manifest/v0`

Producer-generated manifest top level has these required keys, plus optional
`cohort_file_sha256`:

- `schema` — exactly `mumei-demo.t7c2-packets-manifest/v0`
- `preregistration` — exactly
  `docs/analysis/2026-12-08-oss-audit-and-human-review-t7c2-preregistration.md`
- `t7_c2_status` — exactly `not-measurable` at packet-generation time
- `cohort_source` — `builtin_rehearsal_fixture` or `external_cohort_file`
- `rehearsal_only` — boolean
- `z3_strength_reports_verified` — boolean
- `status_note` — non-empty string after whitespace stripping
- `cohort_size` — integer equal to the number of packet entries
- `minimum_required_cohort_size` — positive integer; producer value is 10
- `answer_key_sha256` — lowercase 64-hex SHA-256 string
- `packets` — non-empty list of packet entries
- `cohort_file_sha256` — optional lowercase 64-hex SHA-256 string. Generation
  from an external cohort file currently pins this digest, but the manifest
  validator treats the key as optional even for production bundles.

Each packet entry has exactly these keys:

- `packet_id` — fullmatch `pkt-[0-9a-f]{12}`
- `file` — exactly `packets/<packet_id>.json`
- `sha256` — lowercase 64-hex SHA-256 string
- `z3_strength_report_verified` — boolean

The packager enforces a closed top-level key set: no keys other than the
required keys and optional `cohort_file_sha256` are accepted. It requires
packet entries to be ordered by ascending blinded packet id, rejects duplicate
packet ids during discovery, and requires the aggregate Z3 flag to equal the
conjunction of per-entry flags when entry flags are available. It requires
`rehearsal_only=true` to use `builtin_rehearsal_fixture` and
`rehearsal_only=false` to use `external_cohort_file`. It validates
`minimum_required_cohort_size` only as a positive integer with boolean
rejected; `cohort_size` is likewise an exact non-boolean integer. It does not
itself require the value 10 or require
`cohort_size >= 10`. Unless `--allow-rehearsal` is passed, packaging refuses
a bundle whose manifest is rehearsal-only or whose aggregate Z3 flag is not
true.

The scorer is weaker and different. It checks the manifest schema literal,
`rehearsal_only is false`, `z3_strength_reports_verified is true`, that each
packet entry has a string `packet_id`, a valid lowercase digest in `sha256`,
and `z3_strength_report_verified is true`, and that packet ids are unique and
equal as a set to answer-key ids. It does not enforce exact manifest keys,
required producer keys such as `preregistration` or `status_note`,
`t7_c2_status`, entry exact keys, `file`, packet ordering, cohort size field
consistency, or the minimum cohort size field. It counts scored distinct
packets instead and requires at least 10 of those for a measured result.

Critically, the scorer does not read packet files. It therefore does not
verify that a manifest packet digest matches actual packet bytes. Exact packet
byte closure is a packager property, not a scorer property.

## 4. Answer key layout — `mumei-demo.t7c2-answer-key/v0`

The answer key is private ground truth and must remain outside the
reviewer-visible bundle for production cohorts.

Producer-generated top level has exactly these keys:

- `schema` — exactly `mumei-demo.t7c2-answer-key/v0`
- `preregistration` — same exact preregistration path as the manifest
- `cohort_source` — `builtin_rehearsal_fixture` or `external_cohort_file`
- `rehearsal_only` — boolean
- `salt` — non-empty string. For production, packager validation requires
  lowercase hexadecimal of at least 32 characters. Rehearsal salts are only
  required to be non-empty strings.
- `entries` — non-empty list of answer entries

Each answer entry has exactly these keys:

- `packet_id` — fullmatch `pkt-[0-9a-f]{12}`, unique within the answer key
- `case_key` — fullmatch `[A-Za-z0-9][A-Za-z0-9_.-]{0,127}`
- `category` — non-empty string after whitespace stripping. The three pre-registered categories are
  `missing_assumption`, `weakening`, and `implementation_bug`, but the answer
  key shape validator permits additional non-empty category labels.
- `expected_verdict` — one of `approve_spec_change`, `reject_spec_change`,
  `fix_implementation`
- `auto_provisional_eligible` — boolean
- `reference_rationale` — non-empty string after whitespace stripping

The packager enforces exact root and entry key sets, the lexicals above,
equality of `rehearsal_only` and `cohort_source` with the manifest, exact
answer-key packet coverage and ordering matching the manifest packet list,
and exact SHA-256 equality between the answer-key input bytes and manifest
`answer_key_sha256`. Byte reformatting of the answer key invalidates that
binding unless the manifest pin is deliberately changed to the new bytes.

The scorer again validates less structure. It requires the schema literal,
`rehearsal_only is false`, entries to be a list, each object entry with a
non-empty string packet id to have a non-empty string category and valid
expected verdict, and duplicate packet ids to be absent. It requires exact
input answer-key bytes to match the manifest pin when invoked through the CLI
or when explicit byte digests are supplied. When a library caller omits the
answer-key digest (or supplies an empty string), the scorer instead compares
the manifest pin with the digest of the canonical re-encoding of the parsed
answer-key object; noncanonical input bytes are invisible in that mode. It
does not require or use `preregistration`, `cohort_source`, `salt`,
`case_key`, `auto_provisional_eligible`, `reference_rationale`, exact entry
keys, or entry ordering. Extra keys are ignored by the scorer. A non-string
or empty category is a validation problem, but the implementation continues
into aggregation afterward; unhashable category values such as lists or
objects can therefore raise an uncaught `TypeError` before any report is
returned. This is exact current behavior, not a schema guarantee.

`auto_provisional_eligible` is private reference metadata only. It is not a
score input, does not alter agreement, and must never appear in
reviewer-visible packets.

## 5. Reviewer verdict sheet layout — `mumei-demo.t7c2-reviewer-verdicts/v0`

The same schema is used for the generated empty template and completed human
verdict sheets, but current validation differs by surface.

Producer-generated empty template top level has exactly these keys:

- `schema` — exactly `mumei-demo.t7c2-reviewer-verdicts/v0`
- `preregistration` — same exact preregistration path as the manifest
- `reviewer_id` — empty string in the template
- `reviewer_is_independent_human` — `false` in the template
- `not_packet_author_attestation` — `false` in the template
- `verdicts` — list of rows in exactly the same packet order as the manifest

Each template row has exactly these keys:

- `packet_id` — manifest packet id
- `verdict` — empty string in the template
- `duration_seconds` — `null` in the template
- `rationale` — empty string in the template
- `external_reference` — `null` in the template

The packager validates only this empty template state: exact root and row key
sets, no pre-filled reviewer id, no pre-filled attestations, and no pre-filled
verdict, duration, rationale, or external reference. It requires template row
coverage and order to match the manifest exactly.

The scorer validates completed sheets for scoring. It requires the schema
literal and a non-empty reviewer id after whitespace stripping. The reviewer
id is rejected when its lowercase alphanumeric tokens include any of `ai`,
`auto`, `bot`, `claude`, `devin`, `gpt`, `llm`, `model`, or `synthetic`.
The same stripped reviewer id may be accepted only once. Both attestations
must be exactly boolean `true`; integer `1` and other truthy values are not
accepted.

The scorer does not enforce exact root or row key sets, does not require
`preregistration`, and ignores `external_reference` entirely. A row is treated
as an untouched template blank when `verdict == ""`,
`duration_seconds is null`, and `rationale == ""`; this test does not inspect
`external_reference` or extra keys. Blank rows are ignored so split-cohort
review sheets can omit unassigned packets.

The scorer requires `verdicts` to be a non-empty list. A non-object row makes
the sheet invalid even if other rows are valid.

For every nonblank row, the scorer requires:

- `packet_id` already present in the answer key
- no duplicate filled verdict for the same packet in the same sheet
- `verdict` one of `approve_spec_change`, `reject_spec_change`,
  `fix_implementation`, `needs_more_context`
- `duration_seconds` an int or float, not boolean, finite, and at least zero
- `rationale` a string that is non-empty after whitespace stripping

Any nonblank-row violation invalidates the entire sheet; invalid rows are not
individually dropped while accepting the rest of that sheet. A sheet with no
filled valid rows is invalid. Invalid sheets are excluded from
`reviewer_count`, score aggregation, and `digest_pins.verdict_sheets`. A valid
sheet need not cover the
whole cohort by itself; aggregate coverage across all valid sheets must cover
every manifest packet, reach at least 10 distinct scored packets, and include
all three pre-registered categories. The current scorer requires at least one
valid sheet, not two or more. One valid sheet covering the cohort can
therefore produce `t7_c2_status == "measured"` if all other checks pass.

A completed template-derived sheet uses the same root and row keys as the
empty template. The wizard's mutable paths are exactly root `reviewer_id`,
`reviewer_is_independent_human`, `not_packet_author_attestation`, and row
`verdict`, `duration_seconds`, `rationale`, and `external_reference`. When the
pristine template object is available, every other key/value, the row list
length, row order, packet ids, schema, and preregistration path must remain
exactly equal to the template; added or missing immutable keys are validation
problems. If no template object is supplied to the validation function, this
immutability check is absent. Wizard T7 validation is local shape validation
only and is labelled `local_shape_only_authoritative_validation_deferred`.

The wizard is stricter than the scorer in several exact ways:

- wizard reviewer ids must be non-empty strings with no leading/trailing
  whitespace; the scorer strips whitespace and can therefore accept a padded
  reviewer id that the wizard rejects. Both surfaces apply the same lowercase
  alphanumeric synthetic-token guardrail listed above.
- wizard `external_reference` must be null or a non-empty string for answered
  rows; the scorer ignores the field entirely.
- the wizard treats a row with empty verdict but non-null duration, non-empty
  rationale, or non-null external reference as a partially filled blank row.
  The scorer's blank-row test ignores external reference and extra keys, so a
  row differing only by non-null external reference is still blank to the
  scorer but invalid to the wizard.
- the wizard requires answered-row rationale to be a non-empty string but
  does not whitespace-strip it; a whitespace-only rationale passes wizard
  shape validation while the scorer rejects it.
- wizard row validation assumes each row is an object after any template
  immutability problem has been appended. A non-object row can therefore
  escape as an uncaught attribute error, unlike the scorer's controlled
  non-object-row problem.

Wizard validation does not compare verdict packet ids against the private
answer key and does not establish measurement coverage. Those remain scorer
checks.

The CLI pins the exact input bytes of every verdict sheet in the score report.
Library callers can pass explicit digests; if they omit them, the scorer falls
back to the digest of the canonical re-encoding of the sheet object. In default
mode no external provenance binding is checked for a sheet digest. The opt-in
strict mode (`--sheet-provenance`) verifies the byte-exact binding of each
sheet's exact input bytes against a sealed I1 session before scoring, as
specified at the end of section 6.

## 6. Score report layout — `mumei-demo.t7c2-score-report/v0`

Producer-generated score report top level has exactly these keys:

- `schema` — exactly `mumei-demo.t7c2-score-report/v0`
- `preregistration` — same exact preregistration path as the manifest
- `t7_c2_status` — `measured` exactly when `problems` is empty, otherwise
  `not-measurable`
- `problems` — list of human-readable validation/coverage problem strings
- `digest_pins` — object described below
- `reviewer_count` — number of valid accepted sheets
- `scored_packet_count` — number of distinct packet ids scored
- `total_judgments` — number of filled valid rows across valid sheets
- `overall_agreement_rate` — `agreed / total_judgments` rounded to 4 decimal
  places, or `null` when no judgments exist
- `needs_more_context_rate` — `needs_more_context / total_judgments` rounded
  to 4 decimal places, or `null` when no judgments exist
- `duration_seconds` — object with `median` and `p90`, each rounded to 2
  decimal places or `null` when no durations exist; p90 is linearly
  interpolated over sorted durations
- `per_category` — object keyed by category name. Each value has integer
  `total`, `agreed`, and `needs_more_context` counts plus
  `agreement_rate` rounded to 4 decimal places or `null` for zero total.
  Required categories are preinitialized; additional scored categories appear
  dynamically in sorted order.
- `inter_rater_agreement` — list of pairwise reviewer comparison objects with
  `reviewer_a`, `reviewer_b`, `shared_packets`, `raw_agreement` rounded to 4
  places, and `cohens_kappa` rounded to 4 places or `null` when undefined
- `provenance_binding` — object with exactly the keys `mode`,
  `verdict_artifact_sha256s`, and `boundary`. `mode` is `unbound` in default
  mode and `strict` when strict provenance binding is in effect.
  `verdict_artifact_sha256s` is the list of sha256 digests of the canonical
  byte encoding of each sheet's provenance verdict object, in `--verdicts`
  order; it is empty in unbound mode. `boundary` is the exact boundary string
  shared with the provenance verifier: the verdict is channel attribution and
  process evidence only, never proof of humanity, independence, verdict truth,
  approval, correctness, adequacy, or production acceptance
- `execution_binding` — present only for plan-bound execution, as specified
  in [Scored-sheet evaluation plan](scored-sheet-evaluation-plan-v0.md#score-execution)

`digest_pins` contains:

- `manifest_sha256` — exact input bytes digest for the CLI, explicit caller
  digest, or canonical object fallback digest in library use
- `answer_key_sha256` — same digest-source rule as the manifest
- `verdict_sheets` — list of `{reviewer_id, sha256}` objects for valid sheets
  only
- `cohort_file_sha256` — copied from the manifest when present as a string

`needs_more_context` counts in the total-judgment denominator but is not an
agreement with any expected verdict. It therefore lowers
`overall_agreement_rate` while also appearing in `needs_more_context_rate`; it
is never treated as approval, rejection, or machine corroboration.

`measured` means only that the scorer found no validation or coverage problem
under the rules above. It is not proof that the reviewer was human,
independent, or not the packet author. Those are sheet self-attestation bits;
in default mode the scorer does not verify I1 provenance, channel evidence,
identity, or independence, and does not require I1 provenance at all. This is
current behavior and must not be hidden: the schema boundary prevents machine
outputs and `auto_provisional` labels from being scored as judgment rows, but
it does not by itself establish human origin or production acceptance.

The opt-in strict mode (`--sheet-provenance SHEET=DIR`, repeated once per
verdict sheet) changes admission, not judgment meaning. Each sheet path must
pair by exact string equality with one sealed I1 session directory, and every
sheet's exact input bytes must verify as byte-identical to the session's sealed
terminal sheet with an intact provenance chain. Verification happens before any
scoring or output write: when any sheet is unbound the scorer exits nonzero
with an operator error and writes no report at all (no write-then-delete).
Even a fully bound strict report is channel attribution and process evidence
only — it never establishes humanity, independence, verdict truth, approval,
correctness, adequacy, or production acceptance, and it never promotes any
output to `auto_provisional` or production acceptance.

## 7. Scored-artifact boundary

Only a `mumei-demo.t7c2-reviewer-verdicts/v0` sheet is a scored judgment
artifact in this workflow. Machine output, Z3 comparison results, automated
failure classifications, and `auto_provisional_eligible` metadata are inputs
or private reference metadata, never scored human approval. A score report is
a derived measurement artifact, not a judgment sheet. Nothing in this family
promotes automated candidates to production acceptance or human approval.

## 8. Encoding, strict JSON, Unicode, and byte identity

Producer canonical bytes are UTF-8 JSON produced with keys sorted,
`ensure_ascii=false`, two-space indentation, and one trailing newline. The
generator writes packets, manifest, empty template, answer key, built cohort,
and score report in that form.

Canonical encoding is producer-write behavior, not a validation acceptance
requirement. The packager parses strict JSON and compares exact input bytes
against digest pins, but it does not require those bytes to be the producer
canonical serialization if the corresponding pin matches the actual bytes.
Completed verdict sheets likewise may use noncanonical strict JSON formatting;
the CLI pins their exact input bytes rather than reformatting them.

The T7 scorer and packager strict JSON loaders reject duplicate object keys
and the nonstandard constants `NaN`, `Infinity`, and `-Infinity`. The scorer
loader additionally installs a `parse_float` overflow rejection hook: numeric
literals such as `1e999` are valid JSON tokens but are rejected as parser
errors rather than parsing to non-finite Python floats. The packager loader
does not install the hook, and such literals currently parse to non-finite
Python floats there.
Downstream typed numeric validation rejects non-finite `duration_seconds`, and
exact integer fields reject non-integers, but those transport parsers are not
numeric-range schemas. Integer literals parse as arbitrary-precision Python
integers only up to Python's default integer-string digit limit (currently
4300 digits); literals beyond that limit are parser errors. A duration integer
large enough to overflow float conversion (for example a 310-digit integer)
can escape validation as an uncaught `OverflowError` in the scorer rather than
a controlled problem string. Wizard duration shape validation uses the same
`math.isfinite` conversion path and has the same oversized-integer hazard.
This is exact current behavior, not a schema guarantee.

The scorer transport parser returns arbitrary JSON values, not only objects.
`score_reviewer_verdicts` then assumes manifest and answer-key roots are
objects before semantic validation; a syntactically valid array or scalar root
can therefore escape as an uncaught attribute error rather than a controlled
problem string. A non-object verdict sheet is handled as a validation problem.
This asymmetry is exact current behavior.

The wizard uses the stricter `human_intake` JSON loader for closed artifact
reads. That loader also rejects duplicate keys and nonstandard constants, and
additionally rejects a floating literal that overflows to non-finite infinity
(`1e999`). It likewise uses Python's integer parser limit for very large
integer literals.

The packager rejects any lone Unicode surrogate anywhere in a parsed input
object, including keys. The scorer's loader does not reject lone surrogates,
and the wizard's strict loader does not reject them at parse time either.
A lone surrogate in a field copied into canonical output generation can
therefore make UTF-8 rendering fail with `UnicodeEncodeError` rather than
produce a controlled validation problem. For the scorer this is directly
observable when a surrogate-containing reviewer id is copied into report digest
pins. This is exact current behavior, not a schema guarantee.

All SHA-256 values documented as digests are lowercase 64-character hex.
Digest equality is byte equality, not semantic JSON equality. In particular,
compact byte reformatting of an answer key breaks the generated manifest pin
even when the parsed object is unchanged.

## 9. Write and containment boundary

Bundle generation is intentionally regenerable. Packet, manifest, and empty
template writes use atomic replace with symlink target/parent refusal and no
silent partial target; they are not write-once artifacts. Before regeneration,
every existing `pkt-*.json` regular file or symlink in the packet directory is
unlinked, whether or not the writer can prove it was generator-created; the
symlink victim itself is not opened or modified. Non-`pkt-*` JSON files in the
packet directory cause refusal rather than silent distribution, while other
non-JSON files such as reviewer notes are left untouched. The answer key and
built cohort are private regenerable outputs using atomic replace with
owner-only `0600` mode. Production answer-key output must be an
explicit path outside the reviewer bundle. The `generate` CLI additionally
requires that path to be distinct from the external cohort input file; the
core writer does not know the cohort input path and therefore enforces only
the explicit outside-bundle separation itself. In default mode score report output uses
atomic replace and refuses to overwrite any input JSON path. In strict
provenance-binding mode the score report is instead write-once-or-identical
evidence: a differing pre-existing output is never overwritten (the scorer
exits nonzero with an operator error and no bytes are written), only a
byte-identical pre-existing output is tolerated, and symlink output paths or
symlinked parent components are refused rather than followed. Once artifacts
are distributed or pinned, immutability is enforced by digest binding, not by
write-once generation.

Wizard `finish` writes the completed canonical draft sheet as private atomic
replace with owner-only `0600` mode. The draft is regenerable rather than
write-once, but a failed write prints no success digest; the wizard state pins
the draft digest and byte count, and confirmation re-reads the exact bytes
under closed-read validation before accepting a user-supplied digest. The
canonical sheet byte count must be in the inclusive range 1..1,048,576 bytes;
larger sheets fail honestly rather than being split or compressed.

The score CLI reads manifest, answer-key, and verdict-sheet inputs with
ordinary filesystem reads after user-home expansion. It is not a closed
input-tree reader: it follows symlinks, accepts non-JSON object shapes until
semantic validation, and has no input byte-size cap or zero-byte contamination
closure. Non-regular inputs have ordinary OS read semantics; a FIFO can block.
A read/decode/strict-JSON failure exits nonzero with an operator error and
writes no report.

The distribution packager reads regular files only, rejects symlink inputs,
applies its configured maximum input size (default 1,000,000 bytes per file),
and scans the input tree as a closed artifact set. It never includes private
answer-key bytes in the reviewer archive.

## 10. Changelog

- 2026-12-13: initial binding for the blinded review packet, manifest, answer
  key, verdict sheet, and score report family.
- 2026-12-13: document the opt-in strict provenance-binding mode — the
  additive `provenance_binding` report key in both modes, the strict-mode
  admission closure and write-once-or-identical output semantics, and the
  scorer loader's overflow rejection hook (the packager loader unchanged).
