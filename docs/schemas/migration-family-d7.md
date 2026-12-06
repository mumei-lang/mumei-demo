# Canonical layout spec — migration machinery family

Status: canonical. Registry-bound in `schemas/registry.json`. One document
binding `mumei-demo.migration-trust-report/v0`,
`mumei-demo.migration-review-queue/v0`, `mumei-demo.migration-plan/v1`,
`mumei-demo.payment-readiness/v0`, `mumei-demo.intent-traceability/v0`.

## 1. Artifact identities and verified layout facts

### migration-trust-report/v0

Written by `scripts/build_migration_trust_report.py` (key `schema_version`).
Keys: `schema_version`, `report_only` (exactly true), `ok`,
`taxonomy_problems`, `lanes`, `producer_declared_accepted`,
`trust_boundary`. The trust boundary verbatim: "migration trust reporting is
additive and report-only — it never replaces the readiness validators or the
consumer-pilot re-checks, and it never establishes approval, correctness,
production or business adequacy, or host semantic equivalence. Cryptographic
chain integrity and semantic chain correctness are different things: digest
edges establish which bytes the evidence is about; the semantic edge class
caps what those bytes can mean. Finite observations stay finite;
producer-declared verdicts stay producer-declared; assumed correspondences
stay assumed without an explicit recorded consumer opt-in."

### migration-review-queue/v0

Written by `scripts/generate_migration_review_queue.py`. Keys: `schema`,
`boundary`, `tiers`, `candidates`, `counts`, `batches`, `batching_contract`.
Boundary verbatim: "heuristic metadata ordering + ordering-aid delta views —
never correctness, adequacy, defect-detection, approval, or
semantic-equivalence evidence; delta review never replaces full-text review,
the full clause text is always carried verbatim". Tiers 1-4 verbatim:
blockers present / substantive contract shape / vacuity-shaped heuristic /
operational error — never reviewable intent. Candidate rows carry
`function_name`, `execution_state`, `risk_tier`, `risk_tier_reason`.

### migration-plan/v1

Migration plan artifact inside the CI evidence pack
(`scripts/build_ci_evidence_pack.py`, MIGRATION_PLAN_SCHEMA).

### payment-readiness/v0

Written by `scripts/generate_payment_readiness_report.py` for lane exactly
`real_migration_payment_ledger`. Same layout contract as
`migration-readiness/v0` (q.v.): `semantic_equivalence` verbatim constant
"not_established — finite observations never upgrade to semantic
equivalence"; readiness degrades through `not_established`/`not_ready` with
`input_problems`, never fabrication.

### intent-traceability/v0

Written by `scripts/build_intent_traceability.py`. Keys: `schema`, `status`,
`lane`, `boundary`, `inputs` (digest-bound), `rows`,
`unformalized_remainder` (`open_rows`, `count`, `by_classification`, note).
Missing lane or input problems degrade to `status` exactly `not_established`
with problems — never partial rows presented as complete.

## 2. Changelog

- 2026-12-06: initial binding — schema registry batch D.
