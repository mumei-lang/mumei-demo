# machine-TV solver budget escalation realignment (mumei#1570/#1571/#1573)

> **Correction (same-day, upstream root-cause by 8889)**: the analysis below misread the direction of the error. The OLD binary's `machine_outside_profile` was itself a mislabel — fast-tier budget exhaustion left guard feasibility `unknown`, which collapsed to `OutsideProfile("conditional_call")` without the guard ever being shown input-dependent. The NEW binary's `inconclusive` is the *correct* classification: escalation determines all guards (the call is not conditional), and the remaining inconclusive is genuine equivalence hardness. There is no structural problem of escalation interfering with profile-boundary determination, and no information-precision regression — the transition is a mislabel corrected, plus a real per-case cost increase. Sections below are retained for the measurement record; read them with this correction.


Measurement of consumer-surface impact for three upstream merges, measured together with the final develop binary (`7e9b954`, POLICY 55). Separation attribution uses per-case observation plus a pre-merge backup binary comparison. All measurement sequential; no concurrent load.

## machine-TV stability harness (71 pins)

Repeat stability: zero outcome changes between the two repeat runs (input_changes empty). Exactly three pin transitions, all in fixed-side native outcomes:

| case | before | after | attribution |
|---|---|---|---|
| PY02-D08 | inconclusive | accepted | #1571 (predicted: branch-merged nonlinear equivalence now proven) |
| RS03-D03 | inconclusive | accepted | #1571 (predicted) |
| GO02-D01 | machine_outside_profile | inconclusive | #1571 budget escalation side effect — regression in information precision, see below |

Aggregate: fixed accepted 55→57, inconclusive 3→2, machine_outside_profile 1→0. Zero false acceptance throughout. TS02-D05 recheck layers: no transition observed in this measurement (#1573's widening did not change TS02-D05's machine-TV-layer honest inconclusive; its recheck-source/LLVM improvement is upstream of what this harness surfaces).

## GO02-D01 root cause (the unexpected regression)

Reproduced with a pre-#1570 backup binary on the single case:

- **Old binary**: `accept_object` exit 3 in 1.3 s, then `recheck_machine_tv` **succeeded in 2.1 s** and established the function as out-of-profile (`conditional_call` — a profile boundary). Honest answer: `machine_outside_profile`.
- **New binary**: `accept_object` burns the escalated budget (97.3 s, exit 3), and `recheck_machine_tv` then fails to establish the out-of-profile shape within 68.6 s (exit 3). Fallback answer: `inconclusive`.

Mechanism: budget escalation does not help profile-boundary cases — `conditional_call` is a structural boundary, not a budget problem. The escalated acceptance attempt consumes the full budget first, and the recheck no longer reaches the out-of-profile determination, so the answer degrades from the precise `machine_outside_profile` to the vaguer `inconclusive`. Cost per run for this case went from ~3.5 s to ~166 s. `inconclusive` remains technically honest (nothing false is claimed), but information precision regressed: the consumer can no longer distinguish "structurally out of profile" from "budget-limited". Worth upstream consideration: attempting the cheap out-of-profile recheck before the expensive escalated acceptance, or capping escalation when a profile-boundary shape is detected early.

## specimen audit lane

Outcome diff versus pre-realignment: detection counts byte-identical per specimen (the audit verdict surface is unaffected). Wall time 108 s → 105 s — inside the same-binary noise band (±4%), no cost drift. Scoreboard cascade re-run (`run_baselines.py --rescore` + `compare_arms.py`): mumei-only arm detection 37 (22%), fixed false alarms 0 — unchanged; LLM arms unchanged. README updated by the cascade.

## contract bench

Recorded in the PR body from the `--check` run against the final binary.

## separation note

#1570 (while-exit soundness) shows no observable consumer-surface transition in this measurement — expected, since it is a soundness fix that only bites when solver-unknown outcomes occur; attribution for the three transitions above is #1571 throughout. Combined measurement with the final binary (#1570+#1571+#1573) was chosen over two full passes, per the parent's waste-avoidance guidance; the backup-binary single-case comparison provides the attribution evidence for the one regression.
