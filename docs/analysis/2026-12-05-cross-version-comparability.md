# Cross-verifier-version comparability for iteration-2 measurement evidence

Date: 2026-12-05. Analysis only — no implementation. Scope: how measurement
outcomes can become comparable across verifier binaries, machines, and time,
given that the current executor pin is an in-session build digest.

## The problem

The real iteration-2 measurement (2026-12-05) pinned the executor as
`mode: pinned_binary` with the sha256 of a binary built inside the measurement
session from source commit `edc25008…`. This binds evidence to exact bytes —
strong integrity, but:

1. **debug binaries embed build paths**, so the same source commit produces
   different digests on different machines or even different session checkout
   locations. Cross-machine reproducibility of the DIGEST is structurally
   infeasible; only the source commit is portable.
2. **outcomes are verifier-version-dependent evidence.** A row classified
   `correct_behavior_retained` under v0.7.3 says nothing mechanical about any
   other verifier version — solver upgrades, semantics fixes, or witness
   surface changes can flip outcomes without any specimen changing.
3. there is currently no artifact that records WHICH semantic behaviors of the
   verifier the measurement depended on, so drift is undetectable except by
   full re-measurement.

## Design options

### Option 1: source-commit pinning as the comparability anchor (status quo plus)

Keep per-session binary digests for integrity, but treat the *source commit*
as the comparability key. Comparability claim: same commit, re-built, re-run.

- **Pros**: zero machinery change; honest about what is pinned; already the
  operational reality (binary is reproducible bit-for-bit within one machine/
  toolchain, verified in the preparation lane).
- **Cons**: comparability reduces to "same verifier, redo everything" — no
  cross-version claim at all; the expensive part (measurement) is never saved.
- **Fit**: necessary baseline under any option, insufficient alone.

### Option 2: verifier capability fingerprinting

Pin a machine-checkable fingerprint of the verifier behaviors the measurement
depends on: a fixed suite of probe specs with known expected outcomes (witness
surface shape, division semantics, outcome vocabulary, failure-type taxonomy).
A new binary is comparable iff it passes the identical probe suite.

- **Pros**: cheap to evaluate (probes are tiny); catches semantic drift without
  re-measurement; version upgrades become explicitly comparable-or-not rather
  than silently assumed; the probe suite is itself versioned evidence.
- **Cons**: probe coverage is necessarily incomplete — passing probes is
  evidence of comparability on probed behaviors only, never a correctness or
  equivalence proof; suite design is a judgment artifact requiring review.
- **Fit**: strong — this is the standard pattern in benchmark infrastructure
  (cf. compiler validation suites) and aligns with the existing witness smoke
  control precedent.

### Option 3: full re-measurement per verifier version with outcome-diff classification

Treat each verifier version as a fresh measurement target: re-run the frozen
plan end-to-end and publish a version-pair outcome diff with explicit
classification of every changed row.

- **Pros**: strongest evidence — no comparability assumption at all, everything
  measured; version migration becomes a first-class audited event.
- **Cons**: cost multiplies by version count; requires the full freeze/execute
  pipeline per version including pre-registration cadence; overkill for patch-
  level upgrades that do not touch semantics.
- **Fit**: right answer for major version transitions; impractical as the
  default.

### Option 4: release-binary distribution with pinned digests

Publish release binaries (or reproducible-build artifacts) whose digests are
fixed at release time, so all sessions pin identical bytes.

- **Pros**: true cross-machine digest equality; trivial executor coherence.
- **Cons**: requires a release/reproducible-build pipeline that does not exist
  today; release cadence decouples from measurement cadence; does nothing for
  semantic drift across versions — comparability is still only within one
  version.
- **Fit**: orthogonal improvement to integrity, not a comparability solution.

## Recommendation

Layered: Option 1 as the immutable baseline (source commit is always recorded;
it already is), plus **Option 2 as the comparability mechanism** — a versioned
probe suite artifact pinned into the freeze plan, whose pass/fail matrix is the
machine-applicable comparability statement. Option 3 reserved for major version
transitions, triggered when the probe suite itself flags drift on probed
behaviors. Option 4 when and if release infrastructure materializes.

Honest limit under every option: comparability is a claim about measured
behaviors, never about unmeasured verifier correctness. The final measurement
report should state this verbatim.
