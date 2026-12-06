# Correction log: first-run fa definitional discrepancy + unverifiable evidence-surviving mean (2026-12-06)

Supersession correction per consumer-pilot#326 feedback. The original
documents are NOT rewritten; this correction is the additive record.

## Item 1 — first-run round1-armB false acceptance count

**Consumer finding (correct)**: the pinned bytes of first-run round1-armB
(sha256 `4726c871ebdecdc2fe7a8c7bcbb59817a86fa83b396187882584125b58f3bdb6`)
contain three buggy-proven cases — PY03-D05, SOL03-D02, TS03-D09 — not two.
SOL03-D02 is buggy-**proven** / fixed-**refuted**: the defect escaped
detection AND the correct implementation was rejected.

**Root cause — definitional ambiguity, disclosed**: the pre-registration
(#768) said "raw false acceptance counts" without pinning which outcome
pairs count. The measurement pipeline used the established
`OUTCOME_BUCKETS` vocabulary where `false_acceptance = (buggy proven,
fixed proven)`, silently excluding buggy-proven/fixed-refuted rows. The
consumer reads false acceptance as defect acceptance — buggy proven,
regardless of the fixed side. Both readings are defensible; the
pre-registration should have pinned one. That it did not is a
pre-registration defect, recorded here.

**Recomputation from the pinned bytes** (both definitions, both runs,
bootstrap percentile interval 10,000 resamples seed 0 exactly as
pre-registered):

| run | definition | faA | faB | mean diff | interval |
| --- | --- | --- | --- | --- | --- |
| replication | bucket (proven, proven) | [2,4,5,4,4] mean 3.8 | [1,1,3,2,3] mean 2.0 | 1.8 | [1.2, 2.4] |
| replication | defect acceptance (buggy proven) | identical | identical | 1.8 | [1.2, 2.4] |
| first run | bucket (proven, proven) | [2,4,3,4,3] mean 3.2 | [2,0,2,3,2] mean 1.8 | 1.4 | [0.4, 2.8] |
| first run | defect acceptance (buggy proven) | same mean 3.2 | [3,0,2,3,2] mean **2.0** | **1.2** | **[−0.2, 2.8]** |

In the replication the two definitions coincide exactly (no
buggy-proven/fixed-refuted rows exist there), so the replication — the
primary evidence per the orchestrator ruling — is unaffected.

**Reading-rule re-judgment**: the first run under the defect-acceptance
definition no longer excludes 0 (interval [−0.2, 2.8]). The first run was
already demoted to corroborating-only status; its corroboration is now
weaker than originally reported. The replication stands unchanged: fa
reduction confirmed (interval [1.2, 2.4] excludes 0), guardrail broken
(regression 2.6 > 2) — **the overall MIXED verdict is unchanged**. The exit
target ≤ 1/71 remains unmet under either definition.

## Item 2 — evidence-surviving fa mean 0.67/71 in the domain-lint re-measurement

**Consumer finding (correct)**: the value cannot be byte-verified.
Investigation outcome:

1. `2026-12-06-domain-lint-remeasurement.md` carries **no sha256 pin of its
   input artifact** — a violation of the digest-pin rule it was subject to.
2. The artifact it measured (`proofs/results/llm-contract-openai__gpt-6-luna.json`)
   has since been **overwritten by later benchmark regeneration**. The
   currently committed bytes (sha256
   `1321682b1d80bda23b58b4efefe302c9af5425289716ac093700d5008de67e3d`) do not
   reproduce the doc's table: they hold a single run whose fa population
   (PY03-D05, PY04-D10, SOL03-D02, TS03-D09) matches none of the doc's three
   rounds. Continuity with the measured bytes cannot be established.

**Correction**: the evidence-surviving mean 0.67/71 — and the per-round
consumer-rejectable counts in that table — are hereby marked
**not_established**: honestly reported at measurement time, but not
byte-verifiable now, and therefore not usable as evidence. The raw-fa
figures in the same doc are unaffected in kind (they were re-confirmed by
later pinned measurements) but the lint-coverage claim rests on the
unverifiable rows.

Forward rule (adopted at correction time): measurement inputs that are
regenerable files must be vendored byte-for-byte or content-pinned at
measurement time, before any later run can overwrite them — the
vendored-artifact practice of the multi-round measurements is the standard,
retroactively applicable here.

## What does not change

- The replication-based MIXED verdict and the #1651 exit-target assessment
  (≤ 1/71 unmet) stand as recorded.
- The mechanism classification (#775) and the antecedent-vacuity validation
  (#777) drew on replication artifacts, where the two definitions coincide;
  their content is unaffected.
