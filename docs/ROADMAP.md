# mumei-demo Roadmap

## External verifier pilot (cvc5 CPC + Ethos)

Feasibility pilot, not adopted. The
[adoption review](analysis/2026-12-24-external-verifier-adoption-review.md)
records the composite consumer gate controls
(`make demo-external-verifier-controls`), the open adoption gates and the
recommended decision criteria.

## Verification-Native assurance regression program

Follow the [canonical implementation order](https://github.com/mumei-lang/mumei/blob/develop/docs/CROSS_PROJECT_ROADMAP.md#verification-native-program-ordered-implementation)
and [shared architecture contract](https://github.com/mumei-lang/mumei/blob/develop/docs/VERIFICATION_NATIVE.md).
[C13](https://github.com/mumei-lang/mumei-demo/issues/118) extends the existing
scenario-evidence, Charter, controls, observations and freshness regressions;
it does not replace them or add a grade system.

The initial C02 schema/fixture gate lives in Mumei and is explicitly synthetic.
Later demo slices bind actual producer/consumer evidence, planner decisions
and native artifacts. They must include fixed-spec buggy/fixed pairs, weak
specifications, unreachable assumptions, incorrect body ports, stale/replaced
or missing evidence, adapter incompatibility, explicit selection and denied
fallback. Track false acceptance, false positives, unsupported/inconclusive
outcomes and environment errors separately.

[Benchmark lanes](BENCHMARKS.md) ([#189](https://github.com/mumei-lang/mumei-demo/issues/189))
extend this C13 regression surface: the same buggy/fixed source-contract pairs exercise
native-object acceptance, but a source proof, an unchecked native attempt, and an audit
finding cannot substitute for a successful machine-TV acceptance.

C13 progress: the contract benchmark now keeps the assurance outcome taxonomy
separate instead of using one inconclusive bucket: false acceptance, false
positive, unsupported input/generated output/capability, undetermined
inconclusive outcome, environment failure and budget exhaustion are counted
independently. Verifier runs also record per-attempt wall time and declared
timeout budget, while provider usage keeps model time and cost distinct.
Committed rows recorded before that instrumentation keep their outcome
taxonomy but show unavailable verifier timing as unknown. This is measurement
and regression control only — not proof truth, Evidence acceptance or grade
promotion.

C13 progress: the mutation-control lane now applies the same separation to
negative-control coverage. A surviving mutant is reported as potential false
acceptance for that mutation, while invalid mutant outcomes are counted
independently as unsupported input/capability, residual inconclusive outcome,
environment failure or budget exhaustion. The regression-gate summary carries
the same invalid-outcome breakdown. Baseline fixed-port results are counted
separately, and a non-proven baseline still yields no mutation score for that
case, so missing coverage cannot make the control pass. New runs retain wall
time and declared timeout budget for the baseline and mutant verifier calls;
committed rows recorded before that instrumentation report measured-call
coverage as unknown instead of appearing fully measured. Per-call temporary
source preparation, verifier execution and result classification are included;
mutation generation, report rendering and runner orchestration remain outside.
This is measurement and regression control only — not proof truth, Evidence
acceptance or grade promotion.

C13 progress: the regression gate now applies the same separation to changes
under a pinned contract. Regressions let through remain the false-acceptance
surface and good changes blocked remain the false-positive surface, while
unresolved regression and keep-fix outcomes are counted independently as
unsupported input/generated output/capability, residual inconclusive outcome,
environment failure or budget exhaustion. Model time stays separate from
verifier wall time and declared timeout budget; the report shows totals over
recorded runs plus measured-versus-expected verifier-call coverage so
historical rows and partial refreshes do not look fully instrumented.
Certificate emission/rechecks, gate orchestration and report rendering stay
outside verifier time. This is measurement and regression control only — not
proof truth, Evidence acceptance or grade promotion.

C13 progress: the machine-TV benchmark now applies the same separation to the
native lane. Acceptance of a refuted buggy port is counted as false acceptance;
fresh source rejection of a proven fixed port is counted as a false positive;
LLVM/object mismatches are counted as translation mismatches rather than
source-level false positives. Unsupported profile outcomes, residual
inconclusive outcomes, environment failures and budget exhaustion are counted
independently. Source Z3 checks and the vacuity control keep wall time and
declared timeout budget separate from native build, acceptance and diagnostic
recheck commands, with measured-versus-expected coverage explicit for older or
partial rows. This is measurement and regression control only — not proof
truth, Evidence acceptance or grade promotion.

C13 progress: the native replay lane now keeps replay evidence measurement
separate as well. Unresolved reference-port, LLM-witness reference-port and
LLM-port verdicts are counted independently as unsupported input/capability,
residual inconclusive outcome, environment failure or budget exhaustion. Port
verification wall time and declared timeout budget are measured separately from native driver execution,
replay input preparation and report rendering, with measured-versus-expected
coverage explicit for historical rows. This is measurement and regression
control only — not proof truth, Evidence acceptance or grade promotion.

C13 progress: the port-divergence translation diagnostic now keeps verifier
measurement separate as well. Diverged, still-refuting and inconclusive rows
remain distinct assurance diagnostics; unresolved reference-port and LLM-port
verdicts are counted independently as unsupported input/generated output or
capability, residual inconclusive outcome, environment failure or budget
exhaustion. Reference ports are measured once per case/input because their
verdicts are reused, while each accepted LLM port is measured per replayed
row/input. Missing or invalid generated bodies and pre-verifier input
failures stay unsupported but do not create expected verifier-call measurement
slots. This is measurement and regression control only — not proof truth,
Evidence acceptance or grade promotion.

[C08](https://github.com/mumei-lang/mumei/issues/788) checks native evidence
binding; [C09](https://github.com/mumei-lang/mumei/issues/789) checks only the
declared translation subset; [C10](https://github.com/mumei-lang/mumei/issues/790)
adds clean-consumer checks. Hash consistency, finite execution and model proof
remain distinct from semantic correctness, authenticity and runtime authority.
The current Charter/record examples are not retroactively promoted.

## Scenario evidence: requirements-to-CI example

The Charter scenario opts into `mumei-demo.scenario-evidence/v1`. Readers
revalidate the required claims and artifacts, independently display proof grades
and dependency completeness, and separate model evidence, finite observations,
declared assumptions, unverified connections, and exclusions. Existing scenarios
without the evidence configuration keep their existing contract.

`make demo-charter-regression` connects the existing Charter, negative-control,
and test-observation scenarios without pretending they prove a single model.

C13 progress: the optional `evidence_check_schedule` regression now also
covers incomplete adapter output. Its large-output fixture emits more than
the agent's 64 KiB capture bound, but the captured prefix is itself a valid
`mumei.verification-evidence/v1` document padded to exactly 64 KiB. The
scenario therefore fails if a truncated prefix is merely handed to Core as
valid evidence: the host-declared exit-code selection may remain `selected`,
while `evidence_check` must be `failed` and `evidence_acceptance` must be
false. A recording Core wrapper is probe-checked before the attempt and must
not be invoked for the incomplete output, so the gate cannot pass merely
because Core rejected the bytes. The same fixture uses an absolute Python
executable because scheduled children run with a minimal environment.
Integration CI runs the scenario through `make demo-evidence-check-schedule`.
This remains a regression gate only — not Evidence truth, adapter adoption or
grade promotion.

C13 progress: the optional `verify_plan` regression now also pins planner
selection and configuration policy. An explicit available adapter records
`selected_explicit` without fallback; a missing explicit adapter with fallback
denied leaves `selected` null and blocks the automatic route; and a pinned
tool-version mismatch excludes the affected adapter while a compatible priority
candidate may still be selected. Host-declared schema-valid adapter settings
are recorded exactly with a pinned configuration fingerprint, while
out-of-schema settings and sensitive setting channels reject the planning
command before any route or partial plan and do not echo the submitted fake
sentinel value. Integration CI runs the scenario through
`make demo-verify-plan`. These are selection/configuration/exclusion
regressions only — not adapter execution, output meaning, Evidence truth or
grade promotion.

C13 progress: required claims may pin `evidence_kind` (exact match over the
claim and its dependency coverage), so a requirement written for model proof
cannot be satisfied by finite replay or another backend's evidence with the
same grade — including one reached transitively. `dependency_kinds` extends
that pin per claim atom, so a mixed-kind chain can pin each claim's own kind
(the selected claim and any reachable dependency may be named; names outside
the coverage fail closed). Per-claim pins compose with a uniform
`evidence_kind` instead of overriding it. `content_hash`/`proof_hash` pins
bind a requirement to the reviewed producer bytes, so a same-atom claim
regenerated with different bytes no longer satisfies it. Synthetic
regression cases cover the pinned-match, substituted-kind,
per-claim-selector and producer-hash arms.

The real binary checks G4, complete dependencies, and stale-certificate rejection;
seventeen explicitly synthetic reader cases cover missing/replaced evidence,
staleness, missing dependencies, required artifact omissions, and failure preservation.
CI saves diagnostics, current reviewed inputs, and the baseline Git diff.
The [runbook](../scenarios/charter_gate_demo/README.md) is the executable reference.

Cross-repo responsibilities remain unchanged: `mumei` owns verification, grades,
Claim Book and Charter gates; `mumei-agent` owns test harvesting and repair tools;
`mumei-lean` remains an optional proof backend; `mumei-demo` binds and presents
scenario evidence. No compiler DSL, alternate grade, audit-key alias, mandatory
LLM step, or new Lean guarantee is introduced. Production/runtime correspondence
remains outside that Charter example.

## Limited single-record execution experiment

The independent [fixed execution adapter](RECORD_EXECUTION.md) now accepts only
data proposals for single-record reads/value updates. Current authority and
version checks run in the same single-process lock as publication. Typed,
copied initial state, strict JSON parsing, serialized policy configuration,
minimal audit events and fail-closed fault/concurrency regressions are included.
`make test-record-execution` runs this separately; no existing scenario is
changed or promoted to a new proof grade.

The optional [record-operation scenario](../scenarios/record_execution_demo/README.md)
now joins that adapter with a local `.mm` version contract, fresh independent
Lean model/kernel audit, finite implementation checks and four detected
broken-host variants. Existing evidence readers show independent model proofs
separately, without a new grade or Python promotion. The default 18-scenario
sequence stays unchanged; the optional target requires the pinned Lean toolchain
and is exercised separately in source-built CI. Formal model/Python
correspondence, production authentication/storage, distributed operations and
arbitrary-code confinement remain unproved and outside this experiment.

## Optional declared go-summaries scenario

The optional [go_summaries scenario](../scenarios/go_summaries/README.md)
exercises the `mumei-agent` declared summary route family end to end:
`go build` provisions the go-types helper (SKIPPED without a maintained
toolchain), `go-summaries` emits a
`mumei.go-scalar-parameter-deps/v1` manifest for a two-function fixture
unit, `go-summaries-check` partitions reusable/stale/missing bindings
against a fresh helper report, and `go-summaries-accept` echoes one
binding's declared summary under the strict whole-context gate. It stays
in `OPTIONAL_SCENARIOS` — the default 18-scenario sequence is unchanged
and fixture mode replays recorded payloads for deterministic CI. The
helper remains declared source-analysis infrastructure, not a verifier;
no audit, MCP or planner wiring is implied.

## Optional declared ts-summaries scenario

The optional [ts_summaries scenario](../scenarios/ts_summaries/README.md)
exercises the `mumei-agent` declared summary route family for TypeScript
end to end: `ts-summaries` emits a
`mumei.ts-scalar-parameter-deps/v1` manifest for a two-function fixture
unit, `ts-summaries-check` partitions reusable/stale/missing functions
against a fresh in-process derivation, and `ts-summaries-accept` echoes
one function's declared summary under the strict whole-context gate. It
stays in `OPTIONAL_SCENARIOS` — the default 18-scenario sequence is
unchanged and no toolchain or fixture mode is needed because the analyzer
runs in-process on tree-sitter. The analyzer remains declared
source-analysis infrastructure, not a verifier; no audit, MCP or planner
wiring is implied.

## Optional declared rust-summaries scenario

The optional [rust_summaries scenario](../scenarios/rust_summaries/README.md)
exercises the `mumei-agent` declared summary route family for Rust
end to end: `rust-summaries` emits a
`mumei.rust-scalar-parameter-deps/v1` manifest for a two-function fixture
unit, `rust-summaries-check` partitions reusable/stale/missing functions
against a fresh in-process derivation, and `rust-summaries-accept` echoes
one function's declared summary under the strict whole-context gate. The
check and accept steps `grep` the verdict JSON for the positive verdict so
an exit-0 refusal fails the step instead of passing. It stays in
`OPTIONAL_SCENARIOS` — the default 18-scenario sequence is unchanged and
no toolchain or fixture mode is needed because the analyzer runs
in-process on tree-sitter. The analyzer remains declared source-analysis
infrastructure, not a verifier; no audit, MCP or planner wiring is
implied.

## Optional declared sol-summaries scenario

The optional [sol_summaries scenario](../scenarios/sol_summaries/README.md)
exercises the `mumei-agent` declared summary route family for Solidity
end to end: `sol-summaries` emits a
`mumei.sol-scalar-parameter-deps/v1` manifest for a one-contract fixture
unit, `sol-summaries-check` partitions reusable/stale/missing functions
against a fresh in-process derivation, and `sol-summaries-accept` echoes
one function's declared summary under the strict whole-context gate. It
stays in `OPTIONAL_SCENARIOS` — the default 18-scenario sequence is
unchanged and no toolchain or fixture mode is needed because the analyzer
runs in-process on tree-sitter. The analyzer remains declared
source-analysis infrastructure, not a verifier; no audit, MCP or planner
wiring is implied.

## Optional semantic-gap negative-control scenario

The optional [semantic_gap_controls scenario](../scenarios/semantic_gap_controls/README.md)
registers the first adapter-level semantic-gap control suite: canonical contract
diff, transformation-edge mismatch, vacuity or unreachable cover, bounded-profile
escape, dependency freshness drift, and resource-exhaustion/no-progress
classification each carry an explicit expected detection surface. It also
digest-pins the reviewer-comprehension rubric and the
[three-layer specification design](design/three-layer-specification-scenario.md).
It stays in `OPTIONAL_SCENARIOS` — the default 18-scenario sequence is unchanged.
The report is control evidence only: it does not claim end-to-end verifier
detection, semantic equivalence, deductive correctness, termination, or progress.

## Optional three-layer specification scenario

The optional [three_layer_spec_sqrt scenario](../scenarios/three_layer_spec_sqrt/README.md)
implements the first bounded integer-square-root slice of the
[three-layer specification design](design/three-layer-specification-scenario.md).
It fixes machine-readable artifact identity, input domain, exact tolerance,
deterministic input generation, resource/failure boundaries, explicit cross-layer
relations, finite execution observations, and four fail-closed negative controls.
It stays in `OPTIONAL_SCENARIOS` — the default 18-scenario sequence is unchanged.
The report applies the shared reviewer-comprehension rubric and digest-links the
semantic-gap control manifest, but finite execution remains observation only: it
is not full-domain proof, termination/progress evidence, semantic equivalence, or
a speed benchmark.

## Optional IO behavioral refinement scenario (Horizon 3)

The optional [IO behavioral refinement scenario](../scenarios/io_behavioral_refinement/README.md)
checks finite observable traces of a serial in-memory line reader against an
abstract protocol. It checks order, request/response identity and values,
and whether termination leaves a pending request. Synthetic negative controls
reject trace violations even when the effect itself is allowed. This adapter-level
scenario does not claim deductive refinement or OS/runtime correspondence and
does not change the default scenario sequence.

## Cross-project no-.mm scenario contract

`mumei-lang/mumei/docs/CROSS_PROJECT_ROADMAP.md` owns the global V1 order. Demo scenarios that cover the no-`.mm` path must keep the same `audit -> migrate-suggest -> heal` gate order as `mumei-agent audit --auto-migrate --auto-heal` and MCP `scan_and_fix`.

For `scenarios/no_mm_audit`, the user-facing copy stays in this order: 既存コードを渡すだけでバグ箇所を指摘 / 仕様から既存コードとの差分を指摘 / 仕様単独でおかしい場合を指摘, then `next_steps`, `artifact_keys`, and `harness_contract`. `next_steps` is the only human-review entrypoint before `migration_hints`, `healed_files`, or `heal_errors` evidence is accepted.

## Contract vocabulary regression — docs/README coverage

`scripts/check_scenario_contracts.py` validates both scenario JSON files and docs/README files against the canonical forbidden-alias list. The docs check targets key-like contexts (backtick-quoted, code-fenced, or JSON-key style) to avoid false positives on regular English prose while catching contract-key drift.

Covered docs: `docs/HARNESS_CONTRACTS.md`, `docs/ROADMAP.md`, `docs/SCENARIO_SPEC.md`, `scenarios/no_mm_audit/README.md`, `scenarios/spec_code_verification_suite/README.md`.

Run the local scenario/docs contract gate before opening a PR that touches those scenario JSON files or docs:

```bash
python3 scripts/check_scenario_contracts.py
python3 -m pytest tests/test_check_scenario_contracts.py -q
```

CI enforces the same gate through `.github/workflows/contract-vocabulary.yml` on pull requests into `main`. This is the mumei-demo complement to the canonical `mumei/scripts/check_contract_vocabulary.py` gate.

## 2026-10: Claim Book, charter, controls, and test-observation scenarios (#78–#81)

- **#78 — Claim Book reporting:** certificate-writing steps may opt into Claim Book reporting. Per-step claim counts, grades, freshness, and incomplete dependency coverage appear in reports and summaries; this evidence is informational and never changes step or scenario status. This extends existing scenarios rather than adding a separate Claim Book scenario.
- **#79 — Charter Gate (`make demo-charter`):** locks a reviewed dosage Charter and records expected rejection of weakened or narrowed contracts, a trusted shortcut below the required grade, and edited Charter text. Scenario commands run on an output-directory copy.
- CI dogfood: run `mumei-lang/mumei/.github/workflows/mumei-gate.yml@develop` on `charter_gate_demo`'s `correct.mm` at G4 with Charter enabled.
- **#80 — Negative Controls (`make demo-negative-controls`):** holds the dosage implementation constant while contrasting weak and strong contracts. The report records controls, vacuity, and Claim Book gate evidence; a surviving mutant still requires human review.
- **#81 — Test Observations (`make demo-test-observation`):** harvests Python and Rust tests, then compares the observations with a deliberately wrong and an aligned contract using `mumei observe`. Missing or malformed reports fail closed; the fixture-mode scenario does not require an LLM.
- Current specimen scoreboard, copied verbatim from the README:

  `Latest — no LLM: 10/171 detected (6%), 29/171 detected or function-flagged · with LLM: not run yet`

Regression gate: `python3 scripts/check_scenario_contracts.py` and
`python3 -m pytest tests/test_check_scenario_contracts.py -q`.

## Priority 16: 大規模ケースでの atom-local proof obligation 合成性検証 — ✅ Implemented

canonical 上位ロードマップは `mumei-lang/mumei/docs/CROSS_PROJECT_ROADMAP.md` の
"Priority 16"、compiler 側 local checkpoint は `mumei/docs/ROADMAP.md` の P20。
本節は demo harness 側の checkpoint。

- ✅ `scenarios/{medical_device,rtgs_settlement,regtech_compliance,defi_invariant,ownership_transfer}_scale/`
  を追加（172 atoms / 依存深さ 5–7 / 各 8 状態の effect 状態機械）。既存シナリオの
  一桁増しで、いずれも Z3 で全 atom 検証済み。
- ✅ 既存の決定的 fixture モードは不変: scale ケースは `SCENARIOS` に入れず
  `SCALE_SCENARIOS` の**別 target**（`make demo-scale` ほか）として実行する。
  `make demo` / `make demo-all` / `make demo-ci` の対象は変わらない。
- ✅ 各 scale シナリオは `verify_scale`（`--proof-cert`）→ `verify_cert_strict`
  （`mumei verify-cert --strict`）→ `trust_surface` → `composability` →
  `agent_scale_report` の順で証拠を積み上げる。
- ✅ 合成の破れは既存の `verification_status` / `verification_violations` /
  `next_steps` でのみ報告する（`mumei-agent scale-report`）。新しい verdict 分類や
  別名 alias は追加しない。
- ✅ 測定値は各シナリオ README の "Measured" 表に記録（closure ratio、composition
  break のパターン別内訳、trust surface、Z3 solver 時間、`budget_policy_fingerprint`）。

## P9-G: Ecosystem Integration — ✅ Implemented

`mumei-lang/mumei-demo` は P9-G NLAE pipeline の Evaluation Loop を担当する。

### Implemented scope

- ✅ `demos/nlae_integration/README.md` — 4 repo demo の実行手順
- ✅ `demos/nlae_integration/run_demo.sh` — `mumei` fixture、`mumei-agent` pipeline、`mumei-lean` fidelity checker を接続する harness
- ✅ `demos/nlae_integration/expected_output.json` — CI regression 用の期待出力

### P9 completion

P9-D/E/F/G の完了により、NLAE integration milestone は実装済み。
