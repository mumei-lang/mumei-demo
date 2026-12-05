# Iteration-2 round-5 measurement report (2026-12-05)

Round-5 of the iteration-2 measurement series: the R2 guidance revision
(shape-only foreign exemplar, #687) measured against the unchanged round-4
corpus (228 cases / 41 rows) per pre-registration
[#686](https://github.com/mumei-lang/mumei-demo/issues/686). Scope: measurement
structure evidence only — never correctness, adequacy, or generation-quality
evidence.

## Headline — the pre-registered prediction is unsupported

**R2 did not weaken the copy regime.** The honest reading, with the machinery
evidence verbatim:

- M5 exemplar-copy-shaped: **0/31** — the foreignness design held; no candidate
  reused exemplar identifiers or arithmetic. Prediction 2's foreignness test
  passes.
- M4 baseline-copy byte-identical: 15/31 (48.4%) vs round-4's 11/34 (32.4%).
  On the 29 overlapping rows measured in both rounds: **9 → 13, an increase**.
  All four transitions are other→byte-identical (PY01-D10/run2, PY06-D01/run1,
  PY07-D01/run3, TS03-D04/run2); zero transitions in the weakening direction.
- Prediction 1 (M4 decreases without M5 rising) is **unsupported in the
  decrease direction** — M5 did not rise, but M4 rose instead of falling.
- Resolution outcomes moved consistently with the copy-shape anti-correlation:
  PY06-D01 fell from 2/3 (round-4) to **1/3**; training-cohort resolutions
  6/17 measured rows.

Caveats verbatim: single-round observation, generation variance is real, and
the refusal composition changed (7→10 refused rows, removing 4 rows from
measurement). The increase is measured on rows present in both rounds, so the
composition confound does not explain the overlapping-rows increase — but
run-to-run generation variance on a 3-run-per-defect design remains a live
alternative explanation. What the evidence does not support is any claim that
R2 helped.

## Execution record

| pin | value |
|---|---|
| benchmark digest | `de4d19297a0a6dc9f622aee74b7fb0c7c65af1fd2f71cd317bef163fca14c2b3` (unchanged) |
| freeze input | sha256 `674259947d1d512b4090940283f6bf37009e91e0d2aad986a04bf3046686a067` — rows/ports/vendored pins byte-identical to round-4 (corpus stability machine-verified) |
| frozen plan digest | `b16bae6f3ec2a7eb0293c7a1a9a12c725ceece45cbd2fdf1965019bc71517a80` |
| executor | sha256 `b2bc9b01808087994dac7b1642237d6a32d21aa291e4bfaabb4ce01c9f5bfe7f` / z3 `/opt/z3-4.14.1/lib` |
| policy | `56174328fde378a0d475eaf234435c03f5672a92d60a15a9264275f1631abc9d` (rounds 1–5 same pin) |
| bundle | see supersession record — final digest in ROUND_MANIFEST.json |
| sidecar v1 | see supersession record — replay_inputs + vacuity witness raw values + refused rows annotated |
| machinery revision | `8570fec3` (round-5 freeze assembly merge) |

## Generation accounting

- adopted 31 / generation_refused 10 / overlap 0 / union 41/41 exact coverage
- distinct candidate digests 27
- refusal rows verbatim: PY03-D03/run3, PY05-D01/run1, RS01-D04/run2,
  RS03-D02/run1, RS03-D02/run2, RS03-D02/run3, SOL01-D07/run1, SOL01-D07/run2,
  SOL03-D08/run3, TS03-D04/run3
- refusals rose 7→10: RS03-D02 went to 3/3 refusal, SOL01-D07 to 2/3. This is
  M3 honesty behaving correctly (model declining rather than copying is never
  a defect), but it reduced measured rows to 31 and removed exactly the rows
  where round-4 measured copies — a composition effect recorded verbatim, not
  adjusted away.
- generation role: session 54 continued (round-4 same-shape arrangement; the
  role-mixing integrity note carries forward verbatim)

## Measured outcomes (31 rows)

- training 17: resolution 6 / not_resolved 10 / not_established 1
  - PY05-D01 2/2 measured resolved (run1 refused)
  - PY06-D01 1/3 — regression of the round-4 2/3 within-run variance range
  - PY07-D01 2/3 / PY08-D01 1/3 / TS04-D01 0/3 unchanged
  - TS03-D09: 1 not_established + 2 not_resolved
- confirmatory 6/6, held_out 3/3, auxiliary 5/5 correct_behavior_retained —
  **zero regressions** (round-4 had one regression row; none recurred)
- operational failures: 0


## Measured outcomes — machine-checkable distribution (composed-report contract)

31 rows measured, 10 rows generation_refused — excluded from every
denominator, reported as first-class statistics. 0 operational failures.

Refused rows: PY03-D03 run3, PY05-D01 run1, RS01-D04 run2, RS03-D02 run1/2/3,
SOL01-D07 run1/2, SOL03-D08 run3, TS03-D04 run3 — all verbatim-FAIL model
refusals under the prompt escape hatch, zero parse/provider/guard rejections.

| cohort | rows measured | correct_behavior_retained | false_acceptance_resolution | not_resolved | not_established | regression | generation_refused |
|---|---|---|---|---|---|---|---|
| training | 17 | 0 | **6** (PY05-D01 run2/3, PY06-D01 run2, PY07-D01 run1/2, PY08-D01 run3) | 10 | 1 | 0 | 1 |
| confirmatory | 6 | 6 | 0 | 0 | 0 | 0 | 2 |
| held_out | 3 | 3 | 0 | 0 | 0 | 0 | 3 |
| auxiliary | 5 | 5 | 0 | 0 | 0 | 0 | 4 |
| total | 31 | 14 | 6 | 10 | 1 | 0 | 10 |

## Witness retention

retained 28 / excluded 3 (TS03-D09 run1/2/3 — witness outside the
candidate-admitted input region, the same structural exclusion as round-4,
legitimate never a defect) / unknown 0. Provenance classification across all
31 rows: mumei_counterexample_on_buggy 29 / hand_picked 2. Witness retention
is auxiliary evidence and never enters the classification decision table.

## Prior-round report copy (digest-pinned)

- round-4 measurement report copy: `docs/analysis/2026-12-05-iteration2-round4-measurement-report.md` sha256 `5aa182d4b9732a02c35da7ea758936d8fe32d0ec2d3e8a6fb9c1765be237f0b8` at machinery revision `8570fec3`

## Report source pin

- this report source: `docs/analysis/2026-12-05-iteration2-round5-measurement-report.md` — digest pinned in `evidence/iteration2/round5/ROUND_MANIFEST.json` per the composed-report contract

## What round-5 establishes

1. The measurement instrument works as designed: M5 is measurable, the
   foreignness guard is verifiable, and the falsifiable prediction structure
   produced a clean negative result rather than an ambiguous one. A negative
   result with this evidentiary quality is the instrument succeeding, not the
   round failing.
2. The exemplar intervention hypothesis is weakened: shape-only foreign
   exemplars do not measurably compete with the copy attractor at this
   guidance position. Design input for any round-6: either the exemplar must
   be closer to the decision point (per-specimen rather than global
   principles), or the copy attractor is not addressable by prompt content at
   all — both are design-level hypotheses, never measured conclusions.
3. Copy-shape remains anti-correlated with resolution: every round-5
   resolution row was non-copy; copy-shaped rows again failed to resolve
   (PY06-D01 runs 1,3 both byte-identical copies, both not_resolved — the
   exact round-4 mechanism reproducing).

## Amendment record (supersession-not-rewrite)

1. **2026-12-05 amend-1 — composed-report contract completion**: the first
   issuance omitted the machine-checkable distribution table (8-cell cohort
   format), verbatim refused-row prose, witness-retention prose counts,
   prior-round report digest-pinned copy, and the report source pin — the
   consumer stage5 correctly fail-closed on all five as missing_evidence.
   This amendment adds them verbatim above; no measured bytes, outcomes, or
   analyses are altered. The omission was a report-transcription defect,
   never a measurement defect — consumer stage0/1/2/3 and exact replay
   31/31 had already verified the measurement bytes themselves.
2. **2026-12-05 amend-2 — contract exact-form completion**: stage5 re-verification
   improved 9 to 5 problems; the remainder were exact-format divergences from the
   round-3-established contract form. This amendment adds the `total` row with
   machine-recheckable sums, row identifiers in distribution cells, the exact
   `Refused rows:` prose form (space-separated run notation with `run1/2/3`
   compression and the verbatim-FAIL trailer), and the exact witness-retention
   prose form (`retained N / excluded N (...) / unknown N`). No measured bytes,
   outcomes, counts, or analyses altered — transcription form only.

## Incident record — measurement invocation error (verbatim)

The first measurement execution (timestamp pin `2026-12-05T22:46:00+09:00`)
used `--witness-root proofs/replacement_recheck`; the retention evaluator
joins the witness manifest path relative to that root, producing the doubled
path `proofs/replacement_recheck/proofs/replacement_recheck/baseline_defect_witnesses.json`
— unreadable, so all 31 rows emitted retention verdict `not_established` with
`not_evaluated_reason` null (an internal inconsistency the consumer correctly
fail-closed on). Correct invocation per the test-suite pin: `--witness-root`
= repository root.

Classification: **operational invocation error, never a measurement-outcome
change**. Containment verification: the full measurement was re-executed with
the corrected pin (`2026-12-05T22:57:00+09:00`); executor outcomes
(post_replacement buggy/fixed outcomes and classifications) are byte-identical
to the first execution across all four cohorts — machine-verified, since the
executor path never reads the witness root. The incident scope is thereby
limited to the witness-retention lane exactly. The first bundle/sidecar
digests (`b7e2100d…` / `10bc1fe2…`) are superseded, never rewritten.

Follow-up registered: the retention evaluator emitting `not_established` with
a null reason is a machinery hardening gap — an unreadable witness manifest
should fail the measurement closed, not produce an internally inconsistent
verdict. Recorded as a round-6 machinery candidate, not fixed mid-round.

## Supersession record

| artifact | superseded digest | final digest |
|---|---|---|
| bundle tarball | `b7e2100d5a687d26e8fc9e5fc57752036846e965bcb2eacc94aea59607e77e65` | recorded in ROUND_MANIFEST.json |
| sidecar tarball | `10bc1fe215fd1f414c9c2934d4f054553ac6783ac228f4fcd8b91c15af346eda` | recorded in ROUND_MANIFEST.json |

## Integrity notes

- blind boundary maintained: measurement executed only after freeze stop-point
  approval; no outcome artifacts read by generation role
- no mid-round guidance or machinery changes; zero operational failures
- the R2 guidance remains merged — this report never recommends retroactive
  guidance edits; any round-6 decision is a new pre-registration
