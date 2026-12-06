# Lane C round 4 pre-registration: LLM-mode specimen audit at temperature 0

This document fixes the protocol of a fourth Lane C (LLM-mode specimen audit)
round before any of its invocations run. It is committed and merged first; the
measurement, its evidence directory and its report land in a separate PR
afterwards. Nothing in this round edits the round-1 record
([2026-12-06-lane-c-llm-remeasurement.md](2026-12-06-lane-c-llm-remeasurement.md)),
the round-2 record
([pre-registration](2026-12-06-lane-c-round2-preregistration.md),
[report](2026-12-06-lane-c-round2-remeasurement.md),
`docs/analysis/evidence/lane-c-round2-2026-12-06/`), the void round-3 record
([pre-registration](2026-12-06-lane-c-round3-preregistration.md),
[void record](2026-12-06-lane-c-round3-void.md),
`docs/analysis/evidence/lane-c-round3-2026-12-06/`), or the committed
`specimens/*/audit/with-llm/` artifacts. This is v0.7.4 readiness evidence.

## Why a new round

Round 3 ([pre-registration](2026-12-06-lane-c-round3-preregistration.md),
[void record](2026-12-06-lane-c-round3-void.md)) is void. The OpenRouter key
reached its daily spend limit during the run. mumei-agent then fell back to its
deterministic path without reporting an error, and 14 of 21 specimens were
recorded as measured although they made no LLM call. This round asks the same
question as round 3, the corpus at temperature 0 compared with round 2, with
two changes made beforehand:

- The round driver fails an attempt when any of its `audit.json` reports
  records no LLM call (`llm_usage.calls` missing or 0), mumei-demo #779. Such
  an attempt consumes one of the 10 attempts like any other failure.
- The run starts only after a single chat completion with the frozen model,
  endpoint and `temperature: 0` returns HTTP 200. This preflight is not an
  attempt, and its response is not recorded beyond the status code.

Temperature 0 does not make a hosted model deterministic. This round does not
claim reproducibility; it removes one documented source of variance.

## Frozen inputs

| input | pin |
|---|---|
| mumei-demo | merge commit of this pre-registration PR (it includes the #779 gate), checked out as a scratch worktree (`git worktree add`); the report records the exact commit |
| mumei-agent | `f971acce` (develop, merge of #1679) |
| mumei | `fb5b4652` (develop, `mumei 0.7.3`), debug build, LLVM 17 — unchanged from round 2 |
| model | `openai/gpt-6-luna` via OpenRouter (`LLM_BASE_URL=https://openrouter.ai/api/v1`, `LLM_MODEL=openai/gpt-6-luna`) |
| temperature | `0`, set by the driver as `LLM_TEMPERATURE=0` for every audit (`--llm-temperature 0`) and recorded in `run.json` (`protocol.llm_temperature`, `pins.llm_temperature`) |
| key | `LLM_API_KEY` bound for the run only; `OPENAI_API_KEY` unset |
| corpus | all 21 specimens, planted defects and `DEFECTS.json` catalogs unchanged |
| runner | `scripts/run_specimen_audits.py --with-llm`, one specimen per invocation |
| adjudication | none in this round; findings stay raw |

The driver refuses `--llm-temperature` when the mumei-agent checkout has no
`LLM_TEMPERATURE` registration, so an older checkout cannot silently ignore it.

Tooling difference from round 2, disclosed in advance: mumei-agent develop
gained these commits touching `agent/` after the round-2 pin `3aae5c05`:

- `f971acce` Add LLM_TEMPERATURE for reproducible audit LLM sampling (#1679)
- `ac17b7ce` Exclude type contexts from dynamic key coverage rows (#1677)
- `5e58bfc7` Join exact mapping receiver branch writes (#1675)
- `b909c460` Model direct mapping get default guards (#1674)
- `c9abf1ba` Separate hybrid audit evidence lanes in reports (#1672)
- `669841f5` Capture structured mutation survivor evidence (#1671)

Some of them change the deterministic (no-LLM) analysis. A round-4 vs round-2
difference therefore reflects temperature, these commits and run-to-run model
variance together, and the report does not attribute it to temperature alone.

## Procedure

Run mode, from the scratch worktree:

```
python3 scripts/lane_c_round.py \
  --round-dir docs/analysis/evidence/lane-c-round4-2026-12-06 \
  --worktree <scratch worktree> --mumei-bin <abs mumei> \
  --mumei-agent-repo <mumei-agent at f971acce> --mumei-repo <mumei at fb5b4652> \
  --llm-temperature 0
```

Pre-registered constants, unchanged from round 2 (the driver records them in
`run.json` and refuses to resume a round whose protocol or pins differ):

- retry cap: 10 attempts per specimen; 4 specimens in parallel; 900 s per
  audit call, 3900 s per runner invocation
- an attempt succeeds only when the runner exits 0, writes `coverage.json`,
  and every `audit.json` it wrote (planted and `fixed/`) records at least one
  LLM call; the runner's own fail-closed checks count as failures. The last
  condition is new in this round (#779); every round-2 report meets it
- the first successful attempt is the specimen's only data set; a specimen
  is never re-run after a success, and no attempt is discarded
- before every attempt the scratch output directory is removed
- a specimen that exhausts the cap is `not_measured` and stays in every
  table
- attempts are consumed whatever the failure cause; if a provider-wide
  failure (authentication or billing) stops the run, the round is declared
  void in its report and a new round is pre-registered rather than resumed.
  A provider-wide failure includes the silent case seen in round 3: attempts
  of several specimens failing at the same time with `no LLM calls recorded`
  or HTTP 401/402/403 in their logs

Every invocation's exit code, timing, stdout and stderr is vendored under
`invocations/<specimen>/` with checkout paths redacted; the driver fails
closed if a provider key value appears in any log or artifact. Successful
artifacts are copied to `artifacts/<specimen>/`.

Summarize mode derives `summary.json` and `MANIFEST.sha256`:

```
python3 scripts/lane_c_round.py --summarize \
  --round-dir docs/analysis/evidence/lane-c-round4-2026-12-06 \
  --round-label round4 \
  --baseline-rev 412032fa^ --round1-rev 412032fa --round1-agent-prefix 3cd149c4 \
  --prior-round round2=d6667a20:docs/analysis/evidence/lane-c-round2-2026-12-06
```

`412032fa^` and `412032fa` are the baseline and round-1 revisions used by
round 2. `d6667a20` is the round-2 evidence merge (#765); a specimen counts
as round-2 measured when that commit holds its
`artifacts/<specimen>/coverage.json`. The git blob id and sha256 of every
coverage file read is recorded in `summary.json`.

## Analyses fixed in advance

1. Completion: measured / not_measured per specimen, attempts used and the
   distinct failure signatures, for all 21 specimens and separately for the
   five round-1 `not_measured` specimens
   (`specimens/rust/rs-01-bank-core`, `specimens/solidity/sol-03-staking-rewards`,
   `specimens/go/go-01-inventory-api`, `specimens/go/go-03-auth-gateway`,
   `specimens/typescript/ts-03-invoice-cli`).
2. Extraction profile per measured specimen (directory status, file
   `extraction_status` counts, `spec_extraction_gaps`), planted and fixed
   variants. Partial files are not counted as verified anywhere. Extraction
   gaps are reported, not worked on, in this round.
3. Primary comparison, round 4 vs round 2, symmetric: specimens measured in
   both rounds, totals and per-specimen detected defect IDs (same, gained,
   lost).
4. Round 4 vs baseline, symmetric, and round 4 vs round 1, symmetric. Round 3 is void and is not a comparison partner.
5. The five round-1 `not_measured` specimens vs their baseline.
6. Whole round-4 corpus totals.
7. Fixed-variant false alarms per cohort, labelled raw and unadjudicated.

No whole-cohort asymmetric rate is reported as a headline. If any specimen
stays `not_measured`, the report gives the comparison partner's detection of
the measured and unmeasured subsets so the selection effect is visible.

## Outcome reporting rules

The report is `docs/analysis/YYYY-MM-DD-lane-c-round4-remeasurement.md` with
a digest-pin section covering `run.json`, `summary.json`, `MANIFEST.sha256`,
every `coverage.json` and `audit.json` the numbers derive from, and every
invocation log, plus the canonical patch digest of the evidence PR merge:
`patch_digest_input = git diff --binary --full-index <merge>^1 <merge>` with
its sha256, byte count and git blob sha. LLM findings stay hypotheses in the
LLM lane; none is promoted to a verified result. The canonical
`specimens/*/audit/with-llm/` artifacts, the scoreboard and the round-1 and
round-2 records and the void round-3 record are not modified.
