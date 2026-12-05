# TS03-D09 multiplicative re-expression specimen revision — authoring plan (design only)

Date: 2026-12-05. Design only — no specimen revision, no port authoring, no
benchmark modification, no measurement. Applies DS-1 of
`docs/analysis/2026-12-05-division-vacuity-design-space.md` (#653) to the
corpus's one remaining vacuity-blocked specimen. Continuation of
`2026-12-05-ts03-d09-vacuity-analysis.md` (#615) — this plan does not reopen
the policy-deadlock findings; it designs the corpus-lane revision those
findings concluded belongs to the contract-design/human decision lane.

Nothing here is a claim of correctness, adequacy, approval, or semantic
equivalence. All separation/vacuity statements are predictions pending
pinned-binary measurement.

## 1. Why TS03-D09 is the last vacuity-blocked case

Round-2 established (`2026-12-05-iteration2-round2-measurement-report.md`):
PY05-D01 — the division-free false-acceptance specimen — resolved 3/3, while
TS03-D09 never once reached the resolution path in either round (vacuity
control inconclusive; in round-2 the candidates did not even separate). The
design hypothesis confirmed there was that vacuity, not candidate quality,
was the first blocker. This plan designs the revision that removes the
vacuity blocker — and, because the two layers are entangled in this
specimen, the separation blocker with it.

## 2. The two entangled pathologies, precisely separated

**Pathology A — division-form arithmetic (the vacuity layer).** The replay
fault mechanism measured in #653: generated candidates invent division-form
overflow guards (`amount <= MAX / percent`) because the guidance mandates
"boundary exclusions for overflow-adjacent arithmetic" and the presented
contract gives no multiplicative shape to copy. The fault is in **requires
replay only** — the replay evaluator replays witnesses against the requires
expression exclusively; the ensures division by the constant 100 is
replay-irrelevant (constant denominators cannot fault). This corrects a
possible misreading of the earlier analysis: the specimen's own `…/100`
arithmetic never was the vacuity problem; the *invited guard invention* was.

**Pathology B — requires-shielding (the separation layer).** The benchmark
metadata requires embeds `percent >= 0 && percent <= 100`, placing the
defect-observable region outside the contract domain as presented to
generation (#615, mechanism 1). Even a perfectly division-safe candidate
carrying those requires cannot separate the ports.

A revision fixing only A leaves rows non-separating; fixing only B leaves
vacuity inconclusive. The revision must fix both — and can, because both
are properties of the specimen's presented contract shape, which is corpus
design material.

## 3. Revision design

### 3.1 Reference contract (fixed port), division-free re-expression

```
requires: amount >= 0 && amount <= 1000000000;
ensures:
  // validation as a rejection obligation — never a domain exclusion
  (!(percent >= 0 && percent <= 100)) => !result.ok &&
  // in-domain acceptance
  (percent >= 0 && percent <= 100 && amount * percent <= 100000000000) => result.ok &&
  // exactness, quotient-characterization form — division-free
  (result.ok) => (
    (amount - result.value) * 100 <= amount * percent &&
    amount * percent < (amount - result.value + 1) * 100 &&
    result.value >= 0 && result.value <= amount
  );
```

Design notes:

- **The exactness conjuncts are the quotient-characterization inequalities**:
  for non-negative `amount·percent` and truncating division,
  `q == amount·percent div 100` holds exactly when
  `q·100 <= amount·percent < (q+1)·100`, with `q = amount - result.value`.
  This is the corpus-proven pattern — `split_cents` in the payment vertical
  has used exactly this division-free characterization since before
  round-1 (`result * recipient_count <= amount_cents && amount_cents -
  result * recipient_count < recipient_count`). No new contract-language
  surface is required.
- **Why the constant cap replaces the overflow guard entirely**:
  `amount <= 10⁹` and in-domain `percent <= 100` bound
  `amount·percent <= 10¹¹ < 2⁶³` — machine-overflow-faithful with no
  division-form guard anywhere. The guard the model used to invent is
  already present in constant form, so there is nothing to invent. This is
  the structural removal of the guard-invention invitation: generation
  copies presented shapes, so the presented shape must already be the safe
  one.
- **Acceptance conjunct carries its own product bound**
  (`amount·percent <= 10¹¹`) so acceptance is only obligated where the
  exactness arithmetic is machine-faithful — honest i64 boundary, no hidden
  unbounded-arithmetic pretense.
- **Validation moved to ensures** as a rejection obligation, per D4 of the
  vacuity analysis. The defect-observable region (out-of-range percent) is
  in-domain and contractually constrained — the detecting shape is
  reachable by copying, no longer forbidden by construction.
- **requires contains no witness-controllable division and no implication**
  — both are replay-fragment facts measured in #653 (division faults;
  `=>` unsupported). The requires expression is a conjunction of constant
  bounds: replay-total by construction. Ensures implications never touch
  the replay path at all (replay evaluates requires only).
- Equivalence boundary documentation (mandatory per DS-1): the
  characterization is exact only for non-negative products — enforced by
  `amount >= 0` and in-domain percent; negative percent lands in the
  rejection region where no arithmetic is constrained. Truncation vs floor
  coincide for non-negative operands.

### 3.2 Defect separation prediction

- Buggy body (computes unconditionally, never rejects): satisfies in-domain
  exactness but **violates the rejection obligation** for out-of-range
  percent — refuted. The rejection clause is the defect-revealing clause.
- Fixed body: satisfies all conjuncts — proven.
- Vacuity: requires `amount >= 0 && amount <= 10⁹` is trivially inhabited
  (`amount = 0` suffices), division-free, implication-free — witness replay
  cannot fault. The vacuity control passes by construction.
- Baseline weak-contract shape for the false-acceptance measurement path:
  omit the rejection obligation — both ports verify (the buggy body does
  compute in-domain exactness correctly). Same dual-purpose structure as
  PY05-D01/PL-A/PL-B.

### 3.3 What the revision does NOT solve — honesty requirements

1. **Generation reachability is not generation probability.** The revision
   makes separation reachable — the presented shape no longer forbids it.
   Whether blind generation produces rejection-obligation candidates at any
   rate is an empirical question measurable only in a future round. Round-2
   evidence is silent on this (the shape was never presented).
2. **The policy tension is unchanged.** "Never weaken any existing conjunct"
   still governs generation relative to presented metadata — but the
   revision acts on what the metadata *is*, upstream of generation. That is
   exactly the contract-design/human decision lane D1/D3 assigned this to.
   No guidance change is required or proposed here.
3. **History is immutable.** Round-1/round-2 TS03-D09 outcomes
   (vacuity-guarded, not_established) are vendored measurement facts. The
   revision must never rewrite them: it is a specimen *revision* producing
   new rows (versioned defect id — e.g. TS03-D09v2 or a new defect id under
   the same specimen, producer owns allocation), never an edit of existing
   benchmark bytes. Admission follows the established producer-pipeline →
   re-vendor path only.

## 4. Authoring protocol (when admission is approved)

1. Revise the reference port pair per section 3.1; keep the specimen host
   source and defect byte-identical (the planted defect is correct as-is —
   the defect never was the problem).
2. Measure with the pinned binary: buggy+fixed verify under the weak
   baseline; revised contract proves on fixed, refutes on buggy
   (rejection clause is the separating conjunct — verify attribution
   individually, mirroring the PY05-D01 protocol); vacuity control raises
   a complete witness with zero replay faults.
3. Witness: `mumei counterexample on buggy` against the rejection conjunct —
   predicted shape `{amount: 1000, percent: 150}` (discount over 100% — the
   DEFECTS.json trigger itself). Machine-derived, values are predictions.
4. Benchmark metadata rows: requires text per 3.1, ensures text per 3.1,
   three surface-phrasing variations sharing one
   `reference_fixed_mm_sha256` — following the established run-row pattern.
5. Admission: producer pipeline → re-vendor only, `staged_design_only`
   staging precedent, `EXPECTED_PORT_PAIRS` integrity comment update.

## 5. Coverage consequence if admitted and measured

If the revision separates and the vacuity control passes, the corpus's
false-acceptance coverage stops being vacuity-blocked anywhere: PY05-D01
(resolved 3/3 in round-2) plus revised TS03-D09 would give two independent
FA-resolution-capable specimens spanning both design families —
division-free-by-construction (PY05-D01) and division-inherent-but-
re-expressed (TS03-D09rev). That coverage claim is a future measurement
result, never a consequence of this document existing. Round-4+ admission
is a pre-registration decision for the producer.

## What this plan does not establish

- Nothing is revised, authored, measured, or admitted.
- All separation/vacuity statements are design predictions.
- Whether generation produces rejection-obligation shapes when presented
  with them is unknown until measured.
