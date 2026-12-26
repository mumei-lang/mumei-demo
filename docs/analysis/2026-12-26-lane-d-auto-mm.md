# Lane D — practical-program field measurement (opt-in .mm generation)

**Measured 2026-12-26 UTC.** This follow-up adds `--llm-generate` to the
[opt-in LLM arm](2026-12-26-lane-d-llm-arm.md) and uses the same six historical
bug-fix pairs (12 variants) as the [deterministic baseline](2026-12-26-lane-d-practical-field.md).
See the [selection and scoring protocol](../../lane_d/README.md) and
[manifest](../../lane_d/manifest.json). The runs are reported separately;
there is no combined score. The runs used different toolchain revisions, so
the table compares observed results, not a controlled estimate of the flag's effect.

> **What a proof does not show.** `--generate` writes a brand-new
> LLM-authored `.mm` implementation and checks it against the extracted spec.
> A `proven` result on that implementation **is not evidence that the original
> buggy or fixed source is correct, or that its historical bug was detected**.
> Detection in the original source remains a separate audit metric.

## Protocol and preflight

- **Endpoint and model:** `https://openrouter.ai/api/v1`,
  `openai/gpt-6-luna`, temperature `0.0`, per-command timeout `180 s`, spec
  cache disabled (`MUMEI_SPEC_CACHE_DIR=""`).
- **Credentials:** `LLM_API_KEY` set (value omitted); `OPENAI_API_KEY`
  unset for the run and empty in child processes.
- **Preflight gate:** one completion before the measurement, HTTP `200`,
  `ok: true`, `compatibility_dropped: []`, response ID
  `gen-1798272867-lWMvhf8addJJQfeDrBRA`, 822 response bytes.
- **Toolchain:** Mumei [`c9b45499`](https://github.com/mumei-lang/mumei/commit/c9b4549983a920408721c8a9b85fa151504b4aba),
  mumei-agent [`c0d0e197`](https://github.com/mumei-lang/mumei-agent/commit/c0d0e1970f6b51d2f408e8b672c6b5f877642216),
  Python `3.12.16`. All 14 direct verifier reports recorded
  `z3_version: 4.14.1.0`.
- **Silent-fallback gate:** required `llm_usage.calls > 0` for every audit
  variant; **12/12** passed, with **0** silent fallbacks and **0** unscorable
  audit variants.

## Arm comparison (separate metrics, no combined score)

| Metric | Deterministic no-LLM arm | Opt-in LLM arm (without `--llm-generate`) | Opt-in LLM arm (with `--llm-generate`) |
| --- | --- | --- | --- |
| Real-bug detection / scoped fixed false alarms | **0/6** / **0/6** | **0/6** / **0/6** | **0/6** / **0/6** |
| Audit variants with LLM calls / silent fallbacks | Not measured | **12/12** / **0** | **12/12** / **0** |
| Standalone `extract-spec`: valid forge atoms | **0/12** (missing key) | **12/12** | **0/12** (10 invalid/missing forge-atom results; 2 timeouts) |
| Automatic `.mm` generation | **0/12** (not requested) | **0/12** (not requested) | **10/12 (83.3%)** |
| Direct `mumei verify` (automatic) | 0 attempted | 0 attempted | **9 proven, 1 inconclusive, 0 refuted, 0 parse_error** |
| Automatic generation failures | Not requested | Not requested | **2** timeouts, both with `Intent drift detected (score: 0.50). Threshold: 0.70` in the transcript |
| Direct `mumei verify` (handwritten projections) | 2 buggy refuted, 2 fixed proven | 2 buggy refuted, 2 fixed proven | 2 buggy refuted, 2 fixed proven |
| Contract transplantation (in-profile) | Not measured | Not measured | **0/4** variants transplantable; **0/2** cases demonstrated discrimination (no paired transplant verifications) |
| Audit time | 16.684019 s | 225.479455 s | 219.190950 s |
| `extract-spec` time (including generation when enabled) | 8.604241 s | 215.104830 s | 719.020051 s |
| Direct verification time (automatic / handwritten) | Not measured / 0.390305 s | Not measured / 0.334540 s | 0.439249 s / 0.265830 s |
| Total wall-clock time (sum of measured stages) | 25.678565 s | 440.918825 s | 938.916080 s |
| Out of profile (cases / variants) | 4/6 / 8/12 | 4/6 / 8/12 | 4/6 / 8/12 |

In the generation arm, audit matched **0/2** in-profile and **0/4**
out-of-profile pinned defects. Its **24** audit calls used **48,189** prompt
and **23,787** completion tokens (**71,976** total). The CLI does not report
token usage for `extract-spec --generate`; the audit counts do not measure
the whole arm, and `cost_usd` is `null`.

## Per-variant results

Times are wall-clock seconds. “Invalid forge atoms” denotes the JSON result
`missing or invalid forge atoms`; those variants still wrote a non-empty
`.mm` matching the file in the evidence directory. Neither timeout produced
a `.mm`. The `go-binomial` fixed artifact has no atom and its direct
verifier result is `inconclusive` despite CLI status `passed`.

| Case / variant | Profile | Audit s | Extract + generate s | Auto verify s | .mm emitted | Direct outcome | Extraction result |
| --- | --- | ---: | ---: | ---: | --- | --- | --- |
| `date-fns-days-to-weeks` / buggy | `in_profile` | 19.576036 | 119.798235 | 0.049430 | Yes | proven | Invalid forge atoms |
| `date-fns-days-to-weeks` / fixed | `in_profile` | 13.085445 | 180.025032 | — | No | Not attempted | Timeout; intent drift reported |
| `go-div32` / buggy | `in_profile` | 17.855895 | 14.958979 | 0.040818 | Yes | proven | Invalid forge atoms |
| `go-div32` / fixed | `in_profile` | 19.321174 | 17.334487 | 0.039247 | Yes | proven | Invalid forge atoms |
| `go-binomial` / buggy | `out_of_profile` | 22.972560 | 180.042995 | — | No | Not attempted | Timeout; intent drift reported |
| `go-binomial` / fixed | `out_of_profile` | 19.124367 | 62.222589 | 0.016226 | Yes | inconclusive | Invalid forge atoms |
| `go-slices-clone` / buggy | `out_of_profile` | 17.262479 | 17.728735 | 0.071865 | Yes | proven | Invalid forge atoms |
| `go-slices-clone` / fixed | `out_of_profile` | 16.829175 | 19.406213 | 0.039943 | Yes | proven | Invalid forge atoms |
| `cpython-dedent` / buggy | `out_of_profile` | 19.154195 | 20.888830 | 0.042210 | Yes | proven | Invalid forge atoms |
| `cpython-dedent` / fixed | `out_of_profile` | 24.152500 | 24.929154 | 0.043197 | Yes | proven | Invalid forge atoms |
| `cpython-calendar` / buggy | `out_of_profile` | 16.291079 | 28.793598 | 0.046399 | Yes | proven | Invalid forge atoms |
| `cpython-calendar` / fixed | `out_of_profile` | 13.566045 | 32.891204 | 0.049914 | Yes | proven | Invalid forge atoms |

## Discriminative power (two in-profile cases)

For each in-profile source variant, the runner attempts to transplant its
generated `requires` and `ensures` onto both unchanged handwritten bodies
and counts a success only if the buggy projection is refuted and the fixed
projection is proven. Argument count, names, types and return type must
match; arguments are not added, removed, or coerced.

| Generated from | Generated atom signature | Handwritten signature (both targets) | Exact `not_transplantable` reason |
| --- | --- | --- | --- |
| `date-fns-days-to-weeks` / buggy | `atom daysToWeeks(days: f64) -> f64` | `atom days_to_weeks(days: i64) -> i64` | `buggy: parameter type mismatch; fixed: parameter type mismatch` |
| `date-fns-days-to-weeks` / fixed | No generated file | `atom days_to_weeks(days: i64) -> i64` | `no generated .mm` |
| `go-div32` / buggy | `atom Div32(hi: i64, lo: i64, y: i64) -> i64` | `atom div32_overflow(hi: i64, y: i64) -> i64` | `buggy: parameter count mismatch; fixed: parameter count mismatch` |
| `go-div32` / fixed | `atom Div32(hi: i64, lo: i64, y: i64) -> i64` | `atom div32_overflow(hi: i64, y: i64) -> i64` | `buggy: parameter count mismatch; fixed: parameter count mismatch` |

**0/4** source variants were transplantable, so **0/2** in-profile cases
demonstrated discrimination. All four `discriminates` values are `null`,
not `false`: the measurement had no paired transplant verification and
does not establish that compatible contracts would fail to discriminate.
No transplanted source files were produced.

## Cross-boundary observations

- With `--generate`, the `extract-spec --output spec.json` result did not
  provide valid top-level forge atoms to the benchmark for the ten
  completed variants (`missing or invalid forge atoms` on **10/12**).
  The other two timed out with intent-drift warnings. Forge JSON extraction
  and `.mm` generation are separate observations: ten `.mm` artifacts
  were still available to verify.
- In the measured mumei-agent revision, `--mumei-repo` is consulted only
  on the `--forge` path. The `--generate` path uses the verifier selected
  by `MUMEI_BIN`, which the runner sets from `--mumei-bin`. No changes
  were made to mumei-agent.

## Reproduce

Use the sibling revisions above, an installed mumei-agent entrypoint and a
built Mumei binary (`LLVM_SYS_170_PREFIX=/usr/lib/llvm-17`). For the exact
measured runner, use [`5cd3e591`](https://github.com/mumei-lang/mumei-demo/blob/5cd3e59118dfec9d0588363192f4899d789fe4b0/scripts/run_lane_d_field_bench.py);
its bytes match `toolchain.runner_sha256` in the raw results. Bind the
OpenRouter credential to `OPENROUTER_API_KEY` in the environment, then
run from the demo repository root. Use a fresh output directory for each run:

```bash
(
unset OPENAI_API_KEY
LLM_API_KEY="$OPENROUTER_API_KEY" LD_LIBRARY_PATH=/opt/z3-4.14.1/lib \
  python3 scripts/run_lane_d_field_bench.py \
  --mumei-bin ../mumei/target/debug/mumei \
  --mumei-agent-bin ../mumei-agent/.venv/bin/mumei-agent \
  --mumei-repo ../mumei \
  --enable-llm-arm --llm-generate \
  --llm-model openai/gpt-6-luna --llm-base-url https://openrouter.ai/api/v1 \
  --llm-temperature 0 --llm-timeout 180 \
  --output "$HOME/lane-d-auto-mm-repro/lane_d_auto_mm_results.json" \
  --preflight-dir "$HOME/lane-d-auto-mm-repro/preflight" \
  --auto-mm-dir "$HOME/lane-d-auto-mm-repro/auto_mm"
)
```

The runner performs the 1-completion preflight before starting the variants.
If it fails with an HTTP status, stop and report only that status. Do not
print or record the credential. Timings, response IDs, and model outputs
can vary on reruns.

## Raw artifact SHA-256 digest pins

These are all 13 raw files for the generation arm, as listed in
[`SHA256SUMS`](../evidence/2026-12-26-lane-d-auto-mm/SHA256SUMS). The prior
arms' own reports pin their separate evidence.

| Raw artifact (relative to repository root) | SHA-256 |
| --- | --- |
| [`docs/evidence/2026-12-26-lane-d-auto-mm/auto_mm/generated/cpython-calendar/buggy.mm`](../evidence/2026-12-26-lane-d-auto-mm/auto_mm/generated/cpython-calendar/buggy.mm) | `0d89d06aa27af1ee770ba86b3b11b0a6f880aace7da89750f51f3d51d5022d53` |
| [`docs/evidence/2026-12-26-lane-d-auto-mm/auto_mm/generated/cpython-calendar/fixed.mm`](../evidence/2026-12-26-lane-d-auto-mm/auto_mm/generated/cpython-calendar/fixed.mm) | `44b4a6b39ed30482b6a7b8b0e599b016bea38a580cf5f00de9962b3d377cbd64` |
| [`docs/evidence/2026-12-26-lane-d-auto-mm/auto_mm/generated/cpython-dedent/buggy.mm`](../evidence/2026-12-26-lane-d-auto-mm/auto_mm/generated/cpython-dedent/buggy.mm) | `f09523b12ed2a9f1c7d32bc697a4573294a21379fa8c0d2210c662285f0280b6` |
| [`docs/evidence/2026-12-26-lane-d-auto-mm/auto_mm/generated/cpython-dedent/fixed.mm`](../evidence/2026-12-26-lane-d-auto-mm/auto_mm/generated/cpython-dedent/fixed.mm) | `f09523b12ed2a9f1c7d32bc697a4573294a21379fa8c0d2210c662285f0280b6` |
| [`docs/evidence/2026-12-26-lane-d-auto-mm/auto_mm/generated/date-fns-days-to-weeks/buggy.mm`](../evidence/2026-12-26-lane-d-auto-mm/auto_mm/generated/date-fns-days-to-weeks/buggy.mm) | `e4890e4c526bd72a1b7ab15552b06030f8bdb107b0a69a82f543c272da14996d` |
| [`docs/evidence/2026-12-26-lane-d-auto-mm/auto_mm/generated/go-binomial/fixed.mm`](../evidence/2026-12-26-lane-d-auto-mm/auto_mm/generated/go-binomial/fixed.mm) | `6e9445c4610edd8c394dbc73bb36ef3e9a2468b45094b05cca005ab377b54bb4` |
| [`docs/evidence/2026-12-26-lane-d-auto-mm/auto_mm/generated/go-div32/buggy.mm`](../evidence/2026-12-26-lane-d-auto-mm/auto_mm/generated/go-div32/buggy.mm) | `6079aaaa4ae47c354a068afec29b34d1b8197e336f40403969090d392d8aa9fd` |
| [`docs/evidence/2026-12-26-lane-d-auto-mm/auto_mm/generated/go-div32/fixed.mm`](../evidence/2026-12-26-lane-d-auto-mm/auto_mm/generated/go-div32/fixed.mm) | `6079aaaa4ae47c354a068afec29b34d1b8197e336f40403969090d392d8aa9fd` |
| [`docs/evidence/2026-12-26-lane-d-auto-mm/auto_mm/generated/go-slices-clone/buggy.mm`](../evidence/2026-12-26-lane-d-auto-mm/auto_mm/generated/go-slices-clone/buggy.mm) | `d581162bc35d9311574af0c059e258d6df9e488a50dc143fdd4485f0ab4dd419` |
| [`docs/evidence/2026-12-26-lane-d-auto-mm/auto_mm/generated/go-slices-clone/fixed.mm`](../evidence/2026-12-26-lane-d-auto-mm/auto_mm/generated/go-slices-clone/fixed.mm) | `d581162bc35d9311574af0c059e258d6df9e488a50dc143fdd4485f0ab4dd419` |
| [`docs/evidence/2026-12-26-lane-d-auto-mm/lane_d_auto_mm_results.json`](../evidence/2026-12-26-lane-d-auto-mm/lane_d_auto_mm_results.json) | `513b84c4ff9010205d5b1e5d2a6d37ad8e415d0b00e936f8851446dac933c541` |
| [`docs/evidence/2026-12-26-lane-d-auto-mm/preflight/metadata.json`](../evidence/2026-12-26-lane-d-auto-mm/preflight/metadata.json) | `04ad0e84c2ff94c271353c30b077193a95eab43a076ef3e78394c2a0c0116c59` |
| [`docs/evidence/2026-12-26-lane-d-auto-mm/preflight/response-body.bin`](../evidence/2026-12-26-lane-d-auto-mm/preflight/response-body.bin) | `131eff7f01f4b4c40e32b396ba357fe8079056c526fc918d5ca270ea597094ba` |
