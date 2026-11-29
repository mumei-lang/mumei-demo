# Execution chain: consumer verification specification

2026-11-30. Consumer-side specification for verifying the mumei execution chain log proposed in [mumei-lang/mumei#1556](https://github.com/mumei-lang/mumei/issues/1556) (historical execution transparency, Phase A). Implementation: `scripts/check_execution_chain.py` (independent consumer checker). This is the concrete consumer scenario the scoping analysis ([docs/analysis/2026-11-30-historical-execution-transparency.md](analysis/2026-11-30-historical-execution-transparency.md)) requires so the chain does not become dead metadata.

## What the consumer verifies

Given a distribution that carries an execution chain log (JSONL, one record per verify/build execution) and a claimed chain digest embedded in its evidence (Phase B), the consumer CAN verify, offline and without trusting the producer:

1. **Linkage**: every record's `prev_chain_digest` equals the running fold of all preceding records. Detects removal, insertion, reordering, rollback and single-record tampering of an honestly-begun chain.
2. **Schema**: every record has exactly the v1 keys above; digests are lowercase sha256 hex; `chain_digest` recomputes exactly, so any tampered field in any record is detected even when linkage is preserved.
2b. **Execution membership**: for input files the consumer holds, sha256(file bytes) must appear as some entry's `input_digest` — evidence that *this* artifact was actually verified in *this* history (checker flag `--input`).
3. **Claim binding**: the fold of the whole log equals the chain digest the distribution claims.
4. **Verifier identity**: `verifier_build` values can be cross-checked against the verifier identity recorded in certificates and acceptance descriptors the consumer already re-verifies today.

The upstream format landed in [mumei-lang/mumei#1563](https://github.com/mumei-lang/mumei/pull/1563) with per-entry self-committing digests — different from the draft fold above, and the checker now implements the landed semantics exactly, independently of the upstream implementation:

- entry keys are exactly `{schema, prev_chain_digest, input_digest, verdict_digest, verifier_build, declared_at, chain_digest}` with `schema = mumei.execution-log-entry/v1`
- `chain_digest = sha256(compact-json-array [schema, prev_chain_digest, input_digest, verdict_digest, verifier_build, declared_at])` — compact meaning no whitespace and raw UTF-8, byte-identical to serde_json's most compact serialization
- the first entry's `prev_chain_digest` is the literal string `genesis`; every later one equals the previous entry's `chain_digest`
- `input_digest` is the plain sha256 of the verified input file's bytes, so a consumer holding the inputs can additionally verify execution membership (`--input`)

Verified end-to-end 2026-11-30: a real `.mumei/execution-log.jsonl` produced by the develop binary passes the consumer checker, and the consumer-recomputed head matches `mumei execution-log verify-chain` byte-for-byte.

## Role split: producer self-check vs consumer independent check

Upstream ships `mumei execution-log verify-chain`. That command and `scripts/check_execution_chain.py` deliberately overlap in function but not in role:

- **Producer self-check** (`verify-chain`): operational hygiene inside the producing environment — detect corruption, accidental truncation, concurrent-write bugs. It runs under the producer's control, possibly the same compromised toolchain.
- **Consumer independent check** (this checker): the consumer verifies a *received* log with a separate implementation in a separate trust domain. A producer-side bug — or worse, a producer toolchain that validates its own fabrication — cannot silently pass here, because the consumer re-derives every digest from first principles. Independence is the point: two implementations agreeing is weak evidence; one implementation agreeing with itself is none.

Consumers should treat `verify-chain` output inside a distribution as producer self-testimony and rely on their own run of this checker instead.

## What the consumer must NOT conclude

- **Not witnessed time.** `declared_at` is producer-declared. The chain establishes *ordering* between executions, never absolute time (clock authenticity is structurally unsolvable without external trusted timestamping).
- **Not forgery-proof.** The chain is witnessless: a producer can fabricate an entire consistent history. A PASS reads "this history is internally consistent", never "this history happened". Wholesale-forgery resistance requires Phase C external witnessing, a deferred design decision.
- **Not verdict correctness.** The chain binds that *some* verdict was produced in order; whether the verdict itself is correct remains the job of the existing evidence-pack re-verification lane (`verify_ci_evidence_pack.py` with `--mumei-bin`), which this complements rather than replaces.

## Integration status and wiring point

1. Done: upstream emits `.mumei/execution-log.jsonl` in the working tree of every verify execution; the consumer checker validates it independently.
2. Wiring point in the evidence-pack lane: `build_ci_evidence_pack.py` copies the log into the pack as `execution-log.jsonl` when present, and `verify_ci_evidence_pack.py` runs the chain stage (schema, digest recompute, linkage) on it. The stage is additive-optional: packs without a log verify exactly as before, because most audited repos do not yet produce one.
3. Phase B (upstream): embedding the head digest in certificates/acceptance descriptors so the pack manifest can cross-check the claimed head against the recomputed one (`--expect-head` already implements the consumer side of that comparison).

## Creation-time head pinning (consumer control, 2026-11-30)

Because a witnessless chain cannot distinguish a truncated honest log from a complete shorter one, packs built by `build_ci_evidence_pack.py` now pin the chain head at creation time in `execution-chain-head.json`:

```json
{"schema": "mumei-demo.execution-chain-head/v1", "records": <int>, "chain_head": "<hex>"}
```

The pin travels as a closed-world exception beside `execution-log.jsonl`. Verification recomputes the head over the presented log and rejects the pack when head or record count mismatches the pin (`execution chain truncated or rolled back`). The pin is additive-optional: pre-pinning packs without the file still verify, but a present pin that mismatches is always fatal. `scripts/publish_execution_chain_head.py` additionally publishes heads to consumer-controlled append-only ledgers as a witnessing-lite skeleton for continuous lanes.
