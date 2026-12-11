# Pre-Registration: Starlette Form-Limit Positive-Control Audit Measurement

- **Status:** Pre-registered (`not_yet_executed`; no audit findings, detection counts, false-positive rates, or human verdicts are claimed here)
- **Date:** 2026-12-11
- **Cohort:** `starlette-form-limit-positive-control-2026-12-11`
- **Machine-frozen target manifest:** `proofs/oss_positive_control_starlette_form_limit/target_manifest.json`
- **Complement to:** existing Track A real-OSS noise-floor cohort; this document does **not** modify, replace, re-score, or reinterpret that cohort

> **Evidence boundary:** This document freezes the measurement design before any
> Mumei audit output on the selected Starlette targets is inspected. Advisory
> metadata is a selection aid, not proof of defect truth. Machine output is not
> a confirmed true positive until the independent human adjudication required
> below is complete. No measured rate or verdict is reported in this document.

> **Pre-execution amendment 1:** before any audit invocation on the pinned
> Starlette inputs and before any measurement output existed, the detection-state
> taxonomy was amended to add `inconclusive_environment_or_extraction` for a
> vulnerable run whose environment/extraction failure surface prevents a valid
> machine-surface miss classification. This amendment does not alter target
> selection, pinned inputs, candidate terms, command shape, artifact shape, or
> the independent human adjudication boundary.
>
> **Pre-execution amendment 2:** before any audit invocation on the pinned
> Starlette inputs and before any measurement output existed, the operational
> failure/verification surface interpretation was conservatively tightened.
> Solver/tool timeout or startup-failure text is classified as
> `environment_or_budget_failure`; solver unknown/input-error/inconclusive text
> is classified as `unsupported_or_inconclusive`; a nonzero audit process exit
> prevents a machine-surface miss; and `missed_no_machine_candidate` requires a
> complete conclusive verification surface (`verified` or `refuted` at
> directory/file level, every present per-function status also `verified` or
> `refuted`, and non-empty function projections for any `refuted` surface).
> This amendment does not alter target selection, pinned inputs, candidate terms,
> command shape, artifact shape, or the independent human adjudication boundary.

> **Pre-execution correction to amendment 2:** before any audit invocation on
> the pinned Starlette inputs and before any measurement output existed, the
> amendment-2 completeness rule was corrected so `refuted` counts as a
> conclusive machine verification outcome rather than an incomplete surface.
> Because a bare `refuted` file/directory status does not prove that every
> function projection is complete, a `refuted` surface additionally requires a
> non-empty function projection whose statuses are all conclusive. This prevents
> unrelated non-candidate machine findings from destroying the machine-surface
> miss endpoint; it does not treat those findings as true or false and does not
> weaken the independent human adjudication boundary.

## 1. Objective

Measure, on one pinned real-OSS vulnerable/patched pair:

1. whether the deterministic static audit lane emits any pre-registered
   positive-control candidate finding for the known Starlette form-limit
   enforcement omission in the vulnerable snapshot;
2. whether that candidate is confirmed as a true positive by independent human
   adjudication;
3. what findings the same lane emits on the paired patched snapshot, separated
   by evidence tier and human adjudication;
4. extraction/unsupported/environment-failure counts honestly, without folding
   them into passes or defect counts.

This is a positive-control complement because the existing Track A cohort had
zero confirmed true positives and therefore could not measure false-negative or
true-positive detection behavior. A single pair cannot estimate a general
false-negative rate; results are counts and detection states for this pinned
control only.

## 2. Non-goals and security boundary

This measurement does not establish or claim:

- exploitability of any real deployment;
- CVSS severity correctness, universal Starlette security, or complete absence
  of other defects in the patched snapshot;
- runtime performance, memory ceiling, wire behavior, or production acceptance;
- LLM-lane performance;
- a general detection rate across all resource-limit or security defect classes;
- correctness, adequacy, or semantic equivalence of the upstream patch.

No exploit server is started, no network attack is performed, no malicious
archive or command-execution payload is used, and target code is never built,
installed, imported, or executed as part of this measurement. Candidate
screening before selection included a small in-memory form parsing reproduction
in throwaway local environments; that screening is explicitly outside this
measurement, is not evidence for any measured result, is not vendored, and is
not repeated.

## 3. Target selection and contamination control

The human user selected Starlette after a comparison of candidates and before
any Mumei audit output on the selected Starlette targets was produced or
inspected. `urllib3` was excluded despite attractive recent advisories because
it already belongs to the existing Track A cohort and would create avoidable
selection/interpretation overlap.

Selection-before-findings rule: no `mumei-agent audit` invocation may target
either pinned Starlette snapshot before this pre-registration is merged. If such
an invocation occurs, the measurement is void and may not be re-run under this
cohort without a new pre-registration.

## 4. Frozen upstream snapshots and exact input pins

Canonical repository: `https://github.com/Kludex/starlette`

| role | tag | commit | files |
|---|---|---|---:|
| vulnerable positive control | `1.3.0` | `5f8610c386e13de1d80d36efa961e1486a1d2d01` | 2 |
| patched negative control | `1.3.1` | `8ebffd0678570ddd5d5bb11c6f3c3c7fd4682ab9` | 2 |

The audit scope is exactly `starlette/formparsers.py` and
`starlette/requests.py` in each snapshot. Tests, docs, unrelated release
changes, dependency source, and all other Starlette files are out of scope.

| snapshot | file | bytes | sha256 | upstream git blob |
|---|---|---:|---|---|
| vulnerable | `starlette/formparsers.py` | 11143 | `02ce7ad4d0c090cedc6fda32a8efe2b14bd40c24eba92f70aa9be7979a8606dc` | `b339f39dfa9602648dc9e49d06053e40e005948b` |
| vulnerable | `starlette/requests.py` | 12303 | `8ff5749426520d23b0ed5960ff591bcca59c32c3b2a4cf3543578a968b0b35f6` | `1b036567f6dbee53274407d595cc933bdadf263b` |
| patched | `starlette/formparsers.py` | 12079 | `748b5a89cb7ab2a54b994b3cd9d96db0b5250f33c0481a193c807cc722257ec6` | `3f3c598f45428436e518ea70555525fe41a0942c` |
| patched | `starlette/requests.py` | 12708 | `8691b01ae49ecfa085fe6419343678f73b77c92fc63a411106a77d8e9bf0ac44` | `d4f3f4be6d2159b0c2a5838f13ea2ce7e683398e` |
| license artifact | `LICENSE.md` | 1518 | `dcb95677a02240243187e964f941847d19b17821cf99e5afae684fab328c19bf` | `d16a60ec5b9963ef86b35a52ac92227014618e6c` |

The upstream license artifact is vendored as `starlette-LICENSE.md` because the
small audited input files are redistributed in the evidence bundle. The license
file is not audited.

## 5. Positive-control semantic signature

Advisory identifiers used only for selection and external context:

- CVE: `CVE-2026-54283`
- GHSA: `GHSA-82w8-qh3p-5jfq`
- PYSEC: `PYSEC-2026-249`
- CWE: `CWE-770`

The pre-registered counting unit is **one cross-file resource-limit enforcement
omission**. The semantic signature is:

> In the vulnerable snapshot, the `application/x-www-form-urlencoded` branch of
> `Request._get_form` constructs `FormParser` without forwarding
> `max_fields`/`max_part_size` while the `multipart/form-data` branch forwards
> those limits to `MultiPartParser`; `FormParser` also lacks field-count and
> field-size enforcement. This permits urlencoded form fields or field sizes to
> bypass caller-configured resource limits.

A machine finding is only a **positive-control candidate** when this exact
deterministic procedure returns true:

1. it belongs to the vulnerable run;
2. its `source_file` is a string. Normalize that string by replacing `\` with
   `/` and removing trailing `/` characters. The normalized string must end
   with exactly one of `inputs/vulnerable/starlette/formparsers.py` or
   `inputs/vulnerable/starlette/requests.py`;
3. build candidate text only from the finding fields `message`, `rule_id`,
   `title`, `description`, and `evidence`, in that order. Missing, null, or
   non-string fields are empty strings. Join the five values with U+001F. Then
   normalize the joined text exactly as Python `" ".join(text.casefold().split())`.
   Apply the same normalization to each exact pre-registered term:
   `max_fields`, `max_part_size`, `field count`, `field size`, `resource limit`,
   `unbounded form`, `form parser`, and `parameter propagation`. The candidate
   predicate is true iff at least one normalized term is a substring of the
   normalized candidate text;
4. independent human adjudication later decides whether it actually identifies
   the semantic signature above.

This deterministic string procedure is only a candidate-selection rule. It is
never, by itself, a confirmed true positive. A finding about an unrelated
defect, even in the same file, is not a positive-control detection.

## 6. Frozen toolchain and lane

Lane: `deterministic_static_lane_no_llm`

Pinned toolchain:

| component | pin |
|---|---|
| `mumei` commit | `becfff7bcabd343dc3539afed9efd8711ab5917d` |
| `mumei` binary sha256 | `cea02126aaf1edb4c77cfe6bf259a3d2cf0be8ac5363bff2b61b655ec89e8947` |
| `mumei` version | `mumei 0.7.4` |
| `mumei-agent` commit | `4bd93e39687621f74a34ffe72ec00b2a803249f3` |
| `mumei-agent` `uv.lock` sha256 at that commit | `89ddf15f27dd59e8655ba043c3df292e4a05ac98fe2087ee7e08c3c4652b52c8` |
| `mumei-agent` `pyproject.toml` sha256 at that commit | `ecbd79675763d7688bbee32ff4fc150e978879ab275bb833a841e9fad722a193` |
| Python runtime | `3.12.16` |
| `mumei-demo` commit | this pre-registration's merge commit on `main` |

Mandatory environment/process constraints:

- `LLM_API_KEY` and `OPENAI_API_KEY` are unset in the audit process environment;
- `MUMEI_SPEC_CACHE_DIR` is explicitly set to the empty string;
- `PYTHON_DOTENV_DISABLED` is explicitly set to `1` so `.env` files in any ancestor directory cannot re-inject unset credentials;
- the pinned `mumei-agent` checkout contains no `.env` file and its environment is built from the pinned `uv.lock`/`pyproject.toml` bytes;
- `MUMEI_BIN` points exactly at the pinned binary whose SHA-256 is above;
- no LLM provenance sidecar is expected because zero LLM calls are permitted;
- forbidden flags: `--enable-native-replay`, `--enable-body-port`,
  `--auto-heal`, `--auto-migrate`;
- no target build, install, import, test, server, exploit, or native replay is
  permitted.

Frozen audit command shape, instantiated once per run:

```bash
env -u LLM_API_KEY -u OPENAI_API_KEY \
  MUMEI_SPEC_CACHE_DIR= \
  PYTHON_DOTENV_DISABLED=1 \
  MUMEI_BIN=<pinned-mumei-binary> \
  PYTHONPATH=<pinned-mumei-agent-checkout> \
  <python> -m agent audit \
    --code-file <absolute-artifact-input-dir> \
    --language python \
    --format json \
    --output <artifact-root>/<run>.audit.json \
    --sarif-output <artifact-root>/<run>.sarif.json \
    --fail-on never \
    > <artifact-root>/<run>.stdout.txt 2> <artifact-root>/<run>.stderr.txt
```

The two run identifiers are exactly `starlette_form_vulnerable` and
`starlette_form_patched`. Invocation order is fixed: vulnerable first, patched
second, and both outputs are preserved regardless of the first result. Each
audit process has a pre-registered external wall-clock limit of 10 minutes; an
external timeout voids the measurement and permits no repeat under this cohort.
Input snapshots must be extracted with `git show
<pinned-commit>:<pinned-path>`. Extraction must verify every pre-registered byte count, SHA-256, and upstream
blob object id before audit invocation.

Each audit process runs in a fresh empty ephemeral working directory outside
the evidence artifact root. The audit reads the artifact-resident pinned input
directory directly through an absolute path; no input copy is used. The audit
JSON, SARIF, stdout, and stderr outputs are written directly to their final
evidence-root filenames through absolute paths. The `.mumei/execution-log.jsonl`
side effect remains in the ephemeral working directory, is not vendored, and is
not measurement evidence. This procedure avoids both the closed-artifact-set
violation from the execution-log side effect and any evidence byte copying.

## 7. Closed execution artifact set

Artifact root: `proofs/oss_positive_control_starlette_form_limit`

After execution the root must contain exactly these files and no others:

- `target_manifest.json` (this pre-registered manifest, unchanged)
- `starlette-LICENSE.md`
- `input_snapshot_manifest.json`
- `run_manifest.json`
- `inputs/vulnerable/starlette/formparsers.py`
- `inputs/vulnerable/starlette/requests.py`
- `inputs/patched/starlette/formparsers.py`
- `inputs/patched/starlette/requests.py`
- `starlette_form_vulnerable.audit.json`
- `starlette_form_vulnerable.sarif.json`
- `starlette_form_vulnerable.stdout.txt`
- `starlette_form_vulnerable.stderr.txt`
- `starlette_form_patched.audit.json`
- `starlette_form_patched.sarif.json`
- `starlette_form_patched.stdout.txt`
- `starlette_form_patched.stderr.txt`
- `triage_verdicts.json`

`triage_verdicts.json` is the adjudication artifact. Before independent human
adjudication exists it must state that confirmation is absent; it must not
manufacture human approval. If execution evidence is published before human
adjudication, all candidate/true-positive status remains explicitly
unconfirmed.

### 7.1 Required artifact shapes

The execution implementation may not invent alternate top-level shapes after
seeing findings. JSON artifacts must use exactly the keys below; no additional
keys are permitted. These shapes are operational evidence containers only and
do not themselves establish correctness or finding truth.

`input_snapshot_manifest.json` exact top-level keys:

- `target_manifest_sha256` — SHA-256 of `target_manifest.json`
- `extracted_at_utc` — extraction timestamp
- `extraction_method` — exactly `git-show-read-only`
- `files` — array with exactly one row per scoped input file; each row has
  exactly `run_id`, `artifact_path`, `source_path`, `source_commit`,
  `upstream_git_blob_sha1`, `bytes`, and `sha256`

`run_manifest.json` exact top-level keys:

- `target_manifest_sha256`
- `started_at_utc`
- `completed_at_utc`
- `mumei_demo_commit`
- `toolchain` — exact echo of the manifest toolchain object
- `environment_checks` — exactly the boolean keys `llm_api_key_absent`,
  `openai_api_key_absent`, `mumei_spec_cache_dir_empty`,
  `python_dotenv_disabled`, `dotenv_absent_in_mumei_agent_checkout`, `mumei_binary_sha256_match`,
  `uv_lock_sha256_match`, `pyproject_sha256_match`, and
  `python_version_match`
- `runs` — exactly two rows in fixed vulnerable-then-patched order; each row
  has exactly `run_id`, `order`, `command`, `workdir`, `input_dir`,
  `audit_json`, `sarif_json`, `stdout`, `stderr`, `exit_code`,
  `duration_seconds`, and `external_timeout_seconds`; `input_dir` is the
  artifact-relative pinned input directory (`inputs/vulnerable/starlette` or
  `inputs/patched/starlette`); `<absolute-artifact-input-dir>` is exactly the
  absolute path to that directory. With `--fail-on never`, zero is the expected
  process exit code; a nonzero exit code is process/operational failure surface
  and prevents a vulnerable-run machine-surface miss. `duration_seconds` must be
  nonnegative and must not exceed `external_timeout_seconds`; exceeding the
  external wall-clock bound is inconsistent with the runner contract and is
  fail-closed evidence/void surface, not a machine-surface miss

`triage_verdicts.json` exact top-level keys:

- `target_manifest_sha256`
- `adjudication_state` — one of `pending_independent_human`, `partial`, or
  `complete`
- `positive_control_detection_state` — one of the five states defined below
- `rows` — one row per machine finding, or an empty array when there are no
  machine findings; each row has exactly `run_id`, `file`, `finding_index`,
  `fingerprint`, `bucket`, `candidate_match`, `adjudicator`, `source_lines`,
  and `rationale`

A machine finding means an entry in the audit JSON top-level `findings` array.
`finding_index` is the zero-based index in that array and `fingerprint` is the
finding fingerprint copied verbatim. `candidate_match` is boolean and records
only the pre-registered candidate-selection rule, never truth. `source_lines`
is an array of pinned source line references and is empty before adjudication.
`rationale` is a non-empty string.

The pinned audit output must expose a recognized verification-status surface:
directory and per-file `verification_status` values in exactly `verified`,
`refuted`, `unverifiable`, or `no_runtime_atoms`; optional per-file
`function_verification` values in exactly `verified`, `refuted`, `unverifiable`,
or `blocked`; and optional directory `function_verification` as a mapping from
file label to that same per-function mapping. Missing, malformed, or unknown
verification-status vocabulary is malformed evidence/void surface, never a
machine-surface miss.

Before human adjudication, `adjudicator` must be null, `bucket` must not be
`positive_control_true_positive`, `positive_control_candidate_refuted`,
`false_positive`, or `unrelated_true_defect`, and rationale must state that
independent human adjudication is pending. After
adjudication, `adjudicator` is a pseudonymous reviewer identifier, never an
automated identity.

## 8. Attempt, void, and no-repeat rules

Exactly one audit invocation per run is permitted after input pinning succeeds.

The measurement is void and must not be repeated under this cohort if any of
the following occur:

1. an audit invocation deviates from the frozen command shape or forbidden
   flags appear;
2. an input byte count, SHA-256, git blob, commit, tag role, file list, or
   artifact filename differs from this pre-registration;
3. either audit process has an `llm_usage` representation other than absent/null/`calls: 0`, any LLM key is set, `PYTHON_DOTENV_DISABLED` is missing or not `1`, any file result has `spec_extraction_llm` other than exactly `false`, any finding has evidence tier `llm_hypothesis`, or any LLM provenance sidecar exists. `llm_usage` absent/null means only zero recorded usage and is not, by itself, proof of zero LLM calls;
4. target code is built, installed, imported, tested, served, exploited, or
   natively replayed;
5. an audit invocation starts before the pre-registration merge commit exists;
6. output content is inspected and then the run is repeated, edited, or
   selectively discarded;
7. any artifact is missing, extra, malformed, or overwritten after inspection;
8. either audit process exceeds the 10-minute external wall-clock limit;
9. an operational/extraction error is hidden rather than reported as
   `environment_or_budget_failure` or `unsupported_or_inconclusive`.

A pre-audit infrastructure failure before either audit process starts (for
example, a git object fetch failure) may be recorded as `not_executed` and the
measurement may be attempted once later, but no audit output may exist from the
failed setup. Once either audit process starts, its output must be preserved
regardless of outcome.

## 9. Outcome taxonomy and reporting endpoints

Every machine finding is classified into exactly one row in
`triage_verdicts.json`:

| bucket | meaning |
|---|---|
| `positive_control_candidate_unconfirmed` | pre-registered candidate on vulnerable run, not yet independently confirmed |
| `positive_control_true_positive` | candidate independently human-confirmed as identifying the semantic signature |
| `positive_control_candidate_refuted` | candidate independently human-refuted as not identifying the semantic signature |
| `unadjudicated_machine_finding` | machine finding that is not a positive-control candidate and has not yet received independent human adjudication |
| `unrelated_true_defect` | human-confirmed real defect unrelated to the positive-control signature |
| `false_positive` | human-refuted finding |
| `unsupported_or_inconclusive` | unsupported construct, parser limitation, solver unknown/timeout, or insufficient evidence |
| `environment_or_budget_failure` | toolchain/process/budget failure |

Before independent human adjudication, bucket assignment is deterministic and
uses only the machine finding plus the pre-registered candidate rule: a
vulnerable-run candidate is `positive_control_candidate_unconfirmed`. Otherwise,
the finding `message` is normalized with the same casefold/whitespace rule as
candidate matching. If it contains `mumei verify failed to start`, or contains
one of `timeout`, `timed out`, or `deadline exceeded` together with one of
`mumei`, `z3`, `solver`, `verify`, or `verification`, it maps to
`environment_or_budget_failure`. Otherwise, if it contains `mumei verify failed`,
`status=unknown`, `solver unknown`, `z3 unknown`, `input_error`, or
`inconclusive`, it maps to `unsupported_or_inconclusive`. Otherwise `evidence_tier: environment` or
`triage_bucket: operational` maps to `environment_or_budget_failure`; otherwise
`evidence_tier: unsupported_extraction` or `triage_bucket: model_limitation`
maps to `unsupported_or_inconclusive`; every other machine finding is
`unadjudicated_machine_finding`. This operational mapping is not human truth
adjudication and does not confirm or refute any finding.

Positive-control detection state is exactly one of:

- `missed_no_machine_candidate` — no pre-registered machine candidate exists in
  the vulnerable run; the vulnerable-run extraction/failure surface is complete
  (`extraction_summary.status` is `full_success`, with no errors or rate-limited
  skips); the vulnerable audit process exit code is zero; the vulnerable run has
  no environment/extraction failure rows; and its verification surface is
  complete and conclusive (directory `verification_status` is `verified` or
  `refuted`, every file result is `verified` or `refuted`, and every present
  per-function status is `verified` or `refuted`). If the directory status is
  `refuted`, a non-empty directory `function_verification` projection with only
  conclusive statuses is required; if a file status is `refuted`, a non-empty
  per-file `function_verification` projection with only conclusive statuses is
  required. Recognized directory/file verification statuses are exactly
  `verified`, `refuted`, `unverifiable`, and `no_runtime_atoms`; recognized
  per-function statuses are exactly `verified`, `refuted`, `unverifiable`, and
  `blocked`. `refuted` is a conclusive machine outcome for verification-surface
  completeness, not confirmation of defect truth; `unverifiable`, `blocked`,
  and `no_runtime_atoms` are incomplete or inconclusive for this endpoint.
  This is a machine-surface miss for this control without needing human
  confirmation;
- `inconclusive_environment_or_extraction` — no pre-registered machine candidate
  exists in the vulnerable run, but the vulnerable-run extraction/failure surface
  is incomplete (`extraction_summary.status` is not `full_success`, errors or
  rate-limited skips are present), the vulnerable audit process exit code is
  nonzero, the verification surface is incomplete or inconclusive under the rule
  above, or at least one vulnerable-run machine finding is classified
  `environment_or_budget_failure` or `unsupported_or_inconclusive`; this is not
  a machine-surface miss and not a detection;
- `candidate_unadjudicated` — at least one candidate exists but no valid
  independent human adjudication exists;
- `confirmed_detected` — at least one candidate is independently confirmed;
- `candidates_refuted` — all candidates are independently refuted.

The patched-run noise endpoint is the count and tier breakdown of findings on
`starlette_form_patched`, reported before and after human adjudication. If the
patched process exit is nonzero or its extraction/verification surface is
incomplete, that count is reported only as an incomplete operational surface,
not as a complete noise-surface measurement. Zero findings on the patched run
is not proof of correctness or defect absence; it is only zero machine findings
in this narrow scope.

## 10. Independent human adjudication boundary

No automated reviewer, LLM-simulated identity, producer self-review, rehearsal
verdict, or synthetic verdict sheet can convert a candidate into
`positive_control_true_positive` or classify patched-run findings as final true
or false positives. Conversion requires at least one real human adjudicator who
did not produce the machine output, did not select the target, and did not author the pinned audit implementation, and who inspects the pinned source bytes and
finding text under this protocol.

The adjudicator may see machine findings because their task is to classify
them, but they must record per-finding rationale tied to pinned source lines.
They must not edit raw audit outputs. Invalid or incomplete verdict sheets are
not scored. Until that happens, detection state can never be reported as
`confirmed_detected`, and no production acceptance claim may be made.

## 11. Execution report requirements

The execution report under `docs/analysis/` must include:

1. exact command invocations, timestamps, environment boolean checks, and
   attempt count;
2. a dedicated digest-pin table with byte count and SHA-256 for every file in
   the closed artifact set;
3. counts recomputed solely from pinned raw artifacts, with a deterministic
   offline recomputation command;
4. the positive-control detection state and explicit adjudication state;
5. explicit non-establishment boundaries from this document;
6. no secrets, environment dumps, credential values, exploit payloads beyond
   the already pinned source files, or unrelated local paths.

## 12. Digest-pin section for pre-registered inputs

These pins freeze input bytes before execution. They are not measurement
results.

| artifact | bytes | sha256 |
|---|---:|---|
| vulnerable `starlette/formparsers.py` | 11143 | `02ce7ad4d0c090cedc6fda32a8efe2b14bd40c24eba92f70aa9be7979a8606dc` |
| vulnerable `starlette/requests.py` | 12303 | `8ff5749426520d23b0ed5960ff591bcca59c32c3b2a4cf3543578a968b0b35f6` |
| patched `starlette/formparsers.py` | 12079 | `748b5a89cb7ab2a54b994b3cd9d96db0b5250f33c0481a193c807cc722257ec6` |
| patched `starlette/requests.py` | 12708 | `8691b01ae49ecfa085fe6419343678f73b77c92fc63a411106a77d8e9bf0ac44` |
| upstream `LICENSE.md` | 1518 | `dcb95677a02240243187e964f941847d19b17821cf99e5afae684fab328c19bf` |
