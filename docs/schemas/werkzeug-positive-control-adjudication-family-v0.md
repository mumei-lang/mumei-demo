# Canonical layout spec — Werkzeug positive-control adjudication family v0

Status: canonical. The three schema IDs below share one layout-spec digest in
`schemas/registry.json`. This document describes the current implementation;
it does not add constraints to any validator.

## 1. Artifact identity and trust boundary

The cohort is `werkzeug-multipart-limit-positive-control-2026-12-12` and the
evidence root is `proofs/oss_positive_control_werkzeug_multipart_limit`.
`scripts/werkzeug_positive_control_adjudication.py` configures the common
adjudication machinery in `scripts/positive_control_adjudication_common.py`.
The packet and blank sheet are built by `build_packet` and
`build_empty_template`; only the sheet has a standalone validator,
`scripts/validate_werkzeug_positive_control_adjudication.py`. There is no
standalone validator for the packet or validation report; the layouts below
describe producer output for those two artifacts.

Row derivation checks the exact pre-registered run and source-file pin sets,
the source SHA-256 and byte counts, and the triage-to-audit run, index and
fingerprint join. The target manifest must include each pre-registered run
ID exactly once, and within each run, each pre-registered input file path
exactly once. The shared pin check does not depend on entry order and
compares IDs and paths as case-sensitive strings without path normalization.
Missing, unexpected, and duplicate run IDs or file paths fail derivation,
even if duplicate entries are identical. Invalid triage member types,
non-object audit findings, unknown runs, out-of-range indices, mismatched fingerprints and
duplicate row IDs fail derivation. The row universe is the pinned **triage
rows**, not a second enumeration of every finding in the audits. Audit fields
copied into the packet are not independently type-checked.

The target manifest, triage and audit JSON are read with the strict parser
described in §3. The run manifest is hashed for the packet but not parsed by
this family. Recording the run manifest, triage and audit hashes does not
authenticate those files against an external commitment.

The standalone validator checks syntax, shape and binding, not the truth of
a verdict or the identity or independence of the person behind a pseudonym.
It does not require or verify I1 provenance. The closeout builder can opt in
to strict provenance binding separately and is not part of this schema family.
The pinned cohort has four required rows, 24 optional rows and no candidate
rows. Candidate decisions cannot validate against this snapshot; this does not
remove them from the vocabulary or prove any detection outcome.

## 2. Packet — `mumei-demo.werkzeug-positive-control-adjudication-packet/v0`

### Packet fields

| Key | Value |
| --- | --- |
| `schema` | The packet schema ID above. |
| `cohort` | The fixed cohort string in §1. |
| `generated_from` | Evidence digest object below. |
| `boundary` | The exact producer boundary below. |
| `adjudication_protocol` | Protocol object below. |
| `scope` | Row partition object below. |
| `rows` | Packet row objects in triage order. |
| `source_files` | Four source objects in the order listed below. |

> human-review packet derived deterministically from pinned measurement evidence; machine findings are not confirmed true positives; operational bucket assignments are deterministic pre-adjudication classifications, not human truth; this packet does not establish detection success or failure, defect truth, exploitability, correctness, adequacy, or production acceptance

### Evidence digest fields

| Key | Value |
| --- | --- |
| `target_manifest_sha256` | SHA-256 of the raw `target_manifest.json` bytes. |
| `run_manifest_sha256` | SHA-256 of the raw `run_manifest.json` bytes. |
| `triage_verdicts_sha256` | SHA-256 of the raw `triage_verdicts.json` bytes. |
| `audit_json_sha256` | Object keyed by exactly `werkzeug_multipart_vulnerable` and `werkzeug_multipart_patched`, each the SHA-256 of that run's raw audit JSON bytes. |

All generated digests are lowercase hex.

### Protocol fields

| Key | Value |
| --- | --- |
| `independence_requirements` | The ordered strings below. |
| `method` | Exactly: inspect the pinned source bytes and finding text; record per-finding rationale tied to pinned source lines; never edit raw audit outputs |
| `machine_findings_visible` | Boolean `true`. |

There is no `amendment` key: the preregistration is self-contained.

1. the adjudicator is a real human, never an automated reviewer, LLM-simulated identity, producer self-review, rehearsal verdict, or synthetic verdict sheet
2. the adjudicator did not produce the machine output
3. the adjudicator did not select the target
4. the adjudicator did not author the pinned audit implementation

### Scope fields

| Key | Value |
| --- | --- |
| `required_row_ids` | IDs in triage order where `candidate_match` is true or `bucket` is `unadjudicated_machine_finding` or `positive_control_candidate_unconfirmed`. |
| `optional_row_ids` | All other IDs in triage order. |
| `explanation` | The exact producer text below. |

> required rows are unadjudicated machine findings and any positive-control candidates: the pre-registered noise endpoint and any detection endpoint cannot advance without independent human adjudication of these rows. optional rows are deterministic operational classifications (unsupported_or_inconclusive, environment_or_budget_failure); reviewing them is permitted but not required for any endpoint, and their pre-registered operational bucket is not a truth claim. There is no requirement to adjudicate every row.

### Packet row fields

| Key | Value |
| --- | --- |
| `row_id` | The string `<run_id>/<finding_index>`. |
| `run_id` | `werkzeug_multipart_vulnerable` or `werkzeug_multipart_patched`. |
| `run_side` | `vulnerable` or `patched`, respectively. |
| `finding_index` | Zero-based audit finding index, integer (not boolean). |
| `fingerprint` | Triage fingerprint matched against the selected audit finding. |
| `file_artifact_path` | Pinned relative path; first suffix match after converting backslashes in the audit source path to slashes, or `null`. |
| `input_file_sha256` | SHA-256 of that input's raw bytes, or `null` for an unmapped path. |
| `function` | Always `null`. |
| `function_note` | Exactly: machine findings do not bind a function identifier; the message text is the only machine-supplied locator beyond file/line |
| `line` | Audit line when Python considers it an `int` (which also admits booleans), otherwise `null`. |
| `source_snippet` | Snippet object below, or `null` for an unmapped file or missing/out-of-range line. |
| `category` | Audit value, or `null` if missing. |
| `severity` | Audit value, or `null` if missing. |
| `confidence` | Audit value, or `null` if missing. |
| `evidence_tier` | Audit value, or `null` if missing. |
| `verification_basis` | Audit value, or `null` if missing. |
| `machine_triage_bucket` | Audit `triage_bucket` value, or `null` if missing. |
| `bucket` | Triage row's operational bucket string. |
| `candidate_match` | Triage row's boolean candidate flag. |
| `adjudication_scope` | `required` or `optional` according to the packet's scope rule. |
| `message` | Audit value, or `null` if missing. |

### Snippet fields

| Key | Value |
| --- | --- |
| `start_line` | The finding's line minus three, clipped to 1. |
| `end_line` | The finding's line plus three, clipped to the line count. |
| `lines` | Source strings from `splitlines()`, inclusive of both endpoints, without line terminators. |

### Source file fields

| Key | Value |
| --- | --- |
| `artifact_path` | Relative path rooted at the evidence directory. |
| `run_side` | `vulnerable` or `patched`. |
| `sha256` | Lowercase hex SHA-256 of the raw bytes. |
| `bytes` | Raw byte count. |
| `text` | Full source decoded as UTF-8. |

Order: `inputs/vulnerable/werkzeug/sansio/multipart.py`,
`inputs/vulnerable/werkzeug/formparser.py`,
`inputs/patched/werkzeug/sansio/multipart.py`,
`inputs/patched/werkzeug/formparser.py`.

## 3. Sheet — `mumei-demo.werkzeug-positive-control-adjudication/v0`

### Sheet fields

| Key | Value |
| --- | --- |
| `schema` | The sheet schema ID above. |
| `cohort` | The fixed cohort string in §1. |
| `target_manifest_sha256` | Exact SHA-256 of the current pinned target-manifest bytes. |
| `triage_verdicts_sha256` | Exact SHA-256 of the current pinned triage-verdicts bytes. |
| `adjudicator` | `null` in the template; see decision-state rules below. |
| `adjudicated_at_utc` | `null` in the template; see decision-state rules below. |
| `independence_declarations` | The exact declaration fields below, each initially `null`. |
| `conflict_of_interest` | Initially `null`; see decision-state rules below. |
| `boundary` | The exact producer boundary below. |
| `rows` | Array of sheet row objects, one per derived packet row. The template uses triage order; validation checks the exact ID set, not the order. |

> independent human adjudication record for the pinned Werkzeug positive-control cohort; valid only when the adjudicator is a real independent human who did not produce the machine output, did not select the target, and did not author the pinned audit implementation; decisions classify machine findings under the pre-registered taxonomy and are never correctness, adequacy, production-acceptance, or complete-noise-surface evidence

### Declaration fields

| Key | Value |
| --- | --- |
| `not_machine_output_producer` | Declaration that the reviewer did not produce the machine output. |
| `not_target_selector` | Declaration that the reviewer did not select the target. |
| `not_audit_implementation_author` | Declaration that the reviewer did not author the pinned audit implementation. |

### Sheet row fields

| Key | Value |
| --- | --- |
| `row_id` | String binding to a derived row; unknown and duplicate IDs are rejected. |
| `run_id` | String exactly matching the bound run. |
| `finding_index` | Integer (not boolean) exactly matching the bound index. |
| `fingerprint` | Exact match to the bound finding fingerprint. |
| `decision` | String from the closed vocabulary below; initially `pending`. |
| `rationale` | String; initially empty. Non-pending decisions require non-whitespace text. |
| `source_lines` | List of positive integers (not booleans); initially empty. Non-pending decisions require a nonempty list within the bound source file's 1-based line range, and an unmapped file cannot support a decided row. The validator does not enforce uniqueness or ordering of line references. |

### Decision vocabulary

| Value | Allowed for |
| --- | --- |
| `pending` | Any row. |
| `positive_control_true_positive` | Candidate rows only. |
| `positive_control_candidate_refuted` | Candidate rows only. |
| `unrelated_true_defect` | Non-candidate rows only. |
| `false_positive` | Non-candidate rows only. |

### Enforcement and decision state

The validator parses strict UTF-8 JSON: duplicate object keys, non-finite
constants and numbers overflowing to non-finite values are rejected. The sheet
top-level object, declaration object and row objects have exact key sets.
`amendment` is an extra key, not an optional field. Pending rows may carry
nonempty rationale or positive line numbers; those line numbers are not
checked against the pinned file unless the row is decided.

With no decided rows, `adjudicator` and `adjudicated_at_utc` must be `null`.
Declaration **values** and `conflict_of_interest` are not constrained in
this branch. If any row is decided, all three declarations must be exactly
boolean `true`, `conflict_of_interest` must be `null` or a string, and the
adjudicator must be a nonblank string. The timestamp must match
`^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z$` and parse as a real
calendar time.

The pseudonym check case-folds and splits on `[^a-z0-9]+`. This is token
hygiene, not proof of humanity; a name with no resulting ASCII words does
not trigger the scan.

- Forbidden whole words: `ai`, `auto`, `bot`, `claude`, `devin`, `gpt`,
  `llm`, `machine`, `model`, `synthetic`.
- Forbidden substrings within a word: `agent`, `auto`, `automated`,
  `automation`, `bot`, `claude`, `copilot`, `devin`, `gpt`, `llm`,
  `machine`, `model`, `robot`, `synthetic`.

## 4. Report — `mumei-demo.werkzeug-positive-control-adjudication-validation/v0`

### Report fields

| Key | Value |
| --- | --- |
| `schema` | The validation report schema ID above. |
| `artifact` | The passed path rendered as a string; not a digest or a resolved identity. |
| `outcome` | `valid` or `invalid`. |
| `completeness` | The classification below on `valid`, otherwise `null`. |
| `problems` | List of diagnostic strings; empty on `valid`. |
| `boundary` | The exact producer boundary below. |

> schema/binding validation only; never a claim that any adjudication verdict is true, never detection success, correctness, adequacy, or production acceptance evidence

### Completeness

| Value | Condition, in evaluation order |
| --- | --- |
| `pending_independent_human` | Every row is pending (also true for an empty row list if the derived row set is empty). |
| `complete` | Every required-scope row is decided; optional rows never block completeness. |
| `partial` | At least one row is decided and at least one required row is pending. |

The validator rejects a sheet path with a symlink component or a non-regular
target before reading. It checks the resolved sheet path against the pinned
artifact and input paths (not inode identity). With supplied `sheet_bytes`
it still checks the path but parses the supplied bytes without reopening
it. Controlled containment, parsing and binding failures give `invalid`;
this does not promise a JSON report for every filesystem exception.

The packet and sheet builder writes sorted, two-space-indented UTF-8 JSON
with unescaped non-ASCII text and a final LF. It derives both objects before
writing and reuses byte-identical existing outputs. Writes are atomic per
file, not as a pair: a conflict on the sheet does not roll back an already
written packet. Both CLIs reject output paths with symlink components and
paths inside or containing the evidence root.

The validator CLI prints a sorted JSON line with non-ASCII text escaped
and returns 0 on `valid`, 1 on `invalid`, if reporting completes. Its
optional output file contains that same JSON line with a final LF and uses
the same write-once-or-identical policy. A report is diagnostic only,
including when `complete`.

## 5. Changelog

- v0: initial documentation of the existing packet, sheet and validation
  report layouts; no schema or producer behavior change.
