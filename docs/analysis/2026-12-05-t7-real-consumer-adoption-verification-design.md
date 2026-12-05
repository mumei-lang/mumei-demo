# T7 design — real-consumer adoption verification: what honest evidence of adoption success would be

Date: 2026-12-05. Design document only — no implementation, no measurements
exist. Follows the migration golden path gap analysis
(`2026-12-05-migration-golden-path-gap-analysis.md`) and composes with the
T1 gate design (`2026-12-05-t1-iteration2-verdict-gate-design.md`), the T4
post-adoption cadence design (`2026-12-05-t4-post-adoption-verification-cadence.md`),
and the workload bounding analysis (`2026-12-05-migration-review-workload.md`,
including B5: no reviewer-time measurement exists anywhere in this program).

Nothing here is a claim of correctness, adequacy, approval, or semantic
equivalence. Every evidence criterion below is a proposal for what to
record, never a claim that recording it establishes quality.

## 1. The question

A real consumer — a repository outside this program's own demo fixtures —
adopts the payment-ledger starter template, runs the audit, reviews
migration candidates under the runbook, adopts or rejects them, and
operates the post-adoption verification lanes. **What evidence, recorded
honestly, would distinguish "the adoption path executed as designed" from
"the adoption path merely ran"?**

This is a verification design problem, not a marketing one. The planted-
defect corpus measures generation machinery under blind conditions; it says
nothing about whether a real consumer's journey is coherent. The consumer
pilot (mumei-audit-consumer-pilot) is the first real-consumer surface, and
the design here is written so its first full-path execution can be scored
against these criteria without retroactive leniency.

## 2. Adoption-success criteria, in evidence order

Each criterion names the artifact that would evidence it and the failure
it is designed to detect. None of these artifacts exist yet for any real
consumer; this section is the registration of what to capture, written
before the capture.

### C1 — Gate consumption precedes review effort

The consumer reads `migration-recommendation-gate.json` before investing
review effort, and the recorded review timeline shows it. Evidence: the
consumer's own review record (required by runbook section 8) timestamps
gate reading before candidate dispositions. Failure detected: review
effort allocated against a `T-manual` or stale gate without the reviewer
knowing — the exact misuse the gate taxonomy warns against. Honest
negative: a consumer that reviewed first and read the gate later is not a
violation, but the record must say so; the criterion is about the record's
truthfulness, not about enforcing an order.

### C2 — The machine-verified / human-judgment partition is respected

Under the B1 partition (workload analysis section 4), the consumer does
not re-verify by hand what the artifact verifier already checked. Evidence:
reviewer-time logs per runbook section (B5 measurement) show negligible
time in section 1 mechanical steps and the bulk in sections 2–3 judgment
steps. Failure detected: review effort burning on digest recomputation —
evidence the partition documentation failed to reach its reader. This
criterion is unmeasurable until B5 time-logging exists; recording that
dependency is part of the design.

### C3 — Every candidate reaches an explicit disposition

Runbook completion definition: every candidate has reject / defer /
adopt-with-edits / adopt-unchanged recorded with rationale. Evidence: the
consumer's migration adoption manifest plus review record, cross-checked
for count consistency against the artifact's candidate list. Failure
detected: silent candidate dropping — candidates that vanish from the
record without disposition, the exact incoherence the abandonment-path
documentation (T7 section 7) names.

### C4 — Adopted `.mm` inputs are freshly verified in the consumer's own tree

Evidence: verification output bytes in the consumer repository (or CI
evidence pack) for every adopted `.mm`, produced after adoption edits, not
copied from the generated artifact. Failure detected: adoption of generated
bytes as-is without consumer-owned re-verification — the artifact's
verification says nothing about the consumer's edited tree.

### C5 — Post-adoption verification operates on the T4 cadence

Evidence: the consumer's verification lane running on the cadence layers
of the T4 design — per-change verification, periodic re-verification, and
drift response on pin upgrades — with its outputs retained. Failure
detected: single-shot adoption (gap G4) — verification that ran once at
adoption and never again.

### C6 — Friction and reviewer time are recorded as first-class data

Evidence: B5 reviewer-time logs plus friction notes — where the runbook
was unclear, where tooling fought the consumer, where documentation
overclaimed or underpromised. Failure detected: the adoption path's real
cost remaining invisible, making every workload model uncalibrated
forever. This criterion exists because no honest evidence of adoption
success can exist without knowing what the adoption cost.

### C7 — Suppression and reversal events are governance-recorded

If the consumer adopts audit-baseline suppressions, and especially if any
are later reversed, the reversal procedure of runbook section 7 produces a
governance record. Evidence: the suppression/reversal records themselves.
Failure detected: silent suppression drift — findings hidden by baseline
without an auditable decision trail.

## 3. What adoption success is not

Registered explicitly so the criteria cannot be inflated later:

- Success is **not** "the audit found no findings" — zero findings is
  neither proof success nor proof failure.
- Success is **not** "all candidates adopted" — a coherent all-reject
  outcome is a successful execution of the review path.
- Success is **not** host semantic equivalence — no artifact in the path
  establishes it, and the evidence boundary strings say so verbatim.
- Success is **not** defect absence in the consumer's production code —
  the path is a review-and-verification discipline, not a guarantee.
- Success is **not** speed — reviewer time is friction data, not a metric
  to minimize at the cost of judgment.

## 4. Verification procedure design

For the first real-consumer full-path execution:

1. Pre-register which of C1–C7 will be scored, before the execution
   begins — scoring criteria written after observation are worthless.
2. Capture the raw artifacts as they are produced (gate reading record,
   review record, adoption manifest, verification outputs, time logs) —
   never reconstructed after the fact.
3. Score each criterion as established / not-established / not-measurable
   with the evidence reference verbatim. "Not-measurable" is an honest
   terminal state — e.g. C2 until B5 logging exists.
4. Publish the scoring with the same supersession-not-rewrite discipline
   as measurement rounds: corrections supersede, never rewrite.

## 5. Dependencies and honest unknowns

- B5 reviewer-time logging machinery does not exist; C2 and C6 are
  partially unmeasurable without it.
- The consumer pilot has not completed a full-path execution; every
  criterion here is untested against reality, and the first execution will
  likely reveal missing criteria — the design expects revision.
- Nothing here measures whether adoption improves the consumer's code —
  that is a different question requiring defect-outcome evidence this
  program does not yet produce for real consumer codebases.

## What this design does not establish

- No real-consumer adoption has been scored; the criteria are proposals.
- No evidence exists that satisfying C1–C7 correlates with any outcome a
  consumer cares about; the criteria measure path coherence, not results.
