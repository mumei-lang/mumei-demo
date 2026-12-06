# Canonical layout spec — `mumei-demo.human-decision-command/v0`, `/v1`, `/v2`

Status: canonical. Registry-bound in `schemas/registry.json` (three entries,
one spec — per-version differences documented verbatim per the versioning
rules).

## 1. Artifact identity

The structured human decision command: a GitHub comment/review body that IS
the decision. The entire body must be exactly one JSON object of this schema
— no natural language around it, no Markdown fences, no line-oriented
extraction. Anything that is not exactly one well-formed command object is
not a decision at all; multiple decisions in one event are impossible by
construction.

## 2. Version differences (verbatim requirement)

- v0: exact keys `schema`, `lane`, `requirement_id`, `decision`, `rationale`,
  `affected_rows` — no more, no less
- v1: adds `domain_restriction` to the exact key set (narrow-domain decisions)
- v2: adds `revised_clauses` to the exact key set (reformulation decisions)
- all versions remain valid inputs; the exact-key discipline is per-version
  and any deviation fails closed

## 3. Field semantics

- because the whole body is the command, the pinned body digest binds the
  decision content exactly
- duplicate keys are rejected at parse time — parser-dependent last-wins
  ambiguity is never acceptable at this trust boundary
- even a fully valid human decision is a business/domain decision record —
  never approval, correctness, production or business adequacy, or
  semantic-equivalence evidence
- a Devin session message, commit authorship, or PR author identity is never
  decision evidence — only the exact external event pinned in the record

### Changelog

- 2026-12-06: initial canonical spec
