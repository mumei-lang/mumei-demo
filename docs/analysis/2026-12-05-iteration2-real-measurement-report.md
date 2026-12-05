# Real iteration-2 measurement — execution and outcome analysis (2026-12-05)

First execution of the pre-registered, role-separated, real-LLM iteration-2
measurement pipeline: real candidate generation → freeze → measurement →
packaging → independent consumer re-check. Pre-registration log:
[mumei-demo#608](https://github.com/mumei-lang/mumei-demo/issues/608).

This document reports what was measured and what the evidence does and does
not establish. Nothing here is a claim of correctness, adequacy, approval,
defect detection, or semantic equivalence beyond the explicitly bounded scope
of the evidence bundle.

## Execution record

| Item | Value |
|---|---|
| Benchmark input sha256 | `5f32710cb40d5b99d404fa4922fc760759488d0e7d2acbbf75c00f36e975329e` |
| Producer machinery revision | `f390ef8edc34aa982ebf5492b61465005f4376f5` (mumei-demo, includes #605/#607/#609) |
| Frozen plan digest | `7c8a3961eb3a4748761b8cab75a136bb0a93a5a8a9251c2596e8385d26715e27` (posted to #608 commitment 2 **before** measurement start) |
| Generation model | `openai/gpt-6-luna` via OpenRouter, seed 0, temperature 0 |
| Executor | binary sha256 `b2bc9b01808087994dac7b1642237d6a32d21aa291e4bfaabb4ce01c9f5bfe7f`, in-session build of mumei source commit `edc25008959581e34374a82fdf92a053106488ad`, version mumei-0.7.3 |
| Bundle tarball sha256 | `bfc6e5c0b97c2d6b1e6bd3d34ced1903c33e8bf4412a00e66702e321ce4c4cd9` (169 files, real-shaped, `--synthetic` unused throughout) |

Role separation: generation (role G) in a dedicated session that never read
iteration-1 outcome artifacts; freeze+measurement (roles F+M) in a separate
session that never generated candidates; consumer re-check in a third,
independent session that executed no producer code. Because no additional
session quota was available, roles F and M shared one session; ordering
evidence was instead provided by the pre-registration commitments in #608
(frozen plan digest committed publicly before measurement start). This is a
disclosed deviation from the ideal four-session separation.

## Consumer re-check results

Independent consumer re-check (consumer-pilot main `58b62bce`,
recomputation-based, no producer code execution):

- measurement lane: **verified**, 9/9 checks, problems 0
- generation lane: **verified**, 7/7 checks, problems 0

Both lanes verify digest chains, artifact self-containment, strict
`artifact://` resolution, freeze-plan/policy binding, row/candidate/report
pin consistency, and evidence-class consistency. Producer-declared surfaces
remain explicitly unverified (actor identity, declared timestamps, access-log
completeness, semantic quality of candidates — see consumer output
`producer_declared_not_consumer_verified`).

During the first consumer re-check, a consumer-side self-contradiction was
found: the generation lane required `synthetic: false` markers in reports
while its marker scan rejected any JSON file containing a `synthetic` key,
making conforming real-shaped bundles structurally unverifiable. Fixed in
consumer-pilot#133 (scan scoped to artifact-role files) without touching
bundle bytes; verification above used the fixed consumer on unchanged bytes.
This is exactly the class of bug independent re-checking exists to catch —
and it was caught before any evidence was published.

## Measured outcomes (26 rows, 4 cohorts)

Distribution: **correct_behavior_retained 17 / regression 5 /
not_established 4**.

### Correct-row non-regression

Of the 23 rows whose baseline label is correct behavior (all rows except the
three TS03-D09 training rows):

- 17/23 retained correct behavior end-to-end: the candidate specification
  refuted the buggy implementation and was proven against the fixed one.
- 5/23 classified regression: GO03-D06 run3, PY03-D03 run1, RS03-D02 run3,
  SOL01-D07 run3 (all buggy refuted + fixed refuted — the candidate spec was
  over-strengthened so that even the correct implementation violates it), and
  SOL03-D08 run2 (fixed inconclusive).
- 1/23 not_established: RS03-D02 run1 (both outcomes inconclusive — the
  solver resolved neither direction).

Per-run variance is visible: e.g. PY03-D03 run1 regressed while runs 2–3
retained correct behavior. The runs are independent LLM generations, so
candidate quality varies per run even at temperature 0 (25 distinct candidate
digests across 26 rows). The evidence therefore characterizes the
*per-generation distribution*, not a deterministic per-defect verdict.

### TS03-D09 consistency (vacuity-guarded)

All three training-cohort rows (TS03-D09, the visible false-acceptance
specimen) are not_established with identical outcome shape: buggy **proven**
and fixed **proven**. The candidate spec was satisfied by the buggy
implementation, so the vacuity control correctly refused any resolution —
the spec cannot distinguish the defect, and the machinery reports this as
explicitly unresolved rather than as a false negative. Reproducible across
all three independent runs, suggesting the defect pattern itself (not
generation luck) drives the vacuity: the generated spec converges on a shape
both implementations satisfy.

### What is not measured

- **False-acceptance resolution**: zero measured rows. TS03-D09 is the only
  false-acceptance specimen in the corpus, and all three of its runs were
  vacuity-guarded. The pipeline's ability to resolve a false acceptance into
  detection is entirely unmeasured by this execution.
- **not_resolved / over_strengthening_indicator / false_acceptance_resolution
  classifications**: none occurred, so those decision-table paths carry no
  real evidence from this run.

## Limitations (explicit)

1. **No false-acceptance evidence** — see above. A corpus extension with
   additional false-acceptance specimens is required before any claim about
   detection capability can even be evaluated.
2. **Cross-version comparability not established** — executor identity is
   pinned per-run by in-session binary digest. Comparisons across mumei
   versions or across machines are not meaningful without a dedicated
   comparability study.
3. **F+M shared-session deviation** — freeze and measurement shared one
   session due to quota; ordering evidence rests on the public
   pre-registration commitments in #608 instead of a fourth session.
4. **Producer-declared trust surfaces** — actor identity, declared
   timestamps, generation-time access-log completeness, and candidate
   semantic quality are producer-declared and consumer-unverified by design;
   the consumer verifies structure and digest chains, not honesty of the
   producer process.
5. **Single model, single execution** — one provider/model at temperature 0
   seed 0; no generality across models, temperatures, or repetitions is
   claimed.
6. **Solver-inconclusive rows** — RS03-D02 run1 shows the solver may resolve
   neither direction; such rows are honestly not_established and reduce
   effective coverage.

## Follow-ups

- Corpus extension with false-acceptance specimens so that the
  false_acceptance_resolution path becomes measurable.
- Decision (not yet made): durable persistence location for the real
  evidence bundle bytes (currently retained in execution-session workspace).
- Cross-verifier-version comparability study design.
