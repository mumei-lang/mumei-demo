# Iteration-2 round-7 design input

Date: 2026-12-06
Status: design-options handoff for session 43; no round-7 execution or pre-registration here

## Boundary and source discipline

This document structures design choices only. It does not execute generation or measurement, does not inspect round outcome artifacts beyond the public round-6 measurement report, and does not claim correctness, adequacy, generation quality, semantic equivalence, copy intent, defect absence, resolution truth, separation, productivity, or outcome quality.

Series numbers are taken only from the public report `docs/analysis/2026-12-06-iteration2-round6-measurement-report.md`: round-6 byte-identical copy 1/31 (3.2%) vs round-5 15/31 (48.4%); alpha-renamed semantic copy 0/31; training resolution 12/27 (44%) vs round-5 6/17 (35%); refusal 44/75 (59%) vs round-5 10/41 (24%); confirmatory and auxiliary measured rows both zero; TS04-D01 negative control 0/5.

## Design issue 1 — refusal-rate interpretation and reversibility

Open question: whether the 59% refusal rate means some specimens are copy-only-solvable under the current model/instrument or whether the model over-applies the prohibition. Round-6 explicitly does not adjudicate this.

| option | design | what it can test | principal risk |
|---|---|---|---|
| A. direct reversal | restore the pre-prohibition guidance posture while keeping the 75-row corpus and 5-run structure fixed | whether refusals fall and whether natural copy-shaped rows/resolution return when the prohibition is removed | prior exposure/instruction hysteresis; exact pre-prohibition conditions cannot be perfectly recreated |
| B. randomized prohibition cells | randomly assign rows to prohibition/no-prohibition guidance in the same round | direct internal contrast | contamination across rows, small cells, and complex blind/audit accounting |
| C. specimen-targeted reversal | reverse only for the seven full-refusal specimens | focused cost probe | selection on the outcome; not comparable to full-cohort series |

Recommended: **A**, with refusal rate, semantic-copy tier distribution, resolution distribution, and negative-control retention pre-registered as joint endpoints. B is statistically attractive but operationally fragile at this cohort size; C is useful only as auxiliary exploration and must not be mixed into confirmatory denominators.

## Design issue 2 — confirmatory/auxiliary zero-cohort statistical power

Round-6 confirmatory and auxiliary cohorts each contributed zero measured rows because every row was generation-refused. Zero measured rows means no statistical power for those cohort questions. The correct round-6 treatment was exact zero-cohort reporting without imputation; that treatment should remain mandatory.

| option | design | consequence |
|---|---|---|
| A. preserve cohorts unchanged | keep the same rows and report exact measured/refused counts again | maximal comparability; another full-refusal round contributes no measured evidence |
| B. replace or relax rows to force adoption | alter specimens/guidance until rows generate | destroys comparability and risks refusal-rate optimization, which prior pre-registrations prohibit |
| C. power-first extension | retain existing cohorts and add separately labeled extension rows sized from a pre-registered power target | preserves history while creating a path to measurable evidence; extension rows must not be pooled retrospectively with legacy denominators |
| D. stop measuring those cohorts | declare the question out of scope | honest but abandons the confirmatory/auxiliary measurement objective |

Recommended: **C**. Before round-7, pre-register the exact estimand, denominator rule, refusal handling, minimum measured-row target, and confidence-interval method. Do not convert refusals into denominators or infer success/failure from them. If full refusal recurs, report zero power rather than treating the round as negative evidence.

## Design issue 3 — natural semantic-copy measurement

Round-6 M4 is instruction-compliance measurement because the guidance stated the copy definition. It is not commensurable with rounds 1–5 as naturalistic copy-tendency measurement.

| option | design | measurement meaning |
|---|---|---|
| A. keep explicit prohibition | continue round-6 guidance | measures compliance with the instruction, not natural tendency |
| B. remove prohibition entirely | return to naturalistic generation conditions | closest available natural-tendency measurement, but loses the protective intervention |
| C. high-level prohibition without tier details | prohibit copying abstractly while independently measuring canonical tiers | intermediate construct; still instruction-affected, but avoids telling the model exact evasion boundaries |
| D. split lanes | run a production/protection lane with prohibition and a separate measurement lane without prohibition | separates operational protection from natural measurement; doubles generation cost and requires strict non-pooling |

Recommended: **D** when both questions matter; otherwise choose explicitly between A and B rather than treating either as a substitute for the other. If split-lane cost is unacceptable, C is the least misleading single-lane compromise, but it must be labeled instruction-affected rather than natural.

## Round-7 pre-registration requirements for any selected option

- fix corpus, run count, model, decode settings, policy digest, machinery revision, and executor/z3 pins before generation;
- state whether each copy metric is instruction-compliance, instruction-affected, or natural-tendency evidence;
- pre-register refusal as a first-class outcome and prohibit retry/refusal-rate optimization;
- keep exact coverage accounting: adopted and generation-refused rows disjoint and exhaustive;
- retain negative controls and report them separately;
- keep confirmatory, auxiliary, training, held-out, and any extension cohorts non-pooled unless the pooling rule is fixed before generation;
- preserve supersession-not-rewrite for freeze, bundle, sidecar, and report corrections;
- state whether the generation role remains blind to round-7 outcomes and which public reports may be used for design input.

## Handoff to session 43

Session 43 should select or reject these options and convert the selected design into a round-7 pre-registration. This document intentionally does not select final endpoints or execute any part of round-7.
