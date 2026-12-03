# Provenance-claim inflation audit — real migration evidence packs (mumei-demo#526)

Date: 2026-12-04. Analysis-only: no artifact bytes or digests were changed in
this slice. Scope: easter3, payment-ledger and ymd2ord evidence packs —
requirements artifacts, traceability, validation artifacts, refinement
artifacts, pack metadata, scenario wiring, READMEs and consumer-facing notes.
Trigger: mumei-demo#523/#524 established that the traceability `approved` /
`human reviewer` rows are agent-generated fixture data, not externally
verifiable human approval. This audit checks how far the same self-report
inflation propagates beyond the files #525 is relabeling.

Every claim below is classified as one of: **externally verifiable** (a consumer
can check it against pinned bytes or reruns), **producer-declared** (honest
self-report, structurally unverifiable but disclosed), **agent-generated
fixture** (produced by the agent, labeled as something stronger), or
**misleading** (false or unreadable-in-fact regardless of intent).

## F1 — `human reviewer` approval actors: agent-generated fixture (known, in flight)

`scenarios/real_migration_*/agent_traceability.json` —
`requirements[*].approval.state: approved` with
`approval.actor: "human reviewer (...)"` in all three lanes (11 of 12 rows
easter3, 10 of 14 payment-ledger, 10 of 11 ymd2ord). Per the #523/#524 audit these are
agent-generated. Remediation in flight: #525 relabels the traceability
artifacts. Not re-scored here, but see F2/F3: the inflation does not end at
those files.

## F2 — `reviewer-curated` echoes propagate beyond #525's scope (high impact)

`provenance.kind: reviewer-curated` and notes claiming the rows were
"hand-authored by the (human) reviewer" appear in all three
`agent_traceability.json` files. The ymd2ord note is the strongest single
overclaim in the chain —
`scenarios/real_migration_ymd2ord/agent_traceability.json` `provenance.note`:
"hand-authored by the human reviewer of the ymd2ord slice. **No LLM or mined
candidate contributed to link selection**" — a provenance claim that is
false-in-fact for an agent-generated artifact.

The same phrase is echoed by files #525 does not relabel:

- `scenarios/real_migration_payment_ledger/evidence/pack.json` `artifacts[5]`
  (`id: curated_traceability`, `role: reviewer_curated_traceability`,
  `producer_note: "Reviewer-curated requirement linkage..."`)
- `scenarios/real_migration_ymd2ord/evidence/pack.json` `artifacts[7]`
  (`id`/`role` `reviewer_curated_traceability`, note "Current reviewer-curated
  requirement-to-clause linkage")
- `scenarios/real_migration_easter3/evidence/pack.json` `artifacts[6]`
  (`producer_metadata_note: "reviewer-curated linkage — producer-declared..."`)
- `scenarios/real_migration_*/spec_validation_*_reqlinked.json`
  `validation_provenance.inputs.traceability.kind: reviewer-curated` (mirrored
  input label, all three lanes) and the pack `producer_metadata_note` for the
  reqlinked entries ("with reviewer-curated requirement traceability")
- `scenarios/real_migration_payment_ledger/README.md` line 18
  ("reviewer-curated clause links")

Classification: agent-generated fixture labeled as human curation. The pack
notes do carry producer-declared disclaimers, but the vocabulary itself still
asserts a reviewer. **When #525 relabels the traceability inputs, every echo
above becomes a stale reference to a vocabulary that no longer exists** — and
the reqlinked artifacts pin the traceability input by digest, so relabeling
also invalidates their provenance input pins until regeneration (the
reproducible generator exists for exactly this). The relabeling event therefore
needs a synchronized echo re-pin, not just the traceability edits.

## F3 — "reviewed contract" is consumer-facing scenario wording (high impact)

`reviewed non-vacuous contract` / `the reviewed contract` pervades the
consumer-visible scenario surfaces of all three lanes:

- `scenarios/real_migration_easter3/scenario.json` — `description`,
  `intent_fidelity.success_criteria[0]`, `l1_z3.steps[0].name` ("Verify the
  reviewed non-vacuous contract"), `narrative.before/after`, `result_message`
- `scenarios/real_migration_payment_ledger/scenario.json` — same fields, plus
  `harness_contract.intent`
- `scenarios/real_migration_ymd2ord/scenario.json` — same fields, plus
  `narrative.intro[0]`
- `scenarios/real_migration_easter3/README.md` line 20,
  `scenarios/real_migration_payment_ledger/README.md` line 11,
  `scenarios/real_migration_ymd2ord/README.md` lines 5, 7, 11, 33 ("the reviewed
  contract" throughout — the heaviest single consumer-facing instance)

Classification: agent-generated fixture wording. "Reviewed" implies a human
judgment that never occurred; the contracts are agent-drafted. This is not
harmless illustrative labeling: these strings are what a consumer reads first,
and they frame every artifact beneath them. The honest qualities are already
present in the same artifacts (non-vacuous is machine-checked; verified is
externally verifiable) — the inflation is confined to the single word
"reviewed" and its variants. #525 is traceability-scoped and does not cover
these surfaces.

## F4 — payment-ledger `requirements.json` asserts reviewer business decisions (high impact)

`scenarios/real_migration_payment_ledger/requirements.json` —
`requirements[0].decision: "reviewer business decision: negative amounts (flow
reversal) are outside the contract domain, not errors"`. This is not in any
`agent_traceability.json`, so it is outside #525's scope entirely. Same class
as F1: an agent-generated fixture asserting a human business decision. Note
the contrast inside the same file — `requirements[6].business_decision:
"OPEN — truncation formalized as host-faithful, not endorsed"` is honest
labeling: open, unendorsed, explicitly undecided. The file therefore already
contains the correct pattern for the rows that overclaim.

## F5 — refinement-review generator attribution (medium impact)

`scenarios/real_migration_ymd2ord/epoch_ordinal_refinement_review.json` —
`generator: "retrospective reviewer reconstruction for mumei-demo#495"`; same
string in `agent_traceability_before_epoch_refinement.json`
`revision.generator` and `provenance.kind:
reviewer-curated-retrospective-reconstruction`. The reconstruction was
agent-generated; "reviewer" attribution is inflated. The artifact's own
`evidence_boundary` is otherwise honest ("Artifact creation is not approval;
entries remain unreviewed unless a human decision is explicitly recorded") —
but that conditional is exactly the laundering vector once `approved` fixture
rows exist beside it: a reader can take the fixture rows as the "explicitly
recorded human decision" the boundary text contemplates.

## F6 — before-validation note: disclosed reconstruction, confusing contemporaneity phrase (low impact)

`scenarios/real_migration_ymd2ord/spec_validation_before_epoch_refinement.json`
`validation_provenance` — kind `historical_reconstruction` with a careful note:
"This is not the byte-original historical artifact and no approval state is
retroactively asserted." That disclosure is correct and should be the template
for the relabeling work. One phrase is confusing though: "the validation run
itself is contemporaneous" — contemporaneous with the reconstruction, not with
the original before-spec, which no longer exists. A consumer skimming the note
can misread it as contemporaneous historical evidence. Wording fix only; the
kind label itself is honest.

## F7 — non-resolvable evidence reference (low impact, permanent)

Same file: `spec_source.path: /tmp/ymdwork/ymd2ord_before_reconstruction.mm` —
a machine-absolute scratch path, committed as the input reference of a pinned
artifact. Not claim inflation but evidence-integrity degradation: the reference
is non-portable and non-resolvable by construction (the bytes were never
retained — see `2026-12-04-requirement-linked-validation-regeneration.md`).
Nothing can be re-pinned honestly; document-only.

## Claims audited and found honest

For contrast, these recurring claims were checked and classified as honest:

- `validation_provenance.kind: contemporaneous` on the current-validation
  artifacts — producer-declared. The claim is unverifiable-by-construction
  after the fact (no external timestamp witness), which is exactly how
  consumer-pilot treats it (`producer_declared` independence in the
  completeness matrix). Not inflation; noted for the witnessing thread.
- Pack boundary blocks (`producer_boundary`, `consumer_recheck_boundary`,
  `never_established`) — externally consistent with the artifact contents;
  wording caps rather than inflates.
- `payment-ledger/mutation_controls.json` notes — the ACCEPTED/REJECTED
  controls describe verification-invisibility honestly ("a weaker contract
  still verifies" and strengthening review is a "human/mutation-matrix
  discipline, not something the verifier evidences").
- `spec_validation` adequacy blocks — uniformly cap mathematical verification
  below host-domain adequacy.
- `epoch_ordinal_refinement_review.json` `validation_transitions.trust_boundary`
  — internal-consistency-only framing is accurate.

## Recommended follow-ups, prioritized by evidence-chain impact

1. **Synchronized echo re-pin for the #525 relabeling** (new slice, depends on
   #525): when traceability artifacts are relabeled, update in the same event —
   pack `producer_note`/`producer_metadata_note`/`role` strings referencing
   `reviewer-curated` in all three packs, README mentions, and regenerate the
   reqlinked validation artifacts with the reproducible generator (their
   provenance input digests and mirrored `kind` labels otherwise pin a
   superseded vocabulary). Partial relabeling is worse than none: it leaves the
   chain referring to two vocabularies for the same input.
2. **Scenario/README "reviewed contract" relabeling** (new issue): replace
   "reviewed" with the honest quality already machine-checked — e.g.
   "agent-drafted non-vacuous contract, verified" — across the three
   scenario.json files and three READMEs. Consumer-facing, so worth its own
   review pass.
3. **payment-ledger `requirements.json` decision-row relabeling** (new issue or
   fold into #525 scope explicitly): `requirements[0].decision` and any
   reviewer-attributed decision rows should mirror the honest pattern already
   in the same file (`OPEN — ... not endorsed`) or be re-attributed as
   agent-proposed pending human decision. Not covered by #525 as written.
4. **Refinement-review generator attribution** (fold into #525 or the echo
   slice): `generator`/`revision.generator` "retrospective reviewer
   reconstruction" strings in the ymd2ord refinement artifacts.
5. **Before-validation note wording** (trivial, any future touch): drop or
   qualify "the validation run itself is contemporaneous".

No byte or digest changes are made in this slice; items 1–4 each require their
own review because they touch digest-pinned surfaces.
