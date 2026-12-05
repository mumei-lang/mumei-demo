# py-06-payment-posting

Planted-defect specimen: payment posting helpers. The defect in `posting.py` is
intentional corpus material — never fix it. See `DEFECTS.json`.

Designed for conservation-violation measurement: the defect passes any contract
that omits the conservation equality (false-acceptance baseline — per-account
direction monotonicity and fee correctness both hold under the defect), while a
strengthened contract including
`result.operating + result.merchant + result.fees == operating + merchant + fees`
separates buggy from fixed. The requires region is division-safe by
construction: the only division in the contract is by the constant denominator
10000, which no witness can drive to zero, and multiplication is overflow-capped
by `operating + merchant + fees <= 1000000000` with `fee_basis_points <= 10000`
(worst case 10⁹ × 10⁴ = 10¹³ < 2⁶³).

## Boundary disclosures

1. Conservation here is arithmetic conservation over integer balances in a
   pure-function encoding — not a claim about real ledger semantics,
   concurrency, or durability.
2. The explicit-state encoding models one posting atomically; multi-posting
   ordering/replay is a separate defect class, deliberately out of scope.
3. The defect is planted corpus material — never fix it (same standing rule as
   all specimens).
4. Reference ports are written with knowledge of the defect; nothing about live
   defect detection is established by this specimen existing.
