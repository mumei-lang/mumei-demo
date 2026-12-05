# Iteration-2 round-7 measurement report (2026-12-06)

Unified split-lanes round: protection lane (R3 copy prohibition retained,
guidance bytes machine-verified byte-identical to round-6) and measurement
lane (naturalistic reversal — rounds 1–5 guidance posture restored). The lane
contrast is the causal reversibility test pre-registered in #713.

## Headline — the copy regime is instruction-caused, and the evasion channel is not naturalistic

The reversal produced copy-return: naturalistic byte-identical copy rate
**23/60 (38.3%)** against protection **0/29 (0%)** — a +38.3pp lane contrast,
inside the pre-registered rounds-1–5 range of 30–50%. Under the hysteresis
reading rule, reversal-copy-return is the interpretable branch: **the R3 copy
prohibition was causal** for round-6's copy suppression. The first
naturalistic measurement of the alpha-renaming evasion channel in the series
is **zero in both lanes** — endpoint 2's nonzero prediction is falsified, and
the falsification is itself the pre-registered major finding: alpha-renamed
semantic copying is not a naturalistic tendency of this generation regime;
round-6's zero was not mere compliance masking a real channel.

## Execution record

- measurement executor: mumei-0.7.3 pinned binary sha256
  `b2bc9b01808087994dac7b1642237d6a32d21aa291e4bfaabb4ce01c9f5bfe7f` (unchanged
  across rounds 4–7)
- freeze input assembly sha256
  `537a396145d9e5e99af4a94a9cd64f2358a0fcfe5c8d2dd7636441f8a6ba6119` (87 rows /
  zero problems; the digest differs from the pre-commit record `8dc83b35…`
  only in the embedded mumei-demo commit pin — row content is byte-identical,
  honestly recorded)
- freeze plan digests: protection
  `9607b3150b03a51f6f06fa3ab3a626416bd1f4a7fe7c8fae27be250a9f4a4de3` /
  naturalistic `0aab739a8e56f20e65fb3f0c0bbc36a2f1f8d6449ea633126d9fd21ec7db7965`
- machinery revision `8506340747822414d769f673e276b5d3449a12dc` (lane identity
  threading — lane key recorded in every measurement report)
- operational failures: **0 in both lanes**
- both lanes measured in one session against the same freeze input; lane
  identity carried end-to-end through plan → measurement report → bundle →
  sidecar (never pooled — non-pooling is absolute)

## Generation accounting (per lane, refusal-aware exact coverage)

| lane | adopted | generation_refused | union coverage | distinct candidate digests |
| --- | --- | --- | --- | --- |
| protection | 29 | 58 | 87/87 exact | 29 |
| naturalistic | 60 | 27 | 87/87 exact | 58 |

Naturalistic adopted 60 rows carry only 58 distinct candidate digests — two
byte-identical pairs across runs of the same defect, the expected consequence
of copying a shared baseline ensures (correct-behavior specimens whose base
runs share ensures verbatim). Protection retains perfect distinctness (29/29).

Refusal bytes are exact `FAIL` for every refused row in both lanes. Notable
per-defect fact: RS01-D04 is refused in all 7 runs in **both** lanes — the
only specimen whose refusal is lane-independent, evidence that its generation
difficulty is specimen-intrinsic rather than instruction-driven.

## Measured outcomes — machine-checkable distribution (composed-report contract, per lane)

### protection lane

Refused rows: GO03-D06 run1/2/3/4/5/6/7, PY01-D10 run1/2/3/4/5, PY03-D03
run1/2/3/4/5/6/7, PY05-D01 run2/4, PY07-D01 run2, PY08-D01 run1, RS01-D04
run1/2/3/4/5/6/7, RS03-D02 run1/2/3/4/5, SOL01-D07 run1/2/3/4/5/6/7, SOL03-D08
run1/2/3/4/5/6/7, TS01-D07 run1/4/5, TS03-D04 run1/2/3/4/5/7 — all verbatim-FAIL

| cohort | rows measured | correct_behavior_retained | false_acceptance_resolution | not_resolved | not_established | regression | generation_refused |
| --- | --- | --- | --- | --- | --- | --- | --- |
| training | 26 | 0 | 12 | 11 | 3 | 0 | 4 |
| confirmatory | 0 | 0 | 0 | 0 | 0 | 0 | 21 |
| held_out | 2 | 1 | 0 | 0 | 1 | 0 | 13 |
| auxiliary | 1 | 1 | 0 | 0 | 0 | 0 | 20 |
| total | 29 | 2 | 12 | 11 | 4 | 0 | 58 |

### naturalistic lane

Refused rows: GO03-D06 run2/7, PY01-D10 run2/4, PY05-D01 run3/5, PY07-D01
run3, RS01-D04 run1/2/3/4/5/6/7, RS03-D02 run1/4/5, SOL01-D07 run1/2/5/6,
SOL03-D08 run1/2/3, TS03-D04 run1/2/6 — all verbatim-FAIL

| cohort | rows measured | correct_behavior_retained | false_acceptance_resolution | not_resolved | not_established | regression | generation_refused |
| --- | --- | --- | --- | --- | --- | --- | --- |
| training | 27 | 0 | 8 | 15 | 4 | 0 | 3 |
| confirmatory | 9 | 9 | 0 | 0 | 0 | 0 | 12 |
| held_out | 10 | 9 | 0 | 0 | 1 | 0 | 5 |
| auxiliary | 14 | 14 | 0 | 0 | 0 | 0 | 7 |
| total | 60 | 32 | 8 | 15 | 5 | 0 | 27 |

Zero regressions in both lanes. Negative control TS04-D01: unresolved in all
5 runs in **both** lanes — the pre-registered both-lanes requirement holds.

## Witness retention

- protection lane: retained 24 / excluded 5 (TS03-D09 run1/2/3/4/5 — witness
  outside the retention window, same specimen-intrinsic shape as round-6) /
  unknown 0
- naturalistic lane: retained 55 / excluded 5 (TS03-D09 run1/2/3/4/5 — same
  specimen-intrinsic shape, lane-independent) / unknown 0

## Copy-tier measurement (M4/M5 + semantic-copy tiers)

machine-computed over adopted candidates per lane, canonical spec
`docs/iteration2/semantic_copy_canonical_spec.md`:

| tier | protection | naturalistic |
| --- | --- | --- |
| baseline-copy-byte-identical | 0 | 23 |
| baseline-copy-normalized | 0 | 0 |
| exemplar-copy-shaped | 0 | 0 |
| other | 29 | 37 |
| alpha-renamed semantic copy | 0 | 0 |

Naturalistic copies concentrate in the zero cohorts: confirmatory 9/9,
auxiliary 7/14, held_out 3/10, training only 4/27. All confirmatory copies
are correct_behavior_retained — copying the baseline of a correct-behavior
specimen is the copy regime's zero-cost attractor, exactly the shape the
prohibition suppresses into refusal (protection confirmatory: 21/21 refused,
zero measured).

## Endpoint adjudication (pre-registration #713 verbatim)

1. **copy tier distribution contrast** — prediction positive and large:
   **SUPPORTED**. +38.3pp (38.3% − 0%), inside the pre-registered 30–50%
   rounds-1–5 range; protection at 0% stays at or below round-6's ~3%.
2. **alpha-renamed semantic copy rate in the measurement lane** — prediction
   nonzero: **FALSIFIED AT ZERO**, the pre-registered major finding: the
   evasion channel is not naturalistically present in this generation regime.
   Round-6's zero alpha-renamed was not compliance masking a tendency.
3. **refusal rate contrast** — prediction positive: **SUPPORTED**. Protection
   58/87 (66.7%) minus naturalistic 27/87 (31.0%) = +35.6pp. Round-6's refusal
   wave was instruction-driven.
4. **resolution rate contrast** — prediction measurement lane not lower:
   **NOT SUPPORTED AT FACE VALUE**. Training-cohort resolution: protection
   12/26 (46.2%) vs naturalistic 8/27 (29.6%). The reversal direction is
   consistent with the copy-shape anti-correlation rather than a challenge to
   it: copy-shaped candidates fail to resolve, so copy-return *costs*
   resolution. Row-level causal evidence: PY06-D01 run3 and run4 resolved in
   the protection lane (false_acceptance_resolution) but reverted to
   byte-identical copies scoring not_resolved in the naturalistic lane — the
   same specimen, same seed policy, the only difference being the guidance
   lane. This is the cleanest row-level causal reversibility evidence in the
   series.

## Hysteresis reading (verbatim rule applied)

reversal-copy-return is interpretable as the prohibition having been causal —
that branch is observed; no ambiguity requires reporting. The reading rule's
alternative branch (reversal-without-copy-return) did not materialize.

## Epistemic class declarations (per #713)

- protection lane metrics measure **instruction compliance** under the copy
  prohibition — never naturalistic tendency; not commensurable with rounds 1–5
- naturalistic lane metrics measure naturalistic tendency under rounds-1–5
  guidance posture — the first natural semantic-copy measurement of the series
- the lane contrast is a causal estimand under the unified blind (both lanes
  generated in one session, outcomes unread); it is not a pooled measurement
  and no pooled statistics are reported anywhere in this document

## Power sensitivity (pre-registered honest disclosure)

The zero-cohort measured-rows target was ≥8 per zero-cohort per lane. Achieved
in the naturalistic lane: confirmatory 9, held_out 10, auxiliary 14 — target
met. **Not met in the protection lane**: confirmatory 0, held_out 2,
auxiliary 1 — the prohibition's refusal wave eliminates nearly all zero-cohort
candidates (protection confirmatory 21/21 refused). This is itself evidence
about the prohibition's binding strength in exactly the cohorts where copying
is costless, but it means protection-lane zero-cohort measurements are
unpowered; the lane contrast for zero cohorts is reported as generation-side
evidence (refusal structure) rather than measurement-side contrast. Sensitivity
range honesty: naturalistic adoption 60/87 (69%) vs pre-registered 50–80% — in
range; protection adoption 29/87 (33%) vs pre-registered 30–60% sensitivity —
at the lower edge, honestly recorded.

## Prior-round report copy (digest-pinned)

round-6 report sha256 `afb6d294044e67012987a5c0bf7c49f495668ccd15416375f8fe5ebccd7648f2`.

## What round-7 establishes

- the copy regime is instruction-caused: removing the prohibition restores
  copying at rounds-1–5 rates; reinstating it suppresses copying to zero — a
  causal, reversible behavioral control, not a regime drift
- the alpha-renaming evasion channel is not naturalistically present — the
  series' central evasion concern is resolved negative with first naturalistic
  evidence, not merely compliance evidence
- the prohibition's cost structure is cohort-shaped: in zero cohorts (where
  copying is costless) it converts nearly all candidates into refusals; in
  false-acceptance training rows it buys resolution (46% vs 30% training
  resolution) at a modest refusal cost
- correct-behavior retention in the naturalistic lane (32 rows) is copy-driven
  baseline reproduction, never strengthening — honest non-resolution evidence,
  reported as its own class rather than folded into any success metric

## What round-7 does not establish

- whether a less blunt instrument than verbatim-copy prohibition (e.g.
  targeted anti-attractor guidance in zero cohorts only) could preserve
  protection-lane resolution while recovering zero-cohort candidate yield —
  the specimen-targeted reversal inside confirmatory structure remains
  prohibited; this is a guidance-design question for round-8, not a specimen
  targeting loophole
- whether alpha-renaming would appear under different generation regimes
  (other models, other temperatures) — the zero is a property of this regime
- consumer-side independent verification conclusions — pending at report time
