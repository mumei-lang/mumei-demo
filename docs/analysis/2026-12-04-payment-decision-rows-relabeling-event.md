# Payment-ledger decision-rows relabeling event — 2026-12-04

## What this is

A documented correction event for `scenarios/real_migration_payment_ledger/requirements.json`,
implementing [mumei-demo#529](https://github.com/mumei-lang/mumei-demo/issues/529) following the
F4 finding of [the provenance-claim inflation audit](2026-12-04-provenance-claim-inflation-audit.md).
This is not silent history rewriting: the before/after wording, the audit citation, and the
digest re-pinning are all recorded here.

## What was wrong

`requirements[0]` (P1) asserted:

> `"decision": "reviewer business decision: negative amounts (flow reversal) are outside the contract domain, not errors"`

No recorded human review exists for any content in this lane — the same audit chain as
#523/#524 established that agent-generated fixtures cannot carry reviewer attributions.
The row attributed a business judgment to a reviewer who never recorded one.

## What changed

Exactly one row, P1:

- `decision` relabeled to agent-proposed, unendorsed, pending human decision — matching the
  honest `OPEN` pattern already present in P6/P7/L2/L6 of the same file
- `business_decision` added: `OPEN — agent-proposed exclusion formalized, adequacy pending human decision`
- `status` changed `formalized` → `needs_review`: the file's own vocabulary treats rows whose
  business adequacy is undecided as `needs_review` even when the formalization exists in the
  contract (P7 is the template — "truncation formalized as host-faithful, not endorsed").
  P1's exclusion of negative amounts is a business-policy question of exactly that shape:
  flow reversal is a legitimate payment concept the contract does not model.

Nothing else: no other decision rows carry reviewer attributions (audited), no spec text,
solver evidence, atom validation statuses, or mutation controls were touched. The clause
linkage in the traceability artifact is unchanged — the contract really does pin the
non-negative domain. What changed is only the provenance and openness of the business judgment.

## What this does not decide

Whether negative amounts (flow reversal) SHOULD be inside the contract domain is a business
decision this event does not make. No policy was decided mathematically. Approval may be
upgraded only through a recorded human review event in a separate explicit slice.

## Synchronization

- `agent_traceability.json` REQ-P1 status mirrored to `needs_review` (mirror divergence is an
  integrity failure in the consumer boundary, so the mirror updated in the same event)
- requirement-linked validation artifacts regenerated with the reproducible generator
- evidence-pack digests re-pinned for all changed artifacts — re-pinning after edit is
  mandatory because leaving a stale pin would itself be tampering
