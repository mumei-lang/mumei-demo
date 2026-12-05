# T1 implementation plan — iteration-2 verdict → migration-recommendation gate (payment/ledger vertical)

Date: 2026-12-05. Design proposal only — no implementation in this PR.
Unblocked by iteration-2 round-2 CLOSED (both consumer lanes verified,
commitment 6). Feeds gap G1 of
`2026-12-05-migration-golden-path-gap-analysis.md`.

## The gap being closed

Golden path stage **S4 (contract candidate generation)** currently offers a
real user no evidence-grounded answer to: *should I trust the generation
machinery with my payment code, or author contracts manually?* The iteration-2
measurement program now has two consumer-verified rounds of exactly this
evidence — but nothing in the golden path consumes it. T1 wires the verdicts
into a documented, machine-checkable recommendation gate.

## What the evidence says today (consumer-verified, published per round-2 closure)

| signal | round-1 (26 rows) | round-2 (20 measured + 9 refused of 29) |
|---|---|---|
| correct_behavior_retained | 17/23 correct rows | 13/13 correct rows with candidates (4 not_established, 0 regression) |
| regression | 5 | 0 |
| false_acceptance_resolution | never measured (vacuity-blocked) | 3/3 (PY05-D01) — path exists, single specimen |
| generation_refused | unobservable (pre-#627) | 9/29 rows — honest refusal now first-class |

Boundary reminder: these are measurements on hand-written reference ports
over a planted-defect corpus — never live defect detection rates, never
specification adequacy, never per-user-codebase performance.

## Proposed design: the recommendation gate

### Placement

S4 decision point in `templates/payment-ledger-starter/` documentation and
`MIGRATION_REVIEW.md` preamble: before a user runs candidate generation, the
golden path publishes **which recommendation tier the machinery currently
holds**, derived verbatim from the pinned measurement rounds. The gate is
documentation + a small machine-checked artifact — never a runtime filter
that blocks generation (the user always may generate; the gate decides what
we *recommend*).

### Decision table (proposal — values are design defaults, open to review)

| tier | condition (consumer-verified round evidence) | recommendation |
|---|---|---|
| T-alloc | correct-behavior rows retained with zero regression in latest round AND false_acceptance_resolution path measured at least once | generation recommended for payment vertical; manual review still mandatory (S5) |
| T-caution | regression rows present in latest round OR resolution path unmeasured | generation usable with explicit caution: expect over-strengthening; budget review effort for regression triage |
| T-manual | measurement evidence absent, stale (pre-dating current machinery revision), or round invalidation declared | manual authoring recommended; generation positioned as drafting aid only |

Round-2 verdict under this table: **T-alloc** — zero regression, resolution
path measured. Round-1 verdict would have been T-caution (5 regressions).
The table thereby *moves* as evidence accumulates, which is the point.

### Payment/ledger specificity

- The vertical's defect classes are division-free integer arithmetic
  (split/transfer conservation) — the same structural family as PY05-D01,
  the specimen whose resolution was measured. This is a *structural
  similarity observation*, not evidence of transfer; the doc must say so.
- Floating-point money semantics remain outside the measured surface
  (integer-cents discipline is a G5/T4 concern) — the gate must not be read
  as covering them.

### What the gate consumes (pin discipline)

The gate artifact pins: round manifest digests (`ROUND_MANIFEST.json` of each
round), the outcome distributions verbatim, machinery revisions, and the
pre-registration issue references. It never re-computes outcomes, never
ingests unverified executor claims without the consumer-verified flag, and
carries the same immutability rule: corrections supersede, never rewrite.

## Increment split (implementation sequence)

1. **I1 — decision table document + gate artifact schema** (analysis +
   schema only): this document's table as a versioned JSON schema
   (`migration-recommendation-gate/v0`) with a hand-written first instance
   pinning round-1/round-2 verdicts verbatim; validation machinery mirrors
   the existing strict-schema patterns. No automation.
2. **I2 — starter template integration**: payment-ledger-starter docs surface
   the current tier with the boundary text; MIGRATION_REVIEW.md preamble
   references it. Documentation wiring only.
3. **I3 — regression tests**: schema negatives, pin tamper fail-closed,
   stale-evidence detection (machinery revision mismatch → T-manual),
   supersession handling.
4. **I4 — re-evaluation cadence doc**: when a new measurement round closes,
   the gate instance is superseded by a new instance — never edited; who
   authors it and how review happens.

Deliberately out of scope for T1: automating gate recomputation (over-automation
of a judgment artifact), per-user-codebase prediction (structurally impossible
from corpus evidence), any relaxation of the no-overclaim boundary. T2
(review workload) is independent and may proceed in parallel; T1 does not
block T2-T7, but T7 (real-consumer execution) should not start before I2 lands
— the gate is part of what the consumer journey tests.

## Honest limits

The gate is a recommendation artifact derived from corpus measurement. It
cannot predict generation quality on any specific user codebase, and the
payment-vertical structural similarity is an observation, never evidence of
transfer. The tier vocabulary (`T-alloc`/`T-caution`/`T-manual`) is a
recommendation taxonomy only — never a correctness, adequacy, approval, or
semantic-equivalence claim.
