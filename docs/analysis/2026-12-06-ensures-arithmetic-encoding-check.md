# Arithmetic-encoding risk check: offline implementation + replay evaluation (2026-12-06)

Exploratory inspection machinery covering the secondary regression classes of
#775 outside #785's scope: (1) nonlinear multiplication of two non-literal
operands in requires/ensures, (2) bucketing encodings — equality whose both
operands are divisions. Never a gate input. Separate module
(`scripts/check_ensures_arithmetic_encoding.py`).

## Replay results (pinned artifacts of #773, no new measurement)

Raw replay vendored at `docs/analysis/evidence/ensures-encoding-replay.json`,
sha256 `8474b3c6b49574be6f4e0b2daad3e3e4f76f4feff4cce5c6150bc29240da6278`
(201016 bytes).

- **Detection (replication arm B)**: regression cases hit include TS02-D05,
  RS03-D01, GO02-D01, TS03-D05, TS01-D12, SOL03-D02, TS03-D09 — 21 of 53
  risk rows are fixed-refuted. TS02-D05 (division-bucketing) and RS03-D01
  (`row * cols` nonlinear) — the canonical secondary-class cases — are both
  detected, closing the class gap #785 left open.
- **False alarms are heavy and honestly reported**: 31/53 risk rows are
  fixed-proven. Several cases (SOL03-D02, TS01-D12, TS03-D09, GO02-D01)
  appear in BOTH the refuted and proven sets across rounds — the encoding
  risk is real in every round, but verification instability, not
  deterministic failure, is what it produces: z3 sometimes discharges small
  nonlinear instances, sometimes not. The check is therefore evidence of
  encoding risk, never a predictor of refutation.
- First run replicates the same pattern (20 refuted / 33 proven of 55).
- not-decidable rows: none — the check is total over contract text; its
  honest boundary is precision, not applicability.

## Guardrail impact prediction, combined with #785

Union coverage: #785 catches RS01-D05-class compositional discharge failure
(5/5 TP, 0 FA), this check catches the arithmetic-encoding classes
(TS02-D05/RS03-D01/GO02-D01 families). But the encoding check's precision
(~40% of hits are actual refutations) means it cannot serve as a blocking
predictor — only as evidence-row inspection. Residual uncovered regression
mechanisms: over-specified/mis-encoded Boolean logic (TS01-D01 family),
which is semantic and outside any syntactic check — recorded as the honest
remainder. Predicted guardrail effect if both are deployed as generation
feedback: the compositional class preventable, the arithmetic class
partially steerable (generation could be asked to avoid the encoding when
the requirement does not demand it), the Boolean-logic class unaddressed.

## Test additions

6 unit tests in `tests/test_ensures_arithmetic_encoding.py`: nonlinear
variable multiplication, constant-scaling exclusion, bucketing equality,
plain division exclusion, clean contract, compound-operand nonlinearity.
