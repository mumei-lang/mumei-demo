# Round-2 integration plan — PY05-D01 into the producer benchmark pipeline

Date: 2026-12-05. Analysis only — no implementation. Scope: exact procedure for
integrating the staged PY05-D01 corpus rows (merged in #611 as
`proofs/iteration2-corpus-extension/PY05-D01.rows.json`) into the digest-pinned
vendored benchmark, and the downstream impact on every measurement role.

## Current state

- The vendored benchmark `proofs/replacement_recheck/vendored/llm_contract_benchmark.json`
  is immutable producer bytes, bound fail-closed by `PINNED_SOURCE.json`
  (schema `mumei-demo.replacement-recheck-pin/v0`: producer repo
  `mumei-lang/mumei-agent`, producer commit `2fa67daf…`, per-file sha256+bytes).
- The 3 staged PY05-D01 rows are design-only: outcome fields measured ad-hoc
  with the pinned binary in the design session, vacuity fields deliberately
  absent. They are NOT producer-pipeline output and must not be vendored as-is.

## Integration procedure

### Step 1 — producer lane (mumei-agent repo, separate PR)

The producer owns the benchmark source. Required producer-side work:

1. extend the producer benchmark generation with the PY05-D01 case definitions
   (contract text, specimen reference, run phrasing variants) — the staged
   rows file is the design input, verbatim
2. run the producer measurement pipeline (`run_contract_bench` family) so that
   `buggy_outcome`/`fixed_outcome`/`vacuity_control_outcome`/`vacuity_flag`
   are derived by the production semantics — including the vacuity control,
   which the staged rows deliberately lack
3. the producer pipeline emits updated `llm_contract_benchmark.json` plus the
   derived artifacts (`replacement_fixture.json`, `measurement_rows_derived.json`)
   at a new producer commit

### Step 2 — re-vendoring (mumei-demo, separate PR)

Byte-for-byte copy, never executing producer scripts (per the established
vendoring note). Exact commands:

```
# in a mumei-agent checkout at the new producer commit C:
sha256sum artifacts/replacement_measurement/replacement_fixture.json \
          artifacts/replacement_measurement/measurement_rows_derived.json \
          <path>/llm_contract_benchmark.json   # record digests + byte counts

# in mumei-demo:
cp <producer bytes> proofs/replacement_recheck/vendored/
# update PINNED_SOURCE.json: producer_commit = C, vendored_at, per-file
# sha256/bytes for every vendored file
python3 -c "import sys; sys.path.insert(0,'scripts'); import measure_replacement_recheck as m; p=[]; assert m.load_vendored(p) and not p, p"
```

Digest change points (all expected, all requiring explicit review sign-off):

- `llm_contract_benchmark.json` — 213 → 216 cases
- `measurement_rows_derived.json` — re-derived for the extended corpus
- `replacement_fixture.json` — if the fixture derivation covers the new rows
- `EXPECTED_PORT_PAIRS` — already 72 on main (#611); no further bump needed
  unless additional specimens land

### Step 3 — iteration-1 baseline re-measurement decision

The extended corpus changes the denominator of any future iteration-1-style
baseline. The existing iteration-1 measurement report is immutable historical
evidence over the 213-case corpus — it is NOT recomputed retroactively.
Whether round-2 uses a re-measured 216-case baseline or the pinned 213-case
baseline with PY05-D01 rows carrying declared-absent baselines is a
pre-registration decision (see below); the recommended default is full
baseline re-measurement so every row's FA/correctness verdict is homogeneous.

## Pre-registration delta (commitment units)

Round-2 pre-registration must extend the round-1 commitments:

1. **corpus commitment**: new benchmark digest + producer commit + vendoring pin,
   declared before any generation
2. **cohort assignment commitment**: PY05-D01 is training(visible) under the
   conservative visible-rows rule (false-acceptance ids are the visible
   superset) — confirmatory/held_out composition unchanged; the decision table
   and cohort rule version must be re-declared if the row count change affects
   round-robin assignment of EXISTING rows (it does not — assignment is
   defect-id keyed, and no existing defect id changes)
3. **plan digest commitment**: same ordering discipline as round 1 — public
   record before measurement start
4. **executor identity commitment**: binary rebuild decision — if the verifier
   source commit is unchanged, round-2 comparability inherits the round-1 pin;
   if changed, the cross-version comparability lane's probe-suite mechanism
   (#614 analysis) becomes load-bearing

## Per-role impact

- **generation (role G)**: `CORPUS_ROWS` in the generation runner gains the 3
  PY05-D01 rows (26 → 29 candidates); prompt template and policy document are
  unchanged, so the template digest pin does not move; decode parameters
  unchanged
- **freeze (role F)**: freeze handoff validation covers the enlarged manifest;
  cohort non-emptiness invariants unaffected; plan digest necessarily differs
  from round 1 — no comparability claim across rounds is ever derived from
  digest equality
- **measurement (role M)**: row count 26 → 29; vacuity guard behavior for
  PY05-D01 is the first real test of the division-free design hypothesis —
  the measurement lane must NOT special-case it
- **consumer (role C)**: consumer lanes re-verify an enlarged bundle; the
  iteration-2 evaluation plan/report re-check validators consume the new plan
  shape without modification (row count is data, not schema)
- **evidence persistence**: round-2 bundle commits to
  `evidence/iteration2/round2/` with its own ROUND_MANIFEST (per the round-1
  pattern, #617)

## Honest limits

- the staged rows' ad-hoc measured outcomes are design evidence only; if the
  producer pipeline derives different outcomes, the producer values govern and
  the discrepancy must be reported verbatim — never reconciled silently
- vacuity resistance of PY05-D01 is a measured design hypothesis, not a
  guarantee; a vacuity-guarded outcome in round 2 is legitimate evidence, not
  a lane failure
