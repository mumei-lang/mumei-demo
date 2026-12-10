# Machine-TV Stage 4 Prerequisite-Slice Measurement

- **Date**: 2026-12-10
- **Roadmap parent**: `mumei-lang/mumei#1713`; prerequisite slice requested after the Stage 3 measurement
- **Implementation**: `mumei-lang/mumei#1726`, commit `48c7fe192b6770f5931a41b74ad4774c2eacadc6` (clean worktree)
- **Verifier**: `mumei 0.7.4`, binary SHA-256 `60ae78cd58745a0662001dcb28eaffd3fb57b72cbc70fbc0c5c7ebc2d61f0f3e`
- **Demo harness**: `mumei-demo` at `099182ba8cdff1ce814c48dc2e849b99b0e40125` (`scripts/run_machine_tv_bench.py`, `--jobs 8 --timeout 300`, 0 LLM calls)
- **Toolchain**: `x86_64-pc-linux-gnu`, linked LLVM `17.0.6`, linked Z3 `4.14.1.0`, `cc 11.4.0`, `gnu-ld 2.38`
- **Wall-clock runtime**: `106.911`s (full 71-case benchmark) + `149.593`s (58 × 2 independent-semantics rechecks)
- **Scope**: prerequisite-slice evidence only. This report does **not** make the Stage 4 final go/no-go decision, does not enable store lift, does not admit `PY02-D05`, and does not change the default `disabled` mode.

## 1. Default (`disabled`) Corpus Reproduction

The implementation branch preserves the default-mode corpus behavior:

| Metric | Fixed | Buggy |
|---|---:|---:|
| Z3 source `proven` / `refuted` | 71/71 proven | 71/71 refuted |
| Vacuity control `ok` | 71/71 | — |
| Native `accepted` | **58/71** | **0/71** |
| Native `source_refuted` | 0 | 69 |
| Native `source_recheck_refuted` | 10 | 0 |
| Native `source_outside_profile` | 2 | 2 |
| Native `inconclusive` | 1 | 0 |
| False acceptance / translation mismatch | 0 / 0 | 0 / 0 |

The fixed-side non-accepted cases are unchanged in kind: `source_outside_profile` for `PY01-D08, PY02-D05`, source-boundary refutation for `PY03-D02, PY04-D10, RS01-D12, RS03-D01, SOL02-D08, SOL03-D02, TS01-D04, TS01-D12, TS03-D05, TS03-D09`, and `source/LLVM recheck inconclusive` for `GO02-D01`. In particular, **`PY02-D05` remains non-accepted as `source_outside_profile` on both fixed and buggy variants**.

## 2. Independent-Semantics Result After the Prerequisite Slice

Every retained bundle from the 58 accepted fixed cases was rechecked in both modes with the final implementation binary.

| Mode | Exit 0 | Exit 3 fail-closed | Mismatches | Checked instructions | Unchecked instructions |
|---|---:|---:|---:|---:|---:|
| `advisory` | **58/58** | 0/58 | **0** | 1163 | 10 |
| `required` | **56/58** | **2/58** | **0** | 1163 | 10 |

The two `required` failures are exactly `PY03-D01, PY03-D06`. Both fail closed only on the retained hard boundary below. Instruction totals for `required` are taken from the paired advisory evidence because fail-closed invocations print no JSON success document.

### 2.1 Function-Role Breakdown (183 Functions)

| Function role | Total | `checked_all` | Checked instructions | Unchecked instructions |
|---|---:|---:|---:|---:|
| target/helper atoms | 67 | 65 (97.0%) | 815 | 10 |
| user entry atom | 58 | 58 (100.0%) | 116 | 0 |
| C main wrapper | 58 | 58 (100.0%) | 232 | 0 |
| **Total** | **183** | **181 (98.9%)** | **1163** | **10** |

The Stage 3 C-wrapper gap is closed: all 58 C `main` wrappers are `checked_all`, contributing 232 checked instructions and 0 unchecked instructions.

### 2.2 Checked Instruction Families (1163 Total)

| Family | Count |
|---|---:|
| `flags` | 269 |
| `return` | 240 |
| `width_conversion` | 217 |
| `integer_alu` | 210 |
| `frame` | 128 |
| `call_boundary` | 63 |
| `control_flow` | 16 |
| `shift` | 16 |
| `sib_address` | 3 |
| `read_only_sib` | 1 |

### 2.3 Remaining Unchecked Forms (10 Occurrences)

| Reason | Occurrences | Cases affected | Case ids |
|---|---:|---:|---|
| `stack_argument_outside_reference` | 2 | 2 | `PY03-D01, PY03-D06` |
| `store_lift_prohibited` | 8 | 2 | `PY03-D01, PY03-D06` |

All ten occurrences are in the `transfer` functions of `PY03-D01` and `PY03-D06`: one incoming stack-argument load (`movq 8(%rsp), %rdi`) and four caller-memory result stores per case. They are deliberate hard-boundary unchecked forms, not solver-unknown results.

## 3. Stage 3 Blocker Elimination

| Stage 3 unchecked reason | Stage 3 occurrences | This measurement | Interpretation |
|---|---:|---:|---|
| `boundary_model_unavailable` | 174 | **0** | C `main` entry wrapper model implemented |
| `return_shape_outside_reference` | 118 | **0** | scalar/`i128`/register-aggregate/multi-`retq` and limited `sret` shape classification implemented |
| `outside_covered_families` (`jmp`/`idivq`/`divl`) | 36 | **0** | direct unconditional jump and register division boundary implemented |
| `flag_producer_outside_reference` | 15 | **0** | straight-line producer-prefix reconstruction implemented for covered conditional-jump producers |
| `store_lift_prohibited` | 8 | **8** | intentionally unchanged hard boundary |
| `stack_argument_outside_reference` | 2 | **2** | unchanged hard boundary in the same memory-class cases |
| **Total** | **353** | **10** | **97.2% unchecked reduction** |

The `required` pass rate moved from **0/58** in Stage 3 to **56/58** here, while advisory mismatches remain **0**. This is prerequisite-slice progress only; it is not a Stage 4 approval.

## 4. Remaining Blockers and Currently Unreachable Conditions

1. **Store lift / memory-class result contents**: still prohibited. The `sret` return-shape check covers leaf count and width only; it does not lift or prove the bytes written through the result pointer. Consequently the full memory-content semantics of the four `transfer` result stores remains unreachable under the current boundary.
2. **Incoming stack arguments**: `movq 8(%rsp), %rdi` in `PY03-D01`/`PY03-D06` remains outside the reference. These are the only `required` failures.
3. **`PY02-D05` admission**: still rejected before Machine-TV as `source_outside_profile`; no admission change was made.
4. **Division coverage limits**: `divq`, memory divisors, and widths other than the implemented register `idivq`/`divl` forms remain outside coverage. Wide architectural fallbacks are retained when the narrow zero/sign-extension refinement cannot be proved.
5. **Producer-chain limits**: carry-consuming `adc`/`sbb` producers, masked-zero shift counts, unsupported producers, and producer chains crossing control-flow joins remain unchecked rather than approximated.
6. **Control-flow limits**: indirect jumps, out-of-window targets, self-loops, and targets inside the reconstructed producer prefix remain outside the direct-jump reference. Backward targets outside the reconstructed prefix are covered as transfer targets.
7. **Performance**: solver time remains concentrated in division-heavy cases; the slowest paired rechecks in this run were `TS02-D05` advisory `59.465`s and `TS02-D05` required `50.15`s. This is not a correctness blocker but matters for larger required-mode cohorts.

## 5. Digest Pins

Every count above is independently recomputable from the committed raw artifacts:

| Artifact | SHA-256 |
|---|---|
| `proofs/machine_tv_stage4_prereq_slice/machine_tv_bench.json` | `368991b6a6cf4833cfa27b252d1e6fbed8556f58cff396868226d22d1667b739` |
| `proofs/machine_tv_stage4_prereq_slice/stage4_independent_semantics.json` | `8468c625139b99ebe7baaa74c4749507cf74424eacc51e91d9c730999094c37c` |
