# Payment/ledger migration golden-path fixture

First business-logic migration candidate, implementing the GO subdomain of the
assessment in `docs/analysis/2026-12-03-payment-ledger-migration-assessment.md`:
split/payout integer arithmetic plus fixed-account transfer conservation.
The host fixture is `src/payment_ledger.py` in `mumei-lang/mumei-audit-consumer-pilot` —
a teaching fixture, not production payment logic.

## What is established here

- `mumei/payment_ledger.mm` — agent-drafted non-vacuous contract, verified: `split_cents`,
  `fee_cents`, `payout_remainder_cents` (with the conservation identity in its ensures),
  `transfer_conservation_residual`, `new_source_balance`.
- `requirements.json` — pinned requirement matrix from the assessment, including the
  business-decision rows (remainder ownership P6, rounding policy P7, overdraft L2,
  fee treatment L6) as visible `needs_review`, plus finite host observations verified
  against the real fixture.
- `agent_traceability.json` — curated clause links; agent-authored fixture provenance (relabeled per the #523/#524 audit)
  for the pre-existing template contract instead of inheriting trust from it.
- `mutation_controls.json` — finite sensitivity matrix, including two ACCEPTED controls
  with real analysis value: ensures-weakening is verification-invisible (M2), and the
  load-bearing overdraft clause is exactly `result >= 0` (M5/M7).
- `template_split_cents_provenance.mm` — the pre-existing template, vendored as
  provenance only (adoption evidence: false).

## Division semantics, precisely

Python `//` floors; mumei `/` truncates (LLVM `sdiv`). They coincide exactly on
non-negative operands and diverge on negative ones. Every division-bearing atom
therefore carries non-negative preconditions — the divergence is deliberately
excluded from the domain, never overlooked. Negative amounts (host flow reversal)
are outside the contract, not errors.

## What is NOT established here — read this before citing the fixture

- **Business adequacy.** Rounding policy, remainder ownership, overdraft legality and
  fee treatment are open business decisions (needs_review rows). Mathematical
  conservation and rounding proofs say nothing about whether those policies are right.
- **Host semantic equivalence.** Finite observations illustrate; they never prove.
- **Dynamic accounts, ledger history, exceptions** — honest no-go edges (X1–X4).
  The fixed-account model cannot create or misspell accounts; that is a deliberate
  divergence from the host, documented rather than hidden.
- **Production payment behavior.** Nothing here is production payment logic.

## Producer edge-classification metadata

Each pack artifact carries additive `producer_classification` metadata using the
shared vocabulary of `scripts/producer_edge_metadata.py` (owned by the ymd2ord
pattern — this pack is a consumer of that contract, not a second owner). The
metadata is producer-declared drift-detection input only: it never upgrades to
independent evidence, semantic equality, or business adequacy, and consumers
that ignore it are unaffected. The mutation matrix is the only artifact above
`content_identity` (`finite_observation`) because its rows are re-executed
through real verification in the test suite.
