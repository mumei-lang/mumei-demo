# Four benchmark lanes

These lanes measure different capabilities. There is no combined score:
proving a contract, accepting a native object, and finding a bug without a
supplied contract are not interchangeable.

## Before the P0 merges

| Lane | Corpus | Result | Measured (UTC) | Tool HEAD |
| --- | --- | --- | --- | --- |
| A — Source-contract | 71 paired reference `.mm` ports | **71/71** buggy refuted; **71/71** fixed proven; **71/71** vacuity controls rejected | 2026-11-24 | Core [`3b8647aa`](https://github.com/mumei-lang/mumei/commit/3b8647aa32083f8cfa135e56b4dc65cb9f117b93) |
| B — Source→machine TV | Same 71 pairs (142 variants) | **71/71 (100%)** buggy rejected at source verification; **43/71 (60.6%)** fixed accepted; **12/142 (8.5%)** confirmed outside profile (0 buggy, 12 fixed) | 2026-11-24 | Core [`3b8647aa`](https://github.com/mumei-lang/mumei/commit/3b8647aa32083f8cfa135e56b4dc65cb9f117b93) |
| C — Existing-code audit, no LLM ([recorded](../specimens/AUDIT_SUMMARY.md)) | 171 defects in 16 specimens | **10/171 (5.8%)** detected; **8/16 (50%)** fixed specimens had false alarms (29 alarms) | 2026-11-03 | Core [`36eb5346`](https://github.com/mumei-lang/mumei/commit/36eb5346fbe3d401cf3229cd17739fa28c8bbf3f); Agent [`e8be5272`](https://github.com/mumei-lang/mumei-agent/commit/e8be527273238327ad76847bc271d56bd8876b33) |
| C — Existing-code audit, LLM ([recorded](../specimens/AUDIT_SUMMARY_WITH_LLM.md)) | Same 171 defects | **12/171 (7.0%)** detected; **16/16 (100%)** fixed specimens had false alarms (211 alarms) | 2026-11-03 | Core [`36eb5346`](https://github.com/mumei-lang/mumei/commit/36eb5346fbe3d401cf3229cd17739fa28c8bbf3f); Agent [`e8be5272`](https://github.com/mumei-lang/mumei-agent/commit/e8be527273238327ad76847bc271d56bd8876b33) |

Lane A uses the contract benchmark's existing verifier and vacuity control
on the reference ports, not the LLM arms. The other arms and modelling
limitations are in the [contract benchmark report](../proofs/RESULTS.md).
In Lane C, “detected” requires a match by file, function and defect category;
the false-alarm rate is the share of fixed specimens with at least one
finding scored as a false alarm, not the share of audit findings.

## After the P0 merges

| Lane | Corpus | Result | Measured (UTC) | Tool HEAD |
| --- | --- | --- | --- | --- |
| A — Source-contract | Same 71 pairs | **71/71** buggy refuted; **71/71** fixed proven; **71/71** vacuity controls rejected | 2026-11-25 | Core [`a0fc10fd`](https://github.com/mumei-lang/mumei/commit/a0fc10fdefb3ba572336ce7be435c56998adac12) |
| B — Source→machine TV | Same 71 pairs (142 variants) | **71/71 (100%)** buggy rejected at source verification in both runs; **39/71 (54.9%)** then **42/71 (59.2%)** fixed accepted; **11/142 (7.7%)** then **12/142 (8.5%)** outside profile (all fixed) | 2026-11-25 | Core [`a0fc10fd`](https://github.com/mumei-lang/mumei/commit/a0fc10fdefb3ba572336ce7be435c56998adac12) |
| C — Existing-code audit, no LLM | Same 171 defects in 16 specimens | **11/171 (6.4%)** detected; **9/16 (56.25%)** fixed specimens had false alarms (28 alarms) | 2026-11-25 | Core [`a0fc10fd`](https://github.com/mumei-lang/mumei/commit/a0fc10fdefb3ba572336ce7be435c56998adac12); Agent [`569f478f`](https://github.com/mumei-lang/mumei-agent/commit/569f478fe5b35f13809338c2071680e17cbe36b3) |
| C — Existing-code audit, LLM | Same cohort; 11/16 specimens measurable (5 blocked by extraction failure) | **25/117 (21.4%)** detected on the measurable subset; false alarms not bare-comparable (unreviewed-conservative 240 vs post-adjudication 211 baseline) — see [re-measurement analysis](analysis/2026-12-06-lane-c-llm-remeasurement.md) | 2026-12-06 | Core [`fb5b4652`](https://github.com/mumei-lang/mumei/commit/fb5b4652fe9f80d6159bcbdb1fe71e654f8c31b3); Agent `3cd149c4` |

## Lane B: original baseline breakdown

Of the 71 buggy ports that Z3 refuted, **all 71** stopped at fresh bundle
source verification; none reached machine TV. This is a rejection rate for
the pipeline, not a claim that the machine checker found the bugs.
Of the 71 fixed ports that Z3 proved:

- **43** had successful `accept-object` descriptors with the target atom
  equivalent within profile.
- **12** were outside a bounded profile (**16.9%** of fixed variants): 1 at
  the LLVM snapshot check, 11 at machine TV (7 unsupported instructions,
  3 unsupported signatures, 1 division trap).
- **10** were rejected at the bundle's source postcondition recheck, despite
  the earlier Z3 proof. This is a source-check disagreement, not an object
  mismatch.
- **6** had inconclusive source/LLVM rechecks. No object mismatches,
  environment errors or timeouts were observed on either variant.

Overall, **28/71 (39.4%)** fixed variants were not accepted. That includes
source rejections and inconclusive attempts as well as the 12 outside profile.
Unsupported and inconclusive attempts don't count as rejections. The low
outside-profile rate across all 142 variants doesn't imply high machine-TV
coverage: the buggy variants stopped before TV.

## Lane B: P0 remeasurement

The two full runs on the new revision took 116.6 and 57.4 seconds.
Both had 10 fixed source-recheck rejections, with no LLVM or object
mismatches, environment errors, or per-command timeouts. Inconclusive fixed
results fell from 11 on the first run to 7 on the repeat. On the repeat,
`GO01-D05`, `RS01-D04`, and `RS03-D02` returned to accepted, and
`RS03-D03` returned to outside profile (`division_trap`). The repeat's
remaining difference from the baseline was `PY02-D02`, which Core
reported as inconclusive at machine TV rather than accepted.

The first run overlapped other CPU-heavy work. The same tool revision
returned different verdicts on repeat, so the first acceptance drop
is not a stable regression. The runs do not isolate the cause of the
remaining difference or establish a change in machine-TV semantics.

## Lane B: solver-reliability remeasurement

A full 71-pair run on Core [`755b7d69`](https://github.com/mumei-lang/mumei/commit/755b7d69d7db82fa071798693af7dd57c0ac6700), measured 2026-11-28 with Z3 4.14.1, accepted **52/71** fixed variants while all **71/71** buggy variants remained rejected at source verification. False acceptance stayed **0**. The remaining fixed outcomes were **11** source-recheck refutations, **1** source-profile exclusion, **4** machine-profile exclusions, and **3** inconclusive results; there were no environment failures or timeouts. A second full run with the same inputs and toolchain had no verdict, diagnostic, input, or toolchain-identity changes.

Compared with the pre-fix measurement, three fixed outcomes changed. `GO01-D02` moved from source/LLVM-recheck inconclusive to accepted within the explicit machine-TV profile. `GO02-D01` moved from source/LLVM-recheck inconclusive to machine-profile unsupported (`unsupported_flags`). `RS03-D01` moved from source/LLVM-recheck inconclusive to source-recheck refuted; that is a fresh source rejection under the bundle's wrapping model, not a machine-code mismatch. `TS02-D05` remains source/LLVM-recheck inconclusive. Unsupported and inconclusive outcomes remain unresolved evidence and are not acceptance or proof promotion.

## Lane B: coverage-extension remeasurement

A full 71-pair run on Core [`1cc9c346`](https://github.com/mumei-lang/mumei/commit/1cc9c3467658277f83b13ab7dca5af11fdda1534), measured 2026-11-28 with Z3 4.14.1, accepted **53/71 (74.6%)** fixed variants while all **71/71** buggy variants remained rejected at source verification. False acceptance stayed **0**. The remaining fixed outcomes were **11** source-recheck refutations, **4** machine-profile exclusions, and **3** inconclusive results; there were no environment failures or timeouts. A second full run with the same inputs and toolchain had no verdict, diagnostic, input, stage-result, or toolchain-identity changes; the only differences were per-stage timings.

Two fixed outcomes changed against the solver-reliability measurement, both from coverage extensions rather than any acceptance-semantics change:

- `TS01-D01` moved from source-profile exclusion to accepted. Its short-circuit boolean chain now fits the raised LLVM path-expansion budget. The acceptance rests on machine-code translation-validation equivalence within the explicit native profile: the benchmark's synthesized entry `main` does not call `canMove`, so in the HIR lane `main` is the checked atom and `canMove` stays outside the checked leaf subset there. This is not evidence of bool-result HIR coverage, and must not be read as grade or proof promotion.
- `GO02-D01` moved from machine-profile `unsupported_flags` to machine-profile `conditional_call`. The division-by-constant `dec`+`jns` idiom now lifts under exact inc/dec SF/ZF/OF modeling. `conditional_call` is only the surface diagnostic: the underlying difficulty is the nonlinear `n*pct` multiplication plus `/100` magic-number division arithmetic making guard/final equivalence solver-hard, not a plain conditional-call coverage gap. It remains fail-closed unresolved evidence, not a coverage extension or acceptance.

The 4 remaining machine-profile exclusions are 3 `unsupported_signature` array-parameter cases (`GO01-D04`, `PY01-D08`, `PY02-D04`) and the `GO02-D01` conditional-call case. Unsupported and inconclusive outcomes remain unresolved evidence and are not acceptance or proof promotion.

### Taxonomy: machine-boundary refutations are not false positives

The 11 `source_recheck_refuted` fixed outcomes in this measurement were root-caused to a single mechanism: the bundle's source recheck re-proves postconditions under the bounded wrapping-i64 machine model (`mumei.pure-i64-wrapping` semantics, requires assumed), while the initial proof uses mathematical integer semantics. In all 11 cases the contract genuinely fails for requires-admitted inputs at the machine boundary — the accumulation, scaling or indexing arithmetic overflows and the postcondition is violated in real machine execution. These are correct fail-closed semantic detections, not false positives, not coverage gaps and not solver instability.

The bench summary therefore now tallies them in the neutral `machine_boundary_refutation` field instead of `false_positive` (which counts only fresh `source_refuted` rejections of a proven fixed port). Outcome and rejection counts are unchanged. Since no coverage extension can accept a variant whose contract is genuinely violated at the machine boundary, the coverage-reachable denominator for this benchmark evidence is 71 − 11 = 60 fixed variants, making the current acceptance ratio **53/60 (88.3%)** — a projection of the current benchmark evidence, not a permanent exclusion of any future contract revision. The unsupported and inconclusive outcomes remain the only coverage-actionable remainder.

### Coverage-actionable remainder

The seven unsupported or inconclusive fixed outcomes decompose as follows
(root-cause analyses were run out-of-tree against the pinned revision; no
production change resulted):

- **Array parameters** (`GO01-D04`, `PY01-D08`, `PY02-D04`,
  `unsupported_signature`): the source/LLVM lane already passes all three
  and the bodies are trivial (one constant-index load or none), so the
  machine-code TV signature plus caller-memory modeling is the sole blocker
  — implementing it would likely accept all three. It is nevertheless **not
  implemented at the current cost/risk**: the input domain would become
  memory-shaped (the deepest change available to the validator), an
  aliasing or region-separation mistake produces false acceptance at the
  verification core layer, unbounded `len` forces array-theory reasoning
  that raises solver load and risks regressing currently accepted cases to
  inconclusive, and even the cheapest subset (dead array parameters only)
  still must prove the parameter is genuinely untouched on the machine
  side. This is a time-limited cost/benefit judgment, not a permanent
  abandonment of the coverage direction.
- **`GO02-D01`** (`conditional_call`): the surface diagnostic is the
  conditional-call shape; behind it sits nonlinear magic-division arithmetic
  (`n*pct` plus `/100`) making guard/final equivalence solver-hard even if
  the call shape were admitted.
- **`PY02-D08`** (machine-TV inconclusive): branch-guard correspondence over
  wrapping multiplication (`hours*60+minutes <= 0`) requires nonlinear
  modular reasoning the solver cannot finish. The arithmetic itself verifies
  when compared as exact equality — the hardness is in the guard.
- **`RS03-D03`** (machine-TV inconclusive): genuine variable-times-variable
  multiplication (`a*d - b*c`) combined with dynamic division.
- **`TS02-D05`** (source/LLVM inconclusive): a two-stage blocker. The first
  stage is the `result <= clicks` postcondition over the nested division
  chain in the source/LLVM lane; even past it, the machine-TV lane hits the
  `/86400` magic-division sequence.

One important inversion is worth recording: dynamic division `x/y` passes
both lanes because `idiv` is modeled directly, while constant division fails
machine TV — it lowers to a magic-multiply sequence (`imul` one-operand plus
shift corrections) whose 128-bit multiply-high reasoning the solver cannot
finish.

A magic-division inverse/validator design probe showed the canonicalization
is technically feasible: all seven observed magic tuples inverted uniquely,
correctness validation can reduce to exact Granlund-Montgomery integer
inequalities without any SMT call, and a fail-closed rewrite shape exists.
The implementation is nevertheless **deferred**: no current benchmark case
has magic division as its *sole* blocker (`GO02-D01` is blocked on the
conditional-call shape first, `TS02-D05` on the source/LLVM lane first), so
it would buy zero additional acceptances today. Unvalidated heuristic
implementations are explicitly disallowed; any future implementation must
carry the formal validation.

These remain unresolved evidence. Nothing here changes false-acceptance,
proof-promotion, or verification-status vocabulary boundaries.

## Lane B: wave-4 remeasurements (2026-12-02)

Two full-corpus wave-4 measurements on current develop, each three
consecutive runs of all 71 cases × both ports with Z3 4.14.1
([analysis](../docs/analysis/2026-12-02-wave4-machine-tv-remeasurement.md),
[head re-measurement](../docs/analysis/2026-12-02-wave4-machine-tv-head-remeasurement.md)):

| metric | wave-4 measurement | head re-measurement (post-SIB) |
| --- | --- | --- |
| Core revision | [`faa57266`](https://github.com/mumei-lang/mumei/commit/faa57266) (policy 66) | [`b28b8e4b`](https://github.com/mumei-lang/mumei/commit/b28b8e4b) (mumei 0.7.3 develop HEAD, includes SIB lifter support mumei#1644) |
| fixed accepted | **58/71 (81.7%)** — identical across 3 runs | **58/71** — identical across 3 concurrent runs, and identical per-case to the pre-SIB baseline |
| buggy false acceptance | **0** (all runs) | **0** (all runs) |
| run-to-run variance | **0 verdict diffs across 3 runs** | **0 verdict diffs across 3 concurrent runs** under deliberate resource pressure |
| outside profile | 4/142 (2.8%) — the array-signature/conditional-call machine-profile classes no longer occur; only source-lane outside-profile remains | unchanged |

The coverage-reachable denominator is 71 − 10 correct machine-boundary
refutations = 61, so acceptance over reachable cases is **58/61 = 95.1%**.
The non-acceptance decomposition is: **10** `source_recheck_refuted` (correct
fail-closed machine-boundary detections — contracts genuinely violated under
wrapping-i64 semantics for requires-admitted inputs; not fixable in the
tool), **2** `source_outside_profile` (`PY01-D08` string semantics outside
the pure-i64 native profile by design; `PY02-D05` array-parameter
memory-shaped input-domain gap — the only fixable-in-principle gap left),
**1** inconclusive (`GO02-D01`, nonlinear magic-division arithmetic,
research-grade).

Notable conversions since the coverage-extension measurement: `TS02-D05`
(division-chain), `PY02-D08` and `RS03-D03` (nonlinear machine-TV
inconclusive) are now accepted. The acceptance map is unchanged by the SIB
lifter improvement because `PY02-D05` is gated at the admission stage
(`sum`-quantifier contract rejection at `build`) before the lifter is
reached — the lifter capability is real but latent in bench numbers
([gap analysis](../docs/analysis/2026-12-02-wave4-machine-tv-head-remeasurement.md)).

Unsupported and inconclusive outcomes remain unresolved evidence and are
not acceptance or proof promotion. The 95.1% figure is a projection of
current benchmark evidence over the coverage-reachable denominator, not a
claim about arbitrary programs.

**Wave 4 closure.** Per roadmap [mumei#1651](https://github.com/mumei-lang/mumei/issues/1651)
Phase 0, the Machine-TV wave-4 quantitative targets (fixed acceptance ≥75%,
outside profile ≤5%, run-to-run variance stable, zero false acceptance) are
met on current develop as measured above, and wave 4 is closed as a
coverage-expansion effort. The remaining non-accepted cases are **not** a
coverage chase: 10 are correct fail-closed machine-boundary refutations
(contracts genuinely violated under wrapping-i64 semantics — accepting them
would be a soundness bug), 2 are outside the native profile by design or by
a cost/risk decision documented above, and 1 is research-grade solver-hard.
Further work on Machine-TV is classified as *assurance depth* (independent
ISA semantics trust, per roadmap Phase 4), not acceptance-count improvement.

## Reproduce the live runs (A and B)

From the demo root with a built Linux x86-64 Mumei CLI and a C linker:

```sh
python3 scripts/run_machine_tv_bench.py --mumei-bin ../mumei/target/debug/mumei
```

The original run used demo corpus HEAD `67b59e2812c51428a289687421fa454455826116`.
The remeasurement used demo HEAD
`f4a9426d22004005fdeb2e6b9cc90fc88c4c661f` with identical reference-port input
hashes. Both used fresh builds of the corresponding Core revisions
(Mumei 0.6.23, GCC 11.4.0), with four workers, a 120-second per-command
timeout, and no model calls. The command prints the Z3-versus-native cross-tab and
writes per-variant outcomes, stages, timings, input hashes and tool
identity to `reports/machine_tv_bench.json` by default. Its summary separates
accepted refuted buggy ports (false acceptance), fresh source rejection of a
proven fixed port (false positive), LLVM/object translation mismatches,
unsupported profile outcomes, inconclusive outcomes, environment failures and
budget exhaustion. `measurement.source_verification` covers the Z3 variant
checks and vacuity control; `measurement.native_pipeline` covers the executed
native build, acceptance and diagnostic-recheck commands. Both report measured
seconds and declared per-command timeout budget with measured-versus-expected
call coverage, so older or partial rows do not look fully instrumented. Use
`--retain-bundles DIR` to preserve each successfully built case's source and
bundle so consumers can check its `build_id`, since native-bundle builds are not
reproducible. Use a separate output path for the repeat so the first report is
preserved:

```sh
python3 scripts/run_machine_tv_bench.py --mumei-bin ../mumei/target/debug/mumei \
  --output reports/machine_tv_bench_repeat.json
python3 scripts/compare_machine_tv_runs.py \
  reports/machine_tv_bench.json reports/machine_tv_bench_repeat.json \
  --output reports/machine_tv_bench_diff.json
```

The comparison is evidence, not a verdict promotion: it keeps the first and repeat
case diagnostics separate, counts outcome and unresolved-kind transitions by
variant, and records the per-stage command status/timing differences beside each
changed case. Missing cases and changed verifier, settings or host metadata stay
visible in the machine-readable diff instead of being reconciled away. Reports also
carry additive `toolchain` metadata from `mumei native-bundle observe-toolchain --json`;
the diff checks that solver/toolchain identity matches as a repeat premise and reports
any drift separately from case timing noise. This metadata never enters the native
bundle manifest or build ID.

## Lane B: focused repeat-stability smoke

`scripts/check_machine_tv_stability.py` runs a small fixed matrix twice in the
same job with the same inputs and toolchain, then compares the two reports.
It fails only on changed input identity, changed case presence, unavailable or
drifted solver/toolchain identity, outcome or unresolved-group transitions,
same-outcome diagnostic drift, stage-result transitions, positive-control drift,
or false acceptance. Timing-only differences stay in the machine-readable diff
and CI summary and do not fail the smoke.

The smoke is a reliability diagnostic, not a full benchmark replacement and
not a proof grade or unified verdict. Apart from the explicit `SOL01-D01`
positive-control oracle, it does not hard-code expected outcomes, so a future
coverage improvement can change an outcome in both runs without being treated
as instability. Unsupported and inconclusive results remain unresolved evidence,
never accepted outcomes. Reports are CI artifacts only; committed benchmark
evidence is not rewritten.

The native path appends only a constant, unrelated `main` to satisfy the
bundle entry requirement; the original contract and target atom are unchanged.
It passes the manifest SHA-256 from the freshly built bundle to
`accept-object`. A zero exit, a source proof, or a diagnostic TV recheck
alone is not acceptance: the descriptor must bind that build ID, report
checked source→machine TV and mark the benchmark atom equivalent. The
baseline measures these hand-written ports, not translation from the
original specimen languages, optimized builds across different profiles,
descriptor or producer authenticity, or runtime behavior.

## Lane C: P0 remeasurement

The no-LLM audit used the same corpus and adjudication hashes as the
original run, including audits of both the buggy and patched copies.
The additional detection was a TypeScript division-by-zero finding
(`TS03-D03`); Python detection stayed at 1/41. The new Agent marked some
Python specimens that were previously verified as unverifiable. That
changes proof status without adding a planted-defect detection. The
fixed-code alarm count fell by one, but alarms appeared in one more
specimen. The same adjudications left 47 buggy/fixed findings unreviewed
(24 buggy, 23 fixed), so the new totals are the runner's scores, not a
fresh human adjudication.
The first worksheet pass also reported 22 unmatched prior reviews under the
former mode-local staleness rule; 21 of those rulings were still used by the
with-LLM audit. Because `finding_reviews` is shared across modes, staleness
now means unused in all available audit modes, leaving one genuinely stale
review for the same remeasurement. The run does not isolate those changes to
a single upstream PR. [`specimens/ADJUDICATION_WORKSHEET.md`](../specimens/ADJUDICATION_WORKSHEET.md)
organizes those decisions for human review: it was regenerated on 2026-11-26
at the same Core/Agent commits, reproduced the same 24 buggy-code and 23
fixed-code unreviewed findings, and groups them into the same review
workflow. Fixed-variant entries link both the buggy source and `fixed.patch`.

To reproduce, use a disposable checkout of the pinned Demo revision
and sibling Core and Agent checkouts. With no LLM credentials in the
environment or Agent's `.env`, run:

```sh
python3 scripts/run_specimen_audits.py --mumei-bin ../mumei/target/debug/mumei
```

This rewrites the checkout's audit and scoreboard outputs. Regenerate the
human-review worksheet in that checkout with
`python3 scripts/extract_adjudication_worksheet.py`. The LLM baseline used
`openai/gpt-6-luna` via OpenRouter, which was unavailable for this rerun. The
local `qwen2.5-coder:1.5b` pilot timed out after 120 seconds on the first
specimen's JSON audit; it did not yield a comparable score.

## Lane C: wave-0/1 remeasurement, no LLM (2026-11-29)

Full-corpus no-LLM specimen audit re-measured on Core
[`9a1ab6b4`](https://github.com/mumei-lang/mumei/commit/9a1ab6b4) / Agent
[`d659fb1b`](https://github.com/mumei-lang/mumei-agent/commit/d659fb1b)
([analysis](../docs/analysis/2026-11-29-wave01-quantitative-remeasurement.md)):

| metric | P0 remeasurement | wave-0/1 re-measured 2026-11-29 |
| --- | --- | --- |
| detected | 11/171 (6.4%) | **37/171 (21.6%)** |
| precision | — | **85%–92%** (4 findings unreviewed) |
| fixed-specimen false alarms | 9/16 specimens, 28 alarms | **5 alarms** (1 cross-validation row, 4 spec-health rows); **0 code-evidence false alarms** |

The detection gain is a 3.4x increase over the P0 remeasurement, from the
2026-11-28/29 fix series (silent-corruption elimination, unit literal /
string type emission fixes, clause provenance, diagnostics compression).
The 4 additional fixed-specimen spec-health rows are `encoding-gap`
spec-lowering failures — `model_limitation` rows about the extraction
tooling, not code evidence — machine-classified non-actionable under the
compression projection; they are still emission noise in raw output.
Lane C with LLM remains **not remeasured** — no comparable LLM run exists
against the current revisions; the pre-P0 LLM numbers above are the only
LLM measurement and must not be read as current.

### Lane C: canonical recorded run (2026-11-29, later same day)

The committed audit record [`specimens/AUDIT_SUMMARY.md`](../specimens/AUDIT_SUMMARY.md)
was regenerated at 2026-11-29T22:51Z on newer pins — Core
[`7e9b9545`](https://github.com/mumei-lang/mumei/commit/7e9b9545fa78a2e2dea9bc0196bcc418e486f2c3)
/ Agent
[`bb49e10c`](https://github.com/mumei-lang/mumei-agent/commit/bb49e10cdef06550c8a1fefef070178f46d742a0)
— and is the canonical current lane-C evidence (this is the run the
repository README cites):

| metric | canonical recorded run |
| --- | --- |
| detected | **37/171 (22%)**; target categories 36/83 (43%); detected-or-function-flagged 50/171 |
| precision | **93%** of 45 findings (defect evidence 37, real 5, false positive 3, unreviewed 0) |
| fixed-specimen false alarms | **0 legacy false alarms on fixed code** (0 code-evidence false alarms; 0 non-code findings; 16/16 specimens) |

The spec-health noise rows present in the earlier same-day measurement no
longer appear in the recorded run. Detected count is unchanged; the
precision and false-alarm figures supersede the wave-0/1 analysis row above
for current reference.

## Lane D — practical-program field measurement

Unlike Lane C's planted defects, Lane D uses six public historical
bug-fix pairs from date-fns, Go and CPython. The [corpus and scoring
protocol](../lane_d/README.md) covers both in-profile and boundary cases.
The first deterministic run (2026-12-25 UTC) used two in-profile and four
out-of-profile cases and reported four separate metrics:

| Metric | Observed result |
| --- | --- |
| Real-bug detection | **0/6** pinned defects matched; **0/6** fixed variants had a false alarm about the pinned defect. One unrelated fixed audit finding remains unadjudicated. |
| Automatic specification | Audit extracted on **12/12**, exposing 6 non-placeholder preconditions and no non-placeholder postconditions at the targets. Standalone `extract-spec` failed on **12/12** at LLM client startup; no automatic module was available for direct verification. |
| Human editing | **2 preconditions, 2 postconditions, 0 invariants** authored across two scoped contracts; both buggy projections refuted and both fixed projections proven. Four out-of-profile cases had no edit count. |
| Wall-clock time | **16.684019 s** audit; **8.604241 s** standalone extraction attempts; **0.390305 s** direct verification of human projections; **25.678565 s** total. |

The deterministic run did not configure LLM credentials (`llm_arm: not_measured`).
See the [deterministic measurement report, raw artifact digest and reproduction command](analysis/2026-12-26-lane-d-practical-field.md).

### Lane D opt-in LLM arm (2026-12-26 UTC)

A separate opt-in LLM arm (`--enable-llm-arm`, `openai/gpt-6-luna` via
`https://openrouter.ai/api/v1`, temperature `0.0`, spec cache disabled,
1-completion preflight HTTP `200`, **0** silent fallbacks across **12/12**
audit variants) was measured on the same six pairs (Core
[`10a8a3dd`](https://github.com/mumei-lang/mumei/commit/10a8a3dd007bde4dd12bbe4ae8f5e39cb0bf9fda);
Agent [`99180ca5`](https://github.com/mumei-lang/mumei-agent/commit/99180ca5cce22d4d01e1e24bf43b42d85c3f6970)).
Its metrics are kept separate from the deterministic arm with no combined score:

| Metric | Observed result (opt-in LLM arm) |
| --- | --- |
| Real-bug detection | **0/6** pinned defects matched (0/2 in profile, 0/4 out of profile); **0/6** fixed variants had scoped false alarms; **0** silent fallbacks. |
| Automatic specification | Audit extracted on **12/12** (11 non-placeholder preconditions, 25 non-placeholder postconditions at target functions, in model notation not directly verifiable by `mumei verify`). Standalone `extract-spec` extracted on **12/12** (12 atoms, 12 `requires`, 12 `ensures`; 0 failures). |
| Human editing | Unchanged (**2** preconditions, **2** postconditions, **0** invariants across two in-profile projections; **0** automatic clauses reused; 2/2 buggy refuted, 2/2 fixed proven; 4/6 cases out of profile). |
| Time, tokens, and cost | **225.479455 s** audit (24 LLM calls; **48,251** prompt + **25,299** completion = **73,550** total tokens); **215.104830 s** standalone `extract-spec` (CLI does not report tokens); **0.334540 s** direct verification of human projections; **440.918825 s** total. `cost_usd: null` (provider-rate dependent). |

See the [LLM arm measurement report, raw artifact digests, and reproduction command](analysis/2026-12-26-lane-d-llm-arm.md).

### Lane D opt-in automatic .mm generation (2026-12-26 UTC)

The separate `--enable-llm-arm --llm-generate` run used the same six pairs,
model, endpoint, and temperature, with Mumei `c9b45499`, mumei-agent
`c0d0e197`, and Z3 `4.14.1.0`.

| Metric | Observed result (opt-in LLM generation arm) |
| --- | --- |
| Automatic .mm generation and direct verification | **10/12 (83.3%)** emitted; **9 proven**, **1 inconclusive**, **0 refuted**, **0 parse errors**. Two variants timed out after reporting intent drift. |
| Discrimination and profile | **0/4** in-profile source variants transplantable; **0/2** cases demonstrated discrimination (no paired transplant runs). **4/6** cases were out of profile. |
| Real-bug detection (audit) | **0/6** pinned defects matched, **0/6** scoped false alarms; **12/12** audit variants had LLM calls, **0** silent fallbacks. |
| Time | **219.190950 s** audit; **719.020051 s** extract + generate; **0.439249 s** direct automatic verification; **0.265830 s** direct handwritten verification. |

A proof about a new LLM-authored implementation is **not** evidence that
the original code is correct or that its bug was detected. See the
[measurement report and raw artifact digests](analysis/2026-12-26-lane-d-auto-mm.md).

### Lane D signature-anchored .mm generation (2026-12-26 UTC)

The separate `--enable-llm-arm --llm-generate --anchor-signature` run used
the same six pairs and expanded the in-profile denominator to **4** cases.
Across the eight in-profile source variants, **8/8** generated .mm, matched
the required signature, and transplanted onto both handwritten projections.
Generated contracts discriminated in **2/4** cases (**2/8** source variants,
both fixed-source origins: `date-fns-days-to-weeks` and `go-binomial`).
The other origins were **4** `vacuous_or_weak`, **2** `overstrict`, and **0**
`inconclusive`. Handwritten contracts discriminated in **4/4** cases.

Across all 12 source variants, **11/12** generated .mm and those 11 modules
all proved against their own generated contracts. This is separate from
transplantation and from the original-source audit (**0/6** pinned defects
matched; **0/6** scoped false alarms; **24** LLM calls across **12/12** audits).
These are observations on a small pilot of handwritten abstractions, not a
statistical claim or proofs about the original source. See the
[per-case measurement report and raw artifact digests](analysis/2026-12-26-lane-d-signature-anchored.md).

The `--intent-origin` run generated one contract per in-profile case from the
pre-fix upstream documentation only (no source code), with the same
signature anchoring. **4/4** generated, matched and transplanted; the
contracts discriminated in **1/4** cases (`go-binomial`), with **3**
`overstrict` (**2** of them buggy proven / fixed refuted) and **0**
`vacuous_or_weak`. In the same run, buggy-source origins discriminated
**0/4** and fixed-source origins **2/4**. For three of the four cases the
pre-fix documentation did not specify the fixed behaviour. A secondary,
projection-domain-restricted recheck (generated `requires` conjoined with the
projection's, frozen modules re-verified offline) moves only `go-div32`'s
intent origin from `overstrict` to `discriminates` (**2/4**); code-origin
counts are unchanged. See the
[intent-origin report and raw artifact digests](analysis/2026-12-26-lane-d-intent-origin.md).

## Roadmap snapshot

This is the before/after measurement for
[roadmap item 5](https://github.com/mumei-lang/mumei/issues/1448).

- Core [#1466](https://github.com/mumei-lang/mumei/pull/1466) adds an
  `evidence_fingerprint` to successful object acceptance descriptors. Core
  already required canonical linker argument reproduction. Lane B keeps
  the same criterion: it invokes Core directly against a fresh bundle and
  passes the expected build ID. It does not submit an agent evidence-check
  attempt with an independently pinned fingerprint, so it does not score
  `attempt_bound`. The presence of a fingerprint is not proof of attempt
  binding or descriptor authenticity.
- Core [#1467](https://github.com/mumei-lang/mumei/pull/1467) adds offline
  CPU differential tests of the lifter, not a new acceptance path. The
  differential tests are a separate check, not part of the Lane B numerator.
- Demo [#199](https://github.com/mumei-lang/mumei-demo/pull/199) adds
  [port-divergence replay and risky-operation lint](../proofs/PORT_DIVERGENCE.md).
  Replay of the recorded LLM ports reproduced 26 divergences across 12 cases;
  it does not change the hand-written reference ports or measure fresh model
  output.
- Agent [#1343](https://github.com/mumei-lang/mumei-agent/pull/1343) can now
  refute supported Python bodies that violate extracted postconditions
  instead of treating the extracted contract alone as proof of the body.
  Demo [#201](https://github.com/mumei-lang/mumei-demo/pull/201) updates the
  expected audit scenario outcomes; it does not change the specimen corpus
  or scoring rules.

### Screening-only min/max helper shim metadata

`scripts/run_port_prompt_ablation.py --helper-shim-min-max` is an explicit opt-in screening aid, not a benchmark default. When the first verifier diagnostic is `Unknown function: min` or `Unknown function: max`, the harness verifies pinned pure helper atoms and re-verifies only that candidate with the helpers appended. This is deterministic asymmetric candidate repair: it is not canonical benchmark input, not a prompt change, not a proof or certificate, and not artifact acceptance evidence.

Shimmed results must record whether the shim was enabled or applied, helper source and atom hashes, harness version, helper verification status, and each applied case/variant/seed. Do not compare shimmed and unshimmed runs as the same benchmark input; keep them as separate screening evidence unless a future canonical migration decision versions the benchmark input itself.
