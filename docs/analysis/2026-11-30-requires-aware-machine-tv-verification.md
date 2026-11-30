# Requires-aware machine-TV verification (POLICY 57) and escalation cost measurement

Measured 2026-11-30 against mumei develop `a63d1578` (post-#1583 fast-first escalation, post-#1585 requires-aware machine-TV, POLICY 57).

## Verdict stability: zero pin drift

A full `run_machine_tv_bench.py` run (71 cases × buggy/fixed) against the current pins in `scripts/machine_tv_stability_pins.json` shows **zero verdict differences**:

- All 71 buggy ports remain z3-refuted; native outcomes unchanged (69 `source_refuted`, 2 `source_outside_profile` — PY01-D08 and PY02-D05, matching the pins).
- All 71 fixed ports remain z3-proven; native outcomes unchanged — including the two `inconclusive` cases GO02-D01 and TS02-D05. The anticipated TS02-D05 transition did **not** occur in this run.
- **Kill-rate safety condition holds**: no previously distinguished case became conflated. The requires-aware restriction (`restricted_to_requires_admitted_inputs`) weakens the equivalence obligation, so acceptance can only get easier; no fixed case regressed and no buggy case escaped.

No realignment is required — the pins file is unchanged.

## Cost measurement

Full bench wall clock on this 2-core VM: **164 s** (previously the same matrix took roughly an order of magnitude longer when the escalation budget was unbounded fast-path exploration; exact prior-baseline numbers on this machine are not available, so treat this as a snapshot, not a delta).

Aggregate stage costs inside the run:

- source verify+build across 142 calls: 42.3 s
- machine-TV recheck (the two inconclusive cases GO02-D01 + TS02-D05): 83.3 s total — still the dominant cost, concentrated entirely in genuine equivalence hardness
- everything else (z3 source checks at ~0.1–0.3 s each) is noise-level

Compared to the upstream-reported post-#1583 cost of 71 s for GO02-D01 alone, two rechecks now cost 83 s combined — consistent with the requires-aware restriction further shrinking the search space, though single-run VM noise (±4% same-binary band) applies.

## Consumer vocabulary note

The input-domain descriptor changed to `restricted_to_requires_admitted_inputs` in machine-TV output. The pins format stores only outcome pairs (`[z3_outcome, native_outcome]`) and is unaffected. Consumers parsing `native.reason` strings should note the reason vocabulary is unchanged.
