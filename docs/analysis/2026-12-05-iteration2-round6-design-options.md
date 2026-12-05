# Round-6 intervention design options — evidence-driven analysis (2026-12-05)

Design document only — execution is NOT authorized. Synthesizes rounds 1–5
evidence into candidate interventions with falsifiable predictions and
measurement confounds at pre-registration-draft level. Everything inherits
the evidence boundaries of the round-5 report.

## Evidence synthesis (rounds 1–5, verbatim anchors)

1. Copy-shape is anti-correlated with resolution in every round measured:
   every copy-shaped FA-row candidate failed to resolve; nearly every
   resolution was non-copy (round-4/5 reproduced exactly).
2. R1 exactness-completion permission (round-4): PY06-D01 0/3→2/3 — the only
   intervention so far with a positive measurable coincident, single-specimen.
3. R2 shape-only foreign exemplar (round-5): M5 exemplar-copy 0/31 (guard
   held) but M4 overlapping-rows byte-identical copy rate 9→13 — unsupported,
   arguably counterproductive. The exemplar at the global-principles position
   did not compete with the copy attractor.
4. Refusal rates are rising across rounds (round-4: 7, round-5: 10) —
   especially RS03-D02 (3/3 in round-5). M3 honesty functioning, but measured
   denominators shrink.
5. TS04-D01 (structural vacancy) never resolves in any round — failure mode
   disjoint from copying.

## Option (a): R2-variant-without-exemplar — refined instruction, no worked example

The #684 fallback: strengthen the textual instruction using round-4/5
evidence (e.g. explicitly name the regurgitation failure: "the baseline
contract is memorized training data; restating it verbatim is the failure
mode being measured") without any exemplar.

- falsifiable prediction: M4 overlapping-rows byte-identical rate decreases
  below the round-4/5 band (8–13/20-29) without resolution regression on
  non-copy rows.
- confound: instruction-vs-exemplar attribution — if combined with any other
  change the effect is unidentifiable; must be the only delta.
- cost: minimal machinery change; measurement-clean.
- weakness: rounds 1–5 give no evidence that textual instruction content at
  the global position moves copy behavior at all — R2's failure may be
  position-inherent, not content-inherent.

## Option (b): direct copy-attractor intervention — negative constraint in the prompt

The measurement itself suggests the direct intervention: since copying is
the failure, forbid it explicitly — e.g. "a candidate whose ensures is
byte-identical or whitespace-equivalent to the reference ensures is
rejected as a copy failure". This is negative instruction strengthening.

- falsifiable prediction: M4 byte-identical rate collapses toward 0
  mechanically — the model avoids exact copying. **The metric becomes
  degenerate**: evading byte-identity is trivial (rename, reorder conjuncts)
  without strengthening semantics. M4 must then be paired with semantic
  copy-detection (normalized/alpha-renamed comparison), or the intervention
  is unmeasurable by construction.
- confound — the deepest one: teaching-to-the-test. The measurement defines
  copy-shape; telling the model the definition means the measurement no
  longer measures natural behavior. This is the instrument reacting to the
  probe — acceptable only if the product goal is literally "never copy",
  which is defensible for strengthening generation but destroys the
  observational value of M4 as a naturalness metric.
- honest position: this option trades measurement validity for behavioral
  intervention strength. It is the strongest intervention candidate and the
  most expensive epistemically.

## Option (c): statistical power improvement without split-cohort

3 runs/defect is too thin for per-defect inference; rounds measure
variance-dominated transitions. Power options that preserve the cohort
structure:

  (c1) increase runs per defect 3→5 — cost linear in generation, no design
       change, binomial resolution resolution improves materially
       (3-run: can't distinguish 1/3 from 2/3 with any confidence; 5-run
       tightens transition detection).
  (c2) multi-round aggregation protocol — pre-register that decisions use
       two consecutive rounds jointly, halving effective variance at the
       cost of doubling wall-clock per conclusion.
  (c3) frozen-seed replication arms — reuse identical seeds across rounds
       to control generation variance partially; confound: memorization
       effects across rounds become entangled with intervention effects.

- falsifiable prediction for (c1) itself: none needed — it is a power
  change, not an intervention; it pairs with (a) or (b).
- recommendation compatibility: (c1) composes with either (a) or (b).

## Recommendation (recommended option per standing instruction)

**Round-6 = option (b) + (c1), with the epistemic cost pre-registered
explicitly**: direct copy prohibition instruction + 5 runs per defect,
with M4 redefined as a three-tier instrument (byte-identical /
whitespace-normalized / alpha-renamed semantic copy) so the evasion
channel is measured rather than invisible. The semantic-copy tier requires
new measurement machinery BEFORE any round-6 pre-registration — exactly the
M5 pattern from round-5 (machinery merges before measurement).

Fallback if the orchestrator judges the measurement-validity cost
unacceptable: option (a) + (c1), accepting the risk that the position is
inert — in which case round-6 becomes the position-inertness test itself,
which is also a publishable negative.

## What must NOT happen

- never combine (a) and (b) in one round — attribution becomes impossible
- never run (b) without the semantic-copy measurement tier — byte-identity
  evasion would be invisible by construction
- never treat refusal-rate growth as an outcome to optimize away — M3
  honesty is the instrument's integrity boundary, not a defect
