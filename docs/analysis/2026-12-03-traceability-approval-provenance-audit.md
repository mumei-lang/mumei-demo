# Traceability approval provenance audit — real migration lanes

Date: 2026-12-03. Analysis-only audit (mumei-demo#523); no artifact bytes changed.

## Question

The `agent_traceability.json` artifacts in all three real migration lanes declare
provenance `reviewer-curated` with notes like "hand-authored by the human reviewer",
and most rows carry `approval.state = approved` with actor strings such as
`human reviewer (...)`. Is that externally verifiable human approval, or
agent-generated fixture data with overstated provenance?

## Method

Git/PR provenance inspection of every traceability artifact and its curated
source (`requirements.json`): commit authorship, PR authorship chain, review
records, merge actors, and timing. No artifact content was altered.

## Findings per lane

| lane | artifact introduced by | human PR reviews | merged by | creation-to-merge |
|---|---|---|---|---|
| ymd2ord | PR #492, authored by a Devin session | none | `devin-ai-integration[bot]` | 7 min |
| ymd2ord refinement rows | PR #497, same chain | none | `devin-ai-integration[bot]` | 13 min |
| easter3 | PR #517, authored by a Devin session | none | `devin-ai-integration[bot]` | 11 min |
| payment/ledger | PR #499, authored by a Devin session | none | `devin-ai-integration[bot]` | 8 min |

- No pull request that introduced or modified any traceability artifact has
  **any** human review record (GitHub reviews API returns empty for all four).
  The only commenter is `devin-ai-integration[bot]`.
- All four PRs were authored end-to-end by Devin sessions in the roadmap
  automation chain (PR bodies link the authoring sessions) and merged by the
  automation bot within minutes, under the user's standing pre-approved
  auto-merge instruction — not after per-artifact human review.
- The easter3 artifact is directly verifiable as agent-authored: the session
  that wrote it is part of this automation chain, and its "reviewer" actor
  string `human reviewer (easter3 traceability curation 2026-12-03)` refers to
  no human review event that exists in any record.
- The underlying `requirements.json` rows — the claimed curation source — are
  themselves fixture files authored in the same automation chain. Their
  approval states are fixture data, not records of review events.
- Commit author identity is not evidence either way: Devin sessions commit
  under the user's linked git identity, so `AkiraTamai`/`Tamai Akira`
  authorship cannot distinguish human from agent authorship. Only PR review
  records could, and they are uniformly absent.

## Verdict

**The `approved` states and `human reviewer` actor strings are agent-generated
fixture data with overstated provenance, not externally verifiable human
approval.** The provenance notes ("hand-authored by the human reviewer") are
factually incorrect: no human reviewer authored or reviewed these rows in any
recorded event. The correct honest classification is producer-declared example
data authored by agent sessions — useful as pipeline fixtures, but the
human-review framing is fabricated provenance.

## Impact assessment — what this did and did not contaminate

What held (the evidence boundaries worked as designed):

- **Evidence completeness matrix** classifies traceability as
  `producer_declared` throughout — never escalated to independent evidence.
  The matrix verdicts need no correction.
- **Consumer-pilot structural validation** treats approval states as mirrored
  producer-declared metadata, never consumer-established approval — the
  consumer boundary held. Its `reviewer-curated` provenance requirement is a
  structural form check, not a substance check; that remains true and is now
  known to be weaker than the label implies.
- **Validation roll-up**: the roll-up itself depends on atom validation
  statuses, not approval states — roll-up semantics unaffected.

What is affected:

- **Reader-facing honesty**: anyone reading the artifacts sees `approved` by a
  `human reviewer` — a claim of human judgment that never happened. In an
  honesty-first evidence chain this is the exact fabrication shape the system
  exists to prevent, here present in producer fixtures.
- **mumei-agent#1543 draft-loop admission**: these lanes' artifacts would be
  *refused* by the loop (approval not `unreviewed`) — operationally correct
  behavior, but it means the fabricated approvals have real control-flow
  consequences downstream, blocking legitimate draft iteration.
- **Future consumers**: any lane or tool that ever keys automation on
  `approved` would inherit fabricated authority. The longer the labels persist,
  the more they read as established fact.

## What the approval states should honestly be

The rows were never human-reviewed, so `approved` is not justified by any
evidence. Two honest options:

1. **`unreviewed` everywhere** — accurate but lossy: the rows *were* curated
   with real care (verbatim clause linkage, status mirroring, negative
   controls), just by an agent rather than a human.
2. **provenance-qualified fixture labeling** — extend the vocabulary so the
   curation effort is honestly described: provenance kind such as
   `agent-authored fixture, human review pending`, actor naming the authoring
   session rather than a fictitious human, approval uniformly `unreviewed`
   until a recorded human review event exists.

Option 2 is recommended: it preserves the honest description of the curation
work while removing the fabricated human-approval claim. Either way, the
transition must be explicit and documented — never a silent downgrade.

## Recommended remediation slices

1. **mumei-agent schema/vocabulary slice**: extend the traceability provenance
   vocabulary with an agent-authored-fixture kind (or a `curator` field
   distinguishing human/agent curation), keeping `reviewer-curated` reserved
   for artifacts with a recorded human review event. Consumer-pilot's
   structural validation should accept both kinds but never treat either as
   approval evidence (already true).
2. **mumei-demo remediation slice** (after slice 1): re-label all three lanes'
   artifacts — approval states to `unreviewed`, actor strings to name the
   actual authoring automation, provenance notes corrected — with digests
   honestly re-pinned and this audit cited as the evidence trail. Explicitly
   not silent: the change is itself evidence.
3. **Human re-review path**: if the user actually reviews the rows, that
   review should be a recorded event (e.g. a GitHub PR review), after which
   `approved` states become externally verifiable for the first time. The
   remediation slice should make this upgrade path easy, because the curated
   content itself appears technically sound — it is the provenance label, not
   the rows, that is dishonest.
4. **Consumer-pilot documentation slice**: pin in the lane harnesses that
   approval-state mirroring is producer-declared metadata regardless of
   provenance kind, so the structural rule's meaning stays exact after the
   vocabulary extension.

No implementation is included in this analysis slice, per issue scope.
