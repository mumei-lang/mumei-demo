# Antecedent-vacuity mutation operators: implementation + offline validation (2026-12-06)

Operator family built per the intervention candidates in
[the mechanism classification](2026-12-06-mechanism-classification.md)
(candidate 3). No LLM measurement — validation runs re-verify fixed ports
against the digest-pinned replication artifacts only.

## Operator design

For each input-domain implication antecedent `g` in the ensures
(`(g) => P` or bare-nested `(g => P)`; output-conditional `result.ok => …`
excluded as outcome- rather than input-domain conditionalization) and each
validation-branch happy payload `H`, the mutant rewrites `H` into
`if (g) { H } else { Hc }` with `Hc` corrupting the first integer literal
(+1, boolean flip fallback): correct behavior inside the contracted region,
wrong behavior only in the antecedent-excluded region. A contract vacuous
there cannot kill it; unconditional coverage can.

Honest reachability boundary (pre-committed in code comments): when the
body's own validation already rejects all `g`-false inputs, the corrupted
arm is unreachable and the mutant survives trivially — surviving rows are
upper bounds, reported never hidden.

## Validation against pinned artifacts (replication rounds 1-5, arm B)

Inputs: vendored replication artifacts pinned in
[the multi-round comparison](2026-12-06-multiround-prompt-comparison.md).

### Detection of the known implication-shifted exclusion cases

| case | rounds in fa | mutants generated | survived |
| --- | --- | --- | --- |
| PY04-D10 | 3, 5 | 1 per round | **detected both rounds** (1/1 survived each) |
| SOL03-D02 | 3, 4, 5 | rounds 3, 5: 1; round 4: 0 | **detected in rounds 3, 5**; round 4 not structurally applicable (that round's contract has no input-domain implication — the exclusion took a different shape) |
| PY03-D05 | 1-5 | rounds 3: 7, 5: 1; rounds 1, 2, 4: 0 | **detected in rounds 3 (2 survived) and 5 (1 survived)**; rounds 1/2/4 not structurally applicable — those rounds' contracts use disjunctive case-split or boundary-only forms, not implication antecedents |

Detection boundary, stated plainly: the operator discriminates only the
implication-form exclusion mechanism. Where the same semantic exclusion is
expressed as disjunctive case-splits (PY03-D05 rounds 1/2/4), no antecedent
exists to target and the operator is structurally blind — coverage of the
residual-fa population is therefore partial by construction, never a
completeness claim.

### False positives

Surviving vacuity mutants in cases NOT in the replication fa set: 4 cases —
GO01-D02 and GO01-D03 (persistent, all 5 rounds, 1 surviving mutant each;
GO01-D03 round 4: 4), GO01-D07 (round 1 only), GO02-D03 (rounds 3-5).
All four are `both_right` cases. Two readings, both honestly possible and
not separable without input-space reachability analysis (future work):
(a) reachability noise per the operator boundary above, or (b) genuine
vacuous regions in otherwise-correctly-verifying contracts — a both_right
label means the fixed port verifies and the buggy port fails, not that the
contract covers every input unconditionally. Rate across the measurable
population: 4/71 cases worst-case; the persistent two (GO01-D02/D03)
account for most rows.

## Output artifact pins

- `antecedent-vacuity-validation-round1-armB.json` sha256 `c24a0396f2c20f09faa28d2a97f0ba2c947c1a5f43c3bd5fe39440d4f7acde32` (23458 bytes) — validation measurement output for replication round1-armB
- `antecedent-vacuity-validation-round2-armB.json` sha256 `24e9b61aa3b6ca608755fbc5c6a6056e47ea9fb3a2846816a79838c7858ac8f7` (32727 bytes) — validation measurement output for replication round2-armB
- `antecedent-vacuity-validation-round3-armB.json` sha256 `0e53436a1fd3c09dfb3861efed2e7e69602d67fac3de3135cefcec3c007c0231` (29279 bytes) — validation measurement output for replication round3-armB
- `antecedent-vacuity-validation-round4-armB.json` sha256 `c5481d5420683505c1beb35ebd3727c243b9b71d0bb11979b216fa153521faad` (27477 bytes) — validation measurement output for replication round4-armB
- `antecedent-vacuity-validation-round5-armB.json` sha256 `b42b53ecdc1fe5a52b51edba9b8e4601b883bf03c0c7dfb0101bb0982d1f1298` (29904 bytes) — validation measurement output for replication round5-armB

## Guardrail impact

None — measurement machinery only, report-only, never a gate input. The
operator exists to give the next pre-registered prompt round (candidate 2)
a mechanical discriminator for antecedent vacuity so that round can measure
whether refined guidance reduces implication-shifted exclusion, rather than
inferring it from raw false acceptance alone.
