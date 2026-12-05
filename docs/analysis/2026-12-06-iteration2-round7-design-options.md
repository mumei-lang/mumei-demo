# Iteration-2 round-7 design options — structural analysis

Status: design draft for orchestrator review. No execution, no pre-registration
commitment here — authorization follows design review. Builds on the round-7
design input (`2026-12-06-iteration2-round7-design-input.md`, session 54) and
the round-6 measurement report. Scope: design structure only — never
correctness, adequacy, or generation-quality claims.

## 1. Structural implications of the three design issues

### Issue 1 — reversibility test (recommendation: direct reversal, option A)

Structure: round-7 restores the pre-prohibition guidance posture (R2-era text
without the R3 copy-prohibition block) while pinning **everything else
identical to round-6** — same 75-row corpus, same 5-run structure, same
executor/z3/policy frame, same machinery. The *only* intended difference from
round-6 is guidance content.

What this makes measurable: if refusal collapses from 59% back toward the
round-5 range and copy-shaped rows reappear, the prohibition was binding on
behavior — the round-6 compliance reading is confirmed as causal, not
coincidental generation variance. If refusal stays high without the
prohibition, the round-6 refusal wave was not instruction-driven — a deeply
informative negative result about what the instrument measures.

The hysteresis caveat is structural, not fixable: the model's generation
distribution may be altered by having once seen the prohibition (in-context
learning does not apply across sessions, but guidance-text overlap and any
prompt-template residue can carry instruction memory). This must be
pre-registered as a confound with a reading rule: reversal-copy-return is
interpretable; reversal-without-copy-return is ambiguous between
hysteresis and non-instructional refusal causes.

Option B (randomized cells) rejected: contamination across rows within one
generation session is uncontrollable at 75 rows, and blind accounting becomes
per-row rather than per-round — the audit complexity cost exceeds the
statistical gain at this cohort size. Option C (specimen-targeted reversal)
rejected as primary: selection on the outcome. It may run as explicitly
non-confirmatory auxiliary exploration only if pre-registered as such.

### Issue 2 — zero-cohort power (recommendation: power-first extension, option C)

Structure: keep confirmatory/auxiliary legacy rows untouched (comparability)
and append **separately labeled extension rows** sized from a pre-registered
power target. Extension rows are a distinct cohort label — never pooled with
legacy denominators after the fact.

Corpus implication: extension means new specimens or new runs. Two sub-options:
- C1 corpus extension: author additional surface-variant cases for the
  confirmatory/auxiliary defects (round-6 authoring machinery generalizes —
  same canonical conjunct-set equality verification), extending runs 5→7 for
  those defects only. Cost: per-cohort run-count asymmetry must be recorded;
  corpus version bumps again.
- C2 cohort recomposition: add *new defects* to the extension cohorts rather
  than extending existing ones. Cost: new specimen authoring is heavier and
  defect-selection choices become pre-registration-critical (selection on
  ease-of-generation would corrupt the power estimate's meaning).
Recommendation: **C1** — reuses verified authoring machinery, keeps defect
population constant, and the asymmetry is a recordable design fact rather
than a confound.

Power target honesty: with round-6's 59% refusal rate, a cohort needing k
measured rows must pre-register n generation rows with n sized by an explicit
assumed adoption rate. If the reversal (issue 1) succeeds, adoption rates rise
and power is achievable; the two issues interact and the interaction must be
in the pre-registration — extension sizing depends on the assumed post-reversal
refusal rate, stated as an assumption with a sensitivity range, never as a
point estimate disguised as certainty.

Options A/B/D rejected per the input document's reasoning, adopted verbatim:
A wastes a round on probable repeated zero-power; B is refusal-rate
optimization, prohibited; D abandons the measurement objective honestly but
unnecessarily while C exists.

### Issue 3 — natural copy measurement (recommendation: split lanes, option D)

Structure: two generation lanes in one round —
- **protection lane**: carries the R3 prohibition (or its round-7 variant);
  produces operationally useful strengthened candidates
- **measurement lane**: carries no prohibition — naturalistic conditions;
  measures natural copy tendency on the same corpus

Non-pooling is absolute: lane identity is part of every row key's metadata,
cross-lane comparisons are cohort-level statistics only, never row-level
pairing, and any artifact mixing lanes without labels fails closed.

Cost honesty: generation volume doubles (150 row-generations for the 75-row
corpus). The round-6 refusal experience shows many rows produce no candidate
— doubling does not double measured rows; it doubles generation cost for a
measured-row yield that is itself a measurement question.

Interaction with issue 1: if round-7 runs the reversal (prohibition removed
entirely), the protection lane *is* the reversal-negative arm and the split
lanes collapse into one — the designs overlap. **This interaction forces a
design choice: round-7 cannot cleanly run both the full reversal test and the
split-lanes measurement in their simple forms** (see never-combine below).
The coherent combined design: split lanes where the protection lane keeps R3
and the measurement lane reverses to naturalistic — then the measurement lane
*is* the reversal test arm, and issue 1's reversal question is answered by
the lane contrast rather than by round-over-round comparison. This is the
recommended unified structure: **one round, two lanes, the lane contrast
answers reversibility and the natural-measurement question simultaneously**.

## 2. Pre-registration epistemic content — what must be written in advance

For each copy metric, the pre-registration must state verbatim which
epistemic class it belongs to:
- instruction-compliance evidence (protection lane M4/M5/semantic-copy tiers)
- natural-tendency evidence (measurement lane tiers — the first truly natural
  semantic-copy measurement in the series, since rounds 1–5 predate the
  alpha-renaming tier machinery)
- instruction-affected evidence (anything in between — must not appear in
  round-7's clean design; if the design changes, any hybrid must be labeled)

Additional required pre-registration content:
- hysteresis confound reading rule (issue 1) verbatim
- extension-cohort power assumptions as ranges with sensitivity statements
- lane-contrast estimands: which lane-level differences are the primary
  endpoints (copy tier distribution contrast, refusal rate contrast,
  resolution rate contrast) and which are auxiliary
- negative-control behavior expectation per lane: TS04-D01 must remain
  unresolved in *both* lanes; a negative-control resolution in either lane is
  an instrument alarm, not a success
- refusal-rate optimization prohibition, carried verbatim from rounds 5–6
- the non-pooling rule and the lane-labeling fail-closed requirement
- digest pins for corpus, policy, executor, z3, machinery revision —
  fixed before generation, with the blind boundary statement naming exactly
  which public reports the generation role may use as design input

## 3. Never-combine constraints (inherited + new)

Inherited, carried verbatim:
- never combine reversal with a *weakened-but-present* prohibition in the
  same lane and call it natural measurement — the measurement lane is either
  clean or the lane is mislabeled
- refusal-rate optimization prohibited — no retry loops, no specimen
  substitution to force adoption, no denominator imputation
- mid-round guidance change prohibited per lane
- prohibition variants must never be mixed within a lane without lane-split
  labeling (the round-6 never-combine rule generalized to lanes)

New for round-7:
- never pool protection-lane and measurement-lane rows in any denominator
- never interpret the measurement lane's copy rate as a series continuation
  of rounds 1–5 without the corpus/history caveat — rounds 1–5 had no
  semantic-copy tier machinery, so cross-era comparisons are byte-tier only
- never run specimen-targeted reversal inside the confirmatory structure —
  auxiliary exploration only, labeled

## 4. Corpus/rows implications

- base corpus: 75 rows, unchanged specimen bytes (round-6 immutability
  invariant carried — corpus versioning rules, #705 design)
- extension rows under C1: confirmatory+auxiliary defects gain runs 6/7 as
  new surface variants — sized by the pre-registered power target; rough
  scale: 10 defects × 2 new runs = 20 new rows per lane, corpus total 95 rows
  per lane, 190 row-generations across both lanes. Final numbers belong to
  the pre-registration, sized from the power analysis, not this document
- corpus version: the extension bumps the corpus minor version again; the
  version pin must appear in every manifest per the candidate-ID stability
  design's corpus versioning rule
- runs-per-defect asymmetry (training/held_out at 5, confirmatory/auxiliary
  at 7) is a recorded design fact — machine-checkable in the freeze input,
  never a hidden inconsistency

## Recommendation summary (for orchestrator decision)

1. unified split-lanes design: protection lane (R3 retained) + measurement
   lane (naturalistic reversal) — the lane contrast answers the
   reversibility question and produces the first natural semantic-copy
   measurement in one round
2. power-first extension via C1 (surface-variant runs 6/7 for
   confirmatory/auxiliary defects), sized by pre-registered power target
   with sensitivity ranges
3. corpus 75 base + extension rows per lane; both lanes generate the full
   extended corpus — total generation volume ~190 rows, honestly costed
4. epistemic classes pre-registered per metric per lane verbatim

Alternative if generation cost is prohibitive: single-lane direct reversal
(issue 1 option A) with extension — simpler, cheaper, but loses the
protection lane's operational output and the within-round lane contrast,
falling back to round-over-round comparison with its generation-variance
confound. The unified design is recommended unless cost binding.
