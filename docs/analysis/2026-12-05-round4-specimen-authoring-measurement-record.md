# round-4 specimen authoring — pinned-binary measurement results (2026-12-05)
executor: sha256 b2bc9b01808087994dac7b1642237d6a32d21aa291e4bfaabb4ce01c9f5bfe7f (mumei-0.7.3, source commit edc25008959581e34374a82fdf92a053106488ad), z3 4.14.1 runtime
invocation: verify --json case.mm, timeout 120, clean temp cwd

## TS03-D09-revised (ADOPTED SHAPE: scoped variant — authoring feedback below)
- strong_scoped_fixed: rc=0 PASS
- strong_scoped_buggy: rc=1 REFUTED, machine witness {"amount": "0", "percent": "-1"}
- weak(iterated, in-range-scoped arithmetic)_fixed: rc=0 PASS
- weak(iterated)_buggy: rc=0 PASS (false-acceptance shape established)
- AUTHORING FEEDBACK: original #659 weak draft (unconditional result.ok=>bounds) REJECTED weak_buggy — draft prediction wrong; out-of-range percent makes buggy return ok=true with negative value violating unconditional bounds. Iteration: arithmetic constraint scoped inside in-range implication in BOTH weak and strengthened (strengthened-scoped: fixed pass, buggy refuted, witness violates ONLY rejection obligation — cleanest single-conjunct attribution). Original-shape measurements preserved in /tmp/r4-specimens/ts03-d09r/{fixed,buggy,weak_fixed,weak_buggy}.out.json (original weak_buggy rc=1).

## PL-B (as-designed, no deviation)
- fixed: rc=0 PASS; buggy: rc=1 REFUTED witness {"amount":"0","balance":"0","last_seq":"0","posting_seq":"0"} (boundary equality edge, machine-derived)
- weak_fixed: rc=0 PASS; weak_buggy: rc=0 PASS

## PL-C (as-designed, no deviation)
- fixed: rc=0 PASS; buggy: rc=1 REFUTED witness {"amount_cents":"1","fee_basis_points":"10000","recipient_count":"1"} (fee=1 consumes all, buggy share=1 gross, remainder=-1 negative — confirms telescoping-defect design analysis)
- weak_fixed: rc=0 PASS; weak_buggy: rc=0 PASS

## transcription error note: none in final measurement (pl-c weak_buggy verified body-identical to buggy modulo ensures via diff)

## RENAME RECORD (2026-12-05, post-authoring)

The typescript revision row was originally authored as TS03-D11 coupled into the audited
ts-03-invoice-cli specimen. The coupling was found to cascade into audit-arm raw-evidence
staleness: the specimen input closure includes repro.sh (a repro case line is mandatory per
defect), and compare_arms requires uniform run meta across all specimens, while refreshing
the with-LLM arm honestly requires real LLM execution (prohibited). Per orchestrator decision
(option B), the row was extracted into the measurement-only specimen ts-04-invoice-discount
as TS04-D01; ts-03-invoice-cli is pristine. All TS03-D11/ts03-d09r references below are the
pre-rename authoring record and are preserved verbatim — the measured .mm port bytes are
unchanged by the rename (ports moved to proofs/typescript/ts-04-invoice-discount/TS04-D01/).
Design lesson: audit-scoreboard specimens and measurement-corpus specimens must stay separate —
measurement rows never couple into audited specimens.

## ports: final .mm bytes in /tmp/r4-specimens/{ts03-d09r,pl-b,pl-c}/ — strong_scoped_*.mm are the canonical strengthened ports for ts03-d09r; weak_*.mm the baselines
