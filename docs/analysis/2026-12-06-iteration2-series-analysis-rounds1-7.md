# Iteration-2 series analysis — rounds 1–7 (2026-12-06)

Series-level synthesis across seven measurement rounds of the LLM contract
strengthening measurement program. Positioned as an interim report toward the
v0.7.4 readiness line: the measurement instrument itself is the deliverable
being assessed, never a product-quality claim about the generation model.

## 1. What the series established, in order of evidentiary strength

### 1.1 The copy regime is instruction-caused (round-7, causal evidence)

The unified split-lanes design produced the series' first causal test:
removing the R3 copy prohibition restores byte-identical copying at 38.3%
(inside the rounds-1–5 naturalistic range of 30–50%); reinstating it
suppresses copying to zero. The hysteresis reading rule's interpretable
branch (reversal-copy-return) was observed — the prohibition was causal, not
a spectator of regime drift. Row-level confirmation: PY06-D01 run3/run4
resolved under prohibition and reverted to copies scoring not_resolved
without it — same specimen, same seed policy, guidance lane as the only
difference.

### 1.2 The alpha-renaming evasion channel is not naturalistically present (round-7, first naturalistic measurement)

Zero alpha-renamed semantic copies in the naturalistic lane — endpoint 2's
nonzero prediction falsified, and the falsification is itself the
pre-registered major finding. Round-6's zero was not compliance masking a
tendency; the channel does not exist in this generation regime. This closes
the series' central evasion concern with naturalistic evidence rather than
compliance evidence — the strongest form of negative evidence the instrument
can produce.

### 1.3 The copy-shape anti-correlation (rounds 4–7, consistent direction)

Copy-shaped candidates fail to resolve across every round that measured both:
round-4 copy rate 32.4% with collapsing resolution; round-5 copy 48.4% with
training resolution 6/17; round-6 copy 3.2% with training resolution 12/27
(series high at the time); round-7 naturalistic copy-return cost resolution
(29.6% vs protection 46.2% in training). The direction never inverted. The
copy regime was never a strengthening regime — it was an evasion of the
strengthening task.

### 1.4 The measurement instrument itself works (rounds 5–7, consumer-verified)

Four consecutive complete closes (rounds 4–7): consumer independent
re-verification of every evidence layer, with the fail-closed instrument
catching real producer defects (round-6 vacuity conditional semantics,
round-6 sidecar packaging regression) that were then fixed at the machinery
level — the detection loop functioning as designed, not merely passing.

## 2. The cost structure, honestly

The prohibition's cost is cohort-shaped, and round-7 measured it precisely:

- in zero cohorts (correct-behavior specimens where copying is costless),
  protection converts nearly all candidates into refusals — confirmatory
  21/21 refused, zero measured rows; the lane is unpowered there by design
  consequence
- in false-acceptance training rows, protection buys resolution
  (46.2% vs naturalistic 29.6%) at modest refusal cost
- the naturalistic lane's correct_behavior_retained rows (32/60) are
  copy-driven baseline reproduction — never strengthening — reported as their
  own honest class in every round since the vocabulary stabilized

Refusal is the honest cost of a binding prohibition, never a defect to be
optimized away — the pre-registration series prohibits refusal-rate
optimization explicitly, and round-7 confirms why: the refusal wave IS the
evidence that the instruction binds.

## 3. What remains unresolved

1. **Zero-cohort power in the protection lane** — the structural tension
   between prohibition strength and measurement power is unresolved by
   design: you cannot measure what the instruction prevents. Round-7 reported
   this as generation-side evidence; a measurement-side solution (if any) is
   a guidance-design question for future rounds — never a specimen-targeting
   loophole.
2. **Refusal-rate structural understanding** — RS01-D04 is refused in all 7
   runs in both lanes: specimen-intrinsic generation difficulty exists
   independent of instruction. The decomposition of refusal into
   instruction-driven vs specimen-intrinsic components is only partially
   understood; per-defect refusal structure is now measurable but not yet
   explained.
3. **Regime generality** — all series evidence is bound to this generation
   regime (model, decoding, prompt shape). Alpha-renaming's absence is a
   property of this regime; other regimes may differ. The instrument is
   regime-portable; the findings are not automatically.
4. **Strictness ceiling** — even at series-best resolution (~46% training in
   protection lane), over half of false-acceptance rows do not resolve. The
   ceiling's composition (specimen difficulty vs generation capability vs
   guidance quality) is unmeasured.

## 4. Instrument maturity assessment (v0.7.4 readiness framing)

The measurement instrument demonstrates, with consumer-verified evidence:
pre-registration discipline held across 5 consecutive rounds; falsifiable
predictions adjudicated including falsified ones; fail-closed validation
catching real defects; honest-absence semantics canonicalized; causal
identification achieved for the central behavioral question; schema registry
drift-gated in CI (batch A complete, batches B–D in progress). This is the
instrument maturity the v0.7.4 readiness line requires of the iteration-2
program — the remaining work is completion in breadth (registry batches,
candidate-ID stability), never a change in instrument standard.

## 5. Series provenance

- rounds 1–7 measurement reports: `docs/analysis/2026-12-0*-iteration2-round*-measurement-report.md`
  (round-7 report sha256 `6f931147a26b83a9298ae35392079dc36e54a1c59391351a4cc03353ba1f95ce`)
- pre-registration commitments: issues #686 (round-5/6 era), #697 (round-6),
  #713 (round-7) — all honored in commitment ordering
- consumer verification: mumei-audit-consumer-pilot — rounds 4–7 all layers
  verified, evidence-permanence merged per round
- this document is analysis, never measurement: every number it cites is
  digest-pinned in the underlying round reports and evidence permanence trees
