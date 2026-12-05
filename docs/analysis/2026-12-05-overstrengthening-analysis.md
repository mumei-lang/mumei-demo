# Over-strengthening root-cause analysis — iteration-2 real measurement regression rows

Status: analysis only — no implementation. Evidence class: the candidate bytes quoted
below are real generation artifacts produced by role G under
`iteration2-generation-policy-v0-uniform-blind` (producer pin
`f390ef8edc34aa982ebf5492b61465005f4376f5`). Classifications referenced are the real
iteration-2 measurement outcomes as reported by the orchestrator. This document never
claims correctness, adequacy, approval, resolution, separation, detection, or semantic
equivalence evidence. Where a mechanism cannot be confirmed without re-running
measurement (forbidden for this analysis), it is labeled **hypothesis**, never fact.

## Method

For each regression row the candidate bytes of all runs of the same defect were compared
against each other and against the reference port text (`proofs/<lang>/<specimen>/<id>/{fixed,buggy}.mm`),
which are measurement inputs, never iteration-1 outcome artifacts. Per-run variance is
the primary signal: runs whose candidate was retained isolate what the regression run
added.

## Row-by-row findings

### GO03-D06 run3 (`rotateHandler`) — wrong-direction exact equality on output state

Reference ensures: `result.sessions == 0` (benchmark input). Fixed body produces
`Rotation { epoch: epoch + 1, sessions: 0 }`.

- run1/run2 (retained): `result.epoch == epoch + 1 && result.sessions == 0`, with a
  requires that keeps `epoch + 1` inside `i64` (`epoch < 9223372036854775807`).
- run3 (regression): `requires: true`, ensures `result.epoch == epoch && result.sessions == 0`.

Two independent defects in the run3 candidate:

1. **Inverted transition direction**: `result.epoch == epoch` asserts the epoch does not
   advance. The fixed implementation advances it. This is not over-strengthening in the
   weak sense of "true but too narrow" — it is a *wrong* exact equality, but it enters
   the candidate through the same mechanism as over-strengthening: the blind generator
   invents exact output equalities for fields the reference contract does not constrain,
   and exact equality is brittle because any wrong guess refutes the fixed port.
2. **Requires dropped to `true`**: the reference requires is `epoch >= 0 && sessions >= 0`.
   With `requires: true` the verification domain widens to negative epochs and `i64::MAX`
   overflow of `epoch + 1` — a domain the reference contract never covers. Even a
   correct-direction equality would then be refutable at the boundary.

Pattern: **invented exact equality on an unconstrained output field, combined with
requires weakening**. The requires weakening is load-bearing: runs 1/2 compensated for
the widened arithmetic domain by adding an explicit overflow guard; run3 neither kept
the reference requires nor added a guard.

### PY03-D03 run1 (`close_account`) — exact struct-literal equality

Reference ensures: `closed => !result.ok`. Fixed body is literally
`if closed { Close { ok: false, moved: 0 } } else { Close { ok: true, moved: balance } }`.

- run2/run3 (retained): field-wise relational constraints
  (`closed => !result.ok`, `!closed => result.moved == balance`, ...).
- run1 (regression): `closed => result == Close { ok: false, moved: 0 }` and the mirror
  image for `!closed` — **whole-struct literal equality** in both branches.

The fixed body textually matches the demanded values, yet the row classified regression
(buggy refuted + fixed refuted). Textual comparison alone cannot explain fixed refutation;
the remaining candidates are **hypotheses** (not re-verified, since measurement re-execution
was forbidden for this analysis):

- H1: whole-struct equality interacts with requires weakening (`requires: true` vs
  reference `balance >= 0`) — negative-`balance` inputs are in-domain, though the body
  still produces the same values there, so this alone does not explain refutation.
- H2: struct-literal equality in ensures position is fragile in substitution/verification
  (encoding of struct equality vs field-wise constraints), making the obligation
  unprovable-as-stated even when the body matches.
- H3: exact `moved` equality in the `closed` branch (`moved == 0`) constrains a field
  the reference contract never constrains; any fixed-side behavior nuance in that field
  refutes it. The fixed port text does not show such nuance, so H2/H1 are the stronger
  hypotheses.

What is confirmed by bytes alone: run1 is the only run using struct-literal equality,
and it is the only regression. The field-wise formulations of the same logical content
(runs 2/3) were retained. **Generator guidance should never emit whole-struct literal
equality in ensures position; field-wise relational constraints are the verified shape.**

### RS03-D02 run3 (`mean`) — constraining the out-of-contract region

Reference requires: `cells >= 0`. Reference ensures (benchmark): `(cells != 0) || (!result.ok)`.
Fixed body: `if cells == 0 { ok: false } else { ok: true, value: sum / cells }`.

- run2 (retained): `requires: true`, ensures constrain `cells == 0` and `cells > 0` only;
  the `cells < 0` region is left unconstrained.
- run3 (regression): same requires, but adds `(cells < 0) => (!result.ok)`.

The fixed implementation returns `ok: true` for negative `cells` — the negative region is
*outside the reference contract* (`cells >= 0`), so the implementation's behavior there is
unspecified by design. The run3 candidate invented a rejection constraint for exactly that
unspecified region. Both ports return `ok: true` there, hence both are refuted — a pure
over-strengthening with a precise mechanism: **the candidate specified behavior for inputs
the reference contract excludes, and the specification happened to contradict what both
implementations do**. Note the asymmetry this creates: out-of-contract invention is a coin
flip against the *fixed* port but is nearly guaranteed to also hit the buggy port, because
both bodies share the region's behavior in these fixtures. run1 (retained) instead added an
overflow guard to requires (`!(sum == i64::MIN && cells == -1)`) — strengthening the requires
is safe; inventing ensures over the excluded region is not.

### SOL01-D07 run3 (`_payFee`) — biconditional exactness plus dropped requires

Reference requires: `fee >= 0`. Fixed body: `ok` is true iff `fee == 0 || fee_paid` (in-contract).

- run1/run2 (retained): keeps `requires: fee >= 0`, relational implications.
- run3 (regression): `requires: true`, ensures
  `result.ok == (fee >= 0 && (fee == 0 || fee_paid))`.

For `fee < 0 && fee_paid`, the candidate's biconditional demands `ok == false`, but the fixed
body returns `ok: true` (the negative-fee region is outside the reference contract). Same
mechanism as RS03-D02 run3 — requires weakening opened the domain, and the (otherwise correct
in-contract) biconditional then constrained the newly included out-of-contract region.
The biconditional form `result.ok == (...)` is the over-specification amplifier: it forces
exactness in both directions across the entire widened domain.

### SOL03-D08 run2 (`getReward`) — fixed inconclusive, shape-dependent solver behavior

Outcome differs in kind: **fixed inconclusive**, not refuted. Candidate ensures include
`result.owed == (transfer_ok ? 0 : amount)` — a C-style ternary. The `.mm` surface syntax
uses `if cond { a } else { b }`; run3 (retained) expresses the same content as implications
(`!transfer_ok => result.owed == amount`). **Hypothesis** (not re-verified): the ternary
shape either parses into a form the verifier handles poorly or degrades solver performance
on the substituted obligation, producing inconclusive rather than a clean proof. What is
confirmed: the logical content of run2 and run3 is essentially equivalent, only the
surface shape differs, and the outcomes differ. Expression-shape sensitivity is itself a
generator-relevant finding: canonical shapes (implications, field-wise equalities, no
ternaries, no struct literals) should be enforced at generation time.

## Cross-row patterns

1. **Out-of-contract invention is the dominant mechanism** (RS03-D02 run3, SOL01-D07 run3,
   and the requires-weakening half of GO03-D06 run3): when the candidate weakens requires
   and then constrains the newly included region, it specifies what the reference contract
   deliberately leaves unspecified. Both ports typically share behavior there, so both are
   refuted — the row becomes pure regression with zero discriminative content.
2. **Exactness amplifiers**: whole-struct literal equality (PY03-D03 run1), biconditionals
   over output flags (SOL01-D07 run3), and exact equalities on unconstrained fields
   (GO03-D06 run3) are brittle shapes. Exact equality is correct only when the generator
   can know the exact behavior — which, blind, it cannot.
3. **Surface-shape sensitivity** (SOL03-D08 run2): logically equivalent formulations
   diverge in outcome. Canonical-form guidance is cheap and evidence-backed.
4. **Per-run variance is shape variance, not noise**: in every regression row the retained
   sibling runs differ in exactly the construct identified above. There is no evidence of
   solver nondeterminism; variance across runs is fully explained by candidate shape
   variance. Sampling multiple runs per defect therefore has real discriminative value —
   but the regression rows also show the failure modes are systematic (the policy's
   strengthening primitives invite them), not random.

## Spec-generation guidance proposals (analysis only, no implementation)

G1. **Never weaken requires below the reference requires.** If arithmetic safety demands
   a stronger requires (overflow guards), add conjuncts — never drop existing ones.
   A candidate whose requires is `true` where the reference requires is non-trivial
   should be rejected at generation time.
G2. **Never constrain inputs the reference requires excludes.** When requires are kept
   equal-or-stronger this follows structurally; G1 is the enforcement point.
G3. **Ban whole-struct literal equality and C-style ternaries in ensures position.**
   Emit field-wise relational constraints and `if/else` or implication shapes only.
G4. **Treat output-flag biconditionals (`result.ok == ...`) as exactness amplifiers**:
   emit them only as the conjunction of two one-way implications so a wrong guess in
   one direction degrades to a partial constraint rather than exactness, and never
   apply them across a widened domain.
G5. **Prefer inventing constraints on fields the reference ensures already mentions.**
   Exact equality on fields the reference never constrains (GO03-D06 run3's epoch
   equality) is the highest-risk shape observed.
G6. Where the generator cannot avoid inventing exactness, prefer inequality/range
   constraints (`>=`, `<=`) over equalities — ranges are wrong only at boundaries,
   equalities are wrong almost everywhere.

None of G1–G6 is implemented here. Each is a guidance proposal for the generation policy
document; whether to adopt them is a policy-decision lane, and any adoption must be
recorded as a new policy revision rather than a silent edit.
