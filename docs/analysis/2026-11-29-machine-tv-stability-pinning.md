# Machine-TV stability pinning: design notes and first cross-machine validation

Date: 2026-11-29. Companion to [mumei-demo#374](https://github.com/mumei-lang/mumei-demo/pull/374) (merged), first slice of the [Wave 4 analysis](2026-11-29-wave4-machine-tv-analysis.md) recommendations.

## Motivation

The stability harness previously validated only repeat equality plus one positive control on a 10-case matrix. Two regression classes passed silently:

- cross-machine verdict drift on any non-matrix case (the repeat comparison only proves the same machine agrees with itself);
- fixed-acceptance regressions appearing identically in both runs of a single execution (repeat equality cannot detect a systematic drop).

## Pinning design

`scripts/machine_tv_stability_pins.json` pins, per case and per variant (buggy/fixed), the exact `(z3, native)` outcome tuple for all 71 benchmark cases, plus aggregate native-outcome counts. Baseline measured 2026-11-29 with two consecutive zero-diff full runs: fixed accepted 53/71, machine-boundary refutations 11, machine-outside-profile 4, inconclusive 3, buggy `source_refuted` 71/71, false acceptance 0.

Operational rules recorded in the pins file itself:

- A mismatch fails the check as a verdict-affecting regression or environment drift. It is never noise to re-pin blindly; re-pinning is a deliberate reviewed act.
- A case that ever shows load-dependent instability must move to `unpinned_cases` with a recorded reason — skipped per-case but still counted in the aggregate expectations, so instability cannot be hidden by unpinning.
- Pin loading is fail-closed: a missing or corrupt pins file exits the check with an error rather than silently degrading to the old behavior.

## First cross-machine validation

The integration workflow runs the harness on a fresh GitHub Actions runner that rebuilds mumei from source — a genuinely different machine from the measurement environment. On PR #374 the step passed on the first run with the committed pins, which is the first empirical evidence that the 71-case outcome tuples are reproducible cross-machine rather than being artifacts of one host's timing or toolchain. Continued green runs accumulate this evidence; any future failure of this step is now a signal worth investigating rather than noise.

## Cost

Dropping the 10-case `--only` matrix restriction means the full corpus runs twice per CI execution. Measured cost is roughly one to two minutes of parallelism-adjusted wall time (`--jobs 4` in CI). The legacy `MATRIX` constant was removed; the pins file is now the single source of case coverage, and `test_pins_cover_gap_cases_and_positive_control` keeps the historically important gap cases visibly covered.

## Deferred

ALU-core independent-semantics extension (the larger Wave 4 slice) is untouched here and pending a separate decision, per the roadmap session.
