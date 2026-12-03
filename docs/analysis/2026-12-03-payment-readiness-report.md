# Payment-ledger readiness report — 2026-12-03

[mumei-demo#539](https://github.com/mumei-lang/mumei-demo/issues/539): producer-side
packaging of the payment-ledger lane's existing evidence into a deterministic,
machine-readable readiness report. No LLM execution, no approval fabrication.

## What was added

- `scripts/generate_payment_readiness_report.py` — deterministic generator with
  `--check` byte-reproduction mode. Every consumed artifact is digest-bound;
  missing/unparseable inputs fail closed as `not_established`, and digest-chain
  staleness (refinement candidates derived from different validation bytes than
  the ones packaged, or traceability drift against the reqlinked provenance pin)
  fails closed as `not_ready`
- `scenarios/real_migration_payment_ledger/readiness_report.json` — the committed
  artifact, registered in the lane evidence pack as `content_identity`

## Honest reading

`ready_for_human_review` means exactly this: all required evidence inputs resolve
digest-exact, the cross-artifact digest chain is consistent, and every one of the
18 atomic requirements carries an explicit classification. It is reviewer-ready
packaging — never approval, correctness, production adequacy, or business adequacy.

The open business decisions stay open and visible: P6 remainder ownership, P7
rounding policy, L2 overdraft legality, L6 fee treatment (plus P1 domain
restriction and the unformalized L3/L5) — seven items a reviewer must decide.
The report enumerates them precisely so they cannot be laundered into adequacy.

Finite host observations are reported as bounded evidence with an explicit note
that they never upgrade to semantic equivalence; `semantic_equivalence` is
`not_established`. Mutation and refinement-candidate evidence is reported where
present with its own caveats; absence would read `not_established`, never coverage.

## Boundaries

No spec edits, no approval-state changes, no warning suppression, no cosmetic
cleanup. Consumer-pilot validation of this artifact is a follow-up after the
shape stabilizes.

## Review-driven hardening (2026-12-04)

Parent review drove four corrections, all now enforced by tests:

1. Business-decision text is mirrored (`decision`/`business_decision`/`rationale`), never dropped — P6/P7/L2/L6 carry non-null `business_decision` pinned in tests.
2. `unformalized` rows (L3/L5) are modeling limitations of the bounded domain, not business decisions — they are reported under `unformalized_modeling_limitations`, separately from `open_business_decisions`.
3. Digest-pin chain checks fail closed on missing/malformed pins, not just mismatches.
4. Mutation evidence surfaces sensitivity counts (7 total / 5 rejecting / 2 insensitive) and the accepted-control caution (M2/M7 are INSENSITIVE observations, never correctness evidence).

Independent review added two more:

5. Traceability coverage is reviewer-visible: per-requirement linked-clause counts, atom/clause-type references, and a by-status summary. The facts are uncomfortable and stay visible: open rows REQ-P6/P7/L6 and unformalized REQ-L3/L5 have ZERO linked clauses (only REQ-L2 among open rows has one). Coverage is a structural fact, never approval or correctness.
6. The requirements→traceability root link is now digest-pinned (`provenance.requirements_sha256` in the traceability artifact) plus a fail-closed structural cross-check (id set, status, text agreement; rejected out-of-scope rows legitimately absent from traceability). The pin addition cascaded honestly through reqlinked regeneration, refinement-candidates regeneration, and pack re-pins — each step byte-minimal and reproduction-checked.

Mutation rows with inconsistent expected/sensitivity pairs would surface under `inconsistent_control_ids`; the current data has none, and the empty state is pinned rather than silently passed.
