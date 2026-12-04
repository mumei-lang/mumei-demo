# Pre-registration: full-cohort guard-drop mutation-sensitivity validation (mumei-demo#554)

This document is committed BEFORE any measurement. It fixes the hypothesis,
decision rule, cohort, audit protocol, and boundaries in advance. No operator
tuning, no generator change, no cohort re-selection after seeing data.

## Honest scope statement (required reading)

The margin threshold below derives from the #553 pilot observation (4/5 vs
0/10). The false_acceptance cohort was already complete at 5/5 in the pilot,
so the margin is NOT statistically independent validation evidence for that
bucket — re-measuring the same five cases cannot independently confirm what
fixed the threshold. The additional information this slice provides is:

- the both_right denominator expansion from the 10-case pilot sample to all
  49 cases (the pilot's 0/10 could be a small-sample artifact);
- first measurement of the false_positive (12) and inconclusive (5) buckets;
- the equivalent-mutant audit, which the pilot did not perform.

This validation is therefore weak evidence. Outcomes are reported as
"pre-registered criterion met / not met" — never "supported" or "validated".

## Hypothesis under test (fixed)

H1: guard-drop mutants (D1/D2 exactly as implemented in #553 — identical
operator implementation, no tuning) survive at a materially higher rate under
false_acceptance contracts than under both_right contracts, because omission-
shaped defects correspond to missing validation branches that LLM-written
contracts also omit.

Null H0: survival rates do not differ beyond the pre-registered margin.

## Fixed decision rule

- primary statistic: per-case guard-drop survival indicator (1 = at least one
  non-equivalent guard-drop mutant survived stably, 0 = all killed or
  unstable) — case-level, not mutant-level;
- criterion MET only if
  (a) the false_acceptance case-level survival rate exceeds the both_right
      rate by absolute margin >= 0.40 (pre-fixed, pilot gap rounded down for
      conservatism — see the honest scope statement), AND
  (b) at least one both_right case has derivable guard-drop mutants at all
      (denominator honesty: if both_right yields no derivable mutants
      corpus-wide, the outcome is not_established, never met);
- NOT MET otherwise — including when the false_acceptance rate is high but
  both_right is also high, or the margin is smaller. A not-met result is
  reported as-is;
- denominators: equivalent-mutant-audited. Cases with zero derivable
  guard-drop mutants are recorded coverage_not_derivable and excluded from
  BOTH denominators — never counted as kills or survivals. Invalid/timeout
  mutants count in neither denominator (as pre-registered in #553).
  Equivalent survivors are excluded from the survival numerator AND counted
  separately, so the survival denominator per case is: derivable guard-drop
  mutants minus invalid/timeout minus contract-equivalent — and a case whose
  only survivors are equivalent counts as survival indicator 0;
- the outcome vocabulary is exactly: pre-registered criterion met /
  pre-registered criterion not met / not_established.

## Cohort (fixed)

ALL 71 benchmark cases, no sampling: false_acceptance 5, both_right 49,
false_positive 12, inconclusive 5 — complete cohort, selection bias
impossible. Bucket labels come from the digest-pinned benchmark outcome
labels only, never re-judged. false_positive/inconclusive are reported as
secondary buckets for honesty but the decision rule uses only
false_acceptance vs both_right.

## Equivalent-mutant audit protocol (fixed in advance)

Every surviving guard-drop mutant in ANY bucket is audited:

1. stability: the surviving row is re-verified exactly TWO additional times
   (fixed count, chosen in advance). A survivor is stable only if all
   re-verifications reproduce the survival verdict. Any instability
   reclassifies the survivor as inconclusive — never as weakness and never
   as equivalence;
2. equivalence test: a mutant is contract-equivalent if the dropped guard
   disjunct/conjunct is logically entailed by the surviving body context.
   The test is a structured Z3 implication probe whose input shape is fixed
   here: check satisfiability of (context AND NOT dropped-clause) over the
   visible body constraints; unsat means the drop preserves semantics. If the
   probe cannot be constructed for a row (nonlinear arithmetic, unparseable
   context, solver timeout), the audit outcome is inconclusive — fail closed,
   never favorable;
3. where the Z3 probe is inconclusive, a written rationale may be recorded
   by the auditing agent as an externally inspectable hand-authored rationale
   — this is AGENT-authored rationale, never human-reviewed, and the artifact
   must never claim human review;
4. audit outcome per survivor: weakness-by-omission / contract-equivalent /
   inconclusive — inconclusive stays visible, never resolved in the
   favorable direction;
5. label blindness: the audit artifact records ONLY case id, mutant id,
   diff, probe inputs/outputs, and outcome — never the bucket label. Case
   ids partially encode cohort identity, so the join of audit outcomes to
   bucket labels is performed mechanically by a separate script that reads
   the digest-pinned labels; no audit decision ever sees a label.

## Boundaries (restated)

- sensitivity evidence only — never correctness, semantic equivalence,
  extraction fidelity, business adequacy, or a CI gate. report-only;
- no operator tuning, no generator change, no new operators in this slice;
- timeouts/caps identical to #553 pre-registration (30s, cap 24, workers 8);
- if the criterion is not met, the guard-drop survival pattern is recorded
  as an artifact of the small pilot cohort, and defect-directed mutation
  evidence remains report-only exploratory — no follow-up slice without a
  fresh pre-registration.

## Implementation ordering (fixed)

1. commit 1 (this document) precedes every measurement commit;
2. measurement reuses the #553 harness unchanged
   (measure_defect_directed_mutation operators, verify parsing);
3. audit and join are separate scripts per the label-blindness protocol;
4. draft PR, report-only, never a merge gate.
