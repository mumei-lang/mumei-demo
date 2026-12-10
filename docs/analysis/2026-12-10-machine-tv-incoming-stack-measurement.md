# Machine-TV Incoming Stack-Argument Measurement

- **Date**: 2026-12-10
- **Roadmap parent**: `mumei-lang/mumei#1713`; continuation after the division/carry-chain slice
- **Implementation**: `mumei-lang/mumei#1728`
- **Pre-registration**: [`mumei/docs/analysis/2026-12-10-machine-tv-incoming-stack-argument-abi-boundary-preregistration.md`](https://github.com/mumei-lang/mumei/blob/8c4f3f9e25b0f090c83f154ae4341edee372e29a/docs/analysis/2026-12-10-machine-tv-incoming-stack-argument-abi-boundary-preregistration.md) at the implementation commit
- **Measured implementation commit**: `8c4f3f9e25b0f090c83f154ae4341edee372e29a` (clean worktree)
- **Verifier**: `mumei 0.7.4`, binary SHA-256 `42065c84ab23de407d2814aee1ec0499ef1e836c9f0e3ed45e72a74505143cd6`
- **Demo harness**: `mumei-demo` at `f4430d90093cd38d6a3db7f8f5f85b4cec71521f` (`scripts/run_machine_tv_bench.py`, `--jobs 8 --timeout 300`, 0 LLM calls)
- **Toolchain**: `x86_64-pc-linux-gnu`, linked LLVM `17.0.6`, linked Z3 `4.14.1.0`, `cc 11.4.0`, `gnu-ld 2.38`
- **Wall-clock runtime**: `196.799`s (full 71-case benchmark) + `356.356`s (58 × 2 independent-semantics rechecks; this run shared the VM with final validation work, so wall time is not a performance regression gate)
- **Scope**: regression and hard-boundary evidence for the read-only incoming stack-argument ABI frame boundary. This report does **not** enable store lift, does not admit `PY02-D05`, does not implement memory-class/sret byte-content semantics, does not implement frame-memory divisors, and does not change the default `disabled` mode.

## 1. Default (`disabled`) Corpus Reproduction

The implementation preserves default-mode corpus behavior exactly in outcome counts and in per-case outcome classes:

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

## 2. Independent-Semantics Recheck Result

Every retained bundle from the 58 accepted fixed cases was rechecked in both modes with the measured implementation binary.

| Mode | Exit 0 | Exit 3 fail-closed | Mismatches | Checked instructions | Unchecked instructions |
|---|---:|---:|---:|---:|---:|
| `advisory` | **58/58** | 0/58 | **0** | 1165 | 8 |
| `required` | **56/58** | **2/58** | **0** | 1165 | 8 |

The two `required` failures remain exactly `PY03-D01, PY03-D06`. Instruction totals for `required` use the paired advisory evidence when fail-closed invocations print no success JSON.

### 2.1 Change Against the Pre-registered Baseline

| Metric | [Division/carry baseline](2026-12-10-machine-tv-division-carry-measurement.md) | This measurement | Delta |
|---|---:|---:|---:|
| checked instructions | 1163 | **1165** | +2 |
| unchecked instructions | 10 | **8** | -2 |
| `stack_argument_outside_reference` occurrences | 2 | **0** | -2 |
| `store_lift_prohibited` occurrences | 8 | **8** | 0 |
| advisory pass / mismatch | 58/58 / 0 | **58/58 / 0** | unchanged |
| required pass | 56/58 | **56/58** | unchanged |
| functions `checked_all` | 181/183 | **181/183** | unchanged |

This exactly matches the pre-registered expected outcome: the two incoming-argument loads became checked, while memory-class result stores were not reduced, hidden, renamed, or reclassified.

### 2.2 Function-Role Breakdown (183 Functions)

| Function role | Total | `checked_all` | Checked instructions | Unchecked instructions |
|---|---:|---:|---:|---:|
| target/helper atoms | 67 | 65 (97.0%) | 817 | 8 |
| user entry atom | 58 | 58 (100.0%) | 116 | 0 |
| C main wrapper | 58 | 58 (100.0%) | 232 | 0 |
| **Total** | **183** | **181 (98.9%)** | **1165** | **8** |

### 2.3 Checked Instruction Families (1165 Total)

| Family | Count |
|---|---:|
| `flags` | 269 |
| `return` | 240 |
| `width_conversion` | 217 |
| `integer_alu` | 210 |
| `frame` | 130 |
| `call_boundary` | 63 |
| `control_flow` | 16 |
| `shift` | 16 |
| `sib_address` | 3 |
| `read_only_sib` | 1 |

The `frame` count increased by exactly the two admitted incoming stack-argument qword loads.

### 2.4 Remaining Unchecked Forms (8 Occurrences)

| Reason | Occurrences | Cases affected | Case ids |
|---|---:|---:|---|
| `store_lift_prohibited` | 8 | 2 | `PY03-D01, PY03-D06` |

The remaining forms are four caller-memory result stores in each `transfer` function. `stack_argument_outside_reference` no longer occurs anywhere in the accepted retained corpus. Required mode still fails closed for those two functions because caller-memory stores remain outside the independent boundary.

## 3. Generality and Residual Boundary Assessment

The implementation is not a fixture-specific `PY03` workaround. The independent checker recomputes the SysV object-profile spill layout from the source signature in declaration order, including hidden `sret` INTEGER-register shifting, INTEGER/SSE register budgets, and read-only array-parameter register consumption. It substitutes independently created symbolic seeds only after the production layout agrees with that independent recomputation; disagreement fails closed as `stack_layout_outside_reference`.

The admitted instruction family is deliberately narrow: qword `movq N(%rsp), %r64` for a positive, aligned, in-range INTEGER spilled leaf. The following remain outside this slice and are not represented as solved:

- memory-source ALU forms and vector forwarding over incoming slots;
- writes/write-back to the incoming return-address/argument area;
- SSE memory forms and INTEGER loads of SSE-class spilled leaves;
- caller-memory/memory-class result byte-content semantics;
- frame-memory divisors;
- full SysV ABI validation beyond the bounded Machine-TV object profile.

Because the admitted incoming reads are read-only, this slice does not introduce a write-ownership, aliasing, mutation, or post-return byte-observability claim. Those remain necessary design inputs for any future memory-class/sret store-lift proposal.

## 4. Recommended Residual Order

1. Pre-register memory-class/sret byte-content semantics, including ownership, initialization, aliasing, overlap, and post-return observability.
2. After that design exists, evaluate memory-source ALU/vector forwarding over incoming slots as a separate instruction-family expansion.
3. Revisit frame-memory divisors only after the frame ownership model exists.
4. Keep `GO02-D01` classified as structural nonlinear solver hardness unless the cross-side congruence/cut decomposition project is funded.

## 5. Digest Pins

Every count above is independently recomputable from the committed raw artifacts:

| Artifact | SHA-256 |
|---|---|
| `proofs/machine_tv_incoming_stack/machine_tv_bench.json` | `e7f3b9d1d5d621537f5174d75829588ce36f01807cc42d68f7e0e1d72d555b51` |
| `proofs/machine_tv_incoming_stack/independent_semantics.json` | `f9ca6fbd33dae60a429a09ea0fe074df728695898dd85f4feadc411dd3f06d1e` |

The independent-semantics artifact itself carries the benchmark artifact digest `e7f3b9d1d5d621537f5174d75829588ce36f01807cc42d68f7e0e1d72d555b51` and measured binary digest `42065c84ab23de407d2814aee1ec0499ef1e836c9f0e3ed45e72a74505143cd6`; both bindings were recomputed from the committed bytes before drafting this report.
