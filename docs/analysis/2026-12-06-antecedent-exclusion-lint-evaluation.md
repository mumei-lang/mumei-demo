# Antecedent-exclusion lint: implementation + offline replay evaluation (2026-12-06)

Exploratory intervention-candidate-1 evaluation per
[the mechanism classification](2026-12-06-mechanism-classification.md)
("lint extension to implication-shifted exclusion"). **No LLM measurement,
no new generation** — deterministic offline replay against the pinned
artifacts only. Does not touch the pre-registered prompt round 2
(mumei-demo#778) procedure, inputs, or pins in any way.

## Lint design (`scripts/lint_ensures_antecedent_exclusion.py`)

Deterministic syntactic analysis of each contract's `requires`/`ensures`
text. A proper tokenizer + recursive-descent parser (no regex heuristics)
builds the expression AST; clauses are split paren-aware at top-level `&&`
following corpus intent (`(g1) => P1 && (g2) => P2` is two clauses, not an
implication chain — standard precedence would misread it).

Detection rule: an input-domain implication antecedent `g` (no `result`
identifier in the guard; output-conditional `result.ok => …` clauses are
not input-domain exclusion) **excludes** input regions when `requires`
does not textually cover `g` (conjunct-set inclusion — syntactic
entailment). Findings are *mitigated* when the contract carries any
input-unconditional behavioral content or any rejection-specifying clause
(`!result.ok` consequent); mitigation is coarse evidence, not proof of
non-vacuity, because region overlap is not reasoned about syntactically.

Verdicts per case: `total_exclusion` (positive correctness exists ONLY
behind unmitigated excluding guards — the PY04-D10 shape), `partial_exclusion`,
`clean`, `parse_error`. In this corpus `partial_exclusion` never fired:
wherever positive correctness is guarded it is fully guarded — a structural
observation about the corpus, not a lint artifact.

Documented boundaries (honest, never silent):
- syntactic entailment over-fires: `requires x > 0` semantically entails
  antecedent `x >= 1` over integers but is not recognized — conservative
  over-fire, regression-pinned in tests
- disjunctive case-split exclusion (PY03-D05 rounds 1/2/4 shape) carries
  no implication antecedent: the lint is structurally blind there, the
  same boundary the antecedent-vacuity mutation operators documented
- both error directions of the coarse mitigation are possible; the
  evaluation below quantifies the aggregate effect, never adjudicates
  per-input reachability

## Evaluation: offline replay over 20 pinned artifacts

Input artifacts (10 initial-run + 10 replication): sha256/bytes pins are
inside the evaluation artifact's `input_pins` block; the artifact
recomputes per-case verdicts deterministically (regression test pins
round3-armB reproduction).

Evaluation output artifact:
- `docs/analysis/evidence/antecedent-exclusion-lint-evaluation.json`
  sha256 `75deff4ca1dad79cec374fd0631b11ba0955814daa78a2aa2230584fabf491fc` (584930 bytes)

### Aggregate detection vs both_right fires

| artifact | total_exclusion | fa detected/fa total | both_right fired/br total |
| --- | --- | --- | --- |
| initial/round1-armA | 17 | 0/2 | 16/51 |
| initial/round1-armB | 19 | 2/3 | 13/49 |
| initial/round2-armA | 19 | 2/4 | 14/53 |
| initial/round2-armB | 17 | 0/0 | 10/49 |
| initial/round3-armA | 17 | 1/3 | 14/50 |
| initial/round3-armB | 18 | 1/2 | 14/49 |
| initial/round4-armA | 17 | 1/4 | 12/50 |
| initial/round4-armB | 18 | 2/3 | 13/49 |
| initial/round5-armA | 15 | 1/3 | 11/49 |
| initial/round5-armB | 21 | 2/2 | 15/50 |
| replication/round1-armA | 17 | 1/2 | 12/49 |
| replication/round1-armB | 20 | 0/1 | 14/47 |
| replication/round2-armA | 20 | 2/4 | 15/54 |
| replication/round2-armB | 21 | 0/1 | 14/48 |
| replication/round3-armA | 21 | 2/5 | 15/51 |
| replication/round3-armB | 21 | 2/3 | 14/48 |
| replication/round4-armA | 18 | 1/4 | 14/49 |
| replication/round4-armB | 19 | 0/2 | 16/52 |
| replication/round5-armA | 19 | 2/4 | 14/51 |
| replication/round5-armB | 22 | 3/3 | 14/46 |

### Detection of the three known residual-fa cases (replication armB)

label abbreviations: fa=false_acceptance, br=both_right, ot=other;
DET=total_exclusion verdict

| case | r1 | r2 | r3 | r4 | r5 pattern |
| --- | --- | --- | --- | --- | --- |
| PY03-D05 | r1:fa/clean r2:fa/clean r3:fa/clean r4:fa/clean r5:fa/DET |
| SOL03-D02 | r1:ot/DET r2:ot/DET r3:fa/DET r4:fa/clean r5:fa/DET |
| PY04-D10 | r1:bo/clean r2:bo/clean r3:fa/DET r4:ot/clean r5:fa/DET |

Observations:
- PY04-D10 and SOL03-D02 are detected as `total_exclusion` in every round
  where the false acceptance itself was recorded (r3/r5 and r3/r4/r5
  respectively) — the lint fires on exactly the mechanism shape the
  classification documented, including the param-param guard (SOL03-D02)
  the older constant-bound lint was structurally blind to.
- PY03-D05 rounds 1/2/4 are `clean` despite recorded false acceptance:
  those rounds express the same exclusion as disjunctive case-splits with
  no implication antecedent — structural blindness, disclosed, consistent
  with the mutation-operator validation boundary. Detection succeeds only
  in rounds 3/5 where the exclusion takes implication form.
- both_right fires are persistent, not random: the same cases fire across
  rounds (structural property of the contracts those rows received), and
  per the antecedent-vacuity validation a share of them is plausibly
  genuine vacuous-region structure in correctly-verifying contracts rather
  than lint error — the two readings are not separable without input-space
  reachability analysis, as already documented there.

### Discrimination summary (exploratory verdict)

Across replication armB rounds: false-acceptance detection roughly half of
recorded fa cases where the implication form exists, zero where it does
not; both_right fire rate roughly a quarter to a third of both_right cases
per round. The lint roughly doubles the base rate but is nowhere near a
separating classifier. **In its purely syntactic form it is not viable as
a generation-time gate** — using it as a gate would reject a large share
of correct contracts (guardrail impact below). This is a negative-result
finding for candidate 1 in strict form, consistent with the mechanism
classification's own prediction ("does not fix generation").

### Guardrail (both_right) impact prediction

If the lint were used as a *report-only* secondary metric in the
pre-registered round 2: zero guardrail impact — it is inspection, not
generation, exactly as the mechanism classification scoped it. If it were
(inadvisably) used as a generation-time reject gate, the both_right cost
would be large and measurable: roughly a quarter to a third of
correctly-verifying rows would be rejected per round (the brF/br column
above), dwarfing the pre-registered regression budget (mean ≤ 2). This
prediction is recorded as a prediction, derived from offline replay only;
it is not a measurement of round 2 and uses nothing from round 2's
pre-registered inputs.

## Reproducibility

```
python3 scripts/evaluate_antecedent_exclusion_lint.py --repo . --out <out.json>
```

regenerates the evaluation artifact deterministically except the
`generated_at` timestamp. 16 lint tests + reproduction pin in
`tests/test_antecedent_exclusion_lint.py`.

## Correction log

### Correction 1 (2026-12-06, triggered by independent consumer recheck mumei-audit-consumer-pilot#349)

The evaluation artifact, lint logic, and detection machinery are unchanged
— the errors are confined to narrative claims in this document. The
per-case matrix below is the authoritative reference.

New raw artifact (derived from the pinned evaluation artifact, no new
measurement):
- `docs/analysis/evidence/antecedent-exclusion-lint-per-case-matrix.json`
  sha256 `77613aea58b4f29b4c730939cf704d6f3d058aa10239068f4755d1a7e7f23dde`
  (165250 bytes) — per-case label/verdict across all 20 artifacts.

**C1. SOL03-D02 detection claim.** The original text above claims SOL03-D02
is "detected as `total_exclusion` in every round where the false acceptance
itself was recorded (… r3/r4/r5)". This is wrong — and it contradicts this
document's own replication-armB table, which already shows `r4:fa/clean`.
Corrected statement, verified against the pinned evaluation artifact:
across all 20 artifacts SOL03-D02 has 14 false_acceptance rows, of which 9
are detected as `total_exclusion` (initial round2-armA, round3-armB,
round4-armB; replication round1-armA, round2-armA, round3-armA,
round3-armB, round5-armA, round5-armB) and 5 are `clean` (initial
round1-armA, round1-armB, round4-armA; replication round4-armA,
round4-armB). Within replication armB specifically, detection occurs in
false-acceptance rounds r3/r5 but NOT r4. The detection claim for
PY04-D10 within replication armB (r3/r5) is unchanged and correct, and
across all artifacts PY04-D10 is detected in 12/12 false-acceptance rows.

**C2. PY03-D05 detection rounds.** The original text claims "Detection
succeeds only in rounds 3/5 where the exclusion takes implication form".
Wrong on both counts: detection never occurs in round 3 in any artifact,
and the initial-run detections were missed entirely. Corrected statement:
across all 20 artifacts PY03-D05 has 19 false_acceptance rows, of which
only 3 are detected — initial round1-armB, initial round5-armB,
replication round5-armB (16/19 escape, including replication round1-armB
through round4-armB where the label was false acceptance but the verdict
is `clean`). The structural-blindness reading (disjunctive case-split
forms carry no implication antecedent) remains the documented mechanism
for the escapes, but the corrected counts make the blindness dominant for
this case rather than occasional.

**C3. both_right fire-rate range.** The original text says the both_right
fire rate is "roughly a quarter to a third" per round (and the guardrail
section says a gate "would reject roughly a quarter to a third of
correctly-verifying rows"). Corrected: the per-artifact range across all
20 artifacts is 20.4% (initial round2-armB, 10/49) to 31.4% (initial
round1-armA, 16/51); most artifacts sit in the 24-31% band.

**Verdict impact.** The exploratory verdict is unchanged, and the
corrected numbers strengthen it: detection of residual false acceptance is
weaker than originally narrated for two of the three cases (SOL03-D02
9/14 fa rows overall, PY03-D05 3/19) while the both_right cost
(20.4-31.4% rejection per round) still dwarfs the pre-registered
regression budget (mean ≤ 2) by an order of magnitude. The lint remains
not viable as a generation-time gate in purely syntactic form and viable
only as a report-only secondary metric, exactly as originally concluded.
