# py-07-seq-posting

Planted-defect specimen: sequenced posting application. The defect in
`posting_seq.py` is intentional corpus material — never fix it. See
`DEFECTS.json`.

Designed for replay-acceptance measurement: the defect passes any contract that
omits the rejection implication for replay inputs (`posting_seq <= last_seq`) —
false-acceptance baseline, since the fresh-application implication holds under
the defect — while a strengthened contract including the rejection implication
separates buggy from fixed. The contract is fully division-free; the only
arithmetic is addition, overflow-capped by `balance + amount <= 1000000000` in
requires.

## Boundary disclosures

1. This specimen models the arithmetic core of replay defense — monotone
   sequence counters. Full idempotency-key semantics requires an unbounded
   processed-set, unrepresentable in the contract language; this is a
   deliberate modeling decision, never a claim of full idempotency.
2. `posting_seq <= last_seq` remains inside the requires domain — replay inputs
   are never excluded by contract preprocessing (anti-requires-shielding
   invariant).
3. The defect is planted corpus material — never fix it.
4. Reference ports are written with knowledge of the defect; nothing about live
   defect detection is established by this specimen existing.
