# Mumei Demo

> **Verification is exact but narrow. LLM review is broad but unreliable. The bottleneck in combining them is translating LLM output into formal specifications — and that is the frontier this project works on.**

This repository is the executable evidence pack for the Mumei verification ecosystem: reproducible scenarios and benchmarks that measure — and commit as evidence — what the tools **can and cannot** do. It is not a product demo; it is a measurement instrument, and it reports non-capability as honestly as capability. The implementation lives in [`mumei`](https://github.com/mumei-lang/mumei), [`mumei-agent`](https://github.com/mumei-lang/mumei-agent), and [`mumei-lean`](https://github.com/mumei-lang/mumei-lean).

## Quick start

```bash
make setup && make demo
```

Use `CI_FIXTURE_MODE=1 make demo-ci` for the deterministic validation path. Setup, every demo target, dashboards, optional experiments, and troubleshooting are in [`docs/DEMO_GUIDE.md`](docs/DEMO_GUIDE.md); command and environment details are in [`docs/REFERENCE.md`](docs/REFERENCE.md). The GitHub Actions audit-evidence adoption path is in [`docs/CI_REFERENCE.md`](docs/CI_REFERENCE.md).

The optional [IO behavioral refinement scenario](scenarios/io_behavioral_refinement/README.md) checks finite request/response traces and rejects observable protocol violations without claiming deductive refinement.

The [verified kernel benchmark series](docs/analysis/2026-12-20-high-performance-verified-benchmarks.md) compares two bounded i64 Mumei kernels with naive native loops, with reproducible fixtures, pinned live timings, and consumer rechecks.

## What the evidence says

Three benchmark lanes measure three different claims. There is no combined score, because the claims are different — confusing them is the main way to misread this repository.

**The core tradeoff, measured on the same 171 planted defects:**

| Approach | Detection rate | False alarms on correct code | What a verdict is |
|---|---:|---:|---|
| LLM reviewing alone | 61% | 76 | an opinion — broad but unreliable |
| mumei verifying alone | 22% | **0** | a mathematical proof — narrow but exact |

**The central positive claim: verification itself works.** When a contract exists, the checker separates buggy from fixed code perfectly — 71/71 cases, with **zero false acceptance** (never certifying a bug as correct). A vacuity control (the same check with `ensures: false`, which must fail) passes 71/71, so the checker is not trivially passing everything.

**The bottleneck is specification, not verification.** When the LLM writes the contract, false acceptance appears (4–5 cases): the contract itself is too weak to catch the defect — the verifier is sound, but garbage-in applies to specifications. When the LLM translates code into the verification language, a fidelity gate blocks 21–23 of 71 translations per run because they lose meaning. The bench exists to measure exactly this frontier.

**The two approaches are complements, not competitors.** mumei and the LLM catch mostly *different* defects — their union covers 126/171. mumei's role is not to replace review but to make the claims it does cover into proof instead of opinion.

The evidence numbers behind these claims, lane by lane, are below. All figures are committed evidence snapshots with their measurement date and tool commit; baselines are not replaced by exploratory reruns until their review state is complete, so committed numbers can lag current capability in either direction.

## Lane 1 — Specimen benchmark: can the tools find planted bugs?

An executable corpus of deliberately broken Python/TypeScript/Go/Rust/Solidity apps with ground-truth defects, scored with `mumei-agent audit`. It includes defect classes the tools don't detect yet, so the score is expected to rise over time.

<!-- scoreboard:start -->
### Specimen benchmark

An executable corpus of deliberately broken Python/TypeScript/Go/Rust/Solidity apps with ground-truth defects, scored with `mumei-agent audit`. It includes defect classes the tools don't detect yet, so the score is expected to rise over time.

![Detection by language](specimens/scoreboard/by_language.svg)

Latest committed baseline:

- No LLM — 2026-11-29, mumei-agent `bb49e10`, mumei `7e9b954`: 37/171 detected (22%), 50/171 detected or function-flagged, precision 93% of 45 findings, 0 legacy false alarms on fixed code (0 code-evidence false alarms; 0 non-code findings; 16 specimens)
- With LLM (`openai/gpt-6-luna`) — 2026-11-03, mumei-agent `e8be527`, mumei `36eb534`: 12/171 detected (7%), 65/171 detected or function-flagged, precision 10%–87% of 200 findings, adjudication incomplete (339 unreviewed, 0 stale), 211 legacy false alarms on fixed code (28 code-evidence false alarms; 151 cross-validation spec diagnostics, 32 spec health issues; 16 specimens)

Exploratory reruns are not folded into this baseline until finding adjudication is current.

Details and history: [specimens/README.md#scoreboard](specimens/README.md#scoreboard).
<!-- scoreboard:end -->

## Lane 2 — Contract benchmark: given a contract, does verification separate buggy from fixed?

Each of 71 specimen defects gets one contract; the buggy and the fixed function are both checked against it. The right answer is "buggy refuted, fixed proven". The reference row uses hand-written ports, so it measures contract expressiveness and checker correctness — it is not a detection result. The LLM rows are the comparison.

<!-- contract-bench:start -->

Evidence snapshot: recorded 2026-11-30 and 2026-12-06; verifier for mumei-checked rows `mumei 0.7.3` (`fb5b465`).

| Arm | Model | Both right | False acceptance | False positive | Cost |
|---|---|---:|---:|---:|---:|
| mumei (reference ports) | — | 71 / 71 | 0 | 0 | — |
| LLM only (judges the source) | openai/gpt-6-luna | 58 (55–59) / 71 | 2 (0–2) | 11 (10–16) | $0.14 |
| mumei + LLM (LLM ports, mumei checks) | openai/gpt-6-luna | 46 (46–48) / 71 | 0 | 2 (1–3) | $0.15 |
| mumei + LLM contract (LLM writes the contract, reference ports) | openai/gpt-6-luna | 49 / 71 | 2 | 14 | $0.03 |

Fidelity gate note: mumei + LLM (LLM ports, mumei checks) excludes 21 (21–23) raw verifier proof(s) per run from acceptance. False acceptance and fixed-proven are post-gate projections; raw verifier outcomes, unresolved/unsupported rows and fixed-side impact are in [proofs/RESULTS.md](proofs/RESULTS.md).

The reference row uses hand-written ports, so it is a contract-expression check rather than a detection result. Full outcome taxonomy, per-language results and caveats: [proofs/RESULTS.md](proofs/RESULTS.md).

<!-- contract-bench:end -->

## Lane 3 — Three-arm comparison: mumei only vs mumei + LLM vs LLM only

The same 171 defects, the same scoring, three ways of looking for them. Read the precision range carefully: findings still under review widen it. Note also what the mumei + LLM false alarms actually are — 183 of 211 are diagnostics about the extracted specification's quality, not verifier violations.

<!-- comparison:start -->
### mumei only vs mumei + LLM vs LLM only

![mumei only vs mumei + LLM vs LLM only](specimens/scoreboard/arms.svg)

Evidence snapshot: measured 2026-11-03–2026-12-06; mumei-agent commits: mumei + LLM `3cd149c`, mumei only `bb49e10`; mumei commits: mumei + LLM `fb5b465`, mumei only `7e9b954`.

| | Detected | Detected or flagged | Precision | False alarms on fixed code | Cost per pass | Time per pass |
|---|---:|---:|---:|---:|---:|---:|
| mumei only | 37 (22%) | 50 (29%) | 93% | 0 | $0.00 | 105 s wall |
| mumei + LLM | 25 (15%) | 96 (56%) | 12%–100% | 240 | unknown | — |
| LLM only (3 runs, median) | 105 (61%), range 105–106 | 137 (80%), range 136–139 | 63%–100% | 76, range 68–79 | $0.06 | 22 min model time |

Same 171 planted defects and the same scoring for every row; LLM rows use `openai/gpt-6-luna`.
Precision is a range while findings are unreviewed (median unreviewed per run: mumei + LLM 224, LLM only 64).
Of the 333 mumei + LLM findings on fixed code (240 false alarms, 93 reviewed as real), 320 are spec diagnostics (cross-check gaps and spec health issues) rather than verifier violations.
Details, complementarity, findings by kind and per-language numbers: [specimens/COMPARISON.md](specimens/COMPARISON.md).
<!-- comparison:end -->

## Scenario demos: small illustrations of specific bug classes

Beyond the benchmarks, runnable scenarios each demonstrate one class of bug an LLM can miss, and the evidence Mumei produces for it:

| Scenario | Bug an LLM can miss | Mumei evidence |
|---|---|---|
| Ownership Transfer | `hostile_takeover` skips `accept` and tries `Idle → Transferred`. | Effect checking rejects `InvalidPreState`. |
| RTGS Settlement | A transfer breaks balance conservation or settles before validation. | Z3 checks contracts; Lean certifies deeper invariants when available. |
| RegTech Compliance | A `match` omits `CustomerType::PEP`. | Exhaustiveness checking reports the missing case. |
| No-.mm Multi-language Audit | Existing code has no `.mm` specification yet. | The audit gate reports violations, counterexamples, and `next_steps`. |

The full scenario list, including negative controls, charter gating, DeFi invariants, and test-observation checks, is in [`docs/SCENARIO_CATALOG.md`](docs/SCENARIO_CATALOG.md). The `mumei_develop_audit` dogfooding scenario passes all three layers with zero original findings; evidence, metrics, before/after output, and recordings are in [`docs/DEMO_SHOWCASE.md`](docs/DEMO_SHOWCASE.md).

```mermaid
flowchart LR
    Code["LLM-generated or existing code"] --> Agent["mumei-agent<br/>audit / repair"]
    MM[".mm source"] --> Core["mumei + Z3"]
    Agent -->|candidate contracts and code| Core
    Core -->|verified / refuted| Evidence["proof and audit evidence"]
    Core -->|unknown, opt-in escalation| Lean["mumei-lean + Lean 4"]
    Lean -->|kernel-audited certificates| Evidence
    Evidence --> Eval["scenario and benchmark evaluation"]
```

The diagram shows the upstream verification and opt-in escalation flow. Some scenarios additionally pass an already emitted proof certificate to the mumei-lean bridge as certificate-integration evidence, even when Z3 verification succeeded. The demo evaluates recorded evidence; it does not turn finite replay, LLM output, or a successful scenario into additional proof.

## Architecture

| Layer | Repository | Role |
|---|---|---|
| L1 | [`mumei`](https://github.com/mumei-lang/mumei) + Z3 | Contract language, automatic verification, compilation evidence |
| L2 | [`mumei-agent`](https://github.com/mumei-lang/mumei-agent) | AI-guided repair, extraction, and multi-language audit orchestration |
| L3 | [`mumei-lean`](https://github.com/mumei-lang/mumei-lean) + Lean 4 | Independent proof backend for escalated obligations |

The ownership and acceptance boundary across these repositories is defined in [mumei's verification-native architecture](https://github.com/mumei-lang/mumei/blob/develop/docs/VERIFICATION_NATIVE.md). This repository measures capability and non-capability through reproducible scenarios; stronger assurance must come from the relevant trusted checker, not from demo success.

## Documentation

| Document | Contents |
|---|---|
| [`docs/SCENARIO_CATALOG.md`](docs/SCENARIO_CATALOG.md) | Full scenario catalog and output examples |
| [`docs/DEMO_GUIDE.md`](docs/DEMO_GUIDE.md) | Setup, all targets, optional demos, dashboards, troubleshooting |
| [`docs/BENCHMARKS.md`](docs/BENCHMARKS.md) | Benchmark lanes, measurement dates, tool commits, remeasurements |
| [`docs/DEMO_SHOWCASE.md`](docs/DEMO_SHOWCASE.md) | Recordings and detailed dogfooding evidence |
| [`docs/SCENARIO_SPEC.md`](docs/SCENARIO_SPEC.md) | Scenario schema and how to add scenarios |
| [Human intake operator guide](docs/human-intake-operator-guide.md) | Collect adjudications across channels; see which human decisions are still pending |

## License

Apache-2.0; see [`LICENSE`](LICENSE).
