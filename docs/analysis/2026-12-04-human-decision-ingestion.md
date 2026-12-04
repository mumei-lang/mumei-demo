# Externally inspectable human-decision ingestion — design and boundaries (mumei-demo#560)

## What this is

The offline ingestion path that decides whether a pinned external decision
event carries a valid structured migration-row decision, plus the
application pipeline that consumes a validated decision through the same
refinement path proven in rehearsal — proven end-to-end on a COPY of the
easter3 lane with an explicitly synthetic fixture-recorded event.

## What GitHub-hosted evidence does and does not establish

Even a real, verified, content-bound GitHub comment by an authorized actor
establishes exactly one thing: **a business/domain decision by that person,
in that exact text, at that URL**. It never establishes approval,
correctness, production or business adequacy, semantic equivalence, or
proof. Offline validation verifies internal consistency, authorization
policy and digest binding — never the event's existence on GitHub; a pinned
retrieval record is producer-declared evidence about the event, classified
honestly, and CI never requires network.

## Authorization policy

`policy/authorized_decision_actors.json` pins `AkiraTamai` as the single
authorized decision actor — a decision-authority setting for this
repository's migration operations, NOT approval or correctness authority.
GitHub comment ability is not decision authority. Bot and agent accounts
(`*[bot]`, devin-shaped, agent-suffixed) are rejected even if accidentally
allowlisted. A Devin session message, commit authorship, or PR author
identity is never decision evidence.

## The safe comment format for a real decision

When a real decision is made, the authorized actor posts a comment
containing exactly one structured block:

```json
{
  "schema": "mumei-demo.human-decision-command/v0",
  "lane": "real_migration_easter3",
  "requirement_id": "R2",
  "decision": "accept",
  "rationale": "<why, at least 20 characters, as a domain decision>",
  "affected_rows": []
}
```

The comment/review body must be exactly this one JSON object — no natural
language around it, no Markdown fences, no extra keys. Because the whole
body is the command, the pinned body digest binds the decision content
exactly and no interpretation layer exists at all. The decision
remains a domain/business decision — it is not approval of correctness or
adequacy. The pinned record must then be retrieval-recorded with honest
provenance; live retrieval machinery is deliberately separate and offline
consumers never treat a copied API response as independent verification.

## Current state

No qualifying external decision event exists for any real row. The real
lanes are byte-untouched (digest-verified); easter3 R2 remains
`needs_review`. The end-to-end run uses `rehearsal/easter3-r2-human/
external-event.fixture.json` — explicitly synthetic, never posing as real.

## Evidence

- `proofs/human-decision-application/easter3-r2/application.json` — copied-lane
  application artifact; byte-stability is a same-environment determinism
  property, not cross-environment reproducibility

## Evidence-chain binding

Every application artifact digest-binds its inputs: the event record bytes,
the actor-policy bytes, the policy schema and authorized actors, and the
verifier binary path+digest — which policy revision authorized the actor is
always traceable from the evidence. `packet_binding` is machinery-derived
(the human never types digests) and labeled as such. `affected_rows` is part
of the human-authored body — the fixture carries `[]` because no cross-row
dependency basis is established, so cross-row verification is honestly
absent rather than invented. Application artifacts never write inside the
migration lanes, and the real-lane digest is re-verified after all writes.
