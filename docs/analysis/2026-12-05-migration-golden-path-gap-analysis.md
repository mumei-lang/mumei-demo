# Migration golden path gap analysis — payment/ledger first vertical

Date: 2026-12-05. Analysis only — no implementation. Scope: what is missing for
a real user to migrate an existing payment-domain implementation to
mumei-verified contracts end-to-end. Iteration-2 measurement lane untouched.

## Golden path stage model

A real user's migration journey decomposes into seven stages:

```
S1 install/onboard → S2 audit existing code → S3 baseline adoption/triage →
S4 contract candidate generation → S5 human migration review →
S6 trusted .mm adoption → S7 post-adoption continuous verification
```

## Asset inventory (what exists today)

| stage | asset | state |
|---|---|---|
| S1-S3 | `templates/payment-ledger-starter/` — copy-into-consumer-repo starter: audit workflow, evidence upload/download verification, baseline adoption, post-adoption example | operational, documented ten-minute path in CI_REFERENCE.md |
| S3 | baseline adoption flow (`audit-baseline.json`), documented as the management response to the detection positive control | operational |
| S4 | `migration_execution.json` candidate states (`blocked`/`ready_for_human_review`) inside the audit evidence artifact | machinery exists, exercised in fixture |
| S5 | `templates/payment-ledger-starter/MIGRATION_REVIEW.md` — human review runbook: classify every candidate, provenance recomputation, blocked != rejected semantics | documented runbook |
| S5 | `scenarios/real_migration_payment_ledger/` — scenario evidence: agent-drafted non-vacuous payment/ledger contract verified, deterministic fixture recheck, readiness_report (`ready_for_human_review`), decision packets (L3/L5/P6), mutation controls, spec refinement candidates | one vertical slice proven in-repo |
| S6 | `.mumei/migration-adoption.json` + trusted `.mm` repository input pattern in starter | example exists, explicitly not semantic-equivalence proof |
| S7 | `mumei-post-adoption.yml` workflow example | exists in starter |
| cross | honesty boundaries — business adequacy/host semantic equivalence/production correctness explicitly unestablished everywhere | consistently enforced |
| cross | readiness/trust report tests, real migration tests for 4 scenarios (payment_ledger, easter3, ymd2ord, parse_wheel_filename) | in CI |

## Gaps (end-to-end user perspective)

### G1 — contract candidate quality is the thin wedge (highest leverage)

The payment scenario's contract is agent-drafted in-repo under controlled
conditions. Nothing yet measures or gates how well the generation machinery
performs on a real user's payment code: the iteration-2 uniform-blind
measurement program (round-1 completed, round-2 in progress) is exactly this
evidence, but the migration golden path does not yet consume its verdicts.
Missing: a documented dependency contract — which iteration-2 measurement
outcomes (correct_behavior_retention rate, false_acceptance_resolution) gate
recommending contract generation to real users vs. recommending manual
authoring.

### G2 — review workload is unbounded for real codebases

The starter fixture is one defect in one file. A real payment codebase yields
many candidates; MIGRATION_REVIEW.md is a per-candidate manual runbook with no
batching, prioritization, or effort estimation. Missing: review packet
aggregation (decision_packets exist per-scenario but are not wired into the
consumer artifact surface), ordering by risk/materiality, and a documented
expected-review-time model.

### G3 — semantic equivalence evidence is structurally absent by design, and the user-facing consequence is undocumented

Every artifact correctly disclaims host semantic equivalence. But the golden
path currently offers the user NOTHING between "trust the review" and
"unestablished": no witness-replay differential testing story, no
mutation-control acceptance evidence in the consumer surface (mutation
controls exist in the scenario but not in the starter template flow), no
guidance on what additional evidence a user may optionally produce. Missing:
an evidence menu with explicit cost/assurance trade-offs, each entry keeping
the no-overclaim boundary.

### G4 — post-adoption drift detection is single-shot

The post-adoption workflow verifies the trusted `.mm` on CI runs, but nothing
detects drift between the `.mm` contract and the evolving host implementation
over time (the host code changes; the contract does not notice). Missing:
contract-vs-implementation continuous concordance (test-observation linkage
exists in the demo machinery but is not in the consumer path), and documented
re-audit cadence.

### G5 — vertical depth: payment arithmetic is one defect class

The payment vertical currently exercises integer split/transfer conservation.
Real payment domains need rounding policy, currency/precision handling,
refund/chargeback flows, idempotency, and multi-currency invariants. Missing:
a vertical coverage map — which payment defect classes are expressible in the
contract language today (division-free integer arithmetic yes; floating-point
money semantics need documented integer-cents discipline), and which need
spec-expressiveness work in mumei itself.

### G6 — consumer pilot evidence loop is fixture-only

The consumer pilot validated the audit machinery against vendored fixtures.
No real consumer repository has completed the full S1-S7 journey with findings
fed back. Missing: the first real-consumer execution of the full path
(presumably the audit-consumer-pilot program's next phase), with friction
logging as a first-class output.

### G7 — error recovery and abandonment paths undocumented

The golden path documents the happy path. Missing: what happens when review
rejects a candidate (blocked != rejected is documented, but the re-generation
loop is not), when baseline adoption hides a real defect (baseline governance),
when the user abandons mid-migration (partial adoption states).

## Prioritized implementation tasks (proposal)

1. **T1 (feeds G1, depends on round-2)**: document the iteration-2 outcome →
   migration-recommendation gate as a decision table once round-2 measurement
   completes — analysis only, no new machinery
2. **T2 (G2)**: decision-packet aggregation into the consumer artifact surface
   with risk-ordered review queue — machinery exists in scenarios, wiring only
3. **T3 (G3)**: evidence menu document — differential witness replay,
   mutation controls, test-observation concordance, each with cost/assurance
   trade-offs and explicit non-claims — analysis first, machinery second
4. **T4 (G5)**: payment vertical coverage map — defect-class expressiveness
   matrix against current contract language, identifying spec-expressiveness
   gaps for the mumei roadmap
5. **T5 (G4)**: contract-vs-host drift detection design — re-audit cadence and
   concordance surfacing in the post-adoption workflow
6. **T6 (G7)**: abandonment/rejection path documentation in the migration
   review runbook
7. **T7 (G6)**: real-consumer full-path execution — sequenced after T1-T3,
   owned by the consumer pilot program

## Honest limits

This analysis inventories machinery and documentation, not user outcomes. No
real user has completed the golden path; every gap assessment is producer-side
judgment pending consumer evidence (G6/T7). The iteration-2 measurement
program is the load-bearing evidence for T1 — its verdicts may reshape this
priority order.
