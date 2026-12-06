# Replay sidecar reconstruction — validation results (rounds 4-6)

Date: 2026-12-06. Scope: replay exactness evidence only; not correctness, adequacy, defect-detection quality, approval, or semantic-equivalence evidence. All divergences are disclosed; none are suppressed or reconciled after the fact.

## Method

Consumer-side closure per `2026-12-06-replay-sidecar-reconstruction-design.md`: z3 runtime fetched from the official Z3Prover/z3 4.14.1 public release (byte-verified against sidecar pin), port bytes verified in-git, executor rebuilt from pinned source commit `edc25008959581e34374a82fdf92a053106488ad` (byte-identity NOT achieved — rebuilt sha256 `0c211bf4745ef4f0bdaa75cf9132caf51d6947fcc1c0ec5e154f1e1a92b473e6` vs original pin `b2bc9b01808087994dac7b1642237d6a32d21aa291e4bfaabb4ce01c9f5bfe7f`; output-equivalence is the semantic guarantee), per-row re-execution comparing verdicts against recorded measurement rows.

## Results

| round | ports verified | rows replayed | reproduced | diverged | not_established |
|---|---|---|---|---|---|
| round4 | 41/41 exact | 34 | 31 | 3 | 0 |
| round5 | 41/41 exact | 31 | 28 | 3 | 0 |
| round6 | 75/75 exact | 31 | 25 | 6 | 0 |

Closure status: `fail_closed` for all three rounds — the closure machinery reports divergence honestly rather than forcing agreement.

## Divergence analysis

All divergences concentrate in two defects:

1. **TS03-D09** (all runs, all three rounds): recorded outcome buggy=**proven** — a recorded false acceptance (`is_false_acceptance: true`, training cohort). The rebuilt executor **refutes** the buggy variant. The false acceptance the original measurement recorded is NOT reproduced by the rebuilt executor.
2. **TS01-D07/run2** (round6 only): ~~same shape — recorded false acceptance not reproduced~~ **SUPERSEDED — factually wrong, see correction log entry 1 below.** The vendored round6 bytes record `buggy_outcome=inconclusive, fixed_outcome=inconclusive, is_false_acceptance=false` (held_out cohort, classification `not_established`) — there is no recorded false acceptance for this row.

Interpretation boundary (disclosed, not adjudicated): the divergences mean the original false acceptances were sensitive to executor/solver behavior — z3 solver nondeterminism, build drift, or environment sensitivity. The rebuilt executor does not reproduce them. This is evidence *about the fragility of those original false-acceptance rows*, not evidence that either executor is wrong; verdict-level replay cannot adjudicate which behavior is correct, and this report does not attempt to. Confirmatory-cohort rows reproduced without divergence in all rounds.

## Honest limitations

- executor byte-identity not achieved; semantic guarantee is output-equivalence only
- z3 public-channel trust is distribution-channel trust (digest proves byte identity with producer usage, not upstream correctness)
- vacuity witness regeneration is `not_implemented` — deferred as honest boundary; verdict-level replay does not re-verify witness capture semantics
- rows absent from all `report.*.json` cohort files cannot be replay-compared; coverage is disclosed per-round in the machine-readable reconstruction report
- solver nondeterminism means replay exactness is a behavioral-proximity claim, not a proof of identical execution

## Correction log

### Entry 1 — 2026-12-06: TS01-D07/run2 divergence mischaracterized (consumer-pilot#319 finding)

The original divergence analysis above claimed TS01-D07/run2 was a "recorded false acceptance not reproduced", in the same shape as TS03-D09. **This was wrong.** Direct inspection of the vendored round6 measurement bytes (`evidence/iteration2/round6/report.held_out.json`, row reference `rows[id=TS01-D07,run=2]`) shows:

- `buggy_outcome = inconclusive`, `fixed_outcome = inconclusive`
- `is_false_acceptance = false`, `classification = not_established` (held_out cohort, not training)

The divergence is of a different shape: the recorded measurement was **inconclusive/not-established**, and the rebuilt-executor replay produced definite verdicts (buggy=refuted, fixed=proven — the correct-behavior pattern). This is a not-established→definite refinement under replay, not a non-reproduced false acceptance. It does not share TS03-D09's interpretation (a recorded buggy=proven false acceptance that replay refutes). TS03-D09's characterization is unchanged: vendored bytes across rounds 4-6 show `buggy_outcome=proven, is_false_acceptance=true` in the training cohort for all its runs.

Root cause of the error: the producer narrative generalized the TS03-D09 shape to TS01-D07/run2 without per-row byte inspection. Consumer re-verification (consumer-pilot#319) caught the mismatch; bytes are authoritative. The replay counts themselves (round6: 25 reproduced / 6 diverged) are unaffected — the correction is interpretive, not numerical.

Additionally, the machine-readable reconstruction reports referenced by this validation doc are now committed as additive evidence under `evidence/iteration2/replay_reconstruction/` with sha256 pins in `MANIFEST.json`, closing the independent-verifiability gap (consumer-pilot#319 finding 1).

