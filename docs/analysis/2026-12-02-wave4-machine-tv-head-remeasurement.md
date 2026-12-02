# Wave 4 machine-TV re-measurement at develop HEAD (post-SIB)

Date: 2026-12-02. Verifier: mumei 0.7.3 at develop HEAD `b28b8e4b` — includes
the scaled-index (SIB) input-memory lifter support (mumei#1644). Previous
measurement (2026-12-02-wave4-machine-tv-remeasurement.md) ran at `faa57266`,
predating SIB. This re-measurement answers the external review question: does
the variable-index array improvement move the bench numbers?

## Method

Three full-corpus runs (71 cases, fixed + buggy variants each) executed
concurrently on one host, `--jobs 2 --timeout 400` per run — concurrency was
deliberate: it maximizes resource pressure, the condition most likely to
surface timing-sensitive outcome flips. Outcome equality across runs is the
variance measure.

## Results

| metric | run 1 | run 2 | run 3 | baseline (`faa57266`) |
|---|---|---|---|---|
| fixed accepted | 58/71 | 58/71 | 58/71 | 58/71 |
| fixed source_recheck_refuted | 10 | 10 | 10 | 10 |
| fixed source_outside_profile | 2 | 2 | 2 | 2 |
| fixed inconclusive | 1 | 1 | 1 | 1 |
| buggy false acceptance | 0 | 0 | 0 | 0 |

Zero outcome variance across the three concurrent runs — every one of the
142 variant outcomes is identical in all runs. Case-by-case diff against the
pre-SIB baseline run: **the acceptance map is identical** — no case changed
outcome in either direction.

## Gap separation for PY02-D05

The unchanged bench total is correct and expected: PY02-D05 is gated by the
admission gap (Gap B) before the lifter is ever reached, so the lifter
improvement (Gap A) is real but latent in bench numbers.

- **Gap B — admission, gating, still open.** Both PY02-D05 variants fail at
  the `build` stage (exit 1, "unsupported or invalid module source") — the
  `sum(k, lo, hi, expr)` quantified contracts in ensures/invariant are
  rejected by `extract_pure_i64_module_contracts`. The native pipeline never
  reaches the object comparison, so no lifter capability is exercised.
- **Gap A — lifter SIB, resolved but latent.** The variable-index array load
  form (`movq (%rsi,%rcx,8)`) that PY02-D05's loop compiles to is now inside
  the lifter profile. Evidence independent of the bench: the integration test
  `array_parameter_module_builds_as_v29_and_machine_tv_is_accepted` (mumei
  #1644) pins end-to-end acceptance of `read_at(a: [i64], i: i64) -> a[i]` —
  the same access shape — and the scaled-index/constant-index interchange is
  proof-pinned in the independent semantics pilot.
- **Open unknown — a possible third layer.** Even after Gap B is resolved,
  the accumulation-loop contract shape may interact with machine-width
  overflow semantics in the bounded recheck (the 10 correct
  source_recheck_refuted cases in the corpus are exactly this class:
  contracts proven over mathematical integers that do not hold under wrapping
  machine arithmetic). Whether PY02-D05's actual contract is overflow-safe
  for its bounded input space is not measurable while admission gates the
  pipeline; it becomes measurable only after a Gap B fix lands.

## Conclusions

1. SIB support is confirmed zero-regression on the full corpus: identical
   acceptance map, zero false acceptance, zero variance under concurrent
   resource pressure.
2. The bench cannot move on array cases until the `sum`-quantifier admission
   gap (Gap B) is closed — Gap B is the sole gating blocker for PY02-D05 and
   its scoping is the correct next investment decision.
3. Coverage-reachable acceptance stays 58/61 = 95.1% (61 = 71 minus 8 cases
   outside profile or inconclusive by design/research class — unchanged).
