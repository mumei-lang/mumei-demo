# Payment/ledger vertical depth — second defect class design analysis

Date: 2026-12-05. Analysis only — no implementation, no specimen authoring, no
corpus modification. Round-2 is CLOSED; outcome artifacts were readable for
this analysis. Scope: which payment/ledger defect classes beyond the
division-truncation class are (a) practically important, (b) expressible in
the mumei contract language today, and (c) addable to the iteration-2 corpus
as specimens. Follows gap **G5** of
`docs/analysis/2026-12-05-migration-golden-path-gap-analysis.md`.

Nothing here is a claim of correctness, adequacy, approval, or semantic
equivalence. Specimen designs are proposals; none have been measured.

## 1. What the vertical exercises today

The payment/ledger vertical currently exercises exactly one defect class:
**integer division truncation and remainder accounting** in
split/fee/payout computation:

- `split_cents`, `fee_cents`, `payout_remainder_cents` in
  `scenarios/real_migration_payment_ledger/mumei/payment_ledger.mm` —
  division-completeness invariants (quotient × divisor + remainder == dividend,
  remainder bounds).
- `transfer_conservation_residual` — the one non-division atom: a conservation
  check encoded as a pure-function residual over explicit before-state.
- `templates/payment-ledger-starter/` — the consumer-facing copy: one defect
  in one file (`split_cents` nonzero divisor), the ten-minute adoption path.
- Iteration-2 corpus overlap: the corpus defects are cross-language specimen
  defects (GO/PY/RS/SOL/TS rows); none is a payment-domain state or
  idempotency defect. Round-2 measured generation failure modes
  (over-strengthening, vacuity, refusal) — those are measurement-lane
  outcome classes, not domain defect classes; this analysis is about the
  domain side.

## 2. Contract-language expressiveness constraints (load-bearing for everything below)

From the corpus metadata shape and the existing `.mm` atoms:

1. **Atoms are pure functions** — `requires`/`ensures` over parameters and
   `result` only. No mutable state, no I/O, no time, no exceptions.
2. **Types are bounded scalars and flat structs** — `i64`, `bool`, structs of
   scalars. No unbounded maps/sets/lists (the type-fidelity blocker analysis in
   MIGRATION_REVIEW.md already documents `Mapping[str, int]` as
   *unrepresentable* — a correct tool boundary, not a bug).
3. **Integer arithmetic only** — no floating point; money must be integer
   cents with explicit precision discipline (already the fixture convention).
4. **State is expressible only by explicit threading** — the established
   encoding is the one `transfer_conservation_residual` uses: before-values in
   as parameters, after-values reconstructed arithmetically, invariant as a
   residual atom. This is a real expressibility boundary, not a notational
   inconvenience.

## 3. Payment-domain defect class inventory

Ordered by practical importance in real payment systems, with the
expressibility verdict:

### DC-1 Conservation violation across a posting (expressible today — recommended first addition)

Money created or destroyed by a transfer/posting: debit without matching
credit, fee vanishing between accounts, double-credit on retry paths.
This is *the* canonical payment invariant (double-entry bookkeeping) and the
current vertical touches it only through one residual atom, with no
planted-defect specimen anywhere.

- **Expressibility**: full, via the explicit-state encoding already
  established. A posting `post_payment(balances…)` decomposes into per-account
  before/after integers; conservation is `sum(after) == sum(before)` for the
  participating accounts, or per-account residual atoms exactly like
  `transfer_conservation_residual`.
- **Defect-revealing clause**: `source_after + dest_after + fee_after ==
  source_before + dest_before + fee_before` (total conservation), or the
  per-account form. A buggy body that drops the fee credit violates it; the
  correct body satisfies it.
- **Vacuity resistance**: no division needed anywhere — witness inputs are
  arbitrary small nonnegative integers, requires region trivially inhabited.
  This directly satisfies the PY05-D01 design criteria
  (`docs/analysis/2026-12-05-false-acceptance-corpus-extension.md`):
  division-free arithmetic, simple small-integer witnesses.

### DC-2 Replay/replay-ordering defects — the honest proxy for idempotency (expressible in bounded form)

Real idempotency — "the same payment posted twice must not double-debit" —
requires a processed-set of payment identifiers, which is an unbounded map
and therefore **unrepresentable** in the contract language today. What *is*
expressible is the bounded, sequence-number encoding real payment systems
actually use (ledger sequence numbers, idempotency keys backed by monotone
counters):

- `apply_posting(last_seq, posting_seq, balance, amount)` with contract
  `posting_seq > last_seq => result_seq == posting_seq` and
  `posting_seq <= last_seq => rejected` — replay acceptance becomes a
  refutable arithmetic fact over `i64` parameters.
- **Defect**: accepting `posting_seq <= last_seq` (replay applied), or
  advancing the sequence without applying the amount (gap creation).
- **Defect-revealing clause**: `(posting_seq <= last_seq) => result_balance == balance`
  — the buggy body that applies the amount unconditionally violates it.
- **Boundary statement (must ship with any specimen)**: this models the
  arithmetic core of idempotency, not idempotency-key semantics over
  unbounded identifier sets. Host-side narrowing (sequence counters instead
  of key sets) is a deliberate modeling decision, exactly the pattern
  MIGRATION_REVIEW.md prescribes for unrepresentable types.

### DC-3 Rounding-policy inconsistency across composed computations (expressible today)

The payment fixture composes fee, split, and remainder. A real defect class:
inconsistent rounding direction *across* composed computations — fee truncated
down but distributable computed as if rounded up, producing negative
remainder (overdraft creation) or unaccounted pennies. Round-1's
over-strengthening analysis already showed multiplication-order sensitivity
in this arithmetic family (`amount * percent` overflow guards); the defect
class here is different: not an over-strong contract but a *wrong* one that a
correct implementation refutes.

- **Defect-revealing clause**:
  `remainder_cents >= 0 && remainder_cents < recipient_count` plus the
  completeness equality already present in `payout_remainder_cents`.
  A buggy body computing `share` from the un-reduced amount while the
  remainder uses the fee-reduced amount violates completeness.
- **Overflow preconditions**: multiplication-before-division
  (`amount * basis_points`) requires the `amount <= 1000000000`-style cap
  already conventional in the vertical — the specimen design must carry this
  or the contract is unfaithful for i64 at large amounts. This cap is itself
  an honesty requirement: without it the contract pretends unbounded integer
  arithmetic.

### DC-4 Sign/domain boundary defects — negative and self-transfer paths (expressible today, weaker priority)

- Negative amounts flowing through payment functions as covert refunds
  (`amount_cents < 0` reversing the direction without authorization semantics).
- Self-transfer (`source == destination`) — the Python fixture's
  `transfer_cents` handles this only accidentally, through dict-mutation
  ordering; in a contract over scalars the aliasing case must be made explicit
  (`source != destination` in requires, or explicit self-transfer semantics
  in ensures). Note: aliasing of this form is itself partially outside the
  pure-function encoding — the honest contract-level treatment is a requires
  exclusion plus a documented host-side decision.

### DC-5 Not expressible today (recorded as boundaries, not gaps to hide)

- **Unbounded idempotency-key sets / exact replay-set semantics** — needs
  set/map theory in the spec language.
- **Multi-currency mixing** — partially expressible by currency tagging
  (`currency` as i64 enum + equality preconditions), but real conversion
  invariants need rational arithmetic; integer-scaled exchange is expressible
  only with the same overflow-cap discipline.
- **Time-dependent behavior** (settlement windows, cutoff times) — no clock
  in the language; only explicit timestamp-as-parameter encodings, which push
  the trust boundary to the host clock.
- **Floating-point money** — structurally excluded; the integer-cents
  discipline is the documented answer and must stay one.

## 4. Specimen design proposals for the iteration-2 corpus

Following the PY05-D01 design rulebook: division-free where possible,
trivially inhabited requires regions, measured buggy/fixed separability
required before admission, surface-phrasing variation across run1/2/3 with a
single `reference_fixed_mm_sha256`. All three proposals are *designs* —
none is authored, measured, or admitted. Admission requires the established
producer-pipeline path (mumei-agent emits updated benchmark bytes;
re-vendoring updates PINNED_SOURCE), exactly as the PY05-D01 extension did.

### Proposal PL-A: conservation violation (DC-1) — highest priority

- **Specimen shape**: `post_payment_with_fee` in a payment specimen —
  parameters `(operating, merchant, fees, amount_cents, fee_basis_points)`,
  all i64; result struct `{operating, merchant, fees}` or per-account
  residual atoms.
- **Reference contract**: requires nonnegativity, `operating >= amount_cents`,
  overflow caps; ensures total conservation
  (`r_operating + r_merchant + r_fees == operating + merchant + fees`),
  per-account monotonicity directions (`r_operating <= operating`,
  `r_fees >= fees`), fee correctness.
- **Buggy port**: drops the fee credit (money destroyed: fee deducted from
  merchant, never credited to fees) — violates total conservation.
- **Fixed port**: complete double-entry posting.
- **Witness**: `{operating: 10000, merchant: 0, fees: 0, amount: 1000, bp: 250}`
  — small integers, division-free in the conservation clause itself (fee
  computation divides, so vacuity design must guard the denominator or make
  the conservation atom division-free; recommend a division-free pure
  conservation atom like the existing residual, with fee arithmetic in a
  separate atom — mirroring the current vertical's decomposition).
- **Measurement value**: exercises correct_behavior_retention on a
  state-invariant class the corpus has never contained, and gives migration
  review a concrete example of the defect class payment users care most
  about.

### Proposal PL-B: replay acceptance (DC-2)

- **Specimen shape**: `apply_posting(last_seq, posting_seq, balance, amount)`
  → struct `{accepted: bool, seq: i64, balance: i64}`.
- **Reference contract**: `(posting_seq <= last_seq) => (!result.accepted && result.balance == balance)`
  and `(posting_seq > last_seq) => (result.accepted && result.seq == posting_seq && result.balance == balance + amount)`.
- **Buggy port**: applies unconditionally (replay double-credits).
- **Vacuity resistance**: fully division-free; witnesses trivial.
- **Boundary disclosure required in specimen README**: models sequence-number
  idempotency, not unbounded key-set idempotency.

### Proposal PL-C: rounding-composition inconsistency (DC-3)

- **Specimen shape**: `payout_summary` family already in the fixture —
  buggy variant computes share from gross amount while remainder is computed
  net of fee (pennies created/destroyed at composition boundary).
- **Defect-revealing clause**: the completeness equality in
  `payout_remainder_cents` — already present in the vertical, so this
  specimen reuses proven contract shape against a new defect.
- **Caveat**: division present — vacuity design must follow the
  denominator-guarded pattern; this is the least vacuity-resistant of the
  three proposals and should be admitted only after PL-A validates the
  pipeline for the new class.

## 5. Consistency with existing migration/evidence assets

Checked against current assets — no contradictions, several load-bearing
dependencies:

1. **`templates/payment-ledger-starter/`** — the consumer fixture is one
   defect in one file (split/divisor). Nothing in the starter contradicts
   these classes; but the starter's TEN-MINUTE path claim is calibrated to
   one candidate, and adding domain depth upstream does not change the
   starter's evidence shape. The starter remains the adoption fixture, not a
   defect-class showcase — no change needed.
2. **`scenarios/real_migration_payment_ledger/`** — the decomposition into
   per-account residual atoms (`transfer_conservation_residual`,
   `new_source_balance`) is exactly the encoding PL-A formalizes as a defect
   class. PL-A is therefore an *extension of proven contract shape*, not a
   new encoding invention — lowest-risk addition.
3. **Decision packets / readiness evidence** (P1/P6/P7/L2/L6 applications)
   — unaffected: they record decisions about contract *adoption*, orthogonal
   to defect-class coverage.
4. **Iteration-2 corpus machinery** — corpus additions must follow the
   vendoring rule (producer pipeline → re-vendor), never direct edits to the
   digest-pinned benchmark bytes. PL-A/B/C admission is pre-registration
   work for a future round, exactly as the PY05-D01 path was.
5. **TS03-D09 policy deadlock** (`2026-12-05-ts03-d09-vacuity-analysis.md`)
   — relevant constraint: contract strengthening for these classes must not
   assume "never weaken existing conjuncts" resolves false acceptance; the
   deadlock analysis stands, and PL-A's conservation clause is additive in
   the safe direction (it constrains buggy behavior, does not weaken correct
   rows).

## 6. Recommendations (not implementations)

1. **Adopt PL-A first** — division-free, proven encoding shape, highest
   domain value, lowest vacuity risk. Author + measure separability with the
   pinned binary before any corpus admission proposal.
2. **Sequence PL-B behind an explicit boundary document** — the
   sequence-number proxy must never be presented as full idempotency; the
   specimen README boundary disclosure is a hard requirement.
3. **Defer PL-C** until PL-A has completed one measured round — division
   reintroduces the vacuity-deadlock surface.
4. **Do not pursue DC-5 classes in-contract** — record them as expressiveness
   boundaries in the vertical coverage map; they are mumei-language feature
   requests (sets, rationals) if ever pursued, not corpus work.
5. **Vertical coverage map** — the gap analysis asked for a coverage map;
   this document's section 3 table is its first draft. A future iteration
   should render it as a machine-checkable artifact (defect class ×
   expressible × specimen-present × measured) so coverage claims stay honest.

## What this analysis does not establish

- No specimen exists yet; nothing here is measured evidence.
- Separability and vacuity resistance are design predictions that must be
  re-measured with the pinned binary per specimen, exactly as PY05-D01 was.
- Expressibility verdicts are contract-language-level, not host-language:
  whether a real payment host implementation can be faithfully narrowed to
  these encodings is a per-migration review decision.
- Nothing here recommends weakening the no-overclaim boundary anywhere.
