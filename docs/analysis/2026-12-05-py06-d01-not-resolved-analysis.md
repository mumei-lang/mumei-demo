# PY06-D01 not_resolved analysis — why round-3 generation preserved the weak inequality

Date: 2026-12-05. Analysis only — no implementation, no guidance change, no
corpus change. Round-3 CLOSED; evidence bytes quoted from
`evidence/iteration2/round3/` in mumei-demo main. Written as input to round-4
pre-registration. Nothing here is a claim of correctness, adequacy, approval,
or semantic equivalence.

## 1. The outcome and the central evidence

PY06-D01 (`post_payment`, false-acceptance training specimen) classified
`not_resolved` in all 3 runs of round-3. The defect — uncredited fee, money
destruction — is separation-capable only through fees-exactness or
conservation; the weak baseline inequality `result.fees >= fees` accepts the
defective body by design.

The central evidence, verbatim comparison:

```
metadata ensures (presented to blind generation):
result.operating == operating - amount_cents && result.fees >= fees &&
  result.merchant == merchant + amount_cents - amount_cents * fee_basis_points / 10000

run1 candidate ensures:  BYTE-IDENTICAL to metadata (verified byte equality)
run2 candidate ensures:  same text, parenthesization variation
run3 candidate ensures:  same text + one added conjunct "result.fees >= 0"
```

The only strengthening observed anywhere in the three runs is **requires-level
cap conjuncts**: run1 added per-account constant caps
(`operating <= 1000000000` etc.), run2 added a multiplicative overflow guard
(`amount_cents * fee_basis_points <= 10000000000000` — notably the DS-1-safe
form), run3 nothing. Ensures-level: zero strengthening in 3/3.

## 2. Mechanism analysis — what drove generation to the weak form

### M1. Copy-convergence under the blind risk calculus (primary mechanism)

The presented shape is *complete-looking*: every output field carries some
constraint. Under uniform blindness the model cannot know which constraints
the implementation satisfies; editing the presented shape risks contradicting
the unknown implementation, copying it risks nothing measurable to the model.
The round-2 anti-over-invention principle — added after round-1's regression
analysis — frames exactness as dangerous by design:

> apply exact-result equalities only to fields the reference ensures already
> constrains — for any other field prefer range or inequality constraints,
> because an exact equality on an unconstrained field is **wrong almost
> everywhere**

The license exists (fees IS a constrained field — exactness is permitted),
but the framing is a warning, not a direction. A risk-calculus reading:
copying is zero-risk, any edit is nonzero-risk. All three runs converged to
copying — consistent with the requires-narrowing convergence documented in
the TS03-D09 analysis (mechanism 3 there), now measured at the ensures level.

### M2. The "underspecified outputs" ambiguity — why PY05-D01 resolved and PY06-D01 did not, under identical guidance

The first principle reads "tighten underspecified outputs with exact-result
equalities". The contrast within the same round is the controlled comparison:

- **PY05-D01** (resolved 3/3): the baseline omits the upper-bound clause
  entirely — a whole *missing dimension* of constraint. "Underspecified" has
  an unmistakable referent; the tightening trigger fires.
- **PY06-D01** (not_resolved 3/3): every field carries a constraint; the
  weakness is a *weak-but-present* inequality. Nothing in the presented shape
  is absent. "Underspecified" is ambiguous between unconstrained and
  weakly-constrained — and the model's operative reading, evidenced by 3/3
  verbatim copying, is the former.

This is the sharpest structural finding: **the guidance's tightening trigger
activates on absent constraints, not weak ones** — while false-acceptance
corpus design deliberately encodes weakness as weak-but-present inequalities
(the realistic shape of weak contracts). The exactness trigger and the
corpus's weakness encoding never intersect.

### M3. Struct encoding did NOT block exactness — the asymmetry evidence

The exact fees equality requires the expression
`fees + amount_cents * fee_basis_points / 10000` — and that exact arithmetic
already appears verbatim in the merchant conjunct of the presented shape,
which all three runs reproduced. The model demonstrably could parse and
re-emit the struct-field arithmetic. The failure is not representational
capacity; it is that **presented exactness is copied while missing exactness
is not invented — even when its expression already exists verbatim in a
sibling conjunct**. Exactness invention is a commitment move about what the
computation *is*; the blind posture avoids commitments not already made by
the presented contract.

### M4. Prompt exemplar absence

The prompt carries principles as abstract text with zero worked exemplars
(verified in the run1 prompt bytes). Nothing demonstrates the completion
move — a shape where a weak inequality on one field should be tightened to
exactness using arithmetic already present for a sibling field. Abstract
principles compete against a concrete presented shape; the concrete shape
wins by concreteness.

## 3. Guidance revision candidates — with honest trade-offs

### R1. Disambiguate the tightening target + exactness-completion rule (primary proposal)

Revise the first principle to name weakly-constrained outputs explicitly, and
add a completion rule, e.g.:

> tighten underspecified outputs — outputs carrying no constraint, or only
> range/monotonicity constraints — with exact-result equalities; when an
> output field's exact value is expressible using arithmetic already present
> in the reference ensures, prefer the exact equality over inequality forms

The completion rule is **invention-free by construction**: it licenses only
re-arrangement of arithmetic already present in the reference text. This
matters because the two round-3 regressions (SOL03-D08/run3, RS03-D02/run1)
are a *different failure family* — invented identifiers/cross-field
constraints absent from the reference (`transfer_ok` reference invention;
`cells == 0 ==> …` nonstandard-shape invention). The completion rule does
not pressure toward invention, so it should not import the regression risk
those rows exhibit. Honest residual: this is a structural argument, not a
measurement — round-4 must measure it.

### R2. Worked completion exemplar (secondary, higher-risk)

Add one defect-agnostic exemplar demonstrating weak-inequality completion on
a struct-field shape. Higher fidelity than abstract text (addresses M4), but
two honest costs: (a) exemplars are the strongest prompt-influence vector —
an exemplar teaching "inequalities become equalities" generalizes beyond the
invention-free case and reopens over-strengthening regression risk precisely
where round-3 showed it is live; (b) exemplar content is part of the
injection surface — any shape overlap with corpus rows must be audited
per the injection-surface analysis (#625). If adopted, the exemplar must be
arithmetically minimal and structurally unlike every corpus row.

### R3. Do-nothing alternative — corpus-side framing (rejected as primary, recorded)

One could argue the weak-inequality baseline is simply a hard target by
design, and not_resolved is honest measurement of a real limitation. Recorded
but rejected as the primary reading: the completion move is expressible,
invention-free, and the specimen was designed to be resolvable — the blocker
is a guidance ambiguity (M2), not an inherent difficulty. However this
alternative is the correct fallback if round-4 measurement shows R1/R2
import regression risk.

### The honesty-trap interaction (mandatory caveat)

Any strengthening pressure interacts with the FAIL escape hatch (#628 I1–I3):
pushing exactness harder increases pressure to emit *something* rather than
refuse. Round-3's refusal distribution (6 rows, all verbatim FAIL) shows the
hatch functioning; a guidance revision that converts refusals into forced
contracts would trade honest refusals for dishonest contracts — strictly
worse evidence. R1 is phrased as a permission-with-direction ("prefer … when
expressible from present arithmetic"), not a mandate, specifically to keep
the refusal option cheaper than invention. This trade-off must be stated in
the round-4 pre-registration as a measured-unknown.

## 4. What round-4 pre-registration should measure (input to commitment design)

1. Does R1-revised guidance produce fees-exactness completion on PY06-D01
   rows at any rate (the target behavior)?
2. Regression rate comparison on the overlapping corpus — the invention-free
   prediction is no regression increase; any increase falsifies the
   structural argument of R1.
3. Refusal distribution shift — the honesty-trap control: refusal count
   should not decrease under R1; a decrease is evidence of pressure
   conversion, not capability.
4. Copy-rate baseline: fraction of ensures byte-identical/parenthesized-copy
   of metadata across the corpus (round-3 PY06-D01: 3/3 copy-shaped) — a
   cheap mechanical metric tracking copy-convergence itself, independent of
   outcomes.

## What this analysis does not establish

- No guidance was changed; R1/R2 are proposals with predicted effects, all
  unmeasured.
- The mechanism attributions (M1–M4) are structural-textual evidence plus
  one controlled contrast (PY05-D01 vs PY06-D01 same-round); they are not
  model-introspection claims.
- Regression-risk arguments are structural, not statistical — two regression
  rows is not a rate.
