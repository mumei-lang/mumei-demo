# Mumei Demo

Mumei Demo runs repeatable scenarios and benchmark lanes; it measures outcomes but never decides acceptance or strengthens evidence.

## Why use it

- Compare successes, misses, and negative controls; recheck artifacts without treating green runs as proof.
- Keep deterministic fixture outcomes separate from opt-in LLM measurements.

## Ecosystem

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 240}}}%%
flowchart TB
  dev["<b>Developer or AI coding agent</b><br/>[Person]"]
  subgraph eco["Mumei ecosystem [Software System]"]
    agent["<b>mumei-agent</b><br/>[Container: Python CLI, MCP]<br/>Proposes: audit, extract-spec, migrate, heal"]
    core["<b>mumei</b><br/>[Container: Rust CLI, Z3]<br/>Decides .mm contracts"]
    lean["<b>mumei-lean</b><br/>[Container: Python, Lean 4]<br/>Decides selected Z3 unknowns"]
    demo["<b>mumei-demo</b><br/>[Container: scenarios, benchmarks]<br/>Measures; never strengthens evidence"]
  end
  llm["<b>LLM provider</b><br/>[External System, optional]"]
  ci["<b>Consumer or CI</b><br/>[External System]<br/>verify-cert, claims"]
  dev -- "existing code or spec" --> agent
  dev -- ".mm contracts" --> core
  agent -- "candidate .mm" --> core
  agent -. "generation, repair" .-> llm
  core -- "unknown obligations" --> lean
  lean -- "lean_verified" --> core
  core -- "counterexample → heal" --> agent
  core -- "proof certificate" --> ci
  demo -. "measures" .-> core
  classDef person fill:#08427b,stroke:#073b6f,color:#fff
  classDef container fill:#438dd5,stroke:#3c7fc0,color:#fff
  classDef ext fill:#999999,stroke:#8a8a8a,color:#fff
  class dev person
  class agent,core,lean,demo container
  class llm,ci ext
  style eco fill:none,stroke:#444,stroke-dasharray:5 5
```

Zoom in or out: [C4 context, container and component views](https://github.com/mumei-lang/mumei/blob/develop/docs/ARCHITECTURE.md#c4-views).

Agents propose; Core + Z3, Lean, and explicit acceptance rules decide; the demo measures without strengthening evidence. See the canonical [Verification-Native boundary](https://github.com/mumei-lang/mumei/blob/develop/docs/VERIFICATION_NATIVE.md).

| Repository | Role | Authority | Start here when |
| --- | --- | --- | --- |
| [`mumei`](https://github.com/mumei-lang/mumei) | Language, Z3 verifier, compiler, proof certificates and evidence checks | Decides: Core + Z3 and explicit acceptance rules | you write or verify `.mm` contracts |
| [`mumei-agent`](https://github.com/mumei-lang/mumei-agent) | Audit, specification extraction, generation, repair and verifier orchestration (CLI and MCP) | Proposes: candidates and observations only | you start from existing code or a natural-language spec |
| [`mumei-lean`](https://github.com/mumei-lang/mumei-lean) | Lean 4 backend for obligations Z3 leaves `unknown` | Decides selected obligations: Lean kernel, then Mumei acceptance | Z3 returns `unknown`, or you want a dual check |
| **[`mumei-demo`](https://github.com/mumei-lang/mumei-demo)** | Reproducible scenarios, benchmark lanes and negative controls | Measures: never strengthens evidence | you want evidence of what works and what does not |

## Trust boundary

Scenario success, finite replay, benchmark scores, and LLM output are observations; trusted checkers and consumer rules decide acceptance.

## Quick start
```bash
make setup
make demo
CI_FIXTURE_MODE=1 make demo-ci
```

## Try it
Run the deterministic fixture demo:

```bash
CI_FIXTURE_MODE=1 make demo-no-mm
```

```text
l1_audit/detect_bug: PASS
l2_migrate/generate_skeleton: PASS
```

It shows the audit and migration outcomes in fixture mode without a live LLM run.

## Capabilities

| Lane | Measures |
| --- | --- |
| A | Source-contract checks against buggy and fixed implementations. |
| B | Source-to-machine translation validation within its declared profile. |
| C | Existing-code audits, with no-LLM and opt-in LLM runs kept distinct. |
| D | Whether real historical defects in public projects (six bug-fix pairs from date-fns, Go and CPython) are found and how much specification effort they need. |
| Reporting | The lanes report different claims; there is no combined score. |

Latest Lane D run (2026-12-25/26 UTC): 0/6 pinned defects matched in both the deterministic and the opt-in LLM arm; two hand-written contracts separate both in-profile buggy/fixed pairs. Details: [docs/BENCHMARKS.md](https://github.com/mumei-lang/mumei-demo/blob/main/docs/BENCHMARKS.md).

For a reproducible walkthrough, see [existing Go code to independent consumer recheck](scenarios/reference_flow/README.md).

## Committed benchmark snapshots

<!-- scoreboard:start -->
### Specimen benchmark

An executable corpus of deliberately broken Python/TypeScript/Go/Rust/Solidity apps with ground-truth defects, scored with `mumei-agent audit`. It includes defect classes the tools don't detect yet, so the score is expected to rise over time.

![Detection by language](specimens/scoreboard/by_language.svg)

Latest committed baseline:

- No LLM — 2026-11-29, mumei-agent `bb49e10`, mumei `7e9b954`: 37/171 detected (22%), 50/171 detected or function-flagged, precision 93% of 45 findings, 0 legacy false alarms on fixed code (0 code-evidence false alarms; 0 non-code findings; 16 specimens)
- With LLM (`openai/gpt-6-luna`) — 2026-11-03, mumei-agent `e8be527`, mumei `36eb534`: 12/171 detected (7%), 65/171 detected or function-flagged, precision 10%–87% of 200 findings, adjudication incomplete (339 unreviewed, 0 stale), 211 legacy false alarms on fixed code (28 code-evidence false alarms; 151 cross-validation spec diagnostics, 32 spec health issues; 16 specimens)

Exploratory reruns are not folded into this baseline until finding adjudication is current.

Details and history: [specimens/README.md#scoreboard](https://github.com/mumei-lang/mumei-demo/blob/main/specimens/README.md#scoreboard).
<!-- scoreboard:end -->

### Lane A — Source-contract benchmark

<!-- contract-bench:start -->

Evidence snapshot: recorded 2026-11-30 and 2026-12-06; verifier for mumei-checked rows `mumei 0.7.3` (`fb5b465`).

| Arm | Model | Both right | False acceptance | False positive | Cost |
|---|---|---:|---:|---:|---:|
| mumei (reference ports) | — | 71 / 71 | 0 | 0 | — |
| LLM only (judges the source) | openai/gpt-6-luna | 58 (55–59) / 71 | 2 (0–2) | 11 (10–16) | $0.14 |
| mumei + LLM (LLM ports, mumei checks) | openai/gpt-6-luna | 46 (46–48) / 71 | 0 | 2 (1–3) | $0.15 |
| mumei + LLM contract (LLM writes the contract, reference ports) | openai/gpt-6-luna | 49 / 71 | 2 | 14 | $0.03 |

Fidelity gate note: mumei + LLM (LLM ports, mumei checks) excludes 21 (21–23) raw verifier proof(s) per run from acceptance. False acceptance and fixed-proven are post-gate projections; raw verifier outcomes, unresolved/unsupported rows and fixed-side impact are in [proofs/RESULTS.md](https://github.com/mumei-lang/mumei-demo/blob/main/proofs/RESULTS.md).

The reference row uses hand-written ports, so it is a contract-expression check rather than a detection result. Full outcome taxonomy, per-language results and caveats: [proofs/RESULTS.md](https://github.com/mumei-lang/mumei-demo/blob/main/proofs/RESULTS.md).

<!-- contract-bench:end -->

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
Details, complementarity, findings by kind and per-language numbers: [specimens/COMPARISON.md](https://github.com/mumei-lang/mumei-demo/blob/main/specimens/COMPARISON.md).
<!-- comparison:end -->

## Documentation
- **Start/use:** [Demo guide](https://github.com/mumei-lang/mumei-demo/blob/main/docs/DEMO_GUIDE.md), [scenario catalog](https://github.com/mumei-lang/mumei-demo/blob/main/docs/SCENARIO_CATALOG.md) (state transfer, settlement, compliance, extraction, audits, negative controls), [showcase](https://github.com/mumei-lang/mumei-demo/blob/main/docs/DEMO_SHOWCASE.md), [Make/CLI](https://github.com/mumei-lang/mumei-demo/blob/main/docs/REFERENCE.md), [CI](https://github.com/mumei-lang/mumei-demo/blob/main/docs/CI_REFERENCE.md).
- **Reference/trust/project:** [Benchmarks](https://github.com/mumei-lang/mumei-demo/blob/main/docs/BENCHMARKS.md), [scenario spec](https://github.com/mumei-lang/mumei-demo/blob/main/docs/SCENARIO_SPEC.md), [harness contracts](https://github.com/mumei-lang/mumei-demo/blob/main/docs/HARNESS_CONTRACTS.md), [evidence-edge taxonomy](https://github.com/mumei-lang/mumei-demo/blob/main/docs/EVIDENCE_EDGE_TAXONOMY.md), [documentation hub](https://github.com/mumei-lang/mumei-demo/blob/main/docs/README.md), [canonical boundary](https://github.com/mumei-lang/mumei/blob/develop/docs/VERIFICATION_NATIVE.md), [Roadmap](https://github.com/mumei-lang/mumei-demo/blob/main/docs/ROADMAP.md).

## License

Apache-2.0; see [`LICENSE`](https://github.com/mumei-lang/mumei-demo/blob/main/LICENSE).
