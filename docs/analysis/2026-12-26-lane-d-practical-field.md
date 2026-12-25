# Lane D — practical-program field measurement

**Measured 2026-12-25 UTC.** This pilot tests six real historical
bug-fix pairs (12 variants) from date-fns, Go and CPython, separately from
the planted-defect corpus. See the [selection and scoring protocol](../../lane_d/README.md)
and [manifest](../../lane_d/manifest.json) for the pinned upstream parents,
fixes, licenses, and profile expectations. These are purposively selected
excerpts, not a field-wide estimate. There is no combined score.

## 1. Real bugs detected by audit

Audit matched **0/6** historical defects (**0/2** in profile; **0/4** outside
the declared profile). There were **0/6** fixed variants with a false alarm
about the pinned defect, and no unscorable audits. In both CPython
`formatweekday` variants, audit reported a possible index-bounds violation;
that is not the historical locale-width bug. The fixed variant's one
unrelated verifier-backed finding is unadjudicated, so the scoped false-alarm
count is not a general false-positive rate. Audit reported `refuted` for both
`formatweekday` variants and `verified` for the other ten; those statuses
alone do not show whether the historical property was checked.

## 2. Automatically generated specification

- **Deterministic audit:** reported extraction for **12/12** variants. At the
  target functions it exposed 14 precondition and 12 postcondition entries;
  only six preconditions and zero postconditions were non-placeholder.
  The non-placeholder entries were receiver non-nullness for both Binomial
  variants and index bounds for both `formatweekday` variants. None states
  the pinned defect property.
- **Standalone `extract-spec`:** **0/12** extracted; **12/12** failed before
  reading their input, because this Agent revision creates an LLM client
  unconditionally on that CLI path. It returned exit 1 and reported
  `ValueError: LLM_API_KEY (or OPENAI_API_KEY) is not set.` All forge atom
  and clause counts were zero. No automatic `.mm` module was available for
  direct verification; the artifact records `extraction_failed` for all 12
  direct automatic stages. This is a no-LLM CLI limitation, not 12
  language or parser failures.
- **Out of profile:** four of the six defects (eight variants); they remain
  in the detection and extraction denominators. The LLM arm was **not
  measured**: the deterministic run does not configure LLM credentials.

## 3. Human editing

Two handwritten contracts required **2 precondition clauses and 2
postcondition clauses total**, with **0 invariants** and **0 automatic clauses
reused**. Each shared contract was checked against a buggy and a fixed
projection: **2/2 buggy projections refuted, 2/2 fixed projections proven**.
This is observed authoring in a scoped model, not a lower bound on native
porting work or a proof of the full upstream functions. No human elapsed
time or editing was measured for the four out-of-profile cases.

| Case | Automatic audit detection | Human contract work or missing model |
| --- | --- | --- |
| date-fns `daysToWeeks` | Not detected | 1 precondition bounds integral days; 1 postcondition characterizes truncation toward zero. Buggy refuted; fixed proven. |
| Go `Div32` | Not detected | 1 precondition bounds the upper word and nonzero divisor; 1 postcondition characterizes overflow dispatch. Buggy refuted; fixed proven. |
| Go `Binomial` | Not detected | Out of profile: receiver mutation, arbitrary-precision recurrence and loop invariant, and zero result for negative `k`. |
| Go `Clone` | Not detected | Out of profile: nilness, shallow-copy element semantics and backing-array lifetime. |
| CPython `dedent` | Not detected | Out of profile: regex blank-line normalization and a common-prefix invariant for spaces and tabs. |
| CPython `formatweekday` | Not detected; unrelated bounds finding on both variants | Out of profile: locale table model, longest-name threshold, truncation and centering. |

## 4. Verification time

| Stage | Variant attempts | Wall-clock seconds (sum) |
| --- | ---: | ---: |
| Audit (including internal checking and startup) | 12 | 16.684019 |
| Standalone `extract-spec` (including failed attempts and startup) | 12 | 8.604241 |
| Direct `mumei verify`, automatic modules | 0 | Not measured |
| Direct `mumei verify`, handwritten projections | 4 | 0.390305 |
| Total across attempted stages | 28 | 25.678565 |

The raw result records per-variant stage times. These one-run process
durations are not a latency distribution or isolated solver CPU time.

## Reproduce

Use Mumei
[`4079c2cb`](https://github.com/mumei-lang/mumei/commit/4079c2cba78688253fef0f5d63042ade5d223752)
and mumei-agent
[`44cd25fa`](https://github.com/mumei-lang/mumei-agent/commit/44cd25fadeedf5c8900f9c1afd9a3a09369d4ec8)
in sibling checkouts with a built Mumei binary and an installed Agent venv.
Python was 3.12.16. From the demo repository root:

```bash
python3 scripts/run_lane_d_field_bench.py \
  --mumei-bin ../mumei/target/debug/mumei \
  --mumei-agent-bin ../mumei-agent/.venv/bin/mumei-agent \
  --output /tmp/lane_d_results.json
```

The runner used the Lane D working-tree files on top of the demo HEAD
recorded in the artifact. The runner, manifest and source input hashes
identify those working-tree bytes separately from that HEAD. Expect timings
and timestamps, not the published result digest, to change on a rerun.

## SHA-256 digest pins

The report derives its numbers from the following raw result artifact:

| Raw artifact (relative to repository root) | SHA-256 |
| --- | --- |
| [`docs/evidence/2026-12-26-lane-d-practical-field/lane_d_results.json`](../evidence/2026-12-26-lane-d-practical-field/lane_d_results.json) | `4a2630395aadef2fc3a244ce53a81fa73495aa16ee7a84eced184aa2322d85a6` |
