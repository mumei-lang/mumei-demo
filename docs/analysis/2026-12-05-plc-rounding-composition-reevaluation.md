# PL-C rounding-composition specimen — deferral re-evaluation under DS-1

Date: 2026-12-05. Analysis only — no implementation, no authoring, no corpus
change. Re-evaluates the PL-C deferral recommendation of
`docs/analysis/2026-12-05-payment-ledger-vertical-depth.md` (#638) in light
of DS-1 (`docs/analysis/2026-12-05-division-vacuity-design-space.md`, #653)
and the TS03-D09 revision plan
(`docs/analysis/2026-12-05-ts03d09-multiplicative-revision-plan.md`, #657).
Includes the priority comparison against PL-B
(`docs/analysis/2026-12-05-plb-replay-acceptance-specimen-authoring-plan.md`,
#651) requested by the orchestrator.

Nothing here is a claim of correctness, adequacy, approval, or semantic
equivalence.

## 1. What the original deferral said and why

#638 deferred PL-C for one stated reason: "division reintroduces the
vacuity-deadlock surface" — the rounding-composition defect class lives in
the division-inherent arithmetic family (fee basis points, recipient-count
splitting), and at the time of that analysis the only demonstrated
vacuity-resistant posture was division-free construction (PY05-D01). The
recommendation was sequencing, never rejection: "admitted only after PL-A
validates the pipeline for the new class."

## 2. What changed since

1. **DS-1 measured**: division-form expressions of the *guards and
   characterizations* are replaceable by multiplicative forms that are total
   in both solver and replay semantics — confirmed by probe on the merged
   replay evaluator. Crucially, #653 and #657 also corrected the failure
   attribution: the vacuity fault never came from constant-denominator
   division in specimen arithmetic (`…/100`, `…/10000` — constants cannot be
   driven to zero); it came from witness-controllable division in
   requires-level overflow guards that generation invents when no safe shape
   is presented.
2. **The payment vertical already carries the division-free
   characterization pattern**: `split_cents`/`payout_remainder_cents`
   express exactness as quotient-characterization inequalities
   (`result·count <= distributable`, remainder bounds) — the precise
   arithmetic PL-C needs, in production use since before round-1.
3. **PL-A's plan adopted constant-denominator division deliberately** and
   documented it as vacuity-safe — an even weaker requirement than full
   division-freedom, already consistent with the corrected attribution.

## 3. Can PL-C be division-free? — yes, with one honest structural note

The PL-C defect shape (from #638): share computed from gross amount while
remainder computed net-of-fee — pennies created/destroyed at the
composition boundary. The reference contract needs:

- **fee exactness**: `fee == amount·bp div 10000` — characterizable
  division-free: `fee·10000 <= amount·bp < (fee+1)·10000` — but only if
  `fee` is a contract-visible quantity. In the composed `payout_summary`
  shape, fee is an output field (struct member), so the characterization
  quantifies over result fields directly: expressible, no division, no new
  language surface.
- **share exactness**: same pattern with `recipient_count` — and here the
  divisor genuinely is witness-controllable (a parameter, not a constant).
  Division form would fault in replay; the quotient-characterization form
  does not divide at all. **This is exactly the DS-1 case**: the
  characterization `share·count <= distributable ∧ distributable -
  share·count < count` is total in both semantics.
- **the composition invariant** (the defect-revealing clause): completeness
  across the boundary —
  `share·count + remainder + fee == amount` with
  `0 <= remainder < count` — pure addition and comparison, division-free by
  construction.
- **overflow honesty**: constant caps as in TS03-D09rev —
  `amount <= 10⁹`, `bp <= 10000` bound `amount·bp <= 10¹³ < 2⁶³`; no
  division-form guard needed or invited.

The structural note: PL-C's *body* necessarily divides (machine arithmetic
with nonzero constant/variable divisors — bodies execute, and nonzero
divisors in the body are fine operationally). The division-freedom question
is entirely about the contract arithmetic, and there PL-C is fully
division-free-expressible today.

## 4. Revised verdict: deferral lifted — PL-C is authoring-ready as a design

The original deferral's premise ("division reintroduces the vacuity
surface") does not survive the corrected attribution: **specimen arithmetic
division was never the vacuity mechanism, and the guard-invention invitation
is removable by presenting constant caps** — the same structural removal as
TS03-D09rev. PL-C is designable to the strongest vacuity posture
(division-free contract arithmetic, stronger than PL-A's constant-
denominator posture). The remaining risks are the shared ones (generation
reachability of the shape, admission bandwidth), not division-specific ones.

## 5. Priority comparison — PL-B vs PL-C (requested judgment)

| dimension | PL-B (replay acceptance) | PL-C (rounding composition) |
|---|---|---|
| defect domain value | idempotency/replay — operationally critical, but the *sequence-counter model* is a deliberate simplification of real key-set idempotency (disclosed boundary) | penny-conservation across composed rounding — the defect class real payment audits actually find; no modeling simplification needed, pure arithmetic |
| modeling fidelity cost | high disclosure burden (proxy, not the real thing) | none — the contract models exactly the real computation |
| vacuity posture | division-free trivially | division-free via characterization — needs the DS-1 pattern but it is corpus-proven (split_cents) |
| contract complexity | 2 implications + struct with bool | multi-field struct + 3 interacting exactness characterizations — the most complex contract shape of the three proposals |
| generation difficulty risk | moderate (struct+bool precedent exists) | higher — composed exactness across three output fields is exactly the shape family that produced round-1 over-strengthening variance; refusal is accounted but uninformative |
| overlap with existing coverage | none — new defect class entirely | partial — the vertical's correct reference contracts already exercise this arithmetic family (but never as a defect target) |
| measurement novelty | new defect class (state-transition-adjacent) | new defect class (composition invariant) AND first multi-output exactness target |

**Judgment**: PL-B first, PL-C second — but for a different reason than the
original deferral. Not because PL-C is vacuity-risky (it is not, under
DS-1), but because (a) PL-B is the simpler generation target and the
pipeline for struct-bearing FA-shaped rows is unproven at admission time —
sequencing complex shapes behind simpler ones is measurement-bandwidth
hygiene, and (b) PL-C's contract complexity makes it the most
over-strengthening-sensitive design of the three, so its admission benefits
from whatever round-3 evidence accumulates on the simpler struct-bearing
rows. If the producer's admission batcher prefers a single combined batch,
PL-C is no longer a vacuity blocker for that batch — that is the substantive
change this re-evaluation makes.

## 6. Conditions PL-C authoring must carry (whenever admitted)

1. Division-free contract arithmetic throughout (quotient characterization
   for fee and share); any deviation is a regression to pre-DS-1 design.
2. Constant caps with the overflow arithmetic documented (as TS03-D09rev).
3. The defect-revealing clause identified individually as the composition
   completeness equality, with attribution measurement (mirroring the
   PY05-D01 protocol).
4. The split_cents pattern reuse made explicit — PL-C is an extension of
   proven contract shape, the lowest-risk-admission argument it has.
5. Boundary disclosures: integer-cents discipline, no multi-currency, no
   rounding-policy-as-configuration (the defect is inconsistency across
   composed computations, not policy choice).

## What this analysis does not establish

- PL-C is not authored, measured, or admitted — the verdict is design-level
  readiness, nothing more.
- The PL-B-vs-PL-C judgment is a design analysis, not a measurement
  prediction; generation difficulty claims are risk assessments, not rates.
- Nothing here changes the admission path: producer pipeline → re-vendor,
  pre-registration per round.
