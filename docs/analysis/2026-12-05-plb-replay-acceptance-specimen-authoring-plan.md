# PL-B replay-acceptance specimen — authoring plan (design only)

Date: 2026-12-05. Design only — no specimen authoring, no port authoring, no
benchmark modification, no measurement. This document carries the PL-B
proposal of `docs/analysis/2026-12-05-payment-ledger-vertical-depth.md` (#638)
to authoring-plan level in the same format as the PL-A plan
(`docs/analysis/2026-12-05-pla-conservation-specimen-authoring-plan.md`,
#643). Authoring is blocked on the producer-pipeline admission decision.

Nothing here is a claim of correctness, adequacy, approval, or semantic
equivalence. Every separability/vacuity statement is a design prediction
pending pinned-binary measurement.

## 1. What is being designed

A planted-defect specimen exercising **replay acceptance** — the bounded,
sequence-number encodable core of payment idempotency. A posting carrying a
sequence number at or below the last-applied sequence is a replay; applying
it double-debits or double-credits the ledger. Real payment systems defend
this with idempotency keys backed by monotone sequence state.

**Boundary that shapes everything below**: full idempotency-key semantics
requires an unbounded processed-set, which is unrepresentable in the mumei
contract language (no unbounded maps/sets — the same correct tool boundary
documented for `Mapping[str, int]` in MIGRATION_REVIEW.md). What this
specimen models is the arithmetic core real systems actually implement:
monotone sequence counters. The specimen README must disclose this as a
deliberate modeling decision, never as full idempotency.

## 2. Specimen material layout (mirroring py-05/py-06 conventions)

```
specimens/python/py-07-seq-posting/         (proposed — ID allocation is the producer's)
  README.md           — boundary disclosures (section 6)
  DEFECTS.json        — planted defect ground truth, scoreboard-exempt
  posting_seq.py      — stdlib-only host source with the planted defect
  repro.sh / run.sh
proofs/python/py-07-seq-posting/PL02-D01/
  buggy.mm            — weak baseline contract + defective body
  fixed.mm            — weak baseline contract + correct body
  replay.json         — defect witness (section 5)
```

## 3. Host source and defect (design)

```python
def apply_posting(last_seq: int, posting_seq: int, balance: int, amount: int) -> dict:
    """Apply a sequenced posting; replays (posting_seq <= last_seq) must be rejected."""
    new_balance = balance + amount           # PLANTED DEFECT: applied unconditionally
    return {"accepted": True, "seq": posting_seq, "balance": new_balance}
```

The fixed body:

```python
    if posting_seq <= last_seq:
        return {"accepted": False, "seq": last_seq, "balance": balance}
    return {"accepted": True, "seq": posting_seq, "balance": balance + amount}
```

The defect is the unconditional application: a replayed posting mutates the
balance exactly as a fresh one — the double-payment arithmetic core. It is
legible without domain explanation, matching the PY05-D01 legibility standard.

## 4. Port encoding design

### 4.1 Corpus-row atom

Struct-result encoding (corpus precedent GO01-D02):

```
atom apply_posting(last_seq: i64, posting_seq: i64, balance: i64, amount: i64) -> PostingResult
  struct PostingResult { accepted: bool, seq: i64, balance: i64 }
```

### 4.2 Reference contract (fixed port ensures — the separation target)

```
requires: last_seq >= 0 && posting_seq >= 0 && balance >= 0 &&
  amount >= 0 && balance + amount <= 1000000000 && last_seq <= 1000000000 &&
  posting_seq <= 1000000000;
ensures:
  // replay rejection — the defect-revealing clause
  (posting_seq <= last_seq) =>
    (!result.accepted && result.balance == balance && result.seq == last_seq) &&
  // fresh application
  (posting_seq > last_seq) =>
    (result.accepted && result.seq == posting_seq && result.balance == balance + amount);
```

Design notes:

- **The defect-revealing clause is the replay-rejection implication alone.**
  The buggy body satisfies the fresh-application conjunct whenever
  `posting_seq > last_seq` — but violates the rejection clause on every
  replay input. Separation attribution is unambiguous by construction: like
  PL-A, the specimen isolates exactly one failure class.
- **Fully division-free** — no division or modulo anywhere in requires,
  ensures, or either body. This is the strongest vacuity-resistance posture
  available (stronger than PL-A's constant-denominator design): witness
  replay cannot fault on arithmetic at all.
- **Implication-guarded exactness**: the exact-result equalities live inside
  implication consequents, so they constrain only the region where the
  behavior is defined — the exact shape the over-strengthening analysis
  (#612) recommends (implication preference over unconditional exact
  equalities), making this specimen a positive exemplar of the round-2
  guidance as well as a defect target.
- **Overflow caps are honesty requirements**: `balance + amount <= 10⁹`
  keeps every sum within i64 with wide margin; the caps must ship with the
  contract or it pretends unbounded arithmetic.
- The baseline contract for the false-acceptance shape omits the rejection
  implication: buggy and fixed both verify (the buggy body *does* apply
  fresh postings correctly). Same dual-purpose structure as PY05-D01/PL-A;
  cohort use is a producer measurement-design decision.

### 4.3 Boolean result field note

`accepted: bool` in a struct field has corpus precedent (`ok: bool` in
GO01-D02's `struct Stock`). The ensures use `!result.accepted` boolean
negation, also precedented (`!result.ok` in TS03-D09's benchmark metadata
ensures). No new contract-language surface is required by this design.

## 5. Witness and vacuity design

- **Witness class**: `mumei counterexample on buggy.mm` against the
  replay-rejection conjunct — machine-derived, never hand-picked
  (`mumei_counterexample_on_buggy` provenance class). Predicted witness
  shape: any replay input with nonzero amount, e.g.
  `{last_seq: 5, posting_seq: 5, balance: 1000, amount: 100}` — buggy
  returns `balance: 1100, accepted: true` where rejection with unchanged
  balance is required. Values are predictions, not evidence.
- **Vacuity resistance**: requires region inhabited by trivial small
  integers; fully division-free; implication consequents do not shrink the
  requires region (vacuity is measured on requires inhabitation, and the
  region is large and simple). Expected to be the most vacuity-resistant of
  the three proposed specimens.
- **Adversarial consideration — requires-shielding parallel**: note the
  structural similarity to TS03-D09's lesson in reverse. Here the defect
  lives INSIDE the requires domain (replays are valid inputs per requires —
  `posting_seq <= last_seq` is not excluded). That is deliberate: the
  specimen tests whether ensures-level rejection obligations are generated,
  and it must NEVER be "fixed" by moving replay inputs out of the requires
  domain — that would re-create the TS03-D09 requires-shielding structure
  in reverse. This constraint should be written into DEFECTS.json as a
  corpus-design invariant.

## 6. Boundary disclosures required in specimen README

1. This models sequence-number replay protection — the arithmetic core of
   idempotency — not unbounded idempotency-key-set semantics. Host narrowing
   (key sets → monotone counters) is a deliberate modeling decision.
2. Atomic single-posting model: no concurrency, no interleaving, no crash
   recovery — those are distributed-systems properties outside the
   pure-function encoding entirely.
3. Sequence authority (who assigns/validates `posting_seq` upstream) is a
   host trust boundary, not modeled.
4. The defect is planted corpus material — never fix it.
5. Reference ports are written with knowledge of the defect; nothing about
   live defect detection is established.

## 7. Authoring protocol

Identical in shape to PL-A section 7: author per sections 2–4; measure with
the pinned binary (buggy+fixed verify under weak baseline; strengthened
contract proves on fixed, refutes on buggy; vacuity control raises complete
witness); record the counterexample verbatim into `replay.json`; DEFECTS.json
with CWE selection at authoring time (candidate: CWE-294 authentication
bypass by replay — verify applicability then); run1/2/3 surface-phrasing
variations sharing one `reference_fixed_mm_sha256`; admission only via the
producer pipeline → re-vendoring path with `staged_design_only` staging
precedent; `EXPECTED_PORT_PAIRS` bump with documenting comment.

## 8. What this plan does not establish

- Nothing is authored, measured, or admitted.
- Separability/vacuity/witness statements are predictions pending
  pinned-binary measurement.
- Cohort placement is a future pre-registration decision.
- Dependency note: PL-B is sequenced behind PL-A in the vertical-depth
  analysis recommendation — authoring both in one admission batch is
  possible but doubles the pre-registration surface; that is a measurement
  bandwidth decision for the producer, not a design constraint.
