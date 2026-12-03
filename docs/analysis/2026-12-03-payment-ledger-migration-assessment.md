# Payment/ledger arithmetic — first business-logic migration candidate assessment

Issue: mumei-demo#494. Parent roadmap: mumei-lang/mumei#1651.
Fixture under assessment: `mumei-lang/mumei-audit-consumer-pilot` `src/payment_ledger.py` plus the existing template `mumei/payment/split_cents.mm`. Assessment date: 2026-12-03.

## 1. Fixture semantics, pinned

The fixture is a small stdlib-only Python ledger — explicitly not production payment logic. Five functions:

| function | behavior | host enforcement |
|---|---|---|
| `transfer_cents(balances, source, destination, amount)` | `updated[source] -= amount; updated[destination] += amount` | **none** — no validation at all |
| `fee_cents(amount, basis_points)` | `amount * bp // 10_000` | none |
| `split_cents(amount, recipient_count)` | `amount // recipient_count` | divisor nonzero only, implicit (`//` raises) |
| `post_payment(balances, amount, fee_bp)` | full amount operating→merchant, then fee merchant→fees | none |
| `payout_summary(amount, count, fee_bp)` | fee, per-recipient share, undistributed remainder | none |

Host behaviors that a faithful contract must consciously accept, refine, or reject:

1. **Negative balances are legal.** `transfer_cents` never checks the source can cover the amount. Overdraft is silent.
2. **Accounts are auto-created.** `updated.get(source, 0)` materializes any string key — including misspelled ones — as a real account. There is no account-existence check.
3. **Negative amounts reverse the flow.** Nothing prevents `amount_cents < 0`, which turns a payment into a pull.
4. **Python `//` is floor division; mumei `/` is truncating division (LLVM `sdiv`).** They agree on non-negative operands and diverge on negative ones. This is a concrete host/model semantic divergence that the contract domain must resolve deliberately.
5. **The fee in `post_payment` is additive, not netted.** Operating pays `amount` in full; the merchant then pays `fee` out of what it received. Merchant net is `amount - fee`. A business reader might instead expect the recipient to receive `amount - fee` with operating paying exactly `amount` — the fixture chose the former, and any contract must say which one it means.
6. **`split_cents` drops the remainder entirely** as a per-recipient share; only `payout_summary` surfaces it as a separate quantity. Who owns the remainder is a business question the arithmetic cannot answer.
7. **Fee rounding is truncation toward smaller magnitude** (floor for non-negative operands). Rounding policy — truncate, round-half-up, round-half-even — is a business decision with real money impact; the fixture silently truncates.

## 2. Template `.mm` review — not trusted merely because it exists

`split_cents.mm` as it exists:

```
requires: amount_cents >= 0 && recipient_count > 0
ensures:  result >= 0 && result <= amount_cents &&
          result * recipient_count <= amount_cents &&
          amount_cents - result * recipient_count >= 0 &&
          amount_cents - result * recipient_count < recipient_count
body:     amount_cents / recipient_count
```

Requirement-by-requirement verdict:

- **Mathematically adequate within its domain.** For non-negative integers the ensures pin `result` uniquely: `result * count <= amount` caps it at floor, and `amount - result*count < count` forces it up to floor. Floor division equals truncating division here because both operands are non-negative — the floor/truncation divergence is excluded by the precondition, which is a **deliberate domain refinement**, not an accident. This is the correct way to handle divergence point 4.
- **Provenance is unclear.** Nothing in the template records who chose `amount_cents >= 0` or why; the exclusion of negative amounts and zero divisors must be re-derived as explicit requirement decisions (below) rather than inherited silently.
- **Vacuity: not vacuous** — the requires is satisfiable and the ensures are non-trivial (mutating the body to `amount / (count + 1)` violates them). Mutation controls can demonstrate this rather than assert it.
- **What the template does not say:** it says nothing about the remainder's ownership, nothing about why floor is the right rounding policy for a payout, and nothing about conservation against a wider ledger. It is a correct *arithmetic* contract that is silent on the *business* questions. That is fine — as long as the golden path records the silence as deliberate.

Verdict: the template is a sound starting point *after provenance reconstruction*, not a finished migration contract.

## 3. Requirement matrix

Statuses follow the traceability vocabulary: formalized / assumed / unformalized / rejected / needs_review. "Host" = what Python does; "decision" = what the contract should say.

### split_cents / payout arithmetic (pure integer arithmetic)

| id | requirement | host reality | proposed decision | status |
|---|---|---|---|---|
| P1 | amounts are non-negative integer cents | unenforced | caller precondition `amount >= 0` — deliberate refinement | formalizable |
| P2 | recipient count is positive | implicit via ZeroDivisionError | caller precondition `count > 0` — refinement: error becomes exclusion | formalizable |
| P3 | per-recipient share is exact floor division | floor `//` | ensures pin share uniquely (template adequate) | formalizable |
| P4 | conservation: `share * count + remainder == distributable` | always true arithmetically | ensures on payout-level composite | formalizable |
| P5 | remainder is in `[0, count)` | arithmetic fact | ensures | formalizable |
| P6 | remainder ownership/distribution policy | **unanswered by host** | business decision — floor-to-recipients with remainder undistributed is ONE policy; alternatives (largest-remainder, first-recipient-gets-remainder) are equally valid business choices | **needs_review — business adequacy, not math** |
| P7 | rounding policy for shares is floor | silent truncation | must be a recorded business decision, not inherited accident | **needs_review — business adequacy** |
| P8 | negative amounts (reversed payouts) | legal in host | excluded by P1 — deliberate refinement | formalizable as exclusion |

### transfer/ledger state transitions (fixed account set)

| id | requirement | host reality | proposed decision | status |
|---|---|---|---|---|
| L1 | conservation: total balance sum is invariant under transfer | always true arithmetically | invariant/ensures on transfer composite | formalizable |
| L2 | source balance never goes negative | **unenforced — silent overdraft** | business decision: enforce `source_balance >= amount` as precondition, or model overdraft as legal | **needs_review — THE core business question** |
| L3 | accounts exist before transfer | auto-created silently | cannot model honestly: account existence is string-keyed dynamic state | **unformalized — outside honest .mm domain** |
| L4 | transfer amounts positive | negative reverses flow | precondition `amount > 0` or `>= 0` — business decision | needs_review |
| L5 | fee calculation: `fee = amount * bp / 10_000` exact integer truncation | floor for non-negative | formalizable within non-negative domain; rounding policy is business question (needs_review, same shape as P7) | formalizable + needs_review rounding |
| L6 | fee is additive not netted (post_payment semantics) | host behavior | contract must state which model — merchant net = amount − fee | formalizable once decided |
| L7 | no account is created or destroyed by a transfer | violated by host (auto-create) | honest bounding: fixed 3-account model where keys cannot appear | deliberate model refinement — document as divergence |

### explicitly out of scope (honest no-go edges)

| id | capability | why |
|---|---|---|
| X1 | dynamic/string-keyed accounts | .mm has no strings or maps; modeling them honestly is impossible today |
| X2 | persistent state / ledger history | no state in .mm atoms; only single state transitions can be modeled as functions |
| X3 | exceptions/error paths | host uses exceptions; .mm models total functions on preconditions |
| X4 | production payment semantics | the fixture is a teaching fixture; no claim it is production logic |

## 4. Evidence feasibility

Everything in the formalizable column is integer arithmetic over i64 — fully inside the demonstrated `_ymd2ord`/`easter3` evidence pattern:

- reviewed non-vacuous contract: yes — template review shows non-vacuity is demonstrable
- mutation controls: yes — operator mutations (`/` → `*`, countoff-by-one, remainder sign flips) are meaningful sensitivity controls; the `requires`-mutation valid-month-style gap does not apply here because the interesting mutations are in the arithmetic itself
- boundary observations: yes — zero amount, amount exactly divisible, amount < count (share zero), fee exactly at rounding boundary (9999/10000 bp edge), conservation invariant across compositions
- consumer-recheckable digest-pinned pack: yes — same shape as existing golden paths
- agent specification-quality evidence: yes — deterministic operator mutations plus curated traceability, reusing the ymd2ord wiring end-to-end

## 5. Business adequacy vs mathematical validation — explicit separation

Three things this migration will never evidence, and the golden path must say so:

1. **Mathematical validation proves the arithmetic contract is internally consistent and mutation-sensitive. It says nothing about whether floor rounding, undistributed remainders, or additive fees are the right business rules.** Those are P6/P7/L2/L4 — they need human business decisions, recorded as curated requirement provenance with `needs_review` or rejected/accepted rationale.
2. **Finite boundary observations are finite observations** — they illustrate, never prove, host correspondence.
3. **The fixed-3-account model is a deliberate divergence from the host's dynamic accounts.** Validation of the bounded model is not validation of the host ledger.

## 6. Go/no-go recommendation

**GO — with a deliberately narrowed subdomain.**

Recommended first implementation slice:

- `split_cents` contract hardened with reconstructed provenance (template verdict: mathematically adequate, keep with documented refinement decisions) **plus the composite `payout_summary` conservation contract** — fee/share/remainder conservation is the first genuinely business-shaped arithmetic property in the fixture and is fully formalizable.
- Bounded fixed-account `transfer_cents` conservation (L1) with the overdraft question (L2) recorded as `needs_review` business decision — implement the preconditioned variant (`source >= amount`) as the contract, with the divergence from host behavior documented exactly as the ymd2ord valid-month gap was.
- Requirement matrix above converted into a reviewer-curated traceability artifact in the same schema as `_ymd2ord`.

Explicit no-go for this slice: dynamic accounts (X1), ledger history (X2), exceptions (X3), any production-payment claim (X4).

Rationale for go: the arithmetic core is small, fully inside demonstrated evidence capability, and — unlike another calendar slice — forces the business-vs-mathematical separation into the open: overdraft legality, rounding policy, and remainder ownership are real specification questions that cannot be answered by any verifier, which is exactly the adoption vertical the roadmap wants to exercise.
