# Realignment measurement: bounded sum/count spec builtins (#1566)

2026-11-30. Re-measurement after upstream mumei develop landed [#1566](https://github.com/mumei-lang/mumei/pull/1566) (bounded `sum`/`count` spec builtins via Z3 recursive functions, POLICY_VERSION 49→50). Standard procedure, with the load-contamination lesson applied: machine-TV stability harness ran to completion **before** the specimen audit refresh started — nothing measured concurrently. mumei binary at develop `c8bd12e`, mumei-agent at merged develop `74cd7b5` (pushed pin verified before measuring).

## Result: zero verdict impact on every consumer surface

- **Machine-TV stability**: all **71 pinned cases match exactly**, base and repeat runs identical, 0 stability failures. No case outcome moved — the corpus's loop contracts were written around the missing builtin (first-element weakening, explicit loop invariants), so nothing depended on `sum`/`count` existing.
- **Specimen audit lane**: full refresh of all 16 specimens. Every outcome field — corpus totals (detected 37/171, function-flagged 13, missed 121), findings classification (37 defect evidence, 5 real, 3 false positive, 0 unreviewed), fixed-code alarms (0), by-language, by-category — is **identical** to the previous run after excluding provenance metadata. `audit_seconds` 108.0, inside the historical same-binary noise band (103–120).
- **Contract bench**: `run_contract_bench.py --check` re-validated all 71 cases against committed results with the new binary: 0 problems. In particular **PY02-D05 (`overtime_minutes`) outcomes are unchanged** — buggy refuted, fixed proven, vacuity ok — because the committed port uses the weakened first-day-only `ensures` that was the only expressible contract before the builtin.
- **Baselines + arms**: rescored as part of the standard cascade; arms comparison unchanged in shape (mumei only 37/171, mumei+LLM 12/171, LLM-only 105/171).

## The change is not in outcomes but in what is now expressible

The important observation is forward-looking. Upstream's own regression test for #1566 uses `overtime_minutes` as the demonstrate-case — the exact PY02-D05 shape:

```
ensures: result == sum(k, 0, n, if daily[k] > threshold { daily[k] - threshold } else { 0 });
```

The committed PY02-D05 contract currently pins only the first day's contribution (`daily[0] > threshold => result >= daily[0] - threshold`) because a full-period sum was not expressible. With the bounded `sum` builtin the full requirement — "sum of minutes beyond the threshold over **every** day of the period" — is now expressible and provable. This directly reopens the mutation-batch-2 negative result ([#390](https://github.com/mumei-lang/mumei-demo/pull/390) analysis): the batch found zero strengthening candidates largely because sum-shaped contracts could not be written. PY02-D05 (mutation kills 3/9) is now a concrete strengthening candidate — a follow-up contract-strengthening PR can test whether the stronger `ensures` kills additional mutants. That is an enhancement, not part of this realignment.

## Provenance pin movement

The refresh updated the pinned provenance in specimen coverage metadata and README baseline blocks: mumei `024f269` → `c8bd12e`, mumei-agent `b99d09c` → `74cd7b5` (the merged commit of the same content — the previous pin named the pre-merge local commit, see the correction in `2026-11-30-smt-retry-realignment.md`).

## Note on the concurrent upstream landing

[#1567](https://github.com/mumei-lang/mumei/pull/1567) (fail-closed on body-obligation unknown, POLICY_VERSION 51) landed while this measurement was running and is **not** covered by the binary measured here. Its differential measurement is recorded separately in `2026-11-30-fail-closed-unknown-realignment.md`.
