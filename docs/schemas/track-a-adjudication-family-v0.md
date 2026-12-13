# Canonical layout spec — Track A real-OSS human adjudication family v0

Status: canonical. Registry-bound in `schemas/registry.json`. One document
binds these schemas:

- `mumei-demo.track-a-oss-adjudication-manifest/v0`
- `mumei-demo.track-a-oss-blinded-packet/v0`
- `mumei-demo.track-a-oss-answer-key/v0`
- `mumei-demo.track-a-oss-blinded-verdicts/v0`
- `mumei-demo.track-a-oss-finding-adjudications/v0`
- `mumei-demo.track-a-oss-adjudication-score/v0`

Producer/validator: `scripts/track_a_adjudication.py`.

## 1. Trust boundary

This family coordinates independent human adjudication of the pinned Track A
real-OSS static-audit cohort. It does not create human judgment. Empty
templates are not verdicts, producer triage is not ground truth, and a completed
score artifact only means that the finite pre-registered protocol was completed.
It never establishes universal detector accuracy, upstream correctness, absence
of defects, adequacy, approval, semantic equivalence, or production acceptance.

Coordinator artifacts, answer keys, generated real-cohort packets, completed
verdict sheets and score outputs are private measurement materials. They must
not be committed to the public repository when they describe a real review
cohort. Public execution reports may pin their SHA-256 digests and byte lengths
without publishing reviewer-identifying or answer-revealing bytes. Coordinator
answer keys/manifests, unblinded adjudication templates, and score outputs are
written with owner-only local file permissions; reviewer packets and the empty
blinded template are the only files intended for reviewer distribution before
unblinding.

## 2. Two-stage human review protocol

1. **Blinded stage.** The reviewer receives only `reviewer/packets/*.json` and
   an empty blinded verdict template. Packets contain complete UTF-8 source
   text for one pinned file, repository/commit/path context, license notice,
   review instructions, and an explicit evidence boundary. They contain no
   machine findings, machine outcome counts, producer triage verdicts, producer
   rationales, evidence-tier labels, fingerprints, or answer-key material.
2. **Unblinded adjudication stage.** Only after the blinded sheet is complete,
   the coordinator generates a finding-adjudication template for that reviewer.
   The template pins the exact submitted blinded-sheet bytes and manifest. The
   reviewer labels every machine positive finding and adjudicates whether each
   blinded defect report was represented by the machine output.

The validator cannot physically prove the order in which a human viewed files;
the signed completion declaration is therefore part of the human evidence, not
a substitute for honest process. Automation rejects incomplete sheets rather
than inferring compliance.

## 3. Manifest layout

`mumei-demo.track-a-oss-adjudication-manifest/v0` is a closed-world object with
exactly these keys:

- `schema`
- `generator_script_sha256`
- `preregistration`
- `proof_dir`
- `corpus_manifest_sha256`
- `triage_verdicts_sha256`
- `salt_sha256`
- `answer_key_sha256`
- `review_unit_count`
- `machine_positive_row_count`
- `packets`
- `blinding`

Every `*_sha256` field is lowercase 64-hex. `preregistration` is exactly the
canonical pre-registration path and `proof_dir` is a non-empty string.
`packets` is non-empty and ordered by packet id. Each packet entry has exactly
`packet_id`, `repo`, `commit_sha`, `path`, `language`, `source_sha256`,
`source_bytes`, and `packet_sha256`; `repo` is `owner/repo`, `commit_sha` is
lowercase 40-hex, `path` is a relative POSIX-style path without `.`/`..`,
`language` is a non-empty string, and `source_bytes` is a positive integer no
larger than the generator limit. `packet_sha256` pins the exact reviewer packet
JSON bytes. `blinding` has exactly three true declarations: machine outputs
removed, producer triage removed, and coordinator material private.

## 4. Blinded packet layout

`mumei-demo.track-a-oss-blinded-packet/v0` contains exactly `schema`,
`packet_id`, `review_unit`, `source`, `license_notice`, `review_instructions`,
`blinding`, and `boundary`.

`review_unit` contains `repo`, `commit_sha`, `path`, and `language`. `source`
contains full UTF-8 `text`, `sha256`, `byte_length`, and `line_count`; no
truncation is allowed. Files over the generator's 200,000-byte packet limit or
non-UTF-8 files fail generation closed. Generation also fails closed unless the
supplied source checkout is a pristine git worktree whose `HEAD` exactly equals
the pinned commit, with no uncommitted or untracked content; merely placing
look-alike files at a path is not sufficient evidence. License/notice text is
copied from readable root-level `LICENSE*`, `LICENCE*`, `COPYING*`, or `NOTICE*`
files; absence of a readable notice fails generation closed. The adjudication
template and scoring commands fail closed if any reviewer packet file is
missing or no longer matches its manifest `packet_sha256`.

## 5. Answer key layout

`mumei-demo.track-a-oss-answer-key/v0` is private coordinator material with
exactly `schema`, `salt`, `salt_sha256`, `proof_dir`,
`corpus_manifest_sha256`, `triage_verdicts_sha256`, and `units`.

`salt` is private lowercase hex of at least 32 characters. Packet ids are
SHA-256 over `salt`, NUL, repo, NUL, commit SHA, NUL, and path. Salt is not a
credential but is kept private so packet ordering and ids cannot be precomputed
by reviewers.

The answer key's corpus manifest and triage verdict digests must equal the
coordinator manifest's corresponding digest pins. Each unit has exactly
`packet_id`, `repo`, `commit_sha`, `path`, `language`,
`source_sha256`, `source_bytes`, `packet_sha256`, and `machine_positive_rows`. A machine positive
row has exactly `fingerprint`, non-empty `message`, `evidence_tier`, non-empty
`verification_basis`, nullable non-empty-string `function_guess`, and nullable
positive-integer `line`.
Positive rows are limited to `verified_defect_evidence` and `static_warning`;
other evidence tiers remain outside positive-row adjudication.

## 6. Blinded verdict sheet layout

`mumei-demo.track-a-oss-blinded-verdicts/v0` contains exactly `schema`,
`reviewer_id`, `completion_declaration`, `packets`, and `boundary`.

`reviewer_id` must be a non-empty human pseudonym. Identities containing common
automated/synthetic tokens (`ai`, `auto`, `bot`, `claude`, `devin`, `gpt`,
`llm`, `model`, `synthetic`) are rejected as a guardrail; this does not prove
humanity, it only blocks obvious fabrication labels.

`packets` must exactly match manifest packet order. Each row contains exactly
`packet_id`, positive finite numeric `review_duration_seconds`, `defect_reports`,
and string `notes`. A defect report contains required `defect_id`, non-empty
`description`, boolean `in_scope`, and `confidence` (`certain` or `uncertain`),
plus optional non-empty-string `function`, positive `line_start`/`line_end`, and
non-empty-string `severity`. Defect ids are
unique within a packet row and line end may not precede line start.

## 7. Finding adjudication sheet layout

`mumei-demo.track-a-oss-finding-adjudications/v0` contains exactly `schema`,
`reviewer_id`, `completion_declaration`, `blinded_verdicts_sha256`,
`manifest_sha256`, `packets`, and `boundary`.

Packet order/coverage exactly matches the manifest. Machine findings must match
the private answer key exactly in fingerprint sequence, message, evidence tier,
verification basis, function guess, and line for that packet; this prevents
post-hoc insertion, deletion, substitution or reordering of producer rows.
Each machine finding carries `adjudication` as one of `confirmed_defect`,
`not_a_defect`, or `uncertain`, plus non-empty human `rationale`.

Only blinded defect reports whose blinded-stage `in_scope` is true enter this
stage; out-of-scope reports remain pinned in the blinded sheet but are not
machine-visibility adjudicated. Each included blinded defect carries the exact
blinded-stage `defect_id`, `description`, `in_scope`, `confidence`, and any
originally present `function`, line range, or `severity` values. The scoring
validator compares those carryover fields with the pinned blinded sheet and
rejects addition, deletion, reordering, or rewriting after machine output
becomes visible. Each blinded defect then
carries `machine_visibility` as one of `machine_detected`, `machine_missed`,
`out_of_scope`, or `uncertain`, plus non-empty rationale. `machine_detected`
requires `machine_fingerprint` to reference a machine positive finding from the
same packet. Other dispositions must keep it null.

## 8. Score layout and measurement gate

`mumei-demo.track-a-oss-adjudication-score/v0` contains exactly `schema`,
`status`, `primary_reviewer_id`, `review_unit_count`,
`blinded_units_covered_by_primary`, `review_duration_metrics`,
`machine_positive_rows`, `positive_adjudication_counts`,
`decisive_positive_adjudications`, `human_attested_false_positive_rate`,
`human_attested_positive_precision`, `blinded_defect_visibility_counts`,
`machine_detection_rate_of_primary_human_defect_reports`, `inter_rater`,
`digest_pins`, `provenance_binding`, `boundary`, and optionally
`not_measurable_reason` when fail-closed defense-in-depth prevents measured
status after validation.
Plan-bound execution also adds `execution_binding` as specified in
[Scored-sheet evaluation plan](scored-sheet-evaluation-plan-v0.md#score-execution).

`provenance_binding` is always present and contains exactly `mode`, `sheets`,
and `boundary`. Without either opt-in binding mode, `mode` is
`unbound`, `sheets` is the empty object, and no provenance binding check was
performed: the score does not require I1 provenance at all in this mode, and
the binding state of every sheet is `not_established`. In strict mode (one
`--sheet-provenance SHEET=DIR` pair per `--adjudications` sheet, paired by the
exact path string) `mode` is `strict` and `sheets` maps each adjudication
reviewer id to exactly `verdict_artifact_sha256` (SHA-256 of the canonical
binding-verdict artifact bytes) and `intake_session_id`. Strict mode is
verify-first: every adjudication sheet's exact bytes must verify as the
terminal artifact of its paired sealed I1 intake session before any score
output is written; an unbound sheet exits nonzero and no score output is
written or modified (never write-then-delete). Byte identity is closed by
read-once consumption: each adjudication sheet's bytes are read exactly once
per score invocation, and validation, digest pinning, scoring, and the strict
provenance verification all consume that single bytes object, so a file
swapped on disk after the read cannot make the verifier bind bytes other than
the scored bytes. In strict mode the score output
itself is write-once evidence: a differing pre-existing output is never
overwritten and only a byte-identical collision is tolerated. Only finding
adjudication sheets are bound; blinded-stage sheets are upstream inputs to the
adjudication sheets — already carryover-pinned by byte digest inside each
adjudication sheet — and are intentionally not bound themselves. The `boundary`
string states that a binding verdict is channel attribution and process
evidence only, never proof of humanity, independence, verdict truth, approval,
correctness, adequacy, or production acceptance; binding never promotes any
sheet beyond that boundary.

`review_duration_metrics` contains exactly `median_seconds`,
`p90_seconds_nearest_rank`, and `total_seconds`. `inter_rater` contains exactly
`independent_reviewer_count`, `machine_finding_label_comparisons`,
`machine_finding_label_raw_agreement`, and `raw_agreement_scope`. Here
`independent_reviewer_count` counts reviewers with valid complete two-stage
adjudication sheets, not blinded-only submissions. `digest_pins`
contains the exact manifest and answer-key SHA-256 digests plus per-reviewer
SHA-256 digests for blinded verdicts and finding adjudications.

A score may be `measured` only when:

1. coordinator manifest and answer key cross-validate exactly and every
   reviewer packet file matches its pinned `packet_sha256`;
2. the primary reviewer has a valid complete blinded sheet covering every
   packet with positive finite numeric durations;
3. the same primary reviewer has a valid complete finding-adjudication sheet
   pinning those exact blinded-sheet bytes and the current manifest bytes;
4. every machine positive row is adjudicated with a declared label and
   rationale;
5. machine-positive row count equals the manifest count; and
6. reviewer identities pass the automated/synthetic-token guardrail.

`measured` is finite protocol completion only. Uncertain labels remain
uncertain rather than being converted into true or false positives. Additional
reviewers may be supplied; machine-finding raw agreement is computed across all
unordered reviewer pairs over overlapping adjudicated fingerprints. It is not a
measure of defect-truth agreement.

Review-duration metrics use median, total, and nearest-rank p90
(`ceil(0.9*n)`-th duration in ascending order). Missed-defect measurement is
limited to defects reported by the primary blinded reviewer within the declared
review scope; it is not recall over all defects in the universe.
