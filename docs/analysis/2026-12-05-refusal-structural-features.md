# Structural features of refusal-inducing defects — round-2 hypothesis analysis

Status: blind-safe hypothesis analysis using **only** benchmark case metadata (the
uniform-blind generation input). No outcome artifacts of any round were read. All
statements about why the model refused are hypotheses — the model's reasoning is
unobservable, and this document never presents inference as fact. Sample: the 29
round-2 rows across 11 defects; refusals observed in the 3rd/4th generation attempts
(recorded verbatim in the orchestrator transcript).

## Data (verbatim metadata, refusal status across both attempts)

| defect | requires | ensures (abridged) | struct fields | fields constrained in ensures | refused? |
|---|---|---|---|---|---|
| GO03-D06 | `true` | `result.sessions == 0` | epoch, sessions | sessions only | yes |
| PY03-D03 | `true` | `closed => !result.ok` | ok, moved | ok only | yes |
| RS01-D04 | `recipients >= 0` | `recipients == 0 => !result.ok` | ok, value | ok only | yes |
| RS03-D02 | `true` | `(cells != 0) \|\| (!result.ok)` | ok, value | ok only | yes |
| SOL01-D07 | `true` | two-clause fee/owed constraint | ok, owed | both | yes |
| SOL03-D08 | `true` | `(result.ok => transfer_ok) && ...` | ok, owed | both | yes |
| PY01-D10 | `true` | `result.ok => (value > 0 && result.value == value)` | ok, value | both | no |
| PY05-D01 | rich bounded (lo/hi/x) | clamp equality | (scalar result) | n/a | no |
| TS01-D07 | `true` | detailed case analysis incl. `result.value == value` | ok, value | both | no |
| TS03-D04 | `true` | `result.ok => quantity > 0` | ok, value | ok only | no |
| TS03-D09 | rich bounded (amount/percent) | guarded exactness | ok, value | both | no |

## Hypotheses, with their counterexamples — none is confirmed

### H1: unconstrained struct output fields force invention, and invention now conflicts with anti-over-strengthening guidance

Under the round-2 guidance, exact-result equalities are restricted to fields the
reference ensures already constrains (G5), out-of-contract invention is banned (G2),
and requires may not be weakened (G1). For a contract that constrains nothing about an
output field (epoch, moved, value), strengthening without invention is nearly
impossible — yet the strengthening mandate remains. A blind model facing an
unsatisfiable instruction set can honestly declare FAIL.

Supports: GO03-D06, PY03-D03, RS01-D04, RS03-D02 all have exactly-one-of-two-fields
constrained and all refused.
Counterexample: **TS03-D04** has the identical shape (ok constrained, value
unconstrained, requires `true`) and never refused. H1 alone does not explain the data.

### H2: trivial-requires contracts (`requires = true`) leave no lawful strengthening axis at all

When requires is already `true`, the overflow-guard axis ("conjoin boundary exclusions")
is the only requires-side move the principles offer, and it applies only where
arithmetic exists. If the ensures side is simultaneously sparse (H1), the model may
find no lawful move that constitutes "strengthening" — every candidate either invents
(banned) or is vacuous (not strengthening).

Supports: all six refusing defects have `true` or near-trivial (`recipients >= 0`)
requires.
Counterexamples: **PY01-D10 and TS01-D07 also have `requires = true`** and never
refused. H2 alone does not explain the data either.

### H3 (conjunction hypothesis): refusal requires BOTH a trivial requires AND the absence of any exact-relation anchor in the reference ensures

The distinguishing feature of the calm requires-`true` cases (PY01-D10, TS01-D07) is
that their reference ensures already contain an exact relation — `result.value == value`
— i.e. the reference contract itself demonstrates what exactness looks like for this
specimen. The model can tighten around an existing anchor without inventing exactness
for unconstrained fields. In TS03-D04 the anchor is absent — but note TS03-D04's
ensures still relates output to input (`quantity > 0` involves the input value domain).
The refusing set lacks any input-output exact relation entirely: their ensures are
purely about flag/field states (`!result.ok`, `sessions == 0`) with no equality tying
outputs to inputs.

Supports: consistent with all 11 defects in the sample — every refusing defect lacks an
input-output equality anchor; every calm defect has one (PY01-D10/TS01-D07
`result.value == value`; PY05-D01 `result == x` conditional; TS03-D09 exactness clause;
TS03-D04 borderline via quantity-domain relation).
Weakness: TS03-D04's classification under this hypothesis is borderline, and with 11
defects the conjunction cannot be distinguished statistically from simpler rules. This
is a hypothesis for round-3 guidance design, never a finding.

### H4: language/specimen-family confound

All rust and solidity defects refused; all typescript defects did not; python is mixed.
This is equally consistent with per-specimen contract authoring style (typescript
specimens happen to ship richer reference ensures) as with any language factor. No
causal claim is made; the confound is recorded because corpus design (separate lane)
should not mistake a language artifact for a contract-shape effect.

## Implications for next-round guidance (hypothesis-level, never recommendations to implement here)

I1. If H3 holds, the guidance creates an honesty trap exactly where strengthening is
    most needed: the sparser the reference contract, the more invention strengthening
    requires, and the more the anti-invention clauses forbid. FAIL declarations are the
    *correct honest output* under this tension — the refusal-aware coverage decision
    (treating refusal as a first-class outcome category) is the right frame, and these
    results are consistent with it.
I2. A guidance revision that resolves the tension must give the model a lawful move for
    sparse contracts — e.g. explicitly permitting relational (non-exact) strengthening
    on unconstrained fields (ordering, sign, monotonicity, domain-range relations)
    rather than leaving the impression that only exactness/ranges on constrained fields
    are allowed. Whether such relaxation re-opens the round-1 regression shapes is a
    measurement-design question for the orchestrator, not answered here.
I3. Refusal clustering at defect level across non-deterministic runs (RS01-D04,
    RS03-D02 refused in both attempts at least once per run) is consistent with a
    structural rather than purely stochastic cause — but row-level non-reproducibility
    (GO03-D06 run1 refused once, adopted once) shows the outcome is jointly determined
    by structure and sampling variance. Both statements are observations, not proof.

## Boundary

11-defect convenience sample, binary refused/not classification, no statistical power.
Metadata-only analysis; no outcome data used; no causal claims; nothing here is
evidence about correctness or adequacy of any artifact.
