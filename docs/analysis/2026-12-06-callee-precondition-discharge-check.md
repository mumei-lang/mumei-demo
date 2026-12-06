# Callee-precondition discharge check: offline implementation + replay evaluation (2026-12-06)

Exploratory inspection machinery per orchestrator direction — never a gate
input, never a specimen or contract modification. Separate module
(`scripts/check_callee_precondition_discharge.py`) to avoid collision with
the parallel ensures-antecedent lint work.

## Check design

For every call in a reference port body to a prelude atom carrying its own
`requires`, decide dischargeability from the candidate contract's `requires`
plus enclosing-branch path conditions. Purely syntactic, conservative,
fail-closed: strict-implies-weak, one-step numeric bound chaining
(`x >= 2` entails `x > 0`), constant folding (`0 <= 0` trivially true),
compound arguments outside the decidable fragment become `trivial` rows —
never a spurious discharge verdict.

## Replay evaluation — pinned artifacts only, no new measurement

Inputs: vendored replication and first-run artifacts pinned in
[the multi-round comparison](2026-12-06-multiround-prompt-comparison.md).
Per-round per-case verdicts replayed offline; raw replay output vendored at
`docs/analysis/evidence/callee-precondition-discharge-replay.json`, sha256
`7ff6cb9cbdfd1441443b2764728c24cebd9cf142a11de7b68b0eaef557e6ae61` (180774 bytes).

#Verdict semantics correction (Devin Review finding, applied before vendoring): cases whose every call row is trivial (undecidable fragment) report `not_established`, never `discharged` — unexamined is not verified.

## Results (identical across replication and first run — the check depends only on contract text and body, both stable in the relevant rows)

- **Detection**: RS01-D05 flagged `callee-precondition-risk` in **all 5
  rounds of arm B in both runs** — and the fixed side was actually refuted
  in every one of those rows: 5/5 true positives, **zero false alarms**
  on both_right-maintained and fa rows across both runs (354 case-rows per
  arm per run).
- **Mechanism confirmation**: arm A rounds 4-5 of the replication also flag
  RS01-D05 — the baseline prompt itself occasionally drops caller
  guarantees; variance exists in both arms, honestly noted.
- **Structural applicability boundary (honest)**: only **7/71 cases** call
  prelude atoms with requires at all. The other regression cases
  (RS03-D01 `row * cols + col`, TS03-D05 `page * per_page`, GO02-D01
  compound arithmetic args) are outside the decidable fragment — compound
  substitution fails closed to `trivial`, so the check is structurally blind
  there exactly as the antecedent-vacuity operator is blind to disjunctive
  forms. Coverage of the regression population is partial by construction.
- RS02-D01 was a false alarm in the first implementation iteration
  (syntactic check could not chain `words >= 2` → `words > 0`); numeric
  bound chaining eliminated it — recorded as implementation history, not
  hidden.

## Guardrail impact prediction

If deployed as pre-generation inspection feedback (exploratory — not
adopted): the check would have predicted the RS01-D05 regression class in
advance for all replication rounds, covering the compositional
callee-precondition mechanism for the simple-args fragment only. It does
not address the over-specified-ensures regression class (TS02-D05, TS01-D01)
nor compound-arithmetic cases, so the guardrail regression of 2.6 would not
have been fully prevented — partial mitigation, honestly bounded. No effect
on raw false acceptance: the check inspects dischargeability, not domain
coverage.

## Test additions

8 unit tests in `tests/test_callee_precondition_discharge.py` (registered in
integration.yml): discharge positive/negative, numeric chaining,
constant folding, balanced-paren args, negated else-arm path conditions,
compound-arg fail-closed, canonical form unification.
