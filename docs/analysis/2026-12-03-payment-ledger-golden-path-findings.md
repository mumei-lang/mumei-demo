# Payment/ledger golden path — implementation findings (mumei-demo#498)

## Mutation analysis findings (empirically verified against the real verifier)

1. **The overdraft semantics live in `ensures result >= 0`, not just the precondition.**
   Weakening the `new_source_balance` overdraft precondition is REJECTED (M5) because the
   postcondition independently forbids negative balances. The implemented contract family
   mathematically cannot represent an overdraft-permitted ledger — a stronger statement
   than the host makes, and a sharpening of business row L2: overdraft legality is not
   merely unenforced-host vs preconditioned-contract, it is a question that would require
   a different ensures shape (e.g. permitting negative results with a fee) to even express.
2. **Ensures-weakening is verification-invisible** (M2 accepted): a weaker contract always
   verifies. Contract strength is a human/mutation-matrix discipline, never verifier evidence.
3. **Mutation targeting hazard**: shared clause text across atoms (`source_before >= amount_cents`
   appears in two requires) makes first-occurrence substitution hit the wrong atom. Rows in
   the matrix use atom-unique text; the checker validates occurrence counts. This hazard is
   worth remembering for any producer-side mutation tooling.

## Provenance reconstruction

The pre-existing template `split_cents.mm` was reviewed clause by clause (assessment §2):
mathematically adequate within its non-negative domain, non-vacuous, but silent on
provenance and on every business question. The golden-path contract keeps its arithmetic
core, adds the explicit upper bound (i64 overflow domain), and reconstructs provenance
through the curated traceability artifact. The template itself is vendored as
provenance-only, adoption evidence false — verification success on it was never
migration approval.
