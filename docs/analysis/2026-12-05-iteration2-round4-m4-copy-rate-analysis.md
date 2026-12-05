# Round-4 M4 copy-rate analysis — machine-computed (2026-12-05)

M4 (copy-shaped strengthening quantification) for the round-4 outcomes, as
pre-registered in mumei-demo#671. Comparison against the round-3 baseline
(11/26 = 42.3% byte-identical). Scope: measurement-structure evidence only —
never correctness, adequacy, or generation-quality evidence.

## Methodology (verbatim, reproducibility-critical)

A candidate is **byte-identical copy-shaped** when its `ensures` clause is
byte-equal to the vendored benchmark baseline case `ensures` for the same
(defect, run); **normalized-copy** when equal after whitespace collapsing;
**other** otherwise. This definition reproduces the round-3 baseline tier
assignments exactly (verified: ensures-only comparison against benchmark
baseline bytes reproduces all 11 byte-identical and all 15 other rows of the
round-3 baseline; the requires clause is not part of the copy criterion —
round-3 byte-identical rows include candidates whose requires was
strengthened while the ensures payload was copied verbatim).

Machine-computed artifact: `m4-round4.json` (schema
`round4-copy-rate-baseline/v0`).

## Headline numbers

| tier | round-3 (26 rows) | round-4 (34 rows) |
|---|---|---|
| byte-identical copy | 11 (42.3%) | 11 (32.4%) |
| normalized copy | 0 | 0 |
| other | 15 | 23 |

## Honest confound — corpus composition

The aggregate decrease is **not** evidence of a guidance effect: round-4
added 9 new rows (PY07/PY08/TS04), all of which landed in `other`, diluting
the rate. On the 20 rows measured in **both** rounds the byte-identical count
is 7 (round-3) → 8 (round-4) — no decrease. The honest comparison is per-row
transition, not aggregate rate.

## Per-row transitions (rows measured in both rounds)

| transition | rows | reading |
|---|---|---|
| copy → copy (stable) | 5 — GO03-D06/1,2; PY03-D03/2; SOL01-D07/2; TS03-D09/2 | copy-shaped generation is a persistent regime for these specimens |
| copy → other | 2 — **PY06-D01/run1, run2** | the two newly-resolved rows |
| other → copy | 3 — PY03-D03/1; **PY06-D01/run3**; SOL01-D07/3 | including the one unresolved PY06 row |
| other → other (stable) | 10 | — |

## The PY06-D01 mechanism (task-2 input, verbatim)

The resolution pattern is exactly anti-correlated with copy-shape:

- run1/run2: **not copy-shaped** — ensures carries the conservation equality
  strengthening (`result.fees == fees + amount_cents * fee_basis_points /
  10000` shape) — **resolved** (buggy refuted / fixed proven)
- run3: **byte-identical copy** of the baseline ensures (no conservation
  equality) — **not_resolved** (proven/proven, the false acceptance persists)

This is the single clearest mechanistic observation of round-4: the R1
exactness-completion edit did not make copying succeed — copying still
fails exactly as before. What changed is that two of three generation runs
produced non-copy strengthening at all. The inhibiting factor for the
remaining 1/3 is therefore not a verification-pipeline obstacle but
generation-side variance: whether the model produces the conservation
equality or regurgitates the memorized baseline. The specimen is solvable
by the model (2/3 proof of capability); the residual failure is the
copy-regime attractor, not a capability ceiling.

## What this does and does not establish

- The R1 edit coincides with non-copy strengthening appearing on a specimen
  where round-3 produced only copies (0/3 → 2/3). Single-specimen,
  single-round: consistent with the permission working as designed, never
  evidence of adequacy or generality.
- Copy-shape remains a strong negative predictor of resolution: every
  copy-shaped FA-row candidate in round-4 failed to resolve (PY06-D01/run3,
  TS03-D09/run2), and every resolved row was non-copy. This validates M4 as
  a measurement instrument — the metric discriminates the mechanism it was
  designed to measure.
- Round-5 design input (R2 exemplar question): the residual failure mode is
  regurgitation, not reasoning depth. An exemplar intervention targets
  exactly this regime — but the same evidence warns that exemplars can
  themselves become copy targets, which is the pre-registered blind-spot of
  the R2 design and must be addressed in the round-5 pre-registration draft.
