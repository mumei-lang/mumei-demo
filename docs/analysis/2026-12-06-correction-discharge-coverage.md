# Correction log: discharge-check coverage row counts + applicability now byte-established (2026-12-06)

Supersession correction per consumer-pilot#345 feedback on
`2026-12-06-callee-precondition-discharge-check.md`. Original text not
rewritten; this correction is the additive record.

## Item 1 — replay row counts differ per arm

The doc stated "354 case-rows per arm". Byte-level recount of the pinned
artifacts: **arm A rows = 355, arm B rows = 354** in each run. Cause: one
arm-B case-round — replication round3 TS01-D12 — carries no contract
`requires` in the pinned bytes (generation failure recorded as missing
contract), so it never enters the replay. The doc's per-arm uniformity claim
was wrong; the corrected counts are 355 (arm A) / 354 (arm B). Detection
conclusions are unaffected — RS01-D05 5/5 true positives, zero false alarms
in either arm count.

## Item 2 — 7/71 coverage now byte-established

The "only 7/71 cases call prelude atoms" coverage claim previously rested on
producer computation with no consumer-verifiable artifact. Corrected: the
per-case applicability determination is now vendored as a raw artifact at
`docs/analysis/evidence/callee-precondition-applicability.json`, sha256
`b69145630f1a710f4ebb667c2928165c2701571fc341a6c796b122b6a966dc49` —
per-case prelude-atom count, call count, and explicit `applicable` marker
for all 71 cases. The applicable set is: GO01-D07, GO02-D01, GO02-D03,
RS01-D05, RS02-D01, RS03-D01, TS03-D05 (7/71). The check's detection logic
is unchanged — this artifact is the byte-level backing for the coverage
statement only.

## What does not change

Detection logic, true-positive counts, false-alarm counts, and the
guardrail impact prediction in the original document are unaffected by both
corrections.
