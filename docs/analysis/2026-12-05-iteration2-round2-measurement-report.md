# Real iteration-2 round-2 measurement — execution and outcome analysis (2026-12-05, SKELETON)

> **Status: skeleton** — structure and pre-registration/evidence-chain description
> complete; outcome distribution numbers are filled in after consumer
> independent verification confirms the bundle (orchestrator sequencing).
> Sections marked `[TBD: consumer-verified]` are placeholders, never
> preliminary claims.

Second execution of the pre-registered, role-separated, real-LLM iteration-2
measurement pipeline, now over the extended 216-case corpus with the declared
PY05-D01 corpus extension and refusal-aware exact coverage machinery.
Pre-registration log:
[mumei-demo#621](https://github.com/mumei-lang/mumei-demo/issues/621).

This document reports what was measured and what the evidence does and does
not establish. Nothing here is a claim of correctness, adequacy, approval,
defect detection, or semantic equivalence beyond the explicitly bounded scope
of the evidence bundle.

## Execution record

| Item | Value |
|---|---|
| Benchmark input | vendored 216-case `llm_contract_benchmark.json` sha256 `1d50972a35ded1333c94de0e425ad526fc8faa4495a0f8f4d29bdd556afc4a14` (producer merge commit `97ba62552706d95bd3c322c9e927a19359b8c65d`, mumei-agent#1634, re-vendored in mumei-demo#630) |
| Producer machinery revision | `53fa2d9d015d00f1fc0609c843c30b6fe6e48a97` (mumei-demo, includes #622/#627/#629/#633; scripts byte-identical to `b3584cb7f30d663e596020c39f1681090656db3f`) |
| Frozen plan digest | `839d8be18f5caab01055bf6a332aff16de7c85616d0107a87a626c95dad963e9` (posted to #621 commitment 4 **before** measurement start) |
| Freeze input assembly | sha256 `509347018aadc7609a9e092fc97b55237bac661460a867fe7ca8caf043eb9463` — assembled verbatim from vendored bytes, never a re-measurement (see below) |
| Generation model | `[TBD: from generation evidence]` via OpenRouter, seed 0, temperature 0 |
| Executor | binary sha256 `b2bc9b01808087994dac7b1642237d6a32d21aa291e4bfaabb4ce01c9f5bfe7f`, in-session build of mumei source commit `edc25008959581e34374a82fdf92a053106488ad`, version mumei-0.7.3 — identical pin to round-1, re-verified per [#614/#616 cross-version comparability analysis] |
| Bundle tarball sha256 | `8b6ed8b3a4cd802327defe7c8125ce0f458bfb2d64d6df5242a4e997ef34eb93` (143 files, real-shaped, `--synthetic` unused throughout) — supersedes `62f570f430858f5318556ae42017da1b72d0f4972fb607f4e8cd42fca10966c2`, see amendment record below |

## What is new in round-2

1. **Corpus extension**: the declared PY05-D01 false-acceptance extension
   (3 rows) joined the iteration corpus — 26 loop-justified rows + 3 declared
   rows = 29 corpus rows. The iteration admission of PY05-D01 is a DECLARED
   design decision (mumei-agent
   `docs/analysis/iteration2_corpus_extension_declared.json`, pre-registered
   in #621 commitment 2), categorically distinct from machine-derived
   loop-evidence justification; its outcome labels are verbatim slices of the
   vendored benchmark bytes.
2. **Refusal-aware exact coverage** (#629 machinery, pre-registered in #621
   commitment 2 amendment): generation rows are accounted as adopted ∪
   refused == corpus rows exactly and disjointly. Coverage was never
   relaxed — the accounting categories were extended. All 9 refusals in this
   round are verbatim-FAIL model-refusals; zero parse/provider/guard
   rejections.
3. **Freeze input assembly**: round-2 freeze consumed an assembled
   iteration-1-shaped input whose baseline labels are verbatim copies from
   the vendored 216-case benchmark bytes — honestly recorded as an assembly,
   never a re-measurement. The 26 overlapping rows cross-check byte-identical
   against the immutable round-1 measurement report; port pins were
   mechanically re-hashed from the static reference port tree with the
   pre-registered fixed-port cross-check passing on all 29 rows. No verifier
   execution happened in the assembly.

## Amendment record — witness completion and re-measurement (#621 commitment 5)

The first consumer re-check of the original bundle (tarball
`62f570f4…`) detected two producer defects, and the consumer's fail-closed
validation worked exactly as designed:

1. **Producer reference incoherence** — the bundle pinned
   `repository: mumei-lang/mumei-demo` with a merge commit belonging to
   mumei-agent. Root cause: packaging invocation error (wrong
   `--producer-merge-commit` argument), not machinery; corrected by
   re-packaging with `b3584cb7f30d663e596020c39f1681090656db3f`. Defensive
   validation making this class mechanically impossible at packaging time:
   [mumei-demo#634](https://github.com/mumei-lang/mumei-demo/pull/634).
2. **PY05-D01 baseline defect witness absent** — #611's corpus extension
   authoring added the port pair without the witness artifact (71/72 manifest
   entries). Measurement correctly failed closed to `unknown` verdicts, but
   the consumer schema rightfully requires pinned witness provenance for
   evaluated rows. Completed in
   [mumei-demo#633](https://github.com/mumei-lang/mumei-demo/pull/633): the
   witness is the verbatim Z3 counterexample on the buggy body against the
   defect-revealing strengthened clause (`{"x": 2, "lo": 1, "hi": 1}`),
   provenance class `mumei_counterexample_on_buggy` — machine-derived, not
   hand-picked. Post-hoc completion is blind-safe because witness retention
   is auxiliary per-row evidence, never a classification decision-table
   input.

Re-measurement under the commitment-5 amendment:

- **Determinism verified**: two executions with identical inputs produced
  byte-identical report bytes (environment-dependent digest concern excluded).
- **Classification outcomes invariant**: all 20 rows identical across
  correct_behavior_retained / regression / not_established /
  false_acceptance_resolution — exactly as the amendment declared.
- **Only delta**: PY05-D01 run1/2/3 witness-retention verdicts
  `unknown` → `retained` (the witness input lies inside the candidate-admitted
  region — consistent with the false_acceptance_resolution classifications).
- The superseded tarball digest remains recorded verbatim; evidence is
  corrected by supersession, never rewritten.

## Role separation

Role separation mirrors round-1: generation (role G) in a dedicated
session that never read iteration outcome artifacts; freeze+measurement
(roles F+M) in a separate session that never generated candidates; consumer
re-check in a third, independent session executing no producer code. Roles F
and M again shared one session (quota constraint), with ordering evidence
provided by the pre-registration commitments in #621 — the frozen plan digest
was publicly recorded before measurement start, and the commitment-5
amendment was publicly recorded before re-measurement. Disclosed deviation,
same class as round-1.

## Consumer re-check results

Independent consumer re-check (consumer-pilot, recomputation-based, no
producer code execution) of the corrected bundle tarball `8b6ed8b3…`:

- measurement lane: **verified**, problems 0
- generation lane: **verified**, problems 0

Both lanes verify digest chains, artifact self-containment, strict
`artifact://` resolution, freeze-plan/policy binding, row/candidate/report
pin consistency, refusal-aware exact accounting, and witness-provenance
completeness. Producer-declared surfaces remain explicitly unverified (actor
identity, declared timestamps, access-log completeness, semantic quality of
candidates). The first-pass re-check of the superseded bundle detected the
two producer defects documented in the amendment record — the independent
re-check process catching real defects before publication is the process
working as designed, twice in two rounds.

## Measured outcomes

Consumer-verified distribution — 20 rows measured, 9 rows
generation_refused (excluded from every denominator, reported as first-class
statistics):

| cohort | rows measured | correct_behavior_retained | false_acceptance_resolution | not_established | generation_refused |
|---|---|---|---|---|---|
| training | 6 | 0 | **3** (PY05-D01 run1/2/3) | 3 (TS03-D09 run1/2/3) | 0 |
| confirmatory | 3 | 3 | 0 | 0 | 5 |
| held_out | 5 | 4 | 0 | 1 | 1 |
| auxiliary | 6 | 6 | 0 | 0 | 3 |
| total | 20 | 13 | 3 | 4 | 9 |

Zero regression rows this round — every measured correct-behavior row whose
candidate exists either retained correct behavior or could not be
established; no candidate over-strengthened a correct row into a regression.
Compare round-1: 5 regressions in 26 rows. See the refusal analysis below for
the structural relationship.

## First measurement of the false-acceptance resolution path

Round-2 is the first time the `false_acceptance_resolution`
classification path has ever been measured: **PY05-D01 resolved 3/3** — in
every run, the candidate contract refuted the buggy implementation and was
proven against the fixed one, with the vacuity control passing.

What this establishes within its bounded scope: the vacuity-resistant design
of PY05-D01 (#611) works as intended. TS03-D09 — the corpus's original
false-acceptance specimen — never once reached the resolution path in either
round: its division-based defect structure makes the vacuity control
inconclusive, and the rows classify not_established (in round-2, post buggy
proven: the candidates did not even separate). PY05-D01 was specifically
engineered division-free so the vacuity guard could pass — and with the
guard passing, the resolution measurement actually executed, three for
three. The design hypothesis (vacuity, not candidate quality, was the
blocker) is confirmed by the outcome split within the same cohort, same
generation policy, same round.

What this does NOT establish: anything about live defect detection (reference
ports are hand-written with knowledge of the defect), original-language
implementation correctness, specification adequacy, or the generality of
resolution rates — three runs of one specimen under one generation policy is
an existence proof of the measurement path, not a rate estimate. The witness
retention verdicts (`retained` 3/3 post-amendment) corroborate that the
candidate-admitted input regions cover the pinned defect witnesses, within
the auxiliary-evidence boundary only.

## Generation refusal analysis

All 9 refusals are verbatim-FAIL model-refusals — the model declined to
emit a candidate rather than emitting a non-compliant one; zero parse,
provider, or guard rejections this round. Distribution: confirmatory 5
(GO03-D06/run2, RS01-D04 run1/2/3, SOL03-D08/run3), auxiliary 3
(PY03-D03/run3, SOL01-D07 run2/3), held_out 1 (RS03-D02/run1), training 0.

Round-1 had zero refusals (the escape hatch was not yet observable — #627
machinery) and 5 regression rows: GO03-D06/run3, PY03-D03/run1,
RS03-D02/run3, SOL01-D07/run3, SOL03-D08/run2. The round-2 guidance revision
instructed the model to refuse rather than guess when it could not produce a
contract it believed correct. The overlap is suggestive: SOL01-D07/run3 —
a round-1 regression row — is a round-2 refusal, and RS03-D02/run1 —
not_established in round-1 — is also a round-2 refusal. The guidance change
appears to have converted part of the over-strengthening failure mode into
honest refusals: instead of emitting a too-strong candidate that refutes even
the correct implementation, the model declines. This is the intended
fail-closed posture — a refused row is never evidence of resolution, but it
is also never false evidence of regression, and it is accounted exactly.

This is a correlation across two rounds with different corpora, not a
controlled experiment; per-generation variance remains large and no rate
claim is made.

## What this evidence does not establish

- live defect detection — reference ports are hand-written with knowledge of the defects
- original-language implementation correctness — only the reference port bodies are checked
- specification adequacy — mathematical verification cannot establish a spec says the right thing
- approval, correctness, semantic equivalence
- the declared extension rows (PY05-D01) carry no loop-evidence iteration
  justification — their admission is a declared design decision, and nothing
  in this round retroactively machine-justifies it
- baseline labels are verbatim copies of the vendored benchmark bytes
  assembled into the freeze input — never re-measurements; the freeze input
  assembly executed no verifier
- the executor binary is an in-session build pin (sha256-verified, same pin
  as round-1); per the cross-version comparability analysis (#614), binary
  identity does not transport across machines or versions — cross-round
  numeric comparison is valid only at the layered-probe level: same plan
  digest semantics, same decision table, same vacuity control, same port
  tree, not same bytes
- generation refusals are model output choices under the revised guidance,
  never measurement failures and never evidence about the rows' defects
