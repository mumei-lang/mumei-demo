# Wave 4 machine-TV lane re-measurement on latest develop

Date: 2026-12-02. Task: re-measure acceptance on latest develop, quantify
run-to-run variance, classify non-acceptance, analyze outside-profile,
prioritize improvements. Verifier: mumei develop `faa57266` (post-#1640/#1641,
policy 66). z3 4.14.1 pinned. Bench: `run_machine_tv_bench.py --jobs 2
--timeout 400`, 71 cases × both ports, three consecutive full runs.

## 1. Headline: Wave 4 targets are met on current develop

| metric | roadmap baseline | Wave 4 target | this measurement |
| --- | --- | --- | --- |
| fixed acceptance | 42/71 (59%) | 75%+ | **58/71 = 81.7%** ✅ |
| outside profile | 11–12/142 | ≤5% | **4/142 = 2.8%** ✅ |
| run-to-run variance | environment-sensitive | stable | **0 verdict diffs across 3 runs** ✅ |
| false acceptance | — | zero | **0 buggy accepted** ✅ |

Coverage-reachable denominator: 71 − 10 correct machine-boundary
refutations = 61, so acceptance over reachable cases is **58/61 = 95.1%**.

Notable conversions since the 2026-11-29/30 baselines: TS02-D05
(division-chain) is now accepted; PY02-D08 and RS03-D03 (nonlinear
machine-TV inconclusive) are now accepted; the entire
`machine_outside_profile` class (array-signature and conditional_call
shapes) no longer occurs — the only remaining outside-profile outcomes are
source-lane.

## 2. Non-acceptance decomposition (13 cases)

| class | count | cases | verdict |
| --- | ---: | --- | --- |
| `source_recheck_refuted` | 10 | PY03-D02, PY04-D10, RS01-D12, RS03-D01, SOL02-D08, SOL03-D02, TS01-D04, TS01-D12, TS03-D05, TS03-D09 | **correct fail-closed machine-boundary detections** — the contract genuinely fails under wrapping-i64 semantics for requires-admitted inputs. Not a gap, not fixable in the tool |
| `source_outside_profile` | 2 | PY01-D08, PY02-D05 | two distinct root causes, see below |
| `inconclusive` | 1 | GO02-D01 | source/LLVM recheck solver-hard (nonlinear `n*pct` + `/100` magic division) — research-grade |

Root causes of the two outside-profile cases (both fail at the *build*
stage, before any machine-TV work):

- **PY01-D08** (`subcategory`): string-manipulation contract over `Str`
  (`substr`/`index_of`). String semantics is outside the pure-i64 native
  profile **by design** — a true limit, not a fixable gap at any
  reasonable cost.
- **PY02-D05** (`overtime_minutes`): array parameter `[i64]` — the known
  memory-shaped input-domain gap. Documented cost: multi-week, high risk
  of false acceptance at the validator core if aliasing is modeled
  incorrectly. Only fixable-in-principle gap left in the corpus.

## 3. Variance measurement

Three consecutive full runs (142 native measurements each): **zero per-case
verdict differences** — every (case, port) triple identical across runs.
Combined with the 2026-11-30 load-saturation evidence (142/142 identical
idle vs 2x-oversubscribed), verdict stability is established on this
verifier version both across time and across machine load.

## 4. Improvement proposals, priority order

1. **Close the Wave 4 acceptance question on the coverage-reachable
   denominator.** 95.1% of reachable cases accept; the 10 refutations are
   correct semantics. The remaining absolute-acceptance chase is three
   cases, of which exactly one (PY02-D05) is fixable in principle.
   Recommend recording Wave 4 acceptance as satisfied in the roadmap issue.
2. **Array-parameter memory modeling** (PY02-D05, +1 case): multi-week,
   high validator-core risk. Should only be entered after the
   independent-semantics pilot matures further — unchanged from the 11-29
   recommendation, now the *only* coverage item.
3. **GO02-D01 nonlinear magic-division recheck**: solver research, high
   cost, uncertain. Not recommended as a targeted investment; general
   solver-pattern work may pick it up incidentally.
4. **PY01-D08 string contracts**: out of scope for the pure-i64 native
   profile by design — recommend documenting as a permanent exclusion in
   the bench documentation rather than a gap.
5. **Independent ISA semantics pilot extension** (integer ALU core,
   10–15 forms): remains the highest-value Wave 4 investment — it
   strengthens trust in the lifter itself rather than moving acceptance
   numbers, and is the prerequisite evidence for any future memory-model
   work. Not yet implemented; recommended as the next executable slice.
6. **Cost note**: full bench now completes in ~2 minutes per run at
   `--jobs 2` on this VM (vs much longer in the pre-rlimit era) — cheap
   enough that the stability cron could run the full corpus rather than a
   matrix subset; worth considering as a small harness change.
