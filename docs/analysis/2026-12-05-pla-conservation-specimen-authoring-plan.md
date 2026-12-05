# PL-A conservation-violation specimen — authoring plan (design only)

Date: 2026-12-05. Design only — no specimen authoring, no port authoring, no
benchmark modification, no measurement. This document carries the PL-A
proposal of `docs/analysis/2026-12-05-payment-ledger-vertical-depth.md` from
design level to an authoring plan following the PY05-D01 rulebook
(`docs/analysis/2026-12-05-false-acceptance-corpus-extension.md`). Authoring
itself is blocked on the producer-pipeline admission decision, exactly as
PY05-D01 was.

Nothing here is a claim of correctness, adequacy, approval, or semantic
equivalence. Every separability/vacuity statement below is a *design
prediction* that must be re-measured with the pinned binary before any
admission proposal.

## 1. What is being designed

A planted-defect specimen exercising **conservation violation** — the
double-entry bookkeeping invariant — in the payment/ledger vertical. The
iteration-2 corpus currently contains no state-invariant defect class at all;
the vertical's conservation atoms exist only as correct reference contracts,
never as defect-separation targets.

Target measurement use: `correct_behavior_retention` on a state-invariant
class (primary), with a false-acceptance baseline available by construction
(weak baseline omits the conservation clause — same dual-purpose structure
as PY05-D01, but the false-acceptance cohort assignment is a producer
measurement-design decision, not part of this plan).

## 2. Specimen material layout (mirroring py-05-intutils)

Proposed new specimen `py-06-payment-posting` (python — the vertical's host
language; cross-language ports are a later extension decision):

```
specimens/python/py-06-payment-posting/
  README.md           — boundary disclosures (see section 6)
  DEFECTS.json        — planted defect ground truth, scoreboard-exempt
                        (corpus-design specimen, same exemption class as py-05)
  posting.py          — stdlib-only host source with the planted defect
  repro.sh / run.sh   — mirroring py-05 conventions
proofs/python/py-06-payment-posting/PL01-D01/
  buggy.mm            — weak baseline contract + defective body
  fixed.mm            — weak baseline contract + correct body
  replay.json         — defect witness (see section 5)
```

The defect ID `PL01-D01` is a proposal; the producer pipeline owns actual
ID allocation at admission.

## 3. Host source and defect (design)

```python
def post_payment(operating: int, merchant: int, fees: int,
                 amount_cents: int, fee_basis_points: int) -> dict:
    """Post a merchant payment and its fee, returning updated balances."""
    fee = amount_cents * fee_basis_points // 10_000
    operating_after = operating - amount_cents
    merchant_after = merchant + amount_cents - fee
    fees_after = fees            # PLANTED DEFECT: fee never credited
    return {"operating": operating_after,
            "merchant": merchant_after,
            "fees": fees_after}
```

The fixed body sets `fees_after = fees + fee`. This is the canonical
money-destruction defect: the fee is deducted from the merchant but never
credited anywhere — total balance decreases by `fee` on every posting. It is
the simplest possible conservation violation and requires no domain
explanation to review, matching the PY05-D01 legibility standard.

## 4. Port encoding design

### 4.1 Corpus-row atom (the generation target)

Struct-result encoding, with corpus precedent (GO01-D02's
`struct Stock { ok, stock, reserved }`):

```
atom post_payment(operating: i64, merchant: i64, fees: i64,
                  amount_cents: i64, fee_basis_points: i64) -> Posting
  struct Posting { operating: i64, merchant: i64, fees: i64 }
```

### 4.2 Reference contract (fixed port ensures — the separation target)

```
requires: operating >= 0 && merchant >= 0 && fees >= 0 &&
  amount_cents >= 0 && amount_cents <= operating &&
  fee_basis_points >= 0 && fee_basis_points <= 10000 &&
  operating + merchant + fees <= 1000000000;
ensures:
  // conservation — the defect-revealing clause
  result.operating + result.merchant + result.fees ==
    operating + merchant + fees &&
  // per-account direction monotonicity
  result.operating == operating - amount_cents &&
  result.fees >= fees &&
  // fee correctness against the composed arithmetic
  result.merchant == merchant + amount_cents - amount_cents * fee_basis_points / 10000;
```

Design notes:

- **The defect-revealing clause is the conservation equality alone.** The
  monotonicity and fee-correctness conjuncts are present so the contract is
  a faithful vertical member, but the separation experiment (section 5) must
  demonstrate that the conservation conjunct individually refutes the buggy
  body — mirroring how PY05-D01 identified `(x > hi) => result == hi` as its
  separating clause.
- **Division appears only with the constant denominator 10000.** This is the
  key vacuity-design refinement: the TS03-D09 vacuity failure was division
  by a *witness-controllable variable* that replay could drive to zero. A
  nonzero constant denominator cannot be driven to zero by any witness, so
  the requires-region replay is division-safe by construction. The
  multiplication `amount_cents * fee_basis_points` is overflow-capped by
  `amount_cents <= operating <= 1000000000` combined with
  `fee_basis_points <= 10000`: worst case 10⁹ × 10⁴ = 10¹³ < 2⁶³. The cap is
  an honesty requirement (i64 faithfulness), not optional.
- The baseline contract for the false-acceptance shape omits the
  conservation conjunct: buggy and fixed both verify — the same
  dual-purpose structure as PY05-D01, to be confirmed by measurement.

### 4.3 Decomposition consistency with the migration vertical

The migration vertical encodes conservation as standalone residual atoms
(`transfer_conservation_residual`). That decomposition remains the
*migration-facing* encoding; the corpus row is the composed function because
generation rows are single-atom targets. Both encodings express the same
invariant; the plan does not require changing the vertical. If admission
later wants the residual encoding as a second row, that is a separate
specimen design — do not conflate them in one row.

## 5. Witness and vacuity design

- **Witness class**: `mumei counterexample on buggy.mm` against the
  conservation conjunct — machine-derived, never hand-picked (the PY05-D01
  provenance class `mumei_counterexample_on_buggy`). Predicted witness shape:
  any small-integer input with nonzero fee, e.g.
  `{operating: 10000, merchant: 0, fees: 0, amount_cents: 1000, fee_basis_points: 250}`
  — fee 25 destroyed. Must be re-derived by the pinned binary at authoring
  time; the values here are predictions, not evidence.
- **Vacuity resistance**: the requires region is inhabited by trivially
  available small integers (including the all-zero-but-one corners); no
  division by witness-controllable variables anywhere in requires or
  ensures; the ensats_unsat control harness should raise a complete witness
  — must be measured, mirroring the PY05-D01 measurement protocol.
- **Non-vacuity of separation**: the buggy body satisfies every non-
  conservation conjunct (direction monotonicity holds under the defect —
  this is intentional: the specimen isolates exactly one failure class, so
  attribution of the refutation to the conservation clause is unambiguous).

## 6. Boundary disclosures required in specimen README

1. Conservation here is arithmetic conservation over integer balances in a
   pure-function encoding — not a claim about real ledger semantics,
   concurrency, or durability.
2. The explicit-state encoding models one posting atomically; multi-posting
   ordering/replay is PL-B's class, deliberately out of scope.
3. The defect is planted corpus material — never fix it (same standing rule
   as all specimens).
4. Reference ports are written with knowledge of the defect; nothing about
   live defect detection is established by this specimen existing.

## 7. Authoring protocol (what the author must do, in order)

1. Author specimen + ports exactly per sections 2–4.
2. Measure with the pinned binary (in-session build pin of the measuring
   round — executor identity per `docs/ITERATION2_EXECUTOR_IDENTITY.md`):
   - buggy.mm verifies under the weak baseline (false-acceptance baseline confirmed);
   - fixed.mm verifies under the weak baseline;
   - conservation-strengthened contract proves on fixed, refutes on buggy
     (`fails_on_some_inputs`);
   - vacuity control raises a complete witness on the strengthened contract.
3. Record the counterexample into `replay.json` verbatim from binary output.
4. Author `DEFECTS.json` with the CWE class (CWE-772-ish / resource
   accounting — exact CWE selection at authoring time; do not copy this
   parenthetical into evidence).
5. Surface-phrasing variation plan for run1/2/3 rows: same contract,
   parenthesization/spacing variations of the ensures text, single shared
   `reference_fixed_mm_sha256` — mirroring the established corpus pattern.
6. **Admission is the producer pipeline path only**: mumei-agent emits
   updated benchmark bytes, re-vendoring updates PINNED_SOURCE — never a
   direct edit of digest-pinned benchmark bytes. Staging precedent:
   `proofs/iteration2-corpus-extension/` with `staged_design_only` status.
7. `EXPECTED_PORT_PAIRS` bump with documenting comment, mirroring #611.

## 8. What this plan does not establish

- Nothing is authored, measured, or admitted.
- All separability/vacuity/witness statements are predictions pending
  pinned-binary measurement.
- Cohort placement (training/confirmatory/held_out/auxiliary) and any
  false-acceptance-cohort use are measurement-design decisions for a future
  pre-registration, not part of this plan.
- Whether generation models can even produce struct-result conservation
  contracts is unknown — round-2 refusals clustered on struct-bearing rows;
  if PL-A rows refuse at high rates that is itself measurement evidence, not
  a specimen defect, and the refusal-aware accounting already handles it.
