# Lane D — practical-program field measurement (opt-in LLM arm)

**Measured 2026-12-26 UTC.** This follow-up to the
[deterministic no-LLM baseline](2026-12-26-lane-d-practical-field.md) measures
the opt-in LLM arm (`--enable-llm-arm`) on the same six historical bug-fix
pairs (12 variants) from date-fns, Go, and CPython. See the
[selection and scoring protocol](../../lane_d/README.md) and
[manifest](../../lane_d/manifest.json) for pinned upstream revisions, licenses,
and profile expectations. Deterministic and LLM arms are reported separately;
there is no combined score.

## Protocol and preflight

- **Endpoint and model:** `https://openrouter.ai/api/v1`, model
  `openai/gpt-6-luna`, temperature `0.0`, per-command timeout `180 s`, spec
  cache disabled (`MUMEI_SPEC_CACHE_DIR=""`).
- **Credentials:** `LLM_API_KEY` set (secret value omitted); `OPENAI_API_KEY`
  unset/empty in child processes.
- **Preflight gate:** 1-completion OpenRouter preflight succeeded before
  measurement (`ok: true`, HTTP `200`, `compatibility_dropped: []`, response
  ID `gen-1798256919-sfL8eoZjscdJdeSh5ZY3`, 822 response bytes).
- **Silent-fallback check:** every audit variant required
  `llm_usage.calls > 0`. Observed **12/12** audit variants with positive LLM
  calls (**0** silent fallbacks, **0** unscorable audits).

## Arm comparison (separate metrics, no combined score)

| Metric | Deterministic no-LLM arm (2026-12-25 UTC) | Opt-in LLM arm (`openai/gpt-6-luna`, 2026-12-26 UTC) |
| --- | --- | --- |
| Real-bug detection (buggy) | **0/6** (0/2 in profile, 0/4 out of profile) | **0/6** (0/2 in profile, 0/4 out of profile) |
| Scoped fixed false alarms | **0/6** (1 unrelated fixed finding unadjudicated) | **0/6** (0 unrelated verifier-backed code findings) |
| Audit spec extraction | **12/12** variants; 14 req / 12 ens (6 req / 0 ens non-placeholder) | **12/12** variants; 16 req / 32 ens (11 req / 25 ens non-placeholder) |
| Standalone `extract-spec` | **0/12** extracted (12/12 failed at missing LLM key) | **12/12** extracted (12 atoms, 12 requires, 12 ensures; 0 failures) |
| Human editing (in-profile) | **2** requires, **2** ensures, **0** invariants; **0** auto clauses reused; 2/2 buggy refuted, 2/2 fixed proven | **2** requires, **2** ensures, **0** invariants; **0** auto clauses reused; 2/2 buggy refuted, 2/2 fixed proven |
| Direct `mumei verify` (auto) | 0 attempted (no `.mm` produced) | 0 attempted (no `.mm` produced) |
| Direct `mumei verify` (manual) | 4 attempts, **0.390305 s** | 4 attempts, **0.334540 s** |
| Model / CLI stage time | **25.288260 s** (16.684019 s audit + 8.604241 s `extract-spec`) | **440.584285 s** (225.479455 s audit + 215.104830 s `extract-spec`) |
| Total wall-clock time | **25.678565 s** | **440.918825 s** |
| Audit LLM usage | Not measured | **24** calls, **48,251** prompt + **25,299** completion = **73,550** total tokens |
| Cost (USD) | Not measured | `null` (token counts recorded; pricing depends on provider rates) |
| Out-of-profile cases | 4/6 (8/12 variants) | 4/6 (8/12 variants) |

## 1. Real bugs detected by audit

The LLM arm matched **0/6** historical defects (**0/2** in profile; **0/4**
outside the declared profile), with **0/6** scoped false alarms on fixed
variants, **0** other verified code findings, and **0** unscorable or
silent-fallback audits. Audit reported `refuted` on both CPython
`formatweekday` variants (5 findings each, none matching the historical
locale-width defect pattern), `unverifiable` on `go-div32` (buggy and fixed),
`go-slices-clone` (buggy), and `cpython-dedent` (fixed), and `verified` on the
remaining six variants.

## 2. Automatically generated specification

- **Audit extraction:** extracted on **12/12** variants, producing **16**
  precondition entries and **32** postcondition entries at the target
  functions (**11** preconditions and **25** postconditions non-placeholder).
  For example, on `date-fns-days-to-weeks` (fixed) the model emitted
  `(is_finite(days) => result == trunc_toward_zero(days / 7.0))`, and on
  `go-slices-clone` (fixed) it emitted nil-preservation, length/capacity, and
  backing-array separation predicates. However, these clauses are written in
  model-invented helper notation rather than verified Mumei `.mm` syntax, and
  `mumei-agent audit` did not emit `.mm` modules for direct `mumei verify`.
- **Standalone `extract-spec`:** extracted on **12/12** variants (**0**
  failures), emitting **12** forge atoms (1 per variant, matching the target
  function name in all 12 runs) with **12** `requires` and **12** `ensures`
  string clauses. This contrasts with **0/12** in the deterministic arm where
  the CLI exited before reading input because no LLM key was configured.
- **Out-of-profile cases:** 4/6 cases (8/12 variants: `go-binomial`,
  `go-slices-clone`, `cpython-dedent`, `cpython-calendar`) remain outside the
  declared Mumei profile and are kept in all denominators.

## 3. Human editing

Unchanged from the deterministic baseline: the two in-profile handwritten
contracts required **2** preconditions, **2** postconditions, and **0**
invariants total, with **0** automatic clauses reused directly in the `.mm`
projections. Both buggy projections were refuted and both fixed projections
were proven (**2/2** buggy refuted, **2/2** fixed proven). The four
out-of-profile cases had no handwritten projection or edit count.

## 4. Model time, verification time, tokens, and failures

| Stage | Variant attempts | Wall-clock seconds (sum) | Notes |
| --- | ---: | ---: | --- |
| Audit (`mumei-agent audit`, LLM) | 12 | 225.479455 | 24 LLM calls (2/variant), 73,550 tokens |
| Standalone `extract-spec` (LLM) | 12 | 215.104830 | 12/12 extracted; CLI does not report token usage |
| Direct `mumei verify`, automatic modules | 0 | Not measured | No automatic `.mm` modules produced |
| Direct `mumei verify`, handwritten projections | 4 | 0.334540 | 2 buggy refuted, 2 fixed proven |
| Total across attempted stages | 28 | 440.918825 | LLM stages: 440.584285 s (99.9%) |

| Case / variant | Profile | Audit s | `extract-spec` s | Audit calls | Audit tokens | Audit status | `extract-spec` status |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- |
| `date-fns-days-to-weeks` / buggy | in_profile | 18.30 | 21.99 | 2 | 5,979 | verified (0 match) | extracted (`daysToWeeks`) |
| `date-fns-days-to-weeks` / fixed | in_profile | 15.25 | 15.04 | 2 | 5,504 | verified (0 match) | extracted (`daysToWeeks`) |
| `go-div32` / buggy | in_profile | 15.54 | 18.12 | 2 | 5,749 | unverifiable (0 match) | extracted (`Div32`) |
| `go-div32` / fixed | in_profile | 22.05 | 19.77 | 2 | 6,473 | unverifiable (0 match) | extracted (`Div32`) |
| `go-binomial` / buggy | out_of_profile | 19.48 | 16.08 | 2 | 6,595 | verified (0 match) | extracted (`Binomial`) |
| `go-binomial` / fixed | out_of_profile | 16.57 | 18.50 | 2 | 6,195 | verified (0 match) | extracted (`Binomial`) |
| `go-slices-clone` / buggy | out_of_profile | 22.12 | 17.50 | 2 | 6,132 | unverifiable (0 match) | extracted (`Clone`) |
| `go-slices-clone` / fixed | out_of_profile | 20.50 | 17.89 | 2 | 6,389 | verified (0 match) | extracted (`Clone`) |
| `cpython-dedent` / buggy | out_of_profile | 19.79 | 17.19 | 2 | 6,358 | verified (0 match) | extracted (`dedent`) |
| `cpython-dedent` / fixed | out_of_profile | 15.70 | 15.52 | 2 | 6,213 | unverifiable (0 match) | extracted (`dedent`) |
| `cpython-calendar` / buggy | out_of_profile | 17.72 | 17.69 | 2 | 5,554 | refuted (0 match) | extracted (`formatweekday`) |
| `cpython-calendar` / fixed | out_of_profile | 22.47 | 19.81 | 2 | 6,409 | refuted (0 match) | extracted (`formatweekday`) |

**Cost note:** `mumei-agent` records token counts (`prompt_tokens`,
`completion_tokens`, `total_tokens`) on `audit` only and does not record
provider pricing; `cost_usd` is therefore `null`. Standalone `extract-spec`
does not emit token usage in its CLI output, so the 73,550-token total covers
the 12 audit runs only.

## Reproduce

Use Mumei
[`10a8a3dd`](https://github.com/mumei-lang/mumei/commit/10a8a3dd007bde4dd12bbe4ae8f5e39cb0bf9fda)
and mumei-agent
[`99180ca5`](https://github.com/mumei-lang/mumei-agent/commit/99180ca5cce22d4d01e1e24bf43b42d85c3f6970)
in sibling checkouts with a built Mumei binary and an installed Agent venv.
Python was 3.12.16. Export `LLM_API_KEY` (an OpenRouter key; do not commit or
log its value) and run from the demo repository root:

```bash
LLM_API_KEY="<openrouter-api-key>" python3 scripts/run_lane_d_field_bench.py \
  --mumei-bin ../mumei/target/debug/mumei \
  --mumei-agent-bin ../mumei-agent/.venv/bin/mumei-agent \
  --output /tmp/lane_d_llm_results.json \
  --enable-llm-arm \
  --llm-model openai/gpt-6-luna \
  --llm-base-url https://openrouter.ai/api/v1 \
  --llm-temperature 0 \
  --llm-timeout 180 \
  --preflight-dir /tmp/lane_d_llm_preflight
```

Expect timings, timestamps, provider response IDs, and model outputs to vary
across live LLM reruns.

## SHA-256 digest pins

This report derives its numbers from the following raw artifacts:

| Raw artifact (relative to repository root) | SHA-256 |
| --- | --- |
| [`docs/evidence/2026-12-26-lane-d-llm-arm/lane_d_llm_results.json`](../evidence/2026-12-26-lane-d-llm-arm/lane_d_llm_results.json) | `6c9a96d19da1af6e203d80b72e3828013e43ed338d942310623ac410df422676` |
| [`docs/evidence/2026-12-26-lane-d-llm-arm/preflight/metadata.json`](../evidence/2026-12-26-lane-d-llm-arm/preflight/metadata.json) | `652f77d3a539ec62eb66716e1316df7507edc508bd095bf30dded6bf66c61089` |
| [`docs/evidence/2026-12-26-lane-d-llm-arm/preflight/response-body.bin`](../evidence/2026-12-26-lane-d-llm-arm/preflight/response-body.bin) | `a73fc571602098ed189c7d23e46f71fd001da6b4093b62cab381879de1e9f13c` |
