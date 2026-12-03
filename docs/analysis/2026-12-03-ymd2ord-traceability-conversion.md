# ymd2ord agent traceability conversion (mumei-demo#491)

## What changed

`scenarios/real_migration_ymd2ord/agent_traceability.json` is a hand-authored,
reviewer-curated `mumei-agent.requirement-traceability/v1` artifact converted
from the demo-local `requirements.json` rows. It is wired into
`scripts/agent_spec_quality_ymd2ord.py` so the additive agent specification-quality
evidence now connects contract fidelity and per-requirement validation to real
traceability instead of reporting traceability as absent.

## Deliberate conversions

- Requirement ids `R1`..`R11` became `REQ-R1`..`REQ-R11` — the agent schema
  mandates the `REQ-` prefix (`^REQ-[A-Za-z0-9]...`). The mapping is 1:1 and
  order-preserving.
- Demo-local row statuses were carried over unchanged: `formalized`,
  `assumed`, `unformalized`, `rejected`, `needs_review` exist in both
  vocabularies. No status was strengthened or weakened in conversion —
  honest gaps (R7/R10 unformalized, R9 rejected, R11 needs_review) survive
  verbatim.
- Clause links were hand-selected by the reviewer against `ymd2ord.mm`.
  R8 (purity) is formalized in review prose but has no requires/ensures
  clause representation, so it deliberately carries no link — the
  per-requirement roll-up honestly reports `not_established` for it.
- Approval states: rows the reviewer curated carry `approved` with an actor
  naming the review record (`requirements.json`); R11 stays `unreviewed`.
  The artifact records approval as data — it does not grant it.

## Effect on evidence

Before: contract fidelity was `needs_review` because traceability was absent.
After: fidelity is still `needs_review`, but now for the evidenced reason —
genuinely unformalized requirements REQ-R7/REQ-R10 — with per-requirement
validation live (R2..R6 roll up `valid` on solver-positive atoms). This is
the honest state: the conversion connects evidence, it does not inflate it.

## Boundaries preserved

- The valid-month host/adequacy gap is untouched — traceability says nothing
  about host semantic equivalence.
- The demo-local semantic mutation matrix remains the golden-path acceptance
  control; agent operator mutations stay additive.
- Fidelity evidence is contract-strength evidence only — never approval,
  host equivalence, or business adequacy. Consumer validation in
  `verify_ymd2ord_evidence.py` now fails closed on non-curated provenance
  and on clause links targeting absent atoms.
