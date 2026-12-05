# py-08-payout-split

Planted-defect specimen: payout split helpers. The defect in `payout.py` is
intentional corpus material — never fix it. See `DEFECTS.json`.

Designed for rounding-composition measurement: the defect is subtler than
conservation — the composition **telescopes** (`share·count + remainder + fee
== amount` holds for ANY share value in the buggy body), so completeness
contracts are blind to it. The defect-revealing conjuncts are share exactness
(`share·count <= amount − fee`, bounded below by one-count slack) and remainder
non-negativity. Worked example (`amount=1000, bp=250, count=3`): correct
share 325 remainder 0; buggy share 333 remainder −24 — the penny-loss mechanism
is negative remainder (covert overdraft), not disappearing balance.

## Boundary disclosures

1. The only witness-controllable divisor `recipient_count` never appears as a
   divisor in the contract — exactness is division-free quotient
   characterization (DS-1 applied).
2. Constant caps remove overflow-guard invention structurally:
   `amount·bp <= 10⁹·10⁴ = 10¹³ < 2⁶³`.
3. This is the most complex contract shape of the round-4 specimens (four
   interacting conjunct groups over three output fields) — over-strengthening
   sensitivity is a measurement expectation, not a defect.
4. The defect is planted corpus material — never fix it.
5. Reference ports are written with knowledge of the defect; nothing about live
   defect detection is established by this specimen existing.
