# Clock authenticity: consumer design policy

2026-11-30. Policy record for a concluded design question. The Wave 3 evidence inventory ([docs/analysis/2026-11-29-wave3-evidence-acceptance.md](analysis/2026-11-29-wave3-evidence-acceptance.md)) established that clock authenticity — the genuineness of the host clock — is **structurally impossible to establish** inside the verification evidence model: every timestamp in every artifact is produced by the same host whose clock the consumer has no independent reason to trust, and no input the consumer supplies at verification time can change that. This document fixes what consumers may and may not assume, so the limitation is a deliberate contract rather than an accident of omission.

## What a consumer may NOT assume

1. **No timestamp is witnessed.** `produced_at`, `recorded_at`, `declared_at` and every other time field in certificates, acceptance descriptors, audit artifacts, mutation controls and execution-chain records are producer declarations. They are useful for debugging, ordering hints and freshness *hints* — never as evidence that something happened at or before a wall-clock time.
2. **Freshness windows are producer-relative, not consumer-verified.** A freshness check ("this evidence is at most N days old") compares a producer-declared timestamp against the consumer's clock. It catches stale-but-honest artifacts; it does not catch a producer that simply writes a fresh timestamp. Consumers may use freshness as an operational lint but must not cite it as a security property.
3. **Revocation cut-off is forward-looking only.** As `docs/KEY_ROTATION.md` (mumei) states: an envelope produced before a key revocation but verified after it cannot be distinguished from one produced after, because signing time is unwitnessed. Consumers needing pre-revocation acceptance must pin `min_revocation_version` deliberately and document the exception — there is no timestamp-based escape.
4. **Timeout/budget fields are informational.** Recorded solver seconds and budgets describe the producing run; they are not replayable constraints on the consumer's machine.

## What a consumer MAY assume

1. **Ordering from hash chains, when present.** Execution-chain linkage (see [EXECUTION_CHAIN_CONSUMER_SPEC.md](EXECUTION_CHAIN_CONSUMER_SPEC.md)) establishes that one execution preceded another within one honestly-begun chain, without any appeal to clocks. Ordering is the clock-free half of historical execution transparency and is the sanctioned substitute wherever "which came first" matters.
2. **Content identity.** Digests, content hashes and certificate hashes mean what they mean regardless of any clock: tamper-evidence for artifact *content* is clock-independent.
3. **Re-verification results.** Anything the consumer independently re-computes (certificate strict recheck, chain fold reproduction, structural validation) is as trustworthy as the consumer's own run — the strongest available guarantee and the design center of the evidence model.

## If true witnessed time is ever needed

The only structurally sound path is external trusted timestamping (e.g. RFC 3161) or anchoring chain digests into a public transparency log — Phase C of the execution-chain design. That is an explicit trust-model and dependency decision, deferred until the value of the witnessless phases is measured. Until then, any consumer requirement of the form "prove this happened before time T" is **unsatisfiable by design** and must be rejected or re-scoped to ordering, not implemented around.

## Hygiene rule for evidence surfaces

Any new artifact field that carries a timestamp must be documented as declared-not-witnessed at the point of definition (schema or emitter docs), following the precedent of `checks_not_performed` honesty in the acceptance descriptor. Fields must not be named as if witnessed (`verified_at`, `witnessed_at`) unless a witnessing mechanism actually exists.
