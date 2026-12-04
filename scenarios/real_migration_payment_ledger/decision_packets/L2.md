# Decision packet: real_migration_payment_ledger L2

**State:** `pending_human_decision` — this packet prepares review; it is not a decision.

## Decision question

Should the requirement 'overdraft legality: source balance never goes negative' (real_migration_payment_ledger row L2) be accepted, rejected, narrowed in domain, deferred, or reformulated?

## Current status and rationale

- status: `needs_review`
- rationale: THE core business question — host silently allows overdraft. This slice implements the preconditioned variant (source >= amount) as a deliberate refinement; whether overdraft should instead be legal-with-fee is a business decision the contract does not make.

## Formalization

- agent_proposed_unendorsed: an agent-proposed refinement exists but carries no human endorsement; see rationale and validation references

## Digest-bound references

- `validation_evidence`: `scenarios/real_migration_payment_ledger/spec_validation_current_reqlinked.json` sha256 `697a0f88aae6c427…`
- `requirement_artifact`: `scenarios/real_migration_payment_ledger/requirements.json` sha256 `ae862974c5659c41…`
- `traceability_artifact`: `scenarios/real_migration_payment_ledger/agent_traceability.json` sha256 `70a6c8866ba66ba5…`
- `source_scenario_documentation`: `scenarios/real_migration_payment_ledger/README.md` sha256 `1f542c9e451b35c8…`
- `scenario_definition`: `scenarios/real_migration_payment_ledger/scenario.json` sha256 `3aedbcfa13f371e7…`

## Alternatives

- **accept** — The requirement is adopted as written for the stated scope; the requirement's evidence edges keep their current validation status and the contract stands for the stated domain only.
- **reject** — The requirement is excluded; any clauses or validation evidence edges that depend on it must be re-scoped or dropped, and prior finite observations for it no longer constrain the contract.
- **narrow_domain** — The requirement is adopted only for a narrowed input domain; clauses and validation evidence must be re-derived for the narrowed domain, and out-of-domain behavior becomes explicitly out of scope rather than covered.
- **defer** — The row stays open; no adoption, adequacy, or coverage claim may be made for this requirement, and dependent evidence edges remain in their current pending state.
- **reformulate** — The requirement text is rewritten; existing clauses and evidence edges must be re-bound to the reformulated text, and prior validation evidence does not carry over without re-validation.

## Evidence needed before adequacy could be claimed

- an externally inspectable human decision artifact recording accept/reject/narrow-domain/defer/reformulate for this row
- for unformalized rows: a formalization or an explicit human decision not to formalize
- for needs_review rows: human review of the agent-proposed refinement against intended business policy

## Boundary

This packet prepares human review only. It does not record or imply approval, rejection, adequacy, correctness, business suitability, semantic equivalence, or resolution. Validation status of any evidence edge is unchanged by the existence of this packet.
