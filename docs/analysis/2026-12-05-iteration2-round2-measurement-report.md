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

`[TBD: mirror round-1 disclosure — generation role G session, freeze+measurement roles F+M session, consumer independent session; disclose any deviation]`

## Consumer re-check results

`[TBD: consumer-verified — lanes, check counts, problems, consumer revision]`

## Measured outcomes

`[TBD: consumer-verified — per-cohort distribution table: rows measured,
correct_behavior_retained, regression, false_acceptance_resolution,
over_strengthening_indicator, not_resolved, not_established, generation_refused]`

Executor-observed distribution (pre-consumer-verification, recorded here for
the skeleton structure only — NOT a published result):

- 20 rows measured / 9 rows generation_refused (excluded from denominators,
  reported as first-class statistics)
- training: false_acceptance_resolution 3 (PY05-D01 run1/2/3), not_established 3
- confirmatory: correct_behavior_retained 3
- held_out: correct_behavior_retained 4, not_established 1
- auxiliary: correct_behavior_retained 6

## First measurement of the false-acceptance resolution path

`[TBD: consumer-verified analysis — what PY05-D01 3/3 resolution establishes
within its bounded scope, what it does not establish; comparison with
TS03-D09 vacuity-guarded outcomes; per-generation distribution framing]`

## Generation refusal analysis

`[TBD: which rows refused, per-cohort distribution, comparison with round-1
zero-refusal round; refusal is a model output choice, never a measurement
failure]`

## What this evidence does not establish

`[TBD: final — mirror round-1 never-established list plus round-2-specific
boundaries: declared extension rows carry no loop-evidence justification;
baseline labels are verbatim benchmark copies, not re-measurements;
cross-version comparability limits of the in-session binary pin]`
