# Human decision packets for open real-migration rows (mumei-demo#543)

## What exists now

`scripts/generate_decision_packets.py` deterministically generates one machine-readable
decision packet (`scenarios/<lane>/decision_packets/<row>.json`) plus a short human-readable
Markdown review packet (`<row>.md`) for every open `needs_review` / `unformalized` row in the
three in-scope real migration lanes:

- `real_migration_easter3` — 1 open row (R2)
- `real_migration_ymd2ord` — 3 open rows (R7, R10, R11)
- `real_migration_payment_ledger` — 7 open rows (P1, P6, P7, L2, L3, L5, L6)

Each packet carries: the exact decision question, current status and rationale, digest-bound
references (requirement artifact, traceability artifact, validation evidence, finite host
observations, README/scenario documentation — sha256-pinned, fail-closed on mismatch),
the formalization state (`absent` for unformalized rows, `agent_proposed_unendorsed` for
needs_review rows), the canonical alternative set (accept / reject / narrow_domain / defer /
reformulate) with consequences, the evidence needed before adequacy could ever be claimed,
and the explicit state `pending_human_decision`.

`--check` mode fails on stale committed artifacts; regeneration is byte-deterministic
(tested). The fail-closed validator rejects digest mismatch, missing referenced artifacts,
fabricated human-decision surfaces (`decision_record`/`approval`/`signoff`/…), approval or
adequacy vocabulary in the status surface, malformed alternative sets, closed-row packets,
evidence-absence without an explicit absence reason, and coverage violations (omitted open
rows, fabricated packets for closed rows).

## What the packets do establish

- Every open row is enumerable exactly once, machine-checkably — a reviewer no longer needs
  to reconstruct scattered state by hand.
- Every reference a reviewer needs is digest-pinned at packet-generation time; drift is
  detected by `--check` and by validation, not by a human noticing.
- The decision space per row is explicit and uniform, with consequences stated up front.

## What the packets do not establish

- **No decision.** Nothing in any packet records or implies approval, rejection, adequacy,
  correctness, business suitability, semantic equivalence, or resolution. The only legal
  state is `pending_human_decision`. A packet existing is not evidence of review having
  happened.
- **No change to validation status.** Validation evidence edges are referenced, not
  re-interpreted; a packet neither weakens nor strengthens any validation status.
- **No business answer.** The open rows are business/policy questions (e.g. whether negative
  amounts are in-domain for payment-ledger P1). The packet prepares the question; it does
  not answer it.
- **No adequacy path shortcut.** `evidence_needed_before_adequacy` lists what is missing;
  the list existing does not bring any of it into existence. In particular, an externally
  inspectable human decision artifact is out of scope for this slice.
- Evidence absence is never zero: absent references carry explicit `absence_reason` text and
  the validator rejects absence markers without one. Absence of evidence is not evidence of
  absence of defects, nor of adequacy.

## Negative results / review notes

1. The validator's prohibited-vocabulary scan is deliberately scoped to the machine status
   surface (`state` and decision-shaped keys), not free text: rationale text legitimately
   contains words like "correct" when quoting source behavior. A whole-packet scan would
   produce false positives and teach reviewers to ignore the control.
2. Payment-ledger rows carry extra provenance fields (`decision`, `business_decision`) in
   `requirements.json`. These are deliberately **not** copied into packets: they contain
   agent-proposed framing that must not read as packet content. The rationale field is
   copied verbatim; reviewers can follow the digest-pinned requirement artifact for the rest.
3. `--check` staleness detection is byte-exact, so any regeneration after upstream artifact
   changes (validation evidence regeneration, README edits) requires re-running the
   generator. That is intentional: the digest pins are the point.
4. Duplicate-label confusion in validation references (primary `*_reqlinked.json` vs
   fallback) is avoided by preferring the primary when both exist; the fallback is only
   referenced when the primary is absent.
5. The lane set is a pinned, explicit list. A new real-migration lane is not automatically
   in scope — adding it is a deliberate act, which keeps coverage claims honest.

## Remaining limitations

- Packets are per-row; cross-row interactions (e.g. P1 domain narrowing affecting L-row
  evidence) are described in consequence text but not machine-linked.
- `evidence_needed_before_adequacy` is a fixed honest baseline, not row-specific; richer
  per-row evidence-gap analysis is future work.
- No consumer of these packets exists yet; this slice only produces and validates them.
