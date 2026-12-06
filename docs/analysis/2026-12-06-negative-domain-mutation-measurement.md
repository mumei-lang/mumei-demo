# Negative-domain mutation-sensitivity measurement (2026-12-06)

Implementation and first measurement of the pre-registered negative-domain
operator family
([pre-registration](2026-12-06-negative-domain-mutation-operators-preregistration.md),
mumei-demo#747). Scope: contract-sensitivity evidence only — never semantic
equivalence, correctness, extraction fidelity, business adequacy, or a CI
gate.

## Artifact pins

| artifact | sha256 |
| --- | --- |
| `proofs/mutation-survival/negative-domain-sensitivity.json` — **superseded in place by later benchmark epochs; the measured bytes of this record are vendored at `docs/analysis/evidence/negative-domain/baseline-epoch-sensitivity.json`** | `fb5bc53c557db3420554150440381134fa59ef76b20bc1a40164b1fa8a51e64d` |
| benchmark outcome input `proofs/results/llm-contract-openai__gpt-6-luna.json` | digest-pinned inside the artifact as `benchmark_digest` — labels are inputs, never recomputed |

Measurement environment: mumei binary `fb5b4652` (mumei 0.7.3), z3
`/opt/z3-4.14.1/lib`, timeout 30s per mutant (pre-registered), 8 parallel
workers, max 24 mutants per case (pre-registered caps, never hit — largest
case yielded 9 mutants).

## Operator implementation record

Pre-registered operators, structurally implemented against reference fixed
port bodies:

- validation branch: rejection carrying `ok: false` in either the then-payload
  (rejection-form condition) or the else-payload (acceptance-form condition),
  including explicit leading-negation `!(…)` acceptance conditions — polarity
  decides both enforcement attribution and the widening direction, and the
  fall-through substitution keeps the HAPPY payload of the branch's own form
- **drop-lower-bound / drop-upper-bound**: remove one enforcing comparison
  clause; single-clause conditions degenerate to whole-branch removal
- **widen-bound**: shift the bound constant one unit in the direction that
  weakens rejection (`<= 0` → `<= -1`; `> 1000` → `> 1001`)
- **drop-rejection-path**: remove the entire validation branch — execution
  falls through to the happy path for out-of-domain input

**Interpretation decision (recorded before measurement, outcome-blind)**:
the pre-registration's operator signs are illustrative; its semantic anchors
are the parenthetical examples ("negative-input rejection"). Classification
is by what a rejection clause ENFORCES, not the sign in the rejection
condition: rejecting `x <= C` enforces a lower bound. Recorded here because
the pre-registration fixes the family, and this reading is the only one
consistent with its own example.

Known structural limits (honest absence, consistent with port-fidelity
machinery): arithmetic comparison operands (`stock + packs * per_pack > N`)
and reversed constant-first comparisons are invisible to the simple-clause
matcher; non-comparison rejections (`!valid`) yield only drop-rejection-path.
When two operator families converge on identical mutant text (single-clause
bound validation), each keeps its own row — per-operator attribution stays
semantically exact rather than one family silently swallowing the other.

## Results

Cohort: same pre-registered buckets as the defect-directed slice (sorted-id
sampling where incomplete): false_acceptance 4, both_right 10,
false_positive 5, inconclusive 2 — 21 cases, of which 10 measured, 10
inapplicable (no validation structure — never counted as kills), 1
not_established.

| bucket | measured | killed | survived | mean mutation score |
| --- | --- | --- | --- | --- |
| false_acceptance | 3 | 0 | 14 | **0.000** |
| both_right | 4 | 11 | 4 | 0.688 |
| false_positive | 4 | 13 | 0 | 1.000 |
| inconclusive | 0 | — | — | n/a |

**The separation is large and in the hypothesized direction**: contracts
that falsely accepted the defect (the domain-shrinking weak-contract
population of the root-cause analysis) survive boundary-validation mutations
at 100% (0 killed / 14 survived across three measured cases) — the contract
does not constrain the excluded region, so breaking the boundary changes
nothing the verifier can see. false_positive contracts
kill everything (1.000); both_right contracts kill most (0.688). Within the
finite limits of this slice, boundary-mutation survival separates the
false-acceptance population from the rest.

### Hypothesis evaluation (pre-registered)

Contracts with domain-shrinking evidence rows should show LOWER kill rates
for boundary mutations. Observed: with-rows mean score 0.614 over 11
measured cases; **without-rows measured cases: 0** — every measured contract
in the cohort carries at least one domain-shrinking evidence row, so the
comparison arm is empty and the pre-registered contrast is not directly
evaluable on this cohort (with-rows mean score 0.614 over 11 measured cases).
The bucket-level separation above is the reportable evidence; the empty contrast is recorded honestly rather than
papered over. Whether the evidence rows discriminate within the measurable
population requires a cohort where some measured contracts carry no rows —
a corpus-property observation, not a measurement failure.

### Vacuity-control independence

Positive control: GO01-D02 (both_right, strong contract) kills 7/7 boundary
mutants — the instrument is not simply reporting survival everywhere.
Vacuity-control outcomes per case are carried in the artifact rows.

## Measurer-defect correction record (within this PR iteration, pre-merge)

Review of the first implementation in this PR found four measurer defects;
the numbers above are the RE-measurement with the corrected measurer against
the same digest-pinned benchmark outcome input:

1. **Negated acceptance conditions inverted the widening direction** —
   `!(percent >= 0 && percent <= 100)` (TS03-D09) was clause-matched without
   the negation, so "widening" mutations actually narrowed the accepted range
   (0 → 1, 100 → 99 — a stronger rejection, trivially killed). Corrected:
   polarity-aware enforcement and widening; the false_acceptance mean score
   moved 0.222 → 0.067, strengthening rather than weakening the separation.
2. **Parallel-verification workdir collision** — distinct clauses of one
   condition share operator name and replacement-span start, so position-keyed
   work directories collided and parallel verifies overwrote each other's
   mutant file (GO01-D02's two spurious `invalid` rows). Corrected to
   index-keyed workdirs; GO01-D02 now measures 7 killed / 0 invalid.
3. **Else-side rejection invisible** — reference bodies that reject in the
   else-payload (SOL01-D02) were misclassified inapplicable. Corrected:
   polarity-aware branch detection; false_positive measured cases 3 → 4.
4. **All-invalid cases dropped from invalid accounting** — cases whose
   mutants are all invalid (RS01-D12, 3 invalid) reported not_established
   without contributing their invalid counts to bucket aggregation.
   Corrected: mutant-row counts aggregate independently of case status.
5. **Negated-branch fall-through substituted the rejection payload** — the
   polarity flip of correction 1 also flipped which payload the
   drop-rejection-path mutant kept, so `!(good) { reject } else { happy }`
   produced a mutant rejecting EVERY input rather than none (TS03-D09).
   Corrected: the happy payload is tracked at branch detection, independent
   of clause polarity. The false_acceptance mean moved 0.067 → 0.000 —
   the corrected mutants are pure rejection-disabling and uniformly survive
   domain-shrinking contracts, exactly as hypothesized.

The corrected measurer is covered by regression tests for each defect class.
The first measurement's numbers never merged to main — this document records
the correction because the measurement record itself must show why its own
numbers are what they are.

## Exit-target interpretation decision (recommended decision, implemented)

Per the orchestrator allocation, the contract-benchmark exit target
"false acceptance ≤ 1/71" is interpreted as follows, with the rationale
recorded here and mirrored to the tracking issue:

- **Primary metric — raw false acceptance** (generation outcome: contract
  verifies the fixed port while its behavior still diverges). This is the
  generation-quality target and cannot be moved by inspection machinery.
- **Secondary metric — evidence-surviving false acceptance** (raw false
  acceptance rows that remain consumer-acceptable AFTER the domain-shrinking
  evidence rows are reviewed). The root-cause analysis showed the dominant
  mechanism is generation-side domain shrinking, which verification-side
  strengthening cannot fix; the evidence lint makes it consumer-visible, so
  the consumer-rejectable fraction is an adoption-path metric, not the exit
  target itself.

Rationale: conflating the two would either make the exit target trivially
achievable by inspection (dishonest) or impossible by construction
(unactionable). Keeping raw as primary preserves the measurement's meaning;
the secondary metric quantifies how much of the residual risk the
consumer-visible evidence already covers.

## Trust boundary (verbatim from the artifact)

Finite mutation survival is contract-sensitivity evidence only — not
semantic equivalence, correctness, extraction fidelity, business adequacy,
or a CI gate; benchmark outcome labels are digest-pinned inputs, never
recomputed or re-judged; invalid/timeout mutants count in neither
denominator; cases without validation structure are inapplicable, never
kills.
