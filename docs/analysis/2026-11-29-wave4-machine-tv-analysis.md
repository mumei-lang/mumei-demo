# Wave 4 (machine-TV reliability and coverage) analysis

Date: 2026-11-29
Scope: read-only analysis for issue#1514 Wave 4 — "independent ISA semantics
pilot, reproducibility stabilization, fixed acceptance 75%+, outside profile
5% or less". Input measurements:
`docs/analysis/2026-11-29-wave01-quantitative-remeasurement.md` (fixed
acceptance 53/71 = 74.6%, outside profile 4/142 = 2.8%, zero run-to-run
verdict variance). Per-case data: two full `run_machine_tv_bench.py` runs at
Core `9a1ab6b4`.

## 1. The remaining gap to 75% acceptance

Outside profile at 2.8% already meets the 5% criterion. Acceptance at 74.6%
is one case short of 75% (54/71 = 76.1% — the target needs **+1** accepted
fixed variant). The 18 non-accepted fixed outcomes decompose into three
fundamentally different classes:

| class | count | cases | nature |
| --- | ---: | --- | --- |
| `machine_boundary_refutation` (source-recheck refuted) | 11 | PY02-D05, PY03-D02, PY04-D10, RS01-D12, RS03-D01, SOL02-D08, SOL03-D02, TS01-D04, TS01-D12, TS03-D05, TS03-D09 | correct fail-closed detections — the contract genuinely fails under wrapping-i64 machine semantics for requires-admitted inputs. **Not a coverage gap and not fixable in the tool** |
| `machine_outside_profile` | 4 | GO01-D04, PY01-D08, PY02-D04 (`unsupported_signature` — array parameters); GO02-D01 (`conditional_call`) | genuine coverage gaps |
| `inconclusive` | 3 | PY02-D08, RS03-D03 (machine-TV solver-hard nonlinear arithmetic); TS02-D05 (source/LLVM nested division chain) | solver-capacity limits, partially coverage-actionable |

Two consequences:

1. **The absolute 75% target is arithmetically close but structurally
   expensive.** 71 − 11 machine-boundary refutations leaves a
   coverage-reachable ceiling of 60/71 = 84.5%. Reaching 54/71 requires
   converting exactly one of the 7 unsupported/inconclusive outcomes;
   reaching beyond ~76% requires several. The coverage-reachable ratio is
   already 53/60 = 88.3% — we recommend recording Wave 4's acceptance
   criterion against the coverage-reachable denominator in the issue, since
   the 11 refutations are correct semantics, not tooling gaps.
2. **Cost ranking of the seven actionable cases** (root causes already
   documented in `docs/BENCHMARKS.md`):

   - **Array-parameter signature modeling** (GO01-D04, PY01-D08, PY02-D04 —
     3 cases, the largest single group): blocked on memory-shaped input
     domains in the machine-TV signature plus caller-memory modeling.
     Documented as deliberately not implemented at current cost/risk:
     aliasing or region-separation mistakes produce false acceptance *at the
     verification core layer* — the worst failure class in the system.
     Estimated cost: multi-week, high risk. Not the first slice.
   - **TS02-D05** (source/LLVM inconclusive): two-stage blocker — the
     `result <= clicks` postcondition over the nested division chain, then
     the `/86400` magic-division sequence in machine-TV. The first stage is
     a solver-budget/pattern problem in the source lane, cheaper than memory
     modeling but still solver-hardness research. Medium-high cost.
   - **GO02-D01** (`conditional_call`): the call shape is the surface
     diagnostic; behind it sits nonlinear `n*pct` plus `/100` magic-division
     arithmetic. Even admitting the shape leaves the solver-hard core. High
     cost.
   - **PY02-D08 / RS03-D03** (machine-TV inconclusive): nonlinear modular
     guard reasoning. Solver research, high cost.

   **Cheapest path to +1**: none of the seven is cheap. The least-risk
   candidate is TS02-D05's first stage (source/LLVM division-chain
   postcondition), because it fails before machine-TV and is a
   solver-pattern problem in one lane rather than new memory semantics.
   Honest assessment: Wave 4's 75% absolute target should not be chased by
   accepting risk in the validator core; the denominator correction above
   is the sound path, and the array-parameter group is the only cluster
   large enough to matter long-term.

## 2. Independent ISA semantics pilot — current state and design

Inventory of the current ISA-semantics dependency: the machine-TV lifter
(`mumei-emit-llvm/src/machine_tv.rs`, ~15.4k lines) is a hand-written x86-64
lifter covering ~45 distinct instruction mnemonics, disassembling with
LLVM's x86 target and modeling register/flag transitions directly in Rust.
There is **no independent ISA semantics** behind it today — correctness
evidence comes from two lanes:

- **CPU differential testing** (`machine_tv_cpu_differential.rs`, ~1k
  lines): samples concrete states and compares lifter output with the host
  CPU — strong bug-detection, not a proof, x86-64-host-only;
- **Independent semantics pilot** (already exists as a seed):
  `docs/MACHINE_TV_INDEPENDENT_SEMANTICS.md` documents one proved slice —
  `addq %rsi, %rdi` register form, with destination value plus CF/OF flags
  proved by Z3 against a **reference transition written separately from the
  lifter**. AF/PF/other flags, memory, control flow and all other forms are
  explicitly excluded.

Interpretation of "independent ISA semantics" for the pilot: reusing a full
external formal x86-64 semantics (e.g. a complete machine-model library) is
impractical at pilot scope — the integration cost exceeds the validation
value for a 45-mnemonic subset, and semantic-mismatch translation between
an external model and the lifter's bounded profile would itself be
unverified. The established in-repo direction — per-form independent
reference transitions, written separately from the lifter implementation
and Z3-proved equivalent — is the sound minimal reading of "independent":
independence of authorship, not necessarily of origin.

**Minimal pilot extension design** (the actual Wave 4 slice): extend the
independent-reference proof coverage over the integer ALU core that
dominates the lifter's real workload — the register/register and
register/immediate forms of `add`/`sub`/`and`/`or`/`xor`/`cmp`/`test` at
64-bit width, plus `inc`/`dec` with exact SF/ZF/OF modeling (the forms the
GO02-D01 division idiom depends on). That is roughly 10–15 instruction
forms covering the large majority of instructions in benchmark objects.
Each form is an independent proof slice with explicit exclusions, never a
claim of whole-ISA correctness — matching the existing pilot's discipline.

## 3. Reproducibility stabilization — what exists, what is missing

- Same-machine reproducibility is now measured: zero per-case verdict
  differences across two full runs (2026-11-29 remeasurement).
- Cross-machine CI coverage **partially exists**:
  `.github/workflows/integration.yml` already runs
  `scripts/check_machine_tv_stability.py` on GitHub-hosted runners with a
  fixed case matrix and positive controls (`SOL01-D01` fixed accepted /
  buggy source-refuted), plus false-acceptance scanning. So cross-machine
  drift would already surface — but only for the matrix cases and only as
  positive-control presence, not as full-verdict pinning.
- Gap worth closing (cheap): extend the stability harness to pin exact
  per-case outcome tuples (not just positive controls) for a fixed
  10–15-case subset, so a cross-machine verdict flip fails explicitly rather
  than being inferred. runner CPU diversity is whatever GitHub provides;
  a self-hosted second-architecture lane is out of scope for Wave 4 cost.
- Residual nondeterminism source to watch: solver timing-dependent
  incompleteness under CPU contention (the v0.7.1-era flakiness was
  load-correlated). The two clean runs here were on an idle VM; a
  loaded-machine run would be the honest stress test — cheap to add as a
  repeated CI lane if instability reappears.

## 4. Cost estimates and recommended first slice

| slice | est. cost | risk | payoff |
| --- | --- | --- | --- |
| Pin exact outcome tuples in `check_machine_tv_stability.py` matrix | small (days) | none | converts silent cross-machine drift into explicit CI failure |
| Independent-semantics pilot extension (integer ALU core, 10–15 forms) | medium (1–2 weeks) | low — additive proofs, no lifter change | first real independent-ISA evidence over the dominant instruction subset; precise spec of what is *not* proved |
| TS02-D05 source/LLVM division-chain investigation | medium | medium — solver-pattern work | +1 fixed acceptance candidate, crosses 75% absolute if it converts |
| Array-parameter memory modeling (3 cases) | large (multi-week) | **high — false acceptance at validator core** | +3 fixed acceptance, but should not be entered without the independent-semantics pilot matured first |
| GO02-D01 / PY02-D08 / RS03-D03 nonlinear solver hardness | research-grade | high | uncertain |

**Recommended first slice**: the stability-harness exact-tuple pinning
(cheap, closes the only unmeasured reproducibility gap) plus the
independent-semantics pilot extension over the integer ALU core. Together
they satisfy "reproducibility stabilization" with evidence and advance
"independent ISA semantics pilot" from one instruction form to a meaningful
subset — without touching validator-core semantics. The 75% acceptance
criterion should be re-scoped to the coverage-reachable denominator
(already 88.3%) in the issue rather than chased through high-risk memory
modeling.
