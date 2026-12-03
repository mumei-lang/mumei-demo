# "Reviewed contract" wording relabeling event — 2026-12-04

## What this is

A documented correction event implementing [mumei-demo#528](https://github.com/mumei-lang/mumei-demo/issues/528)
following finding F3 (and the parent-review scope extension covering consumer-facing evidence
artifacts) of [the provenance-claim inflation audit](2026-12-04-provenance-claim-inflation-audit.md).
Not silent history rewriting: the before/after wording, audit citation, synchronization, and
digest re-pinning are recorded here.

## What was wrong

`reviewed` / `the reviewed contract` / `reviewed non-vacuous contract` pervaded consumer-facing
surfaces of all three migration lanes — scenario descriptions, step names, narratives, result
messages, success criteria, harness-contract intents, READMEs — plus consumer-facing evidence
artifacts: `requirements.json` `evidence_boundary` (`The reviewed .mm...`) and rationale texts,
traceability rationales, `mutation_controls.json` boundaries, spec-validation notes, pack
`producer_metadata_note`s, the `finite_observation_outside_reviewed_contract` edge label, and the
`reviewed_contract` pack artifact id. No recorded human review exists for any of these lanes;
`reviewed` implies a human judgment that never occurred.

## What changed — wording only, exact-match byte-minimal edits

- `reviewed` attribution dropped or replaced with `agent-drafted` — the honest provenance —
  across all three lanes' `scenario.json` surfaces, READMEs, requirements/traceability rationales,
  mutation-control and spec-validation boundary notes, and pack producer notes
- edge label `finite_observation_outside_reviewed_contract` → `finite_observation_outside_contract_domain`:
  machine classification vocabulary equally implies review and is corrected in the same event
- pack artifact id `reviewed_contract` → `verified_contract` in all three lanes: `verified` is
  machine-established (mumei verify accepts the contract, externally reproducible) — the id now
  states only what is evidenced. Consumer-pilot vendored copies are frozen historical snapshots;
  re-vendoring is a separate consumer-lane slice as before
- checker scripts and test names updated to the same vocabulary

## What was preserved exactly

- machine-established qualities: `verified`, `non-vacuous`, solver evidence, validation statuses,
  mutation controls, requirement statuses, approval states — none weakened, none strengthened
- honest historical records: `previous_attribution`/`previous_kind` inside relabeling events,
  `needs_review`/`unreviewed` vocabulary, negative usages ("no reviewed end-to-end fixture"
  describing what was absent) — none of these claim a review happened
- approval remains unreviewed everywhere; nothing here upgrades or downgrades evidence

## Synchronization (same event, mandatory)

- requirement-linked validation artifacts regenerated with the reproducible generator
  (ymd2ord traceability rationale bytes changed, which reqlinked input digests pin)
- all evidence-pack artifact digests re-pinned across the three lanes — editing pinned artifacts
  without re-pinning would itself be tampering
- regression scan test: no unqualified `reviewed` survives in any lane artifact outside honest
  negative/historical usages

## Amendments from review (same event)

Two further inflated phrases were caught in review and corrected within this event:

- payment `requirements.json` `evidence_boundary` claimed business rules "are human decisions
  recorded here" — they are not: the rows are agent-proposed and OPEN. Corrected to "open business
  questions explicitly recorded as open/pending here — no recorded human decision exists"
- ymd2ord `epoch_ordinal_refinement_review.json` cited "reviewed ordinal arithmetic" — the
  arithmetic is correct and machine-recheckable but no review recorded it. Corrected to
  "independently recheckable ordinal arithmetic"

The first correction also exposed a design flaw in this event's own regression scan: line-level
honest-usage exclusion would miss inflation hiding beside honest vocabulary on the same line
(the refinement-review line legitimately contains "unreviewed"). The scan now strips honest
phrases before flagging any surviving "reviewed" — the corrected scan verifies no other instance
hides this way across the three lanes.
