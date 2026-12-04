# Full-cohort guard-drop validation — measurement report (mumei-demo#554)

Pre-registered in `2026-12-04-guarddrop-full-cohort-preregistration.md`
(committed before any measurement). This report is report-only weak
contract-sensitivity evidence — never correctness, semantic equivalence,
extraction fidelity, business adequacy, or a CI gate.

## Outcome

**Pre-registered criterion met** — weak evidence only, never "validated".

- false_acceptance case-level survival rate: 0.500 (1 of 2 measured cases)
- both_right case-level survival rate: 0.000 (0 of 3 measured cases)
- margin 0.500 >= pre-fixed 0.40

## Critical honesty: the denominators are sparse

The single most important fact in this report is **not** the margin — it is
how few cases yield derivable guard-drop mutants at all:

| bucket | cases | measured | coverage_not_derivable |
| --- | --- | --- | --- |
| false_acceptance | 5 | 2 | 3 |
| both_right | 49 | 3 | 46 |
| false_positive | 12 | 3 | 9 |
| inconclusive | 5 | 0 | 5 |

Guard-drop mutants derive only from bodies containing simple-comparison
guard pairs (`a < b && c < d` shapes). Most benchmark bodies do not have that
shape, so **46 of 49 both_right cases are outside the operator's reach**. The
0.000 both_right rate is therefore computed over just 3 cases; the operator
simply does not apply to the corpus at large. The pre-registered denominator-
honesty clause required only that at least one both_right case be derivable —
it does not make a 3-case denominator strong evidence. The margin criterion
is met as pre-registered, but the evidence is thin in exactly the way the
honest scope statement warned about.

## What was measured

- all 71 cases, complete cohort, no sampling (`guarddrop-full-cohort-measurement.json`)
- guard-drop operators (D1/D2) imported unchanged from the #553 harness —
  no tuning, no new operators, 30s timeout, 8 workers as pre-registered
- every survival re-verified exactly twice; unstable survivors would have
  been fail-closed to inconclusive (none occurred — both survivors were stable)
- 2 stable survivors total (both PY03-D05 disjunct drops); the label-blind
  audit classified both as weakness-by-omission via the Z3 implication probe
  over ALL visible body comparisons as context (sat — a counterexample exists
  where the dropped clause matters even under every visible constraint),
  neither as contract-equivalent. After the round-1 probe-soundness rework
  (full-context encoding, collision-free operand mapping, disjunct direction
  fix), both survivors kept the same classification — re-audited honestly,
  no outcome change

## Audit protocol integrity

- the audit artifact carries no bucket labels — verified mechanically by the
  join (any `outcome_bucket` string anywhere in the audit artifact fails the
  join closed) and by tests
- the join is mechanical: it applies only the pre-registered rule
- no audit decision saw a label; rationales are agent-authored and externally
  inspectable, never human-reviewed

## Inconclusive treatment and audit integrity (post-review additions)

- inconclusive survivors are never resolved in the favorable direction on
  the false_acceptance side: they count as survival indicator 0 (not
  weakness), so they can never inflate the false_acceptance rate. The
  conservatism has a limit on the both_right side, honestly stated: an
  inconclusive both_right survivor also scores indicator 0, so IF the true
  classification were weakness the both_right rate would read lower than
  reality and the margin could inflate — the rule is conservative only in
  the direction it can control, not universally. In the actual measurement
  there are ZERO inconclusive survivors in any bucket, so this limitation
  never materialized and the outcome is unaffected
- the join now enforces audit coverage exactness (every survivor row,
  stable or unstable, corresponds exactly-once to an audit entry — a dropped
  audit row can never flip the verdict) and verifies every bucket label
  against the digest-pinned benchmark outcomes (digest mismatch or any
  divergence fails closed)
- probe context caps were removed — truncating visible constraints could
  have flipped equivalence classifications in the favorable direction

## Interpretation boundary

- "pre-registered criterion met" means exactly what the rule says and nothing
  more. It is consistent with the omission-defect hypothesis on the derivable
  subcohort; it does not generalize to the 63 cases the operator cannot reach
- the false_acceptance cohort was already complete in the pilot, so the
  margin is not statistically independent validation for that bucket
- defect-directed mutation evidence remains report-only exploratory; no
  follow-up slice without a fresh pre-registration
