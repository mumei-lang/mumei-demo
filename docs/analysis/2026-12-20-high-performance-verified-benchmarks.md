# High-performance verified implementation benchmarks: bounded i64 kernels

This is an initial series for [mumei#2014, Horizon 3](https://github.com/mumei-lang/mumei/issues/2014).
It compares constant-work Mumei implementations with direct, unverified C loops.
It measures **algorithm substitutions**, not the cost of verification, a
Mumei-versus-C compiler comparison, or a speed advantage over optimized C.

## Digest Pins

| Raw result artifact (repository-relative path) | SHA-256 |
| --- | --- |
| `proofs/high-performance-verified-benchmarks/fixture.json` | `7b0a690d90bd2e8faa3874c71c31d0250beb3b0727f5dfb30ea17df7ba3ee092` |
| `proofs/high-performance-verified-benchmarks/live.json` | `120d6e9001ef7ba6ec6e03f42ec17a714b5b4b1c53e410deddfd35d96070a47e` |

## Workloads

| Kernel | Mathematical quantity | Executable reference (baseline) | Optimized Mumei contract and implementation |
| --- | --- | --- | --- |
| `sum_odds` | Sum of the first `n` positive odd integers | Accumulate `2*i+1` for `0 <= i < n` | Return `n*n` in `[0, 16777216]`, for `0 <= n <= 4096` |
| `interval_count` | Cardinality of `[0,n) ∩ [start,end)` over integers | Count indices in `[0,n)` that also belong to `[start,end)` | Return `max(0,min(n,end)-start)` (piecewise contract), for `0 <= n <= 4096` and `0 <= start <= end <= 4096` |

Each kernel has three scales and six fixed input triples per scale; the raw
rows list them in invocation order, including zero, boundary and empty-interval
cases. A native batch calls one arm on the six cases in fixed order, repeating
that sweep 1024 times. The driver executes one warmup batch per arm, then seven
recorded paired batches, alternating which arm goes first. It checks each
batch's accumulated result against the separately observed per-case results.
`CLOCK_MONOTONIC` elapsed nanoseconds include native calls, case iteration and
accumulation; they exclude compilation, verification, process launch,
input parsing, output printing and checksum comparison.

## Recorded results

Fixture: all six rows agree with the Python ideal and loop models. There are
no fixture timings. In the recorded Linux x86-64 run (Intel Xeon virtual CPU,
Mumei 0.7.5, Z3 4.14.1, LLVM 17.0.6 and GCC 11.4.0), both arms agree with
the ideal on the whole corpus. See `live.json` for the raw per-batch samples,
kernel release, version strings and binary digests.

| Kernel | Scale | Optimized median batch (ns) | Baseline median batch (ns) | Baseline / optimized |
| --- | ---: | ---: | ---: | ---: |
| sum_odds | 16 | 9770 | 25385 | 2.60x |
| sum_odds | 256 | 9778 | 242505 | 24.80x |
| sum_odds | 4096 | 9787 | 2963099 | 302.76x |
| interval_count | 16 | 15807 | 45450 | 2.88x |
| interval_count | 256 | 14162 | 551386 | 38.93x |
| interval_count | 4096 | 14922 | 7160478 | 479.86x |

The ratios divide the baseline median by the optimized median for the same
row. They describe only this run and intentionally naive baselines.

## Honesty boundary

- **Fixture checked:** exact workload, both arms' outputs checked against
  executable Python ideals, and byte-for-byte reproducibility. Fixture mode
  uses Python models of the two arms; it does not load or verify either
  implementation and is not performance evidence.
- **Live checked:** fresh Mumei/Z3 source verification with
  `--check-i64-overflow` for the two named atoms on their stated domains.
  The runner requires two `unsat` verified atom results with satisfiable
  preconditions and the expected contract-clause counts. Both native arms
  are exercised for the listed cases and the recorded outputs are compared
  with the independent Python ideals. The per-batch checksum is a consistency
  check, not a per-call trace.
- **Consumer checked:** raw bytes against a separately trusted pin, source
  bytes against recorded digests, closed schema, deterministic workload and
  outputs for both arms, and the arithmetic of the reported medians/ratios.
  The checker treats live samples and tool metadata as observations and does
  not attest their provenance or rerun source verification.
- **Assumed:** the Mumei verifier and solver, LLVM, C compiler, ABI, linker,
  loader, OS and clock behave as intended. The positive source result applies
  to the contracts spelled out in `kernels.mm`, not to a formal proof of
  the cross-language mathematical correspondence.
- **Unchecked:** source-to-machine correspondence, baseline contracts,
  behavior outside the preconditions and finite native cases, and cost or
  progress guarantees. No CPU pinning, clock/frequency control or statistical
  claim about other samples, machines, workloads or implementations.

## Consumer reproduction

Run from the repository root with Python 3.11+. Supply the digest from
the trusted report (or a separately authenticated copy), not a digest
recomputed from the artifact under test.

```sh
runner=scripts/run_verified_kernel_benchmarks.py
evidence=proofs/high-performance-verified-benchmarks
python3 "$runner" --check "$evidence/fixture.json" --sha256 7b0a690d90bd2e8faa3874c71c31d0250beb3b0727f5dfb30ea17df7ba3ee092
python3 "$runner" --check "$evidence/live.json" --sha256 120d6e9001ef7ba6ec6e03f42ec17a714b5b4b1c53e410deddfd35d96070a47e
scratch=$(mktemp -d)
python3 "$runner" --fixture --output "$scratch/fixture.json"
cmp "$evidence/fixture.json" "$scratch/fixture.json"
python3 -m pytest -q tests/test_verified_kernel_benchmarks.py
```

The negative controls independently reject a changed byte under the original
pin, a freshly pinned artifact without the baseline arm, incorrect or
non-canonical workload data, and malformed JSON/schema. A fresh timing run
requires a compatible built Mumei binary, LLVM 17 `llc` and a POSIX C
compiler/linker (tested on Linux):

```sh
python3 "$runner" --live --mumei-bin ../mumei/target/debug/mumei \
  --output "$scratch/live.json"
```

The live command performs source verification again, builds a new executable
in a fresh workspace and measures both arms. Outputs and workloads should
agree across runs; timing samples, versions, binary hashes and raw live
artifact SHA-256 need not repeat.
