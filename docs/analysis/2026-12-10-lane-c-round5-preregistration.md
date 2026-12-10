# Lane C round 5 pre-registration: post-#1721 extraction-focused remeasurement

This document fixes the protocol of a fifth Lane C (LLM-mode specimen audit)
round before any of its invocations run. It is committed and merged first; the
measurement, its evidence directory and its report land in a separate PR
afterwards. Nothing in this round edits the round-1, round-2, void round-3, or
round-4 records or the committed `specimens/*/audit/with-llm/` artifacts.

## Question and claim boundary

Round 4 measured 44 `spec_extraction_gaps`, all with kind
`garbled_comparison_operators` and action `clause_not_extracted`, across 14
partial files; all 14 partial files were `unverifiable`. After the round-4
mumei-agent pin, #1681 added narrowly bounded normalization for explicitly
boolean-shaped `==>` clauses while keeping ambiguous malformed clauses
fail-closed extraction gaps, and #1721 (merge commit
`cb686aa81ca5cf94748e4fb4b94317c26101b08b`) made extraction prompts require
canonical `=>` implication, prohibit `==>`/`<=>`, and invalidate pre-fix cache
entries through schema version 4.

Round 5 asks a narrow extraction question: under the same Lane C corpus and
runner protocol, does the post-#1721 mumei-agent `develop` lane reduce or
eliminate the round-4 `garbled_comparison_operators` extraction bottleneck?

This is not a detection-performance improvement claim. It is not evidence of
correctness, semantic equivalence, defect absence, production acceptance, or
general LLM behavior. LLM-lane findings remain hypothesis evidence and are not
verified results. Because the measurement uses the execution-time
`origin/develop` lane, any difference from round 4 is evidence about that lane
as a bundle, not isolated causal proof of #1721 alone.

## Frozen inputs

| input | pin |
|---|---|
| mumei-demo | merge commit of this pre-registration PR, checked out as a scratch worktree (`git worktree add`); the report records the exact commit |
| specimen corpus | the same 21 specimens as round 4; `specimens` git tree `6ebe36c3635beb11acf69a4aceaf9dd73a084ea2`, identical to round 4 |
| round driver | `scripts/lane_c_round.py` git blob `a706fa4b7d68084926188d0e5005e19b2889b075`, identical to round 4 |
| specimen runner | `scripts/run_specimen_audits.py` git blob `ca2b9c8322fb0abd0d40b96aa8681e3b68f9b424`, identical to round 4 |
| mumei-agent | after `git fetch origin` and before the first specimen invocation, resolve `origin/develop`, record its full commit, and check out that exact commit detached in a clean worktree (`git status --porcelain` empty) with no further fetch or branch update before the round; it must contain #1721 merge commit `cb686aa81ca5cf94748e4fb4b94317c26101b08b`; the report records the full commit and the post-round-4 `agent/` changes in that pin |
| mumei | `fb5b4652fe9f80d6159bcbdb1fe71e654f8c31b3` (`mumei 0.7.3`) in a clean worktree, debug build, LLVM 17 — unchanged from round 4 to minimize verifier drift in the secondary extraction-status comparison |
| model | `openai/gpt-6-luna` via OpenRouter (`LLM_BASE_URL=https://openrouter.ai/api/v1`, `LLM_MODEL=openai/gpt-6-luna`) |
| temperature | `0`, set by the driver as `LLM_TEMPERATURE=0` for every audit (`--llm-temperature 0`) and recorded in `run.json` (`protocol.llm_temperature`, `pins.llm_temperature`) |
| key | `LLM_API_KEY` bound for the run only; `OPENAI_API_KEY` unset; only set/unset booleans may be recorded |
| adjudication | none in this round; findings stay raw |

The 21 specimens are `go-01-inventory-api`, `go-02-logscan-cli`,
`go-03-auth-gateway`, `py-01-expense-tracker`, `py-02-report-cli`,
`py-03-ledger-api`, `py-04-doc-vault`, `py-05-intutils`,
`py-06-payment-posting`, `py-07-seq-posting`, `py-08-payout-split`,
`rs-01-bank-core`, `rs-02-kv-server`, `rs-03-matrix-tool`,
`sol-01-token-vault`, `sol-02-auction`, `sol-03-staking-rewards`,
`ts-01-task-board`, `ts-02-url-shortener`, `ts-03-invoice-cli`, and
`ts-04-invoice-discount`.

No specimen may be added or removed. N is fixed at 21 specimens. If the
specimen tree or either runner blob differs at measurement time, the round
must not start.

## Cache policy

The pinned mumei-agent checkout must have extraction cache schema version 4
(`_SPEC_CACHE_SCHEMA_VERSION = 4` in `agent/code_to_spec.py`) and must retain
the behavior that an empty `MUMEI_SPEC_CACHE_DIR` disables the cache through
`os.getenv("MUMEI_SPEC_CACHE_DIR") or None`. `agent/config.py` must also still
call `load_dotenv()` without `override=True`, so an explicitly exported empty
environment value cannot be replaced from `.env`. If any of these conditions
is not true, the round must not start and the protocol owner must decide
whether a new pre-registration is required.

The measurement runs with `MUMEI_SPEC_CACHE_DIR=` (explicitly empty) exported
in the environment of `scripts/lane_c_round.py`, so every audit invocation
inherits cache-disabled behavior and a pre-round `.env` cannot silently
re-enable it. No existing cache directory is reused. Before the first specimen
invocation, the operator records a `cache-policy.json` evidence file containing
only booleans and commit/blob identifiers: whether the variable is present,
whether it is empty, the pinned mumei-agent commit, the blob ids of
`agent/code_to_spec.py` and `agent/config.py`, and the schema version integer.
No environment dump or secret value is recorded.

## Procedure

Before measurement starts, capture an OpenRouter preflight with
`scripts/capture_openrouter_preflight.py` using the frozen model, endpoint and
temperature. The round starts only when all of the following hold:

- HTTP status is 200;
- `metadata.json` has `ok: true`;
- `compatibility_dropped` is empty, in particular temperature was not dropped;
- no provider key echo was detected;
- the preflight output directory did not already contain evidence files.

The preflight is not a specimen attempt. Its `metadata.json` and
`response-body.bin` are vendored in the round evidence directory and digest
pinned. No request headers or key material are recorded.

Run mode, from the scratch worktree:

```
MUMEI_SPEC_CACHE_DIR= python3 scripts/lane_c_round.py \
  --round-dir docs/analysis/evidence/lane-c-round5-2026-12-10 \
  --worktree <scratch worktree> --mumei-bin <abs mumei> \
  --mumei-agent-repo <mumei-agent at the execution-start origin/develop pin> \
  --mumei-repo <mumei at fb5b4652fe9f80d6159bcbdb1fe71e654f8c31b3> \
  --llm-temperature 0
```

Pre-registered constants, unchanged from round 4 (the driver records them in
`run.json` and refuses to resume a round whose protocol or pins differ):

- retry cap: 10 attempts per specimen; 4 specimens in parallel; 900 s per
  audit call, 3900 s per runner invocation;
- an attempt succeeds only when the runner exits 0, writes `coverage.json`,
  and every `audit.json` it wrote (planted and `fixed/`) records at least one
  LLM call; the runner's own fail-closed checks count as failures;
- the first successful attempt is the specimen's only data set; a specimen is
  never re-run after a success, and no attempt is discarded;
- before every attempt the scratch output directory is removed;
- a specimen that exhausts the cap is `not_measured` and stays in every table;
- attempts are consumed whatever the failure cause.

Any explicit provider HTTP 4xx/5xx error recorded in an invocation log or
audit artifact, any provider authentication/billing error, any provider-wide
failure, or any `no LLM calls recorded` attempt voids the whole round. A void
round is not resumed or selectively continued; its report is a void record and
any later measurement requires a new pre-registration. Transport timeouts
localized to one specimen consume attempts under the normal retry rule and are
not automatically provider-wide unless repeated across specimens at the same
time.

Every invocation's exit code, timing, stdout and stderr is vendored under
`invocations/<specimen>/` with checkout paths redacted; the driver fails
closed if a provider key value appears in any log or artifact. Successful
artifacts are copied to `artifacts/<specimen>/`.

Summarize mode derives `summary.json` and `MANIFEST.sha256`:

```
python3 scripts/lane_c_round.py --summarize \
  --round-dir docs/analysis/evidence/lane-c-round5-2026-12-10 \
  --round-label round5 \
  --baseline-rev 412032fa^ --round1-rev 412032fa --round1-agent-prefix 3cd149c4 \
  --prior-round round4=dfafcf3fbb736d58081aafc60963f59e5b5b0e92:docs/analysis/evidence/lane-c-round4-2026-12-06
```

`412032fa^` and `412032fa` are the baseline and round-1 revisions used by
rounds 2 and 4. `dfafcf3fbb736d58081aafc60963f59e5b5b0e92` is the round-4
evidence merge (#792); a specimen counts as round-4 measured when that commit
holds its `artifacts/<specimen>/coverage.json`. The git blob id and sha256 of
every coverage file read is recorded in `summary.json`.

## Round-4 baseline digest pins

The round-4 baseline evidence root is
`docs/analysis/evidence/lane-c-round4-2026-12-06` at merge commit
`dfafcf3fbb736d58081aafc60963f59e5b5b0e92`. Its top-level artifact pins are:

| artifact | sha256 | bytes |
|---|---:|---:|
| `run.json` | `925c028d96156854db0718e233fa0132ae5a3c2aa215bbfeb6c4a2f0037621cd` | 2130 |
| `summary.json` | `a023b2283dd1b9ab18dc0f2ab70d9207090a8e8b7e0ca02f8dbf6ed0296433e1` | 52401 |
| `MANIFEST.sha256` | `558f97aee9623ab0b03f4a950c3688062ecd63d821ae0605a7842c890aa3fbda` | 21136 |

These top-level pins do not replace the per-artifact pins in the round-4
report; they identify the baseline evidence root whose raw `audit.json` bytes
yield the fixed 44-gap / 14-partial-unverifiable comparison values.

## Endpoints fixed in advance

### Primary endpoint: extraction gaps

The primary endpoint is the total count of extraction-gap rows in successful
round-5 `audit.json` artifacts (planted and `fixed/`) with:

- `kind == "garbled_comparison_operators"`; and
- `action == "clause_not_extracted"`.

The fixed comparison baseline is round 4: 44 such rows. The count is computed
independently from raw `audit.json` bytes, not solely from summary prose. The
total number of all round-5 `spec_extraction_gaps` is also reported so a shift
to a different extraction failure kind cannot hide behind the primary endpoint.

Pre-registered reading rule for this single run:

- 0 unrecovered `garbled_comparison_operators` gaps and 0
  `canonical_implication_surface` additive transformation rows: no recurrence
  of the round-4 bottleneck is observed in this run;
- 0 unrecovered gaps but one or more `canonical_implication_surface`
  transformation rows: malformed-operator generation still occurred, but the
  normalization lane prevented extraction loss in this run; this is mitigation,
  not elimination of the upstream generation defect;
- more than 0 and fewer than 44 unrecovered gaps: reduction only, not
  resolution;
- 44 or more unrecovered gaps: no reduction relative to round 4.

This reading rule is bounded to the measured run and corpus. It is not a proof
that recurrence is impossible.

### Secondary endpoints: partial and unverifiable extraction status

Across all successful round-5 `audit.json` artifacts, report:

1. the number of files whose extraction status is `partial`, using the same
   fallback as the round driver when the field is absent (`full` when
   `spec_extracted` is true, otherwise `failed`);
2. how many of those partial files have `verification_status: "unverifiable"`;
3. the same counts split into planted and `fixed/` variants;
4. the count of `spec_extraction_transformations` rows whose `kind` is
   `canonical_implication_surface` and whose `action` is `clause_normalized`,
   including their producer-recorded source atom, clause, operators and
   boundary fields.

The fixed round-4 comparison values are 14 partial files and 14 partial files
that are unverifiable. These secondary endpoints are descriptive. They do not
become correctness or verification-performance claims.

### Exploratory-only detection cohort

Detection cohorts are exploratory only: completion, symmetric round-5 versus
round-4 detected-defect totals and IDs for specimens measured in both rounds,
fixed-variant false alarms labelled raw and unadjudicated, and whole-corpus
totals. No detection result is a headline or acceptance endpoint, and no
detection improvement claim is made.

## Completeness and outcome reporting rules

A complete extraction measurement has successful artifacts for all 21
specimens. If any specimen is `not_measured`, the round report must mark the
extraction comparison incomplete, keep that specimen visible in every table,
and avoid any roadmap-completion claim.

The report is `docs/analysis/YYYY-MM-DD-lane-c-round5-remeasurement.md` with a
dedicated digest-pin section covering `run.json`, `summary.json`,
`MANIFEST.sha256`, preflight `metadata.json` and `response-body.bin`,
`cache-policy.json`, every `coverage.json` and `audit.json` the numbers derive
from, and every file under `invocations/`, including each `attempts.jsonl`,
stdout log and stderr log. Each pin records sha256 and byte length. The
report also pins the canonical patch digest of the evidence PR merge:
`patch_digest_input = git diff --binary --full-index <merge>^1 <merge>` with
its sha256, byte count and git blob sha.

The report must state:

- that this was an extraction-focused remeasurement;
- that LLM-lane findings remain hypotheses, not verified results;
- that temperature 0 is a fixed request parameter, not proof of deterministic
  provider behavior;
- the exact mumei-agent execution-start commit and which other post-round-4
  `agent/` changes (before or after #1721) make causal isolation of #1721
  impossible;
- the cache schema v4 / disabled-cache evidence and its producer-generated
  limitation;
- any provider, retry, incomplete-measurement, or artifact-redaction
  limitation.

No post hoc endpoint, cohort, specimen-count, or comparison-baseline change is
permitted. If a needed protocol correction is discovered before the first
specimen invocation, this pre-registration must be amended in a reviewed PR
before measurement. If it is discovered after the first invocation, the round
is void rather than redefined.

The canonical `specimens/*/audit/with-llm/` artifacts, scoreboard, and prior
round records are not modified.
