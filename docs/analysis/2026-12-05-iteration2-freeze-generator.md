# Iteration-2 freeze plan generator machinery

Date: 2026-12-05. Lane: producer machinery (task 40).
Status: machinery only — **running the generator is not a freeze execution**.
No real iteration-2 measurement outcomes are generated, observed, or adjusted.

## What it does

`scripts/generate_iteration2_freeze_plan.py` builds a schema-valid
`mumei-demo.iteration2-evaluation-plan/v2` from a pinned iteration-1 artifact
(`mumei-demo.replacement-implementation-recheck/v0` exact schema pin, sha256
byte binding) plus a deterministic outcome-blind cohort selection rule.

- Baseline outcomes and booleans are extracted **verbatim** — never re-derived
  from outcome pairs. The real corpus FA semantics (baseline proved both buggy
  and fixed) are represented exactly.
- Cohort assignment is defect-id unit (runs never split). Defect ids carrying
  declared visible rows go to training first — visible rows are a declared
  binary-visibility input under the one-way knowledge flow boundary, not
  outcome-dependent tuning; the remaining defect ids round-robin in
  lexicographic order across confirmatory/held_out/auxiliary. Any empty cohort
  fails closed — no plan is emitted.
- Visible rows default to the conservative superset of iteration-1 FA rows.
  visible ⊆ training and held_out disjointness hold by construction and are
  pinned by tests.

## Honest limitations

- **Held-out access honesty is producer-declared.** Nothing in the machinery
  can prove pre-evaluation artifacts never reference held-out keys — this
  remains a trust assumption stated in the plan's negative controls.
- **Candidate honesty is producer-declared.** Without `--candidate-manifest`
  the candidate bytes are an explicit synthetic dry-run placeholder; with it,
  the manifest digest/byte_count are pinned as declared, but the machinery
  never verifies candidate content semantics.
- **A real freeze requires a separate operational protocol**: candidate
  generation under the declared policy, measurement execution, report
  production, and independent consumer re-check are all outside this lane.
- Canonical constants (decision table semantics, boundary strings, vocabulary)
  are shared with the merged #590 validator by direct import — string-copy
  drift is excluded by construction.

## Not established

- Whether the defect-id round-robin distribution is the final cohort split for
  a real freeze — that decision belongs to the human/orchestrator freeze
  review, not to machinery.
- Binary identity pinning of any future measurement executor.
