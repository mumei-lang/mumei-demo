# Machine-TV Division/Carry-Chain Measurement

- **Date**: 2026-12-10
- **Roadmap parent**: `mumei-lang/mumei#1713`; continuation after the Stage 4 prerequisite slice
- **Implementation**: `mumei-lang/mumei#1727`
- **Measured implementation commit**: `5ec4a6f0db12bbea1aca349f6bb5aa15a837bf10` (clean worktree). The later PR head `daed71fd` adds only documentation/test coverage; production sources are unchanged from the measured commit.
- **Verifier**: `mumei 0.7.4`, binary SHA-256 `adce0767edbeebddf8261440a0410ee017a9eeb5ad387d82f5e030e45497cce9`
- **Demo harness**: `mumei-demo` at `3cfa0ce9f66a85562a8a2dfc2590a2d9cfc7fe44` (`scripts/run_machine_tv_bench.py`, `--jobs 8 --timeout 300`, 0 LLM calls)
- **Toolchain**: `x86_64-pc-linux-gnu`, linked LLVM `17.0.6`, linked Z3 `4.14.1.0`, `cc 11.4.0`, `gnu-ld 2.38`
- **Wall-clock runtime**: `107.996`s (full 71-case benchmark) + `215.855`s (58 × 2 independent-semantics rechecks; this run shared the VM with final validation work, so wall time is not a performance regression gate)
- **Scope**: regression and hard-boundary evidence for the division/carry-chain implementation. This report does **not** make a Stage 4 final go/no-go decision, does not enable store lift, does not admit `PY02-D05`, and does not change the default `disabled` mode.

## 1. Default (`disabled`) Corpus Reproduction

The implementation preserves default-mode corpus behavior exactly in outcome counts:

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

`GO02-D01` still consumes only its normal source/LLVM recheck budget (`22.074`s, exit 3) rather than becoming an accepted or erroneously rejected case. The cause remains the previously isolated nonlinear dividend: `(n*pct+99)/100` makes the magic-multiplier encoding cubic (`M·n·pct`), so this is structural NIA solver hardness, not a division-boundary coverage gap.

## 2. Independent-Semantics Recheck Result

Every retained bundle from the 58 accepted fixed cases was rechecked in both modes with the measured implementation binary.

| Mode | Exit 0 | Exit 3 fail-closed | Mismatches | Checked instructions | Unchecked instructions |
|---|---:|---:|---:|---:|---:|
| `advisory` | **58/58** | 0/58 | **0** | 1163 | 10 |
| `required` | **56/58** | **2/58** | **0** | 1163 | 10 |

The two `required` failures remain exactly `PY03-D01, PY03-D06`. Instruction totals for `required` use the paired advisory evidence when fail-closed invocations print no success JSON.

### 2.1 Function-Role Breakdown (183 Functions)

| Function role | Total | `checked_all` | Checked instructions | Unchecked instructions |
|---|---:|---:|---:|---:|
| target/helper atoms | 67 | 65 (97.0%) | 815 | 10 |
| user entry atom | 58 | 58 (100.0%) | 116 | 0 |
| C main wrapper | 58 | 58 (100.0%) | 232 | 0 |
| **Total** | **183** | **181 (98.9%)** | **1163** | **10** |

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

These are the same deliberate hard-boundary forms as the prerequisite-slice measurement: one incoming stack-argument load and four caller-memory result stores in each `transfer` function. They were **not** reduced, hidden, renamed, or reclassified.

## 3. What Improved and What the Corpus Does Not Show

The accepted 58-case retained corpus has the same checked/unchecked instruction totals as the prerequisite-slice measurement. This means the corpus population does **not** contain a live regression test population for the newly admitted memory-divisor and carry-chain shapes; the numerical improvement of this slice is therefore not a further unchecked-count reduction in this corpus.

The new coverage is instead established in the implementation PR by:

- synthetic independent-double-checks for direct, displaced, indexed, scalar-preceding-array, signed, free-input-memory, and machine-path-guarded memory divisors;
- negative memory-divisor checks for negative/misaligned displacements, invalid scale, and frame-base operands;
- tamper checks for both quotient corruption and hidden input-memory use;
- carry-chain checks for `adc`/`sbb` in q/l widths, immediate masked-zero scalar and double shifts, repeated carry chains, and masked-shift/carry-consumer order variations;
- production CPU differential coverage for `adcl`/`sbbl` as well as the existing qword forms;
- the native-bundle integration fixture in which `uquot`'s register `divq` is now `checked_all` in advisory and accepted in required mode.

The benchmark evidence remains necessary because the production lifter itself now admits `adcl`/`sbbl`: it demonstrates that the default-mode corpus still has zero false acceptance and no outcome-count regression.

## 4. Boundary Assessment: Memory-Class Stores and Incoming Stack Arguments

No implementation was attempted for either remaining hard boundary.

1. **Memory-class result stores** need a separately pre-registered ownership and byte-content model. The current `sret` boundary checks result leaf count/width only; proving bytes written through caller-owned memory requires aliasing, initialization, overlap, and post-return observability rules. Lifting those stores without that design would weaken the independent-boundary claim.
2. **Incoming stack arguments** need an ABI frame-boundary model that distinguishes caller-owned argument bytes, callee spill slots, red-zone lifetime, and post-call cleanup. Treating `8(%rsp)` as an ordinary input-memory load would conflate those regions.

Recommended order after this slice:

1. Pre-register the incoming-stack-argument boundary model first, because it is read-only and smaller than store lifting.
2. Pre-register memory-class/sret byte-content semantics second, including overlap and post-return observability.
3. Revisit frame-memory divisors after the frame ownership model exists; the current memory-divisor implementation deliberately covers only the read-only input-memory subset.
4. Keep `GO02-D01` classified as structural nonlinear solver hardness unless the cross-side congruence/cut decomposition project is funded.

## 5. Digest Pins

Every count above is independently recomputable from the committed raw artifacts:

| Artifact | SHA-256 |
|---|---|
| `proofs/machine_tv_division_carry/machine_tv_bench.json` | `585f5c406c3fc8ac76df62fc43886a08eaa176826ac09694f039a64fcd72838d` |
| `proofs/machine_tv_division_carry/independent_semantics.json` | `0840b31c55a6fb1c0f93bd9c22918ccbcbe860d00e7907eed36e8794a5a9cc6b` |
