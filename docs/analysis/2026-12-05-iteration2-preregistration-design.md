# Iteration-2 evaluation plan pre-registration design (2026-12-05)

Status: **design draft awaiting human/orchestrator review — not a frozen plan**.
Nothing in this document is a registered evaluation plan, generates candidates,
observes cohort outcomes, or modifies iteration-1 evidence. The plan skeleton
embedded here becomes operative only after explicit human review and a separate
freeze step through `validate_iteration2_evaluation_plan.py`.

## 1. Purpose and hard boundaries

Iteration-2 measures whether replacement contracts resolve false-acceptance
rows without degrading correct-behavior rows. The scientific validity of that
measurement depends on the evaluation plan being fixed **before** any candidate
outcome is observed. This document is the pre-registration design: it declares,
in advance, what the generation policy may know, how cohorts are split, how
rows are classified, and what may never be claimed.

Hard boundaries for everything that follows:

- no candidate generation, candidate evaluation, or measurement outcome access;
- no reference to or adjustment of measurement outcomes beyond iteration-1's
  already-published report, and even that only as a *declared* generation-policy
  input (section 2);
- no modification of the iteration-1 report or any real lane / human-decision
  machinery;
- the mumei#1682 `requires_witness` surface is requires-region non-emptiness
  scaffolding only — never correctness, adequacy, separation, detection,
  resolution, or semantic-equivalence evidence.

## 2. Iteration-1 knowledge as declared generation-policy input

Iteration-1's published measurement report contains 3 false-acceptance rows,
all of one defect: `TS03-D09/run1..3` (of 26 rows total; 23 correct-behavior
rows across the remaining defect ids). Using these rows in iteration-2 is
legitimate **only** under a declared-input discipline:

1. The generation policy document must enumerate, by exact cohort key
   (`{id}/run{run}`), every iteration-1 row whose defect identity or outcome
   label was visible to whoever authored candidate requirements. This
   enumeration is part of the frozen plan bytes — it cannot be extended after
   freeze without invalidating the plan (see post-outcome invalidation).
2. Visibility is a binary declared property, not a recollection. The policy
   either declares the row set it used or declares `none`. Any ambiguity
   resolves to the conservative superset: all iteration-1 false-acceptance rows
   are treated as visible.
3. Rows visible to generation are **training-input evidence**, never
   confirmatory evidence. A candidate resolving a false-acceptance row it was
   designed against demonstrates consistency with its design input, not
   generalization. Only resolution of rows the policy could not have seen —
   the confirmatory and held-out cohorts — counts as resolution evidence, and
   even then only within the classification decision table.
4. This is what excludes post-hoc tuning: tuning means adjusting candidates
   after observing outcomes. Pre-registration makes the knowledge direction
   explicit and one-way — iteration-1 outcomes may shape generation inputs,
   iteration-2 outcomes may never shape the plan, the cohorts, the decision
   table, or the candidates.

## 3. Cohort construction

The defect corpus is keyed `{id}/run{run}`. Cohort assignment is by defect id,
not by row: all runs of one defect id share a cohort, so no defect can leak
across the training/confirmatory boundary through repeated measurement.

- **training**: defects whose iteration-1 outcomes are declared visible to the
  generation policy (section 2). Currently bounded above by the single defect
  `TS03-D09` — the design acknowledges this is insufficient diversity and
  treats any training-cohort result as non-confirmatory by construction.
- **confirmatory**: defects selected before freeze by a pinned deterministic
  rule (see below) whose iteration-1 outcomes were not visible to generation.
  Resolution evidence is counted here.
- **held_out**: defects never measured, never inspected, and never referenced
  during generation or evaluation design. They exist solely as a final
  one-shot check after confirmatory evaluation is complete and frozen. Any
  access before that point moves the defect to auxiliary and invalidates its
  held-out role.
- **auxiliary**: rows used for machinery smoke-testing, vacuity-control
  calibration, or debugging. Auxiliary outcomes are never resolution or
  regression evidence in either direction.

The pinned selection rule must be deterministic and outcome-blind: a
lexicographic or hash-ordered defect-id assignment with a fixed modulus,
declared verbatim in the plan, decided before any iteration-2 outcome exists.
Any rule that references outcome labels — even iteration-1 labels of
confirmatory candidates — is prohibited.

**Denominators**: every reported rate carries two denominators, frozen per
cohort: `rows` (row count) and `distinct_defects` (count of distinct defect
ids). A cohort of many runs of few defects must read as what it is. Denominator
inflation by repeated runs of one defect is a validation failure, not a
presentation choice.

## 4. Classification decision table

Exactly six classifications, each defined exactly once in the frozen table;
anything not matched is `not_established`:

- `false_acceptance_resolution` — baseline verbatim labels show the row was a
  false acceptance **and** the post-replacement outcome refutes the buggy
  variant; correct-behavior rows are irrelevant to this classification.
- `over_strengthening_indicator` — a baseline correct-behavior row becomes
  refuted under the replacement while its buggy sibling is also refuted,
  suggesting the contract rejects behavior it should admit.
- `regression` — a baseline correct-behavior row degrades under the
  replacement (any transition away from its verbatim baseline-positive label).
- `correct_behavior_retained` — a baseline correct-behavior row keeps its
  verbatim positive label under the replacement.
- `not_resolved` — a false-acceptance row whose buggy variant is not refuted
  post-replacement and no stronger classification applies.
- `not_established` — anything else: missing evidence, control failure,
  vacuity failure, unreadable or replay-failed witness, unknown outcomes.

`not_established` is terminal-honest: it never aggregates upward, never counts
toward resolution rates in either numerator or denominator adjustments, and
never converts to another classification post-hoc.

**Merged-outcome prohibition**: outcome evidence is per-rendered-spec —
`post_replacement_buggy_outcome` and `post_replacement_fixed_outcome` are the
only admissible post-replacement fields, and they appear only as verbatim
baseline labels inside cohort definitions. Any merged field
(`outcome`, `merged_outcome`, `post_replacement_outcome`) anywhere in plan or
report bytes fails closed, because merging collapses the buggy/fixed
distinction the measurement exists to probe.

## 5. Vacuity control and the requires-witness evaluator linkage

mumei#1682 (merged) surfaces `requires_witness` / `requires_witness_provenance`
on the `ensures_unsat` spec-contradiction path. The iteration-2 linkage:

1. For each candidate contract, an `ensures: false` control atom shares the
   candidate's `requires`. If the requires region is empty, the contract
   admits no input and any "resolution" is vacuous.
2. The control's `requires_witness`, when present, is independently replayed:
   the witness values are substituted into the candidate's requires clause
   and re-evaluated. Replay success yields admission diagnostic `retained`;
   replay failure or contradiction yields `excluded`; witness absent (unsat,
   unknown, timeout, skipped lowering) or replay impossible yields `unknown`.
3. The diagnostic is recorded in the candidate admission record as
   caller-supplied unverified evidence — the admission validator never
   re-executes the replay itself and never upgrades the diagnostic.
4. `excluded` means the candidate cannot resolve the baseline defect witness
   and must not be counted as resolving it. `unknown` means no witness claim
   is established. Neither is a failure of the candidate as a contract; they
   constrain what may be claimed from outcomes.
5. **Vacuity control failure is always `not_established`** and resolution
   promotion from control failure is prohibited
   (`resolution_promotion_prohibited: true`). A vacuous contract that refutes
   everything is not a resolution — it is nothing.

Boundary restated for every plan consumer: the witness establishes
requires-region non-emptiness scaffolding only. It does not establish that the
contract is correct, adequate, separating buggy from fixed, detecting defects,
resolving anything, or semantically equivalent to any reference.

## 6. Post-outcome invalidation

The frozen plan declares its own invalidation conditions in advance:

- any access to held-out cohort rows before the declared one-shot evaluation;
- any change to candidates, cohort assignment, decision table, or denominators
  after the first iteration-2 outcome is observed by anyone;
- any extension of the declared visible-input row set after freeze;
- any digest mismatch in the digest manifest (candidate bytes, cohort key
  rendering, baseline labels).

Effect of invalidation: the plan and every outcome bound to it demote to
`not_established` wholesale. There is no partial salvage — selective keeping
of favorable rows is exactly the failure mode pre-registration exists to
prevent.

## 7. Plan skeleton (draft — not frozen)

The companion file `2026-12-05-iteration2-plan-draft.UNFROZEN.json` sketches
the concrete shape this design implies for the freeze machinery's schema
(`mumei-demo.iteration2-evaluation-plan/v1`). It is illustrative, incomplete
where real cohort keys and digests must eventually go, and marked unfrozen.
It must never be passed to the freeze validator as a real plan; the filename
and content both carry the unfrozen marker.

## 8. What this design deliberately does not do

- no candidate bytes, no cohort outcomes, no measurement execution;
- no frozen plan — freeze is a separate act after human/orchestrator review;
- no claim that iteration-2 will establish resolution, correctness, adequacy,
  or semantic equivalence even if executed perfectly — it measures finite
  outcome classifications against a fixed table, nothing more;
- the current corpus diversity (one false-acceptance defect) is explicitly
  insufficient for broad false-acceptance conclusions; this design does not
  repair that, it only prevents the insufficiency from being hidden.
