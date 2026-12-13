# Canonical layout spec — human intake artifact family (`/v0`)

Status: canonical. Registry-bound in `schemas/registry.json`.

Covers exactly these schema strings:

- `mumei-demo.human-intake-challenge/v0`
- `mumei-demo.human-intake-capture/v0`
- `mumei-demo.human-intake-validation/v0`
- `mumei-demo.human-intake-provenance/v0`
- `mumei-demo.human-intake-attestation/v0`
- `mumei-demo.human-intake-attestation/v1`
- `mumei-demo.human-intake-answer-transcript/v0`
- `mumei-demo.human-intake-channel-evidence/v0`
- `mumei-demo.human-intake-channel-capture-link/v0`

This document is exact documentation of current validator behavior
(`scripts/human_intake.py` for the I1 artifact types,
`scripts/human_intake_channel.py` for the I3 channel artifact types, and
`scripts/human_intake_completion.py` for answer transcripts). It
is not a normative change: anything written here that the validators do not
enforce is a documentation defect, and anything the validators enforce that
is missing here is a documentation defect. Where producer-write layout is
stricter than validation acceptance, this document labels that distinction
explicitly instead of treating producer behavior as validator enforcement.

## 1. Shared encoding, scalar formats, and vocabulary

### 1.1 Canonical byte encoding

Producer-written artifact files in this family use the I1 canonical encoding:
UTF-8 JSON, insertion key order, two-space indentation, LF line endings, one
final LF (`json.dumps(obj, indent=2, ensure_ascii=False) + "\n"`). This is
producer-write layout, not a validation acceptance requirement. The artifact
validators strictly parse the submitted bytes but do not re-serialize the
object or compare those bytes with the canonical encoding; compact or
differently formatted strict-JSON artifact bytes can validate with zero
problems. In particular, an attestation raw object captured as content is
validated as a parsed object, not as canonical bytes, although the optional
`present` draft is emitted canonically.

Artifact bytes and GitHub extraction transport transcripts are loaded with
the strict JSON parser, which rejects duplicate object keys, non-finite constants, and
numeric literals overflowing float range (`1e999` is never silently coerced
to infinity).

### 1.2 Scalar formats

- sha256 digest fields: exactly 64 lowercase hex characters.
- `intake_session_id` / `challenge_nonce`: exactly 32 lowercase hex characters.
- timestamps: strict real-calendar UTC, `YYYY-MM-DDTHH:MM:SS[.fraction]Z`;
  when a validation time is supplied (the CLI and session machinery supply
  the current time), validators reject timestamps in the future relative to
  that validation time.
- `privacy_class`: exactly the string `private` in the challenge, capture,
  validation, provenance, channel-evidence, and channel-capture-link artifact
  types. The attestation object has no `privacy_class` key.

### 1.3 Closed enums

- `workflow`: `track-a`, `t7c2`, `starlette-positive-control`, `werkzeug-positive-control`, `release-decision`
- `sheet_kind`: `blinded-verdicts`, `finding-adjudications`, `reviewer-verdicts`, `positive-control-adjudication`, `release-decision`
- `review_stage`: `blinded`, `unblinded-adjudication`, `single-stage`
- `channel`: `manual-terminal`, `private-file`, `devin-chat`, `github-issue-comment`, `github-pr-comment`, `ai-agent-relay`, `other-documented`
- `capture_method`: `direct-entry`, `copy-paste-human`, `file-receive`, `platform-export`, `manual-transcription`, `agent-transcription`
- `evidence_strength`: `direct-human-terminal`, `platform-account-observed`, `agent-relayed-assertion`, `weak-claimed`, `unknown`
- `mediator_type`: `none`, `human-transcriber`, `ai-agent`, `tool-assisted`
- `terminal_state`: `sealed`, `validation_failed`, `rejected_ineligible`, `quarantined`
- `purpose`: `judgment-answer`, `attestation`
- `outcome` (validation artifact): `valid`, `invalid`, `not_established`
- `retrieval_method` (I3): `operator-file`, `operator-stdin`, `manual-export`, `agent-export`, `github-api`, `other-documented`
- `extraction_rule` (I3): `operator-verbatim`, `identity`, `github-comment-body-json-string-v0`

### 1.4 Exact boundary strings

I1 challenge, capture, validation, and provenance artifacts carry `boundary`
exactly (the attestation object has no `boundary` key):

> human intake provenance only — channel attribution and process evidence, never proof of humanity, independence, verdict truth, approval, correctness, adequacy, or production acceptance

I3 channel artifacts carry `boundary` exactly:

> channel intake provenance only — transport attribution and byte lineage, never proof of humanity, independence, verdict truth, approval, correctness, adequacy, or production acceptance

### 1.5 Reviewer pseudonym guardrail

`reviewer_pseudonym` in the challenge is a non-empty string without
leading/trailing whitespace; when split into lowercase alphanumeric tokens
on non-alphanumeric characters, no token may be one of the
automated/synthetic guardrail tokens (`ai`, `auto`, `bot`, `claude`,
`devin`, `gpt`, `llm`, `model`, `synthetic`). In provenance and attestation
objects the same field is only required to be a non-empty string; the
whitespace/token guard is not reapplied there. I1 captures and I3 channel
evidence instead carry `claimed_reviewer_pseudonym` inside `channel_actor`.

### 1.6 Shared sub-objects

`channel_actor` (exact keys `claimed_reviewer_pseudonym`, `platform_actor`,
`evidence_strength`, `notes`): claimed pseudonym non-empty string;
`platform_actor` string or null; `evidence_strength` closed enum; `notes`
string (may be empty).

`mediation` (exact keys `mediated`, `mediator_type`, `mediator_identity`,
`mediation_description`): `mediated` boolean; unmediated requires
`mediator_type` exactly `none` with empty identity and description; mediated
requires non-`none` type with non-empty identity and description.

## 2. `mumei-demo.human-intake-challenge/v0`

Written by `scripts/human_intake.py init` as `challenge.json` inside the
intake session directory. Exact keys: `schema`, `intake_session_id`,
`workflow`, `sheet_kind`, `review_stage`, `reviewer_pseudonym`,
`cohort_binding_sha256`, `challenge_nonce`, `prior_stage_provenance_sha256`,
`issued_at_utc`, `privacy_class`, `boundary`.

- `cohort_binding_sha256` sha256; `challenge_nonce` 32-hex;
  `prior_stage_provenance_sha256` sha256 or null.
- workflow/stage/kind compatibility is exact: track-a blinded pairs only with
  `blinded-verdicts` and requires null prior; track-a `unblinded-adjudication`
  pairs only with `finding-adjudications` and requires non-null prior; `t7c2`
  requires `single-stage` + `reviewer-verdicts`; the positive-control
  workflows require `single-stage` + `positive-control-adjudication`.
  The `release-decision` workflow requires `single-stage` + `release-decision`.
  `single-stage` always requires null prior.
- `issued_at_utc` strict timestamp, not in the future.

## 3. `mumei-demo.human-intake-capture/v0`

Written by `scripts/human_intake.py capture` (or recorded through the I3
channel link path) as `capture-NNNNNN.json` (minimum-six-digit zero-padded
positive index) inside the session directory. Exact keys: `schema`, `intake_session_id`,
`capture_index`, `purpose`, `channel`, `raw_content_base64`,
`raw_content_sha256`, `raw_content_byte_count`, `captured_at_utc`,
`capture_method`, `channel_actor`, `challenge_nonce`, `mediation`,
`privacy_class`, `boundary`.

- `capture_index` integer ≥ 1 (boolean rejected).
- `raw_content_base64` non-empty whitespace-free standard base64; decoded
  size within 1..1048576 bytes; `raw_content_sha256` is the exact digest of
  the decoded bytes and `raw_content_byte_count` the exact decoded length.
- `channel_actor` / `mediation` per §1.6; `captured_at_utc` strict, not future.
- `ai-agent-relay` channel requires mediated ai-agent mediation.
  `other-documented` channel requires non-empty actor notes or mediation
  description.

## 4. `mumei-demo.human-intake-validation/v0`

Written by `scripts/human_intake.py record-validation` as
`validation-NNNNNN.json` (minimum-six-digit zero-padded positive index)
inside the session directory. Exact keys: `schema`,
`intake_session_id`, `validation_index`, `subject_kind`, `subject_sha256`,
`validator_name`, `validator_script_sha256`, `validator_report_sha256`,
`outcome`, `problems`, `validated_at_utc`, `privacy_class`, `boundary`.

- `validation_index` integer ≥ 1; `subject_kind` exactly `canonical-sheet`.
- `subject_sha256` / `validator_report_sha256` sha256;
  `validator_script_sha256` sha256 or null.
- `validator_name` non-empty string; `problems` list of strings;
  outcome `valid` requires exactly empty `problems`.
- `validated_at_utc` strict, not future.

## 5. `mumei-demo.human-intake-provenance/v0`

Written by `scripts/human_intake.py seal` or `quarantine` as
`provenance.json` inside the session directory. Exact keys: `schema`,
`intake_session_id`, `workflow`, `sheet_kind`, `review_stage`,
`reviewer_pseudonym`, `cohort_binding_sha256`, `challenge_artifact_sha256`,
`answer_capture_artifact_sha256s`, `selected_answer_capture_sha256`,
`canonical_sheet_sha256`, `canonical_sheet_byte_count`,
`validation_artifact_sha256s`, `attestation_capture_artifact_sha256`,
`terminal_state`, `terminal_at_utc`, `terminal_reason`, `privacy_class`,
`boundary`.

- `answer_capture_artifact_sha256s` / `validation_artifact_sha256s` lists of
  sha256 (possibly empty in non-sealed states);
  `selected_answer_capture_sha256` / `canonical_sheet_sha256` /
  `attestation_capture_artifact_sha256` sha256 or null;
  `canonical_sheet_byte_count` positive integer or null.
- `terminal_state` composition rules are exact: `sealed` requires non-null
  sheet digest and byte count, non-null selected answer capture that is a
  member of the answer capture digest list, non-null attestation capture,
  at least one answer capture digest, at least one validation digest, and
  exactly empty `terminal_reason`. Non-sealed states require non-empty
  `terminal_reason`; `rejected_ineligible` requires null selected capture,
  sheet digest, byte count, and attestation capture; `validation_failed`
  requires null attestation capture.
- `terminal_at_utc` strict, not future.

## 6. `mumei-demo.human-intake-attestation/v0`

The attestation enters the evidence chain as the exact raw JSON object
captured as the `raw_content` of an attestation-purpose capture
(`mumei-demo.human-intake-capture/v0`). In addition, the `present` command
of the intake machinery emits a fully populated attestation object — all six
keys with `completion_declaration` already true — as canonical bytes to an
optional operator-chosen output path (write-once, private); whether that
emitted object is the one captured is not enforced by the schema validators.
Exact keys: `schema`, `reviewer_pseudonym`, `challenge_nonce`,
`canonical_sheet_sha256`, `declaration`, `completion_declaration`.

- `reviewer_pseudonym` non-empty string; `challenge_nonce` 32-hex;
  `canonical_sheet_sha256` sha256.
- `declaration` exactly: `I am the human reviewer named here; I independently made the judgments in the identified sheet; I attest the displayed sheet digest and challenge nonce; machine output did not decide for me.`
- `completion_declaration` exactly boolean true.

### 6.1 Validation-bound attestation (`/v1`)

The completion command records the exact respondent statement inside the
attestation-purpose I1 capture. Exact keys: `schema`, `reviewer_pseudonym`,
`challenge_nonce`, `canonical_sheet_sha256`, `validation_sha256`,
`validation_outcome`, `self_declared_role`, `self_declared_independence`,
`statement`. The pseudonym follows the challenge rules. The nonce is
32 lowercase hex characters; both digests are SHA-256 (64 lowercase hex).
The validation outcome is exactly `valid`; the validation digest hashes the
exact I1 validation artifact, not just the report.

The statement has the exact form
`Attest <sheet_sha256> <nonce> <validation_sha256> as <role>; independence=<independence>`.
Role is `reviewer` or `adjudicator`; independence is `declared` or
`not-declared`. These values are self-declared metadata, not a finding
about identity or independence. The statement acknowledges intake evidence,
not approval, production acceptance or correctness.

I1 `present --validation-index` displays the binding and statement format
but does not write or capture an attestation. I1 `seal` requires that the
selected validation match the attestation's validation digest, subject,
and outcome. Status and provenance verification recheck that binding.
Legacy `/v0` attestations remain supported and do not bind a validation
artifact digest.

### 6.2 Answer transcript (`/v0`)

Exact keys: `schema`, `question_set_sha256`, `generated_at_utc`, `answers`.
The digest hashes a canonical binding object with, in order,
`challenge_sha256`, `cohort_binding_sha256`, `question_plan_version`,
and `question_driver_sha256` (the exact wizard source bytes). The cohort
binding in turn pins the workflow, stage, template and reviewer input bytes.
The transcript is specific to that challenge and question implementation.
The strict UTC production timestamp is at or after issuance and no later
than replay; timestamp-sensitive sheets use it as their generation time.

`answers` is an ordered array with one object per active question, with
exact keys `question_id` and `answer`. Both are strings; the latter is the
wizard's lexical input, e.g. `"true"` for a boolean. Conditional questions
are derived only from earlier explicit answers. Prefixes are accepted to
request the next question, but preparation refuses unknown, duplicate,
out-of-order or missing answers. The fixed workflow validator runs before
completion records validation and presents the digest. This adapter does
not consume refinement decisions or external validator reports. See the
[operator runbook](../human-intake-completion-runbook.md).

## 7. `mumei-demo.human-intake-channel-evidence/v0`

Written by `scripts/human_intake_channel.py` as
`channel-evidence-NNNNNN.json` (zero-padded index matching the schema index)
inside the session directory. Exact keys: `schema`, `intake_session_id`,
`channel_evidence_index`, `purpose`, `channel`, `capture_method`,
`challenge_nonce`, `content_base64`, `content_sha256`,
`content_byte_count`, `acquired_at_utc`, `source`, `channel_actor`,
`mediation`, `transport_transcript`, `privacy_class`, `boundary`.

- `channel_evidence_index` integer within 1..999999 (boolean rejected).
- `content_base64` non-empty whitespace-free standard base64; decoded size
  within 1..1048576 bytes; `content_sha256` exact digest of decoded bytes;
  `content_byte_count` exact decoded length.
- `source` exact keys `retrieval_method`, `channel_locator`,
  `platform_object_id`: retrieval closed enum, locator string, object id
  string or null.
- `transport_transcript` exact keys `transcript_base64`, `transcript_sha256`,
  `transcript_byte_count`, `extraction_rule`: the three payload fields are
  all null or all non-null; non-null transcript decodes within 1..4194304
  bytes with exact digest/count binding. `operator-verbatim` requires null
  transcript; `identity` and `github-comment-body-json-string-v0` require
  non-null transcript. Under `identity` the decoded content bytes must equal
  the transcript bytes.

  Under `github-comment-body-json-string-v0` the transcript bytes are parsed
  with the strict JSON parser (malformed/non-UTF-8 JSON, duplicate object
  keys, non-finite constants, and overflowing float literals reject the
  extraction). The parsed transport value must be an object with a string
  `body` and an integer `id` within 1..9223372036854775807 (boolean
  rejected); other transcript keys are not
  exact-key restricted. The `body` string must have an exact UTF-8 encoding:
  an unpaired/lone surrogate escape or any other unencodable string makes the
  transcript invalid, and the exact encoded bytes must equal the content
  bytes. Valid extraction always produces decimal `platform_object_id`
  metadata from `id`; validation requires `source.platform_object_id` to be
  exactly that non-null decimal string, so null and mismatched source object
  ids both reject. If `html_url` is present as a string, a non-empty
  `source.channel_locator` must equal it exactly; an empty locator is
  accepted. A missing or non-string `html_url` carries no locator consistency
  requirement. If `user` is an object with string `login` and
  `channel_actor.platform_actor` is non-null, the two strings must match
  exactly; a missing/non-string login or a null actor platform string carries
  no login consistency requirement.
- `ai-agent-relay` requires mediated ai-agent mediation, `agent-transcription`
  capture method, and `agent-relayed-assertion` evidence strength.
  `other-documented` channel or retrieval requires non-empty actor notes or
  mediation description.
- `acquired_at_utc` strict, not future; session binding (when a challenge is
  present) requires exact intake session id, challenge nonce, claimed
  reviewer equality, and acquisition not predating challenge issuance.

## 8. `mumei-demo.human-intake-channel-capture-link/v0`

Written by `scripts/human_intake_channel.py` as
`channel-capture-link-NNNNNN.json` inside the session directory. Exact keys:
`schema`, `intake_session_id`, `link_index`, `channel_evidence_sha256`,
`capture_artifact_sha256`, `purpose`, `channel`, `content_sha256`,
`content_byte_count`, `linked_at_utc`, `privacy_class`, `boundary`.

- `link_index` integer within 1..999999; the three digest fields sha256;
  `content_byte_count` positive integer; `linked_at_utc` strict, not future.
- Schema validity alone is not sufficient for a valid evidence/capture/link
  triple. The link validator additionally enforces all of these
  cross-artifact relations:
  1. the referenced channel evidence is valid in the challenge context
     (including exact session id/challenge nonce, claimed reviewer equality,
     and acquisition time not before challenge issuance), the referenced
     capture is valid, and the capture satisfies the normal challenge binding
     (exact session id/challenge nonce, claimed reviewer equality, and
     capture time not before challenge issuance);
  2. evidence and challenge have exact equal `intake_session_id` and
     `challenge_nonce`;
  3. evidence and capture have exact equal `intake_session_id`,
     `challenge_nonce`, `purpose`, `channel`, `capture_method`, content
     digest/byte count, complete `channel_actor` object, and complete
     `mediation` object (`raw_content_sha256`/`raw_content_byte_count` in the
     capture correspond exactly to `content_sha256`/`content_byte_count` in
     the evidence);
  4. link and evidence have exact equal `intake_session_id`, `purpose`,
     `channel`, `content_sha256`, and `content_byte_count`;
  5. when the referenced entries carry artifact byte digests (as the scan
     and link machinery entries do), `channel_evidence_sha256` must be the
     digest of the referenced evidence artifact bytes and
     `capture_artifact_sha256` must be the digest of the referenced capture
     artifact bytes;
  6. timestamp ordering is `acquired_at_utc <= captured_at_utc <=
     linked_at_utc` (equality is allowed; reversal rejects).
- The channel scan additionally enforces these relations over the channel
  artifacts it loads: duplicate schema indexes among otherwise valid evidence
  artifacts or among otherwise valid link artifacts are contamination; more
  than one otherwise valid attestation-purpose evidence artifact is
  contamination; two distinct valid link artifacts may not reference the same
  evidence artifact digest or the same capture artifact digest. A valid link
  whose referenced channel evidence artifact is absent or invalid is
  contamination. A valid link whose referenced capture artifact is absent or
  invalid is likewise contamination; this check is unconditional, so when the
  scan is run without capture entries every valid link is contamination —
  scan-time capture closure requires callers (as mutation-state loading does)
  to supply the capture entries. The scan does not require every evidence or
  capture artifact to be linked.
- The link therefore is not digest-only metadata. It records byte lineage
  only and never upgrades transport attribution into judgment validity.

## 9. Write containment boundary

Artifacts of this family are evidence-grade writes: new artifact writes use
private mode 0600 and write-once-or-identical semantics inside the intake
session directory — never overwritten with different bytes, never following
symlinks, never writing outside the session directory. A pre-existing
byte-identical regular-file occupant is accepted as identical without mode
repair or audit; the private-mode guarantee describes bytes newly created by
the producer, not pre-existing occupants. Producer-written indexed artifacts
carry their schema index using minimum-six-digit zero-padded formatting.
The I3 schemas cap indexes at 999999, so their producer-written filenames are
exactly six digits; I1 writer formatting can exceed six digits only after
index 999999. Filename enforcement is not uniform across the family: the I3
channel scan refuses malformed channel filenames and filename/schema-index
mismatches, while the I1 artifact validators validate object content
independently of the filename and do not enforce filename/schema-index
equality. The one path-shape exception is the `present`-command attestation
draft (§6), whose output path is operator-chosen and may be absolute; it
keeps the same write-once,
private, symlink-refusing write discipline. The artifacts are producer-side
process evidence: even a fully sealed provenance chain establishes channel
attribution and process evidence only — never proof of humanity,
independence, verdict truth, approval, correctness, adequacy, or production
acceptance.

### Changelog

- 2026-12-13: initial canonical spec
