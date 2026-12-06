# Lane C round 2 pre-registration: LLM-mode specimen audit with partial extraction

This document fixes the protocol of a new Lane C (LLM-mode specimen audit)
measurement round before any of its invocations run. It is committed and
merged first; the measurement itself, its evidence directory and its report
land in a separate PR afterwards. Nothing in this round edits the previous
round's record ([2026-12-06-lane-c-llm-remeasurement.md](2026-12-06-lane-c-llm-remeasurement.md),
merged in #748 and corrected in #749/#750) or the committed
`specimens/*/audit/with-llm/` artifacts it derives from. This is v0.7.4
readiness evidence.

## Why a new round

Round 1 completed 16 of 21 specimens. Five baseline-cohort specimens never
produced a complete audit after up to 14 attempts each, all on the same
operational signature, `malformed-extraction: ... garbled comparison
operators '==>'`:

- `specimens/rust/rs-01-bank-core`
- `specimens/solidity/sol-03-staking-rewards`
- `specimens/go/go-01-inventory-api`
- `specimens/go/go-03-auth-gateway`
- `specimens/typescript/ts-03-invoice-cli`

mumei-agent has since added partial extraction (mumei-agent#1660, #1662,
#1670): a clause garbled this way is omitted (replaced by the neutral `true`,
not reconstructed), recorded in `spec_extraction_gaps` with
`action: clause_not_extracted`, and the affected file is reported
`extraction_status: partial` and can no longer be `verified`. Combined
operator and split-hex corruption still blocks the whole atom, and the audit
exit-code boundary is unchanged. The question for this round is whether these
five specimens now complete, and what the full corpus looks like when every
specimen is measured with the same tooling.

## Frozen inputs

| input | pin |
|---|---|
| mumei-demo | merge commit of this pre-registration PR, checked out as a scratch worktree (`git worktree add`); the report records the exact commit |
| mumei-agent | `3aae5c05` (develop; contains #1660 `69a1a1f2`, #1662 `4f59d7b1`, #1670 `3fd3498e`) |
| mumei | `fb5b4652` (develop, `mumei 0.7.3`), debug build, LLVM 17 |
| model | `openai/gpt-6-luna` via OpenRouter (`LLM_BASE_URL=https://openrouter.ai/api/v1`, `LLM_MODEL=openai/gpt-6-luna`) |
| key | `LLM_API_KEY` bound for the run only; `OPENAI_API_KEY` unset so a stale value cannot shadow it (the round-1 environment hazard) |
| corpus | all 21 specimens, planted defects and `DEFECTS.json` catalogs unchanged |
| runner | `scripts/run_specimen_audits.py --with-llm` unchanged, one specimen per invocation |
| adjudication | none in this round; findings stay raw |

Sampling temperature: the instruction for this programme is a numeric
temperature of 0, but mumei-agent's audit path exposes no temperature setting
(no option or environment variable sets one), so requests use the provider
default. Changing that is outside Lane C and is not done mid-protocol; the
report discloses it, and it is one reason a single attempt's findings are not
treated as stable.

## Procedure

The driver is `scripts/lane_c_round.py`, added by this PR with offline
tests. Run mode, from the scratch worktree:

```
python3 scripts/lane_c_round.py \
  --round-dir docs/analysis/evidence/lane-c-round2-2026-12-06 \
  --worktree <scratch worktree> --mumei-bin <abs mumei> \
  --mumei-agent-repo <mumei-agent at 3aae5c05> --mumei-repo <mumei at fb5b4652>
```

Pre-registered constants (the driver records them in `run.json` and refuses
to resume a round whose protocol differs):

- retry cap: 10 attempts per specimen; 4 specimens in parallel; 900 s per
  audit call, 3900 s per runner invocation
- an attempt succeeds only when the runner exits 0 and writes
  `coverage.json`; the runner's own fail-closed checks (nonzero audit exit,
  `errors`, rate-limited skips) count as failures
- the first successful attempt is the specimen's only data set; a specimen
  is never re-run after a success, and no attempt is discarded
- before every attempt the scratch output directory is removed, so a failed
  attempt can never leave artifacts that a later attempt appears to produce
- a specimen that exhausts the cap is `not_measured` and stays in every
  table
- attempts are consumed whatever the failure cause; if a provider-wide
  failure (authentication or billing) stops the run, the round is declared
  void in its report and a new round is pre-registered rather than resumed
  with a different cap

Every invocation's exit code, timing, stdout and stderr is vendored under
`invocations/<specimen>/` with checkout paths redacted; the driver fails
closed and deletes the file if a provider key value appears in any log or
artifact. Successful artifacts are copied to `artifacts/<specimen>/`.

Summarize mode then derives `summary.json` and `MANIFEST.sha256` (sha256 and
size of every round file):

```
python3 scripts/lane_c_round.py --summarize \
  --round-dir docs/analysis/evidence/lane-c-round2-2026-12-06 \
  --baseline-rev 412032fa^ --round1-rev 412032fa --round1-agent-prefix 3cd149c4
```

`412032fa^` holds the pre-P0 baseline coverage (16 specimens, 12/171
detected, post-adjudication); `412032fa` is the round-1 merge (#748), where
a specimen counts as round-1 measured only if its coverage carries
mumei-agent `3cd149c4`. The git blob id and sha256 of every baseline and
round-1 coverage file read is recorded in `summary.json`.

## Analyses fixed in advance

1. Completion: measured / not_measured per specimen, attempts used, and the
   distinct failure signatures, for all 21 specimens and separately for the
   five round-1 `not_measured` specimens.
2. Extraction profile per measured specimen: directory `extraction_summary`
   status, file `extraction_status` counts, and the number of
   `spec_extraction_gaps`, for the planted and the fixed variant. Partial
   files are not counted as verified anywhere.
3. Primary comparison, round 2 vs baseline, symmetric: only baseline-cohort
   specimens measured in round 2, the same specimens on both sides.
4. Round 2 vs round 1, symmetric: only specimens measured in both rounds.
   Detection on a re-run of the same specimen also reflects run-to-run model
   variance, which the report states rather than attributes to tooling.
5. The five round-1 `not_measured` specimens vs their baseline, as their own
   cohort.
6. Whole round-2 corpus totals, reported without a comparison partner.
7. Fixed-variant false alarms per cohort, labelled raw and unadjudicated;
   they are not compared against the adjudicated baseline figure.

No whole-cohort asymmetric rate is reported as a headline. If any specimen
stays `not_measured`, the report gives the baseline detection of the
measured and unmeasured subsets so the selection effect is visible.

## Outcome reporting rules

The report is `docs/analysis/YYYY-MM-DD-lane-c-round2-remeasurement.md` with
a digest-pin section covering `run.json`, `summary.json`, `MANIFEST.sha256`,
every `coverage.json` and `audit.json` the numbers derive from, and every
invocation log, plus the canonical patch digest of the evidence PR merge:
`patch_digest_input = git diff --binary --full-index <merge>^1 <merge>` with
its sha256, byte count and git blob sha. LLM findings stay hypotheses in the
LLM lane; none is promoted to a verified result. The canonical
`specimens/*/audit/with-llm/` artifacts, the specimen READMEs, the scoreboard
and the round-1 report are not modified by the round.
