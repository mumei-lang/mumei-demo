# Authoring-ready contract text drafts — PL-B, PL-C, TS03-D09-revised (design only)

Date: 2026-12-05. Design only — byte-level `.mm` drafts + design rationale.
No ports authored, no measurement, no corpus change. Pinned-binary
measurement belongs to the producer pipeline (43); the drafts below are
designed so authoring becomes mechanical transcription. Follows the plan
documents: PL-B (#651), PL-C re-evaluation (#658), TS03-D09 revision (#657),
format per PL-A (#643). Syntax shapes mirror real corpus ports byte-for-byte
where quoted (TS03-D09 fixed/buggy ports, `payment_ledger.mm` multi-line
ensures precedent, `Parsed`-style struct construction).

Nothing here is a claim of correctness, adequacy, approval, or semantic
equivalence. Witness values are predictions labeled as placeholders —
machine-derived at authoring time, never hand-copied from this document.

## 1. Syntax verification checklist (what authoring must confirm first)

Every construct below has a corpus precedent except where flagged:

| construct | precedent | status |
|---|---|---|
| struct declaration above atom, typed fields | `proofs/typescript/ts-03-invoice-cli/TS03-D09/fixed.mm` | verified in-corpus |
| struct construction in body `S { f: v, … }` | same | verified |
| `=>` implication in ensures | same + benchmark metadata | verified |
| `!result.field` boolean negation in ensures | benchmark metadata (TS03-D09, GO01-D02) | verified |
| multi-line requires/ensures with trailing `&&` | `scenarios/real_migration_payment_ledger/mumei/payment_ledger.mm` | verified |
| `(x < a \|\| x > b) => …` disjunctive guard in ensures | GO01-D02 metadata shape | verified |
| negative literal as `(0 - N)` | TS03-D09 fixed port | verified, unused below |

No draft below uses modulo-guarded exactness, division in requires, or
implication in requires — the three replay/vacuity hazards measured in
#653. Bodies use division freely (machine arithmetic, constant or
requires-guarded nonzero divisors) — bodies execute, contracts do not.

## 2. TS03-D09-revised — byte-level draft

### 2.1 fixed.mm draft

```
struct Parsed {
    ok: bool,
    value: i64,
}

atom applyDiscount(amount: i64, percent: i64) -> Parsed
    requires: amount >= 0 && amount <= 1000000000;
    ensures: ((percent < 0 || percent > 100) => !result.ok) &&
        ((percent >= 0 && percent <= 100) => result.ok) &&
        (result.ok => (result.value >= 0 && result.value <= amount &&
            (amount - result.value) * 100 <= amount * percent &&
            amount * percent < (amount - result.value + 1) * 100));
    body: {
        if !(percent >= 0 && percent <= 100) { Parsed { ok: false, value: 0 } } else { Parsed { ok: true, value: amount - amount * percent / 100 } }
    }
```

### 2.2 buggy.mm draft

Identical except the body:

```
        Parsed { ok: true, value: amount - amount * percent / 100 }
```

### 2.3 weak baseline (false-acceptance measurement shape)

Identical except ensures omits the rejection obligation (first conjunct):

```
    ensures: ((percent >= 0 && percent <= 100) => result.ok) &&
        (result.ok => (result.value >= 0 && result.value <= amount &&
            (amount - result.value) * 100 <= amount * percent &&
            amount * percent < (amount - result.value + 1) * 100));
```

### 2.4 Design rationale

- **Rejection obligation as `(percent < 0 || percent > 100) => !result.ok`**
  — the disjunctive form avoids negating a parenthesized conjunction in
  ensures (parenthesized negation is verified in *bodies* —
  `if !(percent >= 0 …)` in the current fixed port — but not attested in
  corpus ensures; the disjunctive re-expression is logically identical and
  removes the syntax risk entirely).
- **Quotient-characterization exactness replaces the modulo-guarded form**.
  The current reference uses `(amount * percent) % 100 == 0` guards —
  exactness demanded only when division is exact, a weakening artifact of
  division-form expression. The characterization
  `q·100 <= amount·percent < (q+1)·100` with `q = amount - result.value`
  is exact for *every* input (truncation and floor coincide on the
  non-negative domain enforced by requires + in-range guard), strictly
  stronger, and division-free. The fixed body satisfies it exactly because
  machine truncated division is the operation characterized.
- **No overflow conjunct needed**: `amount <= 10⁹` and in-range
  `percent <= 100` bound `amount·percent <= 10¹¹ < 2⁶³`; the largest
  ensures product `(amount - result.value + 1)·100` is bounded by
  `(10⁹+1)·100`. Constant caps structurally remove the division-form guard
  invention invitation (#657).
- **Defect-revealing conjunct**: the rejection obligation alone — buggy
  satisfies all in-range conjuncts (it computes the same arithmetic) but
  never rejects. Attribution is unambiguous by construction.
- **Witness prediction (placeholder)**: `{amount: 1000, percent: 150}` —
  the DEFECTS.json trigger itself; machine-derived at authoring.
- **Separation prediction**: strengthened proves on fixed, refutes on
  buggy (`fails_on_some_inputs`); weak baseline verifies both. Vacuity
  control: requires is a conjunction of constant bounds — division-free,
  implication-free, trivially inhabited — replay-total by construction.

## 3. PL-B — byte-level draft

### 3.1 fixed.mm draft

```
struct PostingResult {
    accepted: bool,
    seq: i64,
    balance: i64,
}

atom apply_posting(last_seq: i64, posting_seq: i64, balance: i64, amount: i64) -> PostingResult
    requires: last_seq >= 0 && posting_seq >= 0 && balance >= 0 && amount >= 0 &&
        balance + amount <= 1000000000 && last_seq <= 1000000000 && posting_seq <= 1000000000;
    ensures: ((posting_seq <= last_seq) => (!result.accepted && result.balance == balance && result.seq == last_seq)) &&
        ((posting_seq > last_seq) => (result.accepted && result.seq == posting_seq && result.balance == balance + amount));
    body: {
        if posting_seq <= last_seq { PostingResult { accepted: false, seq: last_seq, balance: balance } } else { PostingResult { accepted: true, seq: posting_seq, balance: balance + amount } }
    }
```

### 3.2 buggy.mm draft

Identical except the body:

```
        PostingResult { accepted: true, seq: posting_seq, balance: balance + amount }
```

### 3.3 weak baseline

Ensures omits the rejection implication (first conjunct) — both ports
verify because the buggy body applies fresh postings correctly.

### 3.4 Design rationale

- Fully division-free, no modulo anywhere — strongest vacuity posture.
- Boolean struct field `accepted` — corpus precedent (`ok: bool` in
  `Parsed`/`Stock`).
- `balance + amount <= 10⁹` in requires is the overflow honesty cap — the
  only arithmetic in the entire design is addition.
- Defect-revealing conjunct: the rejection implication alone. Buggy
  satisfies the fresh-application implication whenever it applies — it
  violates only replay inputs.
- Witness prediction (placeholder): `{last_seq: 5, posting_seq: 5,
  balance: 1000, amount: 100}` — boundary-inclusive replay (equality case,
  the most interesting control flow edge).
- **Anti-requires-shielding invariant reminder**: `posting_seq <= last_seq`
  must remain inside the requires domain — never exclude it.

## 4. PL-C — byte-level draft

### 4.1 fixed.mm draft

```
struct Payout {
    fee: i64,
    share: i64,
    remainder: i64,
}

atom payout_summary(amount_cents: i64, recipient_count: i64, fee_basis_points: i64) -> Payout
    requires: amount_cents >= 0 && recipient_count > 0 && fee_basis_points >= 0 &&
        fee_basis_points <= 10000 && amount_cents <= 1000000000;
    ensures: (result.fee * 10000 <= amount_cents * fee_basis_points &&
        amount_cents * fee_basis_points < (result.fee + 1) * 10000) &&
        (result.share * recipient_count <= amount_cents - result.fee &&
        (amount_cents - result.fee) - result.share * recipient_count < recipient_count) &&
        result.share * recipient_count + result.remainder + result.fee == amount_cents &&
        result.remainder >= 0 && result.remainder < recipient_count;
    body: {
        Payout { fee: amount_cents * fee_basis_points / 10000, share: (amount_cents - amount_cents * fee_basis_points / 10000) / recipient_count, remainder: (amount_cents - amount_cents * fee_basis_points / 10000) - (amount_cents - amount_cents * fee_basis_points / 10000) / recipient_count * recipient_count }
    }
```

### 4.2 buggy.mm draft

Identical except the body — share computed from the GROSS amount while
remainder stays net-of-fee:

```
        Payout { fee: amount_cents * fee_basis_points / 10000, share: amount_cents / recipient_count, remainder: (amount_cents - amount_cents * fee_basis_points / 10000) - amount_cents / recipient_count * recipient_count }
```

### 4.3 weak baseline

Ensures keeps only fee exactness and completeness (first and third
conjunct groups), omitting share exactness and remainder bounds. Both
ports verify: completeness telescopes even in the buggy body
(`share·count + (distributable − share·count) + fee == amount` holds for
ANY share value) — this is precisely why the defect is invisible to the
baseline.

### 4.4 Design rationale — including a correctness note on defect mechanics

- **The defect-revealing conjuncts are share exactness and remainder
  non-negativity, NOT completeness.** Worked example (`amount=1000,
  bp=250, count=3`): correct fee 25, correct share 325, remainder 0.
  Buggy share 333, remainder `975 − 999 = −24`. Completeness still holds
  in the buggy body (`999 + (−24) + 25 = 1000`) — the defect telescopes.
  What breaks: `share·count <= amount − fee` (`999 ≰ 975`) and
  `remainder >= 0` (`−24`). Attribution measurement at authoring time must
  record BOTH clauses as defect-revealing; the penny-loss mechanism is
  negative remainder (covert overdraft), not disappearing balance. This
  corrects the naive expectation that conservation catches it — the
  composition defect is subtler than conservation, which is exactly why
  it deserves a specimen.
- **Fee exactness is division-free characterization** —
  `fee·10000 <= amount·bp < (fee+1)·10000`; share exactness the
  `split_cents`-proven pattern with the genuinely witness-controllable
  divisor `recipient_count` never appearing as a divisor in the contract
  (DS-1 applied, #658).
- **Overflow honesty**: `amount·bp <= 10⁹·10⁴ = 10¹³ < 2⁶³` body-side;
  ensures products bounded by `(fee+1)·10000` with `fee <= amount <= 10⁹`
  — solver-side unbounded anyway, machine-side ensures never execute.
- **Witness prediction (placeholder)**: `{amount_cents: 1000,
  recipient_count: 3, fee_basis_points: 250}` — the worked example above.
- Contract-complexity honesty: this is the most complex shape of the
  three (four interacting conjunct groups over three output fields) — the
  #658 over-strengthening-sensitivity note applies to expectations at
  admission time.

## 5. Authoring-time measurement protocol (unchanged across all three)

Per the PL-A protocol (#643 section 7): transcription of these drafts →
pinned-binary measurement of the four required facts (weak baseline
verifies both ports; strengthened proves fixed; strengthened refutes buggy
with attribution recorded per defect-revealing conjunct; vacuity control
raises complete witness with zero replay faults) → witness recorded
verbatim from binary output into `replay.json` → producer pipeline
admission path only. Any deviation between draft syntax and what the
pinned binary parses is authoring feedback to record in the specimen
README — the drafts are byte-level designs, not verified artifacts.

## What this document does not establish

- The drafts are unverified: no pinned-binary parse, verification, or
  vacuity measurement has been performed on them.
- Syntax risks are enumerated in section 1 and confined to constructs
  without direct corpus precedent (none identified at design time, but
  the binary is the only authority).
- All separation/vacuity statements remain predictions.
