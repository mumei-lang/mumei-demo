# Decision packet: real_migration_ymd2ord R11

**State:** `pending_human_decision` — this packet prepares review; it is not a decision.

## Decision question

Should the requirement 'negative years and years outside datetime range are either supported epoch arithmetic or outside the contract' (real_migration_ymd2ord row R11) be accepted, rejected, narrowed in domain, deferred, or reformulated?

## Current status and rationale

- status: `needs_review`
- rationale: The first slice deliberately bounds years to 1970..9999. Pre-epoch dates inside that range are covered; years before 1970 are outside the contract pending domain review.

## Formalization

- agent_proposed_unendorsed: an agent-proposed refinement exists but carries no human endorsement; see rationale and validation references

## Digest-bound references

- `validation_evidence`: `scenarios/real_migration_ymd2ord/spec_validation_after_epoch_refinement_reqlinked.json` sha256 `d441d2d89f4be5a0…`
- `requirement_artifact`: `scenarios/real_migration_ymd2ord/requirements.json` sha256 `27ff84f7ac0ab1dd…`
- `traceability_artifact`: `scenarios/real_migration_ymd2ord/agent_traceability.json` sha256 `9b71c9b8af1eef38…`
- `source_scenario_documentation`: `scenarios/real_migration_ymd2ord/README.md` sha256 `375d44d7798cc6cd…`
- `scenario_definition`: `scenarios/real_migration_ymd2ord/scenario.json` sha256 `31e165d9f03ab9a7…`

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
