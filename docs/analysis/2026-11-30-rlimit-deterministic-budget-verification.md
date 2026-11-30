# rlimit-deterministic budget verification (mumei#1597, POLICY 62)

Measured 2026-11-30 against mumei develop `d185ef17` (rlimit-dominant machine-TV solver budgets, verdicts load-independent).

## Result: zero pin drift across three consecutive full runs

`run_machine_tv_bench.py` (71 cases × buggy/fixed) executed three times sequentially:

| run | pin diffs | bench wall (s) | TS02-D05 fixed |
|---|---|---|---|
| 1 | 0 | 164 | proven / accepted |
| 2 | 0 | 151 | proven / accepted |
| 3 | 0 | 152 | proven / accepted |

- **TS02-D05 is stably accepted** across all three runs — the R1 exact Int re-encoding verdict is reproducible, not a borderline artifact.
- **No realignment needed**: all 71 cases match the committed pins exactly in every run.
- Kill-rate safety reconfirmed: buggy outcomes unchanged in all runs.
- Wall-clock variance 151–164 s (±4% band) is unchanged from pre-#1597 — POLICY 62 makes budgets load-independent without a material cost shift at this machine's load profile.

No consumer action required; pins and aggregate expectations are unchanged.
