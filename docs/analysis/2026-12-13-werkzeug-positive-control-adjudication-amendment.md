# Transparent post-execution / pre-adjudication amendment: adjudication artifact migration

- **Date:** 2026-12-13
- **Amends:** [`2026-12-12-werkzeug-positive-control-preregistration.md`](2026-12-12-werkzeug-positive-control-preregistration.md) §7/§7.1
- **Cohort:** `werkzeug-multipart-limit-positive-control-2026-12-12`
- **Amendment timing:** after execution-evidence publication, **before any
  independent human adjudication has begun**. No human verdict sheet exists
  anywhere for this cohort: the pinned `triage_verdicts.json` carries
  `adjudicator: null`, pre-adjudication deterministic operational buckets, and
  pending rationale on every row, and the adjudication template distributed
  with the packet machinery is all-`pending` with no adjudicator. This
  amendment is written before any adjudicator has seen the packet.

## 1. What is amended

Pre-registration §7 names `triage_verdicts.json` "the adjudication artifact"
inside the closed execution artifact root, and §7.1 fixes its exact row shape.
Adjudication under this amendment instead migrates to a **separate
post-adjudication artifact** stored outside the closed root:

- artifact schema `mumei-demo.werkzeug-positive-control-adjudication/v0`,
  produced by copying the empty template
  `proofs/werkzeug_positive_control_adjudication/adjudication-template.v0.json`
  and filling it in by hand;
- the closed execution root `proofs/oss_positive_control_werkzeug_multipart_limit`
  is never modified — including `triage_verdicts.json`, which remains exactly
  the pinned pre-adjudication machine artifact forever.

## 2. Why (outcome-independent rationale)

This amendment does not depend on the content, count, bucket, or outcome of
any machine finding, and it would apply identically for any measurement
outcome. The conflict is structural, not outcome-driven, and is identical in
shape to the one transparently amended for the Starlette cohort
(`2026-12-12-starlette-positive-control-adjudication-amendment.md`):

1. Pre-registration §8 void rule 7 voids the measurement if "any artifact is
   missing, extra, malformed, or overwritten after inspection". Editing
   `triage_verdicts.json` in place during adjudication — as a literal reading
   of §7 would require — overwrites a pinned artifact after inspection and
   publication, putting §7 in direct conflict with §8 rule 7 and with the
   digest-pinned consumer-reverification contract (the execution report and
   every downstream digest pin bind the exact published bytes).
2. Human adjudication by definition happens after evidence publication, so
   there is no reading of §7 under which in-place editing preserves both the
   closed-artifact guarantee and the adjudication requirement. The
   pre-registration's *intent* — immutable machine evidence plus independent
   human judgment bound to it — is preserved exactly by migrating the
   adjudication record to a separate additive artifact while keeping the
   machine artifact frozen.

The amendment is declared transparently in advance of the activity it governs
(human adjudication), it narrows nothing the measurement claims, and it
weakens no independence requirement. Because the Werkzeug pre-registration
already restated the post-amendment Starlette detection-state taxonomy as its
baseline, this document is the only amendment the Werkzeug cohort requires;
no amendment chain exists.

## 3. Row-shape differences, exactly

§7.1 fixes `triage_verdicts.json` rows as exactly `run_id`, `file`,
`finding_index`, `fingerprint`, `bucket`, `candidate_match`, `adjudicator`,
`source_lines`, `rationale`. The post-adjudication artifact rows instead carry
exactly `row_id`, `run_id`, `finding_index`, `fingerprint`, `decision`,
`rationale`, `source_lines`. The differences and their rationales:

| difference | rationale |
|---|---|
| `row_id` added (`<run_id>/<finding_index>`) | unique binding key so duplicate, missing, injected, or reordered rows are fail-closed detectable |
| `decision` replaces per-row adjudicated `bucket` transitions | the machine-operational `bucket` in the pinned artifact is a pre-adjudication deterministic classification and must never be rewritten; the human verdict is a separate field using exactly the pre-registered verdict vocabulary (`positive_control_true_positive`, `positive_control_candidate_refuted`, `unrelated_true_defect`, `false_positive`), plus `pending` |
| no per-row `adjudicator` | one adjudicator per sheet (top-level), matching the pre-registration's pseudonymous-reviewer model; per-row adjudicators would invite mixed-authority sheets |
| `file`/`candidate_match`/`bucket` not repeated per row | they are machine-side pinned facts already bound immutably via `triage_verdicts_sha256` and per-row fingerprint equality; copying them into the human artifact would create a second, divergeable copy of machine state |
| **rationale vacuity rule changed** | §7.1 requires `rationale` to be a non-empty string on every row at all times (stating pending before adjudication). Under this amendment `rationale` is **empty exactly while `decision` is `pending`**, and must be non-empty when a decision is recorded. The pending state is carried by the `decision` vocabulary itself rather than by rationale prose; nothing is scored from empty rationales |

Everything else is unchanged: the candidate-selection rule, the detection-state
taxonomy, the verdict vocabulary, the independence requirements (real human;
did not produce the machine output, did not select the target, did not author
the pinned audit implementation), the invalid/incomplete-sheet-not-scored rule,
the void rules, and the no-repeat rules all continue to apply exactly as
pre-registered. In particular an invalid or incomplete adjudication sheet is
not scored, and automated or synthetic verdicts are invalid.

## 4. Boundary

This amendment is operational evidence-handling only. It does not alter target
selection, pinned inputs, candidate terms, command shape, execution evidence,
detection states, or the independent human adjudication boundary itself, and it
establishes no detection, no miss, no defect truth, no exploitability, no
correctness, and no production acceptance.
