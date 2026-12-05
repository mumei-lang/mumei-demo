# T4 design: post-adoption verification cadence — from single-shot to continuous concordance

Date: 2026-12-05. Design proposal only — no implementation in this PR.
Feeds gap **G4** of `2026-12-05-migration-golden-path-gap-analysis.md`:
post-adoption drift detection is single-shot. Aligned with the B1
machine-recheck partition of `2026-12-05-migration-review-workload.md` and
the abandonment-path documentation (T7, #646).

Nothing here is a claim of correctness, adequacy, approval, or semantic
equivalence. Drift detection of every kind below is *provenance*
evidence — never proof failure, never proof success.

## 1. The gap, restated precisely

The post-adoption workflow today verifies two things on CI runs:

1. the adopted `.mm` still verifies at the pinned toolchain;
2. the host-source hash matches the manifest snapshot.

Both are single-shot, point-in-time checks with binary outcomes. What they
do not detect:

- **Semantic drift without hash drift in either direction**: the host code
  changed *and was re-hashed into the manifest deliberately*, but nobody
  re-examined whether the adopted contract still describes the new behavior.
  Hash-drift detection fires only when the manifest is *not* updated; a
  diligent developer who updates the hash without re-reviewing the contract
  defeats the control *silently*.
- **Behavioral divergence within contract-permitted latitude**: the
  contract is partial (contracts are always partial). Host behavior can
  migrate within the contract's permitted region toward semantics the
  original adopter never intended — the contract still verifies, the hash
  still matches after update, and nothing anywhere notices.
- **Re-audit staleness**: nothing ever triggers a fresh extraction/audit of
  the evolved host source. The migration evidence is a snapshot of the host
  at adoption time; the consumer path has no cadence whatsoever for
  refreshing it.

## 2. What exists already (inventory, not implementation)

| capability | where it lives | in consumer path? |
|---|---|---|
| fresh re-verification of adopted `.mm` | `mumei-post-adoption.yml` | yes |
| host hash drift detection | same workflow, manifest comparison | yes |
| test-observation concordance machinery | mumei-demo scenarios (`test_observations`) | no |
| re-audit on demand | the audit workflow itself | yes, but never scheduled or triggered |
| migration evidence regeneration | the audit lane | yes, manually |

## 3. Proposed design: three cadence layers

The design separates by *what machine verdicts can exist* — the B1
partition applied to drift. Each layer is independent; adoption is
incremental, and each layer is honest about what it cannot detect.

### Layer 1 — machine-checkable drift (cheap, always-on)

Already in the consumer path; the design adds only **interpretation
documentation**, no machinery:

- **Host hash drift** is provenance drift — the response is re-review, not
  panic. Already documented in the runbook; unchanged.
- **Manifest hash update without contract re-review** is the silent-defeat
  case. The manifest already binds host hash and adopted `.mm` hash in one
  entry reviewed as a unit; the defeat case is a human updating both halves
  without review. No schema can prevent a human from writing a false
  manifest — a `contract_reviewed_at` field would be written by the same
  hand. The control is procedural, not structural: the manifest is
  CODEOWNERS-protected (already section 8 of the runbook), and the review
  record — not the manifest — is where re-review evidence lives. **Design
  output: documentation only, stating exactly this.**

### Layer 2 — re-audit cadence (scheduled evidence refresh)

Proposed consumer-facing cadence, documentation + optional workflow
template:

1. **Trigger-based re-audit (primary)**: host files under the adopted
   scope change in a pull request → the audit lane runs on that PR as it
   already does; the reviewer compares fresh findings against the adopted
   contract set manually. This is *already possible* with the existing
   workflow — the gap is that nothing tells the consumer to look. Design
   output: runbook section stating the trigger and the comparison
   procedure.
2. **Scheduled re-audit (secondary, optional)**: a cron workflow
   re-running the audit on the unchanged default branch — value is
   detecting *pin-upgrade-induced* evidence drift early rather than at the
   next host change. Cost is routine noise; the design recommends opt-in
   only, never template default.
3. **What re-audit never detects**: re-audit re-extracts and re-generates;
   it does not re-prove host equivalence. A clean re-audit is not evidence
   the adopted contract still matches host intent. This non-claim must be
   verbatim in the documentation.

### Layer 3 — behavioral concordance (deepest, honestly weakest)

Test-observation concordance (machinery exists in mumei-demo scenarios)
compares host test behavior against contract predictions. Surfacing it in
the consumer path is a *machinery* project, not a documentation one:
extraction of host test suites, concordance rendering, and interpretation
are all nontrivial, and the assurance gain is bounded by test suite
quality — which the machinery cannot assess.

**Design recommendation: defer machinery; document the option.** The
consumer path documentation should name concordance as an available deep
check with its cost/assurance trade-off and explicit non-claims (test
coverage is not correctness; concordance on weak tests is near-zero
assurance), and point at the demo machinery as reference implementation.
Scheduling it as a cadence layer is a per-repository policy decision.

## 4. The cadence document structure (what the consumer reads)

Proposed addition to the starter template — one new section in
`MIGRATION_REVIEW.md` (or a companion `POST_ADOPTION.md` if length
demands), structured as:

| when | what fires | machine or human | response |
|---|---|---|---|
| every CI run | `.mm` re-verification, manifest hash comparison | machine | drift → re-review trigger |
| host-affecting PR | audit lane re-run | machine generates, human compares | compare findings vs adopted contracts |
| pin upgrade | evidence regeneration review | human, diff-scope guided | per existing tool-evolution drift section |
| periodic (opt-in) | scheduled re-audit | machine generates, human triages | early drift detection, noise cost |
| deep check (opt-in) | test-observation concordance | machinery project — deferred | bounded by test quality |

The table itself is the B1 partition applied to cadence: rows are sorted
by what machine verdicts exist, and the human rows are explicitly never
machine-substitutable.

## 5. Increment split (if adopted)

1. **T4-I1 (documentation)**: cadence section in the starter template —
   layers 1-2 plus the layer-3 honest deferral, the table above, all
   non-claims verbatim. No machinery. Small PR.
2. **T4-I2 (optional workflow template)**: commented-out scheduled
   re-audit workflow block in the template with explicit opt-in
   instructions. Documentation-shaped YAML, still no new machinery.
3. **T4-I3 (concordance surfacing design)**: separate analysis for the
   layer-3 machinery project — cost, extraction surface, assurance
   ceiling. Analysis only; implementation is a roadmap decision.

## 6. Honest limits

- No cadence detects intent drift: the contract captures what the reviewer
  understood at adoption time; if that understanding was wrong, every
  layer passes forever. This is the deepest non-claim and must lead the
  documentation.
- Layer 2's comparison step is human judgment over machine-generated
  evidence — automating it away is exactly the over-automation failure
  mode the review workload analysis warns against.
- The scheduled re-audit's noise cost is real: a lane that fires without
  findings trains consumers to ignore it. Opt-in, never default.
- Nothing here validates against a real consumer: every cadence claim is
  producer-side design judgment until the real-consumer execution (T7 of
  the gap analysis — the consumer pilot program) exercises it.
