# Division-based vacuity — structural solution design space

Date: 2026-12-05. Analysis only — no implementation, no machinery change, no
corpus change. Continuation of `2026-12-05-ts03-d09-vacuity-analysis.md`
(#615), scoped strictly to the **division-in-replay** failure mode. All
machinery probes quoted below were executed against the merged
`scripts/replay_requires_witness.py` evaluator in this checkout — they are
machinery behavior measurements, not measurement-lane evidence.

Nothing here is a claim of correctness, adequacy, approval, or semantic
equivalence.

## 1. The failure mechanism, precisely

The TS03-D09-class vacuity failure chain:

1. Generated candidates express overflow guards in division form:
   `percent == 0 || amount <= 9223372036854775807 / percent` (run1/run2
   verbatim; run3 the `amount`-divisor variant).
2. The solver (Z3) treats division as a **total** function — `x/0` is a
   defined-but-unspecified value — so the requires clause is well-formed
   everywhere, and the vacuity control's witness generation succeeds,
   including witnesses with `percent = 0` (satisfied via the first disjunct).
3. The independent replay evaluator implements **machine arithmetic**
   (truncating division, Rust-style modulo — deliberately, pinned by
   negative tests) over the bounded fragment. Division by zero in replay is
   `unknown` — fail closed by design.
4. The boolean connectives evaluate **eagerly** — confirmed in the evaluator
   body: both operands of `and`/`or` are evaluated before the connective.
   The logically-protective first disjunct `percent == 0` does not shield
   the division.
5. Result: a legitimately-inhabited requires region replays as `unknown`,
   and the vacuity control classifies inconclusive — measured outcome of
   TS03-D09 in both rounds.

Measured on the real evaluator in this checkout (three probes):

```
replay("percent == 0 || amount <= 9223372036854775807 / percent",
       witness {percent: 0, amount: 3})
  → {"consistent": null, "unknown": ["division by zero in replay"]}

replay("(percent == 0) => (amount <= 5)", same witness)
  → unsupported — "=>" is outside the bounded fragment entirely

replay("percent == 0 || amount * percent <= 9223372036854775807",
       same witness)
  → {"consistent": true}
```

Three facts established by these probes: the division-form guard faults on
exactly the witnesses the guard's first disjunct legitimately admits;
implication is not even inside the replay fragment; the multiplicative
re-expression replays total on the same witness.

## 2. The semantic structure underneath

The failure is not a contract defect and not a machinery bug — it is a
**semantic-gap artifact** between two honest evaluators:

- the solver reasons over mathematical integers with total division;
- the replay re-checker reasons over machine arithmetic with partial
  division, deliberately, because the verified artifact claims machine
  semantics.

The replay evaluator exists precisely because producer solver output is not
trusted — re-checking must not simply re-run the solver's semantics. Any
"fix" that makes replay mimic the solver exactly re-couples the re-checker
to the semantics it exists to be independent of. That constraint shapes the
whole design space below.

## 3. Design space

### DS-1 — Multiplicative re-expression (contract level, available today) — recommended direction

The division-form overflow guard `amount <= MAX / percent` has an exact
multiplicative form: `amount * percent <= MAX`. For positive integer
`percent` the two are exactly equivalent under truncating division
(`a <= floor(M/p) ⟺ a·p ≤ M` for `p > 0`). The multiplicative form is
**total in both semantics**: no division exists to fault in replay, and
multiplication of mathematical integers never overflows solver-side.

Equivalence boundary analysis (must ship with any adoption):

- equivalence requires `percent > 0`; at `percent == 0` the division form
  faults (machine) or is unspecified (solver) while the multiplicative form
  degenerates to `0 <= MAX` (vacuously true) — but the guard shape already
  handles zero in the sibling disjunct (`percent == 0 || …`), so the
  re-expressed guard `percent == 0 || amount * percent <= MAX` preserves
  the intended meaning exactly for non-negative domains;
- negative divisor values break the equivalence direction — admissible only
  where requires constrains the variable non-negative, which the overflow-
  guard use case always does (percent/amount/count domains are
  non-negative by requires);
- replay-side the multiplication is exact (unbounded evaluator integers);
  solver-side exact; machine-execution-side the contract is never executed —
  requires/ensures are solver formulas, only bodies execute, so no machine
  multiplication overflow concern attaches to the re-expression itself;
- cost: none — it is a re-expression of the same guard, available in the
  contract language today, inside the existing replay fragment (measured:
  probe 3 above replays true).

This is the only option that is simultaneously contract-level, semantics-
exact in both evaluators, zero-machinery-cost, and already fragment-
supported.

### DS-2 — Short-circuit replay connectives (machinery level) — viable but narrower than it looks

Evaluate `and`/`or` lazily so guard disjuncts shield trailing divisions.
Analysis:

- pro: aligns replay with the executable intuition; fixes the guard shape
  generation actually produces;
- con: does NOT fix division-in-requires in general — only division
  syntactically shielded by a true guard. A witness legitimately exercising
  the unguarded path (the region where the division is the point) still
  faults. For TS03-D09-style overflow guards it suffices; as a general
  resolution it is partial;
- con: machinery change in a pinned, structure-tested evaluator — belongs
  to the machinery-owner lane, requires re-pinning of the negative tests
  that pin current behavior, and must argue why lazy machine-order
  evaluation is the honest semantics for formulas that are never executed;
- verdict: legitimate machinery-lane candidate, but strictly dominated by
  DS-1 for the observed failure shape because DS-1 needs no machinery
  change and is exact rather than shielded.

### DS-3 — Witness filtering on arithmetic faults (machinery level) — rejected

Discard faulting witnesses and continue searching for non-faulting ones.
Rejected: a faulting witness is positive information that the contract's
machine-semantics evaluation is partial in a region the solver admits.
Discarding it silently converts a partiality signal into non-evidence and
biases the vacuity verdict toward non-emptiness — semantic laundering of
exactly the kind the evaluator's disjoint verdict vocabulary was designed
to prevent. If partiality-in-region is ever acceptable, that is a contract
quality judgment for a human lane, never a replay default.

### DS-4 — Total division in replay (machinery level) — rejected

Mimic solver division totality (define `x/0` as a fixed value). Rejected:
it re-couples the re-checker to solver semantics (section 2), and the
evaluator's machine-arithmetic divergence is deliberate and pinned — the
truncation/modulo matching negative tests exist precisely because machine
semantics is the honest target.

### DS-5 — Conditional expressions in requires (language level) — unavailable today, fragment-incompatible

If the contract language supported `if c then a else b` inside requires,
guards could be expressed with evaluation-order meaning. Measured: the
replay fragment does not even support `=>` (probe 2) — any conditional
surface is doubly unsupported (language + fragment), and requires-clause
conditionals are a mumei-language feature request, not a corpus or
machinery option. Recorded as an expressibility boundary only.

### DS-6 — Division-free corpus design (corpus level) — proven, but avoidance not resolution

PY05-D01 demonstrated division-free specimen design; PL-A/PL-B extend it.
This eliminates the failure mode by construction for new specimens but does
nothing for division-inherent domains (discount percentages, fee basis
points, share splitting — the payment vertical's core arithmetic). Complement
to DS-1, not a substitute: division-inherent specimens still need DS-1-shaped
guards.

### DS-7 — Implication-encoded guards — measured impossible today

`requires: valid => behavior` shapes fail closed in replay because `=>` is
outside the bounded fragment entirely (probe 2). Any design direction
depending on requires-level implication is blocked on fragment extension —
a machinery lane with the same ownership as DS-2. Recorded so no future
design accidentally depends on it.

## 4. Relationship to the policy deadlock — do not conflate

The division-vacuity failure analyzed here is **orthogonal** to the
TS03-D09 requires-shielding deadlock (#615). Even a perfectly
division-safe TS03-D09 candidate cannot resolve false acceptance, because
the detecting move (negative obligation in the out-of-range region) is
forbidden at policy level. Conversely, even perfect policy reform leaves
division-form guards faulting in replay. The two problems share a specimen
but not a mechanism; this document resolves design space for the replay
mechanism only, and nothing here weakens the D1–D4 findings.

## 5. Recommendations (design only, no implementation)

1. **Contract-design guidance should prefer multiplicative overflow guards**
   (DS-1): `x * y <= CAP` over `x <= CAP / y` wherever the divisor is
   requires-constrained positive, with the zero case carried by its own
   disjunct — exactly the shape the round-2 guidance already produces in
   division form. This is a generation-guidance/corpus-design note for the
   guidance owner, not a machinery change. Caveat documentation (positive
   divisor, non-negative domain) is mandatory wherever adopted.
2. **Machinery-owner lanes documented, not advocated**: DS-2 (short-circuit)
   is a legitimate evaluator-semantics question with strict scope limits;
   DS-5/DS-7 fragment/language extensions are larger design questions. All
   belong to the machinery owner; nothing here is a request.
3. **DS-3/DS-4 rejected with reasons recorded** — future proposals to
   "filter faulting witnesses" or "totalize replay division" should answer
   the semantic-laundering and independence arguments before reopening.
4. **Corpus design continues division-free where possible** (DS-6, proven)
   and adopts DS-1 where division is domain-inherent (payment percentages) —
   PL-A already conforms (constant denominator only); the PL-A plan's
   division-safety argument is consistent with this analysis.

## What this analysis does not establish

- No machinery or guidance was changed; DS-1's exactness is a mathematical
  argument plus three evaluator probes, not a measurement-lane result.
- The probes measure the merged evaluator as it exists today; they are not
  evidence about any future evaluator.
- Nothing here reopens or modifies the TS03-D09 policy-deadlock findings.
