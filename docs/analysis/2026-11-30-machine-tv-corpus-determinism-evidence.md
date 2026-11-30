# Machine-TV corpus determinism evidence (verifier policy 64)

Date: 2026-11-30. Status: evidence record for the v0.7.2 release decision.

## Question

After mumei-lang/mumei#1597 (rlimit-dominant budgets), #1602 (escalated probe cap
10M + Int lane cap decoupling) and #1604 (Int lane wall timeouts as fixed
backstops), is the machine-TV verdict of every corpus case independent of machine
load — and where does wall time land relative to harness ceilings?

## Method

- Verifier: mumei 0.7.2 built from develop at `702ae657` (post-#1604, policy 64).
- z3 runtime pinned to 4.14.1 via `LD_LIBRARY_PATH=/opt/z3-4.14.1/lib` for all runs
  (the verdict is solver-version sensitive; version pinning is tracked separately).
- Bench: `scripts/run_machine_tv_bench.py --jobs 2 --timeout 400`, all 71 cases,
  both ports (142 native measurements per run).
- Idle run: machine otherwise quiescent (loadavg1 0.67 at start).
- Saturated run: 4 CPU-burning spinner processes on the 2-core VM (2x
  oversubscription) for the whole bench.
- Byte-identity probe: per-case `accept-object` with `MUMEI_MACHINE_TV_TRACE=1`;
  the trace records tier/result/reason/rlimit per solver query. Two idle runs and
  two saturated runs per case, compared by md5 of the full trace.

## Result 1 — verdicts are load-independent across the whole corpus

**142/142 (case, port) verdicts identical between idle and saturated runs.**
No flips, no timeouts, no new inconclusives. Fixed-port outcome distribution in
both runs: 58 accepted, 10 source_recheck_refuted, 2 source_outside_profile,
1 inconclusive (GO02-D01, the known NIA-wall case). Buggy-port: 69 source_refuted,
2 source_outside_profile — zero false acceptances in either condition.

## Result 2 — wall time under saturation

Accept-object wall seconds, fixed port, top cases:

| case | idle | saturated | inflation |
|---|---|---|---|
| TS02-D05 | 41.8 | 110.7 | 2.6x |
| GO02-D01 | 20.6 | 20.9 | 1.0x |
| TS01-D12 | 10.3 | 11.1 | 1.1x |
| TS03-D05 | 10.2 | 10.3 | 1.0x |
| PY02-D08 | 9.4 | 30.0 | 3.2x |
| RS03-D03 | 4.7 | 14.5 | 3.1x |
| GO02-D02 | 3.0 | 8.3 | 2.8x |
| GO01-D05 | 2.9 | 8.2 | 2.9x |
| RS03-D02 | 2.2 | 7.1 | 3.3x |
| RS01-D04 | 2.1 | 7.2 | 3.4x |

Sum of fixed-port accept-object time: 123.7s idle → 279.2s saturated (~2.3x on a
2x-oversubscribed 2-core VM — close to linear in CPU starvation, as expected when
the rlimit cap rather than the wall clock is the binding constraint).

Ceiling-margin analysis:

- TS02-D05, the heaviest case, is 41.8s idle and 110.7s saturated at 2x
  oversubscription. Before #1602 it was ~83s idle and flipped to inconclusive or
  harness-timeout under load; it is now a stable `accepted` everywhere.
- Against the historical 120s harness ceiling the saturated margin is thin
  (110.7s vs 120s). The ceiling is a wall-clock artifact, so a slow enough machine
  can still time out — but the verdict pipeline itself no longer flips: a timeout
  is now purely a harness budget artifact, not solver nondeterminism, and raising
  the ceiling deterministically recovers the verdict.
- GO02-D01 saturates at 20.9s vs 20.6s idle because its inconclusive verdict is
  reached before any escalated-lane grind (see below) — it is dominated by the
  fixed z3 source-verification stage.

## Result 3 — byte-identical query sequences under load

`MUMEI_MACHINE_TV_TRACE` captures the exact solver-query sequence including
per-query rlimit consumption. For every case that exercises the escalated lane:

| case | queries | md5 idle run 1 | md5 idle run 2 | md5 saturated run 1 | md5 saturated run 2 |
|---|---|---|---|---|---|
| TS02-D05 fixed | 9 (escalated + int-reencoding) | 1ce74df7c0fcd69373357f602e7364a0 | identical | identical | identical |
| PY02-D08 fixed | 4 escalated | 61bde51d32808b01a54dac401a629fee | identical | identical | identical |
| RS03-D03 fixed | 3 escalated | fbb4caf1e7c66e7f85fbe6c290116bda | identical | identical | identical |

(TS02-D05 evidence carried over from the #1604 verification runs on the same
binary; re-confirmed here for PY02-D08/RS03-D03.) The trace includes the rlimit
consumed by each query, so byte-identity means not just the same decisions but
the same solver work — load inflates wall time only, never the verdict path.

GO02-D01 note: it emits zero escalated-lane trace lines — its inconclusive arises
in the recheck lane before escalation ("no object symbol correspondence
established"), so there is no rlimit-sensitive query sequence to compare; its
determinism is trivially structural.

## Caveats

- All measurements pin z3 4.14.1. Verdicts under the distro z3 4.8.12 can differ
  (TS02-D05 is accepted under 4.14.1, inconclusive under 4.8.12); solver-version
  pinning is a separate open workstream.
- Saturation here is CPU-only busy-loop noise. IO/memory pressure was not varied.
- The residual wall-clock dependence is exactly the harness ceiling: the solver
  pipeline is load-independent, the timeout integer is not.

## Appendix — full per-case wall table

<details>
<summary>142 rows</summary>

| case | port | verdict | accept wall s (idle) | accept wall s (saturated) |
|---|---|---|---|---|
| GO01-D02 | buggy | source_refuted | 0.0 | 0.0 |
| GO01-D02 | fixed | accepted | 1.6 | 4.4 |
| GO01-D03 | buggy | source_refuted | 0.0 | 0.0 |
| GO01-D03 | fixed | accepted | 0.2 | 0.7 |
| GO01-D04 | buggy | source_refuted | 0.0 | 0.0 |
| GO01-D04 | fixed | accepted | 0.1 | 0.3 |
| GO01-D05 | buggy | source_refuted | 0.0 | 0.0 |
| GO01-D05 | fixed | accepted | 2.9 | 8.2 |
| GO01-D06 | buggy | source_refuted | 0.0 | 0.0 |
| GO01-D06 | fixed | accepted | 0.1 | 0.5 |
| GO01-D07 | buggy | source_refuted | 0.0 | 0.0 |
| GO01-D07 | fixed | accepted | 0.3 | 0.7 |
| GO02-D01 | buggy | source_refuted | 0.0 | 0.0 |
| GO02-D01 | fixed | inconclusive | 20.6 | 20.9 |
| GO02-D02 | buggy | source_refuted | 0.0 | 0.0 |
| GO02-D02 | fixed | accepted | 3.0 | 8.3 |
| GO02-D03 | buggy | source_refuted | 0.0 | 0.0 |
| GO02-D03 | fixed | accepted | 0.2 | 0.5 |
| GO03-D06 | buggy | source_refuted | 0.0 | 0.0 |
| GO03-D06 | fixed | accepted | 0.1 | 0.4 |
| GO03-D07 | buggy | source_refuted | 0.0 | 0.0 |
| GO03-D07 | fixed | accepted | 0.2 | 0.5 |
| PY01-D03 | buggy | source_refuted | 0.0 | 0.0 |
| PY01-D03 | fixed | accepted | 1.1 | 3.6 |
| PY01-D05 | buggy | source_refuted | 0.0 | 0.0 |
| PY01-D05 | fixed | accepted | 0.1 | 0.3 |
| PY01-D08 | buggy | source_outside_profile | 0.0 | 0.0 |
| PY01-D08 | fixed | source_outside_profile | 0.0 | 0.0 |
| PY01-D10 | buggy | source_refuted | 0.0 | 0.0 |
| PY01-D10 | fixed | accepted | 0.1 | 0.3 |
| PY02-D02 | buggy | source_refuted | 0.0 | 0.0 |
| PY02-D02 | fixed | accepted | 2.0 | 6.9 |
| PY02-D04 | buggy | source_refuted | 0.0 | 0.0 |
| PY02-D04 | fixed | accepted | 0.1 | 0.5 |
| PY02-D05 | buggy | source_outside_profile | 0.0 | 0.0 |
| PY02-D05 | fixed | source_outside_profile | 0.0 | 0.0 |
| PY02-D08 | buggy | source_refuted | 0.0 | 0.0 |
| PY02-D08 | fixed | accepted | 9.4 | 30.0 |
| PY03-D01 | buggy | source_refuted | 0.0 | 0.0 |
| PY03-D01 | fixed | accepted | 0.2 | 1.0 |
| PY03-D02 | buggy | source_refuted | 0.0 | 0.0 |
| PY03-D02 | fixed | source_recheck_refuted | 0.1 | 0.2 |
| PY03-D03 | buggy | source_refuted | 0.0 | 0.0 |
| PY03-D03 | fixed | accepted | 0.1 | 0.3 |
| PY03-D05 | buggy | source_refuted | 0.0 | 0.0 |
| PY03-D05 | fixed | accepted | 0.2 | 0.6 |
| PY03-D06 | buggy | source_refuted | 0.0 | 0.0 |
| PY03-D06 | fixed | accepted | 0.2 | 0.8 |
| PY04-D10 | buggy | source_refuted | 0.0 | 0.0 |
| PY04-D10 | fixed | source_recheck_refuted | 0.0 | 0.2 |
| PY04-D11 | buggy | source_refuted | 0.0 | 0.0 |
| PY04-D11 | fixed | accepted | 0.1 | 0.5 |
| RS01-D02 | buggy | source_refuted | 0.0 | 0.0 |
| RS01-D02 | fixed | accepted | 0.2 | 0.6 |
| RS01-D03 | buggy | source_refuted | 0.0 | 0.0 |
| RS01-D03 | fixed | accepted | 0.3 | 0.9 |
| RS01-D04 | buggy | source_refuted | 0.0 | 0.0 |
| RS01-D04 | fixed | accepted | 2.1 | 7.2 |
| RS01-D05 | buggy | source_refuted | 0.0 | 0.0 |
| RS01-D05 | fixed | accepted | 0.1 | 0.5 |
| RS01-D06 | buggy | source_refuted | 0.0 | 0.0 |
| RS01-D06 | fixed | accepted | 0.3 | 1.0 |
| RS01-D07 | buggy | source_refuted | 0.0 | 0.0 |
| RS01-D07 | fixed | accepted | 0.1 | 0.4 |
| RS01-D12 | buggy | source_refuted | 0.0 | 0.0 |
| RS01-D12 | fixed | source_recheck_refuted | 0.0 | 0.1 |
| RS02-D01 | buggy | source_refuted | 0.0 | 0.0 |
| RS02-D01 | fixed | accepted | 0.1 | 0.4 |
| RS02-D05 | buggy | source_refuted | 0.0 | 0.0 |
| RS02-D05 | fixed | accepted | 0.2 | 0.5 |
| RS03-D01 | buggy | source_refuted | 0.0 | 0.0 |
| RS03-D01 | fixed | source_recheck_refuted | 0.3 | 1.2 |
| RS03-D02 | buggy | source_refuted | 0.0 | 0.0 |
| RS03-D02 | fixed | accepted | 2.2 | 7.1 |
| RS03-D03 | buggy | source_refuted | 0.0 | 0.0 |
| RS03-D03 | fixed | accepted | 4.7 | 14.5 |
| RS03-D04 | buggy | source_refuted | 0.0 | 0.0 |
| RS03-D04 | fixed | accepted | 0.2 | 0.8 |
| RS03-D08 | buggy | source_refuted | 0.0 | 0.0 |
| RS03-D08 | fixed | accepted | 0.1 | 0.4 |
| SOL01-D01 | buggy | source_refuted | 0.0 | 0.0 |
| SOL01-D01 | fixed | accepted | 0.1 | 0.3 |
| SOL01-D02 | buggy | source_refuted | 0.0 | 0.0 |
| SOL01-D02 | fixed | accepted | 0.2 | 0.6 |
| SOL01-D03 | buggy | source_refuted | 0.0 | 0.0 |
| SOL01-D03 | fixed | accepted | 0.7 | 1.8 |
| SOL01-D05 | buggy | source_refuted | 0.0 | 0.0 |
| SOL01-D05 | fixed | accepted | 0.1 | 0.4 |
| SOL01-D06 | buggy | source_refuted | 0.0 | 0.0 |
| SOL01-D06 | fixed | accepted | 0.2 | 0.6 |
| SOL01-D07 | buggy | source_refuted | 0.0 | 0.0 |
| SOL01-D07 | fixed | accepted | 0.1 | 0.3 |
| SOL01-D08 | buggy | source_refuted | 0.0 | 0.0 |
| SOL01-D08 | fixed | accepted | 0.6 | 1.6 |
| SOL02-D02 | buggy | source_refuted | 0.0 | 0.0 |
| SOL02-D02 | fixed | accepted | 0.1 | 0.4 |
| SOL02-D03 | buggy | source_refuted | 0.0 | 0.0 |
| SOL02-D03 | fixed | accepted | 0.1 | 0.4 |
| SOL02-D06 | buggy | source_refuted | 0.0 | 0.0 |
| SOL02-D06 | fixed | accepted | 0.1 | 0.4 |
| SOL02-D07 | buggy | source_refuted | 0.0 | 0.0 |
| SOL02-D07 | fixed | accepted | 0.1 | 0.4 |
| SOL02-D08 | buggy | source_refuted | 0.0 | 0.0 |
| SOL02-D08 | fixed | source_recheck_refuted | 0.0 | 0.1 |
| SOL02-D11 | buggy | source_refuted | 0.0 | 0.0 |
| SOL02-D11 | fixed | accepted | 0.2 | 0.4 |
| SOL03-D01 | buggy | source_refuted | 0.0 | 0.0 |
| SOL03-D01 | fixed | accepted | 1.5 | 4.6 |
| SOL03-D02 | buggy | source_refuted | 0.0 | 0.0 |
| SOL03-D02 | fixed | source_recheck_refuted | 0.1 | 0.4 |
| SOL03-D03 | buggy | source_refuted | 0.0 | 0.0 |
| SOL03-D03 | fixed | accepted | 0.1 | 0.4 |
| SOL03-D05 | buggy | source_refuted | 0.0 | 0.0 |
| SOL03-D05 | fixed | accepted | 0.1 | 0.4 |
| SOL03-D07 | buggy | source_refuted | 0.0 | 0.0 |
| SOL03-D07 | fixed | accepted | 0.1 | 0.4 |
| SOL03-D08 | buggy | source_refuted | 0.0 | 0.0 |
| SOL03-D08 | fixed | accepted | 0.1 | 0.2 |
| TS01-D01 | buggy | source_refuted | 0.0 | 0.0 |
| TS01-D01 | fixed | accepted | 0.3 | 0.9 |
| TS01-D03 | buggy | source_refuted | 0.0 | 0.0 |
| TS01-D03 | fixed | accepted | 0.1 | 0.3 |
| TS01-D04 | buggy | source_refuted | 0.0 | 0.0 |
| TS01-D04 | fixed | source_recheck_refuted | 0.5 | 1.0 |
| TS01-D07 | buggy | source_refuted | 0.0 | 0.0 |
| TS01-D07 | fixed | accepted | 0.2 | 0.6 |
| TS01-D12 | buggy | source_refuted | 0.0 | 0.0 |
| TS01-D12 | fixed | source_recheck_refuted | 10.3 | 11.1 |
| TS02-D05 | buggy | source_refuted | 0.0 | 0.0 |
| TS02-D05 | fixed | accepted | 41.8 | 110.7 |
| TS02-D08 | buggy | source_refuted | 0.0 | 0.0 |
| TS02-D08 | fixed | accepted | 0.1 | 0.3 |
| TS02-D11 | buggy | source_refuted | 0.0 | 0.0 |
| TS02-D11 | fixed | accepted | 0.1 | 0.4 |
| TS03-D03 | buggy | source_refuted | 0.0 | 0.0 |
| TS03-D03 | fixed | accepted | 0.5 | 1.8 |
| TS03-D04 | buggy | source_refuted | 0.0 | 0.0 |
| TS03-D04 | fixed | accepted | 0.1 | 0.4 |
| TS03-D05 | buggy | source_refuted | 0.0 | 0.0 |
| TS03-D05 | fixed | source_recheck_refuted | 10.2 | 10.3 |
| TS03-D09 | buggy | source_refuted | 0.0 | 0.0 |
| TS03-D09 | fixed | source_recheck_refuted | 0.4 | 1.0 |

</details>
