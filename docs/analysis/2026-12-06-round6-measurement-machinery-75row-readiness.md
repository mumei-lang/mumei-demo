# Round-6 measurement machinery 75-row readiness verification

Verification date: 2026-12-06, pre-measurement, at machinery pin `42a9a74c`+[#699](https://github.com/mumei-lang/mumei-demo/pull/699).

## Verdict: ready — no hardcoded row counts anywhere in the measurement path

## What was checked (machine-verified, not inspection-only)

1. **Cohort assignment end-to-end** — `assign_cohorts` executed against the
   assembled 75-row round-6 freeze input: zero problems, all cohorts non-empty,
   defect-unit integrity preserved (runs of the same defect never split):
   - training: 6 defects (PY05-D01, PY06-D01, PY07-D01, PY08-D01, TS03-D09, TS04-D01) → 30 rows
   - confirmatory: 3 defects (GO03-D06, RS01-D04, SOL03-D08) → 15 rows
   - held_out: 3 defects (PY01-D10, RS03-D02, TS01-D07) → 15 rows
   - auxiliary: 3 defects (PY03-D03, SOL01-D07, TS03-D04) → 15 rows
2. **Hardcode scan** — no `== 41` / `!= 41` / row-count literals anywhere in
   `generate_iteration2_freeze_plan.py`, `measure_iteration2.py`,
   `validate_iteration2_v2_schemas.py`, `package_iteration2_bundle.py`,
   `package_iteration2_sidecar.py`, `evaluate_baseline_witness_retention.py`.
   The only count-pinned machinery is the frozen round-N assembly scripts,
   which pin their own round's corpus size BY DESIGN (honest fail-closed on
   divergence, verified in the round-3/4/5 test updates).
3. **Freeze plan + handoff chain** — `build_plan` exercised end-to-end with
   75-row coverage in `test_iteration2_freeze_handoff.py` (23 tests pass,
   fixtures synthesize per-defect rows for the full uniform corpus).
4. **M-metrics machinery** — copy-tier and semantic-copy measurement are
   row-count agnostic loops over candidate rows (verified by inspection of
   `measure_copy_tiers` / `measure_semantic_copy`: no count assumptions,
   fail-closed on missing keys, total coverage by construction).

## Visible-rows rule note (round-6 specific)

Visible defect ids derive from `baseline_is_false_acceptance` in the freeze
input rows. Run4/run5 rows carry verbatim-copied labels from their base runs
(pre-registered authoring), so visibility is consistent within every defect —
no defect can straddle the visible/invisible boundary across its own runs.
TS01-D07's run-2 label divergence (solver_limitation) affects
`is_correct_behavior`/`terminal_state` but not `is_false_acceptance`, so the
cohort assignment is unaffected.

## Honest residual

End-to-end measurement execution (measure_iteration2.py against a real 75-row
plan) can only run after generation produces the candidate corpus — this
readiness check covers machinery structure, not the live execution. Any
execution-time failure is recorded verbatim in the round-6 report.
