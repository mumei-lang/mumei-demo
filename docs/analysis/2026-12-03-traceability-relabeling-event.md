# Traceability relabeling event — explicit provenance correction

Date: 2026-12-03. Implementation record for mumei-demo#525, dependent on
mumei-agent#1548/#1549 (honest provenance vocabulary).

## What happened and why

The [provenance audit](2026-12-03-traceability-approval-provenance-audit.md)
(mumei-demo#523/#524) established that the real migration lanes' traceability
artifacts were agent-authored fixture data carrying fabricated human-review
provenance: `approved` states, `human reviewer (...)` actor strings, and
`reviewer-curated` kind labels, with no recorded human review event anywhere
in git/PR history. This document is the explicit record of the correction —
it exists precisely so the relabeling is never silent history rewriting.

## What changed

All three lanes plus the ymd2ord before-reconstruction artifact:

- `provenance.kind` → `agent_authored_fixture` (the honest vocabulary added in
  mumei-agent#1549); notes rewritten to state automation authorship plainly;
  each artifact carries a `relabeling_event` block naming this audit trail and
  the previous kind
- 31 per-requirement `approved` approval states → `unreviewed` across the
  three lanes (easter3: 11, payment/ledger: 10, ymd2ord: 10); fictitious
  `human reviewer` actor strings removed, never replaced with fabricated
  substitutes. The ymd2ord before-reconstruction already carried honest
  `unreviewed` states
- requirement statuses, clause linkage, and all other row content preserved
  byte-identical — preserved WITHOUT re-evaluation in this event: structural
  consistency does not establish usefulness or adequacy, which remains
  unreviewed; only the provenance claim was corrected
- requirement-linked validation artifacts (`*_reqlinked.json`) regenerated
  with the reproducible generator from unchanged pinned spec bytes — solver
  and deterministic evidence freshly recomputed, never hand-edited; the
  roll-up entries now mirror honest `unreviewed` approval states
- all evidence-pack digests re-pinned honestly; pack metadata notes updated
- `verify_ymd2ord_evidence.py` provenance pins updated to the honest
  vocabulary; the retrospective-reconstruction disclosure check now keys on
  the note text since the pinned kind vocabulary no longer carries a
  reconstruction-specific kind
- synchronized in the same event (audit F2 — a partial relabel would leave a
  vocabulary split): pack artifact ids/roles (`reviewer_curated_traceability`
  → `agent_fixture_traceability` in payment/ymd2ord), pack
  producer_note/producer_metadata_note echoes in all three lanes, the
  reqlinked validation provenance mirror (the generator now threads the
  traceability artifact's own declared kind instead of hardcoding it), and
  README echoes
- deliberately NOT in this diff, split into their own issues: scenario/README
  `reviewed contract` wording (#528), payment requirements decision rows
  (#529), refinement reconstruction attribution strings (#530)
- no solver evidence, atom validation statuses, mutation controls, or spec
  text touched

## What did not change and why

- The evidence matrix classification stays `producer_declared` — correct
  before and after; the matrix never treated these as independent evidence
- Consumer-pilot validation treats approval states as mirrored
  producer-declared metadata — unchanged semantics; a consumer-side
  re-vendor plus vocabulary update is a separate consumer-lane slice
- Approval upgrade path: if a human reviewer performs a recorded review
  (e.g. a GitHub PR review), approval states may be upgraded only through
  that recorded event, carrying a `review_reference`, in a separate explicit
  slice — exactly the path the audit recommended

## Honest impact statement

These artifacts now say less than they did before, and that is the correction.
Nothing downstream may treat `unreviewed` fixture rows as approved, adequate,
or correct — but nothing honest ever could, since the approval never existed.
