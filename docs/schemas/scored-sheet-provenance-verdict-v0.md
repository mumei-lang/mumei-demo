# Canonical layout spec — scored-sheet provenance verdict v0

Status: canonical. Registry-bound in `schemas/registry.json`. This document
binds exactly one schema literal, `mumei-demo.scored-sheet-provenance-verdict/v0`,
to the current behavior of `scripts/verify_scored_sheet_provenance.py`.

This document records the current implementation exactly. It is not a
normative change and does not make the verifier stricter than it is. Where no
independent consumer validator exists, that absence is stated rather than
filled in by documentation.

## 1. Validation surface and trust boundary

The verdict artifact is producer output of the standalone provenance verifier.
The same object construction is used by the library function
`verify_sheet_provenance` and by the CLI subcommand `verify`. There is no
standalone runtime validator that accepts an emitted
`mumei-demo.scored-sheet-provenance-verdict/v0` artifact as input in the
current implementation, and no consumer-side exact-key enforcement surface for
this artifact. The opt-in scorers and the
[scored-sheet evaluation-plan checker](scored-sheet-evaluation-plan-v0.md)
recompute verdicts in-process with `verify_sheet_provenance`; they do not
parse serialized verdict artifacts or exact-key validate verdict bytes. The closed-world key-set
cross-checks in `tests/test_schema_registry.py` are documentation tests only;
they are not a claim that consumers reject missing or undocumented keys at
runtime.

The verifier answers exactly one question: whether the supplied scored-sheet
bytes are the terminal sheet bytes of a sealed I1 human-intake session, and
what digest closure supports that binding. It never scores the sheet, never
parses the sheet for binding, never ingests or captures new evidence, never
attests, and never executes network, LLM, measurement, or target code.

A `bound` verdict is channel attribution and process evidence only. It is
never proof of humanity, independence, verdict truth, approval, correctness,
adequacy, or production acceptance. Even a bound verdict does not establish
that the sheet schema is correct, that the reviewer was human or independent,
that any validation tool was adequate, or that the score may be accepted in
production.

## 2. Canonical verdict object layout

A producer-generated verdict object has exactly these top-level keys, in this
insertion order:

1. `schema` — exactly `mumei-demo.scored-sheet-provenance-verdict/v0`
2. `verdict` — exactly `bound` or `unbound`
3. `failure_reason` — empty string exactly when `verdict` is `bound`; a
   non-empty failure reason string when `verdict` is `unbound`
4. `sheet_sha256` — lowercase 64-hex SHA-256 of the exact supplied sheet bytes
5. `sheet_byte_count` — exact byte length of the supplied sheet bytes
6. `session_dir_sha256_closure` — object described below
7. `intake_session_id` — provenance identity field or null
8. `workflow` — provenance identity field or null
9. `sheet_kind` — provenance identity field or null
10. `review_stage` — provenance identity field or null
11. `reviewer_pseudonym` — provenance identity field or null
12. `terminal_at_utc` — provenance identity field or null
13. `channel_closure` — null unless optional channel evidence was requested
    and the verdict is bound; otherwise an object described below
14. `boundary` — exactly `provenance binding verdict — channel attribution and
    process evidence only, never proof of humanity, independence, verdict
    truth, approval, correctness, adequacy, or production acceptance`

`session_dir_sha256_closure` always has exactly these keys, in this insertion
order:

- `challenge_artifact_sha256`
- `provenance_artifact_sha256`
- `selected_answer_capture_sha256`
- `attestation_capture_artifact_sha256`
- `validation_artifact_sha256s`

For every failure through the terminal-state check, the closure is the null
closure: the first four values are null and `validation_artifact_sha256s` is
the empty list. Immediately after `terminal_state: sealed` is accepted, the
closure is populated from provenance before sheet byte comparison. It remains
populated even when a later chain, attestation, or channel check makes the
final verdict `unbound`, so downstream evidence comparison can see exactly
which session chain was considered. `validation_artifact_sha256s` is a JSON
array of lowercase digest strings in the exact order recorded by the
provenance object.

When present, `channel_closure` has exactly these keys, in this insertion
order:

- `channel_evidence_sha256s` — sorted list of digests of valid channel
  evidence artifacts
- `channel_capture_link_sha256s` — sorted list of digests of valid
  channel-capture link artifacts
- `selected_capture_link_sha256s` — sorted list of those link digests whose
  link references the selected answer-capture digest

The identity fields `intake_session_id`, `workflow`, `sheet_kind`,
`review_stage`, `reviewer_pseudonym`, and `terminal_at_utc` are copied from
the schema-valid provenance object once artifact validity has passed. They
remain present on later unbound verdicts as attribution evidence. On failures
before that point they are null. They are not independent proof of the
corresponding facts.

## 3. Canonical byte encoding and determinism

`verdict_canonical_bytes` is exactly the shared `human_intake.canonical_bytes`
encoding: UTF-8 JSON, insertion key order, two-space indentation, LF line
endings, and one final LF. It is not key-sorted canonical JSON. Re-encoding a
verdict object with sorted keys or different whitespace produces different
bytes and is not the producer encoding.

For unchanged input sheet bytes and unchanged session artifact bytes, verdict
stdout bytes are deterministic while artifact-validity classification is
unchanged. The verdict object does not include the verification time, and
timestamps shown in identity fields are copied from the session artifacts.
Verification time is still an input to artifact validation: challenge,
capture, validation, and provenance timestamps in the future are invalid when
validated before those timestamps, but the same bytes can become valid later.
Byte determinism is therefore not a promise across that time-validity
boundary. The exact current time wiring is asymmetric: the core I1 session
loader always uses its own current wall-clock time and has no `now` parameter,
so the optional `now` parameter of `verify_sheet_provenance` does not control
core artifact validation. That verifier `now` value is passed only to the
optional channel-artifact scan; when omitted it defaults to current time. The
CLI does not expose a time override.

The CLI writes the artifact bytes to stdout when `--out` is absent. When
`--out` is present, stdout is empty on the custom success/unbound path and the
same artifact bytes are written to the output path. Exit codes are exact:

- `0` iff the verdict is `bound`
- `1` iff the verdict is `unbound`, including when the unbound verdict
  artifact was successfully written
- `2` for operator-input or output-write errors reported through the custom
  error path

Custom operator errors are one strict JSON stdout object with exactly the keys
`status` and `reason`; stderr is empty on that path. This does not cover
argparse usage errors, which are argparse's own behavior.

## 4. Sheet byte identity

Binding is byte identity only. The verifier computes SHA-256 and byte count
over the exact supplied bytes and never parses, canonicalizes, or re-encodes
the sheet for binding. A trailing newline, whitespace mutation, one-byte
content mutation, or semantic re-encoding of the same JSON object is unbound
whenever the digest differs. A byte-exact copy at a different path binds.

Digest comparison happens before byte-count comparison. The exact failure
strings are `sheet-bytes-mismatch` and `sheet-byte-count-mismatch`. Because
digest comparison happens first, byte-count mismatch is reachable only when
the two digests are equal — normally because provenance records the correct
sheet digest but a divergent byte count, or in the collision case. This
ordering is current behavior, not a cryptographic claim beyond SHA-256
preimage and collision resistance.

The scored sheet's own schema is irrelevant to this verifier. The verifier
does not require a T7 C2 sheet, a positive-control sheet, or any particular
workflow-specific sheet shape. It also does not compare the cohort binding to
an external cohort artifact; it only compares provenance identity fields with
the pinned challenge.

## 5. Session and artifact strict-JSON closure

The session directory itself must not be a symlink and must be a directory;
otherwise the verdict is `session-unreadable`. The core session load does not
apply the I1 mutation-time refusal of session directories inside the
repository `proofs/` tree, because verification is read-only; the optional
channel scanner differs as documented in §8. Upper operator-supplied path
components remain trusted deployer input.

Session artifacts are loaded by `human_intake.load_session_artifacts`. The
exact singleton filenames `challenge.json` and `provenance.json` are considered
when present, together with every filename matching the glob patterns
`capture-*.json` and `validation-*.json`; other files are not core-binding
inputs. When `--channel-evidence` is passed, the additional channel artifacts
documented in §8 are also verdict inputs. Each considered core artifact must
be a regular file. A symlink artifact is never followed, and a
FIFO/socket/device or other non-regular artifact is never opened. Unreadable bytes, non-UTF-8 bytes, malformed JSON, duplicate object
keys at any depth, `NaN`, `Infinity`, `-Infinity`, and numeric literals that
overflow finite float range such as `1e999` and `-1e999` make the artifact
invalid. Finite large values such as `1e308` remain valid JSON numbers.
Artifact validation is closed-world exact-key validation by the I1 artifact
validators.

If the challenge or provenance artifact is absent or invalid, or if any
considered capture/validation artifact is invalid, the verdict is
`session-artifact-invalid`. At that stage the verdict carries the null closure
and null identity fields, even if some other artifact was valid.

## 6. Binding and chain-closure semantics

After per-artifact validity, binding consistency is evaluated fail-closed:

- capture artifacts must bind to the challenge session id, nonce, claimed
  reviewer, and timestamp ordering through the shared I1 binding helper;
- validation artifacts must bind to the challenge session id and timestamp
  ordering; the current validation artifact schema has no nonce or reviewer
  field, so those bindings apply only to captures;
- duplicate bound capture indexes or duplicate bound validation indexes are
  inconsistency, never selection ambiguity resolved by choosing one side;
- provenance identity fields `intake_session_id`, `workflow`, `sheet_kind`,
  `review_stage`, `reviewer_pseudonym`, and `cohort_binding_sha256` must equal
  the challenge fields exactly.

Any violation is `session-binding-inconsistency` with null closure and
provenance identity fields populated.

Only `terminal_state: sealed` can bind. Non-sealed terminal states produce
`terminal-not-sealed:validation_failed`, `terminal-not-sealed:rejected_ineligible`,
or `terminal-not-sealed:quarantined`. The implementation also contains the
string `terminal-not-sealed:unknown`, but that branch is currently unreachable
because schema validation rejects unknown terminal-state vocabulary before
terminal composition.

Failure precedence is the implementation order below, and the first failure
wins: session readability/artifact validity, binding consistency, terminal
state, sheet digest, sheet byte count, challenge digest, answer-capture digest
list, validation digest list, attestation count/digest, selected capture
existence/purpose/list membership, selected capture raw-byte equality,
presence of a sheet-matching clean validation, attestation parse/schema,
attestation sheet digest, attestation identity, timestamp ordering, and
finally optional channel closure. This ordering matters when multiple defects
are present.

Chain closure is exact, ordered, and fail-closed:

- `challenge_artifact_sha256` in provenance must equal the digest of the exact
  challenge artifact bytes in the session;
- `answer_capture_artifact_sha256s` must equal the digests of all bound
  answer captures in ascending `capture_index` order, not merely a subset or
  the same multiset in another order;
- `validation_artifact_sha256s` must equal the digests of all bound validation
  artifacts in ascending `validation_index` order;
- exactly one bound capture with purpose `attestation` must exist, and its
  digest must equal `attestation_capture_artifact_sha256`;
- the selected answer-capture digest must refer to a bound capture whose
  purpose is `judgment-answer` and must be a member of the answer-capture
  digest list;
- the decoded raw bytes of the selected answer capture must be exactly the
  supplied sheet bytes;
- at least one validation artifact in the provenance validation list must
  have outcome `valid`, an empty `problems` list, subject kind
  `canonical-sheet`, and subject digest equal to the supplied sheet digest.

Unreferenced extra bound captures or validations cannot be silently ignored:
because the recorded digest lists must exactly equal all bound artifacts in
order, an extra answer capture is `chain-digest-mismatch:capture`, an extra
validation is `chain-digest-mismatch:validation`, and an extra attestation
capture is `chain-digest-mismatch:attestation`. Reordering a two-entry digest
list is a mismatch even when no digest is added or removed.

Non-selected answer captures are not required to contain the same raw sheet
bytes as the selected capture. Validation artifacts other than the required
sheet-matching valid validation still have schema-required subject kind
`canonical-sheet`, but they are not required to have the supplied sheet digest
as subject digest, outcome `valid`, or empty problems. Timestamp ordering uses
only the sheet-matching valid validations: attestation capture must not
precede challenge issuance or the latest such validation timestamp, and
terminal time must not precede attestation capture or that validation
timestamp. Equal whole-second timestamps are accepted; only strict less-than
ordering is a mismatch. These are exact current rules, not claims that every
recorded draft capture or validation concerns the final sheet.

## 7. Attestation binding

The attestation capture's decoded raw bytes are parsed with the same strict
JSON rules: malformed JSON, duplicate object keys at any depth, non-finite
constants, and overflowing numeric literals are rejected. The attestation
object must satisfy the I1 exact-key attestation validator:
exactly `schema`, `reviewer_pseudonym`, `challenge_nonce`,
`canonical_sheet_sha256`, `declaration`, and `completion_declaration`; exact
schema literal, exact declaration string, and exact boolean true completion
declaration. Malformed or schema-invalid attestation bytes are
`attestation-invalid`.

The attestation object's `canonical_sheet_sha256` must equal the supplied
sheet digest (`attestation-sheet-mismatch` otherwise). The attestation object
nonce and reviewer pseudonym, the containing capture nonce, and the capture's
claimed reviewer must match the challenge (`attestation-identity-mismatch`
otherwise). Exactly one attestation capture is mandatory; zero or multiple
bound attestation captures are chain-digest mismatches.

This is byte-chain evidence only. It never proves that a human actually made
or independently endorsed the attestation.

## 8. Optional channel closure

`--channel-evidence` is optional. Without it, `channel_closure` is null even
for a bound verdict. With it, the verifier scans `channel-evidence-*.json` and
`channel-capture-link-*.json` through the I3a channel machinery after the core
binding has passed. That scanner applies `human_intake.session_dir_problem`;
therefore a session inside the repository `proofs/` tree can pass core
verification without channel evidence but becomes `channel-link-invalid` when
channel evidence is requested. This asymmetry is current behavior, not a
normative endorsement. Any scan problem, invalid artifact, broken
evidence/link reference, duplicate index, duplicate evidence/capture
reference, or link/evidence/capture mismatch is `channel-link-invalid` and
the verdict is unbound. Glob-matched malformed filenames are scan problems;
valid channel artifacts use exact six-digit indexes in 1..999999 and the
filename index must equal the schema index.

Absence of channel artifacts is not a failure: a bound verdict with requested
channel evidence may carry three empty channel digest lists. In particular the
current implementation does not require `selected_capture_link_sha256s` to be
non-empty. When links exist and are valid, the closure lists sorted digest
strings; sorting is lexicographic digest order, not artifact index order.

On unbound verdicts `channel_closure` is null, including when the failure was
`channel-link-invalid`.

## 9. Failure vocabulary

The current failure-reason strings are exactly:

- `session-unreadable`
- `session-artifact-invalid`
- `session-binding-inconsistency`
- `terminal-not-sealed:validation_failed`
- `terminal-not-sealed:rejected_ineligible`
- `terminal-not-sealed:quarantined`
- `terminal-not-sealed:unknown` — implemented but currently unreachable for
  schema-valid input, as documented above
- `sheet-bytes-mismatch`
- `sheet-byte-count-mismatch`
- `chain-digest-mismatch:challenge`
- `chain-digest-mismatch:capture`
- `chain-digest-mismatch:validation`
- `chain-digest-mismatch:attestation`
- `attestation-invalid`
- `attestation-sheet-mismatch`
- `attestation-identity-mismatch`
- `channel-link-invalid`

No other failure-reason string is produced by the current verifier. The empty
string is not a failure reason; it is the exact bound value.

## 10. CLI input and output containment

The CLI sheet-file read is zero-byte contamination closure: a symlink sheet is
never followed, a symlinked parent component is refused, a non-regular file
such as a FIFO/socket/device is never opened, and unreadable input is an
operator error rather than a verdict. Empty regular-file bytes are not rejected
at this layer; they are simply sheet bytes that cannot match a positive-count
sealed sheet and therefore produce an unbound verdict. These pre-open checks
assume an operator-controlled path namespace; they do not remove an active
attacker's check-versus-read race in a writable parent directory.

`--out` uses `evidence_containment.write_bytes_once_or_identical` with
`private=True`; this is write-once-or-identical output containment:

- symlink target and symlink parent components are refused;
- missing output parent directories are created before the artifact write;
- differing pre-existing bytes are never overwritten;
- byte-identical pre-existing bytes are accepted as identical without rewriting
  and without mode repair;
- new bytes are written through a randomized temporary sibling and atomic
  exclusive link publication;
- private output mode is owner-only `0600` for newly written bytes;
- a write failure returns the exact custom error object and exit code 2 rather
  than printing the verdict to stdout.

The containment helper's atomicity and no-overwrite guarantees assume a
private controlled output directory. An active attacker able to race writes in
the same directory is outside the helper's stated scope.

## 11. Non-goals

This artifact family does not define or enforce:

- sheet schema validity or verdict correctness;
- reviewer humanity, independence, or freedom from coercion;
- adequacy or correctness of the validator that produced a validation artifact;
- existence of validator scripts or validator report files referenced by hash;
- external cohort admission or production acceptance;
- network/platform authenticity of a channel;
- runtime exact-key validation of verdict artifacts by consumers.

Those boundaries are part of the artifact contract, not disclaimers that can
be omitted when interpreting a `bound` verdict.
