# Iteration-2 executor identity — operational facts and limits

Status: operational documentation. Nothing here is correctness, adequacy, approval,
detection, or semantic-equivalence evidence. This document aggregates the executor
identity fragments currently scattered across `EXECUTION_CHAIN_LANE_RUNBOOK.md` and
`docs/analysis/2026-12-05-iteration2-measurement-executor.md` into one operational
reference, and states precisely what the pinned-binary binding does and does not buy.

## What the executor identity pin is

A frozen iteration-2 evaluation plan pins the measurement executor as
`measurement_executor` with the shape:

- `mode`: `pinned_binary`
- `source_commit`: the exact mumei source commit the binary was built from
- `binary_sha256`: sha256 of the raw binary file bytes
- `version`: the binary's self-reported version string

Before any binary invocation, the measurement executor measures the raw bytes of the
binary it is about to run and compares the digest against the plan pin. Mismatch means
measurement incomplete: the binary never executes, no outcomes are produced, and no
record is issued. Binary digest verification precedes execution — it does not precede
the measurement-phase reads of plan/manifest/iteration-1 inputs (see the measurement
executor analysis document for the exact ordering contract).

## Operational fact: the binary is an in-session build

The pinned binary is built inside the executing session from the exact pinned source
commit. It is **not** a released artifact and **not** a reproducible build:

- Compiled Rust binaries embed build-environment paths. The iteration-2 pinned binary
  observably contains strings like `/home/ubuntu/.cargo/registry/src/...` — the digest
  therefore depends on the building machine's filesystem layout, toolchain version,
  and cache state, not only on the source commit.
- Two builders compiling the same `source_commit` on different machines (or the same
  machine after environment drift) will in general produce **different** `binary_sha256`
  values. The digest is not cross-machine reproducible. Rebuilds on the *same* machine
  with an unchanged toolchain and filesystem layout may reproduce the digest (cargo
  output is largely deterministic under an unchanged build environment), but that is an
  accident of environment stability, never a property operations may rely on.

### Consequence for operations

- The `binary_sha256` pin is a **per-execution binding**, not a reusable reference.
  It binds one measurement execution to the exact binary bytes that execution used —
  nothing more. A future re-measurement cannot in general reproduce the same digest
  from source and must never be expected to.
- The durable identity across executions is the `source_commit` (plus, weakly, the
  self-reported `version`). Cross-execution comparisons must key on the source commit,
  never on the binary digest.
- Freezing a plan therefore commits the measurement to one specific session-built
  binary. The freeze/handoff chain must carry the binary itself (or the carrying
  bundle must otherwise make those bytes available) — the digest alone cannot
  reconstruct them.

## What a consumer can and cannot verify

Can verify, machine-checkable from bundle bytes:

- The binary digest recorded in the measurement manifest matches the plan pin exactly
  (executor identity transcription is exact, enforced by validators).
- Digest verification was ordered before any binary execution (structural property of
  the executor, attested by the access log shape — all entries measurement-phase).
- The `source_commit` and `version` strings transcribed into the manifest are exactly
  the pinned ones.
- Where the bundle carries binary-adjacent artifacts, digests recompute over bundle
  bytes.

Cannot verify:

- That the binary was actually built from `source_commit`. The commit is
  producer-declared; the digest does not encode provenance of build inputs.
- That the binary is correct, uncorrupted at build time, or free of toolchain
  compromise. The digest pins identity, not integrity of construction.
- That the same digest would emerge from any rebuild — it would not (see above).
- That the verifier's verdicts are correct for the input programs. Executor identity
  binds *which binary* ran, never whether its answers are right.

## Operational rules derived from the above

1. Never compare two measurements by binary digest across machines or drifting
   environments; compare by `source_commit`. Within one unchanged build environment a
   digest match is meaningful but proves nothing about source provenance.
2. Never treat a digest match as evidence the binary was built from the pinned commit —
   treat build provenance as producer-declared trust, recorded as such.
3. If cross-machine reproducible executor identity is ever required, that is a separate
   work item (reproducible-build toolchain or a released, checksummed binary artifact
   lane). It does not exist today and no current evidence should be read as if it does.
4. Session-built binaries must be retained alongside the measurement evidence they
   produced for as long as re-inspection of that exact execution is desired; the digest
   is useless once the bytes are gone.
