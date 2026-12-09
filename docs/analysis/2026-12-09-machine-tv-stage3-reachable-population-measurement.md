# Machine-TV Stage 3 Reachable-Population Measurement (v0.7.5)

- **Date**: 2026-12-09
- **Roadmap parent**: `mumei-lang/mumei#1713` (Stage 3 exit measurement for Stage 4 go/no-go; see `mumei/docs/analysis/2026-12-08-machine-tv-independent-semantics-production-plan.md` and `mumei/docs/analysis/2026-12-06-machine-tv-store-lift-decision-inputs.md`)
- **Verifier**: `mumei 0.7.4` at `origin/develop` HEAD `c60eff314cc2932faf8a34b66422b712e18dbf68` (post `mumei#1725`, clean worktree)
- **Demo harness**: `mumei-demo` at `9ce7ca61` (`scripts/run_machine_tv_bench.py`, `--jobs 4 --timeout 300`, 0 LLM calls)
- **Toolchain**: `x86_64-pc-linux-gnu`, linked LLVM `17.0.6`, linked Z3 `4.14.1.0`, `cc 11.4.0`, `gnu-ld 2.38`
- **Wall-clock runtime**: `77.312s` (full 71-case benchmark) + `81.228s` (58 × 2 Stage 3 `recheck-machine-tv` runs)

## 1. Default (`disabled`) 71-Case Corpus Baseline Reproduction

Running `scripts/run_machine_tv_bench.py` on all 71 paired cases (142 variants: 71 fixed + 71 buggy) reproduces the Wave 4 baseline (`faa57266` / `b28b8e4b`) identically with zero regressions:

| Metric | Fixed | Buggy | Baseline (`b28b8e4b`) |
|---|---:|---:|---:|
| Z3 source `proven` / `refuted` | 71 proven | 71 refuted | 71 / 71 |
| Vacuity control `ok` | 71 | — | 71 |
| Native `accepted` | **58/71** (58/61 reachable = **95.1%**) | **0/71** | 58/71 fixed, 0 buggy |
| Native `source_refuted` | 0 | 69 | 0 / 69 |
| Native `source_recheck_refuted` | 10 | 0 | 10 / 0 |
| Native `source_outside_profile` | 2 (`PY01-D08`, `PY02-D05`) | 2 (`PY01-D08`, `PY02-D05`) | 2 / 2 |
| Native `inconclusive` | 1 (`GO02-D01`) | 0 | 1 / 0 |
| False acceptance / translation mismatch | 0 / 0 | 0 / 0 | 0 / 0 |

- **Buggy false acceptance**: `0/71`.
- **`PY02-D05`**: `source_outside_profile` on both `fixed` and `buggy` (non-accepted; Gap B `sum` admission gate unchanged).

## 2. Stage 3 Independent-Semantics Double-Check (`advisory` vs `required`)

Every retained bundle from the 58 accepted fixed cases was rechecked via `mumei native-bundle recheck-machine-tv --expected-build-id <build_id> --json --independent-semantics <mode> bundle case.mm` in both `advisory` and `required` modes.

| Mode | Exit 0 (`checked_all` / `checked_partial`) | Exit 3 (`failed_closed`) | Mismatches | Checked Insns | Unchecked Insns |
|---|---:|---:|---:|---:|---:|
| `advisory` | **58/58** (0 `checked_all`, 58 `checked_partial`) | 0/58 | **0** | 820 (69.9%) | 353 (30.1%) |
| `required` | **0/58** (0.0% `checked_all`) | **58/58** (100.0%) | **0** | — | — |

### 2.1 Function-Role Breakdown (183 Functions Across 58 Accepted Bundles)

| Function Role | Total Functions | `checked_all` | Checked Insns | Unchecked Insns | Mismatches |
|---|---:|---:|---:|---:|---:|
| `target_atom` (subject atom) | 58 | **17/58** (29.3%) | 686 | 121 | 0 |
| `__mumei_user_main` (entry atom) | 58 | **58/58** (100.0%) | 116 | 0 | 0 |
| Helper atoms (`deref` ×5, `pick` ×2, `slice_to` ×2) | 9 | **9/9** (100.0%) | 18 | 0 | 0 |
| `main` (C entry wrapper) | 58 | **0/58** (0.0%) | 0 | 232 | 0 |
| **Total** | **183** | **84/183** (45.9%) | **820** | **353** | **0** |

Excluding the C `main` entry wrapper, **84/125 (67.2%)** source atoms are `checked_all` and **820/941 (87.1%)** source-atom instructions are independently checked with **0 mismatches**.

### 2.2 Checked Instruction Families (820 Total)

| Family (`checked_forms`) | Count |
|---|---:|
| `flags` | 254 |
| `width_conversion` | 217 |
| `integer_alu` | 190 |
| `return` | 122 |
| `shift` | 16 |
| `frame` | 12 |
| `call_boundary` | 5 |
| `sib_address` | 3 |
| `read_only_sib` | 1 |

### 2.3 Unchecked Reason Histogram (353 Total Occurrences Across 58 Bundles)

| Unchecked Reason | Total Occurrences | Cases Affected | `target_atom` Occurrences | `main` Wrapper Occurrences | Representative Instructions |
|---|---:|---:|---:|---:|---|
| `boundary_model_unavailable` | 174 | 58/58 | 0 | 174 | `pushq %rax`, `callq 0`, `popq %rcx` (3 per `main`) |
| `return_shape_outside_reference` | 118 | 58/58 | 60 (31 cases) | 58 | `retq` in `main` (58) and multi-`retq` / sret target atoms (60) |
| `outside_covered_families` | 36 | 17/58 | 36 | 0 | `jmp` (16), `idivq` (11), `divl` (9) |
| `flag_producer_outside_reference` | 15 | 14/58 | 15 | 0 | `je` (9), `jge` (4), `jne` (1), `jl` (1) |
| `store_lift_prohibited` | 8 | 2/58 | 8 | 0 | `movq %rdi/(%rsi/%rdx/%rcx), offset(%rax)` in `PY03-D01`, `PY03-D06` (`transfer`) |
| `stack_argument_outside_reference` | 2 | 2/58 | 2 | 0 | `movq 8(%rsp), %rdi` in `PY03-D01`, `PY03-D06` (`transfer`) |

Among the 58 `target_atom` functions:
- **17/58 (29.3%)** have 0 unchecked instructions (`checked_all`).
- **19/58 (32.8%)** have only `return_shape_outside_reference`.
- **22/58 (37.9%)** have at least one non-return unchecked instruction (`outside_covered_families`, `flag_producer_outside_reference`, `store_lift_prohibited`, or `stack_argument_outside_reference`).

## 3. Stage 4 Go/No-Go Assessment

Separating **observed counterexamples** from **missing evidence** (per `2026-12-06-machine-tv-store-lift-decision-inputs.md`):

- **Observed counterexamples / mismatches**: **0**. Stage 3 `advisory` double-check agrees with the production lifter on all 820 checked instructions across all 58 accepted bundles (including `frame`, `call_boundary`, `sib_address`, and `read_only_sib`), with 0 buggy false acceptances and 0 regressions in default `disabled` mode.
- **Missing evidence / remaining blockers**:
  1. **`required` pass rate is 0/58 (0.0%)**: Every bundle fails closed under `required` because the C `main` entry wrapper contributes 232/353 (65.7%) of all unchecked instructions (`boundary_model_unavailable` + `return_shape_outside_reference`). Even on `target_atom` alone, 41/58 cases have remaining unchecked forms (`return_shape_outside_reference`, `jmp`/`idivq`/`divl`, `flag_producer_outside_reference`, and 2 sret/stack-arg cases).
  2. **Store lift remains prohibited (`store_lift_prohibited`: 8 occurrences in `PY03-D01`/`PY03-D06`)**: No caller-memory store transition, write-effect frame check, outside-frame preservation proof, or writable runtime/FFI contract exists on a single pinned slice.
  3. **`PY02-D05` remains gated at admission (`source_outside_profile`)**: Gap B (`sum` quantifier admission) still rejects `PY02-D05` before Machine-TV is reached.
- **Stage 4 Verdict**: **NO-GO** for enabling caller-memory store lift, admitting `PY02-D05`, or switching `--independent-semantics required` to default. Keep `disabled` as default and `advisory` as opt-in diagnostic double-check; if `required`-by-default is desired before revisiting Stage 4, the highest-leverage next slices are (a) handling the C `main` entry wrapper boundary model, (b) multi-`retq` `return_shape_outside_reference` (lifting target-atom `checked_all` from 17/58 to 36/58), and (c) `jmp`/`idivq`/`divl` + missing conditional-jump flag producers.

## 4. Digest Pins

Every count and classification above is independently recomputable from the committed raw artifacts under `proofs/machine_tv_stage3_v075/`:

| Artifact | SHA-256 |
|---|---|
| `proofs/machine_tv_stage3_v075/machine_tv_bench.json` | `b477fbe4821bc6fcbc307ca2d408662ad925dd3fb2181f1092d27679a382538e` |
| `proofs/machine_tv_stage3_v075/stage3_independent_semantics.json` | `df8c7bd8f43b2cd6ba89d62d3eec6c977a5cb09fc289f82dde675663289cf8c5` |
