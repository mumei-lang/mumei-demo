# v0.7.2 release artifact machine-TV verification: the chain does not reproduce (musl target-triple defect)

Measured 2026-12-01 against the published v0.7.2 release artifacts (`gh release download v0.7.2 -R mumei-lang/mumei`).

## Headline finding

**The v0.7.2 release artifacts cannot reproduce the machine-TV bench chain.** A full `run_machine_tv_bench.py` run (71 cases) with the musl artifact shows **58 pin diffs** — every fixed case that reads `accepted` with a source-built gnu binary collapses to `source_outside_profile`. z3 source verification is unaffected (all buggy/fixed z3 outcomes match the pins exactly).

## Root cause (mechanism-level, evidence-backed)

1. The musl artifact emits native-bundle objects with target triple **`x86_64-alpine-linux-musl`** (measured in `bundle/native-bundle.json` `object_build.target_triple`), while source-built gnu binaries emit **`x86_64-pc-linux-gnu`**. The data layout strings are identical — the triple is not.
2. The machine-TV bounded profile (`mumei.native-pure-i64-module-linux-x86_64/v10`) validation rejects the musl object snapshots as outside profile: `accept_object` exits 1 with "native LLVM snapshot outside bounded module profile". Emitted LLVM IR is byte-identical between the artifact and the source-built binary for the same input (verified by diff on GO01-D02 and a probe atom) — the divergence enters at object codegen, which is target-triple-dependent.
3. This is not missing content: v0.7.2 contains the requires-aware (policy 57), rlimit-deterministic (policy 62), and Int re-encoding (#1591) code paths — confirmed by source grep of the tag and by strings in the artifact binary. TS02-D05 fixed measures `accepted` with the local gnu source build and `source_outside_profile` with the artifact on the same machine, same z3 4.14.1 (local build links `/opt/z3-4.14.1`, artifact static-links the same version per the release notes).

## Secondary finding: gnu artifact portability gap

The `x86_64-unknown-linux-gnu` artifact requires **glibc 2.36+** (built on Ubuntu 24.04) and does not start on Ubuntu 22.04 (glibc 2.35) — a silent portability gap for LTS users, who must fall back to the musl artifact, which then hits the machine-TV defect above. Inside an ubuntu:24.04 container the gnu artifact verifies z3 obligations fine but `native-bundle build` fails with "native link or toolchain observation failed" even with build-essential present — not yet root-caused (container toolchain observation is stricter than a host; possibly environment noise, needs follow-up).

## What this means for consumers

- **End-to-end chain evidence through machine-TV is currently broken for artifact consumers.** The execution-chain evidence links that do work with the artifact: z3 verification, execution-log generation, hash-chain verification, head pinning. The broken link is exactly the machine-TV/native acceptance link.
- The bench chain remains reproducible from **source builds** (3/3 consecutive full runs zero-diff against develop post-#1597, per the rlimit verification record).
- Release consumers pinning v0.7.2 artifacts (the pilot upgrade path) would silently lose all machine-TV acceptance evidence — the failure is honest (`outside_profile`, not false acceptance), so this is a coverage regression, not a soundness hole.

## Recommended upstream fixes

1. Release builds should either pin the object emission triple to the gnu profile target or the bounded profile should admit the musl triple variant explicitly (with measurement of what codegen differences that admits).
2. The glibc floor of the gnu artifact should be documented or lowered (manylinux-style build), since the musl fallback is currently not a machine-TV-equivalent substitute.
3. A release-gate check: run the machine-TV bench (even a 3-case smoke subset) against the packaged artifacts before publishing.

No pin updates are warranted in mumei-demo: the pins correctly describe source-build behavior, and bending them to the artifact would hide the defect.
