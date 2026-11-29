# Wave 0/1 quantitative baseline re-measurement

Date: 2026-11-29
Scope: re-measurement of the issue#1514 Wave 0/1 quantitative baselines after
the 2026-11-28/29 fix series (silent-corruption elimination, unit literal /
string type emission fixes, clause provenance, diagnostics compression).
Original baselines are the v0.7.1 snapshots recorded in
`docs/BENCHMARKS.md` and the issue body.

Toolchain for all measurements: mumei Core
[`9a1ab6b4`](https://github.com/mumei-lang/mumei/commit/9a1ab6b47c809dcf5481c69480524e2b618a7e9b)
(`mumei 0.7.1` version string, current develop HEAD), mumei-agent
[`d659fb1b`](https://github.com/mumei-lang/mumei-agent/commit/d659fb1bb7eb13190a2d0ac16ddfaed78a478a80)
(content-identical to `8f49d82`; includes clause provenance #1441 and
diagnostics compression #1442), Z3 4.14.1, Linux x86_64, 2 vCPU.

## Lane B — source→machine translation validation (71 pairs)

Command: `scripts/run_machine_tv_bench.py`, two full runs against the same
binary.

| metric | v0.7.1 baseline | previous best (1cc9c346, 2026-11-28) | re-measured 2026-11-29 |
| --- | --- | --- | --- |
| buggy variants rejected at source | 71/71 | 71/71 | **71/71** (both runs) |
| fixed variants accepted | 39/71, then 42/71 (54.9–59.2%) | 53/71 (74.6%) | **53/71 (74.6%)** (both runs) |
| false acceptance | 0 | 0 | **0** (both runs) |
| outside profile across all 142 variants | 11/142, then 12/142 (7.7–8.5%) | 4/142 fixed-only | **4/142** (both runs; all fixed, all `machine_outside_profile`) |
| fixed source-recheck refutations (`machine_boundary_refutation`) | 10–11 | 11 | **11** |
| inconclusive fixed | 7–11 | 3 | **3** |

Coverage-reachable acceptance ratio (excluding the 11 machine-boundary
refutations, which are correct fail-closed semantic detections rather than
coverage gaps — see the taxonomy in `docs/BENCHMARKS.md`): **53/60 (88.3%)**,
unchanged from the 2026-11-28 coverage-extension measurement.

**Environment variance**: two full runs on the same inputs produced **zero**
per-case verdict differences (71/71 cases identical outcomes) — the only
difference was wall-clock time (42.4s vs 31.5s). The v0.7.1-era run-to-run
flakiness (accepted counts moving between 39/42/52/53 across repeated runs,
`PY02-D02`/`GO01-D05`/`RS01-D04`/`RS03-D02`/`RS03-D03` flipping) is **not
observed** at the current revision. Caveat: both runs were on the same 2-vCPU
VM minutes apart; cross-machine variance was not measured.

Verdict interpretation: the acceptance gain over the v0.7.1 baseline is a
coverage-extension effect already attributed to the solver-reliability and
coverage-extension Core changes measured on 2026-11-28 — today's re-measurement
confirms those gains hold at current HEAD with no regression and no new
variance. The 4 remaining machine-profile exclusions and 3 inconclusive fixed
outcomes are the same known root causes documented in
`docs/BENCHMARKS.md` (array-parameter signature modeling, nonlinear
magic-division arithmetic).

## Lane C — existing-code audit, no LLM (171 planted defects, 16 specimens)

Command: `scripts/run_specimen_audits.py` against mumei-agent `8f49d82`
(no-LLM deterministic mode, audit time 169s).

| metric | v0.7.1 baseline | committed measurement (2026-11-28, agent fb6aeefd) | re-measured 2026-11-29 |
| --- | --- | --- | --- |
| detected | 11/171 (6.4%) | 36/171 (21.1%) | **37/171 (21.6%)** |
| function-flagged | — | 14 | **14** |
| precision | — | 92% | **85%–92%** (4 findings unreviewed) |
| fixed-specimen false alarms | 9/16 specimens, 28 alarms | 1 alarm (1 cross-validation row) | **5 alarms** (1 cross-validation row, 4 spec-health rows); **0 code-evidence false alarms** |

Detection improvement vs v0.7.1 is a 3.4x increase (11→37), mostly already
present in the 2026-11-28 measurement; the single net change today is
`py-01-expense-tracker` moving from 2/11 to 3/11 detected.

**Honest regression note**: fixed-specimen spec-health noise rows increased
from 1 to 5 versus the 2026-11-28 committed measurement. All 4 additional rows
are `encoding-gap` spec-lowering failures on fixed code (e.g. `len()` type
errors on list-typed receiver state, int/str type mismatches in extracted
ensures clauses). They are `model_limitation` rows — evidence about the
extraction/encoding tooling, not code evidence — so under the compression
projection they count as **non-actionable** and do not enter the actionable
triage surface (see below). They are still emission noise a consumer sees in
raw output, and the ideal state is zero; the increase is extraction-shape
churn from the recent unit-literal/string-type emission fixes producing more
lowering-attempted (rather than silently skipped) clauses. 0 of the 5 are
code-evidence false alarms, matching the v0.7.1 exit direction (no false
code accusations on correct code).

## Spec diagnostics volume — post-compression actionable measurement

Five-repo deterministic corpus re-measured at agent `d659fb1b` (`--fail-on never`):

| repo | total finding rows | actionable | non-actionable | underspecified subjects / files |
| --- | ---: | ---: | ---: | --- |
| urllib3 | 21 | **0** | 21 (20 model_limitation, 1 operational) | 641 / 32 |
| packaging | 24 | **4** | 20 | 734 / 20 |
| requests | 11 | **1** | 10 | 358 / 16 |
| click | 22 | **1** | 21 | 633 / 17 |
| dateutil | 9 | **9** | 0 | 416 / 19 |
| **total** | **87** | **15** | **72** | 2782 / 104 |

Reading against the issue's exit criterion (spec diagnostics false warnings
halved):

- Emission volume is unchanged — encoding gaps still emit rows, by design
  (fingerprint/baseline compatibility; see
  `docs/analysis/2026-11-29-diagnostics-compression.md` in mumei-agent).
- The **triage surface** is what compressed: 83% of rows (72/87) are now
  machine-classified non-actionable, and consumer CI can gate on
  `finding_summary.actionable` — a count that is 15 instead of 87 on this
  corpus. Measured against per-row triage cost, that is a 5.8x reduction,
  exceeding the halving criterion *for the triageability interpretation*.
- Honest caveat 1: `actionable` is a bucket classification, not a correctness
  verdict — the 15 actionable rows include spec_review rows that may still be
  extraction noise. The criterion is not met in the "fewer false warnings
  emitted" sense.
- Honest caveat 2: `underspecified_intent` volume is unchanged (2782 subjects
  across 5 repos, identical to the Wave 1 measurement — extraction has not
  changed for that classification). Compression there is display-level
  (10-subject cap, public-first ordering, directory aggregation); no semantic
  reduction. This remains the dominant noise pool.
- dateutil is the one corpus repo with zero encoding gaps; all 9 rows are
  actionable, showing the projection does not over-suppress when findings
  are real consumer work.

## Items not measurable in this session

- **LLM-mode detection rate (Lane C with LLM)**: no LLM budget was used for
  this re-measurement (cost constraints, and the key provider rotation state
  is unverified). The v0.7.1 baseline itself was never remeasured with LLM
  (`docs/BENCHMARKS.md` marks it "not remeasured"), so no comparison point
  exists either way. Recorded as measurement-not-taken, not absence of
  signal.
- **Cross-machine environment variance**: both Lane B runs were same-machine;
  CI-runner variance unmeasured.
- **Fixed-variant machine-TV outside-profile root causes**: unchanged since
  2026-11-28; no new root-cause work was in scope.
